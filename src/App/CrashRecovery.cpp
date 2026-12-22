// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#ifndef _PreComp_
#include <cstdlib>
#include <string>
#endif

#include <Base/Exception.h>

#include "CrashRecovery.h"

void App::CrashRecovery::step(const char* name)
{
    const char* test = std::getenv("FC_RECOVERY_TEST");
    if (!test) {
        return;
    }
    if (std::string("kill:") + name == test) {
        std::_Exit(86);
    }
    if (std::string("fail:") + name == test) {
        THROWM(Base::RuntimeError, std::string("made to fail at '") + name + "'");
    }
}
