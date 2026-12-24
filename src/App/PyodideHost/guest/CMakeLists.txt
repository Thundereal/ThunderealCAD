# The pyodide guest of the expression sandbox: the image's source slice
# (src/App/ExpressionImage/ImageSources.cmake) compiled by emscripten into
# a CPython extension module for pyodide's wasm32-emscripten interpreter,
# and wrapped into a wheel the host loads through its scoped reader
# (docs/PyodideHost.md).  A STANDALONE cross project, like the wasi image:
#
#   source src/App/PyodideHost/guest/emsdk-env.sh
#   emcmake cmake -S src/App/PyodideHost/guest -B build/pyodide-guest -G Ninja \
#     -DFREECAD_GENERATED_DIR=$PWD/build/conda-relwithdebinfo-801/src \
#     -DBOOST_INCLUDE_DIR=$PWD/.conda/freecad/include
#   cmake --build build/pyodide-guest
#   -> build/pyodide-guest/dist/fcx_image-<ver>-cp314-cp314-pyodide_2026_0_wasm32.whl
#
# The flags are pyodide's own for extension modules (its Makefile.envs
# and pyodide-build's pywasmcross): the same emscripten version, wasm
# exceptions, wasm longjmp, the call trampoline define, and a side
# module that exports its PyInit.  Getting any of these wrong does not
# fail the build; it fails at import in the probe.
cmake_minimum_required(VERSION 3.20)
project(FCPyodideGuest C CXX)

if(NOT EMSCRIPTEN)
    message(FATAL_ERROR "configure with emcmake (source guest/emsdk-env.sh first)")
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release CACHE STRING "Build type" FORCE)
endif()

set(FREECAD_GENERATED_DIR "" CACHE PATH
    "A FreeCAD build tree's src/ dir holding the generated *Py.h/cpp")
set(BOOST_INCLUDE_DIR "" CACHE PATH "Boost headers (header-only use)")
set(PYODIDE_PYTHON_INCLUDE "$ENV{PYODIDE_PYTHON_INCLUDE}" CACHE PATH
    "pyodide's cross-build Python headers (emsdk-env.sh exports it)")
# The wheel tag pyodide checks at load; from pyodide-lock.json "info".
set(PYODIDE_ABI "cp314" CACHE STRING "CPython ABI tag of the target pyodide")
set(PYODIDE_PLATFORM "pyodide_2026_0_wasm32" CACHE STRING "platform tag of the target pyodide")
# Three components, because this is what gets published: PyPI normalises
# and compares 0.1 and 0.1.0 as the same release, and a version there can
# never be reused, so the shipped spelling is fixed here.
set(FCX_IMAGE_VERSION "0.1.0" CACHE STRING "wheel version")

foreach(var FREECAD_GENERATED_DIR BOOST_INCLUDE_DIR PYODIDE_PYTHON_INCLUDE)
    if(NOT ${var})
        message(FATAL_ERROR "${var} must be set")
    endif()
endforeach()

get_filename_component(FC_SRC ${CMAKE_CURRENT_SOURCE_DIR}/../../.. ABSOLUTE)
include(${FC_SRC}/App/ExpressionImage/ImageSources.cmake)
fcx_add_facades_command()
find_package(Python3 COMPONENTS Interpreter REQUIRED)
fcx_add_sources_stamp(${Python3_EXECUTABLE})

# An executable target, not add_library(MODULE): CMake's Emscripten
# platform archives a MODULE with emar, and an archive is not a side
# module.  emcc picks the output kind from the extension, and a .so with
# -sSIDE_MODULE is a wasm shared library.
add_executable(_fcx_image
    ${FC_SRC}/App/ExpressionImage/ImageModule.cpp
    ${FCX_FACADES_INC}
    ${FCX_SOURCES_INC}
    ${FCX_IMAGE_COMMON}
    ${FCX_CORE_SLICE}
    ${FCX_BASE_SLICE}
    ${FCX_PYCXX_SRCS}
)
string(REPLACE "cp" "cpython-" _soabi ${PYODIDE_ABI})
set_target_properties(_fcx_image PROPERTIES
    PREFIX ""
    SUFFIX ".${_soabi}-wasm32-emscripten.so")

target_include_directories(_fcx_image PRIVATE
    ${CMAKE_CURRENT_BINARY_DIR}
    ${FC_SRC}/App/ExpressionImage
    ${FCX_IMAGE_INCLUDES}
    ${PYODIDE_PYTHON_INCLUDE}
)
target_compile_definitions(_fcx_image PRIVATE
    ${FCX_IMAGE_DEFINES}
    FC_EXPR_PYODIDE
    PY_CALL_TRAMPOLINE
)
target_compile_options(_fcx_image PRIVATE
    -fPIC -fwasm-exceptions -sSUPPORT_LONGJMP=wasm
    -fvisibility=hidden -flto
)

