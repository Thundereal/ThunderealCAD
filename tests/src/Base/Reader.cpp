// SPDX-License-Identifier: LGPL-2.1-or-later

#include "gtest/gtest.h"

#ifdef _MSC_VER
#pragma warning(disable : 4996)
#endif

#include "Base/Exception.h"
#include "Base/FileInfo.h"
#include "Base/Persistence.h"
#include "Base/Reader.h"
#include <src/TempDirectory.h>
#include <array>
#include <cstdint>
#include <boost/filesystem.hpp>
#include <fmt/format.h>
#include <fstream>
#include <functional>
#include <iterator>
#include <memory>
#include <sstream>
#include <string>
#include <vector>
#include <zipios++/zipinputstream.h>
#include <zipios++/zipoutputstream.h>

namespace fs = boost::filesystem;

class ReaderTest: public ::testing::Test
{
protected:
    void SetUp() override
    {
        XERCES_CPP_NAMESPACE_QUALIFIER XMLPlatformUtils::Initialize();
        // A directory of this fixture's own, not a fixed name in the shared
        // temp directory. gtest_discover_tests runs every case as a separate
        // process, so under "ctest -j" several of them are live at once and a
        // shared filename means one is writing the file, or removing it in
        // TearDown, while another is still reading it.
        _tempFile = fs::path(_tempDir.string()) / "unit_test_Reader.xml";
    }

    void TearDown() override
    {
        if (inputStream.is_open()) {
            inputStream.close();
        }
        // _tempDir removes itself, and the file with it.
    }

    void givenDataAsXMLStream(const std::string& data)
    {
        auto stringData =
            R"(<?xml version="1.0" encoding="UTF-8"?><document>)" + data + "</document>";
        std::istringstream stream(stringData);
        std::ofstream fileStream(_tempFile.string());
        fileStream.write(stringData.data(), static_cast<std::streamsize>(stringData.length()));
        fileStream.close();
        inputStream.open(_tempFile.string());
        _reader = std::make_unique<Base::XMLReader>(_tempFile.string().c_str(), inputStream);
    }

    Base::XMLReader* Reader()
    {
        return _reader.get();
    }

private:
    std::unique_ptr<Base::XMLReader> _reader;
    tests::TempDirectory _tempDir {"unit_test_Reader"};
    fs::path _tempFile;
    std::ifstream inputStream;
};

// Written by a program that did not look: the parser refuses the document for it, with all
// that is in it (register 1608)
TEST_F(ReaderTest, whatAnXmlHasNoRoomFor)
{
    givenDataAsXMLStream("<text one=\"a\vb\x01\" two=\"\xEF\xBF\xBF\xEF\xBF\xBE\" "
                         "three=\"\xE4 \xC3\xA4\"/><after/>");
    Reader()->readElement("text");
    EXPECT_STREQ(Reader()->getAttribute("one"), "a b ");
    EXPECT_STREQ(Reader()->getAttribute("two"), "\xEF\xBF\xBD\xEF\xBF\xBD");
    EXPECT_STREQ(Reader()->getAttribute("three"), "? \xC3\xA4");
    Reader()->readElement("after");
}

// The text comes in blocks, and one may end within a character
TEST_F(ReaderTest, aCharacterOverTheEndOfABlock)
{
    std::string text;
    while (text.size() < 1000000) {
        // Of two, three and four bytes, at every place there is
        text += "a\xC3\xA4\xE2\x82\xAC\xF0\x9F\x98\x80";
    }
    givenDataAsXMLStream("<text value=\"" + text + "\v" + text + "\"/>");
    Reader()->readElement("text");
    EXPECT_EQ(std::string(Reader()->getAttribute("value")), text + " " + text);
}

TEST_F(ReaderTest, beginCharStreamNormal)
{
    // Arrange
    givenDataAsXMLStream("<data>Test ASCII data</data>");
    Reader()->readElement("data");

    // Act
    auto& result = Reader()->beginCharStream();

    // Assert
    EXPECT_TRUE(result.good());
}

TEST_F(ReaderTest, beginCharStreamOpenClose)
{
    // Arrange
    givenDataAsXMLStream("<data id='12345' />");
    Reader()->readElement("data");

    // Act
    auto& result = Reader()->beginCharStream();  // Not an error, even though there is no data

    // Assert
    EXPECT_TRUE(result.good());
}

TEST_F(ReaderTest, beginCharStreamAlreadyBegun)
{
    // Arrange
    givenDataAsXMLStream("<data>Test ASCII data</data>");
    Reader()->readElement("data");
    Reader()->beginCharStream();

    // Act & Assert
    EXPECT_THROW(Reader()->beginCharStream(), Base::XMLParseException);  // NOLINT
}

