// SPDX-License-Identifier: LGPL-2.1-or-later

// A document saved under another name in another folder: each link says the
// file it names from the new folder, in the link's own path mode (register 1069)

#include "gtest/gtest.h"

#include <string>
#include <vector>

#include <QDir>
#include <QFile>
#include <QString>
#include <QTemporaryDir>

#include "App/Application.h"
#include "App/Document.h"
#include "App/DocumentObject.h"
#include "App/PropertyLinks.h"
#include "Base/Exception.h"
#include <src/App/InitApplication.h>

class LinkWaysTest: public ::testing::Test
{
protected:
    using Mode = App::PropertyXLink::PathResolveMode;

    static void SetUpTestSuite()
    {
        tests::initApplication();
    }

    void SetUp() override
    {
        ASSERT_TRUE(_made.isValid());
        const QDir dir(QDir(_made.path()).canonicalPath());
        _dir = dir.path().toUtf8().constData();
        for (const char* folder : {"a", "c", "e/f"}) {
            ASSERT_TRUE(dir.mkpath(QString::fromUtf8(folder)));
        }
    }

    void TearDown() override
    {
        closeAll();
    }

    void closeAll()
    {
        // Opened again, a document is named by its file
        std::vector<std::string> names;
        for (const App::Document* doc : App::GetApplication().getDocuments()) {
            const std::string file = doc->getFileName();
            if (file.compare(0, _dir.size(), _dir) == 0 || file.empty()) {
                names.emplace_back(doc->getName());
            }
        }
        for (const std::string& name : names) {
            App::GetApplication().closeDocument(name.c_str());
        }
    }

    static App::PropertyXLink* linkOf(App::Document* doc)
    {
        App::DocumentObject* link = doc ? doc->getObject("L") : nullptr;
        return link ? dynamic_cast<App::PropertyXLink*>(link->getPropertyByName("LinkedObject"))
                    : nullptr;
    }

    /// A document in folder a with a link in `mode` to a file in folder c,
    /// saved, then saved as a file in e/f: the way the link has after it
    std::string savedElsewhere(Mode mode)
    {
        try {
            return saved(mode);
        }
        catch (const Base::Exception& e) {
            ADD_FAILURE() << e.what();
            return {};
        }
    }

    std::string saved(Mode mode)
    {
        closeAll();
        const std::string part = _dir + "/c/Part.FCStd";
        App::Document* target = App::GetApplication().newDocument("LinkWaysPart");
        App::DocumentObject* obj = target->addObject("App::FeaturePython", "Obj");
        target->saveAs(part.c_str());

        App::Document* doc = App::GetApplication().newDocument("LinkWaysAsm");
        doc->saveAs((_dir + "/a/Asm.FCStd").c_str());
        doc->addObject("App::Link", "L");
        App::PropertyXLink* link = linkOf(doc);
        EXPECT_NE(link, nullptr);
        if (!link) {
            return {};
        }
        link->setValue(obj);
        link->setPathResolveMode(mode);
        doc->save();
        const std::string had = link->getFilePath();

        const std::string other = _dir + "/e/f/Asm2.FCStd";
        doc->saveAs(other.c_str());
        const std::string has = link->getFilePath();
        EXPECT_EQ(link->getValue(), obj);

        // Opened from there, it finds the file
        closeAll();
        doc = App::GetApplication().openDocument(other.c_str());
        link = linkOf(doc);
        EXPECT_NE(link, nullptr);
        if (link) {
            EXPECT_NE(link->getValue(), nullptr) << "way " << has << ", was " << had;
            EXPECT_EQ(std::string(link->getFilePath()), has);
            if (link->getValue()) {
                EXPECT_EQ(QDir::cleanPath(QString::fromUtf8(
                              link->getValue()->getDocument()->getFileName())),
                          QString::fromUtf8(part.c_str()));
            }
        }
        return has;
    }

