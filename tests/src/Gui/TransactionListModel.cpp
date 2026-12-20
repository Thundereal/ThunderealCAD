// SPDX-License-Identifier: LGPL-2.1-or-later

/** The transaction panel's list as a model over the store (register 343).
 *
 * Judged alone, before the panel's views use it: fed a store made here,
 * its rows, texts and roles are the store's rows as the list showed them;
 * its filters show what the list's did; a filter text is matched by a
 * scan the event loop runs in slices, a newer text cancelling it; texts
 * are read for the rows asked for only, a block at a time, few kept; rows
 * the store gains come in at the top without a reset where that is all
 * that changed, and as a reset where the rows shown change below.
 */

#include <memory>
#include <set>
#include <string>

#if defined(_WIN32)
#include <windows.h>
#include <psapi.h>
#elif defined(__APPLE__)
#include <mach/mach.h>
#else
#include <fstream>
#endif

#include <QDateTime>
#include <QSignalSpy>
#include <QTest>

#include <App/Application.h>
#include <App/TransactionStore.h>
#include <Base/FileInfo.h>

#include "Gui/TransactionListModel.h"
#include <src/App/InitApplication.h>

using Model = Gui::TransactionListModel;

class testTransactionListModel: public QObject
{
    Q_OBJECT

public:
    testTransactionListModel()
    {
        tests::initApplication();
    }

private:
    std::string path;
    std::unique_ptr<App::TransactionStore> store;

    int64_t row(int64_t parent,
                int64_t branch,
                const std::string& kind,
                const std::string& name,
                const std::string& script,
                bool withOp)
    {
        App::LogTransaction t;
        t.parent = parent;
        t.branch = branch;
        t.kind = kind;
        t.name = name;
        t.origin = "python";
        t.script = script;
        t.time = 1700000000.0 + static_cast<double>(parent);
        std::vector<App::LogOp> ops;
        if (withOp) {
            ops.resize(1);
            ops[0].op = "set";
            ops[0].ckind = "obj";
            ops[0].cid = 7;
            ops[0].prop = "A";
            ops[0].vafter = name;
        }
        return store->append(t, ops);
    }

    /// n rows on main, every 5th a record and every 7th a login
    int64_t fill(int n, int64_t parent = 0)
    {
        for (int i = 0; i < n; ++i) {
            const bool record = i % 5 == 4;
            const bool login = i % 7 == 6;
            parent = row(parent,
                         1,
                         login ? "login" : (record ? "recompute" : "user"),
                         "Step " + std::to_string(i),
                         "App.a = " + std::to_string(i),
                         !record && !login);
        }
        return parent;
    }

    static QString text(const Model& m, int r, int c)
    {
        return m.data(m.index(r, c)).toString();
    }

private Q_SLOTS:
    void init()
    {
        path = Base::FileInfo::getTempFileName("txnmodel") + ".db";
        store = App::TransactionStore::openSQLite(path);
    }

    void cleanup()
    {
        store.reset();
        Base::FileInfo(path).deleteFile();
    }

    void rowsAreTheStoresNewestFirst()
    {
        fill(40);
        Model m;
        m.setStore(store.get());
        m.setFilters({QString(), true, false, true});
        m.reload();
        const auto full = store->transactions();
        QCOMPARE(m.rowCount(), static_cast<int>(full.size()));
        QCOMPARE(m.columnCount(), int(Model::ColCount));
        for (int r = 0; r < m.rowCount(); ++r) {
            const auto& t = full[full.size() - 1 - r];
            QCOMPARE(m.seqAt(r), t.seq);
            QCOMPARE(m.rowOf(t.seq), r);
            QCOMPARE(text(m, r, Model::ColSeq), QString::number(t.seq));
            QCOMPARE(text(m, r, Model::ColKind), QString::fromStdString(t.kind));
            QCOMPARE(text(m, r, Model::ColName), QString::fromStdString(t.name));
            QCOMPARE(text(m, r, Model::ColOrigin), QString::fromStdString(t.origin));
            QCOMPARE(text(m, r, Model::ColParent), QString::number(t.parent));
            QCOMPARE(text(m, r, Model::ColTime),
                     QDateTime::fromMSecsSinceEpoch(static_cast<qint64>(t.time * 1000))
                         .toString(QStringLiteral("HH:mm:ss.zzz")));
            QCOMPARE(m.data(m.index(r, Model::ColSeq), Model::RoleSeq).toLongLong(), t.seq);
            QCOMPARE(m.data(m.index(r, Model::ColParent), Model::RoleParent).toLongLong(),
                     t.parent);
            QCOMPARE(m.data(m.index(r, Model::ColName), Model::RoleScript).toString(),
                     QString::fromStdString(t.script));
            QCOMPARE(m.data(m.index(r, Model::ColName), Qt::ToolTipRole).toString(),
                     QString::fromStdString(t.script));
        }
        QCOMPARE(m.rowOf(1000000), -1);
        QCOMPARE(m.headerData(Model::ColSeq, Qt::Horizontal).toString(), QStringLiteral("Seq"));
    }

