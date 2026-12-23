macro(InitializeFreeCADBuildOptions)
    # ==============================================================================
    # =================   All the options for the build process    =================
    # ==============================================================================

    option(BUILD_FORCE_DIRECTORY "The build directory must be different to the source directory." OFF)
    option(BUILD_GUI "Build FreeCAD Gui. Otherwise you have only the command line and the Python import module." ON)
    option(FREECAD_USE_EXTERNAL_ZIPIOS "Use system installed zipios++ instead of the bundled." OFF)
    option(FREECAD_USE_EXTERNAL_SMESH "Use system installed smesh instead of the bundled." OFF)
    option(FREECAD_USE_EXTERNAL_KDL "Use system installed orocos-kdl instead of the bundled." OFF)
    option(FREECAD_USE_EXTERNAL_FMT "Use system installed fmt library if available instead of fetching the source." ON)
    option(FREECAD_USE_EXTERNAL_ONDSELSOLVER "Use system installed OndselSolver instead of git submodule." OFF)
    option(FREECAD_USE_FREETYPE "Builds the features using FreeType libs" ON)
    option(FREECAD_BUILD_DEBIAN "Prepare for a build of a Debian package" OFF)
    option(BUILD_WITH_CONDA "Set ON if you build FreeCAD with conda" OFF)
    option(BUILD_DYNAMIC_LINK_PYTHON "If OFF extension-modules do not link against python-libraries" ON)
    option(INSTALL_TO_SITEPACKAGES "If ON the freecad root namespace (python) is installed into python's site-packages" OFF)
    option(OCCT_CMAKE_FALLBACK "disable usage of occt-config files" OFF)
    if (WIN32 OR APPLE)
        option(FREECAD_USE_QT_FILEDIALOG "Use Qt's file dialog instead of the native one." OFF)
    else()
        option(FREECAD_USE_QT_FILEDIALOG "Use Qt's file dialog instead of the native one." ON)
    endif()
    option(FREECAD_FORCE_USE_QT_FILEDIALOG "Always use Qt's file dialog and ignore user parameter settings." OFF)

    # The identity: the reverse-DNS app id that names the desktop entry, the AppStream
    # data, the MIME package, the installed application icons, the Wayland app_id and
    # the macOS bundle, and the artwork that shows the app -- the application icon in
    # every form, the empty-window watermark and the package box's label. ON is this
    # fork's own, so it installs and groups apart from upstream FreeCAD; OFF is
    # upstream's id and upstream's artwork. FREECAD_APP_ICON is the artwork's base
    # name (Icons/<name>.svg, <name>-icon-<size>.png, background_<name>*.svg, ...).
    # FREECAD_APP_NAME is the name the program goes by: the executables' ExeName,
    # which titles the windows and the banner and is put for FreeCAD in the strings
    # that mean this program (App/BrandText.cpp), the desktop entry's Name, the
    # Windows version resource and the macOS bundle name.
    # It is all derived, not cached, so flipping the switch always takes effect.
    option(THUNDEREAL_IDENTITY
        "Thundereal's app id (org.thundereal.Thundereal) and icons, OFF for FreeCAD's (org.freecad.FreeCAD)" ON)
    if(THUNDEREAL_IDENTITY)
        set(FREECAD_APP_NAME "Thundereal")
        set(FREECAD_APP_ID_DOMAIN "org.thundereal")
        set(FREECAD_APP_ID "org.thundereal.Thundereal")
        set(FREECAD_APP_ICON "thundereal")
    else()
        set(FREECAD_APP_NAME "FreeCAD")
        set(FREECAD_APP_ID_DOMAIN "org.freecad")
        set(FREECAD_APP_ID "org.freecad.FreeCAD")
        set(FREECAD_APP_ICON "freecad")
    endif()

    # The FreeCAD release this code base derives from. A document states it as
    # the version that wrote it (App/Document.cpp), and upstream's readers
    # decide by that how to read the file -- a colour's alpha, a taper's
    # direction -- so it stays upstream's numbering whatever the product calls
    # itself. Thundereal numbers its builds by date: year, month, day.
    set(PACKAGE_BASE_VERSION_MAJOR "${PACKAGE_VERSION_MAJOR}")
    set(PACKAGE_BASE_VERSION_MINOR "${PACKAGE_VERSION_MINOR}")
    if(THUNDEREAL_IDENTITY)
        set(PACKAGE_VERSION_MAJOR "2026")
        set(PACKAGE_VERSION_MINOR "10")
        set(PACKAGE_VERSION_PATCH "15")
        set(PACKAGE_VERSION_SUFFIX "dev")
        set(PACKAGE_VERSION
            "${PACKAGE_VERSION_MAJOR}.${PACKAGE_VERSION_MINOR}.${PACKAGE_VERSION_PATCH}")
        set(PACKAGE_STRING "${FREECAD_APP_NAME} ${PACKAGE_VERSION}")
    endif()

    # == Win32 is default behaviour use the LibPack copied in Source tree ==========
    if(MSVC)
        option(FREECAD_RELEASE_PDB "Create PDB files for Release version." ON)
        option(FREECAD_RELEASE_SEH "Enable Structured Exception Handling for Release version." ON)
        option(FREECAD_LIBPACK_USE "Use the LibPack to Build FreeCAD (only Win32 so far)." ON)
        option(FREECAD_USE_PCH "Activate precompiled headers where it's used." ON)

        if (DEFINED ENV{FREECAD_LIBPACK_DIR})
            set(FREECAD_LIBPACK_DIR $ENV{FREECAD_LIBPACK_DIR} CACHE PATH  "Directory of the FreeCAD LibPack")
            message(STATUS "Found libpack env variable: ${FREECAD_LIBPACK_DIR}")
        else()
            set(FREECAD_LIBPACK_DIR ${CMAKE_SOURCE_DIR} CACHE PATH  "Directory of the FreeCAD LibPack")
        endif()

        set(LIBPACK_FOUND OFF )
        if (EXISTS ${FREECAD_LIBPACK_DIR}/plugins/imageformats/qsvg.dll)
            set(LIBPACK_FOUND ON )
            set(COPY_LIBPACK_BIN_TO_BUILD OFF )
            # Create install commands for dependencies for INSTALL target in FreeCAD solution
            option(FREECAD_INSTALL_DEPEND_DIRS "Create install dependency commands for the INSTALL target found
                in the FreeCAD solution." ON)
            # Copy libpack smaller dependency folders to build folder per user request - if non-existent at destination
            if (NOT EXISTS ${CMAKE_BINARY_DIR}/bin/imageformats/qsvg.dll)
                option(FREECAD_COPY_DEPEND_DIRS_TO_BUILD "Copy smaller libpack dependency directories to build directory." OFF)
            endif()
            # Copy libpack 'bin' directory contents to build 'bin' per user request - only IF NOT EXISTS already
            if (NOT EXISTS ${CMAKE_BINARY_DIR}/bin/DLLs)
                set(COPY_LIBPACK_BIN_TO_BUILD ON )
                option(FREECAD_COPY_LIBPACK_BIN_TO_BUILD "Copy larger libpack dependency 'bin' folder to the build directory." OFF)
                # Copy only the minimum number of files to get a working application
                option(FREECAD_COPY_PLUGINS_BIN_TO_BUILD "Copy plugins to the build directory." OFF)
            endif()
        else()
            message("Libpack NOT found.\nIf you intend to use a Windows libpack, set the FREECAD_LIBPACK_DIR to the libpack directory.")
            message(STATUS "Visit: https://github.com/FreeCAD/FreeCAD-Libpack/releases/ for Windows libpack downloads.")
        endif()
    else(MSVC)
        option(FREECAD_LIBPACK_USE "Use the LibPack to Build FreeCAD (only Win32 so far)." OFF)
        set(FREECAD_LIBPACK_DIR ""  CACHE PATH  "Directory of the FreeCAD LibPack")
    endif(MSVC)

    ChooseQtVersion()

    # https://blog.kitware.com/constraining-values-with-comboboxes-in-cmake-cmake-gui/
    set(FREECAD_USE_OCC_VARIANT "Community Edition"  CACHE STRING  "Official OpenCASCADE version or community edition")
    set_property(CACHE FREECAD_USE_OCC_VARIANT PROPERTY STRINGS
                 "Official Version"
                 "Community Edition"
    )

    configure_file(${CMAKE_SOURCE_DIR}/src/QtOpenGL.h.cmake ${CMAKE_BINARY_DIR}/src/QtOpenGL.h)

    option(BUILD_DESIGNER_PLUGIN "Build and install the designer plugin" OFF)

    if(APPLE)
        option(FREECAD_CREATE_MAC_APP "Create app bundle on install" OFF)

        if(FREECAD_CREATE_MAC_APP)
            install(
                DIRECTORY ${CMAKE_SOURCE_DIR}/src/MacAppBundle/FreeCAD.app/
                DESTINATION ${CMAKE_INSTALL_PREFIX}/${FREECAD_APP_NAME}.app
            )

            # It should be safe to assume we've got sed on OSX...
            install(CODE "
                execute_process(COMMAND
                    sed -i \"\" -e s/VERSION_STRING_FROM_CMAKE/${PACKAGE_VERSION}/
                    -e s/NAME_STRING_FROM_CMAKE/${FREECAD_APP_NAME}/
                    -e s/BUNDLE_ID_FROM_CMAKE/${FREECAD_APP_ID}/
                    -e s/ID_DOMAIN_FROM_CMAKE/${FREECAD_APP_ID_DOMAIN}/
                    -e s/APP_ICON_FROM_CMAKE/${FREECAD_APP_ICON}/
                    ${CMAKE_INSTALL_PREFIX}/${FREECAD_APP_NAME}.app/Contents/Info.plist)
                   ")

            set(CMAKE_INSTALL_PREFIX
                ${CMAKE_INSTALL_PREFIX}/${FREECAD_APP_NAME}.app/Contents)
            set(CMAKE_INSTALL_LIBDIR ${CMAKE_INSTALL_PREFIX}/lib )
        endif(FREECAD_CREATE_MAC_APP)
        set(CMAKE_MACOSX_RPATH TRUE )
    endif(APPLE)

    option(BUILD_FEM "Build the FreeCAD FEM module" ON)
    option(BUILD_SANDBOX "Build the FreeCAD Sandbox module which is only for testing purposes" OFF)
    option(BUILD_TEMPLATE "Build the FreeCAD template module which is only for testing purposes" OFF)
    option(BUILD_ADDONMGR "Build the FreeCAD addon manager module" ON)
    option(BUILD_BIM "Build the FreeCAD BIM module" ON)
    option(BUILD_DRAFT "Build the FreeCAD draft module" ON)
    option(BUILD_DRAWING "Build the FreeCAD drawing module" OFF)
    option(BUILD_HELP "Build the FreeCAD help module" ON)
    option(BUILD_IDF "Build the FreeCAD idf module" ON)
    option(BUILD_IMPORT "Build the FreeCAD import module" ON)
    option(BUILD_INSPECTION "Build the FreeCAD inspection module" ON)
    option(BUILD_JTREADER "Build the FreeCAD jt reader module" OFF)
    option(BUILD_MATERIAL "Build the FreeCAD material module" ON)
    # Its own option, as upstream names it: it was built only inside
    # BUILD_TECHDRAW, so anything that turned TechDraw off took Measure with it
    # without a line. TechDraw links it and requires it.
    option(BUILD_MEASURE "Build the FreeCAD Measure module" ON)
    option(BUILD_MESH "Build the FreeCAD mesh module" ON)
    option(BUILD_MESH_PART "Build the FreeCAD mesh part module" ON)
    option(BUILD_FLAT_MESH "Build the FreeCAD flat mesh module" ON)
    option(BUILD_OPENSCAD "Build the FreeCAD openscad module" ON)
    option(BUILD_PART "Build the FreeCAD part module" ON)
    option(BUILD_PART_DESIGN "Build the FreeCAD part design module" ON)
    option(BUILD_AREA "Build the FreeCAD 2D area engine (libarea/Clipper)" ON)
    option(BUILD_CAM "Build the FreeCAD CAM module" ON)
    option(BUILD_CAM_SIMULATOR_GL "Build the CAM simulator's own OpenGL viewer" ON)
    option(BUILD_ASSEMBLY "Build the FreeCAD Assembly module" ON)
    # The Assembly's Chrono solver backend and Project Chrono's core library
    # (submodule src/3rdParty/chrono); the module builds and runs without it.
    option(BUILD_ASSEMBLY_CHRONO "Build the Assembly's Chrono solver backend (Project Chrono core)" OFF)
    # The fluid simulation workbench (docs/FluidSimulation.md).
    option(BUILD_FLUID "Build the FreeCAD Fluid module" ON)
    # FluidSplish, the program the Fluid module runs SPlisHSPlasH by: needs
    # the solver built from source, FLUID_SPLISHSPLASH_SOURCE its tree and
    # FLUID_SPLISHSPLASH_BUILD where it was built (docs/FluidSimulation.md
    # sec 12 S3). The module builds and runs without it.
    option(BUILD_FLUID_SPLISHSPLASH "Build FluidSplish, the Fluid module's SPlisHSPlasH runner" OFF)
    option(BUILD_PLOT "Build the FreeCAD plot module" ON)
    option(BUILD_POINTS "Build the FreeCAD points module" ON)
    option(BUILD_REVERSEENGINEERING "Build the FreeCAD reverse engineering module" ON)
    option(BUILD_ROBOT "Build the FreeCAD robot module" ON)
    option(BUILD_SHOW "Build the FreeCAD Show module (helper module for visibility automation)" ON)
    option(BUILD_SKETCHER "Build the FreeCAD sketcher module" ON)
    option(BUILD_SPREADSHEET "Build the FreeCAD spreadsheet module" ON)
    option(BUILD_START "Build the FreeCAD start module" ON)
    option(BUILD_TEST "Build the FreeCAD test module" ON)
    option(BUILD_TECHDRAW "Build the FreeCAD Technical Drawing module" ON)
    option(BUILD_TUX "Build the FreeCAD Tux module" ON)
    # ON, and it gives way: the module needs Qt WebEngine, which not every
    # stack has -- conda-forge ships it as a separate qt6-webengine package,
    # and has none for osx-64. SetupQt.cmake looks for the WebEngineWidgets
    # component without REQUIRED and, when it is not there, says so and
    # builds without the module instead of failing the configure. The cached
    # value stays ON, so installing WebEngine and configuring again is all it
    # takes to get the module back.
    option(BUILD_WEB "Build the FreeCAD web module (needs Qt WebEngine; skipped with a warning without it)" ON)
    option(BUILD_SURFACE "Build the FreeCAD surface module" ON)
    option(BUILD_PMI "Build the FreeCAD PMI module (GD&T on a part, docs/GDandT.md)" ON)
    option(BUILD_VR "Build the FreeCAD Oculus Rift support (need Oculus SDK 4.x or higher)" OFF)
    option(BUILD_CLOUD "Build the FreeCAD cloud module" OFF)
    option(BUILD_BGFX "Build bgfx renderer module" ON)
    if(BUILD_BGFX AND NOT EXISTS "${CMAKE_SOURCE_DIR}/src/3rdParty/bgfx/CMakeLists.txt")
        # ON by default, but the engine lives in a submodule a plain
        # clone does not have; degrade instead of failing configure.
        message(WARNING "BUILD_BGFX is ON but the bgfx submodule is not "
                        "checked out (git submodule update --init "
                        "src/3rdParty/bgfx); building without the renderer.")
        set(BUILD_BGFX OFF)
    endif()
    option(BUILD_DILIGENT "Build DiligentEngine renderer module" OFF)
    # The Python sandbox (docs/ExpressionSandbox.md): ImageHost is the
    # runtime-agnostic seam, and a runtime carries the guest behind it.
    # THE runtime is pyodide on the bare V8 of the v8-embed package
    # (docs/PyodideHost.md), DETECTED rather than asked for: a box that
    # has v8-embed gets the sandbox, a box that does not still builds,
    # because the routing preference degrades to in-process evaluation
    # when no host is compiled in.  The wasm32-wasi image under wasmtime
    # (docs/ExpressionImage.md) is the REFERENCE implementation since
    # 2026-09-03 (docs/SandboxNetwork.md): kept building, gets no new
    # features, and is asked for explicitly -- it never turns itself on.
    find_package(v8-embed CONFIG QUIET)
    option(BUILD_EXPR_PYODIDE_HOST "Build the V8 + pyodide runtime for the Python sandbox (needs v8-embed; see docs/PyodideHost.md)" ${v8-embed_FOUND})
    set(FREECAD_PYODIDE_DIR "" CACHE PATH "Directory holding a pyodide distribution plus the fcx_image wheel, to install under the data dir as Pyodide/; see docs/PyodideHost.md")
    set(FREECAD_FCX_IMAGE_WHEEL "" CACHE FILEPATH "The fcx_image pyodide wheel to ship under the data dir as Pyodide/wheels/ (the runtime itself is bootstrapped per user); see docs/PyodideHost.md sec 12")
    set(FREECAD_PIVY_WHEEL "" CACHE FILEPATH "The pivy pyodide wheel (Coin and pivy.coin compiled for the guest, src/App/PyodideHost/pivy) to ship beside the fcx_image wheel; see docs/Sandbox.md 7.10")
    set(FREECAD_BUNDLED_WHEELS "" CACHE STRING "Third-party pure-Python wheels to bundle for the guest beside the fcx_image wheel, a ;-list of paths (ipywidgets and traitlets for the forms, fetched by scripts/sandbox-fetch-wheels.py); see docs/Sandbox.md 7.3")
    # A dev box builds the guest in a cross tree of its own (configured once
    # with emcmake, src/App/PyodideHost/guest/CMakeLists.txt). This build
    # builds that tree on every build -- a no-op unless the sandbox surface
    # changed -- and stages its wheel, so a stale guest is never left behind.
    # Found by default where the guest's own comment puts it; a box whose
    # FREECAD_FCX_IMAGE_WHEEL points into a guest tree's dist/ gets that tree.
    set(_guest_default "")
    if(EXISTS "${CMAKE_SOURCE_DIR}/build/pyodide-guest/CMakeCache.txt")
        set(_guest_default "${CMAKE_SOURCE_DIR}/build/pyodide-guest")
    endif()
    set(FREECAD_PYODIDE_GUEST_BUILD "${_guest_default}" CACHE PATH "A configured build tree of src/App/PyodideHost/guest: built on every build and its fcx_image wheel staged under the data dir as Pyodide/wheels/ (empty: none). A FREECAD_FCX_IMAGE_WHEEL in a guest tree's dist/ has that tree built the same way; any other FREECAD_FCX_IMAGE_WHEEL is shipped as it is, and this is not used; see docs/PyodideHost.md")
    option(FREECAD_FCX_IMAGE_WHEEL_OTHER_SOURCES "Ship a FREECAD_FCX_IMAGE_WHEEL that was built from other sources than this program, with a warning instead of an error: formulas may give other results in it" OFF)
    set(FREECAD_PYODIDE_GUEST_JOBS "4" CACHE STRING "Parallel jobs for building FREECAD_PYODIDE_GUEST_BUILD (empty: that build tool's default)")
    # The pyodide packages the mirror of FREECAD_PYODIDE_DIR carries beside
    # the runtime, with what they depend on, as its pyodide-lock.json names
    # and hashes them: the local package mirror the tests install from.
    set(FREECAD_PYODIDE_PACKAGES "numpy" CACHE STRING "Pyodide packages, a ;-list of pyodide-lock.json names, to carry in the build tree's Pyodide mirror beside the runtime; a wheel FREECAD_PYODIDE_DIR lacks is downloaded at build time and checked against the lock's sha256 (empty: none); see docs/Testing.md")
    set(FREECAD_PYODIDE_PACKAGE_URL "" CACHE STRING "Where those wheels are downloaded from, a URL the wheel's file name is appended to (empty: the pyodide CDN of the runtime's version)")
    set(FREECAD_PYODIDE_DOWNLOADS "" CACHE PATH "Folder the downloaded pyodide packages are kept in, and where a wheel placed by hand is taken from (empty: pyodide-downloads in the build tree)")
    set(WASMTIME_CAPI_DIR "" CACHE PATH "wasmtime C API prefix (include/ + lib/libwasmtime.so) for BUILD_EXPR_WASI_RUNTIME")
    option(BUILD_EXPR_WASI_RUNTIME "Build the wasmtime runtime for the wasm32-wasi reference image of the Python sandbox (needs the wasmtime C API; see docs/ExpressionImage.md)" OFF)
    set(FREECAD_EXPR_IMAGE_DIR "" CACHE PATH "Directory holding a built reference sandbox image (fcx_image.wasm + Lib/) to install under the data dir as Fcx/; see docs/ExpressionImage.md")
    # The seam itself follows the runtimes: on when at least one is, and
    # ON without any runtime is an error rather than a silent nothing,
    # because it was asked for explicitly.
    if(BUILD_EXPR_PYODIDE_HOST OR BUILD_EXPR_WASI_RUNTIME)
        set(_expr_host_default ON)
    else()
        set(_expr_host_default OFF)
    endif()
    option(BUILD_EXPR_IMAGE_HOST "Build the Python sandbox host seam (ImageHost); needs at least one runtime, BUILD_EXPR_PYODIDE_HOST or BUILD_EXPR_WASI_RUNTIME" ${_expr_host_default})
    # Blender's Cycles path tracer as a vendored renderer
    # (docs/CyclesIntegration.md). ON (user, 2026-10-19): the path tracer
    # is part of the product. A clone without the submodule builds without
    # it and says so, as MaterialX does; missing environment dependencies
    # (OpenImageIO, Embree, OpenImageDenoise) stop the configure instead,
    # because a package quietly built without its path tracer is the
    # failure that matters.
    option(BUILD_CYCLES "Build the Cycles path tracer renderer module" ON)
    if(BUILD_CYCLES AND NOT EXISTS "${CMAKE_SOURCE_DIR}/src/3rdParty/cycles/CMakeLists.txt")
        message(WARNING "BUILD_CYCLES is ON but the cycles submodule is not "
                        "checked out (git submodule update --init "
                        "src/3rdParty/cycles); building without it.")
        set(BUILD_CYCLES OFF)
    endif()
    if(BUILD_CYCLES)
        # The lookup Cycles' own external_libs.cmake makes, REQUIRED there:
        # asked here first so that the error says what to do
        find_package(OpenImageIO CONFIG QUIET)
        if(NOT OpenImageIO_FOUND)
            message(FATAL_ERROR "BUILD_CYCLES is ON but OpenImageIO is not found. Install "
                                "Cycles' dependencies (conda: openimageio embree "
                                "openimagedenoise; docs/DevEnvironment.md, \"Cycles\"), "
                                "or configure with -DBUILD_CYCLES=OFF.")
        endif()
    endif()
    # MaterialX: the node-graph material description language both
    # renderer back-ends read (docs/CyclesIntegration.md sec 8 item 15
    # phase B). ON like bgfx rather than asked for like Cycles -- Core,
    # Format, GenShader and GenGlsl have no external dependency at all
    # -- and degraded into rather than fatal, because the engine lives
    # in a submodule a plain clone does not have.
    option(BUILD_MATERIALX "Build MaterialX material-graph support" ON)
    if(BUILD_MATERIALX AND NOT EXISTS "${CMAKE_SOURCE_DIR}/src/3rdParty/MaterialX/CMakeLists.txt")
        message(WARNING "BUILD_MATERIALX is ON but the MaterialX submodule is "
                        "not checked out (git submodule update --init "
                        "src/3rdParty/MaterialX); building without it.")
        set(BUILD_MATERIALX OFF)
    endif()
    option(BUILD_DILIGENT_SAMPLES "Build DiligentEngine samples" OFF)
    option(ENABLE_DEVELOPER_TESTS "Build the FreeCAD unit tests suit" OFF)

    if(MSVC)
        option(BUILD_FEM_NETGEN "Build the FreeCAD FEM module with the NETGEN mesher" ON)
        option(FREECAD_USE_PCL "Build the features that use PCL libs" OFF) # 3/5/2021 current LibPack uses non-C++17 FLANN
        option(FREECAD_USE_3DCONNEXION "Use the 3D connexion SDK to support 3d mouse." ON)
    elseif(APPLE)
        find_library(3DCONNEXIONCLIENT_FRAMEWORK 3DconnexionClient)
        if(IS_DIRECTORY ${3DCONNEXIONCLIENT_FRAMEWORK})
            option(FREECAD_USE_3DCONNEXION "Use the 3D connexion SDK to support 3d mouse." ON)
        else(IS_DIRECTORY ${3DCONNEXIONCLIENT_FRAMEWORK})
            option(FREECAD_USE_3DCONNEXION "Use the 3D connexion SDK to support 3d mouse." OFF)
        endif(IS_DIRECTORY ${3DCONNEXIONCLIENT_FRAMEWORK})
    else(MSVC)
        set(FREECAD_USE_3DCONNEXION OFF )
    endif(MSVC)
    if(NOT MSVC)
        option(BUILD_FEM_NETGEN "Build the FreeCAD FEM module with the NETGEN mesher" OFF)
        option(FREECAD_USE_PCL "Build the features that use PCL libs" OFF)
    endif(NOT MSVC)

    # if this is set override some options
    if (FREECAD_BUILD_DEBIAN)
        set(FREECAD_USE_EXTERNAL_ZIPIOS ON )
        # A Debian package for SMESH doesn't exist
        #set(FREECAD_USE_EXTERNAL_SMESH ON )
    endif (FREECAD_BUILD_DEBIAN)

    if(BUILD_FEM)
        set(BUILD_SMESH ON )
    endif()

    # CAM's tsp_solver and FlatMesh both bind through pybind11. Setting the
    # normal variable here wins over the option() in SetupPybind11, which runs
    # after this file and honours a value that is already set (CMP0077).
    if(BUILD_CAM OR BUILD_FLAT_MESH)
        set(FREECAD_USE_PYBIND11 ON )
    endif()

    # force build directory to be different to source directory
    if (BUILD_FORCE_DIRECTORY)
        if(${CMAKE_SOURCE_DIR} STREQUAL ${CMAKE_BINARY_DIR})
            message(FATAL_ERROR "The build directory (${CMAKE_BINARY_DIR}) must be different to the source directory (${CMAKE_SOURCE_DIR}).\n"
                                "Please choose another build directory! Or disable the option BUILD_FORCE_DIRECTORY.")
        endif()
    endif()
endmacro(InitializeFreeCADBuildOptions)
