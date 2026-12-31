// SPDX-License-Identifier: LGPL-2.1-or-later

#include <gtest/gtest.h>

#include <fstream>
#include <iterator>
#include <string>
#include <utility>
#include <vector>

#include <App/Application.h>
#include <App/Document.h>
#include <App/DocumentObject.h>
#include <App/FileBlobManager.h>
#include <App/PropertyStandard.h>
#include <App/StringHasher.h>
#include <App/UnreadPiece.h>
#include <Base/Exception.h>
#include <Base/FileInfo.h>
#include <Base/Reader.h>
#include <Base/Writer.h>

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

namespace App
{

/// A value of all a piece of XML can name: files of its own, a content of the
/// document's store, a string of its table. Not to be read when told so
class TestPieceValue: public App::Property, public App::BlobReferrerProperty
{
    TYPESYSTEM_HEADER_WITH_OVERRIDE();

public:
    static std::string refuses;  ///< the object whose value is not to be read

    std::vector<std::string> texts;
    FileBlobHandle blob;
    StringIDRef string;

    void beforeSave(Base::Writer& writer) const override
    {
        Property::beforeSave(writer);
        string.mark();
    }
    void Save(Base::Writer& writer) const override
    {
        std::vector<std::string> names;
        for (std::size_t i = 0; i < texts.size(); ++i) {
            names.push_back(writer.addFile("Piece.txt", this));
        }
        writer.Stream() << writer.ind() << "<Piece count=\"" << texts.size() << "\" hash=\""
                        << (blob ? blob->hash() : std::string()) << "\" string=\""
                        << string.toString() << "\">\n";
        for (const auto& name : names) {
            writer.Stream() << writer.ind() << "<One file=\"" << name << "\"/>\n";
        }
        writer.Stream() << writer.ind() << "</Piece>\n";
        _next = 0;
    }
    void Restore(Base::XMLReader& reader) override
    {
        reader.readElement("Piece");
        auto owner = static_cast<DocumentObject*>(getContainer());
        const auto count = reader.getAttributeAsInteger("count");
        const std::string hash = reader.getAttribute("hash");
        string = owner->getDocument()->getHasher()->getID(
            StringID::fromString(reader.getAttribute("string")));
        texts.clear();
        for (long i = 0; i < count; ++i) {
            reader.readElement("One");
            reader.addFile(reader.getAttribute("file"), this);
            if (refuses == owner->getNameInDocument()) {
                THROWM(Base::RuntimeError, "not to be read")
            }
        }
        reader.readEndElement("Piece");
        owner->getDocument()->getFileBlobManager().addPendingReferrer(hash, this);
    }
    void SaveDocFile(Base::Writer& writer) const override
    {
        writer.Stream() << texts.at(_next++);
    }
    void RestoreDocFile(Base::Reader& reader) override
    {
        texts.emplace_back(std::istreambuf_iterator<char>(reader),
                           std::istreambuf_iterator<char>());
    }
    /// As every type that has a file of its own: empty, and marked
    void docFileNotThere(const Base::LostDocFile& file) override
    {
        texts.clear();
        blob.reset();
        string = StringIDRef();
        setLostDocFile(file);
    }
    void assignRestoredBlob(const FileBlobHandle& given) override
    {
        blob = given;
    }
    void collectBlobs(FileBlobManager& manager, const DocumentObject* object) const override
    {
        manager.noteReferenced(blob, FileBlobManager::referrerOf(this, object));
    }
    void setValue()
    {}
    bool isSame(const Property& from) const override
    {
        auto other = dynamic_cast<const TestPieceValue*>(&from);
        return other && other->texts == texts && other->blob == blob
            && other->string.value() == string.value();
    }
    void set(std::vector<std::string> now, FileBlobHandle content, StringIDRef id)
    {
        aboutToSetValue();
        texts = std::move(now);
        blob = std::move(content);
        string = std::move(id);
        hasSetValue();
    }
    Property* Copy() const override
    {
        auto copy = new TestPieceValue;
        copy->texts = texts;
        copy->blob = blob;
        copy->string = string;
        return copy;
    }
    void Paste(const Property& from) override
    {
        const auto& other = static_cast<const TestPieceValue&>(from);
        set(other.texts, other.blob, other.string);
    }
    unsigned int getMemSize() const override
    {
        return sizeof(*this);
    }

private:
    mutable std::size_t _next {0};
};
std::string TestPieceValue::refuses;

class TestPieceObject: public App::DocumentObject
{
    PROPERTY_HEADER_WITH_OVERRIDE(TestPieceObject);

public:
    TestPieceObject()
    {
        ADD_PROPERTY_TYPE(Number, (0), "Test", App::Prop_None, "a number");
        ADD_PROPERTY(Value, ());
    }
    App::PropertyInteger Number;
    TestPieceValue Value;

    const char* getViewProviderName() const override
    {
        return "";
    }
};

}  // namespace App

TYPESYSTEM_SOURCE(App::TestPieceValue, App::Property)
PROPERTY_SOURCE(App::TestPieceObject, App::DocumentObject)