    void filtersShowWhatTheListShowed()
    {
        fill(70);
        Model m;
        m.setStore(store.get());
        m.reload();  // default: logins hidden, records shown
        int logins = 0, records = 0;
        for (const auto& h : m.rowHeads()) {
            logins += h.login ? 1 : 0;
            records += h.record ? 1 : 0;
        }
        QVERIFY(logins > 0 && records > 0);
        QCOMPARE(m.rowCount(), 70 - logins);
        m.setFilters({QString(), true, true, false});
        int both = 0;
        for (const auto& h : m.rowHeads()) {
            both += (h.login || h.record) ? 1 : 0;
        }
        QCOMPARE(m.rowCount(), 70 - both);
        m.setFilters({QString(), true, false, true});
        QCOMPARE(m.rowCount(), 70);
    }

    void aBranchShowsItsChain()
    {
        const int64_t a2 = fill(3);
        App::LogBranch side;
        side.name = "side";
        side.fromSeq = a2;
        side.head = a2;
        side.idBase = 100000;
        const int64_t sideId = store->addBranch(side);
        const int64_t s1 = row(a2, sideId, "user", "on side", "", true);
        const int64_t m1 = row(a2, 1, "user", "on main", "", true);
        int64_t head = m1;
        Model m;
        m.setStore(store.get(), [&head] {
            return head;
        });
        m.setFilters({QString(), false, false, true});
        m.reload();
        std::set<int64_t> shown(m.visibleSeqs().begin(), m.visibleSeqs().end());
        const auto chain = store->chainSeqs(m1);
        QCOMPARE(shown, std::set<int64_t>(chain.begin(), chain.end()));
        QCOMPARE(m.rowOf(s1), -1);
        head = s1;
        m.reload();
        QVERIFY(m.rowOf(s1) >= 0);
        QCOMPARE(m.rowOf(m1), -1);
    }

    void aFilterTextIsAScanInSlices()
    {
        fill(3000);
        Model m;
        m.setStore(store.get());
        m.setFilters({QString(), true, false, true});
        m.reload();
        QSignalSpy done(&m, &Model::scanFinished);
        // a text in a script only, in a name only, in a kind
        for (const QString& text :
             {QStringLiteral("a = 2999"), QStringLiteral("Step 12"), QStringLiteral("RECOMPUTE")}) {
            m.setFilters({text, true, false, true});
            QVERIFY(m.scanning());
            const int before = done.count();
            QVERIFY(QTest::qWaitFor(
                [&] {
                    return done.count() > before;
                },
                20000));
            // the reference: every row whose column texts or script hold it
            std::set<int64_t> expect;
            for (const auto& t : store->transactions()) {
                const QString all =
                    QString::fromStdString(t.kind + "|" + t.origin + "|" + t.name + "|" + t.script)
                    + QStringLiteral("|%1|%2").arg(t.seq).arg(t.parent);
                if (all.contains(text, Qt::CaseInsensitive)) {
                    expect.insert(t.seq);
                }
            }
            std::set<int64_t> shown(m.visibleSeqs().begin(), m.visibleSeqs().end());
            QCOMPARE(shown, expect);
        }
        // a newer text cancels the one running: only its scan ends
        m.setFilters({QStringLiteral("Step 1"), true, false, true});
        m.setFilters({QStringLiteral("Step 29"), true, false, true});
        const int before = done.count();
        QVERIFY(QTest::qWaitFor(
            [&] {
                return done.count() > before;
            },
            20000));
        QTest::qWait(50);
        QCOMPARE(done.count(), before + 1);
        for (int64_t seq : m.visibleSeqs()) {
            QVERIFY(m.data(m.index(m.rowOf(seq), Model::ColName))
                        .toString()
                        .contains(QStringLiteral("Step 29")));
        }
    }

    void textsAreReadForTheRowsAskedForOnly()
    {
        fill(5000);
        Model m;
        m.setStore(store.get());
        m.setFilters({QString(), true, false, true});
        m.reload();
        QCOMPARE(m.rowCount(), 5000);
        QCOMPARE(m.rowsRead(), qint64(0));
        // the numbers come from the skeleton
        QCOMPARE(text(m, 0, Model::ColSeq), QString::number(m.seqAt(0)));
        QCOMPARE(m.rowsRead(), qint64(0));
        // a text: the block holding the row -- the newest, the last block,
        // part of one where the rows do not fill it
        QVERIFY(!text(m, 0, Model::ColName).isEmpty());
        const qint64 lastBlock =
            5000 % Model::BlockRows ? 5000 % Model::BlockRows : Model::BlockRows;
        QCOMPARE(m.rowsRead(), lastBlock);
        for (int r = 1; r < lastBlock; ++r) {
            text(m, r, Model::ColName);
        }
        QCOMPARE(m.rowsRead(), lastBlock);
        text(m, static_cast<int>(lastBlock), Model::ColName);  // the next block
        QCOMPARE(m.rowsRead(), lastBlock + Model::BlockRows);
        // all of it, a row at a time: never more blocks held than the bound
        for (int r = 0; r < m.rowCount(); r += 97) {
            text(m, r, Model::ColName);
            QVERIFY(m.blocksHeld() <= Model::BlocksKept);
        }
    }