TEST_F(ReaderTest, charStreamGood)
{
    // Arrange
    givenDataAsXMLStream("<data>Test ASCII data</data>");
    Reader()->readElement("data");
    Reader()->beginCharStream();

    // Act
    auto& result = Reader()->charStream();

    // Assert
    EXPECT_TRUE(result.good());
}

TEST_F(ReaderTest, charStreamBad)
{
    // Arrange
    givenDataAsXMLStream("<data>Test ASCII data</data>");
    Reader()->readElement("data");

    // Act & Assert
    EXPECT_THROW(Reader()->charStream(), Base::XMLParseException);  // NOLINT
}

TEST_F(ReaderTest, endCharStreamGood)
{
    // Arrange
    givenDataAsXMLStream("<data>Test ASCII data</data>");
    Reader()->readElement("data");
    Reader()->beginCharStream();

    // Act & Assert
    Reader()->endCharStream();  // Does not throw
}

TEST_F(ReaderTest, endCharStreamBad)
{
    // Arrange
    givenDataAsXMLStream("<data>Test ASCII data</data>");
    Reader()->readElement("data");
    // Do not open the stream...

    // Act & Assert
    Reader()->endCharStream();  // Does not throw, even with no open stream
}

TEST_F(ReaderTest, readDataSmallerThanBuffer)
{
    // Arrange
    constexpr size_t bufferSize {20};
    std::string expectedData {"Test ASCII data"};
    givenDataAsXMLStream("<data>" + expectedData + "</data>");
    Reader()->readElement("data");
    Reader()->beginCharStream();
    std::array<char, bufferSize> buffer {};

    // Act
    auto bytesRead = Reader()->read(buffer.data(), bufferSize);

    // Assert
    EXPECT_STREQ(expectedData.c_str(), buffer.data());
    EXPECT_EQ(expectedData.length(), bytesRead);
}

TEST_F(ReaderTest, readDataLargerThanBuffer)
{
    // Arrange
    constexpr size_t bufferSize {5};
    std::string expectedData {"Test ASCII data"};
    givenDataAsXMLStream("<data>" + expectedData + "</data>");
    Reader()->readElement("data");
    Reader()->beginCharStream();
    std::array<char, bufferSize> buffer {};

    // Act
    auto bytesRead = Reader()->read(buffer.data(), bufferSize);

    // Assert
    for (size_t i = 0; i < bufferSize; ++i) {
        EXPECT_EQ(expectedData[i], buffer.at(i));
    }
    EXPECT_EQ(bufferSize, bytesRead);
}

TEST_F(ReaderTest, readDataLargerThanBufferSecondRead)
{
    // Arrange
    constexpr size_t bufferSize {5};
    std::string expectedData {"Test ASCII data"};
    givenDataAsXMLStream("<data>" + expectedData + "</data>");
    Reader()->readElement("data");
    Reader()->beginCharStream();
    std::array<char, bufferSize> buffer {};
    Reader()->read(buffer.data(), bufferSize);  // Read the first five bytes

    // Act
    auto bytesRead = Reader()->read(buffer.data(), bufferSize);  // Second five bytes

    // Assert
    for (size_t i = 0; i < bufferSize; ++i) {
        EXPECT_EQ(expectedData[i + bufferSize], buffer.at(i));
    }
    EXPECT_EQ(bufferSize, bytesRead);
}

TEST_F(ReaderTest, readDataNotStarted)
{
    // Arrange
    constexpr size_t bufferSize {20};
    std::string expectedData {"Test ASCII data"};
    givenDataAsXMLStream("<data>" + expectedData + "</data>");
    Reader()->readElement("data");
    std::array<char, bufferSize> buffer {};

    // Act
    auto bytesRead = Reader()->read(buffer.data(), bufferSize);

    // Assert
    EXPECT_EQ(-1, bytesRead);  // Because we didn't call beginCharStream
}

TEST_F(ReaderTest, readNextStartElement)
{
    auto xmlBody = R"(
<node1 attr='1'>Node1</node1>
<node2 attr='2'>Node2</node2>
)";

    givenDataAsXMLStream(xmlBody);

    // start of document
    EXPECT_TRUE(Reader()->isStartOfDocument());
    Reader()->readElement("document");
    EXPECT_STREQ(Reader()->localName(), "document");

    // next element
    EXPECT_TRUE(Reader()->readNextElement());
    EXPECT_STREQ(Reader()->localName(), "node1");
    EXPECT_STREQ(Reader()->getAttribute("attr"), "1");
    Reader()->readEndElement("node1");
    EXPECT_TRUE(Reader()->isEndOfElement());

    // next element
    EXPECT_TRUE(Reader()->readNextElement());
    EXPECT_STREQ(Reader()->localName(), "node2");
    EXPECT_STREQ(Reader()->getAttribute("attr"), "2");
    Reader()->readEndElement("node2");
    EXPECT_TRUE(Reader()->isEndOfElement());
    Reader()->readEndElement("document");
    EXPECT_TRUE(Reader()->isEndOfDocument());
}

