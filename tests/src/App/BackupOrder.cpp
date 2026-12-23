// SPDX-License-Identifier: LGPL-2.1-or-later

// Which backup of a document goes first (register 981)

#include <gtest/gtest.h>

#include <chrono>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <string>

#include "App/Application.h"
#include "App/Document.h"
#include "App/DocumentParams.h"
#include "Base/FileInfo.h"
#include <src/App/InitApplication.h>
#include <src/Base/HoleFile.h>

namespace fs = std::filesystem;

class BackupOrderTest: public ::testing::Test
{
protected:
    static void SetUpTestSuite()
    {
        tests::initApplication();
    }

    void SetUp() override
    {
        _create = App::DocumentParams::getCreateBackupFiles();
        _count = App::DocumentParams::getCountBackupFiles();
        _dated = App::DocumentParams::getUseFCBakExtension();
        App::DocumentParams::setCreateBackupFiles(true);
        App::DocumentParams::setUseFCBakExtension(true);
        _dir = Base::FileInfo::getTempFileName("BackupOrder");
        ASSERT_TRUE(Base::FileInfo(_dir).createDirectory());
        _name = App::GetApplication().getUniqueDocumentName("backupOrder");
        _doc = App::GetApplication().newDocument(_name.c_str(), "testUser");
    }

    void TearDown() override
    {
        App::GetApplication().closeDocument(_name.c_str());
        Base::FileInfo(_dir).deleteDirectoryRecursive();
        App::DocumentParams::setCreateBackupFiles(_create);
        App::DocumentParams::setCountBackupFiles(_count);
        App::DocumentParams::setUseFCBakExtension(_dated);
    }

    fs::path path(const std::string& name) const
    {
        return fs::u8path(_dir + "/" + name);
    }

    static void madeDaysAgo(const fs::path& file, int days)
    {
        fs::last_write_time(file, fs::file_time_type::clock::now() - std::chrono::hours(24 * days));
    }

    std::string _dir;
    std::string _name;
    App::Document* _doc = nullptr;

private:
    bool _create = false;
    long _count = 0;
    bool _dated = false;
};

// The oldest goes. One over 2 GB had no date on Windows, was taken for the
// oldest of all, and went first though it was the newest
TEST_F(BackupOrderTest, theOldestGoesNotTheLargest)
{
    App::DocumentParams::setCountBackupFiles(5);
    ASSERT_TRUE(_doc->saveAs((_dir + "/part.FCStd").c_str()));
    const fs::path old = path("part.old.FCBak");
    const fs::path large = path("part.large.FCBak");
    std::ofstream(old, std::ios::binary) << "old";
    if (!tests::makeHoleFile(large, std::uint64_t(3) << 30)) {
        GTEST_SKIP() << "no file of 3 GB without its room here";
    }
    madeDaysAgo(old, 9);
    madeDaysAgo(large, 1);

    // two kept: the file there now, and one of these two
    App::DocumentParams::setCountBackupFiles(2);
    ASSERT_TRUE(_doc->save());
    EXPECT_TRUE(fs::exists(large));
    EXPECT_FALSE(fs::exists(old));
}
