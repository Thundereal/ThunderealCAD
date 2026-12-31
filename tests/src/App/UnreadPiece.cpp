// SPDX-License-Identifier: LGPL-2.1-or-later

#include <gtest/gtest.h>

#include <fstream>
#include <iterator>
#include <string>

#include <App/Application.h>
#include <App/Document.h>
#include <App/DocumentObject.h>
#include <App/PropertyStandard.h>
#include <App/UnreadPiece.h>
#include <Base/FileInfo.h>

#include <src/App/InitApplication.h>

// App::findUnreadPieces(): what the XML has of a property nobody could read (register 1587)

namespace
{
const char* const text = R"(<?xml version='1.0' encoding='utf-8'?>
<!-- <Object name="A"><Properties><Property name="P">no</Property></Properties></Object> -->
<Document SchemaVersion="5">
  <Properties Count="1">
    <Property name="P" type="T">
      <String value="the document's"/>
    </Property>
  </Properties>
  <Objects Count="2">
    <Object type="X" name="A" id="1"/>
    <Object type="X" name="B" id="2"/>
  </Objects>
  <ObjectData Count="2">
    <Object name="A">
      <Extensions Count="1"><Extension name="E"><Properties Count="1">
        <Property name="P" type="T"><String value="the extension's"/></Property>
      </Properties></Extension></Extensions>
      <Properties Count="3">
        <_Property name="P" type="T"/>
        <Property name="Other" type="T"><String value="a > b <Property name='P'>"/></Property>
        <Property name="Empty" type="T"/>
        <Property name="P" type="T">
<Text><![CDATA[</Property> ]]></Text>
<Inner><Properties><Property name="P"><I v="1"/></Property></Properties></Inner>
        </Property>
      </Properties>
    </Object>
    <Object name="B">
      <Properties Count="1"><Property type='T' name='P'><I v="2"/></Property></Properties>
    </Object>
  </ObjectData>
</Document>
)";
}  // namespace

namespace
{
App::UnreadPiece pieceOf(const std::string& xml, const char* object, const char* property)
{
    App::UnreadPieces wanted {{{object, property}, {}}};
    App::findUnreadPieces(xml, wanted);
    return wanted.begin()->second;
}
}  // namespace

TEST(UnreadPiece, ofTheObjectAsked)
{
    auto piece = pieceOf(text, "B", "P");
    ASSERT_TRUE(piece.found);
    EXPECT_EQ(piece.text, "<I v=\"2\"/>");
    EXPECT_EQ(piece.type, "T");
    piece = pieceOf(text, "A", "P");
    ASSERT_TRUE(piece.found);
    EXPECT_EQ(piece.text,
              "\n<Text><![CDATA[</Property> ]]></Text>\n"
              "<Inner><Properties><Property name=\"P\"><I v=\"1\"/></Property></Properties>"
              "</Inner>\n        ");
    piece = pieceOf(text, "A", "Empty");
    ASSERT_TRUE(piece.found);
    EXPECT_EQ(piece.text, "");
}

TEST(UnreadPiece, ofTheDocument)
{
    const auto piece = pieceOf(text, "", "P");
    ASSERT_TRUE(piece.found);
    EXPECT_NE(piece.text.find("the document's"), std::string::npos);
}

TEST(UnreadPiece, noneWhereThereIsNone)
{
    EXPECT_FALSE(pieceOf(text, "C", "P").found);
    EXPECT_FALSE(pieceOf(text, "B", "Other").found);
    EXPECT_FALSE(pieceOf("", "B", "P").found);
    const std::string whole(text);
    EXPECT_FALSE(pieceOf(whole.substr(0, whole.find("<I v=\"2\"")), "B", "P").found);
}

