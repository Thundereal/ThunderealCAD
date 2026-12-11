/****************************************************************************
 *   Copyright (c) 2022 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
 *                                                                          *
 *   This file is part of the FreeCAD CAx development system.               *
 *                                                                          *
 *   This library is free software; you can redistribute it and/or          *
 *   modify it under the terms of the GNU Library General Public            *
 *   License as published by the Free Software Foundation; either           *
 *   version 2 of the License, or (at your option) any later version.       *
 *                                                                          *
 *   This library  is distributed in the hope that it will be useful,       *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of         *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the          *
 *   GNU Library General Public License for more details.                   *
 *                                                                          *
 *   You should have received a copy of the GNU Library General Public      *
 *   License along with this library; see the file COPYING.LIB. If not,     *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,          *
 *   Suite 330, Boston, MA  02111-1307, USA                                 *
 *                                                                          *
 ****************************************************************************/

#include "PreCompiled.h"

/*[[[cog
import ReportViewParams
ReportViewParams.define()
]]]*/

// Auto generated code (Tools/params_utils.py:define)
#include <atomic>
#include <mutex>
#include <shared_mutex>
#include <unordered_map>
#include <App/Application.h>
#include <App/DynamicProperty.h>
#include <App/ParamRegistry.h>
#include "ReportViewParams.h"
using namespace Gui;

// Auto generated code (Tools/params_utils.py:define)
namespace {
class ReportViewParamsP: public ParameterGrp::ObserverType {
public:
    ParameterGrp::handle handle;
    std::unordered_map<const char *,void(*)(ReportViewParamsP*),App::CStringHasher,App::CStringHasher> funcs;
    // Auto generated code (Tools/params_utils.py:define)
    fastsignals::signal<void (const char*)> signalParamChanged;
    void signalAll()
    {
        signalParamChanged("checkMessage");
        signalParamChanged("checkLogging");
        signalParamChanged("checkWarning");
        signalParamChanged("checkError");
        signalParamChanged("checkCritical");
        signalParamChanged("colorText");
        signalParamChanged("colorLogging");
        signalParamChanged("colorWarning");
        signalParamChanged("colorError");
        signalParamChanged("checkGoToEnd");
        signalParamChanged("RedirectPythonOutput");
        signalParamChanged("RedirectPythonErrors");
        signalParamChanged("MaxLines");
        signalParamChanged("checkShowReportViewOnWarning");
        signalParamChanged("checkShowReportViewOnError");
        signalParamChanged("checkShowReportViewOnNormalMessage");
        signalParamChanged("checkShowReportViewOnLogMessage");
        signalParamChanged("checkShowReportViewOnCritical");
        signalParamChanged("checkShowReportTimecode");
        signalParamChanged("LogMessageSize");
        signalParamChanged("DuplicateWindow");
        signalParamChanged("DuplicateKeyLength");
        signalParamChanged("DuplicateTimeout");
        signalParamChanged("CommandRedirect");

    // Auto generated code (Tools/params_utils.py:define)
    }
    std::atomic<bool> checkMessage;
    std::atomic<bool> checkLogging;
    std::atomic<bool> checkWarning;
    std::atomic<bool> checkError;
    std::atomic<bool> checkCritical;
    std::atomic<unsigned long> colorText;
    std::atomic<unsigned long> colorLogging;
    std::atomic<unsigned long> colorWarning;
    std::atomic<unsigned long> colorError;
    std::atomic<bool> checkGoToEnd;
    std::atomic<bool> RedirectPythonOutput;
    std::atomic<bool> RedirectPythonErrors;
    std::atomic<long> MaxLines;
    std::atomic<bool> checkShowReportViewOnWarning;
    std::atomic<bool> checkShowReportViewOnError;
    std::atomic<bool> checkShowReportViewOnNormalMessage;
    std::atomic<bool> checkShowReportViewOnLogMessage;
    std::atomic<bool> checkShowReportViewOnCritical;
    std::atomic<bool> checkShowReportTimecode;
    std::atomic<long> LogMessageSize;
    std::atomic<long> DuplicateWindow;
    std::atomic<long> DuplicateKeyLength;
    std::atomic<long> DuplicateTimeout;
    QString CommandRedirect;
    mutable std::shared_mutex valueLock;

