/***************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com>*
 *                                                                         *
 *   This file is part of the FreeCAD CAx development system.              *
 *                                                                         *
 *   This library is free software; you can redistribute it and/or         *
 *   modify it under the terms of the GNU Library General Public           *
 *   License as published by the Free Software Foundation; either          *
 *   version 2 of the License, or (at your option) any later version.      *
 *                                                                         *
 *   This library  is distributed in the hope that it will be useful,      *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
 *   GNU Library General Public License for more details.                  *
 *                                                                         *
 *   You should have received a copy of the GNU Library General Public     *
 *   License along with this library; see the file COPYING.LIB. If not,    *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,         *
 *   Suite 330, Boston, MA  02111-1307, USA                                *
 *                                                                         *
 ***************************************************************************/

#include "PreCompiled.h"

#ifndef _PreComp_
# include <algorithm>
# include <array>
# include <atomic>
# include <cstdlib>
# include <cstring>
# include <map>
# include <queue>
# include <set>
# include <sstream>
# include <string>
# include <system_error>
# include <unordered_map>
# include <unordered_set>
#endif

#include <sqlite3.h>
#include <nlohmann/json.hpp>

#ifdef FC_HAVE_ZSTD
# include <zstd.h>
#endif

#include <Base/Console.h>
#include <Base/Exception.h>

#include "CrashRecovery.h"
#include "TransactionLog.h"
#include "TransactionStore.h"

FC_LOG_LEVEL_INIT("App", true, true)

using namespace App;

namespace {

// docs/TransactionLogJournal.md sec 27.53: an entity's hash, its base and both
// ends of an edge are the SHA-1's 20 bytes, and `ref` is its key.
#define FC_ENTITY_COLUMNS                                                              \
    "(hash BLOB PRIMARY KEY, kind TEXT, enc TEXT, base BLOB, tier TEXT,"         \
    " size INTEGER, data BLOB)"
#define FC_REF_COLUMNS                                                                 \
    "(entity BLOB, target BLOB, role TEXT, name TEXT, seq INTEGER,"                 \
    " PRIMARY KEY(entity, role, name, target)) WITHOUT ROWID"

#define FC_OP_COLUMNS                                                                  \
    "(txn INTEGER, idx INTEGER, op TEXT, ckind TEXT,"                                   \
    " cid INTEGER, cname TEXT, ctype INTEGER, prop INTEGER, ptype INTEGER, meta TEXT,"  \
    " vbefore BLOB, vafter BLOB, derived INTEGER, touched INTEGER, PRIMARY KEY(txn, idx))"

/// What the `derived` column of an op holds (sec 31.25): who made the
/// write. One column for the two flags, which are never both set; a row
/// from before the second holds 0 or 1 and reads as it did.
enum OpWriter {
    OpByHand = 0,
    OpDerived = 1,
    OpFollowed = 2,
};

int opWriter(const LogOp& o)
{
    return o.derived ? OpDerived : (o.followed ? OpFollowed : OpByHand);
}

int hexDigit(char c)
{
    if (c >= '0' && c <= '9')
        return c - '0';
    if (c >= 'a' && c <= 'f')
        return c - 'a' + 10;
    return -1;
}

/// A hash as the store keeps it: 40 lowercase hex digits become their 20
/// bytes; anything else -- empty, or not a SHA-1 -- stays as it is, text,
/// and reads back unchanged.
bool packHash(const char* hex, size_t n, unsigned char* out)
{
    if (n != 40)
        return false;
    for (size_t i = 0; i < 20; ++i) {
        int hi = hexDigit(hex[2 * i]);
        int lo = hexDigit(hex[2 * i + 1]);
        if (hi < 0 || lo < 0)
            return false;
        out[i] = static_cast<unsigned char>(hi << 4 | lo);
    }
    return true;
}

/** The store's layout version, PRAGMA user_version (docs/TransactionLogJournal.md
 * sec 27.55: none from 2026-09-28, one again from 2026-10-19 for the release
 * at the end of 2026). 0 is a store from before it; 1 is the layout of
 * 2026-10-19; 2 adds the object UIDs (sec 36, 2026-10-21); 3 packs the op
 * table (sec 37.4 P2): its value hashes as 20 bytes, its type and property
 * names as ids of the table `name`; 4 the group of a row (`txn.grp`,
 * docs/MultiViewEdit.md sec 12.11). A change of the layout raises it and
 * adds a step to SQLiteStore::migrate(); a store of a higher number than
 * this is refused.
 */
constexpr int StoreVersion = 4;

/// A table of the layout: its name and its columns, as CREATE TABLE has them.
struct TableDef
{
    const char* name;
    const char* columns;
};

const TableDef Tables[] = {
    {"meta", "(key TEXT PRIMARY KEY, value TEXT)"},
    {"txn",
     "(seq INTEGER PRIMARY KEY, parent INTEGER, id INTEGER,"
     " kind TEXT, origin TEXT, name TEXT, time REAL, script TEXT, session INTEGER,"
     " inverts INTEGER DEFAULT 0, branch INTEGER DEFAULT 1,"
     " merge_from INTEGER DEFAULT 0, ord INTEGER DEFAULT 0, grp INTEGER DEFAULT 0,"
     " view TEXT DEFAULT '')"},
    {"environment", "(id INTEGER PRIMARY KEY, json TEXT UNIQUE)"},
    // Sec 30.6: a session is one login of one user.
    // (sec 32.32: `parent`, the group a user is in)
    {"user",
     "(id INTEGER PRIMARY KEY, kind TEXT, name TEXT,"
     " parent INTEGER DEFAULT 0, UNIQUE(kind, name))"},
    {"session",
     "(id INTEGER PRIMARY KEY, env INTEGER,"
     " user INTEGER, host TEXT, access TEXT, opened REAL, closed REAL,"
     " uuid TEXT)"},
    // Sec 37.4 P2: `ctype`, `prop` and `ptype` are ids of `name` (0 for
    // none), `vbefore` and `vafter` a hash's 20 bytes (bindHash).
    {"op", FC_OP_COLUMNS},
    {"name", "(id INTEGER PRIMARY KEY, text TEXT UNIQUE)"},
    // `manifest` names the version's entry list, an entity of kind
    // `manifest` (sec 27.54).
    // `cause` and `comment` (registers 342, 344): added with no new layout
    // version, as `objcount` was -- a store without them gets them when
    // opened to be written (addVersionColumns()) and reads '' for both
    // otherwise; a build that does not know them names its columns and
    // leaves them at their defaults.
    {"version",
     "(num INTEGER PRIMARY KEY, uuid TEXT, branch INTEGER,"
     " kind TEXT, name TEXT, seq INTEGER, env INTEGER, docxml_hash TEXT, schema INTEGER,"
     " created REAL, manifest BLOB, cause TEXT DEFAULT '', comment TEXT DEFAULT '')"},
    // Sec 27.40 item 3: the file's object names, one to one.
    {"objname", "(cid INTEGER PRIMARY KEY, name TEXT UNIQUE)"},
    // Sec 36.3: the file's object UIDs, one to one.
    {"objuid", "(cid INTEGER PRIMARY KEY, uid TEXT UNIQUE)"},
    // Item 4: the last geometry id of each object.
    {"lastgeoid", "(cid INTEGER PRIMARY KEY, id INTEGER)"},
    // Sec 39.5: what each object counts, by kind. Added with no new layout
    // version (ruled 2026-11-11, nothing released): a store without it gets
    // it when opened to be written, and reads as having no counts.
    {"objcount", "(cid INTEGER, kind INTEGER, last INTEGER, PRIMARY KEY(cid, kind)) WITHOUT ROWID"},
    // Sec 27.50 item 2: the file's string table, kept once for every
    // version; item 4: the ids each version and value uses, as ranges.
    {"strtable", "(id INTEGER PRIMARY KEY, flags INTEGER, sids TEXT, data BLOB, postfix BLOB)"},
    // One row per owner, its ranges packed (packRanges): a recomputed
    // shape's ids come in hundreds of short runs.
    {"strref", "(owner BLOB PRIMARY KEY, ranges BLOB) WITHOUT ROWID"},
    {"entity", FC_ENTITY_COLUMNS},
    {"ref", FC_REF_COLUMNS},
    // Sec 26: branches; `main` is id 1.
    {"branch",
     "(id INTEGER PRIMARY KEY, name TEXT UNIQUE,"
     " from_version INTEGER, from_seq INTEGER, head_seq INTEGER, id_base INTEGER,"
     " last_id INTEGER DEFAULT 0, created REAL, closed REAL,"
     " target INTEGER DEFAULT 0, joined INTEGER DEFAULT 0)"},
    // Sec 30.29: the files of requests, held until they are dealt with.
    // By the row's identity, not its number: a fast-forward writes a
    // record again under a new one (sec 30.4 P1).
    {"heldfile",
     "(session INTEGER, ord INTEGER, file BLOB,"
     " branch INTEGER DEFAULT 0, PRIMARY KEY(session, ord)) WITHOUT ROWID"},
    // Sec 32.11: the values kept, one by one and by their object.
    // The keeper (sec 32.27): empty for the host.
    {"keepvalue",
     "(hash BLOB PRIMARY KEY, cid INTEGER,"
     " prop TEXT, seq INTEGER, kind TEXT DEFAULT '', name TEXT DEFAULT '')"
     " WITHOUT ROWID"},
    {"keepobject", "(cid INTEGER PRIMARY KEY)"},
    // Sec 32.25: what a user may do of a branch, and the requests to
    // merge one branch into another.
    {"access",
     "(kind TEXT, name TEXT, branch INTEGER,"
     " write INTEGER DEFAULT 0, from_seq INTEGER DEFAULT 0,"
     " from_version INTEGER DEFAULT 0, made INTEGER DEFAULT 0,"
     " PRIMARY KEY(kind, name, branch)) WITHOUT ROWID"},
    // AUTOINCREMENT: a request's number is never another's later, though
    // the last one went with its branch
    {"mergerequest",
     "(id INTEGER PRIMARY KEY AUTOINCREMENT,"
     " source INTEGER,"
     " target INTEGER, kind TEXT, name TEXT, note TEXT, created REAL,"
     " state TEXT DEFAULT 'open', closed REAL DEFAULT 0, closed_kind TEXT DEFAULT '',"
     " closed_name TEXT DEFAULT '', result INTEGER DEFAULT 0)"},
};

/// The indexes, made once the tables have every column they name.
const char* const Indexes[] = {
    // Sec 30.3 S.e: a row found by what it is known by across copies.
    "txn_ord ON txn(session, ord)",
    "op_container ON op(cid, prop)",
    "version_hash ON version(docxml_hash)",
    "ref_target ON ref(target, role)",
};

/// `path` as a file: URI (sqlite3_open_v2 with SQLITE_OPEN_URI): the
/// separators forward, a drive letter behind a slash, and what a URI
/// reads as syntax escaped.
std::string fileUri(const std::string& path)
{
    std::string uri = "file:";
    std::string p = path;
#ifdef FC_OS_WIN32
    std::replace(p.begin(), p.end(), '\\', '/');
    if (p.size() > 1 && p[1] == ':')
        p = "/" + p;
#endif
    for (unsigned char c : p) {
        if (c == '?' || c == '#' || c == '%' || c < 0x20) {
            char hex[4];
            std::snprintf(hex, sizeof(hex), "%%%02X", c);
            uri += hex;
        }
        else {
            uri += static_cast<char>(c);
        }
    }
    return uri;
}

/// One step of a read: true for a row, false at the end. Anything else -- an
/// I/O error, a damaged page, a lock held past the busy timeout -- throws:
/// taken for "no row" it read a live store as empty, and an adoption then
/// deleted it (sec 39.3, S5).
bool stepRow(sqlite3_stmt* s)
{
    const int rc = sqlite3_step(s);
    if (rc == SQLITE_ROW)
        return true;
    if (rc == SQLITE_DONE)
        return false;
    const std::string msg = sqlite3_errmsg(sqlite3_db_handle(s));
    sqlite3_reset(s);
    THROWM(Base::RuntimeError, "Transaction log: " + msg);
}

/// Every SQL transaction a store's connection has committed, explicit or a
/// statement's own, all stores of the process together (sqlite3_commit_hook).
/// What TransactionStore::sqlCommits() answers.
std::atomic<int64_t> SqlCommits {0};

int countCommit(void*)
{
    SqlCommits.fetch_add(1, std::memory_order_relaxed);
    return 0;   // let it commit
}

/// What TransactionStore::graphWalks() answers: the reads of the whole graph
/// of what is held, all stores of the process together.
std::atomic<int64_t> GraphWalks {0};
/// What TransactionStore::collections() answers.
std::atomic<int64_t> Collections {0};
/// The meta row that says dropVersions() left something to collect.
constexpr const char* UncollectedKey = "uncollected";

/** The SQLite log (docs/TransactionLogJournal.md sec 13). One database per
 * document history; every append is one SQL transaction, so atomicity
 * and crash recovery are the database's, not ours.
 */
class SQLiteStore : public TransactionStore
{
public:
    explicit SQLiteStore(const std::string& path, bool readOnly = false, bool copy = false,
                         bool shared = false, int busyMs = 5000)
        : copy(copy)
    {
        // Read as it is: immutable says no lock and no -shm, so a blob
        // nothing writes is read without a file made beside it. The main
        // file is whole -- a copy is closed before it is one, and a close
        // folds the WAL in.
        const int flags = readOnly ? SQLITE_OPEN_READONLY | SQLITE_OPEN_URI
                                   : SQLITE_OPEN_READWRITE | SQLITE_OPEN_CREATE;
        // A store another process writes (`shared`) is read through its WAL,
        // which immutable would ignore.
        const std::string name =
            readOnly ? fileUri(path) + (shared ? "" : "?immutable=1") : path;
        if (sqlite3_open_v2(name.c_str(), &db, flags, nullptr) != SQLITE_OK) {
            std::string msg = db ? sqlite3_errmsg(db) : "cannot allocate";
            if (db)
                sqlite3_close(db);
            db = nullptr;
            THROWM(Base::RuntimeError, "Cannot open transaction log " + path + ": " + msg);
        }
        // A second connection to the file (sec 29.1) waits for a lock
        // instead of failing at once with SQLITE_BUSY (37.7 item 7).
        sqlite3_busy_timeout(db, busyMs);
        sqlite3_commit_hook(db, countCommit, nullptr);
        try {
            if (shared) {
                // Its owner's layout: one read here is never migrated
                const int version = pragmaInt("PRAGMA user_version");
                if (version != StoreVersion)
                    THROWM(Base::RuntimeError, "Transaction log " + path + ": of layout "
                                               + std::to_string(version) + ", not this build's "
                                               + std::to_string(StoreVersion));
            }
            else {
                setUp();
            }
            // Read as they are wherever the store is not written: no ALTER,
            // nothing said (a store without them reads '' for both)
            versionExtras = hasColumn("version", "cause") && hasColumn("version", "comment");
            txnView = hasColumn("txn", "view");
        }
        catch (...) {
            for (auto& st : stmts)
                sqlite3_finalize(st.second);
            stmts.clear();
            sqlite3_close(db);
            db = nullptr;
            throw;
        }
    }

    /** The layout, made or brought up to StoreVersion (docs/TransactionLogJournal.md
     * sec 27.55, as ruled again on 2026-10-19). A store of a newer build is
     * refused, never misread; one older is migrated, step by step.
     */
    void setUp()
    {
        const bool readOnly = sqlite3_db_readonly(db, "main") == 1;
        const int version = pragmaInt("PRAGMA user_version");
        if (version > StoreVersion)
            THROWM(Base::RuntimeError, "Transaction log: written by a newer build (layout "
                                       + std::to_string(version) + "; this one reads up to "
                                       + std::to_string(StoreVersion) + ")");
        // Before the version: the meta key `schema` numbered the layouts till
        // 2026-09-28 (sec 27.55); a store from before the last of them, 7, is
        // of a layout no step here knows.
        if (version == 0 && hasTable("meta")) {
            const std::string schema = metaValue("schema");
            if (!schema.empty() && std::atoi(schema.c_str()) < 7)
                THROWM(Base::RuntimeError, "Transaction log: of layout " + schema
                                           + " (before 2026-09-28), which this build does not read");
        }
        if (readOnly) {
            // The embedded copy as the guard reads it (sec 16.4), a blob
            // file: read as it is, no journal mode set and no table made.
            // The store the log adopts is a writable copy, migrated when
            // opened. An older one read here is migrated in memory.
            if (version == StoreVersion)
                return;
            copyToMemory();
        }
        else if (copy) {
            // The copy a file carries (sec 38.9): no WAL file beside it, in
            // a folder others may read, and none left set in its header. A
            // journal is still needed, for applyChanges() to roll back; in
            // memory, since a copy whose writer dies is thrown away whole.
            exec("PRAGMA journal_mode=DELETE");
            exec("PRAGMA journal_mode=MEMORY");
            exec("PRAGMA synchronous=OFF");
            // What a row said before rewriteTexts() is gone from its page too,
            // not only from the row: a folder's copy is brought up to date
            // save after save and seldom made anew (register 987)
            exec("PRAGMA secure_delete=ON");
        }
        else {
            exec("PRAGMA journal_mode=WAL");
            exec("PRAGMA synchronous=NORMAL");
            // The WAL is reused from its start after a checkpoint but not
            // shortened: it sat at its high-water mark (4 MB beside every
            // open document, measured sec 37.4). Truncated to this past a
            // checkpoint.
            exec("PRAGMA journal_size_limit=1048576");
            // And checkpointed at the same 1 MB (256 pages), not SQLite's
            // 1000: the WAL climbed to 4 MB between checkpoints. Costs
            // more checkpoint writes into the database (sec 37.8, P10).
            exec("PRAGMA wal_autocheckpoint=256");
        }
        for (const auto& t : Tables)
            exec(std::string("CREATE TABLE IF NOT EXISTS main.") + t.name + t.columns);
        if (version < StoreVersion)
            migrate(version);
        addVersionColumns();
        // A copy travels without them (dropIndexes()).
        for (const char* index : Indexes) {
            if (!copy)
                exec(std::string("CREATE INDEX IF NOT EXISTS ") + index);
        }
        if (!hasRow("SELECT 1 FROM branch WHERE id=1"))
            exec("INSERT INTO branch(id,name,from_version,from_seq,head_seq,id_base,created,"
                 "closed) VALUES(1,'main',0,0,(SELECT COALESCE(MAX(seq),0) FROM txn),0,"
                 "(SELECT COALESCE(MIN(time),0) FROM txn),0)");
    }

    /** From `from` to StoreVersion, one transaction. A new layout adds its
     * step here: `if (from < N) { ... }`, written against the layout of N-1.
     */
    void migrate(int from)
    {
        // The current layout beside the store, to compare with.
        exec("ATTACH DATABASE ':memory:' AS layout");
        try {
            for (const auto& t : Tables)
                exec(std::string("CREATE TABLE layout.") + t.name + t.columns);
            // at open, never inside a batch: a plain transaction
            exec("BEGIN");
            try {
                if (from < 1) {
                    // A store from before the version: what the layout added
                    // since 2026-09-28, the columns with their defaults --
                    // the tables are made above.
                    for (const auto& t : Tables)
                        addMissingColumns(t.name);
                    // 2026-10-04 (sec 30.6): a session names its user by
                    // the row of `user`, where it held the name.
                    exec("INSERT OR IGNORE INTO user(kind,name) SELECT DISTINCT 'local',"
                         " CASE WHEN user='' THEN 'host' ELSE user END FROM session"
                         " WHERE typeof(user)='text'");
                    exec("UPDATE session SET user=(SELECT id FROM user WHERE kind='local' AND"
                         " name=CASE WHEN session.user='' THEN 'host' ELSE session.user END)"
                         " WHERE typeof(user)='text'");
                }
                // 2 (2026-10-21, sec 36): the table `objuid`, made above;
                // the objects before it have none -- the documents derive
                // theirs from the file (U3).
                if (from < 3)
                    packOps();
                // 4 (2026-11-01): the group of a row, 0 for every row before
                if (from < 4)
                    addMissingColumns("txn");
                exec(("PRAGMA user_version=" + std::to_string(StoreVersion)).c_str());
                exec("COMMIT");
            }
            catch (...) {
                sqlite3_exec(db, "ROLLBACK", nullptr, nullptr, nullptr);
                throw;
            }
        }
        catch (...) {
            sqlite3_exec(db, "DETACH DATABASE layout", nullptr, nullptr, nullptr);
            throw;
        }
        exec("DETACH DATABASE layout");
    }

