// SPDX-License-Identifier: LGPL-2.1-or-later

// The generated parameter classes read from several threads at once
// (docs/ParamThreads.md): a pool thread reads a cached value while the
// main thread changes the setting. No reader may see a value nobody
// wrote -- a string torn in the middle of an assignment above all -- and
// a class is made on the main thread when its side opens, never first by
// a pool thread.

#include "gtest/gtest.h"

#include <atomic>
#include <string>
#include <thread>
#include <vector>

#include <App/Application.h>
#include <App/DocumentParams.h>
#include <App/ParamRegistry.h>
#include <App/WorkerParams.h>
#include <Base/Parameter.h>
#include <src/App/InitApplication.h>

namespace
{

class ParamThreadsTest: public ::testing::Test
{
protected:
    void SetUp() override
    {
        tests::initApplication();
    }
};

int made = 0;
void countMade()
{
    ++made;
}

}  // namespace

TEST_F(ParamThreadsTest, readersSeeOnlyWrittenValues)
{
    using App::DocumentParams;
    const std::string oldAuthor = DocumentParams::getprefAuthor();
    const long oldLicense = DocumentParams::getprefLicenseType();
    const std::string a(64, 'a');
    const std::string b(64, 'b');
    DocumentParams::setprefAuthor(a);
    DocumentParams::setprefLicenseType(1);

    std::atomic<bool> stop {false};
    std::atomic<long> bad {0};
    std::atomic<long> reads {0};
    std::vector<std::thread> readers;
    for (int i = 0; i < 4; ++i) {
        readers.emplace_back([&] {
            while (!stop.load()) {
                const std::string author = DocumentParams::getprefAuthor();
                const long license = DocumentParams::getprefLicenseType();
                if (author != a && author != b) {
                    ++bad;
                }
                if (license != 1 && license != 2) {
                    ++bad;
                }
                ++reads;
            }
        });
    }
    // The writer goes both ways a setting changes: through the class, and
    // through the parameter group, whose observer brings the cache up to date
    auto handle = DocumentParams::getHandle();
    for (int i = 0; i < 20000; ++i) {
        if (i % 2) {
            DocumentParams::setprefAuthor(i % 4 == 1 ? a : b);
            DocumentParams::setprefLicenseType(i % 4 == 1 ? 1 : 2);
        }
        else {
            handle->SetASCII("prefAuthor", i % 4 == 0 ? b.c_str() : a.c_str());
            handle->SetInt("prefLicenseType", i % 4 == 0 ? 2 : 1);
        }
    }
    stop = true;
    for (auto& t : readers) {
        t.join();
    }
    DocumentParams::setprefAuthor(oldAuthor);
    DocumentParams::setprefLicenseType(oldLicense);
    EXPECT_GT(reads.load(), 0);
    EXPECT_EQ(bad.load(), 0) << "of " << reads.load() << " reads";
}

TEST_F(ParamThreadsTest, aClassIsMadeWhenItsSideOpens)
{
    // The App side opened with the application: a class registered now is
    // made at once, on this thread
    made = 0;
    App::ParamRegistry::Registrar appSide({}, &countMade, false);
    EXPECT_EQ(made, 1);
    // The Gui side opens with the GUI, which a test of App never starts: a
    // Gui class waits, and is made when the side opens
    made = 0;
    App::ParamRegistry::Registrar guiSide({}, &countMade, true);
    EXPECT_EQ(made, 0);
    App::ParamRegistry::openSide(true);
    EXPECT_EQ(made, 1);
}

// docs/ParamThreads.md sec 5: the user parameter's signal comes before the
// class's cache is updated, the class's own signal after it. Code that
// follows a change listens to the second.
TEST_F(ParamThreadsTest, aClassSignalComesAfterItsValue)
{
    using App::WorkerParams;
    const bool old = WorkerParams::getEnabled();
    bool inRaw = old;
    bool inClass = old;
    fastsignals::scoped_connection raw =
        App::GetApplication().GetUserParameter().signalParamChanged.connect(
            [&](ParameterGrp* grp, ParameterGrp::ParamType, const char* name, const char*) {
                if (grp == WorkerParams::getHandle() && name
                    && std::string(name) == "Enabled") {
                    inRaw = WorkerParams::getEnabled();
                }
            });
    fastsignals::scoped_connection own =
        WorkerParams::signalParamChanged().connect([&](const char* name) {
            if (name && std::string(name) == "Enabled") {
                inClass = WorkerParams::getEnabled();
            }
        });
    WorkerParams::getHandle()->SetBool("Enabled", !old);
    EXPECT_EQ(inClass, !old) << "the class's signal sees the new value";
    EXPECT_EQ(inRaw, old) << "the user parameter's signal comes first (the hazard)";
    WorkerParams::setEnabled(old);
    EXPECT_EQ(WorkerParams::getEnabled(), old);
}
