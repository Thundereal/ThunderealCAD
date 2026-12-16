// SPDX-License-Identifier: LGPL-2.1-or-later

// A group's child index (84f697dfeb) survives no Clear() it did not see
// through (558). Clear() clears the subgroups before it releases its own
// children, and an observer told of a subgroup's clearing may read the
// group: the renderer type's observer reads View/RenderCache when an Import
// clears View/Render. An index built by that read held the children about
// to be released, and every later write of those names -- the import's own
// copy -- went into a freed node: the value read back, the group empty.
// Scratch files and groups of the test's own only.

#include "gtest/gtest.h"

#include "Base/Parameter.h"
#include <src/TempDirectory.h>

#include <algorithm>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <string>
#include <utility>
#include <vector>

namespace fs = std::filesystem;

namespace
{

constexpr const char* groupPath = "BaseApp/Tests/ClearIndex";

void writeAll(const fs::path& path, const std::string& text)
{
    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    out << text;
}

std::string readAll(const fs::path& path)
{
    std::ifstream in(path, std::ios::binary);
    return {std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>()};
}

// Reads the parent group whenever the subgroup it watches changes, as the
// renderer type's observer reads View's render cache
class ReadsParent: public ParameterGrp::ObserverType
{
public:
    explicit ReadsParent(ParameterGrp::handle parent)
        : parent(std::move(parent))
    {}
    void OnChange(Base::Subject<const char*>& /*caller*/, const char* reason) override
    {
        if (reason && *reason) {
            reads.push_back(parent->GetInt("Kept", -1));
        }
    }
    ParameterGrp::handle parent;
    std::vector<long> reads;
};

// The group as it is in the document, not as an index says
bool hasInt(const ParameterGrp::handle& grp, const char* name, long value)
{
    auto ints = grp->GetIntMap();
    return std::find(ints.begin(), ints.end(), std::make_pair(std::string(name), value))
        != ints.end();
}

const char* groupFile = R"(<?xml version="1.0" encoding="UTF-8" standalone="no" ?>
<FCParameters>
  <FCParamGroup Name="Root">
    <FCInt Name="Kept" Value="10"/>
    <FCInt Name="Added" Value="3"/>
  </FCParamGroup>
</FCParameters>
)";

/// The group with a key the file has too, and a subgroup whose observer
/// reads the group when it is cleared
struct Groups
{
    Base::Reference<ParameterManager> mgr;
    ParameterGrp::handle grp;
    ParameterGrp::handle sub;
};

Groups makeGroup()
{
    Groups s;
    s.mgr = ParameterManager::Create();
    s.mgr->CreateDocument();
    s.grp = s.mgr->GetGroup(groupPath);
    s.grp->SetInt("Kept", 1);
    s.grp->SetInt("Other", 2);
    s.sub = s.grp->GetGroup("Render");
    s.sub->SetASCII("Type", "Legacy");
    return s;
}

}  // namespace

TEST(ParameterClearIndex, anImportKeepsTheKeysAnObserverReadDuringTheClear)
{
    tests::TempDirectory dir {"clearindex"};
    const fs::path file = dir.path() / "group.cfg";
    writeAll(file, groupFile);

    Groups s = makeGroup();
    ReadsParent observer(s.grp);
    s.sub->Attach(&observer);

    s.grp->importFrom(file.string().c_str());
    s.sub->Detach(&observer);

    // the observer did read the group while it cleared
    ASSERT_FALSE(observer.reads.empty());
    EXPECT_EQ(s.grp->GetInt("Kept", -1), 10);
    EXPECT_EQ(s.grp->GetInt("Added", -1), 3);
    EXPECT_EQ(s.grp->GetInt("Other", -1), -1);
    EXPECT_TRUE(hasInt(s.grp, "Kept", 10));
    EXPECT_TRUE(hasInt(s.grp, "Added", 3));

    const fs::path exported = dir.path() / "export.cfg";
    s.grp->exportTo(exported.string().c_str());
    const std::string text = readAll(exported);
    EXPECT_NE(text.find(R"(<FCInt Name="Kept" Value="10"/>)"), std::string::npos) << text;
    EXPECT_NE(text.find(R"(<FCInt Name="Added" Value="3"/>)"), std::string::npos) << text;
}

TEST(ParameterClearIndex, aMergeThenAnImportKeepsEveryKey)
{
    tests::TempDirectory dir {"clearindex"};
    const fs::path file = dir.path() / "group.cfg";
    writeAll(file, groupFile);

    Groups s = makeGroup();
    ReadsParent observer(s.grp);
    s.sub->Attach(&observer);

    s.grp->insert(file.string().c_str());
    s.grp->SetInt("Kept", 4);
    s.grp->importFrom(file.string().c_str());
    s.sub->Detach(&observer);

    EXPECT_EQ(s.grp->GetInt("Kept", -1), 10);
    EXPECT_TRUE(hasInt(s.grp, "Kept", 10));
    EXPECT_TRUE(hasInt(s.grp, "Added", 3));
    EXPECT_EQ(s.grp->GetIntMap().size(), 2u);
}

TEST(ParameterClearIndex, aClearThenSetsOfTheSameNamesLand)
{
    Groups s = makeGroup();
    ReadsParent observer(s.grp);
    s.sub->Attach(&observer);

    s.grp->Clear(true);
    s.sub->Detach(&observer);
    ASSERT_FALSE(observer.reads.empty());

    // nothing left, as the document has it and as a read has it
    EXPECT_TRUE(s.grp->GetIntMap().empty());
    EXPECT_EQ(s.grp->GetInt("Kept", -1), -1);

    s.grp->SetInt("Kept", 7);
    EXPECT_EQ(s.grp->GetInt("Kept", -1), 7);
    EXPECT_TRUE(hasInt(s.grp, "Kept", 7));
}

// A live manager restored from a file (the preference pack's revert when its
// post.FCMacro fails) through importFrom(): the group handles taken before
// it -- every *Params class holds some -- still read and write the document
// that is saved, and their observers hear of the restored values. A
// LoadDocument() of the live manager in place left them all on the
// document it replaced.
TEST(ParameterClearIndex, aLiveManagerRestoredFromAFileKeepsItsHandles)
{
    tests::TempDirectory dir {"clearindex"};
    const fs::path backup = dir.path() / "backup.cfg";
    const fs::path after = dir.path() / "after.cfg";

    auto mgr = ParameterManager::Create();
    mgr->CreateDocument();
    ParameterGrp::handle grp = mgr->GetGroup(groupPath);
    grp->SetInt("Kept", 1);
    mgr->SaveDocument(backup.string().c_str());

    struct Heard: public ParameterGrp::ObserverType
    {
        void OnChange(Base::Subject<const char*>& /*caller*/, const char* reason) override
        {
            if (reason && std::string(reason) == "Kept") {
                ++count;
            }
        }
        int count = 0;
    } heard;
    grp->Attach(&heard);

    grp->SetInt("Kept", 2);
    heard.count = 0;
    mgr->importFrom(backup.string().c_str());
    EXPECT_GT(heard.count, 0);
    EXPECT_EQ(grp->GetInt("Kept", -1), 1);

    grp->SetInt("Kept", 3);
    grp->Detach(&heard);
    mgr->SaveDocument(after.string().c_str());
    EXPECT_NE(readAll(after).find(R"(<FCInt Name="Kept" Value="3"/>)"), std::string::npos)
        << readAll(after);
}
