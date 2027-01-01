// SPDX-License-Identifier: LGPL-2.1-or-later

// A parameter file is saved beside itself and renamed over, never in place
// (Base/Parameter.cpp, ParameterManager::SaveDocument, 2026-11-30): a reader
// never sees it empty or cut short. A link stays a link, a file that may not
// be written is not replaced, a failed write leaves the old file; and a file
// that cannot be read whole is copied aside before anything saves over it.
// A file that exists but cannot be opened is tried for about a second and,
// still held, leaves the manager not loaded: defaults, and nothing saved over
// the file; a save that cannot replace its file keeps what it wrote beside it
// (2026-11-30, params-windows). Scratch files only: no default profile is
// involved.

#include "gtest/gtest.h"

#include "Base/Console.h"
#include "Base/Exception.h"
#include "Base/FileInfo.h"
#include "Base/Parameter.h"
#include <src/TempDirectory.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <string>
#include <thread>
#include <vector>

#ifdef _WIN32
#include <process.h>
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <aclapi.h>
#else
#include <sys/stat.h>
#include <unistd.h>
#endif

namespace fs = std::filesystem;

namespace
{

std::string readAll(const fs::path& path)
{
    std::ifstream in(path, std::ios::binary);
    return {std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>()};
}

/// A manager of `values` entries, so its file takes some writing
Base::Reference<ParameterManager> made(int values)
{
    auto mgr = ParameterManager::Create();
    mgr->CreateDocument();
    auto group = mgr->GetGroup("BaseApp/Preferences/ParameterSave");
    for (int i = 0; i < values; ++i) {
        group->SetASCII(("Value" + std::to_string(i)).c_str(),
                        std::string(40, char('a' + i % 26)).c_str());
    }
    return mgr;
}

std::vector<std::string> names(const fs::path& dir)
{
    std::vector<std::string> out;
    for (const auto& entry : fs::directory_iterator(dir)) {
        out.push_back(entry.path().filename().string());
    }
    return out;
}

long pid()
{
#ifdef _WIN32
    return _getpid();
#else
    return static_cast<long>(getpid());
#endif
}

/// One read the way the program reads its parameter file now: on Windows a
/// handle sharing read, write and delete. \a opened false: the open failed
std::string readShared(const fs::path& path, bool& opened)
{
#ifdef _WIN32
    HANDLE h = CreateFileW(path.c_str(),
                           GENERIC_READ,
                           FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                           nullptr,
                           OPEN_EXISTING,
                           FILE_ATTRIBUTE_NORMAL,
                           nullptr);
    opened = h != INVALID_HANDLE_VALUE;
    std::string out;
    if (!opened) {
        return out;
    }
    char buf[65536];
    DWORD got = 0;
    while (ReadFile(h, buf, sizeof(buf), &got, nullptr) && got) {
        out.append(buf, got);
    }
    CloseHandle(h);
    return out;
#else
    std::ifstream in(path, std::ios::binary);
    opened = bool(in);
    return {std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>()};
#endif
}

/// The file held so that no one may open it, from construction to release()
/// or destruction. On Windows a handle sharing nothing; elsewhere its mode
/// taken away (which a process running as root does not notice: held()
/// false then)
class Hold
{
public:
    explicit Hold(const fs::path& path)
        : path(path)
    {
#ifdef _WIN32
        handle = CreateFileW(path.c_str(),
                             GENERIC_READ,
                             0,
                             nullptr,
                             OPEN_EXISTING,
                             FILE_ATTRIBUTE_NORMAL,
                             nullptr);
        ok = handle != INVALID_HANDLE_VALUE;
#else
        ok = geteuid() != 0 && chmod(path.c_str(), 0) == 0;
#endif
    }
    ~Hold()
    {
        release();
    }
    bool held() const
    {
        return ok;
    }
    void release()
    {
        if (!ok) {
            return;
        }
        ok = false;
#ifdef _WIN32
        CloseHandle(handle);
#else
        chmod(path.c_str(), 0644);
#endif
    }

private:
    fs::path path;
    bool ok = false;
#ifdef _WIN32
    HANDLE handle = INVALID_HANDLE_VALUE;
#endif
};

/// The errors and warnings sent while it is attached
struct Said: Base::ILogger
{
    std::vector<std::string> lines;
    Said()
    {
        Base::Console().AttachObserver(this);
    }
    ~Said() override
    {
        Base::Console().DetachObserver(this);
    }
    void SendLog(const std::string& /*notifiername*/,
                 const std::string& msg,
                 Base::LogStyle level,
                 Base::IntendedRecipient /*recipient*/,
                 Base::ContentType /*content*/) override
    {
        if (level == Base::LogStyle::Error || level == Base::LogStyle::Warning) {
            lines.push_back(msg);
        }
    }
    const char* Name() override
    {
        return "ParameterSaveSaid";
    }
    bool about(const std::string& text) const
    {
        return std::any_of(lines.begin(), lines.end(), [&](const std::string& l) {
            return l.find(text) != std::string::npos;
        });
    }
};

std::vector<fs::path> starting(const fs::path& dir, const std::string& prefix)
{
    std::vector<fs::path> out;
    for (const auto& entry : fs::directory_iterator(dir)) {
        if (entry.path().filename().string().rfind(prefix, 0) == 0) {
            out.push_back(entry.path());
        }
    }
    return out;
}

}  // namespace

