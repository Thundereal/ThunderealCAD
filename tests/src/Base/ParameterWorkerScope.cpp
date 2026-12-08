// SPDX-License-Identifier: LGPL-2.1-or-later

// ParameterWorkerScope::Paused (Base/Parameter.h, docs/WorkerProcess.md sec 102): where a scope's
// thread runs the event loop -- the progress bar pumping inside a making run
// inline on the GUI thread -- what the loop runs is not the scope's. A read
// there is not charged to it, and the scope is back when the pause ends, by
// a throw as well. Seen through ParameterWorkerScope::seen(), which records
// each read under a scope as "group/key (who)".

#include "gtest/gtest.h"

#include "Base/Parameter.h"

#include <algorithm>
#include <stdexcept>
#include <string>
#include <vector>

namespace
{

class ParameterWorkerScopePaused: public ::testing::Test
{
protected:
    void SetUp() override
    {
        mgr = ParameterManager::Create();
        mgr->CreateDocument();
        group = mgr->GetGroup("BaseApp/Preferences/WorkerScopeTest");
        ParameterWorkerScope::clearSeen();
    }
    void TearDown() override
    {
        ParameterWorkerScope::clearSeen();
    }

    /// Reads `key`; what seen() says of it: the scope it was charged to, or ""
    std::string read(const char* key)
    {
        group->GetInt(key, 0);
        const std::string prefix = group->GetPath() + "/" + key + " (";
        for (auto& s : ParameterWorkerScope::seen()) {
            if (s.rfind(prefix, 0) == 0) {
                return s.substr(prefix.size(), s.size() - prefix.size() - 1);
            }
        }
        return {};
    }

    Base::Reference<ParameterManager> mgr;
    Base::Reference<ParameterGrp> group;
};

}  // namespace

TEST_F(ParameterWorkerScopePaused, aReadWhilePausedIsNoScopes)
{
    ParameterWorkerScope scope("Outer");
    {
        ParameterWorkerScope::Paused paused;
        EXPECT_EQ(read("WhilePaused"), "");
    }
    EXPECT_EQ(read("AfterPause"), "Outer");
}

TEST_F(ParameterWorkerScopePaused, aPauseInsideNestedScopesRestoresTheInnerOne)
{
    ParameterWorkerScope outer("Outer");
    {
        ParameterWorkerScope inner("Inner");
        {
            ParameterWorkerScope::Paused paused;
            EXPECT_EQ(read("Paused"), "");
            // a scope opened by what the pause runs is its own, and goes
            {
                ParameterWorkerScope pumped("Pumped");
                EXPECT_EQ(read("InPumped"), "Pumped");
            }
            EXPECT_EQ(read("PausedAgain"), "");
        }
        EXPECT_EQ(read("Inner"), "Inner");
    }
    EXPECT_EQ(read("Outer"), "Outer");
}

TEST_F(ParameterWorkerScopePaused, aThrowInsideThePauseRestoresTheScope)
{
    ParameterWorkerScope scope("Outer");
    try {
        ParameterWorkerScope::Paused paused;
        throw std::runtime_error("a handler's throw");
    }
    catch (const std::runtime_error&) {
    }
    EXPECT_EQ(read("AfterThrow"), "Outer");
}

TEST_F(ParameterWorkerScopePaused, aPauseWithNoScopeLeavesNone)
{
    {
        ParameterWorkerScope::Paused paused;
        EXPECT_EQ(read("NoScope"), "");
    }
    EXPECT_EQ(read("StillNone"), "");
}
