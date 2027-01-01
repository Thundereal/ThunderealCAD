if(MSVC)
    add_compile_options(/wd4251)

    option(
        gtest_force_shared_crt
        "Use shared (DLL) run-time lib even when Google Test is built as static lib."
        ON)
    option(gtest_disable_pthreads "Disable uses of pthreads in gtest." ON)

    set(Google_Tests_LIBS
        oldnames.lib
        debug msvcrtd.lib
        debug msvcprtd.lib
        optimized msvcrt.lib
        optimized msvcprt.lib
    )

    # Universal C runtime introduced in VS 2015 (cl version 19)
    if(NOT(CMAKE_CXX_COMPILER_VERSION VERSION_LESS "19"))
        list(APPEND Google_Tests_LIBS
            debug vcruntimed.lib
            debug ucrtd.lib
            debug concrtd.lib
            optimized vcruntime.lib
            optimized ucrt.lib
            optimized concrt.lib
        )
    endif()
endif()

if(WIN32)
    add_definitions(-DCOIN_DLL)
endif(WIN32)

# The name the program goes by, as src/Main/CMakeLists.txt gives the
# executables: tests::initApplication() starts the Application under it, so a
# test finds the per-user files the program put there.
add_compile_definitions(FREECAD_APP_NAME="${FREECAD_APP_NAME}")
# Where the build stages the sandbox's runtime (src/App/CMakeLists.txt,
# FREECAD_PYODIDE_DIR): tests::initApplication() boots it from there, and never
# from the account's own data folder.
add_compile_definitions(FC_TEST_PYODIDE_DIR="${CMAKE_BINARY_DIR}/${CMAKE_INSTALL_DATADIR}/Pyodide")

if(NOT BUILD_DYNAMIC_LINK_PYTHON)
    list(APPEND Google_Tests_LIBS
        ${PYTHON_LIBRARIES}
    )
endif()

include_directories(
    ${CMAKE_CURRENT_SOURCE_DIR}
)

set(CMAKE_AUTOMOC ON)

# A QtTest binary each, on the offscreen platform whatever the shell has
# (QtTestPlatform.cpp: none of these needs a real window or GL; one that does
# is not built through here). Each links FreeCADGui, so a BUILD_GUI=OFF tree
# builds none of them.
function(setup_qt_test)
    if(NOT BUILD_GUI)
        return()
    endif()
    foreach(_testname ${ARGN})
        add_executable(${_testname}_Tests_run ${_testname}.cpp
            ${CMAKE_SOURCE_DIR}/tests/QtTestPlatform.cpp)
        if(MSVC)
            target_sources(${_testname}_Tests_run PRIVATE
                ${CMAKE_SOURCE_DIR}/src/Main/res/FreeCAD.manifest)
        endif()
        add_test(NAME ${_testname}_Tests_run COMMAND ${_testname}_Tests_run)

        if(NOT BUILD_DYNAMIC_LINK_PYTHON)
            list(APPEND ${_testname}_LIBS
                ${PYTHON_LIBRARIES}
            )
        endif()

        target_include_directories(${_testname}_Tests_run PUBLIC
            ${Python3_INCLUDE_DIRS}
            ${XercesC_INCLUDE_DIRS}
            ${QtGui_INCLUDE_DIRS}
            ${QtWidgets_INCLUDE_DIRS}
            ${QtTest_INCLUDE_DIRS}
            ${COIN3D_INCLUDE_DIRS})
        target_link_libraries(${_testname}_Tests_run
            FreeCADApp
            FreeCADGui
            ${QtCore_LIBRARIES}
            ${QtWidgets_LIBRARIES}
            ${QtTest_LIBRARIES}
            ${${_testname}_LIBS})
    endforeach()
endfunction()

# Add test executables here

set(TestExecutables
    Tests_run
    Material_tests_run
    Mesh_tests_run
    Part_tests_run
    PartDesign_tests_run
    Points_tests_run
    Sketcher_tests_run
    Surface_tests_run
)
if(BUILD_ASSEMBLY)
    list(APPEND TestExecutables Assembly_tests_run)
endif()
if(BUILD_IMPORT)
    list(APPEND TestExecutables Import_tests_run)