TEST(ParameterSave, aSaveReplacesTheFileAndLeavesNoTemporary)
{
    tests::TempDirectory dir {"paramsave"};
    const fs::path file = dir.path() / "user.cfg";
    auto mgr = made(10);
    mgr->SaveDocument(file.string().c_str());
    mgr->GetGroup("BaseApp/Preferences/ParameterSave")->SetInt("Changed", 7);
    mgr->SaveDocument(file.string().c_str());
    EXPECT_EQ(names(dir.path()), std::vector<std::string> {"user.cfg"});
    auto back = ParameterManager::Create();
    EXPECT_EQ(back->LoadDocument(file.string().c_str()), 1);
    EXPECT_EQ(back->GetGroup("BaseApp/Preferences/ParameterSave")->GetInt("Changed", 0), 7);
}

TEST(ParameterSave, aReaderNeverSeesThePartOfAFile)
{
    // The one most wanted on Windows, run there more than once: a save in
    // place truncated the file and wrote it in chunks, and a reader between
    // the two read it empty or cut short. The claim: never a file shorter
    // than whole. A failed open is counted apart and said, not a failure:
    // the program's load tries again (aFileHeldBrieflyLoadsAfterTheRetry).
    // The reader reads as the program does now, sharing delete, which lets
    // each save replace the file at its first try; with a std::ifstream
    // reader (no delete sharing) a save on Windows took 8 tries and gave up
    // 2 in 3 (fcad-a2, 2026-11-30)
    tests::TempDirectory dir {"paramsave"};
    const fs::path file = dir.path() / "user.cfg";
    auto mgr = made(3000);
    mgr->SaveDocument(file.string().c_str());
    const std::string whole = readAll(file);
    ASSERT_GT(whole.size(), 100000U);

    std::atomic<bool> done {false};
    std::atomic<int> reads {0};
    std::atomic<int> failed {0};
    std::atomic<int> partial {0};
    size_t shortest = whole.size();
    std::thread reader([&] {
        while (!done) {
            bool opened = false;
            const std::string seen = readShared(file, opened);
            ++reads;
            if (!opened) {
                ++failed;
            }
            else if (seen != whole) {
                ++partial;
                shortest = std::min(shortest, seen.size());
            }
        }
    });
    const auto t0 = std::chrono::steady_clock::now();
    for (int i = 0; i < 200; ++i) {
        mgr->SaveDocument(file.string().c_str());
    }
    const double secs =
        std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    done = true;
    reader.join();
    EXPECT_EQ(partial.load(), 0) << partial << " of " << reads << " reads saw " << shortest
                                 << " bytes of " << whole.size();
    EXPECT_GT(reads.load(), 0);
    std::cout << "ParameterSave: 200 saves in " << secs << " s under " << reads
              << " reads, " << failed << " of them failed opens" << std::endl;
    // Every save replaced the file: none kept what it wrote aside
    EXPECT_TRUE(starting(dir.path(), "user.cfg.notsaved-").empty());
}

