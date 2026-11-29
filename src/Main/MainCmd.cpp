/***************************************************************************
 *   Copyright (c) 2008 Jürgen Riegel <juergen.riegel@web.de>              *
 *                                                                         *
 *   This file is part of the FreeCAD CAx development system.              *
 *                                                                         *
 *   This program is free software; you can redistribute it and/or modify  *
 *   it under the terms of the GNU Library General Public License (LGPL)   *
 *   as published by the Free Software Foundation; either version 2 of     *
 *   the License, or (at your option) any later version.                   *
 *   for detail see the LICENCE text file.                                 *
 *                                                                         *
 *   FreeCAD is distributed in the hope that it will be useful,            *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
 *   GNU Library General Public License for more details.                  *
 *                                                                         *
 *   You should have received a copy of the GNU Library General Public     *
 *   License along with FreeCAD; if not, write to the Free Software        *
 *   Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  *
 *   USA                                                                   *
 *                                                                         *
 ***************************************************************************/

#include "../FCConfig.h"

#ifdef _PreComp_
# undef _PreComp_
#endif

#ifdef FC_OS_LINUX
# include <unistd.h>
#endif

#if HAVE_CONFIG_H
# include <config.h>
#endif // HAVE_CONFIG_H

#include <cstdio>
#include <sstream>

// FreeCAD Base header
#include <Base/Console.h>
#include <Base/Exception.h>
#include <Base/Interpreter.h>

// FreeCAD doc header
#include <App/Application.h>
#include <App/TransactionLog.h>

#include "Identity.h"


using Base::Console;
using App::Application;

// The name, banner and links THUNDEREAL_IDENTITY picks.
const char sBanner[] = "(c) " FREECAD_COPYRIGHT_AUTHORS FREECAD_LICENSE_INFO
                       FREECAD_CREDITS_INFO FREECAD_BANNER_ART;



int main( int argc, char ** argv )
{
    // Make sure that we use '.' as decimal point
    setlocale(LC_ALL, "");
    setlocale(LC_NUMERIC, "C");

#if defined(__MINGW32__)
    const char* mingw_prefix = getenv("MINGW_PREFIX");
    const char* py_home = getenv("PYTHONHOME");
    if (!py_home && mingw_prefix)
        _putenv_s("PYTHONHOME", mingw_prefix);
#endif

    // Name and Version of the Application
    App::Application::Config()["ExeName"] = FREECAD_APP_NAME;
    App::Application::Config()["ExeVendor"] = FREECAD_APP_NAME;
    App::Application::Config()["AppDataSkipVendor"] = "true";
#ifdef FREECAD_PROGRAM_URL
    App::Application::Config()["ProgramUrl"] = FREECAD_PROGRAM_URL;
#endif
#ifdef FREECAD_ISSUE_PAGE
    App::Application::Config()["IssuePage"] = FREECAD_ISSUE_PAGE;
#endif

    // set the banner (for logging and console)
    App::Application::Config()["CopyrightInfo"] = sBanner;

    try {
        // Init phase ===========================================================
        // sets the default run mode for FC, starts with command prompt if not overridden in InitConfig...
        App::Application::Config()["RunMode"] = "Exit";
        App::Application::Config()["LoggingConsole"] = "1";

        // Inits the Application
        App::Application::init(argc,argv);
    }
    catch (const Base::UnknownProgramOption& e) {
        std::cerr << e.what();
        exit(1);
    }
    catch (const Base::ProgramInformation& e) {
        std::cout << e.what();
        exit(0);
    }
    catch (const Base::Exception& e) {
        std::string appName = App::Application::Config()["ExeName"];
        std::stringstream msg;
        msg << "While initializing " << appName << " the following exception occurred: '" << e.what() << "'\n\n";
        // Python may not be up yet: an error before it starts -- a user folder
        // that cannot be made (App::Application, getCustomPaths) -- crashed in
        // Py_EncodeLocale here, and said nothing (2026-11-30)
        if (Py_IsInitialized()) {
            msg << "Python is searching for its runtime files in the following directories:\n" << Py_EncodeLocale(Py_GetPath(),nullptr) << "\n\n";
        }
        msg << "Python version information:\n" << Py_GetVersion() << "\n";
        const char* pythonhome = getenv("PYTHONHOME");
        if ( pythonhome ) {
            msg << "\nThe environment variable PYTHONHOME is set to '" << pythonhome << "'.";
            msg << "\nSetting this environment variable might cause Python to fail. Please contact your administrator to unset it on your system.\n\n";
        }
        else {
            msg << "\nPlease contact the application's support team for more information.\n\n";
        }

        printf("Initialization of %s failed:\n%s", appName.c_str(), msg.str().c_str());
        exit(100);
    }
    catch (...) {
        std::string appName = App::Application::Config()["ExeName"];
        std::stringstream msg;
        msg << "Unknown runtime error occurred while initializing " << appName <<".\n\n";
        msg << "Please contact the application's support team for more information.\n\n";
        printf("Initialization of %s failed:\n%s", appName.c_str(), msg.str().c_str());
        exit(101);
    }

    // Run phase ===========================================================
    int exitCode = 0;
    try {
        Application::runApplication();
    }
    catch (const Base::SystemExitException &e) {
        // sys.exit() -- the test runner's own end among them -- ends the way
        // a script does: what is still open closes, and each document takes
        // its transient folder with it. exit() here left them in the user
        // cache (docs/WorkerProcess.md sec 50).
        exitCode = e.getExitCode();
    }
    catch (const Base::Exception& e) {
        // Code given with -c that raised ends here, documents open: what
        // their logs still have queued written first (a recovery reads them)
        e.ReportException();
        App::TransactionLog::flushLiveLogs();
        exit(1);
    }
    catch (...) {
        Console().Error("Application unexpectedly terminated\n");
        App::TransactionLog::flushLiveLogs();
        exit(1);
    }

    // Destruction phase ===========================================================
    Console().Log(FREECAD_APP_NAME " terminating...\n");

    try {
        // close open documents
        App::GetApplication().closeAllDocuments();
    }
    catch(...) {
    }

    // cleans up
    Application::destruct();

    Console().Log(FREECAD_APP_NAME " completely terminated\n");

    return exitCode;
}