endif()
if(BUILD_FLUID)
    list(APPEND TestExecutables Fluid_tests_run)
endif()

# -------------------------

# The vendored gtest/gmock headers must win over any gtest a dependency's
# prefix carries, or a test compiles against one gtest and links the vendored
# library. conda-forge's osx-arm64 minizip ships gtest 1.16 into the env's
# include/, which precedes these, and its MakeAndRegisterTestInfo() takes a
# std::string where the vendored one takes a const char*: every test
# executable then failed to link. Set before the targets below are created,
# so all of them, tests/src included, inherit it.
include_directories(BEFORE SYSTEM
    ${CMAKE_CURRENT_SOURCE_DIR}/lib/googletest/include
    ${CMAKE_CURRENT_SOURCE_DIR}/lib/googlemock/include
)

foreach (exe ${TestExecutables})
    add_executable(${exe})
endforeach()

# The application's longPathAware manifest (src/Main/res/FreeCAD.manifest,
# src/Main/CMakeLists.txt): the tests run as the program runs. Without it a
# path past MAX_PATH failed here where the program reached it -- ten
# TransactionLog cases with the temp folder deep -- and the tests measured a
# limit users with long paths on do not have. NoLongPaths_tests_run below is
# the one without it, on purpose.
if(MSVC)
    set(FC_TEST_MANIFEST ${CMAKE_SOURCE_DIR}/src/Main/res/FreeCAD.manifest)
    foreach (exe ${TestExecutables})
        target_sources(${exe} PRIVATE ${FC_TEST_MANIFEST})
    endforeach()
endif()

add_subdirectory(lib)

# FC_TEST_TEMP_GUARD: what the tests leave in the temporary folders. Compiled
# into every executable that links gtest_main -- the focused suites made in
# tests/src as much as the TestExecutables above: given to those alone, the
# fifty others wrote to the real temporary folder unwatched (g1pro's Windows
# run, 2026-11-29: blobs/, tex*.tmp.bin, NotifyFault_tests_run/). No library
# links gtest_main, so no executable compiles it twice.
# BUILD_INTERFACE: googletest exports its targets, and an exported interface
# may not name a file of the source tree.
target_sources(gtest_main INTERFACE
               $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/src/TempGuard.cpp>)
# The GUI test launcher's sweep (scripts/gui-test-sweep.sh), its selection:
# empty and degenerate marks select nothing, a real one its process alone, a
# dry run ends nothing. POSIX only: gui-test.cmd runs each test in a job
if(NOT WIN32)
    add_test(NAME GuiTestSweep_tests_run
             COMMAND bash ${CMAKE_CURRENT_SOURCE_DIR}/scripts/gui_test_sweep_test.sh
                     ${Python3_EXECUTABLE})
    # The launcher's verdict, end to end on a stand-in for FreeCAD that only
    # writes the result file: PASS, SKIP, FAIL, no DONE, DONE with no claim
    # (register 409), and a process that died after DONE (register 1633).
    # POSIX: gui-test.cmd is the Windows launcher, and its turn is below
    add_test(NAME GuiTestVerdict_tests_run
             COMMAND bash ${CMAKE_CURRENT_SOURCE_DIR}/scripts/gui_test_verdict_test.sh)
    # ... and that it empties a row's own folder before the run, that one
    # only, and follows no link out of it (register 1057), on the same stand-in
    add_test(NAME GuiTestEmptiesItsFolder_tests_run
             COMMAND bash ${CMAKE_CURRENT_SOURCE_DIR}/scripts/gui_test_empties_test.sh)
else()
    # The same verdicts of gui-test.cmd (register 1633)
    add_test(NAME GuiTestVerdict_tests_run
             COMMAND ${Python3_EXECUTABLE}
                     ${CMAKE_CURRENT_SOURCE_DIR}/scripts/gui_test_verdict_cmd_test.py)