namespace
{
using App::TestPieceObject;
using App::TestPieceValue;

class UnreadPieceFiles: public ::testing::TestWithParam<const char*>
{
protected:
    static void SetUpTestSuite()
    {
        tests::initApplication();
        TestPieceValue::init();
        TestPieceObject::init();
    }
    void SetUp() override
    {
        _dir = App::Application::getTempFileName("unread-piece-files");
        Base::FileInfo(_dir).createDirectory();
        const std::string path = place("made");
        auto doc = App::GetApplication().newDocument("Plan", "Plan");
        for (const char* name : {"First", "Second"}) {
            auto obj = static_cast<TestPieceObject*>(doc->addObject("App::TestPieceObject", name));
            obj->Value.set({name + std::string("'s text")},
                           doc->getFileBlobManager().adoptBytes(name + std::string("'s content")),
                           doc->getHasher()->getID((name + std::string("'s string")).c_str()));
        }
        doc->saveAs(path.c_str());
        App::GetApplication().closeDocument(doc->getName());
        _path = path;
    }
    void TearDown() override
    {
        TestPieceValue::refuses.clear();
        App::GetApplication().closeAllDocuments();
        Base::FileInfo(_dir).deleteDirectoryRecursive();
    }
    /// A file, or a folder that is there
    std::string place(const char* name) const
    {
        const std::string path = _dir + "/" + name + GetParam();
        if (!*GetParam()) {
            Base::FileInfo(path).createDirectory();
        }
        return path;
    }
    static TestPieceObject* object(App::Document* doc, const char* name)
    {
        return dynamic_cast<TestPieceObject*>(doc->getObject(name));
    }
    /// All that `name` had when it was made is read from the document at `path`
    static void expectWhole(const std::string& path, const std::string& name)
    {
        TestPieceValue::refuses.clear();
        auto doc = App::GetApplication().openDocument(path.c_str());
        auto obj = object(doc, name.c_str());
        ASSERT_NE(obj, nullptr);
        EXPECT_EQ(obj->Value.lostDocFile(), nullptr);
        ASSERT_EQ(obj->Value.texts.size(), 1U);
        EXPECT_EQ(obj->Value.texts[0], name + "'s text");
        std::string content;
        ASSERT_NE(obj->Value.blob, nullptr);
        EXPECT_TRUE(obj->Value.blob->read(content));
        EXPECT_EQ(content, name + "'s content");
        ASSERT_TRUE(obj->Value.string);
        EXPECT_EQ(obj->Value.string.dataToText(), name + "'s string");
        App::GetApplication().closeDocument(doc->getName());
    }
    App::Document* openRefused(const char* name)
    {
        TestPieceValue::refuses = name;
        return App::GetApplication().openDocument(_path.c_str());
    }

    std::string _dir;
    std::string _path;
};
}  // namespace

TEST_P(UnreadPieceFiles, areWrittenWithIt)
{
    auto doc = openRefused("Second");
    auto obj = object(doc, "Second");
    ASSERT_NE(obj, nullptr);
    ASSERT_NE(obj->Value.lostDocFile(), nullptr);
    EXPECT_NE(obj->Value.lostDocFile()->xml, nullptr);
    EXPECT_TRUE(obj->Value.texts.empty()) << "what it asked for is not read into it";
    // Its object changed, so that a folder writes it anew
    obj->Number.setValue(1);
    doc->save();
    App::GetApplication().closeDocument(doc->getName());
    expectWhole(_path, "Second");
    expectWhole(_path, "First");
}

TEST_P(UnreadPieceFiles, noneIsMadeForOneThatIsGone)
{
    if (*GetParam()) {
        GTEST_SKIP() << "an archive is asked for its entries by their names";
    }
    auto doc = App::GetApplication().openDocument(_path.c_str());
    object(doc, "Second")->Value.set({"the first", "the other"}, {}, {});
    doc->save();
    App::GetApplication().closeDocument(doc->getName());
    std::string gone;
    for (const auto& each : Base::FileInfo(_path).getDirectoryContent()) {
        if (each.isDir()) {
            continue;
        }
        Base::ifstream file(each, std::ios::in | std::ios::binary);
        const std::string text((std::istreambuf_iterator<char>(file)),
                               std::istreambuf_iterator<char>());
        file.close();
        if (text == "the other") {
            gone = each.fileName();
            Base::FileInfo(each.filePath()).deleteFile();
        }
    }
    ASSERT_FALSE(gone.empty());
    // Not asked for, as its reading ends at the first
    doc = openRefused("Second");
    ASSERT_NE(object(doc, "Second")->Value.unreadPiece(), nullptr);
    const std::string other = place("other");
    doc->saveCopy(other.c_str());
    EXPECT_FALSE(Base::FileInfo(other + "/" + gone).exists()) << gone;
}

TEST_P(UnreadPieceFiles, underAnotherNameWhereItsIsTaken)
{
    auto doc = openRefused("Second");
    // One more file of the usual name, written before those of the other
    object(doc, "First")->Value.set({"one", "two"}, {}, {});
    const std::string other = place("other");
    doc->saveCopy(other.c_str());
    App::GetApplication().closeDocument(doc->getName());
    expectWhole(other, "Second");
}

TEST_P(UnreadPieceFiles, areThereAfterAnUndo)
{
    auto doc = openRefused("Second");
    doc->setUndoMode(1);
    auto obj = object(doc, "Second");
    doc->openTransaction("Set");
    obj->Value.set({"another"}, {}, {});
    doc->commitTransaction();
    EXPECT_EQ(obj->Value.lostDocFile(), nullptr);
    doc->undo();
    EXPECT_NE(obj->Value.lostDocFile(), nullptr);
    doc->save();
    App::GetApplication().closeDocument(doc->getName());
    expectWhole(_path, "Second");
}

INSTANTIATE_TEST_SUITE_P(Forms, UnreadPieceFiles, ::testing::Values(".TStd", ""),
                         [](const auto& info) {
                             return std::string(*info.param ? "File" : "Folder");
                         });