TEST_F(ReaderTest, readNextStartEndElement)
{
    auto xmlBody = R"(
<node1 attr='1'/>
<node2 attr='2'/>
)";

    givenDataAsXMLStream(xmlBody);

    // start of document
    EXPECT_TRUE(Reader()->isStartOfDocument());
    Reader()->readElement("document");
    EXPECT_STREQ(Reader()->localName(), "document");

    // next element
    EXPECT_TRUE(Reader()->readNextElement());
    EXPECT_STREQ(Reader()->localName(), "node1");
    EXPECT_STREQ(Reader()->getAttribute("attr"), "1");

    // next element
    EXPECT_TRUE(Reader()->readNextElement());
    EXPECT_STREQ(Reader()->localName(), "node2");
    EXPECT_STREQ(Reader()->getAttribute("attr"), "2");
    EXPECT_FALSE(Reader()->readNextElement());
    EXPECT_TRUE(Reader()->isEndOfDocument());
}

TEST_F(ReaderTest, charStreamBase64Encoded)
{
    // Arrange
    static constexpr size_t bufferSize {100};
    std::array<char, bufferSize> buffer {};
    givenDataAsXMLStream("<data>RnJlZUNBRCByb2NrcyEg8J+qqPCfqqjwn6qo\n</data>");
    Reader()->readElement("data");
    Reader()->beginCharStream(Base::CharStreamFormat::Base64Encoded);

    // Act
    Reader()->charStream().getline(buffer.data(), bufferSize);
    Reader()->endCharStream();

    // Assert
    // Conversion done using https://www.base64encode.org for testing purposes
    EXPECT_EQ(std::string("FreeCAD rocks! 🪨🪨🪨"), std::string(buffer.data()));
}

// The archive reader hands an entry stream a file handle that an earlier
// stream is done with (docs/HandsOnLog.md, entry 47). What that must not
// change: a stream reads its own entry whatever else is open, in any order,
// and after the reader that opened it is gone.
class ZipFileReaderTest: public ::testing::Test
{
protected:
    void SetUp() override
    {
        _archive = (fs::path(_tempDir.string()) / "entries.zip").string();
        zipios::ZipOutputStream zip(_archive);
        for (int i = 0; i < count; ++i) {
            zip.putNextEntry(name(i));
            const std::string data = content(i);
            zip.write(data.data(), static_cast<std::streamsize>(data.size()));
        }
        zip.close();
    }

    static std::string name(int i)
    {
        return fmt::format("entry{}.txt", i);
    }

    /// Long enough to be read in several turns, and different for every entry.
    static std::string content(int i)
    {
        std::string data;
        for (int line = 0; line < 400 + 7 * i; ++line) {
            data += fmt::format("entry {} line {}\n", i, line);
        }
        return data;
    }

    static std::string rest(std::istream& in)
    {
        return {std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>()};
    }

    static constexpr int count {12};
    tests::TempDirectory _tempDir {"unit_test_ZipFileReader"};
    std::string _archive;
};

TEST_F(ZipFileReaderTest, everyEntryOneAfterAnother)
{
    Base::ZipFileReader reader(_archive);

    for (int turn = 0; turn < 3; ++turn) {
        for (int i = count - 1; i >= 0; --i) {
            auto stream = reader.openEntry(name(i));
            ASSERT_TRUE(stream);
            EXPECT_EQ(rest(*stream), content(i)) << name(i) << ", turn " << turn;
        }
    }
    EXPECT_FALSE(reader.openEntry("no such entry"));
}

TEST_F(ZipFileReaderTest, theWriterTheReaderAndTheFileSayTheSameContents)
{
    const auto written = [this](const std::string& file, const std::string& last, bool note) {
        const std::string path = (fs::path(_tempDir.string()) / file).string();
        Base::ZipWriter writer(path.c_str());
        if (note) {
            writer.putNextEntry(Base::archiveNoteName());
            writer.Stream() << "a text in front";
        }
        writer.putNextEntry("Document.xml");
        writer.Stream() << "<Document/>";
        writer.putNextEntry("last");
        writer.Stream() << last;
        EXPECT_TRUE(writer.close());
        return std::pair {path, writer.contents()};
    };
    const auto [one, contents] = written("one.zip", "abc", false);

    EXPECT_FALSE(contents.empty());
    EXPECT_EQ(Base::ZipFileReader(one).contents(), contents);
    EXPECT_EQ(Base::archiveContents(one), contents);
    EXPECT_EQ(written("same.zip", "abc", false).second, contents);
    EXPECT_NE(written("other.zip", "abd", false).second, contents);

    // The text in front is no part of it
    const auto [noted, notedContents] = written("noted.zip", "abc", true);
    EXPECT_EQ(notedContents, contents);
    EXPECT_EQ(Base::ZipFileReader(noted).contents(), contents);
    EXPECT_EQ(Base::archiveContents(noted), contents);

    // No whole archive, no contents
    fs::resize_file(one, fs::file_size(one) - 1);
    EXPECT_EQ(Base::archiveContents(one), "");
    EXPECT_EQ(Base::archiveContents(one + ".none"), "");
}

