# SPDX-License-Identifier: LGPL-2.1-or-later
# Puts one pyodide package wheel into the build tree's Pyodide mirror,
# checked against the sha256 the runtime's pyodide-lock.json gives it
# (src/App/CMakeLists.txt, PyodideData; docs/Testing.md, "The sandbox
# runtime"). Run as a script:
#
#   cmake -DFILE=<wheel file name> -DSHA256=<from the lock> -DSOURCE=<dir>
#         -DDOWNLOADS=<dir> -DURL=<base URL> -DDEST=<dir> -P stage_package.cmake
#
# Taken from, in order: DEST itself when it already holds the right file,
# SOURCE (the pyodide distribution FREECAD_PYODIDE_DIR names), DOWNLOADS (a
# wheel kept from an earlier download, or placed there by hand on a box
# that fetches through a relay), else downloaded from URL<file> into
# DOWNLOADS. A file whose hash is wrong is an error, never used and never
# silently replaced.
foreach(var FILE SHA256 DOWNLOADS URL DEST)
    if(NOT ${var})
        message(FATAL_ERROR "stage_package.cmake: ${var} must be set")
    endif()
endforeach()

function(_hash_ok path out)
    set(${out} FALSE PARENT_SCOPE)
    if(EXISTS "${path}")
        file(SHA256 "${path}" _have)
        if(_have STREQUAL SHA256)
            set(${out} TRUE PARENT_SCOPE)
        else()
            message(FATAL_ERROR "${path} has sha256 ${_have}, but the pyodide lock gives "
                                "${SHA256}: remove it, or put the right file there")
        endif()
    endif()
endfunction()

_hash_ok("${DEST}/${FILE}" _ok)
if(_ok)
    # newer than the lock, so the build does not ask again
    file(TOUCH_NOCREATE "${DEST}/${FILE}")
    return()
endif()

set(_from "")
if(SOURCE)
    _hash_ok("${SOURCE}/${FILE}" _ok)
    if(_ok)
        set(_from "${SOURCE}/${FILE}")
    endif()
endif()
if(NOT _from)
    _hash_ok("${DOWNLOADS}/${FILE}" _ok)
    if(_ok)
        set(_from "${DOWNLOADS}/${FILE}")
    endif()
endif()
if(NOT _from)
    file(MAKE_DIRECTORY "${DOWNLOADS}")
    set(_part "${DOWNLOADS}/${FILE}.part")
    message(STATUS "Downloading ${URL}${FILE}")
    file(DOWNLOAD "${URL}${FILE}" "${_part}"
         EXPECTED_HASH SHA256=${SHA256}
         TIMEOUT 600
         STATUS _status)
    list(GET _status 0 _code)
    if(NOT _code EQUAL 0)
        list(GET _status 1 _why)
        file(REMOVE "${_part}")
        message(FATAL_ERROR "Could not download ${URL}${FILE}: ${_why}. Place the file, "
                            "sha256 ${SHA256}, in ${DOWNLOADS} and build again, or set "
                            "FREECAD_PYODIDE_PACKAGES empty to carry no packages")
    endif()
    file(RENAME "${_part}" "${DOWNLOADS}/${FILE}")
    set(_from "${DOWNLOADS}/${FILE}")
endif()
file(MAKE_DIRECTORY "${DEST}")
file(COPY_FILE "${_from}" "${DEST}/${FILE}")
message(STATUS "Staged ${FILE} from ${_from}")