    /** Layout 3 (sec 37.4 P2): the op table made again, its names as ids of
     * `name` and its hashes packed -- a column's type cannot be changed in
     * place. The indexes on it go with it and are made after the steps.
     */
    void packOps()
    {
        // A name as its id; an id (an empty table made in this layout) kept.
#define FC_NAME_ID(c)                                                                  \
    "CASE WHEN typeof(op." c ")='text' THEN COALESCE((SELECT id FROM name WHERE"       \
    " text=op." c "),0) ELSE COALESCE(op." c ",0) END"
        // SQLite has unhex() from 3.41 only; the floor is 3.38.
        auto pack = [](sqlite3_context* ctx, int, sqlite3_value** argv) {
            const auto* t = reinterpret_cast<const char*>(sqlite3_value_text(argv[0]));
            const int n = sqlite3_value_bytes(argv[0]);
            unsigned char packed[20];
            if (sqlite3_value_type(argv[0]) == SQLITE_TEXT && t
                    && packHash(t, static_cast<size_t>(n), packed))
                sqlite3_result_blob(ctx, packed, 20, SQLITE_TRANSIENT);
            else
                sqlite3_result_value(ctx, argv[0]);
        };
        if (sqlite3_create_function(db, "fc_packhash", 1, SQLITE_UTF8 | SQLITE_DETERMINISTIC,
                                    nullptr, pack, nullptr, nullptr) != SQLITE_OK)
            THROWM(Base::RuntimeError, std::string("Transaction log: ") + sqlite3_errmsg(db));
        exec("INSERT OR IGNORE INTO name(text)"
             " SELECT ctype FROM op WHERE typeof(ctype)='text' AND ctype<>''"
             " UNION SELECT prop FROM op WHERE typeof(prop)='text' AND prop<>''"
             " UNION SELECT ptype FROM op WHERE typeof(ptype)='text' AND ptype<>''");
        exec("CREATE TABLE main.op_packed" FC_OP_COLUMNS);
        exec("INSERT INTO op_packed SELECT txn,idx,op,ckind,cid,cname,"
             " " FC_NAME_ID("ctype") "," FC_NAME_ID("prop") "," FC_NAME_ID("ptype") ","
             " meta,fc_packhash(vbefore),fc_packhash(vafter),derived,touched FROM op");
        exec("DROP TABLE op");
        exec("ALTER TABLE op_packed RENAME TO op");
        sqlite3_create_function(db, "fc_packhash", 1, SQLITE_UTF8, nullptr, nullptr, nullptr,
                                nullptr);
#undef FC_NAME_ID
    }

    /// The columns of `table` the current layout has and the store not.
    void addMissingColumns(const char* table)
    {
        auto columns = [this](const std::string& schema, const char* table) {
            // name -> (type, default, part of the key)
            std::map<std::string, std::tuple<std::string, std::string, bool>> out;
            Statement s(db, "PRAGMA " + schema + ".table_info(" + table + ")");
            while (stepRow(s.stmt)) {
                auto col = [&](int i) {
                    auto t = reinterpret_cast<const char*>(sqlite3_column_text(s.stmt, i));
                    return std::string(t ? t : "");
                };
                out[col(1)] = {col(2), col(4), sqlite3_column_int(s.stmt, 5) != 0};
            }
            return out;
        };
        const auto have = columns("main", table);
        for (const auto& c : columns("layout", table)) {
            if (have.count(c.first))
                continue;
            const auto& [type, dflt, key] = c.second;
            if (key)
                THROWM(Base::RuntimeError, std::string("Transaction log: table ") + table
                                           + " lacks its key column " + c.first);
            std::string sql = std::string("ALTER TABLE main.") + table + " ADD COLUMN "
                + c.first + " " + type;
            if (!dflt.empty())
                sql += " DEFAULT " + dflt;
            exec(sql);
        }
    }

    /// The store read into memory, the file left as it is.
    void copyToMemory()
    {
        sqlite3* mem = nullptr;
        if (sqlite3_open(":memory:", &mem) != SQLITE_OK) {
            sqlite3_close(mem);
            THROWM(Base::RuntimeError, "Transaction log: cannot read an older store in memory");
        }
        sqlite3_backup* b = sqlite3_backup_init(mem, "main", db, "main");
        const int rc = b ? sqlite3_backup_step(b, -1) : SQLITE_ERROR;
        if (b)
            sqlite3_backup_finish(b);
        if (rc != SQLITE_DONE) {
            std::string msg = sqlite3_errmsg(mem);
            sqlite3_close(mem);
            THROWM(Base::RuntimeError, "Transaction log: cannot copy an older store: " + msg);
        }
        sqlite3_close(db);
        db = mem;
    }

    int pragmaInt(const char* sql)
    {
        Statement s(db, sql);
        return stepRow(s.stmt) ? sqlite3_column_int(s.stmt, 0) : 0;
    }

    bool hasColumn(const char* table, const char* column)
    {
        Statement s(db, std::string("PRAGMA main.table_info(") + table + ")");
        while (stepRow(s.stmt)) {
            auto t = reinterpret_cast<const char*>(sqlite3_column_text(s.stmt, 1));
            if (t && std::strcmp(t, column) == 0)
                return true;
        }
        return false;
    }

    /** `version`'s columns of registers 342 and 344, on a store opened to be
     * written that lacks them -- one of a build before them, of the same
     * layout number. Each is added with its default: the rows before read
     * '' (a version's trigger before the mark is not known), and no row is
     * rewritten.
     */
    void addVersionColumns()
    {
        for (const char* column : {"cause", "comment"}) {
            if (!hasColumn("version", column))
                exec(std::string("ALTER TABLE main.version ADD COLUMN ") + column
                     + " TEXT DEFAULT ''");
        }
        // The view a row was made in (register 649), the same way: no new
        // layout number, the rows before read '' -- not recorded
        if (!hasColumn("txn", "view"))
            exec("ALTER TABLE main.txn ADD COLUMN view TEXT DEFAULT ''");
    }

    /// What rows are read with: their view, or '' where the store has no
    /// column for it (read as it is)
    std::string txnColumns() const
    {
        return std::string("seq,parent,id,kind,origin,name,time,script,session,inverts,branch,"
                           "merge_from,ord,grp,")
            + (txnView ? "view" : "''");
    }

    /// What versions are read with: the two columns, or '' for each where
    /// the store has them not (read as it is)
    std::string versionColumns() const
    {
        return versionExtras
            ? "num,uuid,branch,kind,name,seq,env,docxml_hash,schema,created,manifest,cause,comment"
            : "num,uuid,branch,kind,name,seq,env,docxml_hash,schema,created,manifest,'',''";
    }

    bool hasTable(const char* name)
    {
        Statement s(db, "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?");
        sqlite3_bind_text(s.stmt, 1, name, -1, SQLITE_TRANSIENT);
        return stepRow(s.stmt);
    }

    std::string metaValue(const char* key)
    {
        Statement s(db, "SELECT value FROM meta WHERE key=?");
        sqlite3_bind_text(s.stmt, 1, key, -1, SQLITE_TRANSIENT);
        if (!stepRow(s.stmt))
            return {};
        auto t = reinterpret_cast<const char*>(sqlite3_column_text(s.stmt, 0));
        return t ? t : "";
    }

    /// A statement of its own, not kept: what the layout's set-up reads once.
    struct Statement
    {
        sqlite3_stmt* stmt {nullptr};
        Statement(sqlite3* db, const std::string& sql)
        {
            if (sqlite3_prepare_v2(db, sql.c_str(), -1, &stmt, nullptr) != SQLITE_OK) {
                std::string msg = sqlite3_errmsg(db);
                sqlite3_finalize(stmt);
                THROWM(Base::RuntimeError, "Transaction log: " + msg + " preparing " + sql);
            }
        }
        ~Statement()
        {
            sqlite3_finalize(stmt);
        }
        Statement(const Statement&) = delete;
        Statement& operator=(const Statement&) = delete;
    };

    bool hasRow(const char* sql)
    {
        auto s = prepare(sql);
        bool found = stepRow(s);
        sqlite3_reset(s);
        return found;
    }

    /** A version's entry list as an entity (sec 27.54): one line per entry,
     * `<hash> <entry>`, by entry name, raw or zstd as any entity; the log
     * supersedes the previous version's with it, so that one is stored as
     * a delta (23.2). What it names is held by the collector through it.
     * Inside the caller's transaction; the hash.
     */
    std::string putManifest(std::vector<LogManifestEntry> entries)
    {
        std::stable_sort(entries.begin(), entries.end(),
                         [](const LogManifestEntry& a, const LogManifestEntry& b) {
                             return a.entry < b.entry;
                         });
        std::string bytes;
        for (size_t i = 0; i < entries.size(); ++i) {
            const auto& e = entries[i];
            // One line per name, the last given.
            if (i + 1 < entries.size() && entries[i + 1].entry == e.entry)
                continue;
            bytes += e.hash;
            bytes += ' ';
            bytes += e.entry;
            bytes += '\n';
        }
        const std::string hash = hashBytes(bytes);
        std::string enc = "raw";
        std::string data = bytes;
#ifdef FC_HAVE_ZSTD
        if (bytes.size() > 128) {
            data.resize(ZSTD_compressBound(bytes.size()));
            size_t n = ZSTD_compress(data.data(), data.size(), bytes.data(), bytes.size(), 3);
            if (!ZSTD_isError(n) && n < bytes.size()) {
                data.resize(n);
                enc = "zstd";
            }
            else {
                data = bytes;
            }
        }
#endif
        auto s = prepare("INSERT OR IGNORE INTO entity(hash,kind,enc,base,tier,size,data)"
                         " VALUES(?,'manifest',?,'','durable',?,?)");
        bindHash(s, 1, hash);
        bindText(s, 2, enc);
        sqlite3_bind_int64(s, 3, static_cast<sqlite3_int64>(bytes.size()));
        sqlite3_bind_blob(s, 4, data.data(), static_cast<int>(data.size()), SQLITE_TRANSIENT);
        step(s);
        return hash;
    }

    /// The entries of a manifest entity, as putManifest() wrote them.
    bool readManifest(const std::string& hash, std::vector<LogManifestEntry>& out)
    {
        out.clear();
        std::string bytes;
        Decoded decoded;
        if (!readStored(hash, bytes, decoded))
            return false;
        size_t pos = 0;
        while (pos < bytes.size()) {
            size_t end = bytes.find('\n', pos);
            if (end == std::string::npos)
                end = bytes.size();
            const size_t space = bytes.find(' ', pos);
            if (space == std::string::npos || space > end)
                return false;
            LogManifestEntry e;
            e.hash = bytes.substr(pos, space - pos);
            e.entry = bytes.substr(space + 1, end - space - 1);
            out.push_back(std::move(e));
            pos = end + 1;
        }
        return true;
    }

    ~SQLiteStore() override
    {
        endChanges();
        for (auto& s : stmts)
            sqlite3_finalize(s.second);
        if (db)
            sqlite3_close(db);
    }

    int64_t append(LogTransaction& txn, std::vector<LogOp>& ops) override
    {
        begin();
        try {
            // A preset seq is honoured (the writer thread's caller numbers
            // ahead, TransactionLog); NULL takes the next rowid.
            auto ins = prepare("INSERT INTO txn(seq,parent,id,kind,origin,name,time,script,session,"
                               "inverts,branch,merge_from,ord,view)"
                               " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)");
            if (txn.seq > 0)
                sqlite3_bind_int64(ins, 1, txn.seq);
            else
                sqlite3_bind_null(ins, 1);
            sqlite3_bind_int64(ins, 2, txn.parent);
            sqlite3_bind_int(ins, 3, txn.id);
            bindText(ins, 4, txn.kind);
            bindText(ins, 5, txn.origin);
            bindText(ins, 6, txn.name);
            sqlite3_bind_double(ins, 7, txn.time);
            bindScript(ins, 8, txn.script);
            sqlite3_bind_int64(ins, 9, txn.session);
            sqlite3_bind_int64(ins, 10, txn.inverts);
            sqlite3_bind_int64(ins, 11, txn.branch);
            sqlite3_bind_int64(ins, 12, txn.mergeFrom);
            sqlite3_bind_int64(ins, 13, txn.ordinal);
            bindText(ins, 14, txn.view);
            step(ins);
            txn.seq = sqlite3_last_insert_rowid(db);
            auto head = prepare("UPDATE branch SET head_seq=? WHERE id=?");
            sqlite3_bind_int64(head, 1, txn.seq);
            sqlite3_bind_int64(head, 2, txn.branch);
            step(head);

            auto op = prepare("INSERT INTO op(txn,idx,op,ckind,cid,cname,ctype,prop,ptype,meta,"
                              "vbefore,vafter,derived,touched) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)");
            int idx = 0;
            for (auto& o : ops) {
                o.txn = txn.seq;
                o.idx = idx++;
                sqlite3_reset(op);
                sqlite3_bind_int64(op, 1, o.txn);
                sqlite3_bind_int(op, 2, o.idx);
                bindText(op, 3, o.op);
                bindText(op, 4, o.ckind);
                sqlite3_bind_int64(op, 5, o.cid);
                bindText(op, 6, o.cname);
                bindName(op, 7, o.ctype);
                bindName(op, 8, o.prop);
                bindName(op, 9, o.ptype);
                bindText(op, 10, o.meta);
                bindHash(op, 11, o.vbefore);
                bindHash(op, 12, o.vafter);
                sqlite3_bind_int(op, 13, opWriter(o));
                if (o.touched < 0)
                    sqlite3_bind_null(op, 14);
                else
                    sqlite3_bind_int(op, 14, o.touched);
                step(op);
            }
            commit();
        }
        catch (...) {
            rollback();
            throw;
        }
        return txn.seq;
    }

    void resolveAfter(int64_t txn, int idx, const std::string& hash) override
    {
        auto s = prepare("UPDATE op SET vafter=? WHERE txn=? AND idx=?");
        bindHash(s, 1, hash);
        sqlite3_bind_int64(s, 2, txn);
        sqlite3_bind_int(s, 3, idx);
        step(s);
    }

    bool hasEntity(const std::string& hash) override
    {
        auto s = prepare("SELECT 1 FROM entity WHERE hash=?");
        bindHash(s, 1, hash);
        bool found = stepRow(s);
        sqlite3_reset(s);
        return found;
    }

    void putEntity(const LogEntity& e) override
    {
        begin();
        try {
            auto s = prepare("INSERT OR IGNORE INTO entity(hash,kind,enc,base,tier,size,data)"
                             " VALUES(?,?,?,?,?,?,?)");
            bindHash(s, 1, e.hash);
            bindText(s, 2, e.kind);
            bindText(s, 3, e.enc);
            bindHash(s, 4, e.base);
            bindText(s, 5, e.tier);
            sqlite3_bind_int64(s, 6, static_cast<sqlite3_int64>(e.size));
            sqlite3_bind_blob(s, 7, e.data.data(), static_cast<int>(e.data.size()),
                              SQLITE_TRANSIENT);
            step(s);
            // A hash already there keeps its refs too: same content, same
            // edges. Only a new row writes them.
            if (sqlite3_changes(db) > 0) {
                int seq = 0;
                for (const auto& r : e.refs)
                    insertRef(e.hash, r, seq++);
                if (e.enc == "delta" && !e.base.empty())
                    insertRef(e.hash, LogRef {e.base, "base", ""}, seq++);
            }
            commit();
        }
        catch (...) {
            rollback();
            throw;
        }
    }

    bool getEntity(const std::string& hash, LogEntity& e) override
    {
        auto s = prepare("SELECT kind,enc,base,tier,size,data FROM entity WHERE hash=?");
        bindHash(s, 1, hash);
        if (!stepRow(s)) {
            sqlite3_reset(s);
            return false;
        }
        e.hash = hash;
        e.kind = text(s, 0);
        e.enc = text(s, 1);
        e.base = columnHash(s, 2);
        e.tier = text(s, 3);
        e.size = static_cast<uint64_t>(sqlite3_column_int64(s, 4));
        const void* blob = sqlite3_column_blob(s, 5);
        int n = sqlite3_column_bytes(s, 5);
        e.data.assign(static_cast<const char*>(blob), blob ? n : 0);
        sqlite3_reset(s);
        e.refs.clear();
        auto r = prepare("SELECT target,role,name FROM ref WHERE entity=? AND role<>'base'"
                         " ORDER BY seq");
        bindHash(r, 1, hash);
        while (stepRow(r))
            e.refs.push_back(LogRef {columnHash(r, 0), text(r, 1), text(r, 2)});
        sqlite3_reset(r);
        return true;
    }

    void reencodeEntity(const std::string& hash, const std::string& enc,
                        const std::string& base, const std::string& data) override
    {
        begin();
        try {
            reencodeRow(hash, enc, base, data);
            commit();
        }
        catch (...) {
            rollback();
            throw;
        }
    }

    void retypeEntity(const std::string& hash, const std::string& kind,
                      const std::string& tier) override
    {
        auto s = prepare("UPDATE entity SET kind=?,tier=? WHERE hash=?");
        bindText(s, 1, kind);
        bindText(s, 2, tier);
        bindHash(s, 3, hash);
        step(s);
    }

    void resayEntity(const std::string& hash, const std::string& enc, const std::string& data,
                     int64_t size) override
    {
        begin();
        try {
            reencodeRow(hash, enc, std::string(), data, size);
            commit();
        }
        catch (...) {
            rollback();
            throw;
        }
    }

    /// reencodeEntity() inside the caller's transaction; as long as it was
    /// where `resized` is below 0.
    void reencodeRow(const std::string& hash, const std::string& enc,
                     const std::string& base, const std::string& data, int64_t resized = -1)
    {
        {
            // Delete and insert, not update (sec 27.54, F6): a row shrunk
            // in place leaves its leaf page mostly empty, and SQLite merges
            // a leaf only under a third full; the new row goes with the
            // other new ones at the end.
            auto s = prepare("SELECT kind,tier,size FROM entity WHERE hash=?");
            bindHash(s, 1, hash);
            if (!stepRow(s)) {
                sqlite3_reset(s);
                return;
            }
            const std::string kind = text(s, 0);
            const std::string tier = text(s, 1);
            const sqlite3_int64 size = resized < 0 ? sqlite3_column_int64(s, 2) : resized;
            sqlite3_reset(s);
            s = prepare("DELETE FROM entity WHERE hash=?");
            bindHash(s, 1, hash);
            step(s);
            s = prepare("INSERT INTO entity(hash,kind,enc,base,tier,size,data)"
                        " VALUES(?,?,?,?,?,?,?)");
            bindHash(s, 1, hash);
            bindText(s, 2, kind);
            bindText(s, 3, enc);
            bindHash(s, 4, base);
            bindText(s, 5, tier);
            sqlite3_bind_int64(s, 6, size);
            sqlite3_bind_blob(s, 7, data.data(), static_cast<int>(data.size()), SQLITE_TRANSIENT);
            step(s);
            s = prepare("DELETE FROM ref WHERE entity=? AND role='base'");
            bindHash(s, 1, hash);
            step(s);
            if (enc == "delta" && !base.empty())
                insertRef(hash, LogRef {base, "base", ""}, 1 << 30);
        }
    }

