// SPDX-License-Identifier: LGPL-2.1-or-later

// A document saved under another name in another folder: each link says the
// file it names from the new folder, in the link's own path mode (register 1069)

#include "gtest/gtest.h"

#include <string>
#include <vector>

#include <QDir>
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