    // Auto generated code (Tools/params_utils.py:define)
    ReportViewParamsP() {
        handle = App::GetApplication().GetParameterGroupByPath("User parameter:BaseApp/Preferences/OutputWindow");
        handle->Attach(this);

        checkMessage = this->handle->GetBool("checkMessage", true);
        funcs["checkMessage"] = &ReportViewParamsP::updatecheckMessage;
        checkLogging = this->handle->GetBool("checkLogging", false);
        funcs["checkLogging"] = &ReportViewParamsP::updatecheckLogging;
        checkWarning = this->handle->GetBool("checkWarning", true);
        funcs["checkWarning"] = &ReportViewParamsP::updatecheckWarning;
        checkError = this->handle->GetBool("checkError", true);
        funcs["checkError"] = &ReportViewParamsP::updatecheckError;
        checkCritical = this->handle->GetBool("checkCritical", true);
        funcs["checkCritical"] = &ReportViewParamsP::updatecheckCritical;
        colorText = this->handle->GetUnsigned("colorText", 0x00000000);
        funcs["colorText"] = &ReportViewParamsP::updatecolorText;
        colorLogging = this->handle->GetUnsigned("colorLogging", 0x0000FFFF);
        funcs["colorLogging"] = &ReportViewParamsP::updatecolorLogging;
        colorWarning = this->handle->GetUnsigned("colorWarning", 0xFFAA00FF);
        funcs["colorWarning"] = &ReportViewParamsP::updatecolorWarning;
        colorError = this->handle->GetUnsigned("colorError", 0xFF0000FF);
        funcs["colorError"] = &ReportViewParamsP::updatecolorError;
        checkGoToEnd = this->handle->GetBool("checkGoToEnd", true);
        funcs["checkGoToEnd"] = &ReportViewParamsP::updatecheckGoToEnd;
        RedirectPythonOutput = this->handle->GetBool("RedirectPythonOutput", true);
        funcs["RedirectPythonOutput"] = &ReportViewParamsP::updateRedirectPythonOutput;
        RedirectPythonErrors = this->handle->GetBool("RedirectPythonErrors", true);
        funcs["RedirectPythonErrors"] = &ReportViewParamsP::updateRedirectPythonErrors;
        MaxLines = this->handle->GetInt("MaxLines", 3000);
        funcs["MaxLines"] = &ReportViewParamsP::updateMaxLines;
        checkShowReportViewOnWarning = this->handle->GetBool("checkShowReportViewOnWarning", true);
        funcs["checkShowReportViewOnWarning"] = &ReportViewParamsP::updatecheckShowReportViewOnWarning;
        checkShowReportViewOnError = this->handle->GetBool("checkShowReportViewOnError", true);
        funcs["checkShowReportViewOnError"] = &ReportViewParamsP::updatecheckShowReportViewOnError;
        checkShowReportViewOnNormalMessage = this->handle->GetBool("checkShowReportViewOnNormalMessage", false);
        funcs["checkShowReportViewOnNormalMessage"] = &ReportViewParamsP::updatecheckShowReportViewOnNormalMessage;
        checkShowReportViewOnLogMessage = this->handle->GetBool("checkShowReportViewOnLogMessage", false);
        funcs["checkShowReportViewOnLogMessage"] = &ReportViewParamsP::updatecheckShowReportViewOnLogMessage;
        checkShowReportViewOnCritical = this->handle->GetBool("checkShowReportViewOnCritical", false);
        funcs["checkShowReportViewOnCritical"] = &ReportViewParamsP::updatecheckShowReportViewOnCritical;
        checkShowReportTimecode = this->handle->GetBool("checkShowReportTimecode", true);
        funcs["checkShowReportTimecode"] = &ReportViewParamsP::updatecheckShowReportTimecode;
        LogMessageSize = this->handle->GetInt("LogMessageSize", 0);
        funcs["LogMessageSize"] = &ReportViewParamsP::updateLogMessageSize;
        DuplicateWindow = this->handle->GetInt("DuplicateWindow", 3);
        funcs["DuplicateWindow"] = &ReportViewParamsP::updateDuplicateWindow;
        DuplicateKeyLength = this->handle->GetInt("DuplicateKeyLength", 100);
        funcs["DuplicateKeyLength"] = &ReportViewParamsP::updateDuplicateKeyLength;
        DuplicateTimeout = this->handle->GetInt("DuplicateTimeout", 1000);
        funcs["DuplicateTimeout"] = &ReportViewParamsP::updateDuplicateTimeout;
        CommandRedirect = QString::fromUtf8(this->handle->GetASCII("CommandRedirect", "").c_str());
        funcs["CommandRedirect"] = &ReportViewParamsP::updateCommandRedirect;
    }

    // Auto generated code (Tools/params_utils.py:define)
    ~ReportViewParamsP() override = default;

    // Auto generated code (Tools/params_utils.py:define)
    void OnChange(Base::Subject<const char*> &, const char* sReason) override {
        if(!sReason)
            return;
        auto it = funcs.find(sReason);
        if(it == funcs.end())
            return;
        it->second(this);
        signalParamChanged(sReason);
    }