TEST_F(ZipFileReaderTest, streamsAliveTogetherReadTheirOwnEntry)
{
    Base::ZipFileReader reader(_archive);
    auto a = reader.openEntry(name(3));
    auto b = reader.openEntry(name(7));
    ASSERT_TRUE(a);
    ASSERT_TRUE(b);

    // A line of each in turn: either would lose its place on a shared handle.
    std::string gotA;
    std::string gotB;
    std::string line;
    bool more = true;
    while (more) {
        more = false;
        if (std::getline(*a, line)) {
            gotA += line + "\n";
            more = true;
        }
        if (std::getline(*b, line)) {
            gotB += line + "\n";
            more = true;
        }
    }

    EXPECT_EQ(gotA, content(3));
    EXPECT_EQ(gotB, content(7));
}

TEST_F(ZipFileReaderTest, aStreamLeftHalfReadDoesNotSpoilTheNext)
{
    Base::ZipFileReader reader(_archive);
    {
        auto half = reader.openEntry(name(5));
        ASSERT_TRUE(half);
        std::string line;
        std::getline(*half, line);
        EXPECT_EQ(line, "entry 5 line 0");
    }
    {
        auto past = reader.openEntry(name(count - 1));
        ASSERT_TRUE(past);
        EXPECT_EQ(rest(*past), content(count - 1));
        // read to the end and past it: the handle goes back at the end of the entry
        EXPECT_EQ(past->peek(), std::char_traits<char>::eof());
    }

    auto next = reader.openEntry(name(0));
    ASSERT_TRUE(next);
    EXPECT_EQ(rest(*next), content(0));
}

TEST_F(ZipFileReaderTest, aStreamOutlivesItsReader)
{
    std::unique_ptr<std::istream> stream;
    {
        Base::ZipFileReader reader(_archive);
        stream = reader.openEntry(name(9));
    }

    ASSERT_TRUE(stream);
    EXPECT_EQ(rest(*stream), content(9));
}

TEST_F(ZipFileReaderTest, entryNamesComeInArchiveOrder)
{
    Base::ZipFileReader reader(_archive);

    std::vector<std::string> expected;
    for (int i = 0; i < count; ++i) {
        expected.push_back(name(i));
    }
    EXPECT_EQ(reader.entryNames(), expected);
}

TEST_F(ZipFileReaderTest, eachReaderReadsTheDirectoryOnce)
{
    const std::size_t before = Base::ZipFileReader::directoryReads();
    {
        Base::ZipFileReader reader(_archive);
        auto stream = reader.openEntry(name(2));
        ASSERT_TRUE(stream);
        EXPECT_EQ(rest(*stream), content(2));
    }
    EXPECT_EQ(Base::ZipFileReader::directoryReads() - before, 1U);
}

// A name is the bytes the archive holds: UTF-8 here, as FreeCAD writes it
// (zipios sets no flag for it, and nothing is decoded on the way in).
TEST_F(ZipFileReaderTest, aNameOutsideAsciiIsFoundByItsBytes)
{
    const std::string utf8Name = "d\xC3\xA9tail-\xE6\x96\x87\xE4\xBB\xB6.brp";
    const std::string archive = (fs::path(_tempDir.string()) / "names.zip").string();
    {
        zipios::ZipOutputStream zip(archive);
        zip.putNextEntry("Document.xml");
        zip << "<Document/>";
        zip.putNextEntry(utf8Name);
        zip << content(4);
        zip.close();
    }
    Base::ZipFileReader reader(archive);

    EXPECT_TRUE(reader.hasEntry(utf8Name));
    auto stream = reader.openEntry(utf8Name);
    ASSERT_TRUE(stream);
    EXPECT_EQ(rest(*stream), content(4));
    EXPECT_EQ(reader.entryNames(), (std::vector<std::string> {"Document.xml", utf8Name}));
}