endif()
# The build tree's TechDraw templates, hatch patterns and symbols are the
# source's after any build, not only after TechDraw's library relinks (600):
# reads files, runs nothing
if(BUILD_TECHDRAW)
    add_test(NAME TdResourcesInBuild_tests_run
             COMMAND ${Python3_EXECUTABLE}
                     ${CMAKE_CURRENT_SOURCE_DIR}/scripts/td_resources_in_build_test.py
                     ${CMAKE_SOURCE_DIR}/src/Mod/TechDraw
                     ${CMAKE_BINARY_DIR}/${CMAKE_INSTALL_DATADIR}/Mod/TechDraw)
endif()
# The no-non-ASCII post-commit hook (scripts/strip-nonascii.py through
# scripts/post-commit-hook.sh), installed in scratch repos: it cleans a new
# line and message, keeps old text git reports as added, and stands down for
# every commit git replays -- cherry-pick, revert, rebase, --continue too
# (register 533)
add_test(NAME StripNonasciiHook_tests_run
         COMMAND ${Python3_EXECUTABLE}
                 ${CMAKE_CURRENT_SOURCE_DIR}/scripts/strip_nonascii_hook_test.py)
# Every shipped TechDraw template's text fits its cell at the size it asks for:
# no text across a line or over another text, drawn as the page draws it
# (578/599). Offscreen, the built templates in TechDraw's own fonts; no GUI.
if(BUILD_TECHDRAW)
    add_test(NAME TdTemplateTextFits_tests_run
             COMMAND ${Python3_EXECUTABLE}
                     ${CMAKE_CURRENT_SOURCE_DIR}/scripts/td_template_text_fit_test.py
                     ${CMAKE_BINARY_DIR}/${CMAKE_INSTALL_DATADIR}/Mod/TechDraw/Templates
                     ${CMAKE_BINARY_DIR}/${CMAKE_INSTALL_DATADIR}/Mod/TechDraw/Resources/fonts)
    set_tests_properties(TdTemplateTextFits_tests_run PROPERTIES
                         ENVIRONMENT "QT_QPA_PLATFORM=offscreen" TIMEOUT 300)
endif()
# A finished guest wheel of the sandbox holds no path of the box that built
# it: the check of sandboxSourceStamp.py on made wheels, and on the ones this
# build has staged (997). Reads files, runs nothing of the program
add_test(NAME GuestWheelNoBuildPath_tests_run
         COMMAND ${Python3_EXECUTABLE}
                 ${CMAKE_CURRENT_SOURCE_DIR}/scripts/guest_wheel_no_build_path_test.py
                 ${CMAKE_SOURCE_DIR}/src/Tools/bindings/sandboxSourceStamp.py
                 ${CMAKE_BINARY_DIR}/${CMAKE_INSTALL_DATADIR}/Pyodide/wheels)
# The browser GUI tests' stale-viewer check (scripts/wasm-viewer-source.py),
# on a git tree of its own: builds nothing, runs no browser
add_test(NAME WasmViewerSource_tests_run
         COMMAND ${Python3_EXECUTABLE}
                 ${CMAKE_CURRENT_SOURCE_DIR}/scripts/wasm_viewer_source_test.py)
# No tracked document carries its history, which holds the folder it was saved
# in, and none of ours a full path in its own text (register 1001). Reads the
# source tree; runs no program
add_test(NAME DocumentsHoldNoHistory_tests_run
         COMMAND ${Python3_EXECUTABLE}
                 ${CMAKE_CURRENT_SOURCE_DIR}/scripts/documents_hold_no_history_test.py
                 ${CMAKE_SOURCE_DIR})
# The translation tools of src/Tools (updatets.py, tsmerge.py, tscheck.py) on
# tiny .ts files in a temporary folder: own translations kept, broken ones
# refused, the file's shape kept, no asked-for text dropped. Starts no FreeCAD;
# the rows that need lupdate say so when it is not on PATH
add_test(NAME TranslationTools_tests_run
         COMMAND ${Python3_EXECUTABLE}
                 ${CMAKE_CURRENT_SOURCE_DIR}/scripts/translation_tools_test.py)
