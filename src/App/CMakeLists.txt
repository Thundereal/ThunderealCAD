if(WIN32)
    add_definitions(-DFCApp)
    # BOOST_ALL_DYN_LINK, not BOOST_DYN_LINK: the latter is not a Boost macro and
    # has never done anything. Boost only marks its symbols __declspec(dllimport)
    # when told it is being linked dynamically; without it, calls still resolve
    # through import thunks but *data* symbols do not, so linking against a shared
    # Boost fails on boost::program_options::arg and options_description::
    # m_default_line_length. Static-Boost builds (LibPack) never noticed.
    add_definitions(-DBOOST_ALL_DYN_LINK)
endif(WIN32)

if(FREECAD_RELEASE_SEH)
    add_definitions(-DHAVE_SEH)
endif(FREECAD_RELEASE_SEH)

# This causes some problems with the resource files to be found, especially with the StartPage
IF(RESOURCEDIR)
    add_definitions(-DRESOURCEDIR="${RESOURCEDIR}")
ENDIF(RESOURCEDIR)

IF(LIBRARYDIR)
    add_definitions(-DLIBRARYDIR="${LIBRARYDIR}")
ENDIF(LIBRARYDIR)

IF(DOCDIR)
    add_definitions(-DDOCDIR="${DOCDIR}")
ENDIF(DOCDIR)

#if you want to use the old DAG structure uncomment this line
# add_definitions(-DUSE_OLD_DAG)

# -----------------------------------------------------------------------------

#write relevant cmake variables to a file for later access with python. Exported are all variables
#starting with BUILD. As the variable only exists if the user set it to ON a dict is useless, we
#use a python list for export.
set(_vars "const char CMakeVariables[] =\"cmake = [")
set(_delim "")
get_cmake_property(_variableNames VARIABLES)
foreach (_variableName ${_variableNames})
    if (${_variableName})
        STRING(REGEX MATCH "^[_]?[^_]*" _prefix "${_variableName}_")
        if(${_prefix} STREQUAL "BUILD")
            STRING(REPLACE "\\" "\\\\" _name ${_variableName})
            set(_vars "${_vars}${_delim}\\n\"\n\"\\\"${_name}\\\"")
            set(_delim ",")
        endif()
    endif ()
endforeach()
set(_vars "${_vars}]\\n\" \n;")
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/CMakeScript.hh "${_vars}" )

fc_copy_file_if_different(
    "${CMAKE_CURRENT_BINARY_DIR}/CMakeScript.hh"
    "${CMAKE_CURRENT_BINARY_DIR}/CMakeScript.h"
)

# -----------------------------------------------------------------------------

include_directories(
    ${CMAKE_BINARY_DIR}
    ${CMAKE_BINARY_DIR}/src
    ${CMAKE_SOURCE_DIR}/src
    ${CMAKE_SOURCE_DIR}/src/3rdParty/json/single_include
    ${CMAKE_CURRENT_BINARY_DIR}
    ${Boost_INCLUDE_DIRS}
    ${PYTHON_INCLUDE_DIRS}
    ${XercesC_INCLUDE_DIRS}
    ${ZLIB_INCLUDE_DIR}
)

set(FreeCADApp_LIBS
    FreeCADBase
    ${Boost_LIBRARIES}
    ${ZLIB_LIBRARIES}
    fmt::fmt
)

include_directories(
    ${QtCore_INCLUDE_DIRS}
    ${QtXml_INCLUDE_DIRS}
    ${QtNetwork_INCLUDE_DIRS}
)
# QtNetwork: the local socket of the worker processes (WorkerPool.cpp)
list(APPEND FreeCADApp_LIBS
        ${QtCore_LIBRARIES}
        ${QtXml_LIBRARIES}
        ${QtNetwork_LIBRARIES}
        ${ZLIB_LIBRARIES}
)

# The transaction log's store (docs/TransactionLogJournal.md sec 13).
# 3.38: json_extract/json_valid built in (TransactionStoreSQLite.cpp reads
# object UIDs out of op metadata with them); upsert (3.24) and VACUUM INTO
# (3.27) come with it.
find_package(SQLite3 3.38 REQUIRED)
include_directories(${SQLite3_INCLUDE_DIRS})
list(APPEND FreeCADApp_LIBS ${SQLite3_LIBRARIES})

# The history a folder holds is brought up to date at a save by what changed
# since the last one (docs/TransactionLogJournal.md sec 38.9), which SQLite's
# session extension records. A library built without it -- conda-forge's
# has it on Linux and Windows -- makes every save copy the history whole.
include(CheckSymbolExists)
set(CMAKE_REQUIRED_INCLUDES ${SQLite3_INCLUDE_DIRS})
set(CMAKE_REQUIRED_LIBRARIES ${SQLite3_LIBRARIES})
set(CMAKE_REQUIRED_DEFINITIONS -DSQLITE_ENABLE_SESSION -DSQLITE_ENABLE_PREUPDATE_HOOK)
check_symbol_exists(sqlite3session_create "sqlite3.h" FC_SQLITE_HAS_SESSION)
unset(CMAKE_REQUIRED_INCLUDES)
unset(CMAKE_REQUIRED_LIBRARIES)
unset(CMAKE_REQUIRED_DEFINITIONS)
if(FC_SQLITE_HAS_SESSION)
    set_property(SOURCE TransactionStoreSQLite.cpp APPEND PROPERTY COMPILE_DEFINITIONS
                 FC_SQLITE_SESSION SQLITE_ENABLE_SESSION SQLITE_ENABLE_PREUPDATE_HOOK)
endif()

# zstd is optional and only used by the transaction-log measurement
# (TransactionMeasure.cpp, docs/TransactionLogJournal.md sec 15 phase 0), which
# compares it against zlib. Nothing is stored with it yet.
find_path(ZSTD_INCLUDE_DIR zstd.h)
find_library(ZSTD_LIBRARY NAMES zstd)
if(ZSTD_INCLUDE_DIR AND ZSTD_LIBRARY)
    include_directories(${ZSTD_INCLUDE_DIR})
    add_definitions(-DFC_HAVE_ZSTD)
    list(APPEND FreeCADApp_LIBS ${ZSTD_LIBRARY})
    message(STATUS "zstd found for TransactionMeasure: ${ZSTD_LIBRARY}")
else()
    message(STATUS "zstd not found; TransactionMeasure measures zlib only")
endif()

