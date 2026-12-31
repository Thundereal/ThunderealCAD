// SPDX-License-Identifier: LGPL-2.1-or-later

#include <gtest/gtest.h>

#include <App/UnreadPiece.h>

// App::unreadPiece(): what the XML has of a property nobody could read (register 1587)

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

TEST(UnreadPiece, ofTheObjectAsked)
{
    std::string piece;
    ASSERT_TRUE(App::unreadPiece(text, "B", "P", piece));
    EXPECT_EQ(piece, "<I v=\"2\"/>");
    ASSERT_TRUE(App::unreadPiece(text, "A", "P", piece));
    EXPECT_EQ(piece,
              "\n<Text><![CDATA[</Property> ]]></Text>\n"
              "<Inner><Properties><Property name=\"P\"><I v=\"1\"/></Property></Properties></Inner>\n"
              "        ");
    ASSERT_TRUE(App::unreadPiece(text, "A", "Empty", piece));
    EXPECT_EQ(piece, "");
}

TEST(UnreadPiece, ofTheDocument)
{
    std::string piece;
    ASSERT_TRUE(App::unreadPiece(text, "", "P", piece));
    EXPECT_NE(piece.find("the document's"), std::string::npos);
}

TEST(UnreadPiece, noneWhereThereIsNone)
{
    std::string piece;
    EXPECT_FALSE(App::unreadPiece(text, "C", "P", piece));
    EXPECT_FALSE(App::unreadPiece(text, "B", "Other", piece));
    EXPECT_FALSE(App::unreadPiece("", "B", "P", piece));
    const std::string whole(text);
    EXPECT_FALSE(App::unreadPiece(whole.substr(0, whole.find("<I v=\"2\"")), "B", "P", piece));
}

TEST(UnreadPiece, whetherItNamesAFile)
{
    EXPECT_TRUE(App::namesAFile("<Mesh file=\"Net.bms\"/>"));
    EXPECT_TRUE(App::namesAFile("<Part ElementMap=\"0.17\" hash=\"4b57\"/>"));
    EXPECT_FALSE(App::namesAFile("<FloatList file=\"\"/>"));
    EXPECT_FALSE(App::namesAFile("<String value=\"a file='x'\"/>"));
}