# The guard's profile check, tested on a folder of the build tree: the run
# that writes it must fail (WILL_FAIL), the one that does not must pass.
add_executable(ProfileGuardSelfTest_tests_run ${CMAKE_CURRENT_SOURCE_DIR}/src/ProfileGuardSelfTest.cpp)
target_link_libraries(ProfileGuardSelfTest_tests_run gtest_main)
add_test(NAME ProfileGuardSelfTest_writes_tests_run
         COMMAND ProfileGuardSelfTest_tests_run --gtest_filter=ProfileGuardSelfTest.writesTheWatchedProfile)
add_test(NAME ProfileGuardSelfTest_leaves_tests_run
         COMMAND ProfileGuardSelfTest_tests_run --gtest_filter=ProfileGuardSelfTest.leavesTheWatchedProfileAlone)
# A folder each: ctest runs the two at once, and the first writing a folder
# the second watched failed the second (the mini's integ-1 run, 2026-11-30)
set_tests_properties(ProfileGuardSelfTest_writes_tests_run PROPERTIES ENVIRONMENT
                     "FC_TEST_PROFILE_DIR=${CMAKE_CURRENT_BINARY_DIR}/profile-guard-selftest-writes")
set_tests_properties(ProfileGuardSelfTest_leaves_tests_run PROPERTIES ENVIRONMENT
                     "FC_TEST_PROFILE_DIR=${CMAKE_CURRENT_BINARY_DIR}/profile-guard-selftest-leaves")
set_tests_properties(ProfileGuardSelfTest_writes_tests_run PROPERTIES WILL_FAIL TRUE)
# The default TIMEOUT of a test row that sets none: every add_test() row in
# this tree (fc_default_test_timeout at the end of this file) and the cases
# gtest_discover_tests() expands below. A hung test otherwise held the run
# until somebody stopped it (register 630: 7.5 h in process exit).
set(FC_GTEST_TIMEOUT 600)
add_subdirectory(src)

target_include_directories(Tests_run PUBLIC
    # the vendored nlohmann: exported App signatures (ExpressionImageBridge.h)
    # mangle its ABI namespace, and the conda env carries a different version
    ${CMAKE_SOURCE_DIR}/src/3rdParty/json/single_include
    ${Python3_INCLUDE_DIRS}
    ${XercesC_INCLUDE_DIRS}
)
target_link_libraries(Tests_run
    gtest_main
    gmock_main
    ${Google_Tests_LIBS}
    FreeCADApp
)

# A save where the history cannot be written, the test of what the user is
# told then (tests/src/App/NoLongPaths.cpp). Without the longPathAware
# manifest, so that on Windows a deep temp folder fails whatever the
# machine's LongPathsEnabled says; elsewhere the test takes the history
# folder's write permission away instead.
add_executable(NoLongPaths_tests_run ${CMAKE_CURRENT_SOURCE_DIR}/src/App/NoLongPaths.cpp)
target_include_directories(NoLongPaths_tests_run PUBLIC
    ${CMAKE_SOURCE_DIR}/src/3rdParty/json/single_include
    ${Python3_INCLUDE_DIRS}
    ${XercesC_INCLUDE_DIRS}
)
target_link_libraries(NoLongPaths_tests_run gtest_main ${Google_Tests_LIBS} FreeCADApp)
add_test(NAME NoLongPaths_tests_run COMMAND NoLongPaths_tests_run)

set(FC_TESTS_CARRY_DLL_PATH OFF)
if(WIN32 AND CMAKE_VERSION VERSION_GREATER_EQUAL 3.29)
    # 3.29 for TEST_LAUNCHER; 3.28 for set_property(TEST ... DIRECTORY) and
    # 3.27 for TARGET_RUNTIME_DLL_DIRS. The project itself asks for 3.16, so an
    # older cmake keeps what it had: the tests build, and running them needs
    # the DLL directories put on PATH by hand.
    set(FC_TESTS_CARRY_DLL_PATH ON)
endif()