// Zip64: a directory past what the classic end record can say -- more than
// 65535 entries, or offsets past 4 GiB -- is found through the zip64 end
// record, and an offset through the entry's zip64 extra field. zipios writes
// neither, so the archives are made here by hand: stored entries, written the
// way Python's zipfile and 7-Zip write them.
namespace
{
std::uint32_t crc32Of(const std::string& data)
{
    std::uint32_t crc = 0xFFFFFFFFU;
    for (unsigned char c : data) {
        crc ^= c;
        for (int k = 0; k < 8; ++k) {
            crc = (crc >> 1) ^ (0xEDB88320U & (0U - (crc & 1U)));
        }
    }
    return ~crc;
}

void put16(std::string& out, std::uint64_t v)
{
    out += char(v & 0xFF);
    out += char((v >> 8) & 0xFF);
}

void put32(std::string& out, std::uint64_t v)
{
    put16(out, v & 0xFFFF);
    put16(out, (v >> 16) & 0xFFFF);
}

void put64(std::string& out, std::uint64_t v)
{
    put32(out, v & 0xFFFFFFFFU);
    put32(out, v >> 32);
}

/// A zip64 archive of stored entries. \a offsetsInExtra: every directory
/// entry gives its local header offset as 0xFFFFFFFF and the real one in a
/// zip64 extra field. The end record always defers to the zip64 one.
void writeZip64(const std::string& path,
                const std::vector<std::pair<std::string, std::string>>& entries,
                bool offsetsInExtra)
{
    std::string body;
    std::string cdir;
    for (const auto& [name, data] : entries) {
        const std::uint64_t offset = body.size();
        const std::uint32_t crc = crc32Of(data);
        put32(body, 0x04034b50);
        put16(body, 45);
        put16(body, 0);
        put16(body, 0);
        put32(body, 0);
        put32(body, crc);
        put32(body, data.size());
        put32(body, data.size());
        put16(body, name.size());
        put16(body, 0);
        body += name;
        body += data;

        put32(cdir, 0x02014b50);
        put16(cdir, 45);
        put16(cdir, 45);
        put16(cdir, 0);
        put16(cdir, 0);
        put32(cdir, 0);
        put32(cdir, crc);
        put32(cdir, data.size());
        put32(cdir, data.size());
        put16(cdir, name.size());
        put16(cdir, offsetsInExtra ? 12 : 0);
        put16(cdir, 0);
        put16(cdir, 0);
        put16(cdir, 0);
        put32(cdir, 0);
        put32(cdir, offsetsInExtra ? 0xFFFFFFFFU : offset);
        cdir += name;
        if (offsetsInExtra) {
            put16(cdir, 0x0001);
            put16(cdir, 8);
            put64(cdir, offset);
        }
    }
    const std::uint64_t cdirOffset = body.size();
    const std::uint64_t z64Offset = cdirOffset + cdir.size();
    std::string tail;
    put32(tail, 0x06064b50);
    put64(tail, 44);
    put16(tail, 45);
    put16(tail, 45);
    put32(tail, 0);
    put32(tail, 0);
    put64(tail, entries.size());
    put64(tail, entries.size());
    put64(tail, cdir.size());
    put64(tail, cdirOffset);
    put32(tail, 0x07064b50);
    put32(tail, 0);
    put64(tail, z64Offset);
    put32(tail, 1);
    put32(tail, 0x06054b50);
    put16(tail, 0);
    put16(tail, 0);
    put16(tail, 0xFFFF);
    put16(tail, 0xFFFF);
    put32(tail, 0xFFFFFFFFU);
    put32(tail, 0xFFFFFFFFU);
    put16(tail, 0);
    std::ofstream out(path, std::ios::binary);
    out << body << cdir << tail;
}
}  // namespace

TEST_F(ZipFileReaderTest, aZip64DirectoryIsRead)
{
    const std::string archive = (fs::path(_tempDir.string()) / "zip64.zip").string();
    writeZip64(archive, {{"Document.xml", "<Document/>"}, {"a.brp", content(1)}, {"b.brp", content(2)}},
               true);

    Base::ZipFileReader reader(archive);

    EXPECT_EQ(reader.entryNames(), (std::vector<std::string> {"Document.xml", "a.brp", "b.brp"}));
    for (int i : {2, 1}) {
        auto stream = reader.openEntry(i == 1 ? "a.brp" : "b.brp");
        ASSERT_TRUE(stream);
        EXPECT_EQ(rest(*stream), content(i));
    }
}

TEST_F(ZipFileReaderTest, moreEntriesThanTheClassicRecordCountsAreRead)
{
    const std::string archive = (fs::path(_tempDir.string()) / "many.zip").string();
    std::vector<std::pair<std::string, std::string>> entries;
    constexpr int many = 70000;
    entries.reserve(many);
    for (int i = 0; i < many; ++i) {
        entries.emplace_back(fmt::format("e{}", i), fmt::format("data {}", i));
    }
    writeZip64(archive, entries, false);

    Base::ZipFileReader reader(archive);

    ASSERT_EQ(reader.entryNames().size(), std::size_t(many));
    EXPECT_EQ(reader.entryNames().back(), "e69999");
    auto stream = reader.openEntry("e66000");
    ASSERT_TRUE(stream);
    EXPECT_EQ(rest(*stream), "data 66000");
}