# The Python sandbox host seam (docs/ExpressionSandbox.md): ImageHost,
# the bridge, and whichever runtimes this build carries.  Host-only,
# never part of ExpressionCore.
if(BUILD_EXPR_IMAGE_HOST)
    if(NOT BUILD_EXPR_PYODIDE_HOST AND NOT BUILD_EXPR_WASI_RUNTIME)
        message(FATAL_ERROR "BUILD_EXPR_IMAGE_HOST is ON but no runtime is: "
                            "set BUILD_EXPR_PYODIDE_HOST (needs v8-embed; "
                            "docs/PyodideHost.md) or BUILD_EXPR_WASI_RUNTIME "
                            "(needs the wasmtime C API; docs/ExpressionImage.md)")
    endif()
    set(ExpressionImageHost_SRC ExpressionImageHost.cpp ExpressionImageBridge.cpp
                                ExpressionGuestProxy.cpp ExpressionImageRuntime.h)
    # Lets ExpressionEvaluator.cpp route evaluation into the image; every
    # other TU ignores it, and no header depends on it (no ABI edge).
    add_definitions(-DFC_EXPR_IMAGE_HOST)

    # The REFERENCE runtime (docs/SandboxNetwork.md sec 0): the wasm32-wasi
    # image under wasmtime, docs/ExpressionImage.md.  Off by default since
    # 2026-09-03; asked for explicitly, so a missing wasmtime is an error.
    if(BUILD_EXPR_WASI_RUNTIME)
        find_package(Wasmtime)
        if(NOT Wasmtime_FOUND)
            message(FATAL_ERROR "BUILD_EXPR_WASI_RUNTIME is ON but the wasmtime C "
                                "API was not found (set WASMTIME_CAPI_DIR; see "
                                "docs/ExpressionImage.md)")
        endif()
        list(APPEND ExpressionImageHost_SRC ExpressionWasmtimeRuntime.cpp)
        include_directories(${Wasmtime_INCLUDE_DIR})
        add_definitions(-DFC_EXPR_WASI_RUNTIME)
        list(APPEND FreeCADApp_LIBS Wasmtime::Wasmtime)

        # The release tarball's libwasmtime.so carries NO SONAME, so the link
        # records the bare file name and an installed FreeCAD finds it only if
        # a copy sits on its RPATH -- which is exactly the install libdir that
        # SET_BIN_DIR puts there.  A wasmtime that came from a package manager
        # is already inside the prefix (or in a system directory) and is a
        # dependency of the package instead, so bundling defaults off there.
        get_filename_component(_wasmtime_libdir "${Wasmtime_LIBRARY}" DIRECTORY)
        set(_wasmtime_bundle ON)
        foreach(_dir "${CMAKE_INSTALL_PREFIX}" /usr /lib /lib64)
            string(FIND "${_wasmtime_libdir}/" "${_dir}/" _at)
            if(_at EQUAL 0)
                set(_wasmtime_bundle OFF)
            endif()
        endforeach()
        option(FREECAD_BUNDLE_WASMTIME
               "Install a copy of libwasmtime beside FreeCAD's own libraries"
               ${_wasmtime_bundle})
        if(FREECAD_BUNDLE_WASMTIME)
            install(FILES ${Wasmtime_LIBRARY} DESTINATION ${CMAKE_INSTALL_LIBDIR})
        endif()

        # The image itself is cross-built by a SEPARATE project
        # (src/App/ExpressionImage, wasi-sdk + a wasm CPython), so a host build
        # can only install one that already exists.  Point
        # FREECAD_EXPR_IMAGE_DIR at that project's install/stage tree; with it
        # unset the build is fine and the sandbox is simply unavailable at run
        # time, which ExpressionImageHost.cpp reports and degrades from.
        if(FREECAD_EXPR_IMAGE_DIR)
            if(NOT EXISTS "${FREECAD_EXPR_IMAGE_DIR}/fcx_image.wasm")
                message(FATAL_ERROR "FREECAD_EXPR_IMAGE_DIR has no fcx_image.wasm: "
                                    "${FREECAD_EXPR_IMAGE_DIR}")
            endif()
            install(FILES ${FREECAD_EXPR_IMAGE_DIR}/fcx_image.wasm
                    DESTINATION ${CMAKE_INSTALL_DATADIR}/Fcx)
            install(DIRECTORY ${FREECAD_EXPR_IMAGE_DIR}/Lib
                    DESTINATION ${CMAKE_INSTALL_DATADIR}/Fcx)
            # ... and mirrored into the build tree beside the other data, the
            # way fc_copy_sources does it for module resources, so a build
            # directory resolves the image through the SAME code path an
            # installed FreeCAD uses instead of needing a preference set.
            set(_fcx_data ${CMAKE_BINARY_DIR}/${CMAKE_INSTALL_DATADIR}/Fcx)
            if(CMAKE_VERSION VERSION_LESS 3.26)
                set(_fcx_copy copy_directory)
            else()
                set(_fcx_copy copy_directory_if_different)
            endif()
            add_custom_target(fcx_image_data ALL
                COMMAND ${CMAKE_COMMAND} -E ${_fcx_copy}
                        ${FREECAD_EXPR_IMAGE_DIR} ${_fcx_data}
                COMMENT "Staging the reference sandbox image into the build tree")
        endif()
    endif()

    # The closed bridge member table, generated from the <Sandbox tier=.../>
    # annotations in the binding XMLs (docs/ExpressionSandbox.md sec 7.5).
    # The image build runs the same script for its facade classes, so both
    # sides of the boundary always agree.
    set(FCX_DISPATCH_INC ${CMAKE_CURRENT_BINARY_DIR}/FcxDispatch.inc)
    set(FCX_SANDBOX_GEN ${CMAKE_SOURCE_DIR}/src/Tools/bindings/generateSandboxFacades.py)
    # Same order-only-dep scoping as the binding generators below: the
    # command needs only python and its listed inputs.
    set(CMAKE_ADD_CUSTOM_COMMAND_DEPENDS_EXPLICIT_ONLY ON)
    # The annotated XML list is the generator's own (ANNOTATED_XMLS),
    # asked for at configure time so the dependency list cannot drift
    # from what the generator reads (49 files as of G1 step 5).
    execute_process(
        COMMAND ${PYTHON_EXECUTABLE} ${FCX_SANDBOX_GEN} --list-xmls
        OUTPUT_VARIABLE _fcx_annotated_xmls
        OUTPUT_STRIP_TRAILING_WHITESPACE
        RESULT_VARIABLE _fcx_list_rc)
    if(NOT _fcx_list_rc EQUAL 0)
        message(FATAL_ERROR "${FCX_SANDBOX_GEN} --list-xmls failed")
    endif()
    string(REPLACE "\n" ";" _fcx_annotated_xmls "${_fcx_annotated_xmls}")
    list(TRANSFORM _fcx_annotated_xmls PREPEND ${CMAKE_SOURCE_DIR}/)
    # A grown ANNOTATED_XMLS must reconfigure, or the new XML's edits
    # never regenerate the table (see ImageSources.cmake).
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS ${FCX_SANDBOX_GEN})
    add_custom_command(
        OUTPUT ${FCX_DISPATCH_INC}
        COMMAND ${PYTHON_EXECUTABLE} ${FCX_SANDBOX_GEN} --host-out ${FCX_DISPATCH_INC}
        DEPENDS ${FCX_SANDBOX_GEN} ${_fcx_annotated_xmls}
        COMMENT "Generating the expression sandbox dispatch table (FcxDispatch.inc)"
    )
    list(APPEND ExpressionImageHost_SRC ${FCX_DISPATCH_INC})
    set_source_files_properties(${FCX_DISPATCH_INC} PROPERTIES
        GENERATED TRUE HEADER_FILE_ONLY TRUE)

    # The stamp of the sources the guest is compiled from, compared with
    # the guest's own when it starts
    set(FC_SRC ${CMAKE_SOURCE_DIR}/src)
    include(${CMAKE_CURRENT_SOURCE_DIR}/ExpressionImage/ImageSources.cmake)
    fcx_add_sources_stamp(${PYTHON_EXECUTABLE})
    list(APPEND ExpressionImageHost_SRC ${FCX_SOURCES_INC})

    # THE runtime (docs/PyodideHost.md): pyodide on the bare V8 of
    # v8-embed, behind the same seam.  Its two JavaScript files -- the
    # Web-environment shim and the boot/call glue -- are compiled INTO the
    # library: the shim is the security policy, and a policy that can be
    # edited beside the program is not one.
    if(BUILD_EXPR_PYODIDE_HOST)
        find_package(v8-embed CONFIG REQUIRED)
        find_package(Threads REQUIRED)
        set(FCX_PYODIDE_DIR ${CMAKE_SOURCE_DIR}/src/App/PyodideHost)
        foreach(_js host_shim:PyodideShim pyodide_glue:PyodideGlue)
            string(REPLACE ":" ";" _pair ${_js})
            list(GET _pair 0 _file)
            list(GET _pair 1 _ident)
            add_custom_command(
                OUTPUT ${CMAKE_CURRENT_BINARY_DIR}/${_ident}.inc
                COMMAND ${PYTHON_EXECUTABLE} ${FCX_PYODIDE_DIR}/embed_js.py
                        ${FCX_PYODIDE_DIR}/${_file}.js
                        ${CMAKE_CURRENT_BINARY_DIR}/${_ident}.inc k${_ident}
                DEPENDS ${FCX_PYODIDE_DIR}/${_file}.js ${FCX_PYODIDE_DIR}/embed_js.py
                COMMENT "Embedding ${_file}.js into the pyodide runtime")
            list(APPEND ExpressionImageHost_SRC ${CMAKE_CURRENT_BINARY_DIR}/${_ident}.inc)
            set_source_files_properties(${CMAKE_CURRENT_BINARY_DIR}/${_ident}.inc PROPERTIES
                GENERATED TRUE HEADER_FILE_ONLY TRUE)
        endforeach()
        list(APPEND ExpressionImageHost_SRC ExpressionPyodideRuntime.cpp
                                            ExpressionPyodide.cpp ExpressionPyodide.h)
        add_definitions(-DFC_EXPR_PYODIDE_HOST)
        list(APPEND FreeCADApp_LIBS v8-embed::v8 Threads::Threads)

        # The fcx_image wheel -- FreeCAD's own guest, matched to this
        # build -- ships under <datadir>/Pyodide/wheels/ (one per pyodide
        # ABI tag); the pyodide runtime itself is what the bootstrap
        # installs per user (docs/PyodideHost.md sec 12).  Mirrored into
        # the build tree like the rest.
        # The same for the pivy wheel (Coin and pivy.coin compiled for
        # the guest, docs/Sandbox.md 7.10; FREECAD_PIVY_WHEEL): a compiled
        # bundled wheel the runtime loads with an fcx_image of its ABI.
        # And the third-party pure wheels the forms need (ipywidgets
        # and traitlets, docs/Sandbox.md 7.3; FREECAD_BUNDLED_WHEELS, a
        # list): bundled the same way, one target each.
        set(_fcx_wheel_data ${CMAKE_BINARY_DIR}/${CMAKE_INSTALL_DATADIR}/Pyodide/wheels)
        # The guest from this box's own cross tree, built here (below): the
        # tree FREECAD_PYODIDE_GUEST_BUILD names, or the one whose dist/ the
        # FREECAD_FCX_IMAGE_WHEEL of a dev box points into. A wheel named
        # from anywhere else is shipped as it is.
        set(_guest "")
        if(FREECAD_FCX_IMAGE_WHEEL)
            get_filename_component(_wheel_dir "${FREECAD_FCX_IMAGE_WHEEL}" DIRECTORY)
            get_filename_component(_wheel_tree "${_wheel_dir}" DIRECTORY)
            get_filename_component(_wheel_dir_name "${_wheel_dir}" NAME)
            if(_wheel_dir_name STREQUAL "dist" AND EXISTS "${_wheel_tree}/CMakeCache.txt")
                file(STRINGS "${_wheel_tree}/CMakeCache.txt" _is_guest REGEX "^CMAKE_PROJECT_NAME:STATIC=FCPyodideGuest$")
                if(_is_guest)
                    set(_guest "${_wheel_tree}")
                endif()
            endif()
        elseif(FREECAD_PYODIDE_GUEST_BUILD)
            set(_guest "${FREECAD_PYODIDE_GUEST_BUILD}")
        endif()
        set(_fcx_wheels "")
        set(_wheel_vars FREECAD_PIVY_WHEEL)
        if(NOT _guest)
            list(PREPEND _wheel_vars FREECAD_FCX_IMAGE_WHEEL)
        endif()
        foreach(_wheel_var ${_wheel_vars})
            if(${_wheel_var})
                list(APPEND _fcx_wheels "${${_wheel_var}}")
            endif()
        endforeach()
        foreach(_wheel ${FREECAD_BUNDLED_WHEELS})
            list(APPEND _fcx_wheels "${_wheel}")
        endforeach()
        foreach(_wheel ${_fcx_wheels})
            if(NOT EXISTS "${_wheel}")
                message(FATAL_ERROR "bundled wheel does not exist: ${_wheel}")
            endif()
            install(FILES ${_wheel} DESTINATION ${CMAKE_INSTALL_DATADIR}/Pyodide/wheels)
            get_filename_component(_fcx_wheel_name "${_wheel}" NAME)
            # A guest that is shipped as it is must be of these sources:
            # formulas may give other results in it than the program's
            set(_fcx_wheel_check "")
            set(_fcx_wheel_deps "")
            if(_fcx_wheel_name MATCHES "^fcx_image-")
                set(_fcx_check_mode --check)
                if(FREECAD_FCX_IMAGE_WHEEL_OTHER_SOURCES)
                    set(_fcx_check_mode --check-warn)
                endif()
                set(_fcx_wheel_check COMMAND ${PYTHON_EXECUTABLE} ${FCX_STAMP_TOOL}
                                     ${_fcx_check_mode} ${_wheel} ${FCX_STAMP_SRCS})
                set(_fcx_wheel_deps ${FCX_STAMP_TOOL} ${FCX_SOURCES_INC})
            endif()
            add_custom_command(
                OUTPUT ${_fcx_wheel_data}/${_fcx_wheel_name}
                ${_fcx_wheel_check}
                COMMAND ${CMAKE_COMMAND} -E copy_if_different
                        ${_wheel} ${_fcx_wheel_data}/${_fcx_wheel_name}
                DEPENDS ${_wheel} ${_fcx_wheel_deps}
                COMMENT "Mirroring ${_fcx_wheel_name} into the build tree")
            string(REGEX REPLACE "-.*" "" _wheel_target "${_fcx_wheel_name}")
            add_custom_target(${_wheel_target}_wheel ALL DEPENDS ${_fcx_wheel_data}/${_fcx_wheel_name})
        endforeach()

        # The guest from this box's own cross tree. Its build is driven from
        # here on EVERY build
        # -- the guest tree tracks its own sources and the generated headers it
        # reads, so it is a no-op until the sandbox surface changes -- and the
        # wheel is copied in when it differs. Before this, the guest was built
        # and copied in by hand, and a box that forgot ran a stale guest whose
        # surface stamp no longer matched the host's.
        if(_guest)
            if(NOT EXISTS "${_guest}/CMakeCache.txt")
                message(FATAL_ERROR "FREECAD_PYODIDE_GUEST_BUILD is not a configured build tree: ${_guest}")
            endif()
            load_cache(${_guest} READ_WITH_PREFIX _guest_
                       FCX_IMAGE_VERSION PYODIDE_ABI PYODIDE_PLATFORM FREECAD_GENERATED_DIR)
            if(NOT _guest_FCX_IMAGE_VERSION OR NOT _guest_PYODIDE_ABI OR NOT _guest_PYODIDE_PLATFORM)
                message(FATAL_ERROR "FREECAD_PYODIDE_GUEST_BUILD is not a build tree of "
                                    "src/App/PyodideHost/guest: ${_guest}")
            endif()
            get_filename_component(_guest_gen "${_guest_FREECAD_GENERATED_DIR}" REALPATH)
            get_filename_component(_this_gen "${CMAKE_BINARY_DIR}/src" REALPATH)
            if(NOT _guest_gen STREQUAL _this_gen)
                message(WARNING "The guest tree ${_guest} reads the generated headers of "
                                "${_guest_FREECAD_GENERATED_DIR}, not of this build "
                                "(${CMAKE_BINARY_DIR}/src): the wheel it stages follows that tree")
            endif()
            set(_guest_wheel_name fcx_image-${_guest_FCX_IMAGE_VERSION}-${_guest_PYODIDE_ABI}-${_guest_PYODIDE_ABI}-${_guest_PYODIDE_PLATFORM}.whl)
            set(_guest_jobs "")
            if(FREECAD_PYODIDE_GUEST_JOBS)
                set(_guest_jobs --parallel ${FREECAD_PYODIDE_GUEST_JOBS})
            endif()
            # A cross build: the host flags an activated conda env exports
            # (-march, -isystem <prefix>/include) must never reach emcc, should
            # the guest tree configure itself again (docs/DevEnvironment.md).
            add_custom_target(PyodideGuestWheel ALL
                COMMAND ${CMAKE_COMMAND} -E env --unset=CFLAGS --unset=CXXFLAGS
                        --unset=CPPFLAGS --unset=LDFLAGS
                        ${CMAKE_COMMAND} --build ${_guest} ${_guest_jobs}
                COMMAND ${CMAKE_COMMAND} -E copy_if_different
                        ${_guest}/dist/${_guest_wheel_name} ${_fcx_wheel_data}/${_guest_wheel_name}
                BYPRODUCTS ${_fcx_wheel_data}/${_guest_wheel_name}
                COMMENT "Building the pyodide guest in ${_guest} and staging ${_guest_wheel_name}"
                USES_TERMINAL
                VERBATIM)
            # the guest compiles against this build's generated binding headers
            add_dependencies(PyodideGuestWheel FreeCADApp)
            install(FILES ${_fcx_wheel_data}/${_guest_wheel_name}
                    DESTINATION ${CMAKE_INSTALL_DATADIR}/Pyodide/wheels)
            if(FREECAD_PYODIDE_DIR)
                file(GLOB _shadowing ${FREECAD_PYODIDE_DIR}/fcx_image-*.whl)
                if(_shadowing)
                    message(WARNING "FREECAD_PYODIDE_DIR holds ${_shadowing}: a guest wheel beside "
                                    "the runtime is preferred to the one staged from "
                                    "${_guest}. Remove it from there.")
                endif()
            endif()
        endif()

        # The guest side of the forms (docs/Sandbox.md 7.3): the `comm`
        # shim over the bridge and the IPython stand-in, packed as the
        # fcx_widgets wheel from src/App/ExpressionImage/widgets.
        set(_fcx_widgets_src ${CMAKE_CURRENT_SOURCE_DIR}/ExpressionImage/widgets)
        file(GLOB_RECURSE _fcx_widgets_files ${_fcx_widgets_src}/*.py)
        set(_fcx_widgets_wheel ${_fcx_wheel_data}/fcx_widgets-${PACKAGE_VERSION}-py3-none-any.whl)
        add_custom_command(
            OUTPUT ${_fcx_widgets_wheel}
            COMMAND ${PYTHON_EXECUTABLE} ${CMAKE_SOURCE_DIR}/src/Tools/bindings/packSandboxWheel.py
                    --name fcx_widgets --version ${PACKAGE_VERSION}
                    --out-dir ${_fcx_wheel_data}
                    --root ${_fcx_widgets_src}
                    --add ${_fcx_widgets_src}=.
            DEPENDS ${CMAKE_SOURCE_DIR}/src/Tools/bindings/packSandboxWheel.py ${_fcx_widgets_files}
            COMMENT "Packing the guest comm shim as the fcx_widgets sandbox wheel")
        add_custom_target(WidgetsSandboxWheel ALL DEPENDS ${_fcx_widgets_wheel})
        install(FILES ${_fcx_widgets_wheel} DESTINATION ${CMAKE_INSTALL_DATADIR}/Pyodide/wheels)

        # The same models as one JSON table (docs/Sandbox.md 7.18 (c)):
        # the classes, their q_ traits with types and defaults, the
        # signals and the Qt-class map, for a backend that renders the
        # models outside the guest (the DOM tier of docs/ThinClient.md).
        # Read with `ast`, so no ipywidgets is needed on this Python.
        set(_fcx_models_json ${CMAKE_BINARY_DIR}/${CMAKE_INSTALL_DATADIR}/Pyodide/widget-models.json)
        add_custom_command(
            OUTPUT ${_fcx_models_json}
            COMMAND ${PYTHON_EXECUTABLE} ${CMAKE_SOURCE_DIR}/src/Tools/bindings/dumpWidgetModels.py
                    --root ${_fcx_widgets_src}/freecad/widgets
                    --out ${_fcx_models_json}
            DEPENDS ${CMAKE_SOURCE_DIR}/src/Tools/bindings/dumpWidgetModels.py
                    ${_fcx_widgets_src}/freecad/widgets/models.py
                    ${_fcx_widgets_src}/freecad/widgets/items.py
            COMMENT "Dumping the guest widget models as widget-models.json")
        add_custom_target(WidgetModelsJson ALL DEPENDS ${_fcx_models_json})
        install(FILES ${_fcx_models_json} DESTINATION ${CMAKE_INSTALL_DATADIR}/Pyodide)

        # A whole pyodide distribution (pyodide.js, pyodide.asm.*,
        # python_stdlib.zip, pyodide-lock.json, wheels) bundled as
        # <datadir>/Pyodide: what a dev tree does with the npm directory
        # (the wheel dropped in beside the runtime), and what a package
        # may choose to do instead of relying on the bootstrap.
        if(FREECAD_PYODIDE_DIR)
            if(NOT EXISTS "${FREECAD_PYODIDE_DIR}/pyodide.js")
                message(FATAL_ERROR "FREECAD_PYODIDE_DIR has no pyodide.js: ${FREECAD_PYODIDE_DIR}")
            endif()
            install(DIRECTORY ${FREECAD_PYODIDE_DIR}/
                    DESTINATION ${CMAKE_INSTALL_DATADIR}/Pyodide)
            set(_pyodide_data ${CMAKE_BINARY_DIR}/${CMAKE_INSTALL_DATADIR}/Pyodide)
            # The mirror is what a dev-tree FreeCAD boots from, so it must
            # follow the guest wheel too, not only pyodide.js: a rebuilt
            # fcx_image wheel copied beside the runtime used to sit unseen
            # while the mirror kept serving the previous one.
            file(GLOB _pyodide_wheels ${FREECAD_PYODIDE_DIR}/fcx_image-*.whl)
            add_custom_command(
                OUTPUT ${_pyodide_data}/pyodide.js
                COMMAND ${CMAKE_COMMAND} -E copy_directory
                        ${FREECAD_PYODIDE_DIR} ${_pyodide_data}
                COMMAND ${CMAKE_COMMAND} -E touch ${_pyodide_data}/pyodide.js
                DEPENDS ${FREECAD_PYODIDE_DIR}/pyodide.js ${_pyodide_wheels}
                COMMENT "Mirroring the pyodide distribution into the build tree")
            # The packages the mirror carries (FREECAD_PYODIDE_PACKAGES, with
            # what they depend on): the wheels the lock names, beside the
            # runtime, where the package tests install them from
            # (SandboxPyodide, ExpressionPyodideOfferTest). An npm pyodide
            # holds none of them, and those tests skipped on every box whose
            # runtime came from one.
            set(_pyodide_package_files "")
            if(FREECAD_PYODIDE_PACKAGES)
                set(_lock_path ${FREECAD_PYODIDE_DIR}/pyodide-lock.json)
                if(NOT EXISTS "${_lock_path}")
                    message(FATAL_ERROR "FREECAD_PYODIDE_DIR has no pyodide-lock.json: ${FREECAD_PYODIDE_DIR}")
                endif()
                file(READ ${_lock_path} _lock)
                # the names and hashes are read here: a new lock reconfigures
                set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
                             ${_lock_path} ${FREECAD_PYODIDE_DIR}/package.json)
                set(_pkg_url "${FREECAD_PYODIDE_PACKAGE_URL}")
                if(NOT _pkg_url)
                    file(READ ${FREECAD_PYODIDE_DIR}/package.json _pkg_json)
                    string(JSON _pyodide_version GET "${_pkg_json}" version)
                    set(_pkg_url "https://cdn.jsdelivr.net/pyodide/v${_pyodide_version}/full/")
                endif()
                set(_pkg_downloads "${FREECAD_PYODIDE_DOWNLOADS}")
                if(NOT _pkg_downloads)
                    set(_pkg_downloads ${CMAKE_BINARY_DIR}/pyodide-downloads)
                endif()
                set(_pkg_todo ${FREECAD_PYODIDE_PACKAGES})
                set(_pkg_done "")
                while(_pkg_todo)
                    list(POP_FRONT _pkg_todo _pkg)
                    if(_pkg IN_LIST _pkg_done)
                        continue()
                    endif()
                    list(APPEND _pkg_done ${_pkg})
                    string(JSON _pkg_file ERROR_VARIABLE _pkg_err GET "${_lock}" packages ${_pkg} file_name)
                    if(_pkg_err)
                        message(FATAL_ERROR "FREECAD_PYODIDE_PACKAGES: ${_pkg} is not in ${_lock_path}")
                    endif()
                    string(JSON _pkg_sha GET "${_lock}" packages ${_pkg} sha256)
                    string(JSON _n_deps LENGTH "${_lock}" packages ${_pkg} depends)
                    if(_n_deps GREATER 0)
                        math(EXPR _last "${_n_deps} - 1")
                        foreach(_i RANGE ${_last})
                            string(JSON _dep GET "${_lock}" packages ${_pkg} depends ${_i})
                            list(APPEND _pkg_todo ${_dep})
                        endforeach()
                    endif()
                    add_custom_command(
                        OUTPUT ${_pyodide_data}/${_pkg_file}
                        COMMAND ${CMAKE_COMMAND} -DFILE=${_pkg_file} -DSHA256=${_pkg_sha}
                                -DSOURCE=${FREECAD_PYODIDE_DIR} -DDOWNLOADS=${_pkg_downloads}
                                -DURL=${_pkg_url} -DDEST=${_pyodide_data}
                                -P ${FCX_PYODIDE_DIR}/stage_package.cmake
                        DEPENDS ${_lock_path} ${FCX_PYODIDE_DIR}/stage_package.cmake
                        COMMENT "Staging the pyodide package ${_pkg_file} into the build tree"
                        VERBATIM)
                    list(APPEND _pyodide_package_files ${_pyodide_data}/${_pkg_file})
                    if(NOT EXISTS ${FREECAD_PYODIDE_DIR}/${_pkg_file})
                        install(FILES ${_pyodide_data}/${_pkg_file}
                                DESTINATION ${CMAKE_INSTALL_DATADIR}/Pyodide)
                    endif()
                endwhile()
            endif()
            add_custom_target(PyodideData ALL DEPENDS ${_pyodide_data}/pyodide.js ${_pyodide_package_files})
        elseif(NOT EXISTS ${CMAKE_BINARY_DIR}/${CMAKE_INSTALL_DATADIR}/Pyodide/pyodide.asm.wasm)
            # The tests boot the staged runtime and never the account's own
            # (tests/src/App/InitApplication.h): with none here the suites
            # that evaluate in the guest skip (tests/src/App/SandboxGuest.h).
            # A standard build on our boxes stages one (docs/Testing.md), so
            # this is a warning, with the count. Nothing is fetched at
            # configure time.
            set(_sandbox_skip "the sandbox suites")
            set(_sandbox_src ${CMAKE_SOURCE_DIR}/tests/src/App/ExpressionImageHost.cpp)
            if(ENABLE_DEVELOPER_TESTS AND EXISTS ${_sandbox_src})
                # Every fixture there is built on ExpressionImageHostTest;
                # the benches are disabled. Plus ExpressionPyodideOfferTest.
                file(STRINGS ${_sandbox_src} _sandbox_cases REGEX "^TEST_F\\(Expression")
                list(FILTER _sandbox_cases EXCLUDE REGEX "^TEST_F\\(ExpressionImageBenchTest")
                set(_sandbox_suites ExpressionPyodideOfferTest)
                foreach(_case ${_sandbox_cases})
                    string(REGEX REPLACE "^TEST_F\\(([A-Za-z0-9_]+).*" "\\1" _suite "${_case}")
                    list(APPEND _sandbox_suites ${_suite})
                endforeach()
                list(REMOVE_DUPLICATES _sandbox_suites)
                list(LENGTH _sandbox_suites _n_suites)
                list(LENGTH _sandbox_cases _n_cases)
                math(EXPR _n_cases "${_n_cases} + 1")
                set(_sandbox_skip "${_n_suites} sandbox suites (${_n_cases} tests)")
            endif()
            message(WARNING "No pyodide runtime staged in ${CMAKE_BINARY_DIR}/${CMAKE_INSTALL_DATADIR}/Pyodide: "
                            "${_sandbox_skip} will skip. Set FREECAD_PYODIDE_DIR to a pyodide distribution "
                            "to stage one (docs/Testing.md, \"The sandbox runtime\").")
        endif()
    endif()
    set(CMAKE_ADD_CUSTOM_COMMAND_DEPENDS_EXPLICIT_ONLY OFF)
else()
    set(ExpressionImageHost_SRC)
endif()

# The binding generators need only python and the .xml (their DEPENDS are
# complete), but CMake still gives their custom commands order-only deps on
# the WHOLE dependency closure of the target they attach to (FreeCADApp).
# With the ExpressionCore object library in that closure, and ExpressionCore
# TUs including these generated headers, that implicit edge is a ninja
# dependency cycle. Scope it off for the generation commands (CMake >= 3.27;
# older CMake ignores the variable and would re-hit the cycle).
set(CMAKE_ADD_CUSTOM_COMMAND_DEPENDS_EXPLICIT_ONLY ON)

generate_from_xml(DocumentPy)
generate_from_xml(DocumentObjectPy)
generate_from_xml(ExtensionPy)
generate_from_xml(ExtensionContainerPy)
generate_from_xml(DocumentObjectExtensionPy)
generate_from_xml(GroupExtensionPy)
generate_from_xml(LinkBaseExtensionPy)
generate_from_xml(DocumentObjectGroupPy)
generate_from_xml(AnimationPy)
generate_from_xml(GeoFeaturePy)
generate_from_xml(GeoFeatureGroupExtensionPy)
# Authored as a .pyi, the way upstream writes bindings now.
generate_from_py(SuppressibleExtension)
generate_from_py(DocumentSettings)
generate_from_xml(MetadataPy)
generate_from_xml(OriginGroupExtensionPy)
generate_from_xml(PartPy)
generate_from_xml(ExpressionPy)
generate_from_xml(StringHasherPy)
generate_from_xml(StringIDPy)

generate_from_xml(ComplexGeoDataPy)
generate_from_xml(PropertyContainerPy)
generate_from_xml(MaterialPy)
generate_from_xml(MaterialListPy)
generate_from_xml(ElementAppearancePy)

generate_embed_from_py(FreeCADInit InitScript.h)
generate_embed_from_py(FreeCADTest TestScript.h)

# The FeaturePython hook table -- the first generate_from_cog user; the output
# lands in the build tree and is not committed. docs/ProxyChain.md sec 3.3.
generate_from_cog(FeaturePythonHookApp.cog.h FeaturePythonHookApp.h
                  "${CMAKE_CURRENT_SOURCE_DIR}/FeaturePythonHooks.py")
# The settings of the worker processes -- the first parameter class generated
# at build time, nothing of it committed (docs/ParamThreads.md)
set(WorkerParams_DEPS "${CMAKE_CURRENT_SOURCE_DIR}/WorkerParams.py"
                      "${CMAKE_SOURCE_DIR}/src/Tools/params_utils.py")
generate_from_cog(WorkerParams.cog.h WorkerParams.h ${WorkerParams_DEPS})
generate_from_cog(WorkerParams.cog.cpp WorkerParams.inl ${WorkerParams_DEPS})
# The template is listed with the sources for the IDE, never compiled itself:
# WorkerParams.cpp includes what it makes, after PreCompiled.h
set_source_files_properties(WorkerParams.cog.cpp PROPERTIES HEADER_FILE_ONLY TRUE)

set(CMAKE_ADD_CUSTOM_COMMAND_DEPENDS_EXPLICIT_ONLY OFF)

SET(FreeCADApp_XML_SRCS
    AnimationPy.xml
    ExtensionPy.xml
    ExtensionContainerPy.xml
    DocumentObjectExtensionPy.xml
    GroupExtensionPy.xml
    LinkBaseExtensionPy.xml
    MetadataPy.xml
    DocumentObjectGroupPy.xml
    DocumentObjectPy.xml
    GeoFeaturePy.xml
    GeoFeatureGroupExtensionPy.xml
    SuppressibleExtension.pyi
    DocumentSettings.pyi
    OriginGroupExtensionPy.xml
    PartPy.xml
    DocumentPy.xml
    PropertyContainerPy.xml
    ComplexGeoDataPy.xml
    MaterialPy.xml
    MaterialListPy.xml
    ElementAppearancePy.xml
    ExpressionPy.xml
    StringHasherPy.xml
    StringIDPy.xml
)
SOURCE_GROUP("XML" FILES ${FreeCADApp_XML_SRCS})

# The document stuff
SET(Document_CPP_SRCS
    Annotation.cpp
    StringHasher.cpp
    StringHasherPyImp.cpp
    StringIDPyImp.cpp
    Document.cpp
    DocumentParams.cpp
    UnitsParams.cpp
    SandboxParams.cpp
    FileBlobManager.cpp
    FileElsewhere.cpp
    FileHistory.cpp
    LibraryPaths.cpp
    ExportSet.cpp
    ImportSet.cpp
    FileSet.cpp
    GroupParams.cpp
    DocumentObject.cpp
    Extension.cpp
    ExtensionPyImp.cpp
    DocumentObjectExtension.cpp
    DocumentObjectExtensionPyImp.cpp
    ExtensionContainer.cpp
    ExtensionContainerPyImp.cpp
    Graphviz.cpp
    GroupExtension.cpp
    GroupExtensionPyImp.cpp
    DocumentObjectFileIncluded.cpp
    AuxGroup.cpp
    DocumentObjectGroup.cpp
    DocumentObjectGroupPyImp.cpp
    GeoFeaturePyImp.cpp
    DocumentObjectPyImp.cpp
    AppearanceUpdater.cpp
    ElementAppearanceMerge.cpp
    LinkAppearance.cpp
    DocumentObserver.cpp
    DocumentObserverPython.cpp
    DocumentPyImp.cpp
    ExpressionDocumentOps.cpp
    ExpressionEvaluator.cpp
    ExpressionSandboxPy.cpp
    ExpressionSecurity.cpp
    ExpressionSecurityPy.cpp
    ExpressionSecurityRuntime.cpp
    ExpressionTokenizer.cpp
    FormulaText.cpp
    ${ExpressionImageHost_SRC}
    FeaturePython.cpp
    FeaturePythonHook.cpp
    ${CMAKE_CURRENT_BINARY_DIR}/FeaturePythonHookApp.h
    ${CMAKE_CURRENT_BINARY_DIR}/WorkerParams.h
    ${CMAKE_CURRENT_BINARY_DIR}/WorkerParams.inl
    WorkerParams.cpp
    FeatureTest.cpp
    GeoFeature.cpp
    GeoFeatureGroupExtensionPyImp.cpp
    GeoFeatureGroupExtension.cpp
    InputStratum.cpp
    SuppressibleExtensionPyImp.cpp
    SuppressibleExtension.cpp
    DocumentSettingsPyImp.cpp
    DocumentSettings.cpp
    ImagePlane.cpp
    OriginGroupExtensionPyImp.cpp
    OriginGroupExtension.cpp
    PartPyImp.cpp
    Part.cpp
    Datums.cpp
    Origin.cpp
    Path.cpp
    InventorObject.cpp
    MeasureDistance.cpp
    Placement.cpp
    ProjectFile.cpp
    Transactions.cpp
    TransactionLog.cpp
    TransactionMeasure.cpp
    TransactionStoreSQLite.cpp
    TransactionValue.cpp
    TransactionalObject.cpp
    VRMLObject.cpp
    MaterialObject.cpp
    MergeDocuments.cpp
    ShaderObject.cpp
    TextDocument.cpp
    VarSet.cpp
    ExpressionLibrary.cpp
    Link.cpp
    LinkArray.cpp
    LinkParams.cpp
    Pattern.cpp
    PatternExtension.cpp
    LinkBaseExtensionPyImp.cpp
    ExpressionPyImp.cpp
    SavedView.cpp
    Sentence.cpp
    Animation.cpp
    AnimationPyImp.cpp
    AnimationWorkers.cpp
    WorkerCrash.cpp
    LocalSockets.cpp
    WorkerPool.cpp
    ServiceWorkers.cpp
    WorkerRecompute.cpp
    CacheSweep.cpp
    CrashRecovery.cpp
    License.h
)

SET(Document_HPP_SRCS
    Annotation.h
    StringHasher.h
    Document.h
    DocumentParams.h
    SaveBackupHook.h
    UnreadAtOpening.cpp
    UnreadPiece.cpp
    UnreadAtOpening.h
    UnreadPiece.h
    NamesOnly.cpp
    NamesOnly.h
    UnitsParams.h
    SandboxParams.h
    SandboxSettings.h
    FileBlob.h
    FileBlobManager.h
    FileElsewhere.h
    FileHistory.h
    LibraryPaths.h
    ExportSet.h
    ImportSet.h
    FileSet.h
    GroupParams.h
    DocumentObject.h
    Extension.h
    ExtensionContainer.h
    GroupExtension.h
    DocumentObjectExtension.h
    DocumentObjectFileIncluded.h
    AuxGroup.h
    DocumentObjectGroup.h
    AppearanceUpdater.h
    ElementAppearanceMerge.h
    LinkAppearance.h
    DocumentObserver.h
    HeldObject.h
    ViewObjectRequest.h
    DocumentObserverPython.h
    Expression.h
    ExpressionEvaluator.h
    ExpressionGuestProxy.h
    ExpressionImageBridge.h
    ExpressionImageHost.h
    ExpressionSecurity.h
    ExpressionSecurityRuntime.h
    ExpressionParser.h
    ExpressionTokenizer.h
    FormulaText.h
    ExpressionVisitors.h
    FeatureCustom.h
    FeaturePython.h
    FeaturePythonHook.h
    FeaturePythonHookApp.cog.h
    FeaturePythonHooks.py
    WorkerParams.cog.cpp
    WorkerParams.cog.h
    WorkerParams.py
    FeaturePythonPyImp.h
    FeaturePythonPyImp.inl
    FeatureTest.h
    GeoFeature.h
    GeoFeatureGroupExtension.h
    InputStratum.h
    SuppressibleExtension.h
    DocumentSettings.h
    ImagePlane.h
    OriginGroupExtension.h
    Part.h
    Datums.h
    Origin.h
    Path.h
    InventorObject.h
    MeasureDistance.h
    Placement.h
    ProjectFile.h
    OriginFeature.h
    Range.h
    Transactions.h
    TransactionLog.h
    TransactionMeasure.h
    TransactionStore.h
    TransactionValue.h
    PropertyRestoreMark.h
    ValueSummary.h
    TransactionDefs.h
    TransactionalObject.h
    VRMLObject.h
    MaterialObject.h
    MergeDocuments.h
    ShaderObject.h
    TextDocument.h
    VarSet.h
    ExpressionLibrary.h
    Link.h
    LinkArray.h
    Pattern.h
    PatternExtension.h
    SavedView.h
    Sentence.h
    Animation.h
    AnimationWorkers.h
    WorkerCrash.h
    LocalSockets.h
    WorkerPool.h
    ServiceWorkers.h
    CacheSweep.h
    CrashRecovery.h
    WorkerRecompute.h
    RecomputeHook.h
    ChangedBelow.h
    LogMoveKeep.h
    ShuttingDown.h
)
SET(Document_SRCS
    ${Document_CPP_SRCS}
    ${Document_HPP_SRCS}
)
SOURCE_GROUP("Document" FILES ${Document_SRCS})

# The property stuff
SET(Properties_CPP_SRCS
    AnimationCurve.cpp
    DynamicProperty.cpp
    Property.cpp
    PropertyContainer.cpp
    PropertyContainerPyImp.cpp
    PropertyFile.cpp
    PropertyHistory.cpp
    PropertyGeo.cpp
    PropertyElementAppearance.cpp
    PropertyLinks.cpp
    PropertyPythonObject.cpp
    PropertyStandard.cpp
    PropertyUnits.cpp
    PropertyExpressionEngine.cpp
)
SET(Properties_HPP_SRCS
    AnimationCurve.h
    DynamicProperty.h
    ObjectIdentifier.h
    Property.h
    PropertyContainer.h
    PropertyFile.h
    PropertyHistory.h
    PropertyGeo.h
    PropertyElementAppearance.h
    PropertyLinks.h
    ShadowSub.h
    PropertyPythonObject.h
    PropertyStandard.h
    PropertyAppearance.h
    PropertyUnits.h
    PropertyExpressionEngine.h
)
SET(Properties_SRCS
    ${Properties_CPP_SRCS}
    ${Properties_HPP_SRCS}
)
SOURCE_GROUP("Properties" FILES ${Properties_SRCS})

SET(FreeCADApp_CPP_SRCS
    ${Document_CPP_SRCS}
    ${Properties_CPP_SRCS}
    Actor.cpp
    Application.cpp
    ApplicationPy.cpp
    AutoTransaction.cpp
    WriteScope.cpp
    BrandText.cpp
    Branding.cpp
    CleanupProcess.cpp
    ColorModel.cpp
    MappedElement.cpp
    ComplexGeoData.cpp
    ComplexGeoDataPyImp.cpp
    ElementMap.cpp
    Enumeration.cpp
    IndexedName.cpp
    MappedElement.cpp
    MappedName.cpp
    MaterialAppearance.cpp
    MaterialXDocument.cpp
    AppearanceList.cpp
    MaterialPyImp.cpp
    MaterialListPyImp.cpp
    ElementAppearancePyImp.cpp
    Metadata.cpp
    MetadataPyImp.cpp
    ParamRegistry.cpp
    ElementNamingUtils.cpp
    StringHasher.cpp
    StringHasherPyImp.cpp
    StringIDPyImp.cpp
)

SET(FreeCADApp_HPP_SRCS
    ${Document_HPP_SRCS}
    ${Properties_HPP_SRCS}
    Actor.h
    Application.h
    AutoTransaction.h
    WriteScope.h
    BrandText.h
    Branding.h
    CleanupProcess.h
    Color.h
    ColorModel.h
    MappedElement.h
    ComplexGeoData.h
    ElementMap.h
    Enumeration.h
    IndexedName.h
    MappedName.h
    MaterialAppearance.h
    MaterialXDocument.h
    AppearanceList.h
    Metadata.h
    ParamRegistry.h
    ElementNamingUtils.h
    StringHasher.h
)

SET(FreeCADApp_SRCS
    ${FreeCADApp_CPP_SRCS}
    ${FreeCADApp_HPP_SRCS}
    ${FreeCADApp_XML_SRCS}
    FreeCADInit.py
    FreeCADTest.py
    PreCompiled.cpp
    PreCompiled.h
)

if(FREECAD_USE_PCH)
    add_definitions(-D_PreComp_)
    ADD_MSVC_PRECOMPILED_HEADER(FreeCADApp PreCompiled.h PreCompiled.cpp FreeCADApp_CPP_SRCS)
endif(FREECAD_USE_PCH)

# The expression evaluation core, as its own object library so the sandbox
# carve-out (docs/ExpressionSandbox.md sec 8.1, docs/ExpressionSandboxPhase0.md
# sec 2) has a named target whose dependency discipline can ratchet: these TUs
# are meant to eventually compile without Qt, the property/link system or
# document persistence. Their document-maintenance and persistence-restore
# halves live in ExpressionDocumentOps.cpp, which stays in FreeCADApp proper.
# The generated headers are listed so their custom commands order before this
# target's compiles.
SET(ExpressionCore_CPP_SRCS
    Expression.cpp
    ObjectIdentifier.cpp
    Range.cpp
)
SOURCE_GROUP("ExpressionCore" FILES ${ExpressionCore_CPP_SRCS})
add_library(ExpressionCore OBJECT
    ${ExpressionCore_CPP_SRCS}
    ${CMAKE_CURRENT_BINARY_DIR}/ExpressionPy.h
    ${CMAKE_CURRENT_BINARY_DIR}/DocumentObjectPy.h
)
# The objects link into the FreeCADApp shared library. Linking the same
# libraries only propagates their usage requirements (include dirs, defines)
# to these compiles; the object library itself produces no link artifact.
# The core is meant to be Qt-free, so no moc machinery either.
set_target_properties(ExpressionCore PROPERTIES
    POSITION_INDEPENDENT_CODE ON
    AUTOMOC OFF
    AUTOUIC OFF
    AUTORCC OFF
)
target_link_libraries(ExpressionCore ${FreeCADApp_LIBS})
# These objects end up inside FreeCADApp, but CMake defines <target>_EXPORTS
# only for the shared library target itself. Without it src/FCGlobal.h resolves
# AppExport and DataExport to __declspec(dllimport) in these TUs, and every
# static member defined here -- the TYPESYSTEM_SOURCE class ids,
# CellAddress::MAX_ROWS -- fails on MSVC with C2491. Harmless elsewhere: on
# non-Windows both branches of that macro expand to nothing.
target_compile_definitions(ExpressionCore PRIVATE FreeCADApp_EXPORTS)

add_library(FreeCADApp SHARED ${FreeCADApp_SRCS} $<TARGET_OBJECTS:ExpressionCore>)
target_link_libraries(FreeCADApp ${FreeCADApp_LIBS})

add_dependencies(FreeCADApp fc_version)

SET_BIN_DIR(FreeCADApp FreeCADApp)

if(WIN32)
    INSTALL(TARGETS FreeCADApp
        RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR}
        LIBRARY DESTINATION ${CMAKE_INSTALL_LIBDIR}
    )
else(WIN32)
    INSTALL(TARGETS FreeCADApp
        LIBRARY DESTINATION ${CMAKE_INSTALL_LIBDIR}
    )
endif(WIN32)
