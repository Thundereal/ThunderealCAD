// SPDX-License-Identifier: LGPL-2.1-or-later

#include "gtest/gtest.h"

#include "Base/Exception.h"
#include "Base/FileInfo.h"
#include "Base/Persistence.h"
#include "Base/Stream.h"
#include "Base/Writer.h"
#include <src/TempDirectory.h>
#include <cmath>
#include <cstdlib>
#include <random>
#include <sstream>
#include <vector>

// Writer is designed to be a base class, so for testing we actually instantiate a StringWriter,
// which is derived from it

class WriterTest: public ::testing::Test
{
protected:
    // void SetUp() override {}

    // void TearDown() override {}
protected:
    Base::StringWriter _writer;
};

TEST_F(WriterTest, insertTextSimple)
{
    // Arrange
    std::string testTextData {"Simple ASCII data"};
    std::string expectedResult {"<![CDATA[" + testTextData + "]]>"};

    // Act
    _writer.insertText(testTextData);

    // Assert
    EXPECT_EQ(expectedResult, _writer.getString());
}

/// If the data happens to actually include an XML CDATA close marker, that needs to be "escaped" --
/// this is done by breaking it up into two separate CDATA sections, splitting apart the marker.
TEST_F(WriterTest, insertTextNeedsEscape)
{
    // Arrange
    std::string testDataA {"ASCII data with a close marker in it, like so: ]]"};
    std::string testDataB {"> "};
    std::string expectedResult {"<![CDATA[" + testDataA + "]]><![CDATA[" + testDataB + "]]>"};

    // Act
    _writer.insertText(testDataA + testDataB);

    // Assert
    EXPECT_EQ(expectedResult, _writer.getString());
}

TEST_F(WriterTest, insertNonAsciiData)
{
    // Arrange: a character of four bytes, and one written as itself
    std::string testData {"\U0001F450 \xF0\x9F\x98\x80"};
    std::string expectedResult {"<![CDATA[" + testData + "]]>"};

    // Act
    _writer.insertText(testData);

    // Assert
    EXPECT_EQ(expectedResult, _writer.getString());
}

// An XML has no room for them, and no parser reads a document that has one (register 1608)
TEST_F(WriterTest, insertTextWithoutRoomInAnXml)
{
    const std::string mark {"\xEF\xBF\xBD"};
    _writer.insertText(std::string("a\x01\vb\fc\td\ne\xFF\xEF\xBF\xBF\xED\xA0\x80 \xC3\xA4\xC3"));
    EXPECT_EQ("<![CDATA[a" + mark + " b c\td\ne" + mark + mark + mark + mark + mark + " \xC3\xA4"
                  + mark + "]]>",
              _writer.getString());
}

TEST_F(WriterTest, insertTextWithMoreBracketsThanTheMark)
{
    _writer.insertText("x[y[z[0]]]>1 ]]]]> ]] >");
    EXPECT_EQ("<![CDATA[x[y[z[0]]]]]><![CDATA[>1 ]]]]]]><![CDATA[> ]] >]]>", _writer.getString());
}

TEST(EncodeAttribute, whatAnXmlHasNoRoomFor)
{
    using Base::Persistence;
    const std::string mark {"\xEF\xBF\xBD"};
    EXPECT_EQ(Persistence::encodeAttribute("a<b>&\"'\r\n\t"),
              "a&lt;b&gt;&amp;&quot;&apos;&#13;&#10;&#9;");
    EXPECT_EQ(Persistence::encodeAttribute("one\vtwo\fthree"), "one&#10;two&#10;three");
    EXPECT_EQ(Persistence::encodeAttribute(std::string("a\0b\x1F", 4)), "a" + mark + "b" + mark);
    // U+FFFE, U+FFFF; U+FFFD and the last character of all are characters
    EXPECT_EQ(Persistence::encodeAttribute("\xEF\xBF\xBE\xEF\xBF\xBF"), mark + mark);
    const std::string last {"\xF4\x8F\xBF\xBF"};
    EXPECT_EQ(Persistence::encodeAttribute(mark + last), mark + last);
    // No UTF-8: a byte of another code, a longer form than needed, half a pair, cut off
    EXPECT_EQ(Persistence::encodeAttribute("\xE4 "), mark + " ");
    EXPECT_EQ(Persistence::encodeAttribute("\xC0\xAF"), mark + mark);
    EXPECT_EQ(Persistence::encodeAttribute("\xED\xA0\x80"), mark + mark + mark);
    EXPECT_EQ(Persistence::encodeAttribute("\xF0\x9F\x98"), mark + mark + mark);
}

TEST_F(WriterTest, beginCharStream)
{
    // Arrange & Act
    auto& checkStream {_writer.beginCharStream()};

    // Assert
    EXPECT_TRUE(checkStream.good());
}

TEST_F(WriterTest, beginCharStreamTwice)
{
    // Arrange
    _writer.beginCharStream();

    // Act & Assert
    EXPECT_THROW(_writer.beginCharStream(), Base::RuntimeError);
}

TEST_F(WriterTest, endCharStream)
{
    // Arrange
    _writer.beginCharStream();

    // Act
    _writer.endCharStream();

    // Assert
    EXPECT_EQ("<![CDATA[]]>", _writer.getString());
}