TEST(ParameterSave, aReadOnlyFileIsNotReplaced)
{
    tests::TempDirectory dir {"paramsave"};
    const fs::path file = dir.path() / "user.cfg";
    made(5)->SaveDocument(file.string().c_str());
    const std::string before = readAll(file);
    fs::permissions(file,
                    fs::perms::owner_write | fs::perms::group_write | fs::perms::others_write,
                    fs::perm_options::remove);
    made(50)->SaveDocument(file.string().c_str());
    const std::string after = readAll(file);
    fs::permissions(file, fs::perms::owner_write, fs::perm_options::add);
    EXPECT_EQ(after, before);
    EXPECT_EQ(names(dir.path()), std::vector<std::string> {"user.cfg"});
}

TEST(ParameterSave, aLinkStaysALinkAndItsTargetIsWritten)
{
    tests::TempDirectory dir {"paramsave"};
    const fs::path real = dir.path() / "real.cfg";
    const fs::path link = dir.path() / "user.cfg";
    made(5)->SaveDocument(real.string().c_str());
    std::error_code ec;
    fs::create_symlink(real, link, ec);
    if (ec) {
        // Windows without the right or developer mode to make one
        GTEST_SKIP() << "no symbolic link can be made here: " << ec.message();
    }
    made(20)->SaveDocument(link.string().c_str());
    EXPECT_TRUE(fs::is_symlink(link));
    auto back = ParameterManager::Create();
    EXPECT_EQ(back->LoadDocument(real.string().c_str()), 1);
    EXPECT_EQ(back->GetGroup("BaseApp/Preferences/ParameterSave")->GetASCII("Value19", ""),
              std::string(40, 't'));
}

TEST(ParameterSave, aFailedWriteLeavesTheOldFile)
{
    tests::TempDirectory dir {"paramsave"};
    const fs::path file = dir.path() / "user.cfg";
    made(5)->SaveDocument(file.string().c_str());
    const std::string before = readAll(file);
    // the temporary's name taken by a folder: the new content cannot be
    // written
    fs::path blocked = file;
    blocked += "." + std::to_string(pid()) + ".tmp";
    fs::create_directory(blocked);
    made(50)->SaveDocument(file.string().c_str());
    EXPECT_EQ(readAll(file), before);
    EXPECT_TRUE(fs::is_directory(blocked)) << "what was in the way is not the save's to remove";
}

// A pasted text or a name may have a character that no XML has room for: the save threw at it
// and wrote nothing, and the program ended with that at its exit (register 1610)
TEST(ParameterSave, aTextWithoutRoomInAnXmlCostsNoSetting)
{
    tests::TempDirectory dir {"paramsave"};
    const fs::path file = dir.path() / "user.cfg";
    {
        auto mgr = made(3);
        auto grp = mgr->GetGroup("BaseApp/Preferences/ParameterSave");
        grp->SetASCII("Odd", "one\vtwo\x01three\xEF\xBF\xBF");
        grp->SetASCII("Smile", "\xF0\x9F\x98\x80 <&>");
        grp->SetInt("Odd\x01Name", 5);
        grp->SetBool("Odd\vFlag", true);
        mgr->GetGroup("BaseApp/Preferences/Odd\x01Group")->SetInt("Inside", 6);
        mgr->GetGroup("BaseApp/Preferences/Zlast")->SetInt("After", 7);
        EXPECT_NO_THROW(mgr->SaveDocument(file.string().c_str()));
    }
    auto back = ParameterManager::Create();
    EXPECT_EQ(back->LoadDocument(file.string().c_str()), 1);
    auto grp = back->GetGroup("BaseApp/Preferences/ParameterSave");
    EXPECT_EQ(grp->GetASCII("Odd"), "one\ntwo\xEF\xBF\xBDthree\xEF\xBF\xBD");
    EXPECT_EQ(grp->GetASCII("Smile"), "\xF0\x9F\x98\x80 <&>");
    EXPECT_EQ(grp->GetInt("Odd Name", 0), 5);
    EXPECT_TRUE(grp->GetBool("Odd Flag", false));
    EXPECT_EQ(back->GetGroup("BaseApp/Preferences/Odd Group")->GetInt("Inside", 0), 6);
    EXPECT_EQ(grp->GetASCII("Value2"), std::string(40, 'c'));
    EXPECT_EQ(back->GetGroup("BaseApp/Preferences/Zlast")->GetInt("After", 0), 7);
}