    /// `bytes` as a full entity's row holds them: zstd at level 3 past 128
    /// bytes where that is smaller, else raw.
    static void encodeFull(const std::string& bytes, std::string& enc, std::string& data)
    {
        enc = "raw";
        data = bytes;
#ifdef FC_HAVE_ZSTD
        if (bytes.size() > 128) {
            std::string packed(ZSTD_compressBound(bytes.size()), '\0');
            size_t n = ZSTD_compress(packed.data(), packed.size(), bytes.data(), bytes.size(), 3);
            if (!ZSTD_isError(n) && n < bytes.size()) {
                packed.resize(n);
                data = std::move(packed);
                enc = "zstd";
            }
        }
#endif
    }

    void addRef(const std::string& entity, const LogRef& r) override
    {
        auto s = prepare("SELECT COALESCE(MAX(seq),-1)+1 FROM ref WHERE entity=? AND role<>'base'");
        bindHash(s, 1, entity);
        int seq = 0;
        if (stepRow(s))
            seq = sqlite3_column_int(s, 0);
        sqlite3_reset(s);
        insertRef(entity, r, seq);
    }

    std::vector<std::string> entitiesStoredAs(const std::string& enc) override
    {
        auto s = prepare("SELECT hash FROM entity WHERE enc=? ORDER BY hash");
        bindText(s, 1, enc);
        std::vector<std::string> out;
        while (stepRow(s))
            out.push_back(columnHash(s, 0));
        sqlite3_reset(s);
        return out;
    }

    std::vector<std::string> basedOn(const std::string& hash) override
    {
        auto s = prepare("SELECT entity FROM ref WHERE target=? AND role='base'");
        bindHash(s, 1, hash);
        std::vector<std::string> out;
        while (stepRow(s))
            out.push_back(columnHash(s, 0));
        sqlite3_reset(s);
        return out;
    }

    LogTransaction readTransaction(sqlite3_stmt* s)
    {
        LogTransaction t;
        t.seq = sqlite3_column_int64(s, 0);
        t.parent = sqlite3_column_int64(s, 1);
        t.id = sqlite3_column_int(s, 2);
        t.kind = text(s, 3);
        t.origin = text(s, 4);
        t.name = text(s, 5);
        t.time = sqlite3_column_double(s, 6);
        t.script = columnScript(s, 7);
        t.session = sqlite3_column_int64(s, 8);
        t.inverts = sqlite3_column_int64(s, 9);
        t.branch = sqlite3_column_int64(s, 10);
        t.mergeFrom = sqlite3_column_int64(s, 11);
        t.ordinal = sqlite3_column_int64(s, 12);
        t.group = sqlite3_column_int64(s, 13);
        t.view = text(s, 14);
        return t;
    }

    std::vector<LogTransaction> transactions(int64_t from, int limit) override
    {
        auto s = prepare("SELECT " + txnColumns() + " FROM txn WHERE seq>=? ORDER BY seq LIMIT ?");
        sqlite3_bind_int64(s, 1, from);
        sqlite3_bind_int(s, 2, limit > 0 ? limit : -1);
        std::vector<LogTransaction> out;
        while (stepRow(s))
            out.push_back(readTransaction(s));
        sqlite3_reset(s);
        return out;
    }

    // The parent chain from a head, as a CTE the queries below share: the
    // head, then each row's parent, down to `from`.
#define FC_TXN_CHAIN                                                                   \
    "WITH RECURSIVE chain(seq) AS (SELECT ?1 UNION ALL SELECT t.parent FROM txn t"     \
    " JOIN chain c ON t.seq=c.seq WHERE t.parent>0 AND t.parent>=?2) "

    std::vector<LogTransaction> chain(int64_t head, int64_t from) override
    {
        auto s = prepare(FC_TXN_CHAIN "SELECT " + txnColumns()
                         + " FROM txn WHERE seq IN (SELECT seq FROM chain) AND seq>=?2 ORDER BY seq");
        sqlite3_bind_int64(s, 1, head);
        sqlite3_bind_int64(s, 2, from);
        std::vector<LogTransaction> out;
        while (stepRow(s))
            out.push_back(readTransaction(s));
        sqlite3_reset(s);
        return out;
    }

    std::vector<LogTransaction> history(int64_t head) override
    {
        // Both edges of each row reached, one recursive term: `e.k` picks
        // the edge. UNION, not UNION ALL -- a merge and the branch it took
        // reach the fork twice.
        auto s = prepare("WITH RECURSIVE hist(seq) AS (SELECT ?1 UNION"
                         " SELECT CASE e.k WHEN 0 THEN t.parent ELSE t.merge_from END"
                         " FROM txn t JOIN hist h ON t.seq=h.seq,"
                         " (SELECT 0 AS k UNION ALL SELECT 1) e"
                         " WHERE CASE e.k WHEN 0 THEN t.parent ELSE t.merge_from END>0) "
                         "SELECT " + txnColumns()
                         + " FROM txn WHERE seq IN (SELECT seq FROM hist) ORDER BY seq");
        sqlite3_bind_int64(s, 1, head);
        std::vector<LogTransaction> out;
        while (stepRow(s))
            out.push_back(readTransaction(s));
        sqlite3_reset(s);
        return out;
    }

    std::vector<LogRowHead> rowHeads(int64_t from) override
    {
        // a record has no op (rowsWithOps); `op` is keyed by its txn
        auto s = prepare("SELECT t.seq,t.parent,t.merge_from,t.branch,t.session,"
                         "t.kind='login',NOT EXISTS(SELECT 1 FROM op o WHERE o.txn=t.seq)"
                         " FROM txn t WHERE t.seq>=? ORDER BY t.seq");
        sqlite3_bind_int64(s, 1, from);
        std::vector<LogRowHead> out;
        while (stepRow(s)) {
            LogRowHead h;
            h.seq = sqlite3_column_int64(s, 0);
            h.parent = sqlite3_column_int64(s, 1);
            h.mergeFrom = sqlite3_column_int64(s, 2);
            h.branch = sqlite3_column_int64(s, 3);
            h.session = sqlite3_column_int64(s, 4);
            h.login = sqlite3_column_int(s, 5) != 0;
            h.record = sqlite3_column_int(s, 6) != 0;
            out.push_back(h);
        }
        sqlite3_reset(s);
        return out;
    }

    std::vector<LogTransaction> transactionsBetween(int64_t first, int64_t last,
                                                    bool withScript) override
    {
        // the script column read only when asked: a row's script is the
        // one text that can be long
        // the columns every read takes, the view among them (register 649)
        std::string columns = txnColumns();
        if (!withScript)
            columns.replace(columns.find("script"), 6, "NULL");
        auto s = prepare("SELECT " + columns + " FROM txn WHERE seq>=? AND seq<=? ORDER BY seq");
        sqlite3_bind_int64(s, 1, first);
        sqlite3_bind_int64(s, 2, last);
        std::vector<LogTransaction> out;
        while (stepRow(s))
            out.push_back(readTransaction(s));
        sqlite3_reset(s);
        return out;
    }

    std::vector<int64_t> chainSeqs(int64_t head, int64_t from) override
    {
        auto s = prepare(FC_TXN_CHAIN
                         "SELECT seq FROM txn WHERE seq IN (SELECT seq FROM chain)"
                         " AND seq>=?2 ORDER BY seq");
        sqlite3_bind_int64(s, 1, head);
        sqlite3_bind_int64(s, 2, from);
        std::vector<int64_t> out;
        while (stepRow(s))
            out.push_back(sqlite3_column_int64(s, 0));
        sqlite3_reset(s);
        return out;
    }

    std::vector<int64_t> invertedBy(int64_t seq) override
    {
        auto s = prepare("SELECT seq FROM txn WHERE inverts=? ORDER BY seq");
        sqlite3_bind_int64(s, 1, seq);
        std::vector<int64_t> out;
        while (stepRow(s))
            out.push_back(sqlite3_column_int64(s, 0));
        sqlite3_reset(s);
        return out;
    }

    std::string script(int64_t seq) override
    {
        auto s = prepare("SELECT script FROM txn WHERE seq=?");
        sqlite3_bind_int64(s, 1, seq);
        std::string out;
        if (stepRow(s))
            out = columnScript(s, 0);
        sqlite3_reset(s);
        return out;
    }

    void setGroup(const std::vector<int64_t>& seqs, int64_t group) override
    {
        auto s = prepare("UPDATE txn SET grp=? WHERE seq=?");
        for (int64_t seq : seqs) {
            sqlite3_bind_int64(s, 1, group);
            sqlite3_bind_int64(s, 2, seq);
            step(s);
            sqlite3_reset(s);
        }
    }

    std::vector<int64_t> rowsWithOps(int64_t from) override
    {
        auto s = prepare("SELECT DISTINCT txn FROM op WHERE txn>=? ORDER BY txn");
        sqlite3_bind_int64(s, 1, from);
        std::vector<int64_t> out;
        while (stepRow(s))
            out.push_back(sqlite3_column_int64(s, 0));
        sqlite3_reset(s);
        return out;
    }

    std::vector<LogRowObject> rowObjects(int64_t from) override
    {
        return rowObjectsBetween(from, INT64_MAX);
    }

    std::vector<int64_t> rowsTouching(const std::vector<long>& cids) override
    {
        // by the op_container index, one lookup an object; in chunks, well
        // under SQLite's bound on parameters
        std::set<int64_t> found;
        constexpr std::size_t Chunk = 500;
        for (std::size_t at = 0; at < cids.size(); at += Chunk) {
            const std::size_t n = std::min(Chunk, cids.size() - at);
            std::string sql = "SELECT DISTINCT txn FROM op WHERE ckind IN ('obj','view') AND cid IN (";
            for (std::size_t i = 0; i < n; ++i)
                sql += i ? ",?" : "?";
            sql += ")";
            Statement s(db, sql);
            for (std::size_t i = 0; i < n; ++i)
                sqlite3_bind_int64(s.stmt, static_cast<int>(i) + 1, cids[at + i]);
            while (stepRow(s.stmt))
                found.insert(sqlite3_column_int64(s.stmt, 0));
        }
        return {found.begin(), found.end()};
    }

    std::vector<LogRowObject> rowObjectsBetween(int64_t first, int64_t last) override
    {
        auto s = prepare("SELECT txn,ckind,cid,MAX(cname),MIN(idx) AS first FROM op"
                         " WHERE txn>=? AND txn<=? AND ckind IN ('obj','view')"
                         " GROUP BY txn,ckind,cid ORDER BY txn,first");
        sqlite3_bind_int64(s, 1, first);
        sqlite3_bind_int64(s, 2, last);
        std::vector<LogRowObject> out;
        while (stepRow(s)) {
            LogRowObject o;
            o.txn = sqlite3_column_int64(s, 0);
            o.ckind = text(s, 1);
            o.cid = static_cast<long>(sqlite3_column_int64(s, 2));
            o.cname = text(s, 3);
            out.push_back(std::move(o));
        }
        sqlite3_reset(s);
        return out;
    }

    std::vector<LogOp> ops(int64_t txn) override
    {
        auto s = prepare("SELECT idx,op,ckind,cid,cname,ctype,prop,ptype,meta,vbefore,vafter,"
                         "derived,touched FROM op WHERE txn=? ORDER BY idx");
        sqlite3_bind_int64(s, 1, txn);
        std::vector<LogOp> out;
        while (stepRow(s))
            out.push_back(readOp(s, txn));
        sqlite3_reset(s);
        return out;
    }

    std::vector<LogOp> objectSets(int64_t txn) override
    {
        // an empty value is stored as empty text (bindHash): its length 0
        auto s = prepare("SELECT idx,op,ckind,cid,cname,ctype,prop,ptype,meta,vbefore,vafter,"
                         "derived,touched FROM op WHERE txn=? AND op='set' AND ckind='obj'"
                         " AND IFNULL(length(vafter),0)>0 ORDER BY idx");
        sqlite3_bind_int64(s, 1, txn);
        std::vector<LogOp> out;
        while (stepRow(s))
            out.push_back(readOp(s, txn));
        sqlite3_reset(s);
        return out;
    }

    /// An op from a row of "SELECT idx,op,ckind,cid,cname,ctype,prop,ptype,
    /// meta,vbefore,vafter,derived,touched"
    LogOp readOp(sqlite3_stmt* s, int64_t txn)
    {
        LogOp o;
        o.txn = txn;
        o.idx = sqlite3_column_int(s, 0);
        o.op = text(s, 1);
        o.ckind = text(s, 2);
        o.cid = static_cast<long>(sqlite3_column_int64(s, 3));
        o.cname = text(s, 4);
        o.ctype = columnName(s, 5);
        o.prop = columnName(s, 6);
        o.ptype = columnName(s, 7);
        o.meta = text(s, 8);
        o.vbefore = columnHash(s, 9);
        o.vafter = columnHash(s, 10);
        o.derived = sqlite3_column_int(s, 11) == OpDerived;
        o.followed = sqlite3_column_int(s, 11) == OpFollowed;
        o.touched = sqlite3_column_type(s, 12) == SQLITE_NULL ? -1 : sqlite3_column_int(s, 12);
        return o;
    }

    std::vector<LogOpOwner> opOwners(int64_t txn) override
    {
        // an empty value is stored as empty text (bindHash): its length 0
        auto s = prepare("SELECT ckind,cid,MAX(cname),MAX(ctype),COUNT(*),"
                         "SUM(op='create'),SUM(op='remove'),"
                         "SUM(op='set' AND (IFNULL(length(vbefore),0)=0)"
                         " <> (IFNULL(length(vafter),0)=0)),"
                         "MIN(idx) AS first FROM op WHERE txn=? GROUP BY ckind,cid ORDER BY first");
        sqlite3_bind_int64(s, 1, txn);
        std::vector<LogOpOwner> out;
        while (stepRow(s)) {
            LogOpOwner o;
            o.ckind = text(s, 0);
            o.cid = static_cast<long>(sqlite3_column_int64(s, 1));
            o.cname = text(s, 2);
            o.ctype = columnName(s, 3);
            o.ops = sqlite3_column_int(s, 4);
            o.creates = sqlite3_column_int(s, 5);
            o.removes = sqlite3_column_int(s, 6);
            o.oneSided = sqlite3_column_int(s, 7);
            o.first = sqlite3_column_int(s, 8);
            out.push_back(std::move(o));
        }
        sqlite3_reset(s);
        return out;
    }

    std::vector<LogOp> containerOps(int64_t txn, const std::string& ckind, long cid, int offset,
                                    int limit) override
    {
        auto s = prepare("SELECT idx,op,ckind,cid,cname,ctype,prop,ptype,meta,vbefore,vafter,"
                         "derived,touched FROM op WHERE txn=? AND ckind=? AND cid=?"
                         " AND op NOT IN ('create','remove') ORDER BY idx LIMIT ? OFFSET ?");
        sqlite3_bind_int64(s, 1, txn);
        bindText(s, 2, ckind);
        sqlite3_bind_int64(s, 3, cid);
        sqlite3_bind_int(s, 4, limit);
        sqlite3_bind_int(s, 5, offset);
        std::vector<LogOp> out;
        while (stepRow(s))
            out.push_back(readOp(s, txn));
        sqlite3_reset(s);
        return out;
    }

    bool findOp(int64_t txn, const std::string& ckind, long cid, const std::string& prop,
                LogOp& op) override
    {
        int64_t propId = 0;
        if (!findName(prop, propId))
            return false;   // no op names it
        // by the op_container index: (cid, prop)
        auto s = prepare("SELECT idx,op,ckind,cid,cname,ctype,prop,ptype,meta,vbefore,vafter,"
                         "derived,touched FROM op WHERE cid=? AND prop=? AND txn=? AND ckind=?"
                         " ORDER BY idx LIMIT 1");
        sqlite3_bind_int64(s, 1, cid);
        sqlite3_bind_int64(s, 2, propId);
        sqlite3_bind_int64(s, 3, txn);
        bindText(s, 4, ckind);
        const bool found = stepRow(s);
        if (found)
            op = readOp(s, txn);
        sqlite3_reset(s);
        return found;
    }

    bool lastOpOn(const std::string& ckind, long cid, const std::string& prop, int64_t after,
                  int64_t head, LogOp& o) override
    {
        int64_t propId = 0;
        if (!findName(prop, propId))
            return false;   // no op names it
        sqlite3_stmt* s = nullptr;
        if (head > 0) {
            s = prepare(FC_TXN_CHAIN
                        "SELECT txn,idx FROM op WHERE cid=?3 AND prop=?4 AND ckind=?5 AND txn>=?2"
                        " AND txn IN (SELECT seq FROM chain) ORDER BY txn DESC, idx DESC LIMIT 1");
            sqlite3_bind_int64(s, 1, head);
            sqlite3_bind_int64(s, 2, after + 1);
        }
        else {
            s = prepare("SELECT txn,idx FROM op WHERE cid=?3 AND prop=?4 AND ckind=?5 AND txn>=?2"
                        " ORDER BY txn DESC, idx DESC LIMIT 1");
            sqlite3_bind_int64(s, 2, after + 1);
        }
        sqlite3_bind_int64(s, 3, cid);
        sqlite3_bind_int64(s, 4, propId);
        bindText(s, 5, ckind);
        if (!stepRow(s)) {
            sqlite3_reset(s);
            return false;
        }
        int64_t txn = sqlite3_column_int64(s, 0);
        int idx = sqlite3_column_int(s, 1);
        sqlite3_reset(s);
        return getOp(txn, idx, o);
    }

    bool getOp(int64_t txn, int idx, LogOp& o) override
    {
        auto s = prepare("SELECT op,ckind,cid,cname,ctype,prop,ptype,meta,vbefore,vafter,derived,"
                         "touched FROM op WHERE txn=? AND idx=?");
        sqlite3_bind_int64(s, 1, txn);
        sqlite3_bind_int(s, 2, idx);
        if (!stepRow(s)) {
            sqlite3_reset(s);
            return false;
        }
        o.txn = txn;
        o.idx = idx;
        o.op = text(s, 0);
        o.ckind = text(s, 1);
        o.cid = static_cast<long>(sqlite3_column_int64(s, 2));
        o.cname = text(s, 3);
        o.ctype = columnName(s, 4);
        o.prop = columnName(s, 5);
        o.ptype = columnName(s, 6);
        o.meta = text(s, 7);
        o.vbefore = columnHash(s, 8);
        o.vafter = columnHash(s, 9);
        o.derived = sqlite3_column_int(s, 10) == OpDerived;
        o.followed = sqlite3_column_int(s, 10) == OpFollowed;
        o.touched = sqlite3_column_type(s, 11) == SQLITE_NULL ? -1 : sqlite3_column_int(s, 11);
        sqlite3_reset(s);
        return true;
    }

    int64_t lastSeq() override
    {
        auto s = prepare("SELECT MAX(seq) FROM txn");
        int64_t seq = 0;
        if (stepRow(s))
            seq = sqlite3_column_int64(s, 0);
        sqlite3_reset(s);
        // A row removed at the tip keeps its number taken (sec 39, S2):
        // txn.inverts, merge_from and version.seq name rows by it.
        return std::max(seq, seqCounter());
    }

    int64_t seqCounter()
    {
        const std::string counter = getMeta("seq_counter");
        return counter.empty() ? 0 : std::atoll(counter.c_str());
    }

    /// Before rows are deleted: the newest number stays taken.
    void keepSeqCounter()
    {
        const int64_t last = lastSeq();
        if (last > seqCounter())
            setMeta("seq_counter", std::to_string(last));
    }

    long maxObjectId() override
    {
        auto s = prepare("SELECT MAX(cid) FROM op");
        long id = 0;
        if (stepRow(s))
            id = static_cast<long>(sqlite3_column_int64(s, 0));
        sqlite3_reset(s);
        return id;
    }

