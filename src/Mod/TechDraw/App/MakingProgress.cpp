// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#include <Base/Sequencer.h>

#include "MakingProgress.h"

std::shared_ptr<Base::SequencerLauncher> TechDraw::makingProgress(const std::string& message)
{
    auto progress = std::make_shared<Base::SequencerLauncher>(
        message.c_str(), 0, Base::SequencerLauncher::KeepInteractive);
    progress->setOwnerCancelOnly();
    return progress;
}
