// SPDX-License-Identifier: LGPL-2.1-or-later

// An export that fails leaves the file that was there as it was
// (Base::writeWhole, register 900).

#include <gtest/gtest.h>

#include <FCConfig.h>

#ifdef FC_OS_WIN32
#include <windows.h>
#else
#include <csignal>
#include <sys/resource.h>
#include <sys/stat.h>
#include <unistd.h>
#endif

#include <fstream>
#include <iterator>
#include <string>

#include <Base/Exception.h>
#include <Base/FileInfo.h>
#include <Base/Stream.h>
#include <Base/WriteWhole.h>

class WriteWholeTest: public ::testing::Test
{
protected:
    void SetUp() override
    {
        _dir.setFile(Base::FileInfo::getTempFileName("WriteWhole"));
        ASSERT_TRUE(_dir.createDirectory());
    }

    void TearDown() override
    {
        for (auto& f : _dir.getDirectoryContent()) {
            f.setPermissions(Base::FileInfo::ReadWrite);
        }
        _dir.deleteDirectoryRecursive();
    }

    Base::FileInfo file(const std::string& name) const
    {
        return Base::FileInfo(_dir.filePath() + "/" + name);
    }

    static void put(const std::string& path, const std::string& text)
    {
        Base::ofstream out(Base::FileInfo(path), std::ios::out | std::ios::binary);
        out << text;
    }

    static std::string text(const Base::FileInfo& f)
    {
        Base::ifstream in(f, std::ios::in | std::ios::binary);
        return {std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>()};
    }

    std::size_t files() const
    {
        return _dir.getDirectoryContent().size();
    }

    /// Of part.step, whose writing over failed half way: the export whole in
    /// another file, which \a what names
    void theExportIsKept(const std::string& what, const std::string& whole) const
    {
        ASSERT_EQ(files(), 2U);
        for (const auto& f : _dir.getDirectoryContent()) {
            if (f.fileName() != "part.step") {
                EXPECT_EQ(text(f), whole);
                EXPECT_NE(what.find(f.filePath()), std::string::npos) << what;
            }
        }
    }

private:
    Base::FileInfo _dir;
};

TEST_F(WriteWholeTest, aFailedWriteKeepsTheFile)
{
    // a name of other letters than ASCII too: "Teil", then an umlaut
    for (const char* name : {"part.step", "Teil \xC3\xBC.step"}) {
        put(file(name).filePath(), "good");
        const std::size_t before = files();
        EXPECT_THROW(Base::writeWhole(file(name),
                                      [](const std::string& path) {
                                          put(path, "half of");
                                          THROWM(Base::FileException, "no more");
                                      }),
                     Base::FileException);
        EXPECT_EQ(text(file(name)), "good");
        EXPECT_EQ(files(), before);
    }
}

TEST_F(WriteWholeTest, aFailedWriteLeavesNone)
{
    EXPECT_THROW(Base::writeWhole(file("new.step"),
                                  [](const std::string& path) {
                                      put(path, "half of");
                                      THROWM(Base::FileException, "no more");
                                  }),
                 Base::FileException);
    EXPECT_EQ(files(), 0U);
}

TEST_F(WriteWholeTest, aGoodWriteTakesItsPlace)
{
    put(file("part.step").filePath(), "a longer text that was there before");
    Base::writeWhole(file("part.step"), [](const std::string& path) { put(path, "new"); });
    Base::writeWhole(file("other.step"), [](const std::string& path) { put(path, "first"); });
    EXPECT_EQ(text(file("part.step")), "new");
    EXPECT_EQ(text(file("other.step")), "first");
    EXPECT_EQ(files(), 2U);
}

TEST_F(WriteWholeTest, aFileNotToBeWrittenStays)
{
    put(file("part.step").filePath(), "good");
    file("part.step").setPermissions(Base::FileInfo::ReadOnly);
    if (file("part.step").isWritable()) {
        GTEST_SKIP() << "this user writes read-only files";
    }
    bool asked = false;
    EXPECT_THROW(Base::writeWhole(file("part.step"),
                                  [&](const std::string& path) {
                                      asked = true;
                                      put(path, "new");
                                  }),
                 Base::FileException);
    EXPECT_FALSE(asked);
    EXPECT_EQ(text(file("part.step")), "good");
}