// A macro with no picture has a null for its name, and the macros are stored as the program
// ends: what was thrown there ended it with a crash before its settings were written
TEST(ParameterSave, aTextThatIsNotThereIsAnEmptyOne)
{
    tests::TempDirectory dir {"paramsave"};
    const fs::path file = dir.path() / "user.cfg";
    {
        auto mgr = made(3);
        auto grp = mgr->GetGroup("BaseApp/Preferences/ParameterSave");
        const char* none = nullptr;
        EXPECT_NO_THROW(grp->SetASCII("Pixmap", none));
        grp->SetASCII("Script", "one.FCMacro");
        EXPECT_NO_THROW(grp->SetASCII("Script", none));
        grp->SetInt("After", 7);
        mgr->SaveDocument(file.string().c_str());
    }
    auto back = ParameterManager::Create();
    EXPECT_EQ(back->LoadDocument(file.string().c_str()), 1);
    auto grp = back->GetGroup("BaseApp/Preferences/ParameterSave");
    EXPECT_EQ(grp->GetASCII("Pixmap", "none"), "");
    EXPECT_EQ(grp->GetASCII("Script", "none"), "");
    EXPECT_EQ(grp->GetInt("After", 0), 7);
}

TEST(ParameterSave, aFileThatHasSuchATextIsReadWhole)
{
    tests::TempDirectory dir {"paramsave"};
    const fs::path file = dir.path() / "user.cfg";
    {
        auto mgr = made(3);
        mgr->GetGroup("BaseApp/Preferences/ParameterSave")->SetASCII("Odd", "oneXtwo");
        mgr->GetGroup("BaseApp/Preferences/Zlast")->SetInt("After", 7);
        mgr->SaveDocument(file.string().c_str());
    }
    std::string text = readAll(file);
    const auto at = text.find("oneXtwo");
    ASSERT_NE(at, std::string::npos);
    text[at + 3] = '\v';
    {
        std::ofstream out(file, std::ios::binary | std::ios::trunc);
        out << text;
    }
    Said said;
    auto back = ParameterManager::Create();
    EXPECT_EQ(back->LoadDocument(file.string().c_str()), 1);
    EXPECT_EQ(back->GetGroup("BaseApp/Preferences/ParameterSave")->GetASCII("Odd"), "one two");
    EXPECT_EQ(back->GetGroup("BaseApp/Preferences/Zlast")->GetInt("After", 0), 7);
    EXPECT_TRUE(said.about("no such file can have"));
}

TEST(ParameterSave, aFileCutShortIsKeptAsideAndSaid)
{
    tests::TempDirectory dir {"paramsave"};
    const fs::path file = dir.path() / "user.cfg";
    made(200)->SaveDocument(file.string().c_str());
    const std::string whole = readAll(file);
    const std::string cut = whole.substr(0, whole.size() / 2);
    {
        std::ofstream out(file, std::ios::binary | std::ios::trunc);
        out << cut;
    }
    auto mgr = ParameterManager::Create();
    // the part before the cut is what this session has, as before -- but the
    // load says it was not whole
    EXPECT_EQ(mgr->LoadDocument(file.string().c_str()), 0);
    std::vector<fs::path> kept;
    for (const auto& entry : fs::directory_iterator(dir.path())) {
        if (entry.path().filename().string().rfind("user.cfg.unreadable-", 0) == 0) {
            kept.push_back(entry.path());
        }
    }
    ASSERT_EQ(kept.size(), 1U) << "the damaged file was not kept aside";
    EXPECT_EQ(readAll(kept.front()), cut);
}

TEST(ParameterSave, aFileHeldBrieflyLoadsAfterTheRetry)
{
    // Another program holding the file for 300 ms -- a scanner, an editor, a
    // starting copy of ours -- does not make it a missing one
    tests::TempDirectory dir {"paramsave"};
    const fs::path file = dir.path() / "user.cfg";
    made(20)->SaveDocument(file.string().c_str());
    Hold hold(file);
    if (!hold.held()) {
        GTEST_SKIP() << "the file cannot be held from this process (root?)";
    }
    std::thread later([&] {
        std::this_thread::sleep_for(std::chrono::milliseconds(300));
        hold.release();
    });
    auto mgr = ParameterManager::Create();
    const int loaded = mgr->LoadDocument(file.string().c_str());
    later.join();
    EXPECT_EQ(loaded, 1);
    EXPECT_EQ(mgr->NotLoadedReason(), "");
    EXPECT_EQ(mgr->GetGroup("BaseApp/Preferences/ParameterSave")->GetASCII("Value19", ""),
              std::string(40, 't'));
}