    std::vector<std::pair<long, std::string>> objectNames() override
    {
        std::vector<std::pair<long, std::string>> out;
        auto read = [&](sqlite3_stmt* s) {
            while (stepRow(s))
                out.emplace_back(static_cast<long>(sqlite3_column_int64(s, 0)), text(s, 1));
            sqlite3_reset(s);
        };
        read(prepare("SELECT cid, name FROM objname"));
        read(prepare("SELECT cid, cname FROM op WHERE op='create' AND ckind='obj'"
                     " AND cname<>'' ORDER BY txn DESC, idx DESC"));
        return out;
    }

    std::vector<std::pair<long, std::string>> objectUids() override
    {
        std::vector<std::pair<long, std::string>> out;
        auto read = [&](sqlite3_stmt* s) {
            while (stepRow(s))
                out.emplace_back(static_cast<long>(sqlite3_column_int64(s, 0)), text(s, 1));
            sqlite3_reset(s);
        };
        read(prepare("SELECT cid, uid FROM objuid"));
        read(prepare("SELECT cid, json_extract(meta, '$.uid') FROM op WHERE op IN ('create','remove')"
                     " AND ckind='obj' AND json_valid(meta) AND json_extract(meta, '$.uid')<>''"
                     " ORDER BY txn DESC, idx DESC"));
        return out;
    }

    void addObjectUids(const std::vector<std::pair<long, std::string>>& uids) override
    {
        batch([&]() {
            auto s = prepare("INSERT OR IGNORE INTO objuid(cid, uid) VALUES(?, ?)");
            for (const auto& u : uids) {
                sqlite3_bind_int64(s, 1, u.first);
                bindText(s, 2, u.second);
                step(s);
            }
        });
    }

    void addObjectNames(const std::vector<std::pair<long, std::string>>& names) override
    {
        batch([&]() {
            auto s = prepare("INSERT OR IGNORE INTO objname(cid, name) VALUES(?, ?)");
            for (const auto& n : names) {
                sqlite3_bind_int64(s, 1, n.first);
                bindText(s, 2, n.second);
                step(s);
            }
        });
    }

    std::vector<std::pair<long, long>> lastGeoIds() override
    {
        std::vector<std::pair<long, long>> out;
        auto s = prepare("SELECT cid, id FROM lastgeoid");
        while (stepRow(s))
            out.emplace_back(static_cast<long>(sqlite3_column_int64(s, 0)),
                             static_cast<long>(sqlite3_column_int64(s, 1)));
        sqlite3_reset(s);
        return out;
    }

    void addLastGeoIds(const std::vector<std::pair<long, long>>& ids) override
    {
        batch([&]() {
            auto s = prepare("INSERT INTO lastgeoid(cid, id) VALUES(?, ?)"
                             " ON CONFLICT(cid) DO UPDATE SET id=MAX(id, excluded.id)");
            for (const auto& n : ids) {
                sqlite3_bind_int64(s, 1, n.first);
                sqlite3_bind_int64(s, 2, n.second);
                step(s);
            }
        });
    }

    std::vector<std::tuple<long, int, long>> objectCounts() override
    {
        std::vector<std::tuple<long, int, long>> out;
        // a copy read as it is, written before the table was (setUp())
        if (!hasTable("objcount"))
            return out;
        auto s = prepare("SELECT cid, kind, last FROM objcount");
        while (stepRow(s))
            out.emplace_back(static_cast<long>(sqlite3_column_int64(s, 0)),
                             sqlite3_column_int(s, 1),
                             static_cast<long>(sqlite3_column_int64(s, 2)));
        sqlite3_reset(s);
        return out;
    }

    void addObjectCounts(const std::vector<std::tuple<long, int, long>>& counts) override
    {
        if (counts.empty())
            return;
        batch([&]() {
            auto s = prepare("INSERT INTO objcount(cid, kind, last) VALUES(?, ?, ?)"
                             " ON CONFLICT(cid, kind) DO UPDATE SET last=MAX(last, excluded.last)");
            for (const auto& c : counts) {
                sqlite3_bind_int64(s, 1, std::get<0>(c));
                sqlite3_bind_int(s, 2, std::get<1>(c));
                sqlite3_bind_int64(s, 3, std::get<2>(c));
                step(s);
            }
        });
    }

    std::vector<long> objectIdsInOps() override
    {
        std::vector<long> out;
        auto s = prepare("SELECT DISTINCT cid FROM op WHERE ckind='obj'");
        while (stepRow(s))
            out.push_back(static_cast<long>(sqlite3_column_int64(s, 0)));
        sqlite3_reset(s);
        return out;
    }

    bool keepValue(const LogKept& kept) override
    {
        // Kept again: as it was, but the host's keep makes it the host's
        auto s = prepare("INSERT INTO keepvalue(hash,cid,prop,seq,kind,name) VALUES(?,?,?,?,?,?)"
                         " ON CONFLICT(hash) DO UPDATE SET kind='', name=''"
                         " WHERE excluded.kind='' AND keepvalue.kind<>''");
        bindHash(s, 1, kept.hash);
        sqlite3_bind_int64(s, 2, kept.cid);
        bindText(s, 3, kept.prop);
        sqlite3_bind_int64(s, 4, kept.seq);
        bindText(s, 5, kept.kind);
        bindText(s, 6, kept.kind.empty() ? std::string() : kept.name);
        step(s);
        return sqlite3_changes(db) > 0;
    }

    bool releaseValue(const std::string& hash) override
    {
        auto s = prepare("DELETE FROM keepvalue WHERE hash=?");
        bindHash(s, 1, hash);
        step(s);
        return sqlite3_changes(db) > 0;
    }

    std::vector<LogKept> keptValues() override
    {
        auto s = prepare("SELECT hash,cid,prop,seq,kind,name FROM keepvalue"
                         " ORDER BY seq, cid, prop");
        std::vector<LogKept> out;
        while (stepRow(s)) {
            LogKept kept;
            kept.hash = columnHash(s, 0);
            kept.cid = static_cast<long>(sqlite3_column_int64(s, 1));
            kept.prop = text(s, 2);
            kept.seq = sqlite3_column_int64(s, 3);
            kept.kind = text(s, 4);
            kept.name = text(s, 5);
            out.push_back(std::move(kept));
        }
        sqlite3_reset(s);
        return out;
    }

    std::vector<LogAccess> accesses() override
    {
        auto s = prepare("SELECT kind, name, branch, write, from_seq, from_version, made"
                         " FROM access ORDER BY branch, kind, name");
        std::vector<LogAccess> out;
        while (stepRow(s)) {
            LogAccess a;
            a.kind = text(s, 0);
            a.name = text(s, 1);
            a.branch = sqlite3_column_int64(s, 2);
            a.write = sqlite3_column_int(s, 3) != 0;
            a.fromSeq = sqlite3_column_int64(s, 4);
            a.fromVersion = sqlite3_column_int64(s, 5);
            a.made = sqlite3_column_int(s, 6) != 0;
            out.push_back(std::move(a));
        }
        sqlite3_reset(s);
        return out;
    }

    void setAccess(const LogAccess& a) override
    {
        auto s = prepare("INSERT OR REPLACE INTO access(kind, name, branch, write, from_seq,"
                         " from_version, made) VALUES(?,?,?,?,?,?,?)");
        bindText(s, 1, a.kind);
        bindText(s, 2, a.name);
        sqlite3_bind_int64(s, 3, a.branch);
        sqlite3_bind_int(s, 4, a.write ? 1 : 0);
        sqlite3_bind_int64(s, 5, a.fromSeq);
        sqlite3_bind_int64(s, 6, a.fromVersion);
        sqlite3_bind_int(s, 7, a.made ? 1 : 0);
        step(s);
    }

    bool clearAccess(const std::string& kind, const std::string& name, int64_t branch) override
    {
        auto s = prepare("DELETE FROM access WHERE kind=? AND name=? AND branch=?");
        bindText(s, 1, kind);
        bindText(s, 2, name);
        sqlite3_bind_int64(s, 3, branch);
        step(s);
        return sqlite3_changes(db) > 0;
    }

    std::vector<LogMergeRequest> mergeRequests() override
    {
        auto s = prepare("SELECT id, source, target, kind, name, note, created, state, closed,"
                         " closed_kind, closed_name, result FROM mergerequest ORDER BY id");
        std::vector<LogMergeRequest> out;
        while (stepRow(s)) {
            LogMergeRequest r;
            r.id = sqlite3_column_int64(s, 0);
            r.source = sqlite3_column_int64(s, 1);
            r.target = sqlite3_column_int64(s, 2);
            r.kind = text(s, 3);
            r.name = text(s, 4);
            r.note = text(s, 5);
            r.created = sqlite3_column_double(s, 6);
            r.state = text(s, 7);
            r.closed = sqlite3_column_double(s, 8);
            r.closedKind = text(s, 9);
            r.closedName = text(s, 10);
            r.result = sqlite3_column_int64(s, 11);
            out.push_back(std::move(r));
        }
        sqlite3_reset(s);
        return out;
    }

    int64_t addMergeRequest(LogMergeRequest& r) override
    {
        auto s = prepare("INSERT INTO mergerequest(source, target, kind, name, note, created,"
                         " state) VALUES(?,?,?,?,?,?,?)");
        sqlite3_bind_int64(s, 1, r.source);
        sqlite3_bind_int64(s, 2, r.target);
        bindText(s, 3, r.kind);
        bindText(s, 4, r.name);
        bindText(s, 5, r.note);
        sqlite3_bind_double(s, 6, r.created);
        bindText(s, 7, r.state);
        step(s);
        r.id = sqlite3_last_insert_rowid(db);
        return r.id;
    }

    bool updateMergeRequest(const LogMergeRequest& r) override
    {
        auto s = prepare("UPDATE mergerequest SET state=?, closed=?, closed_kind=?,"
                         " closed_name=?, result=?, note=? WHERE id=?");
        bindText(s, 1, r.state);
        sqlite3_bind_double(s, 2, r.closed);
        bindText(s, 3, r.closedKind);
        bindText(s, 4, r.closedName);
        sqlite3_bind_int64(s, 5, r.result);
        bindText(s, 6, r.note);
        sqlite3_bind_int64(s, 7, r.id);
        step(s);
        return sqlite3_changes(db) > 0;
    }

    void keepObject(long cid, bool keep) override
    {
        auto s = prepare(keep ? "INSERT OR IGNORE INTO keepobject(cid) VALUES(?)"
                              : "DELETE FROM keepobject WHERE cid=?");
        sqlite3_bind_int64(s, 1, cid);
        step(s);
    }

    std::vector<long> keptObjects() override
    {
        auto s = prepare("SELECT cid FROM keepobject ORDER BY cid");
        std::vector<long> out;
        while (stepRow(s))
            out.push_back(static_cast<long>(sqlite3_column_int64(s, 0)));
        sqlite3_reset(s);
        return out;
    }

    std::vector<std::pair<int64_t, std::string>> valuesOf(long cid,
                                                          const std::string& prop) override
    {
        std::vector<std::pair<int64_t, std::string>> out;
        int64_t propId = 0;
        if (!findName(prop, propId))
            return out;
        auto s = prepare("SELECT txn,vafter FROM op WHERE cid=? AND prop=? AND ckind='obj'"
                         " AND op='set' ORDER BY txn, idx");
        sqlite3_bind_int64(s, 1, cid);
        sqlite3_bind_int64(s, 2, propId);
        while (stepRow(s)) {
            const int64_t txn = sqlite3_column_int64(s, 0);
            if (!out.empty() && out.back().first == txn)
                out.back().second = columnHash(s, 1);
            else
                out.emplace_back(txn, columnHash(s, 1));
        }
        sqlite3_reset(s);
        return out;
    }

    std::vector<std::string> derivedPropsOf(long cid) override
    {
        auto s = prepare("SELECT DISTINCT prop FROM op WHERE cid=? AND ckind='obj' AND op='set'"
                         " AND derived=?");
        sqlite3_bind_int64(s, 1, cid);
        sqlite3_bind_int(s, 2, OpDerived);
        std::vector<std::string> out;
        while (stepRow(s))
            out.push_back(columnName(s, 0));
        sqlite3_reset(s);
        // By name, as before the names were ids.
        std::sort(out.begin(), out.end());
        return out;
    }

    void removeObjectState(const std::vector<long>& ids) override
    {
        batch([&]() {
            auto names = prepare("DELETE FROM objname WHERE cid=?");
            auto geo = prepare("DELETE FROM lastgeoid WHERE cid=?");
            auto uids = prepare("DELETE FROM objuid WHERE cid=?");
            auto counts = prepare("DELETE FROM objcount WHERE cid=?");
            for (long id : ids) {
                for (auto s : {names, geo, uids, counts}) {
                    sqlite3_bind_int64(s, 1, id);
                    step(s);
                }
            }
        });
    }

    void addStrings(const std::vector<LogString>& strings) override
    {
        if (strings.empty())
            return;
        batch([&]() {
            auto s = prepare("INSERT OR IGNORE INTO strtable(id, flags, sids, data, postfix)"
                             " VALUES(?, ?, ?, ?, ?)");
            for (const auto& str : strings) {
                sqlite3_bind_int64(s, 1, str.id);
                sqlite3_bind_int(s, 2, str.flags);
                bindText(s, 3, str.sids);
                sqlite3_bind_blob(s, 4, str.data.data(), static_cast<int>(str.data.size()),
                                  SQLITE_TRANSIENT);
                sqlite3_bind_blob(s, 5, str.postfix.data(),
                                  static_cast<int>(str.postfix.size()), SQLITE_TRANSIENT);
                step(s);
            }
        });
    }

    std::vector<LogString> strings(const std::vector<long>& ids) override
    {
        std::vector<LogString> out;
        auto blob = [](sqlite3_stmt* s, int col) {
            const void* p = sqlite3_column_blob(s, col);
            const int n = sqlite3_column_bytes(s, col);
            return p ? std::string(static_cast<const char*>(p), static_cast<std::size_t>(n))
                     : std::string();
        };
        auto read = [&](sqlite3_stmt* s) {
            while (stepRow(s)) {
                LogString str;
                str.id = static_cast<long>(sqlite3_column_int64(s, 0));
                str.flags = sqlite3_column_int(s, 1);
                str.sids = text(s, 2);
                str.data = blob(s, 3);
                str.postfix = blob(s, 4);
                out.push_back(std::move(str));
            }
            sqlite3_reset(s);
        };
        if (ids.empty()) {
            read(prepare("SELECT id, flags, sids, data, postfix FROM strtable ORDER BY id"));
            return out;
        }
        std::vector<long> sorted(ids);
        std::sort(sorted.begin(), sorted.end());
        auto s = prepare("SELECT id, flags, sids, data, postfix FROM strtable WHERE id=?");
        for (long id : sorted) {
            sqlite3_bind_int64(s, 1, id);
            read(s);
        }
        return out;
    }

    std::vector<long> stringIds() override
    {
        std::vector<long> out;
        auto s = prepare("SELECT id FROM strtable ORDER BY id");
        while (stepRow(s))
            out.push_back(static_cast<long>(sqlite3_column_int64(s, 0)));
        sqlite3_reset(s);
        return out;
    }

    void removeStrings(const std::vector<long>& ids) override
    {
        if (ids.empty())
            return;
        batch([&]() {
            auto s = prepare("DELETE FROM strtable WHERE id=?");
            for (long id : ids) {
                sqlite3_bind_int64(s, 1, id);
                step(s);
            }
        });
    }

    void clearStrings() override
    {
        exec("DELETE FROM strtable");
    }

    void dropIndexes() override
    {
        for (const char* index : Indexes) {
            const std::string def = index;
            exec("DROP INDEX IF EXISTS " + def.substr(0, def.find(" ON ")));
        }
    }

    size_t rewriteTexts(const std::function<std::string(const std::string&)>& change) override
    {
        static const char* const columns[][3] = {
            {"txn", "seq", "name"}, {"txn", "seq", "script"}, {"meta", "key", "value"}};
        size_t written = 0;
        begin();
        try {
            for (const auto& c : columns) {
                const std::string table = c[0], key = c[1], column = c[2];
                struct Changed
                {
                    std::string key, text;
                    char tag;
                };
                std::vector<Changed> changed;
                // A longer script is stored packed (bindScript)
                const bool script = column == "script";
                auto s = prepare(("SELECT " + key + "," + column + " FROM " + table + " WHERE instr("
                                  + column + ",'/') OR instr(" + column + ",char(92))"
                                  + (script ? " OR typeof(script)='blob'" : "")).c_str());
                while (stepRow(s)) {
                    char tag = 0;
                    std::string was;
                    try {
                        was = script ? columnPayload(s, 1, tag) : text(s, 1);
                    }
                    catch (const Base::Exception& e) {
                        // One damaged row does not keep the history out of the file
                        FC_WARN("row " << text(s, 0) << " is left as it is: " << e.what());
                        continue;
                    }
                    std::string is = change(was);
                    if (is != was)
                        changed.push_back({text(s, 0), std::move(is), tag});
                }
                sqlite3_reset(s);
                for (auto& r : changed) {
                    // The key as the text it was read as: SQLite takes it for the
                    // number a row's is
                    s = prepare(("UPDATE " + table + " SET " + column + "=? WHERE " + key
                                 + "=?").c_str());
                    if (script)
                        bindPayload(s, 1, r.tag, std::move(r.text));
                    else
                        bindText(s, 1, r.text);
                    bindText(s, 2, r.key);
                    step(s);
                }
                written += changed.size();
            }
            commit();
        }
        catch (...) {
            rollback();
            throw;
        }
        return written;
    }

    void addStringRefs(const std::string& owner,
                       const std::vector<std::pair<long, long>>& ranges) override
    {
        if (owner.empty() || ranges.empty())
            return;
        // An owner's ids are its content's: the same hash, the same ranges.
        const std::string packed = packRanges(ranges);
        auto s = prepare("INSERT OR IGNORE INTO strref(owner, ranges) VALUES(?, ?)");
        bindHash(s, 1, owner);
        sqlite3_bind_blob(s, 2, packed.data(), static_cast<int>(packed.size()), SQLITE_TRANSIENT);
        step(s);
    }

    /// Ranges as unsigned LEB128 pairs: the gap from the previous range's
    /// end, then the length less one.
    static std::string packRanges(const std::vector<std::pair<long, long>>& ranges)
    {
        std::string out;
        auto put = [&out](uint64_t v) {
            do {
                unsigned char b = v & 0x7f;
                v >>= 7;
                out += static_cast<char>(v ? b | 0x80 : b);
            } while (v);
        };
        long last = 0;
        for (const auto& r : ranges) {
            put(static_cast<uint64_t>(r.first - last));
            put(static_cast<uint64_t>(r.second - r.first));
            last = r.second;
        }
        return out;
    }

    static void unpackRanges(const unsigned char* p, int n,
                             std::vector<std::pair<long, long>>& out)
    {
        const unsigned char* end = p + n;
        auto get = [&p, end](uint64_t& v) {
            v = 0;
            for (int shift = 0; p < end && shift < 64; shift += 7) {
                const unsigned char b = *p++;
                v |= static_cast<uint64_t>(b & 0x7f) << shift;
                if (!(b & 0x80))
                    return true;
            }
            return false;
        };
        long last = 0;
        uint64_t gap = 0, length = 0;
        while (p < end && get(gap) && get(length)) {
            const long lo = last + static_cast<long>(gap);
            last = lo + static_cast<long>(length);
            out.emplace_back(lo, last);
        }
    }

    std::vector<std::pair<long, long>> stringRefs() override
    {
        std::vector<std::pair<long, long>> all;
        auto s = prepare("SELECT ranges FROM strref");
        while (stepRow(s)) {
            unpackRanges(static_cast<const unsigned char*>(sqlite3_column_blob(s, 0)),
                         sqlite3_column_bytes(s, 0), all);
        }
        sqlite3_reset(s);
        std::sort(all.begin(), all.end());
        std::vector<std::pair<long, long>> out;
        for (const auto& r : all) {
            if (!out.empty() && r.first <= out.back().second + 1)
                out.back().second = std::max(out.back().second, r.second);
            else
                out.push_back(r);
        }
        return out;
    }