if(FC_TESTS_CARRY_DLL_PATH)
    # Windows has no rpath. A test exe finds FreeCADApp.dll in the build's bin,
    # and Part.pyd under Mod/Part, only through PATH -- and without them it
    # dies at load with 0xc0000135, which ctest reports as an abnormal exit
    # with no output, so it reads as the test crashing rather than as the
    # loader never getting there. PRE_TEST discovery hits it first, and one
    # failed discovery aborts the whole run: `ctest` could not run a single
    # case on Windows before this.
    #
    # TARGET_RUNTIME_DLL_DIRS is every directory the target's own dependencies
    # live in, so each test gets exactly what it links and there is no list to
    # keep up to date here. It reaches the tests two different ways, because
    # the two kinds of test here consume it differently:
    #
    # - The suites registered with add_test() take it as the test property
    #   ENVIRONMENT_MODIFICATION, one `PATH=path_list_prepend:` entry per
    #   directory. The separator is $<SEMICOLON> rather than an escaped `\;`
    #   because the property is written into CTestTestfile.cmake as a bracket
    #   argument, where a backslash is literal -- and ctest then reads the
    #   whole thing as one modification, prepending `PATH=path_list_prepend:`
    #   to PATH as if it were a directory.
    #
    # - The six that gtest_discover_tests() expands need the PATH before that,
    #   for the discovery run itself, and only TEST_LAUNCHER (CMake 3.29)
    #   prefixes that command. It is passed one `--modify` per directory for
    #   the same reason: GoogleTest carries the launcher as a CMake list, and
    #   a semicolon inside one argument would come back as the next argument.
    #   The same launcher then prefixes every case it discovers.
    #
    # Do not merge the two: a launcher on an add_test() target arrives as ONE
    # argument, semicolons and all -- which prepends `--modify` and the rest to
    # PATH as if they were directories, and leaves the real ones out.
    set(_fc_test_dll_path
        "PATH=path_list_prepend:$<JOIN:$<TARGET_RUNTIME_DLL_DIRS:@target@>,$<SEMICOLON>PATH=path_list_prepend:>")

    function(fc_add_test_dll_path dir)
        get_property(_tests DIRECTORY ${dir} PROPERTY TESTS)
        foreach(_test IN LISTS _tests)
            # The test names here are their target's, and a discovered suite's
            # placeholder (<target>_NOT_BUILT) names no target.
            if(TARGET ${_test})
                string(REPLACE "@target@" "${_test}" _mods "${_fc_test_dll_path}")
                set_property(TEST ${_test} DIRECTORY ${dir}
                             APPEND PROPERTY ENVIRONMENT_MODIFICATION "${_mods}")
            endif()
        endforeach()
        get_property(_subdirs DIRECTORY ${dir} PROPERTY SUBDIRECTORIES)
        foreach(_subdir IN LISTS _subdirs)
            fc_add_test_dll_path(${_subdir})
        endforeach()
    endfunction()

    # The discovered suites, before gtest_discover_tests() below: the module
    # reads TEST_LAUNCHER when it is called, not when the build is generated,
    # so a property set afterwards would reach the tests and not the discovery.
    foreach(exe ${TestExecutables})
        set_property(TARGET ${exe} PROPERTY TEST_LAUNCHER
            ${CMAKE_COMMAND} -E env --modify
            "PATH=path_list_prepend:$<JOIN:$<TARGET_RUNTIME_DLL_DIRS:${exe}>,\;--modify\;PATH=path_list_prepend:>"
            --)
    endforeach()
endif()

include(GoogleTest)
# discovers tests by asking the compiled test executable to enumerate its tests
set(CMAKE_GTEST_DISCOVER_TESTS_DISCOVERY_MODE PRE_TEST)

# PRE_TEST: the listing runs when ctest starts, not at build time, and only
# for an executable newer than its cached list. It is bounded by the module's
# DISCOVERY_TIMEOUT, 5 s per executable, left at the default: a listing that
# hangs is killed then, and ctest stops with "Error running test executable"
# and the timeout rather than waiting. The cases themselves get
# FC_GTEST_TIMEOUT: a discovered case has no way to set a TIMEOUT of its own.
foreach (exe ${TestExecutables})
    gtest_discover_tests(${exe} PROPERTIES TIMEOUT ${FC_GTEST_TIMEOUT})
endforeach()

# The pixel-drawing tests (tests/render/CMakeLists.txt): the offscreen
# vg smokes in the default run, the golden capture sets behind the
# "render-heavy" label. Kept in a directory of its own because they are
# driven scripts rather than gtest binaries, and because their reference
# images are a separate repository.
add_subdirectory(render)