TEST(ParameterSave, aFileHeldThroughoutIsNotLoadedAndNotSavedOver)
{
    // Held for the whole wait: not a missing file. Defaults, with a document
    // (every group usable), said; and the user's file is never saved over
    // with them, though the session asks to save it
    tests::TempDirectory dir {"paramsave"};
    const fs::path file = dir.path() / "user.cfg";
    made(20)->SaveDocument(file.string().c_str());
    const std::string before = readAll(file);
    auto mgr = ParameterManager::Create();
    Said said;
    {
        Hold hold(file);
        if (!hold.held()) {
            GTEST_SKIP() << "the file cannot be held from this process (root?)";
        }
        EXPECT_EQ(mgr->LoadOrCreateDocument(file.string().c_str()), false)
            << "an existing file is not taken for a missing one";
    }
    EXPECT_NE(mgr->NotLoadedReason(), "");
    EXPECT_EQ(mgr->NotLoadedFile(), Base::FileInfo(file.string()).filePath());
    EXPECT_TRUE(said.about("could not be opened")) << "not said";
    // The session runs on defaults
    auto group = mgr->GetGroup("BaseApp/Preferences/ParameterSave");
    ASSERT_TRUE(group.isValid());
    EXPECT_EQ(group->GetASCII("Value19", "default"), "default");
    group->SetInt("Changed", 7);
    // Released now, and saved to: refused, aloud; the bytes as they were
    mgr->SaveDocument(file.string().c_str());
    EXPECT_EQ(readAll(file), before);
    EXPECT_TRUE(said.about("is not saved: it could not be read")) << "the refusal not said";
    EXPECT_EQ(names(dir.path()), std::vector<std::string> {"user.cfg"});
}

TEST(ParameterSave, aSaveThatCannotReplaceKeepsWhatItWrote)
{
#ifndef _WIN32
    GTEST_SKIP() << "a rename over a file others hold does not fail here";
#else
    // A target held through every try: the file stays as it was, and what
    // the save wrote is kept beside it -- exactly the bytes -- and named by
    // the next load
    tests::TempDirectory dir {"paramsave"};
    const fs::path file = dir.path() / "user.cfg";
    made(5)->SaveDocument(file.string().c_str());
    const std::string before = readAll(file);
    auto mgr = made(50);
    const fs::path elsewhere = dir.path() / "expected.cfg";
    mgr->SaveDocument(elsewhere.string().c_str());
    const std::string wanted = readAll(elsewhere);
    fs::remove(elsewhere);
    Said said;
    {
        Hold hold(file);
        ASSERT_TRUE(hold.held());
        mgr->SaveDocument(file.string().c_str());
    }
    EXPECT_EQ(readAll(file), before);
    const auto kept = starting(dir.path(), "user.cfg.notsaved-");
    ASSERT_EQ(kept.size(), 1U) << "what the save wrote was not kept";
    EXPECT_EQ(readAll(kept.front()), wanted);
    EXPECT_TRUE(said.about(kept.front().filename().string())) << "the copy not named";
    // No temporary left besides
    EXPECT_TRUE(starting(dir.path(), "user.cfg." + std::to_string(pid()) + ".tmp").empty());
    // The next load says there is one
    Said next;
    auto back = ParameterManager::Create();
    EXPECT_EQ(back->LoadDocument(file.string().c_str()), 1);
    EXPECT_TRUE(next.about(kept.front().filename().string())) << "the next load said nothing";
#endif
}

