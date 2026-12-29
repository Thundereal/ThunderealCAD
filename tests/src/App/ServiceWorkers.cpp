// SPDX-License-Identifier: LGPL-2.1-or-later

// A call to a helper process is answered whatever its helper's thread was
// told in the meantime (docs/WorkerProcess.md sec 131): one thread is woken
// for one call, so one that is told to stop, or ends its idle helper, must
// not take the call with it. A call left alone would hang here, and the
// test's time limit ends it.

#include "gtest/gtest.h"

#include <atomic>
#include <chrono>
#include <string>
#include <thread>
#include <vector>

#include <App/Application.h>
#include <App/ServiceWorkers.h>
#include <App/WorkerParams.h>
#include <src/App/InitApplication.h>

namespace
{

class ServiceWorkersTest: public ::testing::Test
{
protected:
    void SetUp() override
    {
        tests::initApplication();
        // The console program beside this one: no home path leads to it here
        old = App::WorkerParams::getCommand();
        App::WorkerParams::setCommand(FC_TEST_CONSOLE_PROGRAM);
    }
    void TearDown() override
    {
        App::ServiceWorkers::stop();
        App::WorkerParams::setCommand(old);
    }

private:
    std::string old;
};

}  // namespace

TEST_F(ServiceWorkersTest, aCallIsAnsweredWhenTheHelpersAreStopped)
{
    // No helper knows the kind: each says so, which is an answer too. The
    // first on this thread, which makes the Qt application
    const auto ask = [] {
        return App::ServiceWorkers::call("no such kind", "", "x", 20.0);
    };
    EXPECT_FALSE(ask().ok);

    std::atomic<int> answered {0};
    std::atomic<int> silent {0};
    for (int round = 0; round < 6; ++round) {
        std::vector<std::thread> callers;
        for (int i = 0; i < 6; ++i) {
            callers.emplace_back([&] {
                for (int k = 0; k < 4; ++k) {
                    const auto reply = ask();
                    ++answered;
                    silent += reply.ok || reply.error.empty() ? 1 : 0;
                }
            });
        }
        // Sooner and later after the calls begin: in a helper's start, in a
        // call, between two
        std::this_thread::sleep_for(std::chrono::milliseconds(10 << round));
        App::ServiceWorkers::stop();
        for (auto& c : callers) {
            c.join();
        }
    }
    EXPECT_EQ(answered.load(), 6 * 6 * 4);
    EXPECT_EQ(silent.load(), 0);
    const auto last = ask();
    EXPECT_FALSE(last.stopped) << "a call after a stop starts the helpers again";
    EXPECT_NE(last.error.find("no such kind"), std::string::npos)
        << "answered by a helper, not for want of one: " << last.error;
    EXPECT_GT(App::ServiceWorkers::info().spawned, 6);
}