    void newRowsComeInAtTheTopWithoutAReset()
    {
        int64_t last = fill(20);
        Model m;
        m.setStore(store.get());
        m.setFilters({QString(), true, false, true});
        m.reload();
        QSignalSpy inserted(&m, &QAbstractItemModel::rowsInserted);
        QSignalSpy reset(&m, &QAbstractItemModel::modelReset);
        const int64_t top = m.seqAt(0);
        last = row(last, 1, "user", "new", "App.n = 1", true);
        m.append();
        QCOMPARE(inserted.count(), 1);
        QCOMPARE(inserted[0][1].toInt(), 0);
        QCOMPARE(inserted[0][2].toInt(), 0);
        QCOMPARE(reset.count(), 0);
        QCOMPARE(m.seqAt(0), last);
        QCOMPARE(m.rowOf(top), 1);
        QCOMPARE(text(m, 0, Model::ColName), QStringLiteral("new"));
        m.append();  // nothing new: nothing
        QCOMPARE(inserted.count(), 1);
        QCOMPARE(reset.count(), 0);
    }

    /// the process's own memory, in bytes: private bytes on Windows, the
    /// anonymous resident set on Linux, the resident size on macOS
    static double ownBytes()
    {
#if defined(_WIN32)
        PROCESS_MEMORY_COUNTERS_EX pmc {};
        GetProcessMemoryInfo(GetCurrentProcess(),
                             reinterpret_cast<PROCESS_MEMORY_COUNTERS*>(&pmc),
                             sizeof(pmc));
        return static_cast<double>(pmc.PrivateUsage);
#elif defined(__APPLE__)
        mach_task_basic_info info {};
        mach_msg_type_number_t count = MACH_TASK_BASIC_INFO_COUNT;
        task_info(mach_task_self(),
                  MACH_TASK_BASIC_INFO,
                  reinterpret_cast<task_info_t>(&info),
                  &count);
        return static_cast<double>(info.resident_size);
#else
        std::ifstream status("/proc/self/status");
        std::string key;
        while (status >> key) {
            if (key == "RssAnon:") {
                double kb = 0;
                status >> kb;
                return kb * 1024.0;
            }
            status.ignore(4096, '\n');
        }
        return 0.0;
#endif
    }

    void theSkeletonsCeiling()
    {
        // What the model holds of every row, at 20,000 rows and at 100,000
        // (register 343): the memory a reload adds, the rows' texts not
        // read. Said, and bounded at 200 bytes a row -- the skeleton is some
        // 50, the visible order 8
        int64_t last = 0;
        int made = 0;
        for (int rows : {20000, 100000}) {
            last = fill(rows - made, last);
            made = rows;
            auto m = std::make_unique<Model>();
            m->setStore(store.get());
            m->setFilters({QString(), true, false, true});
            const double before = ownBytes();
            m->reload();
            const double added = ownBytes() - before;
            QVERIFY2(before > 0, "the process's memory is read");
            QCOMPARE(m->rowCount(), rows);
            QCOMPARE(m->rowsRead(), qint64(0));
            qInfo("343 ceiling: %d rows, the model adds %.1f MB (%.0f bytes a row)",
                  rows,
                  added / 1048576.0,
                  added / rows);
            QVERIFY2(added / rows <= 200.0,
                     qPrintable(QStringLiteral("%1 bytes a row").arg(added / rows)));
        }
    }

    void rowsShownBelowTheTopAreAReset()
    {
        // the chain filter on: the head moving to another branch -- a
        // switch, a merge from another process that moves it -- shows that
        // branch's older rows below the top and hides others: a reset
        const int64_t a2 = fill(3);
        App::LogBranch side;
        side.name = "side";
        side.fromSeq = a2;
        side.head = a2;
        side.idBase = 100000;
        const int64_t sideId = store->addBranch(side);
        const int64_t s1 = row(a2, sideId, "user", "on side", "", true);
        const int64_t m1 = row(a2, 1, "user", "on main", "", true);
        int64_t head = m1;
        Model m;
        m.setStore(store.get(), [&head] {
            return head;
        });
        m.setFilters({QString(), false, false, true});
        m.reload();
        QCOMPARE(m.rowOf(s1), -1);
        QSignalSpy inserted(&m, &QAbstractItemModel::rowsInserted);
        QSignalSpy reset(&m, &QAbstractItemModel::modelReset);
        const int64_t s2 = row(s1, sideId, "user", "on side again", "", true);
        head = s2;
        m.append();
        QCOMPARE(reset.count(), 1);
        QCOMPARE(inserted.count(), 0);
        QCOMPARE(m.rowOf(s2), 0);
        QCOMPARE(m.rowOf(s1), 1);
        QCOMPARE(m.rowOf(m1), -1);
        const auto chain = store->chainSeqs(s2);
        std::set<int64_t> shown(m.visibleSeqs().begin(), m.visibleSeqs().end());
        QCOMPARE(shown, std::set<int64_t>(chain.begin(), chain.end()));
    }
};

QTEST_MAIN(testTransactionListModel)

#include "TransactionListModel.moc"