TEST(ParameterSave, aFileThisProcessMayNotWriteIsNotReplaced)
{
#ifndef _WIN32
    // Another account's file (root's after a sudo start) has the owner's
    // write bit and is not this process's to write: access(), not the bit,
    // decides. That file cannot be made without root; the mode case is
    // aReadOnlyFileIsNotReplaced
    GTEST_SKIP() << "a file another account owns cannot be made here";
#else
    // Writing denied by its ACL, not by the read-only attribute: the old
    // check read the mode, found it writable, and the rename replaced it
    tests::TempDirectory dir {"paramsave"};
    const fs::path file = dir.path() / "user.cfg";
    made(5)->SaveDocument(file.string().c_str());
    const std::string before = readAll(file);
    HANDLE token = nullptr;
    ASSERT_TRUE(OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, &token));
    std::vector<char> userBuf(256);
    DWORD len = 0;
    ASSERT_TRUE(GetTokenInformation(token, TokenUser, userBuf.data(), DWORD(userBuf.size()), &len));
    CloseHandle(token);
    EXPLICIT_ACCESSW deny {};
    deny.grfAccessPermissions = FILE_WRITE_DATA | FILE_APPEND_DATA;
    deny.grfAccessMode = DENY_ACCESS;
    deny.grfInheritance = NO_INHERITANCE;
    deny.Trustee.TrusteeForm = TRUSTEE_IS_SID;
    deny.Trustee.TrusteeType = TRUSTEE_IS_USER;
    deny.Trustee.ptstrName = static_cast<LPWSTR>(reinterpret_cast<TOKEN_USER*>(userBuf.data())->User.Sid);
    PACL old = nullptr;
    PSECURITY_DESCRIPTOR sd = nullptr;
    ASSERT_EQ(GetNamedSecurityInfoW(file.c_str(), SE_FILE_OBJECT, DACL_SECURITY_INFORMATION,
                                    nullptr, nullptr, &old, nullptr, &sd),
              ERROR_SUCCESS);
    PACL acl = nullptr;
    ASSERT_EQ(SetEntriesInAclW(1, &deny, old, &acl), ERROR_SUCCESS);
    std::wstring wpath = file.wstring();
    ASSERT_EQ(SetNamedSecurityInfoW(wpath.data(), SE_FILE_OBJECT, DACL_SECURITY_INFORMATION,
                                    nullptr, nullptr, acl, nullptr),
              ERROR_SUCCESS);
    {
        Said said;
        made(50)->SaveDocument(file.string().c_str());
        EXPECT_TRUE(said.about("may not be written")) << "the refusal not said";
    }
    // Its ACL as it was, before anything else is asked of the file
    SetNamedSecurityInfoW(wpath.data(), SE_FILE_OBJECT, DACL_SECURITY_INFORMATION, nullptr,
                          nullptr, old, nullptr);
    LocalFree(acl);
    LocalFree(sd);
    EXPECT_EQ(readAll(file), before);
    EXPECT_EQ(names(dir.path()), std::vector<std::string> {"user.cfg"});
#endif
}

// Register 565: loading a document into a manager whose groups are held. The
// groups stayed on the document before, so what was loaded could not be read
// through them, and what they wrote was not in the document saved next. It is
// refused: load into a new ParameterManager and copy, as the callers do.
TEST(ParameterLoad, refusedWhileAGroupOfTheManagerIsHeld)
{
    tests::TempDirectory dir {"paramload"};
    const fs::path file = dir.path() / "user.cfg";
    made(3)->SaveDocument(file.string().c_str());
    auto mgr = made(1);
    auto held = mgr->GetGroup("BaseApp/Preferences/ParameterSave");
    EXPECT_THROW(mgr->LoadDocument(file.string().c_str()), Base::RuntimeError);
    // the manager as it was
    EXPECT_EQ(held->GetASCII("Value0"), std::string(40, 'a'));
    EXPECT_FALSE(held->GetASCIIMap().size() > 1);
}

TEST(ParameterLoad, loadsWhenNoGroupIsHeld)
{
    tests::TempDirectory dir {"paramload"};
    const fs::path file = dir.path() / "user.cfg";
    made(3)->SaveDocument(file.string().c_str());
    auto mgr = made(1);
    EXPECT_EQ(mgr->LoadDocument(file.string().c_str()), 1);
    EXPECT_EQ(mgr->GetGroup("BaseApp/Preferences/ParameterSave")->GetASCII("Value2"),
              std::string(40, 'c'));
}
