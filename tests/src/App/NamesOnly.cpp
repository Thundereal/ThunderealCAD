// SPDX-License-Identifier: LGPL-2.1-or-later

// What leaves with a document names a file, never a folder (register 987)

#include <gtest/gtest.h>

#include <boost/crc.hpp>

#include <QDir>
#include <QTemporaryDir>

#include "App/NamesOnly.h"

using App::placeFrom;
using App::rowWithoutFolders;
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
    // (named first: MSVC cannot take a raw string with \" in it as a macro's argument)
    const std::string said = R"({"e":"say \"C:\\a\\b.txt\" now"})";
    const std::string is = R"({"e":"say \"b.txt\" now"})";
    EXPECT_EQ(withoutFolders(said), is);
}

TEST(NamesOnly, whatIsNoPathStays)
{
    for (const char* text : {"", "7850 kg/m^3 and N/mm", "and/or", "1/2 of 3 / 4", "see https://a.org/b/c.html",
                             "/x alone", "C++/small parts/a.FCStd", "Fillet: 4/5 edges", "a \\ b"}) {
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

TEST(NamesOnly, aFileOfASetSaysItsPlaceFromTheDocument)
{
    QTemporaryDir made;
    ASSERT_TRUE(made.isValid());
    const std::string dir = made.path().toUtf8().constData();
    ASSERT_TRUE(QDir(made.path()).mkpath(QStringLiteral("ours/a b/C++")));
    ASSERT_TRUE(QDir(made.path()).mkpath(QStringLiteral("library")));
    const std::string file = dir + "/ours/Asm.FCStd";
    EXPECT_EQ(placeFrom(dir + "/ours/Part.FCStd", file), "Part.FCStd");
    EXPECT_EQ(placeFrom(dir + "/ours/a b/C++/Part.FCStd", file), "a b/C++/Part.FCStd");
    // ... of a folder still to be made too
    EXPECT_EQ(placeFrom(dir + "/ours/new/Bolt.FCStd", file), "new/Bolt.FCStd");
    // Outside, as a link to it is saved: whole
    EXPECT_EQ(placeFrom(dir + "/library/Bolt.FCStd", file), dir + "/library/Bolt.FCStd");
    // ... but not one of a folder that is not there
    EXPECT_EQ(placeFrom(dir + "/gone/secret/Bolt.FCStd", file), "Bolt.FCStd");
    EXPECT_EQ(placeFrom(dir + "/gone/secret/Bolt.FCStd", ""), "Bolt.FCStd");
    // One said so before is said so again
    EXPECT_EQ(placeFrom("a b/C++/Part.FCStd", file), "a b/C++/Part.FCStd");
    EXPECT_EQ(placeFrom("", file), "");
#ifndef _WIN32
    EXPECT_EQ(placeFrom("C:\\Users\\me\\Part.FCStd", file), "Part.FCStd");
#endif
}

TEST(NamesOnly, whatIsReadBackFromARowStays)
{
    QTemporaryDir made;
    ASSERT_TRUE(made.isValid());
    const std::string dir = made.path().toUtf8().constData();
    const std::string file = dir + "/Asm.FCStd";
    const std::string row = R"({"set":{"id":"7","files":[{"theirs":"/home/you/set/Part.FCStd",)"
        R"("relative":"C++/x/Part.FCStd","our_file":")" + dir + R"(/C++/x/Part.FCStd","branch":"/a/b/c",)"
        R"("held":3,"write_to":""}],"changed":[")" + dir + R"(/C++/x/Part.FCStd"]}})";
    const std::string is = R"({"set":{"id":"7","files":[{"theirs":"Part.FCStd",)"
        R"("relative":"C++/x/Part.FCStd","our_file":"C++/x/Part.FCStd","branch":"/a/b/c",)"
        R"("held":3,"write_to":""}],"changed":["C++/x/Part.FCStd"]}})";
    EXPECT_EQ(rowWithoutFolders(row, file), is);
    EXPECT_EQ(rowWithoutFolders(is, file), is);
    EXPECT_EQ(rowWithoutFolders(R"({"theirs":"/home/you/lib/B.FCStd","relative":"../../home/you/lib/B.FCStd"})", file),
              R"({"theirs":"B.FCStd","relative":"B.FCStd"})");
    EXPECT_EQ(rowWithoutFolders("As found: /home/me/x.FCStd", file), "As found: x.FCStd");
    // Cut short, it is no JSON: a text like another
    EXPECT_EQ(rowWithoutFolders(R"({"path":"/home/me/x.FCStd)", file), R"({"path":"x.FCStd)");
    EXPECT_EQ(rowWithoutFolders("{\"error\":\"cannot read /home/me/x.csv: \\u00e4\"}", file).find("/home"),
              std::string::npos);
}

namespace
{

/// A part of a PNG: its length, its kind, what it holds, and the checksum
std::string part(const std::string& kind, const std::string& holds)
{
    auto number = [](unsigned long n) {
        std::string out;
        for (int i = 3; i >= 0; --i)
            out += static_cast<char>(n >> (8 * i));
        return out;
    };
    boost::crc_32_type sum;
    sum.process_bytes((kind + holds).data(), kind.size() + holds.size());
    return number(holds.size()) + kind + holds + number(sum.checksum());
}

}  // namespace

TEST(NamesOnly, aPreviewDoesNotSayWhereItsDocumentWas)
{
    // (that a reader of pictures takes it: tests/gui/saved-picture-says-no-folder.py)
    const std::string sign = "\x89PNG\r\n\x1a\n";
    const std::string head = part("IHDR", std::string(13, '\1'));
    const std::string other = part("tEXt", std::string("Software\0me", 11));
    const std::string end = part("IDAT", "Thumb::URI") + part("IEND", "");
    for (const char* kind : {"tEXt", "zTXt", "iTXt"}) {
        const std::string says = std::string("Thumb::URI\0", 11) + "file:///home/someone/a.FCStd";
        const std::string png = sign + head + part(kind, says) + other + end;
        const std::string is = sign + head + part("fcSp", std::string(says.size(), '\0')) + other + end;
        EXPECT_EQ(xmlWithoutFolders(png, true), is) << kind;
        EXPECT_EQ(xmlWithoutFolders(is, true), is) << kind;
        // Cut short, or a length that is none: no part to look into
        const std::string cut = png.substr(0, sign.size() + head.size() + 20);
        EXPECT_EQ(xmlWithoutFolders(cut, true), cut) << kind;
    }
    const std::string wrong = sign + "\xff\xff\xff\xff" "tEXtThumb::URI";
    EXPECT_EQ(xmlWithoutFolders(wrong, true), wrong);
}

TEST(NamesOnly, aLinkSaysItsFilesPlaceFromTheDocument)
{
    // Register 1023: one made before the document had a file holds a full path
    QTemporaryDir made;
    ASSERT_TRUE(made.isValid());
    const std::string dir = QDir::fromNativeSeparators(made.path()).toUtf8().constData();
    const std::string own = dir + "/a & b/Asm.FCStd";
    const auto link = [](const std::string& path, const std::string& more) {
        return "<XLink file=\"" + path + "\" stamp=\"\" name=\"Obj" + more + "\"/>\n";
    };
    const std::string near = dir + "/a &amp; b/Near.FCStd";
    const std::string below = dir + "/a &amp; b/it&apos;s/Below.FCStd";
    const std::string outside = dir + "/c/Outside.FCStd";
    const std::string xml = "<XLinks count=\"4\">\n" + link(near, "") + link(below, "")
        + link(outside, "") + link(near, "\" resolve=\"Absolute") + "</XLinks>\n";
    // Beside the folder as in it: the way the document writes (PropertyXLink)
    const std::string is = "<XLinks count=\"4\">\n" + link("Near.FCStd", "")
        + link("it&apos;s/Below.FCStd", "") + link("../c/Outside.FCStd", "")
        + link(near, "\" resolve=\"Absolute") + "</XLinks>\n";
    EXPECT_TRUE(App::hasFullLink(xml));
    EXPECT_FALSE(App::hasFullLink(link("Near.FCStd", "")));
    EXPECT_EQ(xmlWithoutFolders(xml, false, own), is);
    EXPECT_EQ(xmlWithoutFolders(is, false, own), is);
    // A document with no file has no place to say it from
    EXPECT_EQ(xmlWithoutFolders(xml), xml);
    EXPECT_EQ(xmlWithoutFolders(xml, true), xml);
    // As long as it was, and read as one written now
    const std::string same = xmlWithoutFolders(xml, true, own);
    EXPECT_EQ(same.size(), xml.size());
    EXPECT_EQ(same.find("</XLinks>"), xml.find("</XLinks>"));
    EXPECT_EQ(xmlWithoutFolders(same, true, own), same);
    EXPECT_EQ(xmlWithoutFolders(same, false, own), is);
    EXPECT_EQ(xmlWithoutFolders(same), is);
    // Another element's file is a member of the document
    const std::string part = "<Part file=\"/x/y.brp\"/>";
    EXPECT_EQ(xmlWithoutFolders(part, false, own), part);
    // A way longer than the path: a stored value has no room for it and keeps
    // the path; read, it is the way
    std::string deep = dir, way;
    for (size_t i = 0; i < dir.size(); ++i) {
        deep += "/d";
        way += "../";
    }
    const std::string top = link(dir + "/Top.FCStd", "");
    EXPECT_EQ(xmlWithoutFolders(top, true, deep + "/Asm.FCStd"), top);
    EXPECT_TRUE(App::hasFullLink(xmlWithoutFolders(top, true, deep + "/Asm.FCStd")));
    EXPECT_EQ(xmlWithoutFolders(top, false, deep + "/Asm.FCStd"), link(way + "Top.FCStd", ""));
    // In the link's own mode
    const std::string relative = link(outside, "\" resolve=\"Relative");
    EXPECT_EQ(xmlWithoutFolders(relative, false, own),
              link("../c/Outside.FCStd", "\" resolve=\"Relative"));
}
