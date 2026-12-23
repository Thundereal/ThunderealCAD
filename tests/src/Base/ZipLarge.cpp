// SPDX-License-Identifier: LGPL-2.1-or-later

// An archive past 2 and 4 GB, or of more than 65535 entries (register 939)

#include <gtest/gtest.h>

#include <memory>
#include <sstream>
#include <string>

#include <Base/FileInfo.h>
#include <Base/Reader.h>
#include <Base/Stream.h>
#include <Base/Writer.h>
#include <zipios++/zipinputstream.h>

namespace
{

/// Three entries written behind `hole` bytes that take no room on the disk,
/// and read back
void behindAHole(std::streamoff hole)
{
    const Base::FileInfo path(Base::FileInfo::getTempFileName("ZipLarge") + ".zip", true);
    const std::string body(5000, 'b');
    {
        Base::ofstream file(path, std::ios::out | std::ios::binary);
        file.seekp(hole);
        Base::ZipWriter writer(file);
        writer.setComment("a comment");
        writer.putNextEntry("Document.xml");
        writer.Stream() << "first";
        writer.putNextEntry("blobs/body.bin");
        writer.Stream() << body;
        writer.putNextEntry("last.txt");
        writer.Stream() << "last";
        int error = 0;
        ASSERT_TRUE(writer.closeWhole(file, path, error)) << error;
        EXPECT_FALSE(writer.entryTooLarge());
        // a classic archive for as long as that will do
        EXPECT_EQ(writer.zip64(), hole + std::streamoff(5200) > 0xFFFFFFFFLL);
    }
    ASSERT_GT(path.size(), std::uint64_t(hole));
    Base::ZipFileReader reader(path.filePath());
    for (const auto& it : {std::pair<std::string, std::string>("Document.xml", "first"),
                           {"blobs/body.bin", body},
                           {"last.txt", "last"}}) {
        auto entry = reader.openEntry(it.first);
        ASSERT_TRUE(entry) << it.first;
        std::ostringstream read;
        read << entry->rdbuf();
        EXPECT_EQ(read.str(), it.second) << it.first;
    }
}

}  // namespace

TEST(ZipLargeTest, small)
{
    behindAHole(0);
}

#ifndef _WIN32  // where the hole would be written out

TEST(ZipLargeTest, past2GB)
{
    behindAHole((std::streamoff(1) << 31) - 100);
    behindAHole((std::streamoff(1) << 31) + 5);
}

TEST(ZipLargeTest, past4GB)
{
    // the first entries before the border, the last and the directory past it
    behindAHole((std::streamoff(1) << 32) - 100);
    behindAHole((std::streamoff(1) << 32) + 5);
}

#endif

TEST(ZipLargeTest, moreEntriesThanTheClassicRecordCounts)
{
    const Base::FileInfo path(Base::FileInfo::getTempFileName("ZipLarge") + ".zip", true);
    constexpr int count = 70000;
    {
        Base::ofstream file(path, std::ios::out | std::ios::binary);
        Base::ZipWriter writer(file);
        for (int i = 0; i < count; ++i) {
            writer.putNextEntry(std::to_string(i).c_str());
            writer.Stream() << i;
        }
        int error = 0;
        ASSERT_TRUE(writer.closeWhole(file, path, error));
    }
    Base::ZipFileReader reader(path.filePath());
    for (int i : {0, 1, 65534, 65535, 65536, count - 1}) {
        auto entry = reader.openEntry(std::to_string(i));
        ASSERT_TRUE(entry) << i;
        int value = -1;
        *entry >> value;
        EXPECT_EQ(value, i);
    }
}