TEST_F(WriterTest, endCharStreamTwice)
{
    // Arrange
    _writer.beginCharStream();
    _writer.endCharStream();

    // Act
    _writer.endCharStream();  // Doesn't throw, or do anything at all

    // Assert
    EXPECT_EQ("<![CDATA[]]>", _writer.getString());
}

TEST_F(WriterTest, charStream)
{
    // Arrange
    auto& streamA {_writer.beginCharStream()};

    // Act
    auto& streamB {_writer.charStream()};

    // Assert
    EXPECT_EQ(&streamA, &streamB);
}

TEST_F(WriterTest, charStreamBase64Encoded)
{
    // Arrange
    _writer.beginCharStream(Base::CharStreamFormat::Base64Encoded);
    std::string data {"FreeCAD rocks! 🪨🪨🪨"};

    // Act
    _writer.charStream() << data;
    _writer.endCharStream();

    // Assert
    // Conversion done using https://www.base64encode.org for testing purposes
    EXPECT_EQ(std::string("RnJlZUNBRCByb2NrcyEg8J+qqPCfqqjwn6qo\n"), _writer.getString());
}

/// A double is saved as the shortest text that reads back as itself, where
/// the fixed 16 decimals wrote noise, lost a tiny value whole and read 0.1 to 1
/// back as another double about a third of the time
TEST_F(WriterTest, doubleIsShortestRoundTrip)
{
    const double values[] {0.1, 1e-20, 12345.678, 0.5 + 0x1p-53, 2.0, -0.0, 5e-324, 1e300};
    for (double value : values) {
        _writer.Stream() << value << ' ';
    }
    EXPECT_EQ(_writer.getString(),
              "0.1 1e-20 12345.678 0.5000000000000001 2 -0 5e-324 1e+300 ");

    // Every one reads back as the double written
    std::mt19937_64 random(7);
    std::uniform_real_distribution<double> unit(-1., 1.);
    Base::StringWriter writer;
    std::vector<double> written;
    for (int i = 0; i < 10000; ++i) {
        written.push_back(unit(random) * std::pow(10., i % 41 - 20));
        writer.Stream() << written.back() << ' ';
    }
    std::istringstream text(writer.getString());
    for (double value : written) {
        std::string token;
        text >> token;
        EXPECT_EQ(std::strtod(token.c_str(), nullptr), value) << token;
    }
}

/// A caller asking for its own precision gets it, as before
TEST_F(WriterTest, doubleAtAnotherPrecision)
{
    const auto precision = _writer.Stream().precision(3);
    _writer.Stream() << 0.1;
    _writer.Stream().precision(precision);
    _writer.Stream() << ' ' << 0.1;
    EXPECT_EQ(_writer.getString(), "0.100 0.1");
}

// ---------------------------------------------------------------------------
// FileWriter writes real files, so these do not share the StringWriter fixture
// above. Both cases are about the path rather than the content: on Windows a
// narrow path is converted with the ANSI code page and stops at MAX_PATH, and
// FileWriter was the last narrow-path stream in Base.
// ---------------------------------------------------------------------------

class FileWriterTest: public ::testing::Test
{
protected:
    /// What is on disk under \a path, read back through Base::FileInfo -- the
    /// wide path on Windows, so a name this finds is the name the entry really
    /// has there rather than the one it was asked for.
    static std::string readEntry(const std::string& path)
    {
        Base::FileInfo info(path);
        Base::ifstream from(info, std::ios::in | std::ios::binary);
        std::ostringstream out;
        out << from.rdbuf();
        return out.str();
    }

    std::string entryPath(const std::string& name) const
    {
        return _dir.string() + "/" + name;
    }

    tests::TempDirectory _dir {"fcFileWriterTest"};
};

/// An entry is named after the object and property that own it, and an object
/// name only has to be a script identifier -- so the name reaches the writer as
/// UTF-8 and has to survive as itself. Converted with the ANSI code page it
/// lands on disk as mojibake, which nothing can then find by name again.
TEST_F(FileWriterTest, entryNameIsNotAscii)
{
    // Arrange: katakana, escaped because the sources here are ASCII.
    const std::string name {"\xe3\x83\x91\xe3\x83\xbc\xe3\x83\x84.txt"};
    Base::FileWriter writer(_dir.string().c_str());

    // Act
    writer.putNextEntry(name.c_str());
    writer.Stream() << "payload";
    writer.close();

    // Assert
    EXPECT_EQ("payload", readEntry(entryPath(name)));
}

/// The same names admit any length, so the path an entry lands on can pass the
/// 260 characters Windows stops at unless the process and the call both ask for
/// more. Each component stays inside the 255 bytes a file system takes.
TEST_F(FileWriterTest, entryPathPastMaxPath)
{
    // Arrange
    const std::string directory(150, 'd');
    const std::string name = directory + "/" + std::string(150, 'e') + ".txt";
    ASSERT_TRUE(Base::FileInfo(entryPath(directory)).createDirectory());
    ASSERT_GT(entryPath(name).size(), 260U);
    Base::FileWriter writer(_dir.string().c_str());

    // Act
    writer.putNextEntry(name.c_str());
    writer.Stream() << "payload";
    writer.close();

    // Assert
    EXPECT_EQ("payload", readEntry(entryPath(name)));
}
