// SPDX-License-Identifier: LGPL-2.1-or-later

#include <gtest/gtest.h>

#ifdef _WIN32
#include <Windows.h>
#endif

#include <Base/FileInfo.h>
#include <Base/Stream.h>

// FileInfo::isFile() said yes to what is not there, and on Windows no to a file that another
// program holds, as it opened it (register 1622)
class FileKind: public ::testing::Test
{
protected:
    void SetUp() override
    {
        _folder = Base::FileInfo::getTempFileName("file-kind");
        Base::FileInfo(_folder).deleteFile();
        ASSERT_TRUE(Base::FileInfo(_folder).createDirectory());
        _file = _folder + "/some.txt";
        Base::ofstream out(Base::FileInfo(_file), std::ios::out | std::ios::binary);
        out << "text";
    }
    void TearDown() override
    {
        Base::FileInfo(_folder).deleteDirectoryRecursive();
    }

    std::string _folder;
    std::string _file;
};

TEST_F(FileKind, aFileIsOne)
{
    EXPECT_TRUE(Base::FileInfo(_file).isFile());
    EXPECT_FALSE(Base::FileInfo(_file).isDir());
}

TEST_F(FileKind, aFolderIsNone)
{
    EXPECT_FALSE(Base::FileInfo(_folder).isFile());
}

TEST_F(FileKind, norIsWhatIsNotThere)
{
    EXPECT_FALSE(Base::FileInfo(_folder + "/other.txt").isFile());
    EXPECT_FALSE(Base::FileInfo(_folder + "/no folder/other.txt").isFile());
    EXPECT_FALSE(Base::FileInfo(std::string()).isFile());
}

#ifdef _WIN32
TEST_F(FileKind, oneThatAnotherProgramHoldsIsOne)
{
    const auto path = Base::FileInfo(_file).toStdWString();
    HANDLE held = CreateFileW(path.c_str(), GENERIC_READ, 0, nullptr, OPEN_EXISTING, 0, nullptr);
    ASSERT_NE(held, INVALID_HANDLE_VALUE);
    EXPECT_FALSE(bool(Base::ifstream(Base::FileInfo(_file), std::ios::in | std::ios::binary)));
    EXPECT_TRUE(Base::FileInfo(_file).isFile());
    CloseHandle(held);
}
#endif