# The folders of this box stay out of the module. __FILE__, in every throw
# site and assert, is the path the compiler was given, and the wheel is
# published: what it held of the builder's folders, the account's name among
# them, went out with it (register 997). Each folder is given the name of
# what it is; a source of this tree reads src/Base/Unit.cpp. The wider folder
# first: where two fit, the one named later is taken for the debug
# information and the longer one for __FILE__. The wheel is read for what is
# left before it counts as built (below).
set(_fcx_maps "")
function(fcx_map_out dir as)
    if(NOT dir)
        return()
    endif()
    get_filename_component(_given "${dir}" ABSOLUTE)
    get_filename_component(_real "${dir}" REALPATH)
    set(_maps ${_fcx_maps} "-ffile-prefix-map=${_given}=${as}")
    if(NOT _real STREQUAL _given)
        list(APPEND _maps "-ffile-prefix-map=${_real}=${as}")
    endif()
    set(_fcx_maps ${_maps} PARENT_SCOPE)
endfunction()
get_filename_component(_fcx_root ${FC_SRC}/.. ABSOLUTE)
fcx_map_out("$ENV{EMSDK}" emsdk)
fcx_map_out("${EMSCRIPTEN_ROOT_PATH}" emscripten)
fcx_map_out("${_fcx_root}" .)
fcx_map_out("${BOOST_INCLUDE_DIR}" include)
fcx_map_out("${PYODIDE_PYTHON_INCLUDE}" python)
fcx_map_out("${FREECAD_GENERATED_DIR}" generated)
fcx_map_out("${CMAKE_CURRENT_BINARY_DIR}" build)
target_compile_options(_fcx_image PRIVATE ${_fcx_maps})
target_link_options(_fcx_image PRIVATE
    -fwasm-exceptions -sSUPPORT_LONGJMP=wasm
    -flto
    -sSIDE_MODULE=2 -sWASM_BIGINT
    # PyInit for pyodide's import; the three fcx_* for the host, which
    # calls them straight from V8 (ImageModule.cpp).  The bridge's two
    # imports (ImageBridge.cpp) are "env" imports the host merges into
    # the main module's symbol table before this module is loaded.
    "-sEXPORTED_FUNCTIONS=[_PyInit__fcx_image,_fcx_alloc,_fcx_free,_fcx_call]"
)

# The wheel, rebuilt whenever the module is.
find_package(Python3 COMPONENTS Interpreter REQUIRED)
set(_fcx_wheel_name fcx_image-${FCX_IMAGE_VERSION}-${PYODIDE_ABI}-${PYODIDE_ABI}-${PYODIDE_PLATFORM}.whl)
set(FCX_WHEEL ${CMAKE_CURRENT_BINARY_DIR}/dist/${_fcx_wheel_name})
set(FCX_WHEEL_UNCHECKED ${CMAKE_CURRENT_BINARY_DIR}/unchecked/${_fcx_wheel_name})
add_custom_command(
    OUTPUT ${FCX_WHEEL}
    COMMAND Python3::Interpreter ${CMAKE_CURRENT_SOURCE_DIR}/make_wheel.py
            --name fcx_image --version ${FCX_IMAGE_VERSION}
            --abi ${PYODIDE_ABI} --platform ${PYODIDE_PLATFORM}
            --summary "FreeCAD expression sandbox guest image for Pyodide"
            # Publishing metadata (docs/PyodideHost.md sec 12.3).  PyPI
            # cannot edit these after an upload, so the wheel the build
            # makes is the wheel that gets published, description and all.
            --license "LGPL-2.1-or-later"
            --requires-python "==3.14.*"
            --homepage "https://github.com/realthunder/FreeCAD"
            --description-file ${CMAKE_CURRENT_SOURCE_DIR}/README.md
            --classifier "License :: OSI Approved :: GNU Lesser General Public License v2 or later (LGPLv2+)"
            --classifier "Intended Audience :: Developers"
            --classifier "Topic :: Scientific/Engineering"
            --out ${CMAKE_CURRENT_BINARY_DIR}/unchecked
            $<TARGET_FILE:_fcx_image>
    # dist/ only ever holds a wheel that was read, every entry of it, for
    # paths of this box: one that holds any stops the build here
    COMMAND Python3::Interpreter ${FCX_STAMP_TOOL} --paths ${FCX_WHEEL_UNCHECKED}
    COMMAND ${CMAKE_COMMAND} -E make_directory ${CMAKE_CURRENT_BINARY_DIR}/dist
    COMMAND ${CMAKE_COMMAND} -E copy ${FCX_WHEEL_UNCHECKED} ${FCX_WHEEL}
    DEPENDS _fcx_image ${CMAKE_CURRENT_SOURCE_DIR}/make_wheel.py
            ${CMAKE_CURRENT_SOURCE_DIR}/README.md ${FCX_STAMP_TOOL}
    COMMENT "Wrapping _fcx_image into a wheel, and reading it for paths of this box"
    # The arguments as written: without it only the spaces are escaped, and
    # /bin/sh stops at the parenthesis of the licence classifier.
    VERBATIM)
add_custom_target(fcx_image_wheel ALL DEPENDS ${FCX_WHEEL})
