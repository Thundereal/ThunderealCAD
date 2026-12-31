// SPDX-License-Identifier: LGPL-2.1-or-later

#include <gtest/gtest.h>

#include <string>

#ifdef _WIN32
#include <Windows.h>
#else
#include <sys/stat.h>
#include <unistd.h>
#endif

#include <App/Application.h>
#include <App/Document.h>
#include <App/DocumentObject.h>
#include <App/FileBlobManager.h>
#include <App/PropertyFile.h>
#include <Base/FileInfo.h>
#include <Base/Stream.h>
#include <src/App/InitApplication.h>

namespace
{
/// Nobody else can read the file while this lives
class Held
{
public:
    explicit Held(const std::string& path)
        : _path(path)
    {
#ifdef _WIN32
        _file = CreateFileW(Base::FileInfo(path).toStdWString().c_str(), GENERIC_READ, 0, nullptr,
                            OPEN_EXISTING, 0, nullptr);
#else
        ::chmod(path.c_str(), 0);
#endif
    }
    ~Held()
    {
#ifdef _WIN32
        if (_file != INVALID_HANDLE_VALUE) {
            CloseHandle(_file);
        }
#else
        ::chmod(_path.c_str(), 0600);
#endif
    }
    bool isHeld() const
    {
        return !Base::ifstream(Base::FileInfo(_path), std::ios::in | std::ios::binary);
    }

private:
    std::string _path;
#ifdef _WIN32
    HANDLE _file {INVALID_HANDLE_VALUE};
#endif
};

// The file a crashed session had open is asked for what its store does not have. Another
// program that has it for a moment, before it is looked at or after, costs nothing for good
// (register 1622)
class OriginalHeld: public ::testing::Test
{
protected:
    static void SetUpTestSuite()
    {
        tests::initApplication();
    }
    void SetUp() override
    {
        _dir = App::Application::getTempFileName("original-held");
        Base::FileInfo(_dir).createDirectory();
        _file = _dir + "/saved.TStd";
        auto doc = App::GetApplication().newDocument("Saved", "Saved");
        for (const std::string* text : {&_one, &_two}) {
            const std::string path = _dir + "/attached.txt";
            Base::ofstream(Base::FileInfo(path), std::ios::out | std::ios::binary) << *text;
            auto obj = doc->addObject("App::FeaturePython", "Holder");
            auto prop = static_cast<App::PropertyFileIncluded*>(
                obj->addDynamicProperty("App::PropertyFileIncluded", "File"));
            prop->setValue(path.c_str());
        }
        doc->saveAs(_file.c_str());
        App::GetApplication().closeDocument(doc->getName());
        _doc = App::GetApplication().newDocument("Recovered", "Recovered");
        _doc->getFileBlobManager().setOriginal(_file);
    }
    void TearDown() override
    {
        App::GetApplication().closeAllDocuments();
        Base::FileInfo(_dir).deleteDirectoryRecursive();
    }
    /// The content the file has under the hash of `text`, empty for none
    std::string content(const std::string& text)
    {
        std::string found;
        auto blob = _doc->getFileBlobManager().fromOriginal(
            App::FileBlobManager::hashBytes(text));
        if (blob) {
            blob->read(found);
        }
        return found;
    }

    const std::string _one {std::string(5000, 'a') + "the first"};
    const std::string _two {std::string(6000, 'b') + "the second"};
    std::string _dir;
    std::string _file;
    App::Document* _doc {nullptr};
};
}  // namespace

TEST_F(OriginalHeld, atTheFirstLook)
{
    {
        Held held(_file);
        if (!held.isHeld()) {
            GTEST_SKIP() << "who runs this may read any file";
        }
        EXPECT_EQ(content(_one), "");
        EXPECT_TRUE(_doc->getFileBlobManager().isOriginalHeld());
    }
    EXPECT_EQ(content(_one), _one);
    EXPECT_FALSE(_doc->getFileBlobManager().isOriginalHeld());
}

TEST_F(OriginalHeld, onceItWasLookedAt)
{
    ASSERT_EQ(content(_one), _one);
    {
        Held held(_file);
        if (!held.isHeld()) {
            GTEST_SKIP() << "who runs this may read any file";
        }
        EXPECT_EQ(content(_two), "");
        EXPECT_TRUE(_doc->getFileBlobManager().isOriginalHeld());
        EXPECT_EQ(content(_two), "");
    }
    EXPECT_EQ(content(_two), _two);
    EXPECT_FALSE(_doc->getFileBlobManager().isOriginalHeld());
}

TEST_F(OriginalHeld, notAfterTheRecovery)
{
    {
        Held held(_file);
        content(_one);
    }
    _doc->getFileBlobManager().endRecovery();
    EXPECT_FALSE(_doc->getFileBlobManager().isOriginalHeld());
    EXPECT_EQ(content(_one), "");
}