// The directory of a file the user opens is parsed here, from bytes nobody
// vouched for: a damaged one is an error and nothing else -- no crash, no
// hang, no reservation sized by a count the file made up. Each case is a
// good archive with one thing broken, by hand.
TEST_F(ZipFileReaderTest, aDamagedArchiveFailsWithAnError)
{
    auto bytesOf = [](const std::string& path) {
        std::ifstream in(path, std::ios::binary);
        return std::string(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
    };
    auto le16At = [](std::string& b, std::size_t at, std::uint64_t v) {
        b[at] = char(v & 0xFF);
        b[at + 1] = char((v >> 8) & 0xFF);
    };
    auto le32At = [&](std::string& b, std::size_t at, std::uint64_t v) {
        le16At(b, at, v & 0xFFFF);
        le16At(b, at + 2, (v >> 16) & 0xFFFF);
    };
    auto le64At = [&](std::string& b, std::size_t at, std::uint64_t v) {
        le32At(b, at, v & 0xFFFFFFFFU);
        le32At(b, at + 4, v >> 32);
    };
    auto read32 = [](const std::string& b, std::size_t at) {
        std::uint32_t v = 0;
        for (int k = 3; k >= 0; --k) {
            v = (v << 8) | static_cast<unsigned char>(b[at + k]);
        }
        return v;
    };
    auto lastSig = [&](const std::string& b, std::uint32_t sig) {
        for (std::size_t i = b.size() - 4;; --i) {
            if (read32(b, i) == sig) {
                return i;
            }
            if (i == 0) {
                break;
            }
        }
        ADD_FAILURE() << "no signature " << sig;
        return std::size_t(0);
    };

    // A classic archive (zipios) and a zip64 one (by hand), both good.
    const std::string good = bytesOf(_archive);
    const std::string z64Path = (fs::path(_tempDir.string()) / "good64.zip").string();
    writeZip64(z64Path, {{"Document.xml", "<Document/>"}, {"a.brp", content(1)}}, true);
    const std::string good64 = bytesOf(z64Path);
    const std::size_t end = lastSig(good, 0x06054b50);
    const std::size_t dir = read32(good, end + 16);
    const std::size_t end64 = lastSig(good64, 0x06054b50);
    const std::size_t locator = end64 - 20;

    std::vector<std::pair<std::string, std::string>> cases;
    cases.emplace_back("empty", "");
    cases.emplace_back("not a zip", std::string(300, 'x'));
    cases.emplace_back("the tail cut off", good.substr(0, good.size() - 10));
    cases.emplace_back("the directory cut off", good.substr(0, dir + 20) + good.substr(end));
    {
        std::string b = good;
        le16At(b, end + 8, 0xFFFF);
        le16At(b, end + 10, 0xFFFF);
        cases.emplace_back("a count the directory cannot hold", b);
    }
    {
        std::string b = good;
        le32At(b, end + 16, 0x7FFFFFF0U);
        cases.emplace_back("the directory's offset past the file", b);
    }
    {
        std::string b = good;
        le32At(b, end + 12, 0x7FFFFFF0U);
        cases.emplace_back("the directory's size past the file", b);
    }
    {
        std::string b = good;
        le16At(b, dir + 28, 0xFFFF);
        cases.emplace_back("a name length past the directory", b);
    }
    {
        std::string b = good;
        le16At(b, dir + 30, 0xFFFF);
        cases.emplace_back("an extra field length past the directory", b);
    }
    {
        std::string b = good;
        le32At(b, dir + 42, dir);
        cases.emplace_back("a local header at the directory", b);
    }
    {
        std::string b = good;
        // The directory said to start at the first local header and to run
        // up to the end record: it overlaps every entry.
        le32At(b, end + 16, 0);
        le32At(b, end + 12, end);
        cases.emplace_back("a directory over the local headers", b);
    }
    {
        std::string b = good64;
        le64At(b, locator + 8, b.size() + 1000);
        cases.emplace_back("a zip64 locator pointing past the file", b);
    }
    {
        std::string b = good64;
        le64At(b, locator + 8, 0);
        cases.emplace_back("a zip64 locator pointing at a local header", b);
    }
    {
        std::string b = good64;
        const std::size_t z64 = read32(b, locator + 8);
        le64At(b, z64 + 32, 0xFFFFFFFFFFFFULL);
        cases.emplace_back("a zip64 count past everything", b);
    }
    {
        std::string b = good64;
        // The extra field's id no longer zip64's: the offset is all ones
        // with nothing to say what it is.
        const std::size_t firstDir = read32(b, read32(b, locator + 8) + 48);
        const std::size_t nameLen = static_cast<unsigned char>(b[firstDir + 28]);
        le16At(b, firstDir + 46 + nameLen, 0x9999);
        cases.emplace_back("a zip64 offset with no zip64 extra field", b);
    }

    {
        std::string b = good64;
        // A directory of 2^63 bytes whose offset wraps round to end where it
        // should: added, the two say the directory is in its place.
        const std::size_t z64 = read32(b, locator + 8);
        const std::uint64_t huge = 0x8000000000000000ULL;
        le64At(b, z64 + 40, huge);
        le64At(b, z64 + 48, std::uint64_t(z64) - huge);
        cases.emplace_back("a zip64 directory whose offset and size wrap round", b);
    }
    {
        std::string b = good64;
        const std::size_t firstDir = read32(b, read32(b, locator + 8) + 48);
        const std::size_t nameLen = static_cast<unsigned char>(b[firstDir + 28]);
        le64At(b, firstDir + 46 + nameLen + 4, 0xFFFFFFFFFFFFFFF0ULL);
        cases.emplace_back("a zip64 local header offset that wraps round", b);
    }

    for (const auto& [what, bytes] : cases) {
        const std::string path = (fs::path(_tempDir.string()) / "damaged.zip").string();
        {
            std::ofstream out(path, std::ios::binary | std::ios::trunc);
            out << bytes;
        }
        EXPECT_THROW(Base::ZipFileReader reader(path), Base::FileException) << what;
    }
}

// A document's entries are served to their owners while the top reader
// walks its list of registered files, and an owner can add to that list as
// it reads: GuiDocument.xml's view providers register their colour files,
// through the nested reader they are restored from. The list reallocates;
// the name the transaction log's entry sink is handed must still be the
// entry's (register 692: a crash opening a file, the sink's copy of the
// name read from the list's old storage).
namespace
{
class ServedEntry: public Base::Persistence
{
public:
    explicit ServedEntry(std::function<void(Base::Reader&)> restore = {})
        : _restore(std::move(restore))
    {}
    unsigned int getMemSize() const override
    {
        return 0;
    }
    void Save(Base::Writer& /*writer*/) const override
    {}
    void Restore(Base::XMLReader& /*reader*/) override
    {}
    void RestoreDocFile(Base::Reader& reader) override
    {
        if (_restore) {
            _restore(reader);
        }
        else {
            read = {std::istreambuf_iterator<char>(reader), std::istreambuf_iterator<char>()};
        }
    }
    std::string read;

private:
    std::function<void(Base::Reader&)> _restore;
};
}  // namespace

/// The entries a document is read with, in the order they are written.
class XMLReaderEntrySink: public ::testing::Test
{
protected:
    void SetUp() override
    {
        XERCES_CPP_NAMESPACE_QUALIFIER XMLPlatformUtils::Initialize();
    }

    // longer than a string keeps in itself: the names are on the heap
    const std::vector<std::string> names {"first-entry-served-from-the-archive.brp",
                                          "second-entry-a-nested-document.xml",
                                          "third-entry-served-from-the-archive.brp"};

    static std::string head()
    {
        return R"(<?xml version="1.0" encoding="UTF-8"?>)";
    }

    /// Document.xml, then the three entries
    std::vector<std::pair<std::string, std::string>> entries() const
    {
        return {{"Document.xml", head() + "<Document><Objects/></Document>"},
                {names[0], "the first entry's data"},
                {names[1], head() + "<Nested><Files/></Nested>"},
                {names[2], "the third entry's data"}};
    }

    /** The three registered with `xml`, read with the sink set. The second
     * is restored as a document of its own, whose files go to the top
     * reader's list -- until that list has moved.
     */
    void readWithSink(Base::XMLReader& xml)
    {
        xml.readElement("Document");
        ServedEntry first;
        ServedEntry third;
        ServedEntry later;
        ServedEntry nested([&](Base::Reader& reader) {
            Base::XMLReader inner(reader);
            inner.readElement("Nested");
            const auto& list = xml.getFileList();
            const auto capacity = list.capacity();
            while (list.capacity() == capacity) {
                inner.addFile(fmt::format("registered-while-served-{}.txt", registered++), &later);
            }
        });
        xml.addFile(names[0], &first);
        xml.addFile(names[1], &nested);
        xml.addFile(names[2], &third);
        xml.setEntrySink([this](const std::string& name, std::string /*bytes*/) {
            served.push_back(name);
        });
        xml.readFiles();
        firstRead = first.read;
        thirdRead = third.read;
    }

    void expectEveryNameServedAsItIs(const Base::XMLReader& xml) const
    {
        EXPECT_GT(registered, 0);
        EXPECT_EQ(xml.getFileList().size(), names.size() + registered);
        EXPECT_EQ(served, names);
        EXPECT_EQ(firstRead, "the first entry's data");
        EXPECT_EQ(thirdRead, "the third entry's data");
    }

    tests::TempDirectory dir {"unit_test_EntrySink"};
    int registered {0};
    std::vector<std::string> served;
    std::string firstRead;
    std::string thirdRead;
};

TEST_F(XMLReaderEntrySink, servedNameIsTheEntrysWhenItsOwnerRegistersMore)
{
    const std::string archive = (fs::path(dir.string()) / "document.zip").string();
    {
        zipios::ZipOutputStream zip(archive);
        for (const auto& [name, data] : entries()) {
            zip.putNextEntry(name);
            zip.write(data.data(), static_cast<std::streamsize>(data.size()));
        }
        zip.close();
    }
    zipios::ZipInputStream zipstream(archive);
    Base::ZipReader top(zipstream, archive);
    Base::XMLReader xml(top);
    readWithSink(xml);
    expectEveryNameServedAsItIs(xml);
}

// The same, for a document saved as a folder: its files beside Document.xml
TEST_F(XMLReaderEntrySink, servedNameIsTheEntrysWhenItsOwnerRegistersMoreInAFolder)
{
    const fs::path folder = fs::path(dir.string()) / "document";
    fs::create_directories(folder);
    for (const auto& [name, data] : entries()) {
        std::ofstream file((folder / name).string(), std::ios::binary);
        file.write(data.data(), static_cast<std::streamsize>(data.size()));
    }
    Base::FileInfo fi((folder / "Document.xml").string());
    Base::FileReader top(fi, "document/Document.xml");
    Base::XMLReader xml(top);
    readWithSink(xml);
    expectEveryNameServedAsItIs(xml);
}

// A reader that throws leaves the marks of what it had begun. Whoever goes on after
// that ends its own element, and reads what comes next (register 1363)
TEST_F(ReaderTest, anElementEndsByItsMarkWhateverIsLeftInIt)
{
    // Arrange
    givenDataAsXMLStream("<item name='a'><part><deep/></part><part/></item><item name='b'/>");
    int outer = 0;
    int next = 0;
    std::vector<std::string> names;

    // Act
    Reader()->readElement("item", &outer);
    names.emplace_back(Reader()->getAttribute("name"));
    {
        int part = 0;
        int deep = 0;
        Reader()->readElement("part", &part);
        Reader()->readElement("deep", &deep);
    }
    Reader()->readEndElement("item", &outer);
    Reader()->readElement("item", &next);
    names.emplace_back(Reader()->getAttribute("name"));
    Reader()->readEndElement("item", &next);

    // Assert
    EXPECT_EQ(names, (std::vector<std::string> {"a", "b"}));
}

TEST_F(ReaderTest, anElementThatHasEndedDoesNotEndByItsMark)
{
    // Arrange
    givenDataAsXMLStream("<item><part/></item><item/>");
    int item = 0;
    int part = 0;

    // Act
    Reader()->readElement("item", &item);
    Reader()->readElement("part", &part);
    Reader()->readEndElement("part", &part);
    Reader()->readEndElement("item", &item);

    // Assert
    EXPECT_THROW(Reader()->readEndElement("item", &item), Base::XMLParseException);  // NOLINT
}

// An element that is not there has no end either: looked for, it was found with another value,
// or not before the document's end, and all that followed was lost (register 1602)
TEST_F(ReaderTest, anElementThatIsNotThere)
{
    std::istringstream text("<?xml version='1.0' encoding='utf-8'?>\n<Doc>\n"
                            "<Property name='a'>\n<New value='1'/>\n</Property>\n"
                            "<Property name='b'/>\n"
                            "<Property name='c'>\n<Old value='3'>\n</Old>\n</Property>\n"
                            "</Doc>\n");
    Base::XMLReader reader("Doc.xml", text);
    reader.readElement("Doc");
    int guard {};
    for (const std::string name : {"a", "b"}) {
        reader.readElement("Property", &guard);
        EXPECT_EQ(std::string(reader.getAttribute("name")), name);
        reader.watchMissed();
        for (int i = 0; i < 2; ++i) {
            reader.readElement("Old");
            EXPECT_FALSE(reader.hasAttribute("value")) << name;
        }
        reader.readEndElement("Old");
        // Nothing is missing where there is nothing
        EXPECT_EQ(reader.takeMissed().element, name == "a" ? "Old" : "");
        reader.readEndElement("Property", &guard);
    }
    reader.readElement("Property", &guard);
    EXPECT_EQ(std::string(reader.getAttribute("name")), "c");
    reader.readElement("Old");
    EXPECT_EQ(reader.getAttributeAsInteger("value"), 3);
    reader.readEndElement("Old");
    reader.readEndElement("Property", &guard);
    reader.readEndElement("Doc");
}