    void truncate(int64_t before) override
    {
        begin();
        try {
            auto s = prepare("DELETE FROM op WHERE txn<?");
            sqlite3_bind_int64(s, 1, before);
            step(s);
            s = prepare("DELETE FROM txn WHERE seq<?");
            sqlite3_bind_int64(s, 1, before);
            step(s);
            collectEntities();
            commit();
        }
        catch (...) {
            rollback();
            throw;
        }
    }

    void removeTransactions(const std::vector<int64_t>& seqs) override
    {
        begin();
        try {
            keepSeqCounter();
            for (int64_t seq : seqs) {
                auto s = prepare("DELETE FROM op WHERE txn=?");
                sqlite3_bind_int64(s, 1, seq);
                step(s);
                s = prepare("DELETE FROM txn WHERE seq=?");
                sqlite3_bind_int64(s, 1, seq);
                step(s);
            }
            collectEntities();
            commit();
        }
        catch (...) {
            rollback();
            throw;
        }
    }

    void replaceTransactions(const LogTransaction& txn, std::vector<LogOp>& ops,
                             const std::vector<int64_t>& seqs, bool collect) override
    {
        begin();
        try {
            keepSeqCounter();
            for (int64_t seq : seqs) {
                auto s = prepare("DELETE FROM op WHERE txn=?");
                sqlite3_bind_int64(s, 1, seq);
                step(s);
                s = prepare("DELETE FROM txn WHERE seq=?");
                sqlite3_bind_int64(s, 1, seq);
                step(s);
            }
            auto s = prepare("DELETE FROM op WHERE txn=?");
            sqlite3_bind_int64(s, 1, txn.seq);
            step(s);
            s = prepare("UPDATE txn SET parent=?, id=?, kind=?, origin=?, name=?, time=?,"
                        " script=?, session=?, inverts=?, branch=?, merge_from=?, ord=?"
                        " WHERE seq=?");
            sqlite3_bind_int64(s, 1, txn.parent);
            sqlite3_bind_int(s, 2, txn.id);
            bindText(s, 3, txn.kind);
            bindText(s, 4, txn.origin);
            bindText(s, 5, txn.name);
            sqlite3_bind_double(s, 6, txn.time);
            bindScript(s, 7, txn.script);
            sqlite3_bind_int64(s, 8, txn.session);
            sqlite3_bind_int64(s, 9, txn.inverts);
            sqlite3_bind_int64(s, 10, txn.branch);
            sqlite3_bind_int64(s, 11, txn.mergeFrom);
            sqlite3_bind_int64(s, 12, txn.ordinal);
            sqlite3_bind_int64(s, 13, txn.seq);
            step(s);
            auto op = prepare("INSERT INTO op(txn,idx,op,ckind,cid,cname,ctype,prop,ptype,meta,"
                              "vbefore,vafter,derived,touched) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)");
            int idx = 0;
            for (auto& o : ops) {
                o.txn = txn.seq;
                o.idx = idx++;
                sqlite3_reset(op);
                sqlite3_bind_int64(op, 1, o.txn);
                sqlite3_bind_int(op, 2, o.idx);
                bindText(op, 3, o.op);
                bindText(op, 4, o.ckind);
                sqlite3_bind_int64(op, 5, o.cid);
                bindText(op, 6, o.cname);
                bindName(op, 7, o.ctype);
                bindName(op, 8, o.prop);
                bindName(op, 9, o.ptype);
                bindText(op, 10, o.meta);
                bindHash(op, 11, o.vbefore);
                bindHash(op, 12, o.vafter);
                sqlite3_bind_int(op, 13, opWriter(o));
                if (o.touched < 0)
                    sqlite3_bind_null(op, 14);
                else
                    sqlite3_bind_int(op, 14, o.touched);
                step(op);
            }
            if (collect)
                collectEntities();
            commit();
        }
        catch (...) {
            rollback();
            throw;
        }
    }

    /// A hash as the collector keys it, the way bindHash() stores one: a
    /// SHA-1, packed or in hex, as its 20 bytes; anything else in `other`,
    /// 'b' and a blob's bytes or 't' and the text. The ops' values and the
    /// manifests' entries are hex, `entity` and `ref` packed.
    struct HeldKey
    {
        std::array<unsigned char, 20> packed {};
        std::string other;
        bool operator==(const HeldKey& k) const
        {
            return packed == k.packed && other == k.other;
        }
    };
    struct HeldKeyHash
    {
        size_t operator()(const HeldKey& k) const
        {
            if (!k.other.empty())
                return std::hash<std::string>()(k.other);
            size_t v;
            std::memcpy(&v, k.packed.data(), sizeof(v));
            return v;
        }
    };

    static void makeKey(const char* p, size_t n, bool blob, HeldKey& key)
    {
        if (blob && n == 20)
            std::memcpy(key.packed.data(), p, 20);
        else if (blob || !packHash(p, n, key.packed.data())) {
            key.other.reserve(n + 1);
            key.other += blob ? 'b' : 't';
            key.other.append(p, n);
        }
    }

    /// Column `col` as makeKey(); false for a NULL.
    static bool columnKey(sqlite3_stmt* s, int col, HeldKey& key)
    {
        switch (sqlite3_column_type(s, col)) {
            case SQLITE_NULL:
                return false;
            case SQLITE_BLOB:
                makeKey(static_cast<const char*>(sqlite3_column_blob(s, col)),
                        static_cast<size_t>(sqlite3_column_bytes(s, col)), true, key);
                return true;
            default: {
                const auto* t = reinterpret_cast<const char*>(sqlite3_column_text(s, col));
                makeKey(t ? t : "", static_cast<size_t>(sqlite3_column_bytes(s, col)), false,
                        key);
                return true;
            }
        }
    }

    /// The hash a key names, as the rest of the store spells it (columnHash).
    static std::string keyHash(const HeldKey& key)
    {
        if (!key.other.empty())
            return key.other.substr(1);
        static const char digits[] = "0123456789abcdef";
        std::string out(40, '0');
        for (int i = 0; i < 20; ++i) {
            out[2 * i] = digits[key.packed[i] >> 4];
            out[2 * i + 1] = digits[key.packed[i] & 15];
        }
        return out;
    }

    /// Each hash a composite's data lists -- its skeleton, its parts -- as
    /// Composite::decode() reads them, without making the parts; false
    /// where decode() fails.
    template<class F>
    static bool compositeHashes(const std::string& data, F&& f)
    {
        bool skeleton = false;
        size_t pos = 0;
        while (pos < data.size()) {
            size_t end = data.find('\n', pos);
            if (end == std::string::npos)
                end = data.size();
            const char* line = data.data() + pos;
            const size_t n = end - pos;
            pos = end + 1;
            if (n >= 9 && std::memcmp(line, "skeleton ", 9) == 0) {
                if (n > 9) {
                    f(line + 9, n - 9);
                    skeleton = true;
                }
            }
            else if (n >= 2 && std::memcmp(line, "p ", 2) == 0) {
                const char* a = static_cast<const char*>(std::memchr(line + 2, ' ', n - 2));
                const char* b = a ? static_cast<const char*>(
                                        std::memchr(a + 1, ' ', line + n - a - 1))
                                  : nullptr;
                if (!b)
                    return false;
                f(a + 1, static_cast<size_t>(b - a - 1));
            }
            else if (n != 0 && !(n >= 2 && std::memcmp(line, "c ", 2) == 0)) {
                return false;
            }
        }
        return skeleton;
    }

    /// Each hash a manifest's data lists, as readManifest() reads them.
    template<class F>
    static bool manifestHashes(const std::string& data, F&& f)
    {
        size_t pos = 0;
        while (pos < data.size()) {
            size_t end = data.find('\n', pos);
            if (end == std::string::npos)
                end = data.size();
            const size_t space = data.find(' ', pos);
            if (space == std::string::npos || space > end)
                return false;
            f(data.data() + pos, space - pos);
            pos = end + 1;
        }
        return true;
    }

    /// Bytes decoded during one collection, for the delta chains composites
    /// share (each version's is based on the next, sec 23.2); dropped
    /// whole past a bound.
    struct Decoded
    {
        std::map<std::string, std::string> bytes;
        size_t total {0};
    };

    /// The one collector (sec 23.5): delete every entity not reachable from
    /// a root -- an op's ref or a manifest entry -- over the ref edges, of
    /// every role, and into each composite's values (HeldGraph). A delta's
    /// base and a composite's values are held the same way an attachment
    /// is. Inside the caller's transaction.
    void collectEntities()
    {
        HeldGraph g;
        loadGraph(g);
        std::vector<uint32_t> roots;
        addRoots(g, opRoots, roots);
        addRoots(g, manifestRoots, roots);
        addRoots(g, fileRoots, roots);
        addRoots(g, keptValueRoots, roots);
        std::vector<char> held;
        if (walk(g, roots, nullptr, held))
            sweep(g, held);
    }

    // UNION ALL: the walk takes each hash once, where UNION would sort every
    // op's values first.
    static constexpr const char* opRoots = "SELECT vbefore FROM op WHERE vbefore<>''"
                                           " UNION ALL SELECT vafter FROM op WHERE vafter<>''";
    static constexpr const char* manifestRoots =
        "SELECT manifest FROM version WHERE manifest IS NOT NULL";
    static constexpr const char* fileRoots = "SELECT file FROM heldfile";
    /// Sec 32.11. A value kept by its hash is held whether a row names it
    /// or not; the values of a kept object are the ones its ops name.
    static constexpr const char* keptValueRoots = "SELECT hash FROM keepvalue";
    static constexpr const char* keptObjectRoots =
        "SELECT vbefore FROM op WHERE ckind='obj' AND vbefore<>''"
        " AND cid IN (SELECT cid FROM keepobject)"
        " UNION ALL SELECT vafter FROM op WHERE ckind='obj' AND vafter<>''"
        " AND cid IN (SELECT cid FROM keepobject)";

    /** What the collector walks: every hash the ref edges, the roots and the
     * composites' and manifests' own data name, numbered, with the edges of
     * every role -- and, once a walk reaches one, a composite's skeleton and
     * values or a manifest's entries, which no edge repeats (sec 27.53).
     *
     * Read once for an operation, however many walks it takes, and walked
     * in memory. The versions' composites list mostly the same values, and
     * marking each part of each of them in SQL, one walk per step of a
     * retention, made a save of a long history spend seconds collecting
     * (sec 27.69).
     */
    struct HeldGraph
    {
        static constexpr uint32_t none = UINT32_MAX;
        enum List : char
        {
            NotAList,
            Composite,
            Manifest,
            Expanded,
        };
        std::vector<HeldKey> keys;
        std::unordered_map<HeldKey, uint32_t, HeldKeyHash> ids;
        std::vector<std::vector<uint32_t>> edges;
        /// A delta's base, or none.
        std::vector<uint32_t> base;
        std::vector<List> list;
        Decoded decoded;

        uint32_t id(HeldKey&& key)
        {
            auto it = ids.find(key);
            if (it != ids.end())
                return it->second;
            const auto n = static_cast<uint32_t>(keys.size());
            ids.emplace(key, n);
            keys.push_back(std::move(key));
            edges.emplace_back();
            base.push_back(none);
            list.push_back(NotAList);
            return n;
        }
    };

    void loadGraph(HeldGraph& g)
    {
        GraphWalks.fetch_add(1, std::memory_order_relaxed);
        auto s = prepare("SELECT entity, target, role FROM ref");
        while (stepRow(s)) {
            HeldKey from, to;
            if (!columnKey(s, 0, from) || !columnKey(s, 1, to))
                continue;
            const uint32_t f = g.id(std::move(from));
            const uint32_t t = g.id(std::move(to));
            g.edges[f].push_back(t);
            if (text(s, 2) == "base")
                g.base[f] = t;
        }
        sqlite3_reset(s);
        s = prepare("SELECT hash, kind FROM entity WHERE kind IN ('composite','manifest')");
        while (stepRow(s)) {
            HeldKey key;
            if (columnKey(s, 0, key))
                g.list[g.id(std::move(key))] =
                    text(s, 1) == "manifest" ? HeldGraph::Manifest : HeldGraph::Composite;
        }
        sqlite3_reset(s);
    }

    /// The hashes the query `roots` returns, numbered in `g`.
    void addRoots(HeldGraph& g, const char* roots, std::vector<uint32_t>& out)
    {
        auto s = prepare(roots);
        while (stepRow(s)) {
            HeldKey key;
            if (columnKey(s, 0, key))
                out.push_back(g.id(std::move(key)));
        }
        sqlite3_reset(s);
    }

    /// A composite's or a manifest's entries as edges of its own. False when
    /// its data cannot be read: what it holds is then unknown.
    bool expand(HeldGraph& g, uint32_t n)
    {
        const bool manifest = g.list[n] == HeldGraph::Manifest;
        const std::string hash = keyHash(g.keys[n]);
        std::string data;
        std::vector<uint32_t> listed;
        auto add = [&g, &listed](const char* p, size_t len) {
            HeldKey key;
            makeKey(p, len, false, key);
            listed.push_back(g.id(std::move(key)));
        };
        if (!readStored(hash, data, g.decoded)
            || !(manifest ? manifestHashes(data, add) : compositeHashes(data, add))) {
            FC_WARN("transaction log: " << (manifest ? "manifest " : "composite ") << hash
                    << " cannot be read; nothing collected");
            return false;
        }
        g.list[n] = HeldGraph::Expanded;
        g.edges[n].insert(g.edges[n].end(), listed.begin(), listed.end());
        return true;
    }

    /** Mark in `held` every node reachable from `roots`, not passing
     * through one `gone` marks. False when a composite or manifest on the
     * way cannot be read, and the caller must then drop nothing.
     */
    bool walk(HeldGraph& g, const std::vector<uint32_t>& roots, const std::vector<char>* gone,
              std::vector<char>& held)
    {
        held.assign(g.keys.size(), 0);
        std::vector<uint32_t> work;
        auto reach = [&](uint32_t n) {
            if (n >= held.size())
                held.resize(g.keys.size(), 0);
            if (held[n] || (gone && n < gone->size() && (*gone)[n]))
                return;
            held[n] = 1;
            work.push_back(n);
        };
        for (uint32_t r : roots)
            reach(r);
        size_t steps = 0;
        while (!work.empty()) {
            // A collection that gives way (collect()): asked here too,
            // where no statement runs for SQLite to ask at
            if (yield && (++steps & 1023) == 0 && (*yield)()) {
                yielded = true;
                THROWM(Base::RuntimeError, "Transaction log: a collection gave way")
            }
            const uint32_t n = work.back();
            work.pop_back();
            if (g.list[n] == HeldGraph::Composite || g.list[n] == HeldGraph::Manifest) {
                if (!expand(g, n))
                    return false;
            }
            // By index: an expansion numbers new nodes, and edges grows.
            for (size_t i = 0; i < g.edges[n].size(); ++i)
                reach(g.edges[n][i]);
        }
        held.resize(g.keys.size(), 0);
        return true;
    }

    /// Delete every entity `held` does not mark, and the refs and string
    /// ranges it owned.
    void sweep(const HeldGraph& g, const std::vector<char>& held)
    {
        exec("CREATE TEMP TABLE IF NOT EXISTS held(hash PRIMARY KEY) WITHOUT ROWID");
        exec("DELETE FROM held");
        auto ins = prepare("INSERT OR IGNORE INTO held(hash) VALUES(?)");
        for (size_t n = 0; n < held.size(); ++n) {
            if (!held[n])
                continue;
            const HeldKey& key = g.keys[n];
            sqlite3_reset(ins);
            if (key.other.empty())
                sqlite3_bind_blob(ins, 1, key.packed.data(), 20, SQLITE_TRANSIENT);
            else if (key.other[0] == 'b')
                sqlite3_bind_blob(ins, 1, key.other.data() + 1,
                                  static_cast<int>(key.other.size() - 1), SQLITE_TRANSIENT);
            else
                sqlite3_bind_text(ins, 1, key.other.data() + 1,
                                  static_cast<int>(key.other.size() - 1), SQLITE_TRANSIENT);
            step(ins);
        }
        exec("DELETE FROM entity WHERE hash NOT IN (SELECT hash FROM held)");
        exec("DELETE FROM ref WHERE entity NOT IN (SELECT hash FROM entity)");
        exec("DELETE FROM strref WHERE owner NOT IN (SELECT hash FROM entity)");
    }

    /// An entity's full bytes from the store alone: raw, zstd, or a delta
    /// on another such. A file (23.16) is the log's to read, and no
    /// composite is one.
    bool readStored(const std::string& hash, std::string& out, Decoded& decoded, int depth = 0)
    {
        auto it = decoded.bytes.find(hash);
        if (it != decoded.bytes.end()) {
            out = it->second;
            return true;
        }
        auto s = prepare("SELECT enc,base,size,data FROM entity WHERE hash=?");
        bindHash(s, 1, hash);
        if (!stepRow(s)) {
            sqlite3_reset(s);
            return false;
        }
        const std::string enc = text(s, 0);
        const std::string base = columnHash(s, 1);
        const auto size = static_cast<size_t>(sqlite3_column_int64(s, 2));
        const void* blob = sqlite3_column_blob(s, 3);
        std::string data(static_cast<const char*>(blob), blob ? sqlite3_column_bytes(s, 3) : 0);
        sqlite3_reset(s);
        bool ok = false;
        if (enc == "raw") {
            out = std::move(data);
            ok = true;
        }
#ifdef FC_HAVE_ZSTD
        else if (enc == "zstd") {
            out.assign(size, '\0');
            size_t n = ZSTD_decompress(out.data(), out.size(), data.data(), data.size());
            ok = !ZSTD_isError(n);
            if (ok)
                out.resize(n);
        }
#endif
        else if (enc == "delta" && depth < 1024) {
            std::string b;
            ok = readStored(base, b, decoded, depth + 1)
                && TransactionLog::deltaDecode(data, b, size, out);
        }
        if (ok) {
            if (decoded.total > (64u << 20)) {
                decoded.bytes.clear();
                decoded.total = 0;
            }
            decoded.total += out.size();
            decoded.bytes[hash] = out;
        }
        return ok;
    }

    void insertRef(const std::string& entity, const LogRef& r, int seq)
    {
        auto s = prepare("INSERT OR IGNORE INTO ref(entity,target,role,name,seq)"
                         " VALUES(?,?,?,?,?)");
        bindHash(s, 1, entity);
        bindHash(s, 2, r.target);
        bindText(s, 3, r.role);
        bindText(s, 4, r.name);
        sqlite3_bind_int(s, 5, seq);
        step(s);
    }

    void copyTo(const std::string& path) override
    {
        auto s = prepare("VACUUM INTO ?");
        bindText(s, 1, path);
        step(s);
    }

    void vacuum() override
    {
        exec("VACUUM");
    }

    std::vector<std::string> differences(const std::string& path) override
    {
        std::vector<std::string> out;
        auto attach = prepare("ATTACH DATABASE ? AS other");
        bindText(attach, 1, path);
        step(attach);
        try {
            auto count = [this](const std::string& sql) {
                Statement s(db, sql);
                return stepRow(s.stmt) ? sqlite3_column_int64(s.stmt, 0) : 0;
            };
            for (const auto& t : Tables) {
                const std::string name = t.name;
                if (name == "strtable" || name == "strref")
                    continue;
                // A session's closing time is the copy's own: when it was made.
                const std::string cols = name == "session"
                    ? "id,env,user,host,access,opened,uuid" : "*";
                const std::string a = "SELECT " + cols + " FROM main." + name;
                const std::string b = "SELECT " + cols + " FROM other." + name;
                const auto here = count("SELECT COUNT(*) FROM (" + a + " EXCEPT " + b + ")");
                const auto there = count("SELECT COUNT(*) FROM (" + b + " EXCEPT " + a + ")");
                if (here || there)
                    out.push_back(name + ": " + std::to_string(here) + " rows only here, "
                                  + std::to_string(there) + " only there");
            }
        }
        catch (...) {
            sqlite3_exec(db, "DETACH DATABASE other", nullptr, nullptr, nullptr);
            throw;
        }
        exec("DETACH DATABASE other");
        return out;
    }