    // Auto generated code (Tools/params_utils.py:define)
    static void updatecheckMessage(ReportViewParamsP *self) {
        self->checkMessage = self->handle->GetBool("checkMessage", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatecheckLogging(ReportViewParamsP *self) {
        self->checkLogging = self->handle->GetBool("checkLogging", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatecheckWarning(ReportViewParamsP *self) {
        self->checkWarning = self->handle->GetBool("checkWarning", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatecheckError(ReportViewParamsP *self) {
        self->checkError = self->handle->GetBool("checkError", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatecheckCritical(ReportViewParamsP *self) {
        self->checkCritical = self->handle->GetBool("checkCritical", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatecolorText(ReportViewParamsP *self) {
        self->colorText = self->handle->GetUnsigned("colorText", 0x00000000);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatecolorLogging(ReportViewParamsP *self) {
        self->colorLogging = self->handle->GetUnsigned("colorLogging", 0x0000FFFF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatecolorWarning(ReportViewParamsP *self) {
        self->colorWarning = self->handle->GetUnsigned("colorWarning", 0xFFAA00FF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatecolorError(ReportViewParamsP *self) {
        self->colorError = self->handle->GetUnsigned("colorError", 0xFF0000FF);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatecheckGoToEnd(ReportViewParamsP *self) {
        self->checkGoToEnd = self->handle->GetBool("checkGoToEnd", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateRedirectPythonOutput(ReportViewParamsP *self) {
        self->RedirectPythonOutput = self->handle->GetBool("RedirectPythonOutput", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateRedirectPythonErrors(ReportViewParamsP *self) {
        self->RedirectPythonErrors = self->handle->GetBool("RedirectPythonErrors", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateMaxLines(ReportViewParamsP *self) {
        self->MaxLines = self->handle->GetInt("MaxLines", 3000);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatecheckShowReportViewOnWarning(ReportViewParamsP *self) {
        self->checkShowReportViewOnWarning = self->handle->GetBool("checkShowReportViewOnWarning", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatecheckShowReportViewOnError(ReportViewParamsP *self) {
        self->checkShowReportViewOnError = self->handle->GetBool("checkShowReportViewOnError", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatecheckShowReportViewOnNormalMessage(ReportViewParamsP *self) {
        self->checkShowReportViewOnNormalMessage = self->handle->GetBool("checkShowReportViewOnNormalMessage", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatecheckShowReportViewOnLogMessage(ReportViewParamsP *self) {
        self->checkShowReportViewOnLogMessage = self->handle->GetBool("checkShowReportViewOnLogMessage", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatecheckShowReportViewOnCritical(ReportViewParamsP *self) {
        self->checkShowReportViewOnCritical = self->handle->GetBool("checkShowReportViewOnCritical", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatecheckShowReportTimecode(ReportViewParamsP *self) {
        self->checkShowReportTimecode = self->handle->GetBool("checkShowReportTimecode", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLogMessageSize(ReportViewParamsP *self) {
        self->LogMessageSize = self->handle->GetInt("LogMessageSize", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDuplicateWindow(ReportViewParamsP *self) {
        self->DuplicateWindow = self->handle->GetInt("DuplicateWindow", 3);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDuplicateKeyLength(ReportViewParamsP *self) {
        self->DuplicateKeyLength = self->handle->GetInt("DuplicateKeyLength", 100);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDuplicateTimeout(ReportViewParamsP *self) {
        self->DuplicateTimeout = self->handle->GetInt("DuplicateTimeout", 1000);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCommandRedirect(ReportViewParamsP *self) {
        auto v = QString::fromUtf8(self->handle->GetASCII("CommandRedirect", "").c_str());
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->CommandRedirect = std::move(v);
    }
};

// Auto generated code (Tools/params_utils.py:define)
ReportViewParamsP *instance() {
    static ReportViewParamsP *inst = new ReportViewParamsP;
    return inst;
}

} // Anonymous namespace

// Auto generated code (Tools/params_utils.py:define)
static const App::ParamRegistry::Registrar _ReportViewParamsRegistrar({
    App::ParamInfo("Gui", "ReportViewParams", "User parameter:BaseApp/Preferences/OutputWindow", "checkMessage", "checkMessage", App::ParamInfo::Bool, true)
        .setTitle("Record normal messages")
        .setDoc("Show normal messages in the report view."),
    App::ParamInfo("Gui", "ReportViewParams", "User parameter:BaseApp/Preferences/OutputWindow", "checkLogging", "checkLogging", App::ParamInfo::Bool, false)
        .setTitle("Record log messages")
        .setDoc("Show log messages in the report view. They are many; the log file\n"
"has them either way."),
    App::ParamInfo("Gui", "ReportViewParams", "User parameter:BaseApp/Preferences/OutputWindow", "checkWarning", "checkWarning", App::ParamInfo::Bool, true)
        .setTitle("Record warnings")
        .setDoc("Show warnings in the report view."),
    App::ParamInfo("Gui", "ReportViewParams", "User parameter:BaseApp/Preferences/OutputWindow", "checkError", "checkError", App::ParamInfo::Bool, true)
        .setTitle("Record error messages")
        .setDoc("Show error messages in the report view."),
    App::ParamInfo("Gui", "ReportViewParams", "User parameter:BaseApp/Preferences/OutputWindow", "checkCritical", "checkCritical", App::ParamInfo::Bool, true)
        .setTitle("Record critical messages")
        .setDoc("Show critical messages in the report view."),
    App::ParamInfo("Gui", "ReportViewParams", "User parameter:BaseApp/Preferences/OutputWindow", "colorText", "colorText", App::ParamInfo::Hex, 0x00000000)
        .setTitle("Normal message colour")
        .setDoc("Colour of normal messages in the report view, and of the status\n"
"bar's. 0 uses the window's text colour.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("Gui", "ReportViewParams", "User parameter:BaseApp/Preferences/OutputWindow", "colorLogging", "colorLogging", App::ParamInfo::Hex, 0x0000FFFF)
        .setTitle("Log message colour")
        .setDoc("Colour of log messages in the report view.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("Gui", "ReportViewParams", "User parameter:BaseApp/Preferences/OutputWindow", "colorWarning", "colorWarning", App::ParamInfo::Hex, 0xFFAA00FF)
        .setTitle("Warning colour")
        .setDoc("Colour of warnings in the report view and in the status bar.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("Gui", "ReportViewParams", "User parameter:BaseApp/Preferences/OutputWindow", "colorError", "colorError", App::ParamInfo::Hex, 0xFF0000FF)
        .setTitle("Error colour")
        .setDoc("Colour of error messages in the report view and in the status bar.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("Gui", "ReportViewParams", "User parameter:BaseApp/Preferences/OutputWindow", "checkGoToEnd", "checkGoToEnd", App::ParamInfo::Bool, true)
        .setTitle("Go to end")
        .setDoc("Keep the newest line of the report view in sight as messages\n"
"arrive. When off the view stays where it was scrolled to."),
    App::ParamInfo("Gui", "ReportViewParams", "User parameter:BaseApp/Preferences/OutputWindow", "RedirectPythonOutput", "RedirectPythonOutput", App::ParamInfo::Bool, true)
        .setTitle("Redirect Python output")
        .setDoc("Show what Python code prints (sys.stdout) in the report view. Also\n"
"decides where the output of a macro goes."),
    App::ParamInfo("Gui", "ReportViewParams", "User parameter:BaseApp/Preferences/OutputWindow", "RedirectPythonErrors", "RedirectPythonErrors", App::ParamInfo::Bool, true)
        .setTitle("Redirect Python errors")
        .setDoc("Show Python's error output (sys.stderr) in the report view. Also\n"
"decides where the errors of a macro go."),
    App::ParamInfo("Gui", "ReportViewParams", "User parameter:BaseApp/Preferences/OutputWindow", "MaxLines", "MaxLines", App::ParamInfo::Int, 3000)
        .setTitle("Maximum lines")
        .setDoc("Largest number of lines the report view keeps; older lines are\n"
"dropped. 0 means no limit. Also in the view's context menu."),
    App::ParamInfo("Gui", "ReportViewParams", "User parameter:BaseApp/Preferences/OutputWindow", "checkShowReportViewOnWarning", "checkShowReportViewOnWarning", App::ParamInfo::Bool, true)
        .setTitle("Show report view on warning")
        .setDoc("Bring the report view on screen when a warning arrives."),
    App::ParamInfo("Gui", "ReportViewParams", "User parameter:BaseApp/Preferences/OutputWindow", "checkShowReportViewOnError", "checkShowReportViewOnError", App::ParamInfo::Bool, true)
        .setTitle("Show report view on error")
        .setDoc("Bring the report view on screen when an error arrives."),
    App::ParamInfo("Gui", "ReportViewParams", "User parameter:BaseApp/Preferences/OutputWindow", "checkShowReportViewOnNormalMessage", "checkShowReportViewOnNormalMessage", App::ParamInfo::Bool, false)
        .setTitle("Show report view on normal message")
        .setDoc("Bring the report view on screen when a normal message arrives."),
    App::ParamInfo("Gui", "ReportViewParams", "User parameter:BaseApp/Preferences/OutputWindow", "checkShowReportViewOnLogMessage", "checkShowReportViewOnLogMessage", App::ParamInfo::Bool, false)
        .setTitle("Show report view on log message")
        .setDoc("Bring the report view on screen when a log message arrives."),
    App::ParamInfo("Gui", "ReportViewParams", "User parameter:BaseApp/Preferences/OutputWindow", "checkShowReportViewOnCritical", "checkShowReportViewOnCritical", App::ParamInfo::Bool, false)
        .setTitle("Show report view on critical message")
        .setDoc("Bring the report view on screen when a critical message arrives."),
    App::ParamInfo("Gui", "ReportViewParams", "User parameter:BaseApp/Preferences/OutputWindow", "checkShowReportTimecode", "checkShowReportTimecode", App::ParamInfo::Bool, true)
        .setTitle("Show time code")
        .setDoc("Put the time a message arrived in front of each line of the report\n"
"view."),
    App::ParamInfo("Gui", "ReportViewParams", "User parameter:BaseApp/Preferences/OutputWindow", "LogMessageSize", "LogMessageSize", App::ParamInfo::Int, 0)
        .setTitle("Log Message Size")
        .setDoc("Largest number of characters of one log message shown in the report\n"
"view. A longer message is cut off. 0 uses the built-in limit of 2048\n"
"characters."),
    App::ParamInfo("Gui", "ReportViewParams", "User parameter:BaseApp/Preferences/OutputWindow", "DuplicateWindow", "DuplicateWindow", App::ParamInfo::Int, 3)
        .setTitle("Duplicate Window")
        .setDoc("How many of the most recent lines a new line is compared with. A line\n"
"that repeats one of them is held back and shown once with a count (xN)\n"
"that can be clicked to expand. 0 shows every line. Affects the Report\n"
"view only; the log file and other consoles get every message."),
    App::ParamInfo("Gui", "ReportViewParams", "User parameter:BaseApp/Preferences/OutputWindow", "DuplicateKeyLength", "DuplicateKeyLength", App::ParamInfo::Int, 100)
        .setTitle("Characters compared for repeats")
        .setDoc("How many characters at the start of two messages are compared to decide they are the same message, in the Report view and the notification area. Digits count toward the length but are ignored in the comparison, so a message repeated with only a number changed is folded into one line."),
    App::ParamInfo("Gui", "ReportViewParams", "User parameter:BaseApp/Preferences/OutputWindow", "DuplicateTimeout", "DuplicateTimeout", App::ParamInfo::Int, 1000)
        .setTitle("Duplicate Timeout")
        .setDoc("Milliseconds a held duplicate line waits before it is shown anyway, timed\n"
"from the first repeat rather than the last, so a continuous storm still\n"
"reports at this interval. Set to 0 to hold until another line arrives."),
    App::ParamInfo("Gui", "ReportViewParams", "User parameter:BaseApp/Preferences/OutputWindow", "CommandRedirect", "CommandRedirect", App::ParamInfo::String, "")
        .setTitle("Developers: report view command prefix")
        .setDoc("For developers: text printed to the report view that starts with this prefix is run as a Python command. Leave it off (empty); with it on, text printed to the report view can run commands. Such a line is not shown, and the command is recorded like one typed in the console."),
}, [] { (void)instance(); }, true);

// Auto generated code (Tools/params_utils.py:define)
ParameterGrp::handle ReportViewParams::getHandle() {
    return instance()->handle;
}

// Auto generated code (Tools/params_utils.py:define)
fastsignals::signal<void (const char*)> &
ReportViewParams::signalParamChanged() {
    return instance()->signalParamChanged;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::signalAll() {
    instance()->signalAll();
}

// Auto generated code (Tools/params_utils.py:define)
const char *ReportViewParams::doccheckMessage() {
    return QT_TRANSLATE_NOOP("ReportViewParams",
"Show normal messages in the report view.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ReportViewParams::getcheckMessage() {
    return instance()->checkMessage.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ReportViewParams::defaultcheckMessage() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::setcheckMessage(const bool &v) {
    instance()->handle->SetBool("checkMessage",v);
    instance()->checkMessage = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::removecheckMessage() {
    instance()->handle->RemoveBool("checkMessage");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ReportViewParams::doccheckLogging() {
    return QT_TRANSLATE_NOOP("ReportViewParams",
"Show log messages in the report view. They are many; the log file\n"
"has them either way.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ReportViewParams::getcheckLogging() {
    return instance()->checkLogging.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ReportViewParams::defaultcheckLogging() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::setcheckLogging(const bool &v) {
    instance()->handle->SetBool("checkLogging",v);
    instance()->checkLogging = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::removecheckLogging() {
    instance()->handle->RemoveBool("checkLogging");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ReportViewParams::doccheckWarning() {
    return QT_TRANSLATE_NOOP("ReportViewParams",
"Show warnings in the report view.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ReportViewParams::getcheckWarning() {
    return instance()->checkWarning.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ReportViewParams::defaultcheckWarning() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::setcheckWarning(const bool &v) {
    instance()->handle->SetBool("checkWarning",v);
    instance()->checkWarning = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::removecheckWarning() {
    instance()->handle->RemoveBool("checkWarning");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ReportViewParams::doccheckError() {
    return QT_TRANSLATE_NOOP("ReportViewParams",
"Show error messages in the report view.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ReportViewParams::getcheckError() {
    return instance()->checkError.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ReportViewParams::defaultcheckError() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::setcheckError(const bool &v) {
    instance()->handle->SetBool("checkError",v);
    instance()->checkError = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::removecheckError() {
    instance()->handle->RemoveBool("checkError");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ReportViewParams::doccheckCritical() {
    return QT_TRANSLATE_NOOP("ReportViewParams",
"Show critical messages in the report view.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ReportViewParams::getcheckCritical() {
    return instance()->checkCritical.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ReportViewParams::defaultcheckCritical() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::setcheckCritical(const bool &v) {
    instance()->handle->SetBool("checkCritical",v);
    instance()->checkCritical = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::removecheckCritical() {
    instance()->handle->RemoveBool("checkCritical");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ReportViewParams::doccolorText() {
    return QT_TRANSLATE_NOOP("ReportViewParams",
"Colour of normal messages in the report view, and of the status\n"
"bar's. 0 uses the window's text colour.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long ReportViewParams::getcolorText() {
    return instance()->colorText.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & ReportViewParams::defaultcolorText() {
    const static unsigned long def = 0x00000000;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::setcolorText(const unsigned long &v) {
    instance()->handle->SetUnsigned("colorText",v);
    instance()->colorText = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::removecolorText() {
    instance()->handle->RemoveUnsigned("colorText");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ReportViewParams::doccolorLogging() {
    return QT_TRANSLATE_NOOP("ReportViewParams",
"Colour of log messages in the report view.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long ReportViewParams::getcolorLogging() {
    return instance()->colorLogging.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & ReportViewParams::defaultcolorLogging() {
    const static unsigned long def = 0x0000FFFF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::setcolorLogging(const unsigned long &v) {
    instance()->handle->SetUnsigned("colorLogging",v);
    instance()->colorLogging = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::removecolorLogging() {
    instance()->handle->RemoveUnsigned("colorLogging");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ReportViewParams::doccolorWarning() {
    return QT_TRANSLATE_NOOP("ReportViewParams",
"Colour of warnings in the report view and in the status bar.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long ReportViewParams::getcolorWarning() {
    return instance()->colorWarning.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & ReportViewParams::defaultcolorWarning() {
    const static unsigned long def = 0xFFAA00FF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::setcolorWarning(const unsigned long &v) {
    instance()->handle->SetUnsigned("colorWarning",v);
    instance()->colorWarning = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::removecolorWarning() {
    instance()->handle->RemoveUnsigned("colorWarning");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ReportViewParams::doccolorError() {
    return QT_TRANSLATE_NOOP("ReportViewParams",
"Colour of error messages in the report view and in the status bar.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long ReportViewParams::getcolorError() {
    return instance()->colorError.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & ReportViewParams::defaultcolorError() {
    const static unsigned long def = 0xFF0000FF;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::setcolorError(const unsigned long &v) {
    instance()->handle->SetUnsigned("colorError",v);
    instance()->colorError = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::removecolorError() {
    instance()->handle->RemoveUnsigned("colorError");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ReportViewParams::doccheckGoToEnd() {
    return QT_TRANSLATE_NOOP("ReportViewParams",
"Keep the newest line of the report view in sight as messages\n"
"arrive. When off the view stays where it was scrolled to.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ReportViewParams::getcheckGoToEnd() {
    return instance()->checkGoToEnd.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ReportViewParams::defaultcheckGoToEnd() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::setcheckGoToEnd(const bool &v) {
    instance()->handle->SetBool("checkGoToEnd",v);
    instance()->checkGoToEnd = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::removecheckGoToEnd() {
    instance()->handle->RemoveBool("checkGoToEnd");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ReportViewParams::docRedirectPythonOutput() {
    return QT_TRANSLATE_NOOP("ReportViewParams",
"Show what Python code prints (sys.stdout) in the report view. Also\n"
"decides where the output of a macro goes.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ReportViewParams::getRedirectPythonOutput() {
    return instance()->RedirectPythonOutput.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ReportViewParams::defaultRedirectPythonOutput() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::setRedirectPythonOutput(const bool &v) {
    instance()->handle->SetBool("RedirectPythonOutput",v);
    instance()->RedirectPythonOutput = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::removeRedirectPythonOutput() {
    instance()->handle->RemoveBool("RedirectPythonOutput");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ReportViewParams::docRedirectPythonErrors() {
    return QT_TRANSLATE_NOOP("ReportViewParams",
"Show Python's error output (sys.stderr) in the report view. Also\n"
"decides where the errors of a macro go.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ReportViewParams::getRedirectPythonErrors() {
    return instance()->RedirectPythonErrors.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ReportViewParams::defaultRedirectPythonErrors() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::setRedirectPythonErrors(const bool &v) {
    instance()->handle->SetBool("RedirectPythonErrors",v);
    instance()->RedirectPythonErrors = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::removeRedirectPythonErrors() {
    instance()->handle->RemoveBool("RedirectPythonErrors");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ReportViewParams::docMaxLines() {
    return QT_TRANSLATE_NOOP("ReportViewParams",
"Largest number of lines the report view keeps; older lines are\n"
"dropped. 0 means no limit. Also in the view's context menu.");
}

// Auto generated code (Tools/params_utils.py:define)
long ReportViewParams::getMaxLines() {
    return instance()->MaxLines.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ReportViewParams::defaultMaxLines() {
    const static long def = 3000;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::setMaxLines(const long &v) {
    instance()->handle->SetInt("MaxLines",v);
    instance()->MaxLines = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::removeMaxLines() {
    instance()->handle->RemoveInt("MaxLines");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ReportViewParams::doccheckShowReportViewOnWarning() {
    return QT_TRANSLATE_NOOP("ReportViewParams",
"Bring the report view on screen when a warning arrives.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ReportViewParams::getcheckShowReportViewOnWarning() {
    return instance()->checkShowReportViewOnWarning.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ReportViewParams::defaultcheckShowReportViewOnWarning() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::setcheckShowReportViewOnWarning(const bool &v) {
    instance()->handle->SetBool("checkShowReportViewOnWarning",v);
    instance()->checkShowReportViewOnWarning = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::removecheckShowReportViewOnWarning() {
    instance()->handle->RemoveBool("checkShowReportViewOnWarning");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ReportViewParams::doccheckShowReportViewOnError() {
    return QT_TRANSLATE_NOOP("ReportViewParams",
"Bring the report view on screen when an error arrives.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ReportViewParams::getcheckShowReportViewOnError() {
    return instance()->checkShowReportViewOnError.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ReportViewParams::defaultcheckShowReportViewOnError() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::setcheckShowReportViewOnError(const bool &v) {
    instance()->handle->SetBool("checkShowReportViewOnError",v);
    instance()->checkShowReportViewOnError = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::removecheckShowReportViewOnError() {
    instance()->handle->RemoveBool("checkShowReportViewOnError");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ReportViewParams::doccheckShowReportViewOnNormalMessage() {
    return QT_TRANSLATE_NOOP("ReportViewParams",
"Bring the report view on screen when a normal message arrives.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ReportViewParams::getcheckShowReportViewOnNormalMessage() {
    return instance()->checkShowReportViewOnNormalMessage.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ReportViewParams::defaultcheckShowReportViewOnNormalMessage() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::setcheckShowReportViewOnNormalMessage(const bool &v) {
    instance()->handle->SetBool("checkShowReportViewOnNormalMessage",v);
    instance()->checkShowReportViewOnNormalMessage = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::removecheckShowReportViewOnNormalMessage() {
    instance()->handle->RemoveBool("checkShowReportViewOnNormalMessage");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ReportViewParams::doccheckShowReportViewOnLogMessage() {
    return QT_TRANSLATE_NOOP("ReportViewParams",
"Bring the report view on screen when a log message arrives.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ReportViewParams::getcheckShowReportViewOnLogMessage() {
    return instance()->checkShowReportViewOnLogMessage.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ReportViewParams::defaultcheckShowReportViewOnLogMessage() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::setcheckShowReportViewOnLogMessage(const bool &v) {
    instance()->handle->SetBool("checkShowReportViewOnLogMessage",v);
    instance()->checkShowReportViewOnLogMessage = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::removecheckShowReportViewOnLogMessage() {
    instance()->handle->RemoveBool("checkShowReportViewOnLogMessage");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ReportViewParams::doccheckShowReportViewOnCritical() {
    return QT_TRANSLATE_NOOP("ReportViewParams",
"Bring the report view on screen when a critical message arrives.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ReportViewParams::getcheckShowReportViewOnCritical() {
    return instance()->checkShowReportViewOnCritical.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ReportViewParams::defaultcheckShowReportViewOnCritical() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::setcheckShowReportViewOnCritical(const bool &v) {
    instance()->handle->SetBool("checkShowReportViewOnCritical",v);
    instance()->checkShowReportViewOnCritical = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::removecheckShowReportViewOnCritical() {
    instance()->handle->RemoveBool("checkShowReportViewOnCritical");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ReportViewParams::doccheckShowReportTimecode() {
    return QT_TRANSLATE_NOOP("ReportViewParams",
"Put the time a message arrived in front of each line of the report\n"
"view.");
}

// Auto generated code (Tools/params_utils.py:define)
bool ReportViewParams::getcheckShowReportTimecode() {
    return instance()->checkShowReportTimecode.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ReportViewParams::defaultcheckShowReportTimecode() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::setcheckShowReportTimecode(const bool &v) {
    instance()->handle->SetBool("checkShowReportTimecode",v);
    instance()->checkShowReportTimecode = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::removecheckShowReportTimecode() {
    instance()->handle->RemoveBool("checkShowReportTimecode");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ReportViewParams::docLogMessageSize() {
    return QT_TRANSLATE_NOOP("ReportViewParams",
"Largest number of characters of one log message shown in the report\n"
"view. A longer message is cut off. 0 uses the built-in limit of 2048\n"
"characters.");
}

// Auto generated code (Tools/params_utils.py:define)
long ReportViewParams::getLogMessageSize() {
    return instance()->LogMessageSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ReportViewParams::defaultLogMessageSize() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::setLogMessageSize(const long &v) {
    instance()->handle->SetInt("LogMessageSize",v);
    instance()->LogMessageSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::removeLogMessageSize() {
    instance()->handle->RemoveInt("LogMessageSize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ReportViewParams::docDuplicateWindow() {
    return QT_TRANSLATE_NOOP("ReportViewParams",
"How many of the most recent lines a new line is compared with. A line\n"
"that repeats one of them is held back and shown once with a count (xN)\n"
"that can be clicked to expand. 0 shows every line. Affects the Report\n"
"view only; the log file and other consoles get every message.");
}

// Auto generated code (Tools/params_utils.py:define)
long ReportViewParams::getDuplicateWindow() {
    return instance()->DuplicateWindow.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ReportViewParams::defaultDuplicateWindow() {
    const static long def = 3;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::setDuplicateWindow(const long &v) {
    instance()->handle->SetInt("DuplicateWindow",v);
    instance()->DuplicateWindow = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::removeDuplicateWindow() {
    instance()->handle->RemoveInt("DuplicateWindow");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ReportViewParams::docDuplicateKeyLength() {
    return QT_TRANSLATE_NOOP("ReportViewParams",
"How many characters at the start of two messages are compared to decide they are the same message, in the Report view and the notification area. Digits count toward the length but are ignored in the comparison, so a message repeated with only a number changed is folded into one line.");
}

// Auto generated code (Tools/params_utils.py:define)
long ReportViewParams::getDuplicateKeyLength() {
    return instance()->DuplicateKeyLength.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ReportViewParams::defaultDuplicateKeyLength() {
    const static long def = 100;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::setDuplicateKeyLength(const long &v) {
    instance()->handle->SetInt("DuplicateKeyLength",v);
    instance()->DuplicateKeyLength = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::removeDuplicateKeyLength() {
    instance()->handle->RemoveInt("DuplicateKeyLength");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ReportViewParams::docDuplicateTimeout() {
    return QT_TRANSLATE_NOOP("ReportViewParams",
"Milliseconds a held duplicate line waits before it is shown anyway, timed\n"
"from the first repeat rather than the last, so a continuous storm still\n"
"reports at this interval. Set to 0 to hold until another line arrives.");
}

// Auto generated code (Tools/params_utils.py:define)
long ReportViewParams::getDuplicateTimeout() {
    return instance()->DuplicateTimeout.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ReportViewParams::defaultDuplicateTimeout() {
    const static long def = 1000;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::setDuplicateTimeout(const long &v) {
    instance()->handle->SetInt("DuplicateTimeout",v);
    instance()->DuplicateTimeout = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::removeDuplicateTimeout() {
    instance()->handle->RemoveInt("DuplicateTimeout");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ReportViewParams::docCommandRedirect() {
    return QT_TRANSLATE_NOOP("ReportViewParams",
"For developers: text printed to the report view that starts with this prefix is run as a Python command. Leave it off (empty); with it on, text printed to the report view can run commands. Such a line is not shown, and the command is recorded like one typed in the console.");
}

// Auto generated code (Tools/params_utils.py:define)
QString ReportViewParams::getCommandRedirect() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->CommandRedirect;
}

// Auto generated code (Tools/params_utils.py:define)
const QString & ReportViewParams::defaultCommandRedirect() {
    const static QString def = QStringLiteral("");
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::setCommandRedirect(const QString &v) {
    instance()->handle->SetASCII("CommandRedirect",v.toUtf8().constData());
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->CommandRedirect = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ReportViewParams::removeCommandRedirect() {
    instance()->handle->RemoveASCII("CommandRedirect");
}
//[[[end]]]

