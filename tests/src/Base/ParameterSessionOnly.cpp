// SPDX-License-Identifier: LGPL-2.1-or-later

// A session-only parameter (Base/ParameterSessionOnly.h) is set and read
// through its group as any other, and never reaches a file: a file holding
// one loads without it, every save leaves it out, and a registration made
// after a file was loaded takes it out of the live managers. Its neighbours,
// and a parameter of the same name in another group, are kept. Scratch
// files and groups of the test's own only.

#include "gtest/gtest.h"

#include "Base/Parameter.h"
#include "Base/ParameterSessionOnly.h"
#include <src/TempDirectory.h>

#include <filesystem>
#include <fstream>
#include <iterator>
#include <string>

namespace fs = std::filesystem;

namespace
{

constexpr const char* group = "BaseApp/Tests/SessionOnly";
constexpr const char* otherGroup = "BaseApp/Tests/SessionOnlyNeighbour";

std::string readAll(const fs::path& path)
{
    std::ifstream in(path, std::ios::binary);
    return {std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>()};
}

void writeAll(const fs::path& path, const std::string& text)
{
    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    out << text;
}

// A file as an older version wrote it: the session-only value stored, next
// to a kept one, and the same name in another group
std::string olderFile(const char* name)
{
    return std::string(R"(<?xml version="1.0" encoding="UTF-8" standalone="no" ?>
<FCParameters>
  <FCParamGroup Name="Root">
    <FCParamGroup Name="BaseApp">
      <FCParamGroup Name="Tests">
        <FCParamGroup Name="SessionOnly">
          <FCInt Name=")") + name + R"(" Value="0"/>
          <FCInt Name="Kept" Value="7"/>
        </FCParamGroup>
        <FCParamGroup Name="SessionOnlyNeighbour">
          <FCInt Name=")" + name + R"(" Value="5"/>
        </FCParamGroup>
      </FCParamGroup>
    </FCParamGroup>
  </FCParamGroup>
</FCParameters>
)";
}

}  // namespace

TEST(ParameterSessionOnly, aStoredValueIsDroppedWhenTheFileLoads)
{
    Base::registerSessionOnlyParameter(std::string("User parameter:").append(group).c_str(),
                                       "FCInt",
                                       "Dropped");
    ASSERT_TRUE(Base::isSessionOnlyParameter(group, "FCInt", "Dropped"));

    tests::TempDirectory dir {"sessiononly"};
    const fs::path file = dir.path() / "user.cfg";
    writeAll(file, olderFile("Dropped"));

    auto mgr = ParameterManager::Create();
    ASSERT_EQ(mgr->LoadDocument(file.string().c_str()), 1);
    // the sentinel default: the value is not there at all
    EXPECT_EQ(mgr->GetGroup(group)->GetInt("Dropped", -1), -1);
    EXPECT_EQ(mgr->GetGroup(group)->GetInt("Kept", -1), 7);
    EXPECT_EQ(mgr->GetGroup(otherGroup)->GetInt("Dropped", -1), 5);
}

TEST(ParameterSessionOnly, aSessionValueHoldsAndIsNeverSaved)
{
    Base::registerSessionOnlyParameter(group, "FCInt", "Session");

    tests::TempDirectory dir {"sessiononly"};
    const fs::path file = dir.path() / "user.cfg";
    auto mgr = ParameterManager::Create();
    mgr->CreateDocument();
    auto grp = mgr->GetGroup(group);
    grp->SetInt("Session", 0);
    grp->SetInt("Kept", 7);
    mgr->GetGroup(otherGroup)->SetInt("Session", 5);

    mgr->SaveDocument(file.string().c_str());
    // held in the session through the save
    EXPECT_EQ(grp->GetInt("Session", -1), 0);
    const std::string text = readAll(file);
    EXPECT_NE(text.find(R"(Name="Kept")"), std::string::npos) << text;
    // only the neighbour's, of the same name, in the file
    const auto first = text.find(R"(Name="Session")");
    ASSERT_NE(first, std::string::npos) << text;
    EXPECT_EQ(text.find(R"(Name="Session")", first + 1), std::string::npos) << text;
    EXPECT_NE(text.find(R"(<FCInt Name="Session" Value="5"/>)"), std::string::npos) << text;

    // and a start from that file: nothing of the session value
    auto next = ParameterManager::Create();
    ASSERT_EQ(next->LoadDocument(file.string().c_str()), 1);
    EXPECT_EQ(next->GetGroup(group)->GetInt("Session", -1), -1);
    EXPECT_EQ(next->GetGroup(group)->GetInt("Kept", -1), 7);
}