    double freeShare() override
    {
        const int pages = pragmaInt("PRAGMA page_count");
        return pages > 0 ? static_cast<double>(pragmaInt("PRAGMA freelist_count")) / pages : 0.0;
    }

    bool beginChanges() override
    {
#ifdef FC_SQLITE_SESSION
        endChanges();
        if (sqlite3session_create(db, "main", &session) != SQLITE_OK) {
            session = nullptr;
            return false;
        }
        for (const auto& t : Tables) {
            // The file's string table travels as a member of its own.
            if (std::strcmp(t.name, "strtable") == 0 || std::strcmp(t.name, "strref") == 0)
                continue;
            if (sqlite3session_attach(session, t.name) != SQLITE_OK) {
                endChanges();
                return false;
            }
        }
        return true;
#else
        return false;
#endif
    }

    bool takeChanges(std::string& changes) override
    {
        changes.clear();
#ifdef FC_SQLITE_SESSION
        if (!session)
            return false;
        int size = 0;
        void* data = nullptr;
        const int rc = sqlite3session_changeset(session, &size, &data);
        if (rc == SQLITE_OK && data)
            changes.assign(static_cast<const char*>(data), static_cast<size_t>(size));
        sqlite3_free(data);
        // Recorded again from here whatever came of it: the caller that
        // could not have the changes copies the store whole, which is this
        // point too.
        const bool restarted = beginChanges();
        return rc == SQLITE_OK && restarted;
#else
        return false;
#endif
    }

    void endChanges() override
    {
#ifdef FC_SQLITE_SESSION
        if (session)
            sqlite3session_delete(session);
        session = nullptr;
#endif
    }

    void applyChanges(const std::string& changes) override
    {
#ifdef FC_SQLITE_SESSION
        if (changes.empty())
            return;
        auto onConflict = [](void*, int kind, sqlite3_changeset_iter*) -> int {
            switch (kind) {
                case SQLITE_CHANGESET_NOTFOUND:
                    return SQLITE_CHANGESET_OMIT;
                case SQLITE_CHANGESET_DATA:
                case SQLITE_CHANGESET_CONFLICT:
                    return SQLITE_CHANGESET_REPLACE;
                default:
                    return SQLITE_CHANGESET_ABORT;
            }
        };
        const int rc = sqlite3changeset_apply(
            db, static_cast<int>(changes.size()), const_cast<char*>(changes.data()), nullptr,
            onConflict, nullptr);
        if (rc != SQLITE_OK)
            THROWM(Base::RuntimeError, std::string("Transaction log: the changes since the last save"
                                                   " do not apply: ")
                                       + sqlite3_errstr(rc));
#else
        (void)changes;
        THROWM(Base::RuntimeError, "Transaction log: this build records no changes");
#endif
    }

    void dropTier(const std::string& tier, const std::vector<int64_t>& evict) override
    {
        begin();
        try {
            for (int64_t num : evict) {
                auto s = prepare("DELETE FROM version WHERE num=?");
                sqlite3_bind_int64(s, 1, num);
                step(s);
            }
            // What evicting the versions keeps is what every root reaches
            // (`all`). Of that, the tier's entities go that no manifest
            // reaches -- through a composite's values and an attachment's
            // refs as much as directly (23.3) -- and that no kept delta is
            // based on: the base of a cache-tier chain is what the durable
            // row above it decodes through. Then what only they reached.
            HeldGraph g;
            loadGraph(g);
            std::vector<uint32_t> manifests, roots;
            addRoots(g, manifestRoots, manifests);
            // What is kept is listed as what a manifest reaches is: it
            // stays, of whatever tier, with what it reaches (sec 32.11).
            addRoots(g, keptValueRoots, manifests);
            addRoots(g, keptObjectRoots, manifests);
            addRoots(g, opRoots, roots);
            addRoots(g, fileRoots, roots);
            roots.insert(roots.end(), manifests.begin(), manifests.end());
            std::vector<char> listed, all;
            if (walk(g, manifests, nullptr, listed) && walk(g, roots, nullptr, all)) {
                const size_t count = g.keys.size();
                auto reached = [&](uint32_t n) { return n < all.size() && all[n]; };
                std::vector<char> inTier(count, 0);
                auto s = prepare("SELECT hash FROM entity WHERE tier=?");
                bindText(s, 1, tier);
                while (stepRow(s)) {
                    HeldKey key;
                    if (!columnKey(s, 0, key))
                        continue;
                    auto it = g.ids.find(key);
                    if (it != g.ids.end())
                        inTier[it->second] = 1;
                    // else reached by nothing: the sweep takes it
                }
                sqlite3_reset(s);
                // What is kept: every reached entity of another tier, and
                // of this one what a manifest lists -- and then, to a
                // fixpoint, the base of every kept delta. Not the base of
                // every REACHED delta: a value is stored as a delta on the
                // one after it (23.2), so that kept every entity of a chain
                // but its oldest, and a save took one shape of a run of
                // recomputes at a time (sec 37.4).
                std::vector<char> keep(count, 0);
                std::vector<uint32_t> work;
                for (uint32_t n = 0; n < count; ++n) {
                    const bool isListed = n < listed.size() && listed[n];
                    if (reached(n) && (!inTier[n] || isListed)) {
                        keep[n] = 1;
                        work.push_back(n);
                    }
                }
                while (!work.empty()) {
                    const uint32_t n = work.back();
                    work.pop_back();
                    const uint32_t b = g.base[n];
                    if (b != HeldGraph::none && b < count && !keep[b]) {
                        keep[b] = 1;
                        work.push_back(b);
                    }
                }
                std::vector<char> gone(count, 0);
                for (uint32_t n = 0; n < count; ++n) {
                    if (reached(n) && inTier[n] && !keep[n])
                        gone[n] = 1;
                }
                std::vector<char> kept;
                if (walk(g, roots, &gone, kept)) {
                    sweep(g, kept);
                    // what dropVersions() left went with it: a file's copy
                    // is taken before the save collects, and does not say
                    // that something waits
                    clearUncollected();
                }
            }
            commit();
        }
        catch (...) {
            rollback();
            throw;
        }
    }

    /// The seconds each object's recomputes took, on average, by id: the
    /// cost to regenerate one of its values (sec 10.1, 27.52), read off the
    /// recompute records `{"seconds":S,"objects":[{"id":N,"s":x,...}]}`.
    std::unordered_map<long, double> recomputeSeconds()
    {
        std::unordered_map<long, std::pair<double, int>> sum;
        auto s = prepare("SELECT script FROM txn WHERE kind='recompute'");
        static const char key[] = "{\"id\":";
        while (stepRow(s)) {
            const std::string j = columnScript(s, 0);
            for (size_t pos = j.find(key); pos != std::string::npos; pos = j.find(key, pos)) {
                pos += sizeof(key) - 1;
                char* end = nullptr;
                const long id = std::strtol(j.c_str() + pos, &end, 10);
                // The seconds come right after the id; an object that failed
                // has none
                if (std::strncmp(end, ",\"s\":", 5) != 0)
                    continue;
                auto& v = sum[id];
                v.first += std::strtod(end + 5, nullptr);
                ++v.second;
            }
        }
        sqlite3_reset(s);
        std::unordered_map<long, double> out;
        for (const auto& kv : sum)
            out[kv.first] = kv.second.first / kv.second.second;
        return out;
    }

    LogTierEviction evictTier(const std::string& tier, uint64_t maxBytes,
                              uint64_t maxValues) override
    {
        LogTierEviction out;
        begin();
        try {
            HeldGraph g;
            loadGraph(g);
            // What stays whatever the budget: what a manifest lists, what is
            // kept, the files held; and the ops' values of other tiers.
            std::vector<uint32_t> fixed;
            addRoots(g, manifestRoots, fixed);
            addRoots(g, keptValueRoots, fixed);
            addRoots(g, keptObjectRoots, fixed);
            addRoots(g, fileRoots, fixed);
            std::unordered_set<uint32_t> tierSet;
            {
                auto s = prepare("SELECT hash FROM entity WHERE tier=?");
                bindText(s, 1, tier);
                while (stepRow(s)) {
                    HeldKey key;
                    if (columnKey(s, 0, key))
                        tierSet.insert(g.id(std::move(key)));
                }
                sqlite3_reset(s);
            }
            // The values the rows name: each with the newest row naming it,
            // the after of a row counting past its before, and the property
            // it was last a value of.
            struct Value
            {
                int64_t newest {-1};
                std::string chain;
                bool protect {false};
                long cid {0};
            };
            std::unordered_map<uint32_t, Value> values;
            // Per branch and property, the value of its newest row: the
            // state a switch to that branch shows, which stays.
            std::map<std::pair<int64_t, std::string>, std::pair<int64_t, uint32_t>> newestOn;
            {
                auto s = prepare("SELECT o.txn, t.branch, o.ckind, o.cid, o.prop, o.vbefore,"
                                 " o.vafter, o.derived FROM op o JOIN txn t ON t.seq=o.txn");
                while (stepRow(s)) {
                    const int64_t seq = sqlite3_column_int64(s, 0);
                    // A value a row by hand names -- the before of a hand
                    // write over a computed value -- is what undoing that
                    // row writes back: not the cache's to drop (sec 39.3,
                    // C3). A derived row's values are (24.1).
                    const bool byHand = sqlite3_column_int(s, 7) != 1;
                    const int64_t branch = sqlite3_column_int64(s, 1);
                    const long cid = static_cast<long>(sqlite3_column_int64(s, 3));
                    std::string chain = text(s, 2);
                    chain += ' ';
                    chain += std::to_string(cid);
                    chain += ' ';
                    chain += text(s, 4);
                    for (int col : {5, 6}) {
                        HeldKey key;
                        if (sqlite3_column_bytes(s, col) == 0 || !columnKey(s, col, key))
                            continue;   // none, or one still pending
                        const uint32_t n = g.id(std::move(key));
                        if (!tierSet.count(n) || byHand) {
                            fixed.push_back(n);
                            continue;
                        }
                        const int64_t at = seq * 2 + (col == 6 ? 1 : 0);
                        auto& v = values[n];
                        if (at > v.newest) {
                            v.newest = at;
                            v.chain = chain;
                            v.cid = cid;
                        }
                        auto& top = newestOn[{branch, chain}];
                        if (at >= top.first)
                            top = {at, n};
                    }
                }
                sqlite3_reset(s);
            }
            for (const auto& kv : newestOn)
                values[kv.second.second].protect = true;

            std::vector<uint32_t> roots = fixed;
            for (const auto& kv : values)
                roots.push_back(kv.first);
            // What stays does not hold the tier's entities it is a delta
            // on: those can go, the delta then written full (below).
            std::vector<std::pair<uint32_t, uint32_t>> cut;
            for (uint32_t n = 0; n < g.base.size(); ++n) {
                const uint32_t b = g.base[n];
                if (b == HeldGraph::none || !tierSet.count(b))
                    continue;
                auto& e = g.edges[n];
                e.erase(std::remove(e.begin(), e.end(), b), e.end());
                cut.emplace_back(n, b);
            }
            std::vector<char> stays, held;
            const bool read = walk(g, fixed, nullptr, stays);
            for (const auto& nb : cut)
                g.edges[nb.first].push_back(nb.second);
            if (!read || !walk(g, roots, nullptr, held)) {
                commit();
                return out;
            }
            stays.resize(g.keys.size(), 0);
            // The bytes each entity takes where it lies: a file's in the
            // blob store, the rest in its row.
            std::vector<uint64_t> stored(g.keys.size(), 0);
            {
                auto s = prepare("SELECT hash, enc, size, length(data) FROM entity");
                while (stepRow(s)) {
                    HeldKey key;
                    if (!columnKey(s, 0, key))
                        continue;
                    auto it = g.ids.find(key);
                    if (it == g.ids.end() || it->second >= stored.size())
                        continue;
                    stored[it->second] = static_cast<uint64_t>(
                        text(s, 1) == "file" ? sqlite3_column_int64(s, 2)
                                             : sqlite3_column_int64(s, 3));
                }
                sqlite3_reset(s);
            }
            auto onlyTheirs = [&](const std::vector<char>& reached) {
                uint64_t bytes = 0;
                for (size_t n = 0; n < reached.size() && n < stored.size(); ++n) {
                    if (reached[n] && !stays[n])
                        bytes += stored[n];
                }
                return bytes;
            };
            // A value a manifest lists or a kept one reaches is not the
            // tier's to give up, and not counted in it.
            for (auto it = values.begin(); it != values.end();) {
                if (stays[it->first])
                    it = values.erase(it);
                else
                    ++it;
            }
            out.values = values.size();
            out.bytes = onlyTheirs(held);
            out.left = out.bytes;
            const bool overBytes = maxBytes && out.bytes > maxBytes;
            const bool overValues = maxValues && out.values > maxValues;
            if (!overBytes && !overValues) {
                commit();
                return out;
            }
            const uint64_t toBytes = maxBytes ? maxBytes - maxBytes / 4 : UINT64_MAX;
            const uint64_t toValues = maxValues ? maxValues - maxValues / 4 : UINT64_MAX;

            // Each property's values oldest first; the age of one is how
            // many came after it.
            std::map<std::string, std::vector<uint32_t>> chains;
            for (const auto& kv : values)
                chains[kv.second.chain].push_back(kv.first);
            const auto cost = recomputeSeconds();
            struct Candidate
            {
                double score;
                std::string chain;
                size_t at;
                bool operator<(const Candidate& o) const { return score < o.score; }
            };
            auto bytesOf = [&](uint32_t n) {
                // Its row and what it names directly but its base: the
                // fragment, the attachments, the files.
                uint64_t b = stored[n];
                for (uint32_t t : g.edges[n]) {
                    if (t != g.base[n] && t < held.size() && held[t] && !stays[t])
                        b += stored[t];
                }
                return b;
            };
            std::priority_queue<Candidate> queue;
            auto offer = [&](const std::string& chain, size_t at) {
                const auto& list = chains[chain];
                if (at >= list.size())
                    return;
                const Value& v = values[list[at]];
                if (v.protect)
                    return;
                auto c = cost.find(v.cid);
                const double secs = std::max(c == cost.end() ? 0.0 : c->second, 1e-3);
                const double age = static_cast<double>(list.size() - at);
                queue.push({age * static_cast<double>(bytesOf(list[at])) / secs, chain, at});
            };
            for (auto& kv : chains) {
                std::sort(kv.second.begin(), kv.second.end(), [&](uint32_t a, uint32_t b) {
                    return values[a].newest < values[b].newest;
                });
                offer(kv.first, 0);
            }
            std::vector<char> gone(g.keys.size(), 0);
            uint64_t bytes = out.bytes;
            uint64_t count = out.values;
            while (!queue.empty() && (bytes > toBytes || count > toValues)) {
                Candidate c = queue.top();
                queue.pop();
                const uint32_t n = chains[c.chain][c.at];
                gone[n] = 1;
                const uint64_t b = bytesOf(n);
                bytes = bytes > b ? bytes - b : 0;
                --count;
                offer(c.chain, c.at + 1);
            }
            // A delta kept on a base that goes stands on its own: it is
            // written full. Each value is a delta on the one after it, so
            // without that the oldest value kept -- the shape a create
            // wrote, which is durable -- held every one after it through
            // their bases. One that cannot be read full brings its base
            // back instead, to a fixpoint.
            std::vector<char> kept;
            for (;;) {
                if (!walk(g, roots, &gone, kept)) {
                    commit();
                    return out;
                }
                bool back = false;
                for (size_t n = 0; n < kept.size(); ++n) {
                    const uint32_t b = n < g.base.size() ? g.base[n] : HeldGraph::none;
                    if (!kept[n] || b == HeldGraph::none || b >= gone.size() || !gone[b])
                        continue;
                    std::string bytes, enc, data;
                    Decoded decoded;
                    if (readStored(keyHash(g.keys[n]), bytes, decoded)) {
                        encodeFull(bytes, enc, data);
                        reencodeRow(keyHash(g.keys[n]), enc, {}, data);
                        auto& e = g.edges[n];
                        e.erase(std::remove(e.begin(), e.end(), b), e.end());
                        g.base[n] = HeldGraph::none;
                        if (n < stored.size())
                            stored[n] = data.size();
                    }
                    else {
                        gone[b] = 0;
                        back = true;
                    }
                }
                if (!back)
                    break;
            }
            for (const auto& kv : values) {
                if (kv.first < gone.size() && gone[kv.first])
                    ++out.evicted;
            }
            stored.resize(g.keys.size(), 0);
            out.left = onlyTheirs(kept);
            if (out.evicted)
                sweep(g, kept);
            commit();
        }
        catch (...) {
            rollback();
            throw;
        }
        return out;
    }

    bool nameVersion(int64_t num, const std::string& name) override
    {
        auto s = prepare("UPDATE version SET kind=?, name=? WHERE num=?");
        bindText(s, 1, name.empty() ? std::string("unnamed") : std::string("named"));
        bindText(s, 2, name);
        sqlite3_bind_int64(s, 3, num);
        step(s);
        return sqlite3_changes(db) > 0;
    }

    bool commentVersion(int64_t num, const std::string& comment) override
    {
        // A store read as it is has no column to write: never written
        if (!versionExtras)
            return false;
        auto s = prepare("UPDATE version SET comment=? WHERE num=?");
        bindText(s, 1, comment);
        sqlite3_bind_int64(s, 2, num);
        step(s);
        return sqlite3_changes(db) > 0;
    }

    void evictVersion(int64_t num) override
    {
        evictVersions({num});
    }

    void evictVersions(const std::vector<int64_t>& nums) override
    {
        begin();
        try {
            for (int64_t num : nums) {
                auto s = prepare("DELETE FROM version WHERE num=?");
                sqlite3_bind_int64(s, 1, num);
                step(s);
            }
            collectEntities();
            // what dropVersions() left went with it
            clearUncollected();
            commit();
        }
        catch (...) {
            rollback();
            throw;
        }
    }

    void dropVersions(const std::vector<int64_t>& nums) override
    {
        if (nums.empty())
            return;
        begin();
        try {
            for (int64_t num : nums) {
                auto s = prepare("DELETE FROM version WHERE num=?");
                sqlite3_bind_int64(s, 1, num);
                step(s);
            }
            setMeta(UncollectedKey, "1");
            commit();
        }
        catch (...) {
            rollback();
            throw;
        }
    }

    bool collect(const std::function<bool()>& giveWay) override
    {
        // SQLite asks every so many steps of a statement, whichever it is --
        // the graph's reading, the temporary table, the deleting: a
        // collection gives way all through, to its commit. The walk in
        // memory asks for itself (walk()).
        yield = giveWay ? &giveWay : nullptr;
        yielded = false;
        if (yield)
            sqlite3_progress_handler(db, 1000, &SQLiteStore::askToGiveWay, this);
        struct Done
        {
            SQLiteStore& store;
            ~Done()
            {
                if (store.yield)
                    sqlite3_progress_handler(store.db, 0, nullptr, nullptr);
                store.yield = nullptr;
            }
        } done {*this};
        begin();
        try {
            collectEntities();
            clearUncollected();
            commit();
        }
        catch (...) {
            rollback();
            if (yielded)
                return false;
            throw;
        }
        Collections.fetch_add(1, std::memory_order_relaxed);
        return true;
    }

    bool uncollected() override
    {
        return !getMeta(UncollectedKey).empty();
    }

    /// The mark's row goes, not its value alone: a file saved after a
    /// collection holds nothing of it.
    void clearUncollected()
    {
        auto s = prepare("DELETE FROM meta WHERE key=?");
        bindText(s, 1, UncollectedKey);
        step(s);
    }

