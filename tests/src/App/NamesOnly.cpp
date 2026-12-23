// SPDX-License-Identifier: LGPL-2.1-or-later

// What leaves with a document names a file, never a folder (register 987)

#include <gtest/gtest.h>

#include "App/NamesOnly.h"

using App::withoutFolders;
using App::xmlWithoutFolders;

TEST(NamesOnly, aPathInAMessageKeepsItsName)
{
    EXPECT_EQ(withoutFolders("cannot read /home/me/secret work/data.csv"),
              "cannot read data.csv");
    EXPECT_EQ(withoutFolders("cannot read /home/me/data.csv: no such file"),
              "cannot read data.csv: no such file");
    EXPECT_EQ(withoutFolders("/a/b/c.step has no solid, see 'x/y'"), "c.step has no solid, see 'x/y'");
    EXPECT_EQ(withoutFolders("'/a/b/c.step' and '/a/d/e.step' differ"), "'c.step' and 'e.step' differ");
    EXPECT_EQ(withoutFolders("open(~/work/x.py)"), "open(x.py)");
    EXPECT_EQ(withoutFolders("file:///home/me/x.py"), "x.py");
    EXPECT_EQ(withoutFolders("python:/home/me/macros/save.py:20"), "python:save.py:20");
}

TEST(NamesOnly, windowsPathsToo)
{
    EXPECT_EQ(withoutFolders("cannot read C:\\Users\\me\\my work\\data.csv"), "cannot read data.csv");
    EXPECT_EQ(withoutFolders("cannot read C:/Users/me/data.csv"), "cannot read data.csv");
    EXPECT_EQ(withoutFolders("on \\\\server\\share\\me\\data.csv"), "on data.csv");
    // as JSON has it
    EXPECT_EQ(withoutFolders(R"({"version":3,"path":"C:\\Users\\new\\ours.FCStd"})"),
              R"({"version":3,"path":"ours.FCStd"})");
    EXPECT_EQ(withoutFolders(R"({"e":"say \"C:\\a\\b.txt\" now"})"), R"({"e":"say \"b.txt\" now"})");
}

TEST(NamesOnly, whatIsNoPathStays)
{
    for (const char* text : {"", "7850 kg/m^3 and N/mm", "and/or", "1/2 of 3 / 4", "see https://a.org/b/c.html",
                             "/x alone", "Fillet: 4/5 edges", "a \\ b"}) {
        EXPECT_EQ(withoutFolders(text), text);
    }
}

TEST(NamesOnly, theAttributesOfTheSavedXml)
{
    const std::string xml = "<FileIncluded hash=\"ab\" name=\"note.txt\" original=\"/home/me/a b/note.txt\"/>"
                            "<Object name=\"A\" Error=\"cannot read &quot;/home/me/x.csv&quot;\" id=\"3\">"
                            "<String value=\"/home/me/kept\"/>";
    const std::string is = "<FileIncluded hash=\"ab\" name=\"note.txt\" original=\"note.txt\"/>"
                           "<Object name=\"A\" Error=\"cannot read &quot;x.csv&quot;\" id=\"3\">"
                           "<String value=\"/home/me/kept\"/>";
    EXPECT_EQ(xmlWithoutFolders(xml), is);
    EXPECT_EQ(xmlWithoutFolders(is), is);
    // As long as it was, and everything else where it was
    const std::string same = xmlWithoutFolders(xml, true);
    EXPECT_EQ(same.size(), xml.size());
    EXPECT_EQ(same.find("/home/me/a"), std::string::npos);
    EXPECT_EQ(same.find("<Object"), xml.find("<Object"));
    EXPECT_EQ(same.find("<String"), xml.find("<String"));
    EXPECT_EQ(xmlWithoutFolders(same, true), same);
    // ... and the same value as one written now
    const std::string file = xml.substr(0, xml.find("<Object"));
    EXPECT_EQ(xmlWithoutFolders(xmlWithoutFolders(file, true)), xmlWithoutFolders(file));
}
