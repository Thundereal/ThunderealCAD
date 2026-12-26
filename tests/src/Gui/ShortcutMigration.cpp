// SPDX-License-Identifier: LGPL-2.1-or-later

// ShortcutManager::migrateStoredDefaults (Gui/ShortcutManager.h): a
// shortcut stored as an old default is moved to the new one, once per
// configuration. Std_ToggleNavigation's default went from Esc to F8
// (2026-12-09): a stored "Esc" is removed so the command takes F8; another
// stored key is the user's and kept; nothing stored stays nothing; and an
// "Esc" stored after the move is a choice, kept. Over a fresh parameter
// document, no application.

#include "gtest/gtest.h"

#include <Base/Parameter.h>
#include <Gui/ShortcutManager.h>

namespace
{

class ShortcutMigration: public ::testing::Test
{
protected:
    void SetUp() override
    {
        mgr = ParameterManager::Create();
        mgr->CreateDocument();
        shortcuts = mgr->GetGroup("BaseApp/Preferences/Shortcut");
    }

    std::string stored()
    {
        return shortcuts->GetASCII("Std_ToggleNavigation", "<none>");
    }

    bool flagged()
    {
        return shortcuts->GetGroup("Settings")->GetBool("ToggleNavigationMovedToF8", false);
    }

    Base::Reference<ParameterManager> mgr;
    ParameterGrp::handle shortcuts;
};

TEST_F(ShortcutMigration, aStoredEscIsRemovedSoTheDefaultF8Holds)
{
    shortcuts->SetASCII("Std_ToggleNavigation", "Esc");
    Gui::ShortcutManager::migrateStoredDefaults(shortcuts);
    EXPECT_EQ(stored(), "<none>");
    EXPECT_TRUE(flagged());
}

TEST_F(ShortcutMigration, anotherStoredKeyIsKept)
{
    shortcuts->SetASCII("Std_ToggleNavigation", "Ctrl+E");
    Gui::ShortcutManager::migrateStoredDefaults(shortcuts);
    EXPECT_EQ(stored(), "Ctrl+E");
    EXPECT_TRUE(flagged());
}

TEST_F(ShortcutMigration, nothingStoredStaysNothing)
{
    Gui::ShortcutManager::migrateStoredDefaults(shortcuts);
    EXPECT_EQ(stored(), "<none>");
    EXPECT_TRUE(flagged());
}

TEST_F(ShortcutMigration, anEscChosenAfterTheMoveIsKept)
{
    shortcuts->SetASCII("Std_ToggleNavigation", "Esc");
    Gui::ShortcutManager::migrateStoredDefaults(shortcuts);  // the first start
    shortcuts->SetASCII("Std_ToggleNavigation", "Esc");      // the user's choice
    Gui::ShortcutManager::migrateStoredDefaults(shortcuts);  // a later start
    EXPECT_EQ(stored(), "Esc");
}

// End edit's key is Shift+Enter, Shift+Esc is Cancel edit's (1190)
TEST_F(ShortcutMigration, aStoredShiftEscOfEndEditIsRemoved)
{
    shortcuts->SetASCII("Std_ResetEdit", "Shift+Esc");
    Gui::ShortcutManager::migrateStoredDefaults(shortcuts);
    EXPECT_EQ(shortcuts->GetASCII("Std_ResetEdit", "<none>"), "<none>");
    shortcuts->SetASCII("Std_ResetEdit", "Shift+Esc");  // the user's choice
    Gui::ShortcutManager::migrateStoredDefaults(shortcuts);
    EXPECT_EQ(shortcuts->GetASCII("Std_ResetEdit", "<none>"), "Shift+Esc");
}

TEST_F(ShortcutMigration, anotherKeyOfEndEditIsKept)
{
    shortcuts->SetASCII("Std_ResetEdit", "Ctrl+J");
    Gui::ShortcutManager::migrateStoredDefaults(shortcuts);
    EXPECT_EQ(shortcuts->GetASCII("Std_ResetEdit", "<none>"), "Ctrl+J");
}

TEST_F(ShortcutMigration, otherCommandsAreLeftAlone)
{
    shortcuts->SetASCII("Std_ViewFitAll", "Esc");
    Gui::ShortcutManager::migrateStoredDefaults(shortcuts);
    EXPECT_EQ(shortcuts->GetASCII("Std_ViewFitAll", "<none>"), "Esc");
}

}  // namespace