    int64_t environment(const std::string& json) override
    {
        auto s = prepare("SELECT id FROM environment WHERE json=?");
        bindText(s, 1, json);
        if (stepRow(s)) {
            int64_t id = sqlite3_column_int64(s, 0);
            sqlite3_reset(s);
            return id;
        }
        sqlite3_reset(s);
        // OR IGNORE and read back: another connection may have added it
        // between (sec 29.1, 37.7 item 7).
        s = prepare("INSERT OR IGNORE INTO environment(json) VALUES(?)");
        bindText(s, 1, json);
        step(s);
        s = prepare("SELECT id FROM environment WHERE json=?");
        bindText(s, 1, json);
        int64_t id = 0;
        if (stepRow(s))
            id = sqlite3_column_int64(s, 0);
        sqlite3_reset(s);
        return id;
    }

    std::string environmentJson(int64_t id) override
    {
        auto s = prepare("SELECT json FROM environment WHERE id=?");
        sqlite3_bind_int64(s, 1, id);
        std::string v;
        if (stepRow(s))
            v = text(s, 0);
        sqlite3_reset(s);
        return v;
    }

    int64_t user(const std::string& kind, const std::string& name) override
    {
        auto find = prepare("SELECT id FROM user WHERE kind=? AND name=?");
        bindText(find, 1, kind);
        bindText(find, 2, name);
        int64_t id = 0;
        if (stepRow(find))
            id = sqlite3_column_int64(find, 0);
        sqlite3_reset(find);
        if (id)
            return id;
        auto s = prepare("INSERT OR IGNORE INTO user(kind,name) VALUES(?,?)");
        bindText(s, 1, kind);
        bindText(s, 2, name);
        step(s);
        find = prepare("SELECT id FROM user WHERE kind=? AND name=?");
        bindText(find, 1, kind);
        bindText(find, 2, name);
        if (stepRow(find))
            id = sqlite3_column_int64(find, 0);
        sqlite3_reset(find);
        return id;
    }

    std::vector<LogUser> users() override
    {
        auto s = prepare("SELECT id,kind,name,parent FROM user ORDER BY id");
        std::vector<LogUser> out;
        while (stepRow(s)) {
            LogUser r;
            r.id = sqlite3_column_int64(s, 0);
            r.kind = text(s, 1);
            r.name = text(s, 2);
            r.parent = sqlite3_column_int64(s, 3);
            out.push_back(std::move(r));
        }
        sqlite3_reset(s);
        return out;
    }

    void setUserParent(int64_t user, int64_t parent) override
    {
        auto s = prepare("UPDATE user SET parent=? WHERE id=?");
        sqlite3_bind_int64(s, 1, parent);
        sqlite3_bind_int64(s, 2, user);
        step(s);
    }

    int64_t openSession(int64_t env, int64_t user, const std::string& host,
                        const std::string& access, const std::string& uuid,
                        double opened) override
    {
        auto s = prepare("INSERT INTO session(env,user,host,access,opened,closed,uuid)"
                         " VALUES(?,?,?,?,?,0,?)");
        sqlite3_bind_int64(s, 1, env);
        sqlite3_bind_int64(s, 2, user);
        bindText(s, 3, host);
        bindText(s, 4, access);
        sqlite3_bind_double(s, 5, opened);
        bindText(s, 6, uuid);
        step(s);
        return sqlite3_last_insert_rowid(db);
    }

    bool rowId(int64_t seq, LogRowId& id) override
    {
        auto s = prepare("SELECT s.uuid, t.ord FROM txn t JOIN session s ON s.id=t.session"
                         " WHERE t.seq=?");
        sqlite3_bind_int64(s, 1, seq);
        bool found = false;
        if (stepRow(s)) {
            id.session = text(s, 0);
            id.ordinal = sqlite3_column_int64(s, 1);
            found = !id.session.empty() && id.ordinal > 0;
        }
        sqlite3_reset(s);
        return found;
    }

    int64_t findRow(const LogRowId& id) override
    {
        if (id.session.empty() || id.ordinal <= 0)
            return 0;
        auto s = prepare("SELECT t.seq FROM txn t JOIN session s ON s.id=t.session"
                         " WHERE s.uuid=? AND t.ord=? ORDER BY t.seq LIMIT 1");
        bindText(s, 1, id.session);
        sqlite3_bind_int64(s, 2, id.ordinal);
        int64_t seq = 0;
        if (stepRow(s))
            seq = sqlite3_column_int64(s, 0);
        sqlite3_reset(s);
        return seq;
    }

    void closeSession(int64_t id, double closed) override
    {
        auto s = prepare("UPDATE session SET closed=? WHERE id=?");
        sqlite3_bind_double(s, 1, closed);
        sqlite3_bind_int64(s, 2, id);
        step(s);
    }

    std::vector<LogSession> sessions() override
    {
        auto s = prepare("SELECT id,env,user,host,access,opened,closed,uuid FROM session"
                         " ORDER BY id");
        std::vector<LogSession> out;
        while (stepRow(s)) {
            LogSession r;
            r.id = sqlite3_column_int64(s, 0);
            r.env = sqlite3_column_int64(s, 1);
            r.user = sqlite3_column_int64(s, 2);
            r.host = text(s, 3);
            r.access = text(s, 4);
            r.opened = sqlite3_column_double(s, 5);
            r.closed = sqlite3_column_double(s, 6);
            r.uuid = text(s, 7);
            out.push_back(std::move(r));
        }
        sqlite3_reset(s);
        return out;
    }

    int64_t addVersion(LogVersion& v, const std::vector<LogManifestEntry>& manifest) override
    {
        begin();
        try {
            v.manifest = putManifest(manifest);
            auto s = prepare("INSERT INTO version(num,uuid,branch,kind,name,seq,env,docxml_hash,"
                             "schema,created,manifest,cause,comment)"
                             " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)");
            if (v.num > 0)
                sqlite3_bind_int64(s, 1, v.num);
            else
                sqlite3_bind_null(s, 1);
            bindText(s, 2, v.uuid);
            sqlite3_bind_int64(s, 3, v.branch);
            bindText(s, 4, v.kind);
            bindText(s, 5, v.name);
            sqlite3_bind_int64(s, 6, v.seq);
            sqlite3_bind_int64(s, 7, v.env);
            bindText(s, 8, v.docxml_hash);
            sqlite3_bind_int(s, 9, v.schema);
            sqlite3_bind_double(s, 10, v.created);
            bindHash(s, 11, v.manifest);
            bindText(s, 12, v.cause);
            bindText(s, 13, v.comment);
            step(s);
            v.num = sqlite3_last_insert_rowid(db);
            commit();
        }
        catch (...) {
            rollback();
            throw;
        }
        return v.num;
    }

    static void readVersion(sqlite3_stmt* s, LogVersion& v)
    {
        v.num = sqlite3_column_int64(s, 0);
        v.uuid = text(s, 1);
        v.branch = sqlite3_column_int64(s, 2);
        v.kind = text(s, 3);
        v.name = text(s, 4);
        v.seq = sqlite3_column_int64(s, 5);
        v.env = sqlite3_column_int64(s, 6);
        v.docxml_hash = text(s, 7);
        v.schema = sqlite3_column_int(s, 8);
        v.created = sqlite3_column_double(s, 9);
        v.manifest = columnHash(s, 10);
        v.cause = text(s, 11);
        v.comment = text(s, 12);
    }

    int64_t lastVersion() override
    {
        auto s = prepare("SELECT MAX(num) FROM version");
        int64_t n = 0;
        if (stepRow(s))
            n = sqlite3_column_int64(s, 0);
        sqlite3_reset(s);
        return n;
    }

    std::vector<LogVersion> versions() override
    {
        auto s = prepare("SELECT " + versionColumns() + " FROM version ORDER BY num");
        std::vector<LogVersion> out;
        while (stepRow(s)) {
            LogVersion v;
            readVersion(s, v);
            out.push_back(std::move(v));
        }
        sqlite3_reset(s);
        return out;
    }

    bool getVersion(int64_t num, LogVersion& v) override
    {
        auto s = prepare("SELECT " + versionColumns() + " FROM version WHERE num=?");
        sqlite3_bind_int64(s, 1, num);
        bool found = stepRow(s);
        if (found)
            readVersion(s, v);
        sqlite3_reset(s);
        return found;
    }

    bool findVersion(const std::string& hash, LogVersion& v) override
    {
        auto s = prepare("SELECT " + versionColumns()
                         + " FROM version WHERE docxml_hash=? ORDER BY num DESC LIMIT 1");
        bindText(s, 1, hash);
        bool found = stepRow(s);
        if (found)
            readVersion(s, v);
        sqlite3_reset(s);
        return found;
    }

    std::vector<LogManifestEntry> manifest(int64_t num) override
    {
        auto s = prepare("SELECT manifest FROM version WHERE num=?");
        sqlite3_bind_int64(s, 1, num);
        std::string hash;
        if (stepRow(s))
            hash = columnHash(s, 0);
        sqlite3_reset(s);
        std::vector<LogManifestEntry> out;
        if (!hash.empty() && !readManifest(hash, out))
            FC_ERR("transaction log: the manifest of version " << num << " cannot be read");
        return out;
    }

    static void readBranch(sqlite3_stmt* s, LogBranch& b)
    {
        b.id = sqlite3_column_int64(s, 0);
        b.name = text(s, 1);
        b.fromVersion = sqlite3_column_int64(s, 2);
        b.fromSeq = sqlite3_column_int64(s, 3);
        b.head = sqlite3_column_int64(s, 4);
        b.idBase = static_cast<long>(sqlite3_column_int64(s, 5));
        b.lastId = static_cast<long>(sqlite3_column_int64(s, 6));
        b.created = sqlite3_column_double(s, 7);
        b.closed = sqlite3_column_double(s, 8);
        b.target = sqlite3_column_int64(s, 9);
        b.joined = sqlite3_column_int64(s, 10);
    }

    std::vector<LogBranch> branches() override
    {
        auto s = prepare("SELECT id,name,from_version,from_seq,head_seq,id_base,last_id,created,closed,"
                         "target,joined FROM branch ORDER BY id");
        std::vector<LogBranch> out;
        while (stepRow(s)) {
            LogBranch b;
            readBranch(s, b);
            out.push_back(std::move(b));
        }
        sqlite3_reset(s);
        return out;
    }

    bool getBranch(int64_t id, LogBranch& b) override
    {
        auto s = prepare("SELECT id,name,from_version,from_seq,head_seq,id_base,last_id,created,closed,"
                         "target,joined FROM branch WHERE id=?");
        sqlite3_bind_int64(s, 1, id);
        bool found = stepRow(s);
        if (found)
            readBranch(s, b);
        sqlite3_reset(s);
        return found;
    }

    bool findBranch(const std::string& name, LogBranch& b) override
    {
        auto s = prepare("SELECT id,name,from_version,from_seq,head_seq,id_base,last_id,created,closed,"
                         "target,joined FROM branch WHERE name=?");
        bindText(s, 1, name);
        bool found = stepRow(s);
        if (found)
            readBranch(s, b);
        sqlite3_reset(s);
        return found;
    }

    int64_t addBranch(LogBranch& b) override
    {
        if (b.id <= 0) {
            // Past every id any row has named, not only the live branches':
            // a deleted branch's id stays on the versions kept from it.
            auto m = prepare("SELECT MAX(x) FROM (SELECT MAX(id) AS x FROM branch"
                             " UNION ALL SELECT MAX(branch) FROM txn"
                             " UNION ALL SELECT MAX(CAST(branch AS INTEGER)) FROM version)");
            b.id = 1;
            if (stepRow(m))
                b.id = sqlite3_column_int64(m, 0) + 1;
            sqlite3_reset(m);
        }
        auto s = prepare("INSERT INTO branch(id,name,from_version,from_seq,head_seq,id_base,"
                         "last_id,created,closed,target,joined) VALUES(?,?,?,?,?,?,?,?,?,?,?)");
        sqlite3_bind_int64(s, 1, b.id);
        bindText(s, 2, b.name);
        sqlite3_bind_int64(s, 3, b.fromVersion);
        sqlite3_bind_int64(s, 4, b.fromSeq);
        sqlite3_bind_int64(s, 5, b.head);
        sqlite3_bind_int64(s, 6, b.idBase);
        sqlite3_bind_int64(s, 7, b.lastId);
        sqlite3_bind_double(s, 8, b.created);
        sqlite3_bind_double(s, 9, b.closed);
        sqlite3_bind_int64(s, 10, b.target);
        sqlite3_bind_int64(s, 11, b.joined);
        step(s);
        b.id = sqlite3_last_insert_rowid(db);
        return b.id;
    }

    bool updateBranch(const LogBranch& b) override
    {
        auto s = prepare("UPDATE branch SET name=?, from_version=?, from_seq=?, id_base=?,"
                         " last_id=?, created=?, closed=?, target=?, joined=? WHERE id=?");
        bindText(s, 1, b.name);
        sqlite3_bind_int64(s, 2, b.fromVersion);
        sqlite3_bind_int64(s, 3, b.fromSeq);
        sqlite3_bind_int64(s, 4, b.idBase);
        sqlite3_bind_int64(s, 5, b.lastId);
        sqlite3_bind_double(s, 6, b.created);
        sqlite3_bind_double(s, 7, b.closed);
        sqlite3_bind_int64(s, 8, b.target);
        sqlite3_bind_int64(s, 9, b.joined);
        sqlite3_bind_int64(s, 10, b.id);
        step(s);
        return sqlite3_changes(db) > 0;
    }

    bool forwardBranch(int64_t id, int64_t head, const std::vector<int64_t>& seqs) override
    {
        begin();
        try {
            auto s = prepare("UPDATE branch SET head_seq=? WHERE id=?");
            sqlite3_bind_int64(s, 1, head);
            sqlite3_bind_int64(s, 2, id);
            step(s);
            const bool found = sqlite3_changes(db) > 0;
            for (int64_t seq : seqs) {
                s = prepare("UPDATE txn SET branch=? WHERE seq=?");
                sqlite3_bind_int64(s, 1, id);
                sqlite3_bind_int64(s, 2, seq);
                step(s);
                s = prepare("UPDATE version SET branch=? WHERE seq=?");
                sqlite3_bind_int64(s, 1, id);
                sqlite3_bind_int64(s, 2, seq);
                step(s);
            }
            commit();
            return found;
        }
        catch (...) {
            rollback();
            throw;
        }
    }

    void anchorVersions(const std::vector<int64_t>& seqs, int64_t to) override
    {
        batch([&]() {
            for (int64_t seq : seqs) {
                auto s = prepare("UPDATE version SET seq=? WHERE seq=?");
                sqlite3_bind_int64(s, 1, to);
                sqlite3_bind_int64(s, 2, seq);
                step(s);
            }
        });
    }

    bool removeBranch(int64_t id) override
    {
        bool found = false;
        batch([&]() {
            auto s = prepare("DELETE FROM branch WHERE id=?");
            sqlite3_bind_int64(s, 1, id);
            step(s);
            found = sqlite3_changes(db) > 0;
            // What was said of the branch goes with it (sec 32.25): the
            // access to it, and the requests to merge it or to merge into
            // it that are still open -- one that ended is kept as what
            // happened
            s = prepare("DELETE FROM access WHERE branch=?");
            sqlite3_bind_int64(s, 1, id);
            step(s);
            s = prepare("DELETE FROM mergerequest WHERE state='open' AND (source=? OR target=?)");
            sqlite3_bind_int64(s, 1, id);
            sqlite3_bind_int64(s, 2, id);
            step(s);
        });
        return found;
    }

    bool renameBranch(int64_t id, const std::string& name) override
    {
        auto s = prepare("UPDATE branch SET name=? WHERE id=?");
        bindText(s, 1, name);
        sqlite3_bind_int64(s, 2, id);
        step(s);
        return sqlite3_changes(db) > 0;
    }

    std::string getMeta(const std::string& key) override
    {
        auto s = prepare("SELECT value FROM meta WHERE key=?");
        bindText(s, 1, key);
        std::string v;
        if (stepRow(s))
            v = text(s, 0);
        sqlite3_reset(s);
        return v;
    }

    void setMeta(const std::string& key, const std::string& value) override
    {
        auto s = prepare("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)");
        bindText(s, 1, key);
        bindText(s, 2, value);
        step(s);
    }

    void holdFile(int64_t seq, const std::string& hash) override
    {
        auto s = prepare("INSERT OR REPLACE INTO heldfile(session,ord,file,branch)"
                         " SELECT session, ord, ?, 0 FROM txn WHERE seq=?");
        bindHash(s, 1, hash);
        sqlite3_bind_int64(s, 2, seq);
        step(s);
    }

    void setHeldFileBranch(int64_t seq, int64_t branch) override
    {
        auto s = prepare("UPDATE heldfile SET branch=? WHERE (session, ord) IN"
                         " (SELECT session, ord FROM txn WHERE seq=?)");
        sqlite3_bind_int64(s, 1, branch);
        sqlite3_bind_int64(s, 2, seq);
        step(s);
    }

    bool releaseFile(int64_t seq) override
    {
        begin();
        try {
            auto s = prepare("DELETE FROM heldfile WHERE (session, ord) IN"
                             " (SELECT session, ord FROM txn WHERE seq=?)");
            sqlite3_bind_int64(s, 1, seq);
            step(s);
            const bool held = sqlite3_changes(db) > 0;
            if (held)
                collectEntities();
            commit();
            return held;
        }
        catch (...) {
            rollback();
            throw;
        }
    }

    size_t releaseOrphanFiles() override
    {
        begin();
        try {
            exec("DELETE FROM heldfile WHERE NOT EXISTS (SELECT 1 FROM txn"
                 " WHERE txn.session=heldfile.session AND txn.ord=heldfile.ord)");
            const size_t gone = static_cast<size_t>(sqlite3_changes(db));
            if (gone)
                collectEntities();
            commit();
            return gone;
        }
        catch (...) {
            rollback();
            throw;
        }
    }

    std::vector<LogHeldFile> heldFiles() override
    {
        std::vector<LogHeldFile> out;
        // A copy read as it is (the guard's, a history opened from a file)
        // may be of before there was such a table.
        if (!hasRow("SELECT 1 FROM sqlite_master WHERE type='table' AND name='heldfile'"))
            return out;
        auto s = prepare("SELECT t.seq, h.file, h.branch FROM heldfile h JOIN txn t"
                         " ON t.session=h.session AND t.ord=h.ord ORDER BY t.seq");
        while (stepRow(s)) {
            LogHeldFile f;
            f.seq = sqlite3_column_int64(s, 0);
            f.hash = columnHash(s, 1);
            f.branch = sqlite3_column_int64(s, 2);
            out.push_back(std::move(f));
        }
        sqlite3_reset(s);
        return out;
    }

    std::vector<std::pair<std::string, std::string>>
    metaWithPrefix(const std::string& prefix) override
    {
        auto s = prepare("SELECT key, value FROM meta WHERE substr(key,1,?)=? ORDER BY key");
        sqlite3_bind_int64(s, 1, static_cast<sqlite3_int64>(prefix.size()));
        bindText(s, 2, prefix);
        std::vector<std::pair<std::string, std::string>> out;
        while (stepRow(s))
            out.emplace_back(text(s, 0), text(s, 1));
        sqlite3_reset(s);
        return out;
    }

private:
    void exec(const std::string& sql)
    {
        exec(sql.c_str());
    }

    void exec(const char* sql)
    {
        char* err = nullptr;
        if (sqlite3_exec(db, sql, nullptr, nullptr, &err) != SQLITE_OK) {
            std::string msg = err ? err : "unknown";
            sqlite3_free(err);
            THROWM(Base::RuntimeError, std::string("Transaction log: ") + msg + " in " + sql);
        }
    }

    /// How many transactions are open: the SQL one, and a savepoint for each
    /// begin() made inside it. Every write of the store opens its own; inside
    /// a batch (beginBatch(), a version's write) that is a savepoint, so it
    /// still undoes itself alone on an error and commits with the batch.
    int depth = 0;
    /// A collect() that gives way: whom it asks, and that it was told to.
    const std::function<bool()>* yield = nullptr;
    bool yielded = false;