    /// The ways a link in `mode` has before and after its document, in a
    /// folder with the file it names, is saved under another name into that
    /// folder given by another spelling of it; false where there is none
    bool savedBesideBySpelling(Mode mode, std::string& had, std::string& has)
    {
        try {
            return besideBySpelling(mode, had, has);
        }
        catch (const Base::Exception& e) {
            ADD_FAILURE() << e.what();
            return true;
        }
    }

    bool besideBySpelling(Mode mode, std::string& had, std::string& has)
    {
        closeAll();
        // A link to the folder: its other spelling wherever links are (a
        // short name on Windows is the Python test's, Document.py)
        const std::string real = _dir + "/a";
        const std::string other = _dir + "/by a link";
        QFile::remove(QString::fromUtf8(other.c_str()));
        if (!QFile::link(QString::fromUtf8(real.c_str()), QString::fromUtf8(other.c_str()))
            || QDir(QString::fromUtf8(other.c_str())).canonicalPath()
                   != QString::fromUtf8(real.c_str())) {
            return false;
        }
        App::Document* target = App::GetApplication().newDocument("LinkWaysPart");
        App::DocumentObject* obj = target->addObject("App::FeaturePython", "Obj");
        target->saveAs((other + "/Part.FCStd").c_str());

        App::Document* doc = App::GetApplication().newDocument("LinkWaysAsm");
        doc->saveAs((other + "/Asm.FCStd").c_str());
        doc->addObject("App::Link", "L");
        App::PropertyXLink* link = linkOf(doc);
        EXPECT_NE(link, nullptr);
        if (!link) {
            return true;
        }
        link->setValue(obj);
        link->setPathResolveMode(mode);
        doc->save();
        had = link->getFilePath();

        const std::string beside = real + "/Asm2.FCStd";
        doc->saveAs(beside.c_str());
        has = link->getFilePath();
        EXPECT_EQ(link->getValue(), obj);

        // Opened by that spelling, it finds the file
        closeAll();
        doc = App::GetApplication().openDocument(beside.c_str());
        link = linkOf(doc);
        EXPECT_NE(link, nullptr);
        if (link) {
            EXPECT_NE(link->getValue(), nullptr) << "way " << has << ", was " << had;
            EXPECT_EQ(std::string(link->getFilePath()), has);
        }
        return true;
    }

    QTemporaryDir _made;
    std::string _dir;
};

TEST_F(LinkWaysTest, aWayFromTheFolderIsSaidFromTheNewOne)
{
    EXPECT_EQ(savedElsewhere(Mode::Dynamic), "../../c/Part.FCStd");
    EXPECT_EQ(savedElsewhere(Mode::Relative), "../../c/Part.FCStd");
    EXPECT_EQ(savedElsewhere(Mode::RelativeCanonical), "../../c/Part.FCStd");
}

TEST_F(LinkWaysTest, aFullPathStaysOne)
{
    EXPECT_EQ(savedElsewhere(Mode::Absolute), _dir + "/c/Part.FCStd");
    EXPECT_EQ(savedElsewhere(Mode::Canonical), _dir + "/c/Part.FCStd");
}

TEST_F(LinkWaysTest, savedBesideByAnotherSpellingOfTheFolderAWayStays)
{
    // The folder is the one it was: nothing of a way is made again from the
    // text of its two spellings (register 1069)
    for (Mode mode : {Mode::Dynamic, Mode::Relative}) {
        std::string had;
        std::string has;
        if (!savedBesideBySpelling(mode, had, has)) {
            GTEST_SKIP() << "no link to a folder can be made here";
        }
        EXPECT_EQ(had, "Part.FCStd");
        EXPECT_EQ(has, "Part.FCStd");
    }
    // ... nor of what a mode says by the folder's canonical name, or in full
    for (Mode mode : {Mode::RelativeCanonical, Mode::Absolute, Mode::Canonical}) {
        std::string had;
        std::string has;
        if (!savedBesideBySpelling(mode, had, has)) {
            GTEST_SKIP() << "no link to a folder can be made here";
        }
        EXPECT_FALSE(had.empty());
        EXPECT_EQ(has, had);
    }
}