// Of a program that writes every object with a value this one cannot read: all are
// asked for at once, and are had in the one pass there is
TEST(UnreadPiece, allOfThemAtOnce)
{
    constexpr int count = 10000;
    std::string xml = "<Document><ObjectData>";
    App::UnreadPieces wanted;
    for (int i = 0; i < count; ++i) {
        const std::string name = "Object" + std::to_string(i);
        xml += "<Object name=\"" + name + "\"><Properties><Property name=\"P\" type=\"T\">"
            + std::to_string(i) + "</Property><Property name=\"Q\" type=\"T\">q</Property>"
              "</Properties></Object>";
        wanted[{name, "P"}];
    }
    xml += "</ObjectData></Document>";
    wanted[{"Object5", "None"}];
    App::findUnreadPieces(xml, wanted);
    int found = 0;
    for (const auto& each : wanted) {
        found += each.second.found && "Object" + each.second.text == each.first.first;
    }
    EXPECT_EQ(found, count);
}

TEST(UnreadPiece, whetherItNamesAFile)
{
    EXPECT_TRUE(App::namesAFile("<Mesh file=\"Net.bms\"/>"));
    EXPECT_TRUE(App::namesAFile("<Part ElementMap=\"0.17\" hash=\"4b57\"/>"));
    EXPECT_FALSE(App::namesAFile("<FloatList file=\"\"/>"));
    EXPECT_FALSE(App::namesAFile("<String value=\"a file='x'\"/>"));
}

TEST(UnreadPiece, whetherItLeansOnStrings)
{
    EXPECT_TRUE(App::leansOnStrings("<Sub value=\";#1f:3;XTR.Face1\"/>"));
    EXPECT_FALSE(App::leansOnStrings("<String value=\"two&#10;lines, # and #x\"/>"));
}

namespace
{
std::string bytesOf(const std::string& path)
{
    std::ifstream file(path, std::ios::binary);
    return {std::istreambuf_iterator<char>(file), {}};
}

/// A folder with an object whose number is `value`, and `text` in its place there
std::string folderWith(const std::string& path, int value, const std::string& text)
{
    Base::FileInfo(path).createDirectory();
    auto doc = App::GetApplication().newDocument("Plan", "Plan");
    auto obj = doc->addObject("App::FeatureTest", "Held");
    static_cast<App::PropertyInteger*>(obj->getPropertyByName("Integer"))->setValue(value);
    doc->saveAs(path.c_str());
    App::GetApplication().closeDocument(doc->getName());
    const std::string file = path + "/Held.xml";
    std::string xml = bytesOf(file);
    const std::string was = "<Integer value=\"" + std::to_string(value) + "\"/>";
    const auto at = xml.find(was);
    EXPECT_NE(at, std::string::npos);
    if (at != std::string::npos) {
        xml.replace(at, was.size(), text);
    }
    std::ofstream(file, std::ios::binary) << xml;
    return file;
}
}  // namespace

// As a recovery after a crash is, and an older version: read from one place, and
// saved to another, which has a value of that name as well
TEST(UnreadPiece, fromWhereItWasRead)
{
    tests::initApplication();
    const std::string dir = App::Application::getTempFileName("unread-piece");
    Base::FileInfo(dir).createDirectory();
    folderWith(dir + "/read", 812, "<Integer valeu=\"812\"/>");
    const std::string own = folderWith(dir + "/own", 813, "<Integer valeu=\"813\"/>");

    auto doc = App::GetApplication().newDocument("Recovered", "Recovered");
    doc->FileName.setValue(dir + "/own");
    doc->restore((dir + "/read").c_str());
    auto obj = doc->getObject("Held");
    ASSERT_NE(obj, nullptr);
    const auto lost = obj->getPropertyByName("Integer")->lostDocFile();
    ASSERT_NE(lost, nullptr);
    ASSERT_NE(lost->xml, nullptr);
    EXPECT_NE(lost->xml->find("812"), std::string::npos) << *lost->xml;
    EXPECT_NE(bytesOf(own).find("813"), std::string::npos) << "the other is as it was";
    App::GetApplication().closeDocument(doc->getName());
    Base::FileInfo(dir).deleteDirectoryRecursive();
}