TEST(ParameterSessionOnly, aLateRegistrationTakesItOutOfLiveManagers)
{
    tests::TempDirectory dir {"sessiononly"};
    const fs::path file = dir.path() / "user.cfg";
    writeAll(file, olderFile("Late"));

    auto mgr = ParameterManager::Create();
    ASSERT_EQ(mgr->LoadDocument(file.string().c_str()), 1);
    ASSERT_EQ(mgr->GetGroup(group)->GetInt("Late", -1), 0);

    // as a module's library loaded after the user's file
    Base::registerSessionOnlyParameter(group, "FCInt", "Late");
    EXPECT_EQ(mgr->GetGroup(group)->GetInt("Late", -1), -1);
    EXPECT_EQ(mgr->GetGroup(group)->GetInt("Kept", -1), 7);
    EXPECT_EQ(mgr->GetGroup(otherGroup)->GetInt("Late", -1), 5);
}

TEST(ParameterSessionOnly, otherTypesAndAMissingGroup)
{
    Base::registerSessionOnlyParameter(group, "FCBool", "Flag");
    Base::registerSessionOnlyParameter(group, "FCText", "Words");
    // a group no file has: nothing to take, nothing made
    Base::registerSessionOnlyParameter("BaseApp/Tests/NoSuchGroup", "FCInt", "X");

    tests::TempDirectory dir {"sessiononly"};
    const fs::path file = dir.path() / "user.cfg";
    auto mgr = ParameterManager::Create();
    mgr->CreateDocument();
    auto grp = mgr->GetGroup(group);
    grp->SetBool("Flag", true);
    grp->SetASCII("Words", "kept for now");
    // the same name with another type is not the session-only one
    grp->SetInt("Flag", 3);
    mgr->SaveDocument(file.string().c_str());

    const std::string text = readAll(file);
    EXPECT_EQ(text.find("FCBool"), std::string::npos) << text;
    EXPECT_EQ(text.find("kept for now"), std::string::npos) << text;
    EXPECT_NE(text.find(R"(<FCInt Name="Flag" Value="3"/>)"), std::string::npos) << text;
    EXPECT_FALSE(mgr->HasGroup("BaseApp")
                 && mgr->GetGroup("BaseApp")->HasGroup("Tests")
                 && mgr->GetGroup("BaseApp/Tests")->HasGroup("NoSuchGroup"));
    EXPECT_TRUE(grp->GetBool("Flag", false));
    EXPECT_EQ(grp->GetASCII("Words", ""), "kept for now");
}

// Tools > Edit parameters: Import (copyTo) and Merge (insertTo) of a .cfg
// into a group, and Export of a group, whose file has the group's content at
// its root -- the path the load's and the save's own checks go by is not
// the parameter's there.
TEST(ParameterSessionOnly, aGroupsImportMergeAndExportLeaveItOut)
{
    Base::registerSessionOnlyParameter(group, "FCInt", "Grouped");

    tests::TempDirectory dir {"sessiononly"};
    const fs::path groupFile = dir.path() / "group.cfg";
    writeAll(groupFile, R"(<?xml version="1.0" encoding="UTF-8" standalone="no" ?>
<FCParameters>
  <FCParamGroup Name="Root">
    <FCInt Name="Grouped" Value="0"/>
    <FCInt Name="Kept" Value="9"/>
  </FCParamGroup>
</FCParameters>
)");

    auto mgr = ParameterManager::Create();
    mgr->CreateDocument();
    auto grp = mgr->GetGroup(group);
    grp->insert(groupFile.string().c_str());
    EXPECT_EQ(grp->GetInt("Kept", -1), 9);
    EXPECT_EQ(grp->GetInt("Grouped", -1), -1);

    grp->SetInt("Kept", 1);
    grp->importFrom(groupFile.string().c_str());
    EXPECT_EQ(grp->GetInt("Kept", -1), 9);
    EXPECT_EQ(grp->GetInt("Grouped", -1), -1);

    // the same file into another group: there it is an ordinary parameter
    auto other = mgr->GetGroup(otherGroup);
    other->insert(groupFile.string().c_str());
    EXPECT_EQ(other->GetInt("Grouped", -1), 0);

    grp->SetInt("Grouped", 0);
    const fs::path exported = dir.path() / "export.cfg";
    grp->exportTo(exported.string().c_str());
    const std::string text = readAll(exported);
    EXPECT_NE(text.find(R"(Name="Kept")"), std::string::npos) << text;
    EXPECT_EQ(text.find(R"(Name="Grouped")"), std::string::npos) << text;
    // still held in the session
    EXPECT_EQ(grp->GetInt("Grouped", -1), 0);

    // a parent group's export: one level of the path left in the file
    const fs::path parentExport = dir.path() / "parent.cfg";
    mgr->GetGroup("BaseApp/Tests")->exportTo(parentExport.string().c_str());
    const std::string parentText = readAll(parentExport);
    EXPECT_NE(parentText.find(R"(Name="SessionOnly")"), std::string::npos) << parentText;
    // the neighbour's only, which the insert above made an ordinary one
    const auto first = parentText.find(R"(Name="Grouped")");
    ASSERT_NE(first, std::string::npos) << parentText;
    EXPECT_EQ(parentText.find(R"(Name="Grouped")", first + 1), std::string::npos) << parentText;
    EXPECT_LT(parentText.find(R"(Name="SessionOnlyNeighbour")"), first) << parentText;
}