# The GUI tests (tests/gui/CMakeLists.txt): FreeCAD-driven scripts that
# need the whole application on a display, judged by what they write.
add_subdirectory(gui)

# Every GUI row keeps the GUI lock's keys (FC_BUILD, GT_LOCK_WAIT,
# GT_HELD_EXIT=77, SKIP_RETURN_CODE 77): a row's own ENVIRONMENT set without
# APPEND replaced them. Reads ctest --show-only: runs no GUI. After the GUI
# rows, which say whether this tree registers any: where it registers none
# (Windows, whose GUI tests run through scripts/gui-test-suite.py, or a box
# without xvfb-run) the test skips, saying so; where it does, a list with no
# rows in it fails (register 572)
get_property(_fc_gui_rows GLOBAL PROPERTY FC_GUI_ROWS_REGISTERED)
if(_fc_gui_rows)
    set(_fc_gui_rows_expected rows)
else()
    set(_fc_gui_rows_expected no-rows)
endif()
add_test(NAME TestsGuiRowsKeepLockKeys_tests_run
         COMMAND ${Python3_EXECUTABLE}
                 ${CMAKE_CURRENT_SOURCE_DIR}/scripts/gui_rows_lock_keys_test.py
                 ${CMAKE_CTEST_COMMAND} ${CMAKE_BINARY_DIR} ${_fc_gui_rows_expected})
set_tests_properties(TestsGuiRowsKeepLockKeys_tests_run PROPERTIES SKIP_RETURN_CODE 77)
# The file of the GUI rows has a second reader, scripts/gui-test-suite.py: on
# Windows, where cmake registers none of them, and for
# scripts/gui-test-registered.py. It reads as many rows as the file registers,
# each with a script that is there, and where this tree has the rows, the ones
# cmake made of it (register 1058). Runs nothing
add_test(NAME TestsGuiSuiteReadsRows_tests_run
         COMMAND ${Python3_EXECUTABLE}
                 ${CMAKE_CURRENT_SOURCE_DIR}/scripts/gui_suite_reads_rows_test.py
                 ${CMAKE_CTEST_COMMAND} ${CMAKE_BINARY_DIR} ${_fc_gui_rows_expected})
# No GUI test reads the screen itself: on Windows, where they run on a hidden
# desktop, and on macOS that is the user's (registers 1269, 1666). Reads the
# scripts, runs none
add_test(NAME TestsGuiReadNoScreen_tests_run
         COMMAND ${Python3_EXECUTABLE}
                 ${CMAKE_CURRENT_SOURCE_DIR}/scripts/gui_tests_read_no_screen_test.py)

if(FC_TESTS_CARRY_DLL_PATH)
    # Last, so that every add_test() in the tree above has run.
    fc_add_test_dll_path(${CMAKE_CURRENT_SOURCE_DIR})
endif()

# FC_GTEST_TIMEOUT for every add_test() row in this tree -- here, tests/src,
# tests/render, tests/gui -- that sets no TIMEOUT of its own; a row's own is
# left alone. Last, for the same reason as the walker above. 3.28 for
# get_property/set_property(TEST ... DIRECTORY); the project asks for 3.16,
# and an older cmake keeps what it had: no default for these rows.
if(CMAKE_VERSION VERSION_GREATER_EQUAL 3.28)
    function(fc_default_test_timeout dir)
        get_property(_tests DIRECTORY ${dir} PROPERTY TESTS)
        foreach(_test IN LISTS _tests)
            get_property(_own TEST ${_test} DIRECTORY ${dir} PROPERTY TIMEOUT SET)
            if(NOT _own)
                set_property(TEST ${_test} DIRECTORY ${dir}
                             PROPERTY TIMEOUT ${FC_GTEST_TIMEOUT})
            endif()
        endforeach()
        get_property(_subdirs DIRECTORY ${dir} PROPERTY SUBDIRECTORIES)
        foreach(_subdir IN LISTS _subdirs)
            fc_default_test_timeout(${_subdir})
        endforeach()
    endfunction()
    fc_default_test_timeout(${CMAKE_CURRENT_SOURCE_DIR})
endif()