    static int askToGiveWay(void* self)
    {
        auto store = static_cast<SQLiteStore*>(self);
        if (store->yield && (*store->yield)()) {
            store->yielded = true;
            return 1;   // the statement is interrupted
        }
        return 0;
    }

    void begin()
    {
        if (depth == 0)
            exec("BEGIN");
        else
            exec("SAVEPOINT s" + std::to_string(depth));
        ++depth;
    }

    void commit()
    {
        --depth;
        if (depth == 0)
            exec("COMMIT");
        else
            exec("RELEASE s" + std::to_string(depth));
    }

    /// An error's way out of a begin(): after a full disk, an I/O error or
    /// no memory SQLite has rolled back by itself -- the whole transaction,
    /// savepoints and all -- and a ROLLBACK that throws there would replace
    /// the error that matters.
    void rollback()
    {
        // A name made in the transaction is gone with it.
        nameIds.clear();
        nameTexts.clear();
        if (sqlite3_get_autocommit(db) != 0) {
            depth = 0;   // nothing left open
            return;
        }
        if (depth > 1) {
            // the innermost savepoint, the batch around it left open
            --depth;
            const std::string sp = "s" + std::to_string(depth);
            sqlite3_exec(db, ("ROLLBACK TO " + sp).c_str(), nullptr, nullptr, nullptr);
            sqlite3_exec(db, ("RELEASE " + sp).c_str(), nullptr, nullptr, nullptr);
            return;
        }
        depth = 0;
        sqlite3_exec(db, "ROLLBACK", nullptr, nullptr, nullptr);
    }

public:
    void beginBatch() override
    {
        begin();
    }

    void commitBatch() override
    {
        commit();
    }

    void rollbackBatch() override
    {
        rollback();
    }

private:

    /// A batch of statements as one SQL transaction.
    template<class F>
    void batch(F&& body)
    {
        begin();
        try {
            body();
            commit();
        }
        catch (...) {
            rollback();
            throw;
        }
    }

    sqlite3_stmt* prepare(const std::string& sql)
    {
        return prepare(sql.c_str());
    }

    sqlite3_stmt* prepare(const char* sql)
    {
        auto it = stmts.find(sql);
        if (it != stmts.end()) {
            sqlite3_reset(it->second);
            sqlite3_clear_bindings(it->second);
            return it->second;
        }
        sqlite3_stmt* s = nullptr;
        if (sqlite3_prepare_v2(db, sql, -1, &s, nullptr) != SQLITE_OK)
            THROWM(Base::RuntimeError, std::string("Transaction log: ") + sqlite3_errmsg(db)
                                       + " preparing " + sql);
        stmts[sql] = s;
        return s;
    }

    void step(sqlite3_stmt* s)
    {
        int rc = sqlite3_step(s);
        if (rc != SQLITE_DONE && rc != SQLITE_ROW) {
            std::string msg = sqlite3_errmsg(db);
            sqlite3_reset(s);
            THROWM(Base::RuntimeError, "Transaction log: " + msg);
        }
        sqlite3_reset(s);
    }

    static void bindText(sqlite3_stmt* s, int i, const std::string& v)
    {
        sqlite3_bind_text(s, i, v.data(), static_cast<int>(v.size()), SQLITE_TRANSIENT);
    }

    static std::string text(sqlite3_stmt* s, int col)
    {
        // The whole of it, as bindText wrote it: not up to the first NUL.
        const unsigned char* t = sqlite3_column_text(s, col);
        if (!t)
            return {};
        return std::string(reinterpret_cast<const char*>(t),
                           static_cast<size_t>(sqlite3_column_bytes(s, col)));
    }

    /// A hash into an `entity` or `ref` column, or a version's manifest
    /// (packHash); every other hash column is text.
    static void bindHash(sqlite3_stmt* s, int i, const std::string& v)
    {
        unsigned char packed[20];
        if (packHash(v.data(), v.size(), packed))
            sqlite3_bind_blob(s, i, packed, 20, SQLITE_TRANSIENT);
        else
            bindText(s, i, v);
    }

    /** The id of `name` in the table `name` (sec 37.4 P2), made on first use;
     * 0 for the empty name. Inside the caller's SQL transaction: a rollback
     * forgets what it made (rollback()).
     */
    int64_t nameId(const std::string& name)
    {
        if (name.empty())
            return 0;
        auto it = nameIds.find(name);
        if (it != nameIds.end())
            return it->second;
        auto s = prepare("INSERT OR IGNORE INTO name(text) VALUES(?)");
        bindText(s, 1, name);
        step(s);
        int64_t id = 0;
        if (!findName(name, id))
            THROWM(Base::RuntimeError, "Transaction log: cannot name " + name);
        return id;
    }

    /// The id of `name` if the table has it, for a query: false if not.
    bool findName(const std::string& name, int64_t& id)
    {
        if (name.empty()) {
            id = 0;
            return true;
        }
        auto it = nameIds.find(name);
        if (it != nameIds.end()) {
            id = it->second;
            return true;
        }
        auto s = prepare("SELECT id FROM name WHERE text=?");
        bindText(s, 1, name);
        const bool found = stepRow(s);
        if (found) {
            id = sqlite3_column_int64(s, 0);
            nameIds.emplace(name, id);
            nameTexts.emplace(id, name);
        }
        sqlite3_reset(s);
        return found;
    }

    /// A name column as text: an id of `name`, or text as a row written
    /// before the layout holds it.
    std::string columnName(sqlite3_stmt* s, int col)
    {
        if (sqlite3_column_type(s, col) != SQLITE_INTEGER)
            return text(s, col);
        return nameOf(sqlite3_column_int64(s, col));
    }

    /// The name of id `id` of the table `name`, empty for 0 or none.
    std::string nameOf(int64_t id)
    {
        if (id == 0)
            return {};
        auto it = nameTexts.find(id);
        if (it != nameTexts.end())
            return it->second;
        auto q = prepare("SELECT text FROM name WHERE id=?");
        sqlite3_bind_int64(q, 1, id);
        std::string out;
        if (stepRow(q)) {
            out = text(q, 0);
            nameIds.emplace(out, id);
            nameTexts.emplace(id, out);
        }
        sqlite3_reset(q);
        return out;
    }

    /** A row's script as the store keeps it (sec 37.4 P3). A record's
     * per-object property names -- `p` and `q` of a recompute's, an undo's,
     * a redo's, a restore's (27.58, 27.63) -- go as ids of `name`, and a
     * script past 128 bytes is compressed. Either way it is a blob led by a
     * tag: `J` the record with ids, `Z` the same compressed, `z` a script
     * compressed as it is. A script neither changes is text, as every row
     * before the layout. columnScript() gives back the same JSON, its keys
     * in their order.
     */
    void bindScript(sqlite3_stmt* s, int i, const std::string& script)
    {
        std::string payload;
        char tag = 0;
        if (script.size() > 2 && script[0] == '{'
                && script.find("\"objects\"") != std::string::npos) {
            auto j = nlohmann::ordered_json::parse(script, nullptr, false);
            bool named = false;
            if (j.is_object() && j.contains("objects") && j["objects"].is_array()) {
                for (auto& e : j["objects"]) {
                    if (!e.is_object())
                        continue;
                    for (const char* key : {"p", "q"}) {
                        if (!e.contains(key) || !e[key].is_array())
                            continue;
                        bool all = true;
                        for (const auto& n : e[key])
                            all = all && n.is_string();
                        if (!all)
                            continue;
                        nlohmann::ordered_json ids = nlohmann::ordered_json::array();
                        for (const auto& n : e[key])
                            ids.push_back(nameId(n.get<std::string>()));
                        e[key] = std::move(ids);
                        named = true;
                    }
                }
            }
            if (named) {
                payload = j.dump();
                tag = 'J';
            }
        }
        if (!tag) {
            if (script.size() <= 128) {
                bindText(s, i, script);
                return;
            }
            payload = script;
        }
        bindPayload(s, i, tag, std::move(payload));
    }

    /// The text of a script column as bindScript() stores it: `tag` 'J' for one
    /// with its names as ids, 0 for the text as it is; packed where that is
    /// shorter.
    static void bindPayload(sqlite3_stmt* s, int i, char tag, std::string payload)
    {
#ifdef FC_HAVE_ZSTD
        if (payload.size() > 128) {
            std::string out(ZSTD_compressBound(payload.size()), '\0');
            const size_t n = ZSTD_compress(out.data(), out.size(), payload.data(), payload.size(), 3);
            if (!ZSTD_isError(n) && n < payload.size()) {
                out.resize(n);
                payload = std::move(out);
                tag = tag ? 'Z' : 'z';
            }
        }
#endif
        if (!tag) {
            bindText(s, i, payload);
            return;
        }
        std::string blob(1, tag);
        blob += payload;
        sqlite3_bind_blob(s, i, blob.data(), static_cast<int>(blob.size()), SQLITE_TRANSIENT);
    }

    /// A script column's text as stored, unpacked, and whether it has its names
    /// as ids: `tag` 'J', else 0 (bindPayload).
    static std::string columnPayload(sqlite3_stmt* s, int col, char& tag)
    {
        tag = 0;
        if (sqlite3_column_type(s, col) != SQLITE_BLOB)
            return text(s, col);
        const auto* b = static_cast<const char*>(sqlite3_column_blob(s, col));
        const int n = sqlite3_column_bytes(s, col);
        if (!b || n < 1)
            return {};
        const char form = b[0];
        std::string payload(b + 1, static_cast<size_t>(n - 1));
        if (form == 'Z' || form == 'z') {
#ifdef FC_HAVE_ZSTD
            const unsigned long long size =
                ZSTD_getFrameContentSize(payload.data(), payload.size());
            if (size == ZSTD_CONTENTSIZE_ERROR || size == ZSTD_CONTENTSIZE_UNKNOWN)
                THROWM(Base::RuntimeError, "Transaction log: a row's script cannot be read");
            std::string out(static_cast<size_t>(size), '\0');
            const size_t got = ZSTD_decompress(out.data(), out.size(), payload.data(),
                                               payload.size());
            if (ZSTD_isError(got))
                THROWM(Base::RuntimeError, "Transaction log: a row's script cannot be read");
            out.resize(got);
            payload = std::move(out);
#else
            THROWM(Base::RuntimeError,
                   "Transaction log: a row's script is compressed and this build has no zstd");
#endif
        }
        if (form == 'z')
            return payload;
        if (form != 'J' && form != 'Z')
            THROWM(Base::RuntimeError, "Transaction log: a row's script of an unknown form");
        tag = 'J';
        return payload;
    }

    /// A script column as the row's JSON (bindScript).
    std::string columnScript(sqlite3_stmt* s, int col)
    {
        char tag = 0;
        std::string payload = columnPayload(s, col, tag);
        if (!tag)
            return payload;
        auto j = nlohmann::ordered_json::parse(payload, nullptr, false);
        if (j.is_discarded())
            THROWM(Base::RuntimeError, "Transaction log: a row's script cannot be read");
        if (j.is_object() && j.contains("objects") && j["objects"].is_array()) {
            for (auto& e : j["objects"]) {
                if (!e.is_object())
                    continue;
                for (const char* key : {"p", "q"}) {
                    if (!e.contains(key) || !e[key].is_array())
                        continue;
                    nlohmann::ordered_json names = nlohmann::ordered_json::array();
                    for (const auto& id : e[key])
                        names.push_back(id.is_number_integer() ? nameOf(id.get<int64_t>())
                                                               : std::string());
                    e[key] = std::move(names);
                }
            }
        }
        return j.dump();
    }

    /// Bind a name column: the id of `name`, made if new.
    void bindName(sqlite3_stmt* s, int i, const std::string& name)
    {
        sqlite3_bind_int64(s, i, nameId(name));
    }

    static std::string columnHash(sqlite3_stmt* s, int col)
    {
        if (sqlite3_column_type(s, col) != SQLITE_BLOB || sqlite3_column_bytes(s, col) != 20)
            return text(s, col);
        static const char digits[] = "0123456789abcdef";
        const auto* b = static_cast<const unsigned char*>(sqlite3_column_blob(s, col));
        std::string out(40, '0');
        for (int i = 0; i < 20; ++i) {
            out[2 * i] = digits[b[i] >> 4];
            out[2 * i + 1] = digits[b[i] & 15];
        }
        return out;
    }

    sqlite3* db {nullptr};
    /// The copy a file carries, brought up to date (openSQLiteCopy()).
    bool copy {false};
    /// `version` has `cause` and `comment` (versionColumns())
    bool versionExtras {false};
    /// The store has txn.view (register 649); one read as it is may not
    bool txnView {false};
#ifdef FC_SQLITE_SESSION
    /// What changed since beginChanges().
    sqlite3_session* session {nullptr};
#endif
    std::map<std::string, sqlite3_stmt*> stmts;
    /// The table `name` as read and written (nameId, columnName).
    std::unordered_map<std::string, int64_t> nameIds;
    std::unordered_map<int64_t, std::string> nameTexts;
};

} // namespace

int64_t TransactionStore::sqlCommits(bool reset)
{
    return reset ? SqlCommits.exchange(0) : SqlCommits.load();
}

int64_t TransactionStore::graphWalks(bool reset)
{
    return reset ? GraphWalks.exchange(0) : GraphWalks.load();
}

int64_t TransactionStore::collections(bool reset)
{
    return reset ? Collections.exchange(0) : Collections.load();
}

namespace
{

/// A connection of its own to a database file, closed with it
struct PlainDb
{
    PlainDb(const std::string& path, int flags)
        : path(path)
    {
        if (sqlite3_open_v2(path.c_str(), &db, flags, nullptr) != SQLITE_OK) {
            const std::string why = db ? sqlite3_errmsg(db) : "cannot allocate";
            sqlite3_close(db);
            THROWM(Base::RuntimeError, "Cannot open '" + path + "': " + why);
        }
        sqlite3_busy_timeout(db, 5000);
    }
    ~PlainDb()
    {
        sqlite3_close(db);
    }
    PlainDb(const PlainDb&) = delete;
    PlainDb& operator=(const PlainDb&) = delete;

    std::string path;
    sqlite3* db {nullptr};
};

}  // namespace

CrashRecovery::Session CrashRecovery::look(const std::string& dir)
{
    Session out;
    const std::string path = dir + "/history/log.db";
    sqlite3* db = nullptr;
    int rc = sqlite3_open_v2(path.c_str(), &db, SQLITE_OPEN_READWRITE, nullptr);
    // The first row's first value of `sql`, empty for none
    auto value = [&db, &rc](const char* sql) {
        std::string text;
        sqlite3_stmt* stmt = nullptr;
        if (rc == SQLITE_OK) {
            rc = sqlite3_prepare_v2(db, sql, -1, &stmt, nullptr);
        }
        if (rc == SQLITE_OK) {
            const int row = sqlite3_step(stmt);
            if (row == SQLITE_ROW) {
                if (const auto* value = sqlite3_column_text(stmt, 0)) {
                    text = reinterpret_cast<const char*>(value);
                }
            }
            else if (row != SQLITE_DONE) {
                rc = row;
            }
        }
        sqlite3_finalize(stmt);
        return text;
    };
    if (rc == SQLITE_OK) {
        sqlite3_busy_timeout(db, 5000);
        sqlite3_db_config(db, SQLITE_DBCONFIG_NO_CKPT_ON_CLOSE, 1, nullptr);
        const int version = std::atoi(value("PRAGMA user_version").c_str());
        if (version > StoreVersion) {
            out.trouble = "a newer version of this program wrote its history";
        }
        else if (version > 0) {   // else nothing was written in it yet
            out.label = value("SELECT value FROM meta WHERE key='label'");
            out.fileName = value("SELECT value FROM meta WHERE key='file'");
        }
    }
    if (rc != SQLITE_OK) {
        const int system = db ? sqlite3_system_errno(db) : 0;
        const int kind = rc & 0xff;
        bool held = kind == SQLITE_BUSY || kind == SQLITE_LOCKED;
#ifdef _WIN32
        held = held || ((kind == SQLITE_CANTOPEN || kind == SQLITE_IOERR)
                        && (system == 32 || system == 33));   // a sharing or a lock violation
#endif
        if (held) {
            out.trouble = "its history is in use by another program, a virus scanner or a backup "
                          "for example. Close that program, or let it finish, and try again";
        }
        else if (kind == SQLITE_NOTADB || kind == SQLITE_CORRUPT) {
            out.trouble = "its history, the file 'history/log.db', is damaged";
        }
        else {
            out.trouble = "its history cannot be read: "
                + (kind == SQLITE_CANTOPEN && system
                       ? std::error_code(system, std::system_category()).message()
                       : std::string(sqlite3_errstr(rc)));
        }
        FC_ERR("transaction log: cannot read " << path << ": " << sqlite3_errstr(rc)
               << ", system error " << system);
    }
    sqlite3_close(db);
    return out;
}

void CrashRecovery::copyStore(const std::string& from, const std::string& to)
{
    auto drop = [&to]() {
        for (const char* suffix : {"", "-wal", "-shm", "-journal"}) {
            Base::FileInfo(to + suffix).deleteFile();
        }
    };
    std::string why;
    try {
        PlainDb source(from, SQLITE_OPEN_READWRITE);
        // Read, not tidied: closing it would fold the WAL into the file
        sqlite3_db_config(source.db, SQLITE_DBCONFIG_NO_CKPT_ON_CLOSE, 1, nullptr);
        PlainDb target(to, SQLITE_OPEN_READWRITE | SQLITE_OPEN_CREATE);
        sqlite3_backup* backup = sqlite3_backup_init(target.db, "main", source.db, "main");
        int rc = SQLITE_ERROR;
        if (backup) {
            // All of it in one step, one state of the store; asked again
            // for a while where somebody holds a lock on it
            for (int tries = 0; tries < 100; ++tries) {
                rc = sqlite3_backup_step(backup, -1);
                if (rc != SQLITE_BUSY && rc != SQLITE_LOCKED) {
                    break;
                }
                sqlite3_sleep(50);
            }
            // which says nothing of a step that never got its lock
            const int end = sqlite3_backup_finish(backup);
            rc = rc == SQLITE_DONE ? end : (rc == SQLITE_OK ? SQLITE_ERROR : rc);
        }
        if (rc != SQLITE_OK) {
            why = sqlite3_errstr(rc);
        }
    }
    catch (const Base::Exception& e) {
        why = e.what();
    }
    if (why.empty() && !syncStore(to)) {
        why = "it could not be written to the disk";
    }
    if (!why.empty()) {
        drop();
        THROWM(Base::RuntimeError, "its history could not be copied: " + why);
    }
}

bool CrashRecovery::syncStore(const std::string& path)
{
    // The checkpoint flushes the WAL and then the database it is folded into
    try {
        PlainDb store(path, SQLITE_OPEN_READWRITE);
        sqlite3_exec(store.db, "PRAGMA synchronous=FULL", nullptr, nullptr, nullptr);
        return sqlite3_wal_checkpoint_v2(store.db, "main", SQLITE_CHECKPOINT_FULL, nullptr, nullptr)
            == SQLITE_OK;
    }
    catch (const Base::Exception& e) {
        FC_WARN("transaction log: " << e.what());
    }
    return false;
}

std::unique_ptr<TransactionStore> TransactionStore::openSQLite(const std::string& path,
                                                               bool readOnly)
{
    return std::make_unique<SQLiteStore>(path, readOnly);
}

std::unique_ptr<TransactionStore> TransactionStore::openSQLiteReader(const std::string& path,
                                                                    int busyMs)
{
    return std::make_unique<SQLiteStore>(path, true, false, true, busyMs);
}

std::unique_ptr<TransactionStore> TransactionStore::openSQLiteCopy(const std::string& path)
{
    return std::make_unique<SQLiteStore>(path, false, true);
}
