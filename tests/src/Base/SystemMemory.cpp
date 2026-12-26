// SPDX-License-Identifier: LGPL-2.1-or-later

#include <gtest/gtest.h>

#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

#include <Base/FileInfo.h>
#include <Base/SystemMemory.h>

namespace fs = std::filesystem;

namespace
{

constexpr std::size_t MB = std::size_t(1) << 20;

/// A made tree of control groups, as Linux shows them under /sys/fs/cgroup
class GroupMemoryTest: public ::testing::Test
{
protected:
    void SetUp() override
    {
#ifndef __linux__
        GTEST_SKIP() << "control groups are Linux's";
#endif
        root = fs::path(Base::FileInfo::getTempFileName("groups") + ".dir");
        fs::create_directories(root);
    }
    void TearDown() override
    {
        std::error_code ec;
        fs::remove_all(root, ec);
    }
    void put(const std::string& group, const std::string& name, const std::string& text)
    {
        const fs::path dir = root / group;
        fs::create_directories(dir);
        std::ofstream(dir / name) << text << "\n";
    }
    void group(const std::string& name, const std::string& max, const std::string& high,
               std::size_t current, std::size_t inactive = 0)
    {
        put(name, "memory.max", max);
        put(name, "memory.high", high);
        put(name, "memory.current", std::to_string(current));
        put(name, "memory.stat",
            "anon 12345\nfile 999\nactive_file 777\ninactive_file " + std::to_string(inactive));
    }
    Base::GroupMemory read(const std::string& name) const
    {
        return Base::groupMemory(root.string(), name);
    }
    fs::path root;
};

}  // namespace

TEST_F(GroupMemoryTest, withoutABoundThereIsNone)
{
    group("user", "max", "max", 100 * MB);
    group("user/app", "max", "max", 50 * MB);
    EXPECT_FALSE(read("/user/app").bounded);
    EXPECT_FALSE(read("/").bounded);
    EXPECT_FALSE(read("").bounded);
    EXPECT_FALSE(read("/not/there").bounded);
}

TEST_F(GroupMemoryTest, aBoundLeavesWhatIsNotUsed)
{
    group("app", std::to_string(1000 * MB), "max", 600 * MB, 100 * MB);
    const auto m = read("/app");
    EXPECT_TRUE(m.bounded);
    EXPECT_EQ(m.limit, 1000 * MB);
    // the pages of files not in use are given up first
    EXPECT_EQ(m.available, 500 * MB);
}

TEST_F(GroupMemoryTest, theLeastOfTheGroupsAboveCounts)
{
    // the group's own bound is wide, the one above it is nearly full
    group("user", std::to_string(4000 * MB), std::to_string(3000 * MB), 2900 * MB);
    group("user/app", std::to_string(2000 * MB), "max", 500 * MB);
    const auto m = read("/user/app");
    EXPECT_TRUE(m.bounded);
    EXPECT_EQ(m.limit, 2000 * MB);
    EXPECT_EQ(m.available, 100 * MB);
}

TEST_F(GroupMemoryTest, aGroupPastItsBoundLeavesNothing)
{
    group("app", "max", std::to_string(300 * MB), 400 * MB);
    const auto m = read("/app");
    EXPECT_TRUE(m.bounded);
    EXPECT_EQ(m.available, 0U);
}

TEST_F(GroupMemoryTest, aPathOutsideItsNamespaceIsNotRead)
{
    group("app", std::to_string(10 * MB), "max", 5 * MB);
    EXPECT_FALSE(read("/../app").bounded);
}

TEST(SystemMemoryTest, theMachinesFiguresAreKnown)
{
    const std::size_t total = Base::totalMemory();
    const std::size_t available = Base::availableMemory();
    EXPECT_GT(total, 256 * MB);
    EXPECT_GT(available, 0U);
    EXPECT_LE(available, total);
}