#ifdef FC_OS_WIN32
TEST_F(WriteWholeTest, theFileKeepsWhatIsItsOwn)
{
    put(file("part.step").filePath(), "old");
    const std::wstring name = file("part.step").toStdWString();
    ASSERT_TRUE(::SetFileAttributesW(name.c_str(), FILE_ATTRIBUTE_NOT_CONTENT_INDEXED));
    Base::writeWhole(file("part.step"), [](const std::string& path) { put(path, "new"); });
    EXPECT_EQ(text(file("part.step")), "new");
    EXPECT_TRUE(::GetFileAttributesW(name.c_str()) & FILE_ATTRIBUTE_NOT_CONTENT_INDEXED);
    EXPECT_EQ(files(), 1U);
}

TEST_F(WriteWholeTest, aFileOpenInAnotherProgram)
{
    put(file("part.step").filePath(), "a longer old text");
    const std::wstring name = file("part.step").toStdWString();
    // one that lets nobody write: refused, and the file as it was
    HANDLE held = ::CreateFileW(name.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                                OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    ASSERT_NE(held, INVALID_HANDLE_VALUE);
    EXPECT_THROW(
        Base::writeWhole(file("part.step"), [](const std::string& path) { put(path, "new"); }),
        Base::FileException);
    ::CloseHandle(held);
    EXPECT_EQ(text(file("part.step")), "a longer old text");
    EXPECT_EQ(files(), 1U);
    // one that lets others write, though not replace it: written, as before
    held = ::CreateFileW(name.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr,
                         OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    ASSERT_NE(held, INVALID_HANDLE_VALUE);
    Base::writeWhole(file("part.step"), [](const std::string& path) { put(path, "new"); });
    EXPECT_EQ(text(file("part.step")), "new");
    Base::writeWhole(file("part.step"), [](const std::string& path) { put(path, ""); });
    ::CloseHandle(held);
    EXPECT_EQ(text(file("part.step")), "");
    EXPECT_EQ(files(), 1U);
}

TEST_F(WriteWholeTest, aWriteOverThatFailsKeepsTheExport)
{
    put(file("part.step").filePath(), "old");
    const std::wstring name = file("part.step").toStdWString();
    // held, not to be replaced, and nobody may write past its first 64 KB: a
    // write over it stops there, as on a full disk
    HANDLE held = ::CreateFileW(name.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE,
                                nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    ASSERT_NE(held, INVALID_HANDLE_VALUE);
    ASSERT_TRUE(::LockFile(held, 65536, 0, 0x10000000, 0));
    const std::string whole(1000000, 'x');
    std::string what;
    try {
        Base::writeWhole(file("part.step"), [&](const std::string& path) { put(path, whole); });
        ADD_FAILURE() << "written past the lock";
    }
    catch (const Base::FileException& e) {
        what = e.what();
    }
    ::CloseHandle(held);
    theExportIsKept(what, whole);
}
#else
TEST_F(WriteWholeTest, aWriteOverThatFailsKeepsTheExport)
{
    // of two names, not to be replaced, and past 64 KB no file grows once the
    // export is written: a write over it stops there, as on a full disk
    put(file("part.step").filePath(), "old");
    const std::string second = file("part.step").filePath() + ".link";
    ASSERT_EQ(::link(file("part.step").filePath().c_str(), second.c_str()), 0);
    const std::string whole(1000000, 'x');
    struct rlimit had {};
    ASSERT_EQ(::getrlimit(RLIMIT_FSIZE, &had), 0);
    auto handler = std::signal(SIGXFSZ, SIG_IGN);
    std::string what;
    try {
        Base::writeWhole(file("part.step"), [&](const std::string& path) {
            put(path, whole);
            struct rlimit low = had;
            low.rlim_cur = 65536;
            ::setrlimit(RLIMIT_FSIZE, &low);
        });
        ADD_FAILURE() << "written past the limit";
    }
    catch (const Base::FileException& e) {
        what = e.what();
    }
    ::setrlimit(RLIMIT_FSIZE, &had);
    std::signal(SIGXFSZ, handler);
    ::unlink(second.c_str());
    theExportIsKept(what, whole);
}

TEST_F(WriteWholeTest, theFileKeepsWhatIsItsOwn)
{
    put(file("part.step").filePath(), "old");
    const std::string name = file("part.step").filePath();
    ASSERT_EQ(::chmod(name.c_str(), 0640), 0);
    Base::writeWhole(file("part.step"), [](const std::string& path) { put(path, "new"); });
    struct stat info {};
    ASSERT_EQ(::stat(name.c_str(), &info), 0);
    EXPECT_EQ(info.st_mode & 07777, 0640U);
    EXPECT_EQ(text(file("part.step")), "new");

    // a second name of it is the same file after too
    const std::string second = file("second.step").filePath();
    ASSERT_EQ(::link(name.c_str(), second.c_str()), 0);
    Base::writeWhole(file("part.step"), [](const std::string& path) { put(path, "newer"); });
    EXPECT_EQ(text(file("second.step")), "newer");

    // and a link leads to it as before
    const std::string link = file("link.step").filePath();
    ASSERT_EQ(::symlink(name.c_str(), link.c_str()), 0);
    Base::writeWhole(file("link.step"), [](const std::string& path) { put(path, "by link"); });
    EXPECT_EQ(text(file("part.step")), "by link");
    ASSERT_EQ(::lstat(link.c_str(), &info), 0);
    EXPECT_TRUE(S_ISLNK(info.st_mode));
    EXPECT_EQ(files(), 3U);
}

TEST_F(WriteWholeTest, aFolderThatTakesNoNewFile)
{
    if (::geteuid() == 0) {
        GTEST_SKIP() << "root writes anywhere";
    }
    put(file("part.step").filePath(), "old");
    const std::string folder = file("part.step").dirPath();
    ASSERT_EQ(::chmod(folder.c_str(), 0500), 0);
    Base::writeWhole(file("part.step"), [](const std::string& path) { put(path, "new"); });
    EXPECT_THROW(
        Base::writeWhole(file("other.step"), [](const std::string& path) { put(path, "new"); }),
        Base::FileException);
    ASSERT_EQ(::chmod(folder.c_str(), 0700), 0);
    EXPECT_EQ(text(file("part.step")), "new");
}
#endif

TEST_F(WriteWholeTest, noFolder)
{
    EXPECT_THROW(
        Base::writeWhole(file("none/part.step"), [](const std::string& path) { put(path, "x"); }),
        Base::FileException);
}

TEST_F(WriteWholeTest, theOthersComeAlong)
{
    // as glTF: one file that names another after itself, and a folder
    const auto write = [](const std::string& path) {
        const Base::FileInfo fi(path);
        put(path, "see " + fi.fileNamePure() + ".bin");
        put(fi.dirPath() + "/" + fi.fileNamePure() + ".bin", "new data");
        Base::FileInfo(fi.dirPath() + "/images").createDirectory();
        put(fi.dirPath() + "/images/one.png", "picture");
    };
    put(file("part.gltf").filePath(), "old");
    put(file("part.bin").filePath(), "old data");
    put(file("else.txt").filePath(), "not its");
    Base::writeWholeWithOthers(file("part.gltf"), write);
    EXPECT_EQ(text(file("part.gltf")), "see part.bin");
    EXPECT_EQ(text(file("part.bin")), "new data");
    EXPECT_EQ(text(file("images/one.png")), "picture");
    EXPECT_EQ(text(file("else.txt")), "not its");
    EXPECT_EQ(files(), 4U);

    // and none of them where it fails
    EXPECT_THROW(Base::writeWholeWithOthers(file("part.gltf"),
                                            [&](const std::string& path) {
                                                write(path);
                                                put(path, "half of");
                                                THROWM(Base::FileException, "no more");
                                            }),
                 Base::FileException);
    EXPECT_EQ(text(file("part.gltf")), "see part.bin");
    EXPECT_EQ(files(), 4U);
}
