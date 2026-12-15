# SPDX-License-Identifier: LGPL-2.1-or-later
#
# Writes the drawing templates that carry FreeCAD's logo or name in their
# title block into OUT, with the logo and name THUNDEREAL_IDENTITY picks. Off
# writes each template as it is. BRAND on:
#   - the ISO 7200 templates draw the logo in a group of its own, freecad-logo:
#     its paths are swapped for those of LOGO;
#   - the others draw it as an F and a gear in a group of the drawing's
#     (g3813 and its copies): the two paths are swapped for LOGO's, in a group
#     that fits them to the box the F and the gear filled;
#   - a text on the sheet that names FreeCAD names APP_NAME instead ("FreeCAD
#     DRAWING", the ISO 7200 placeholder). Field names, which Update template
#     fields reads, and the SVG's metadata are left as they are.
# Each group keeps its id and placement, so a template that hides the logo
# with display:none still does.
#
#   cmake -DSRC=<Templates> -DOUT=<dir> -DLOGO=<thundereal-logo.svg> -DBRAND=ON|OFF
#         -DAPP_NAME=<name> -P BrandTemplates.cmake
#
# A file is rewritten only when its content changes.

file(READ "${LOGO}" logo)
string(REGEX MATCHALL "<path [^>]*/>" logo_paths "${logo}")
if(NOT logo_paths)
    message(FATAL_ERROR "no paths in ${LOGO}")
endif()
# Joined with \2, the whitespace the template puts before its first path.
string(REPLACE ";" "\\2" logo_paths "${logo_paths}")

# The F and the gear, by the start of their path data.
set(f_path "d=\"m-216\\.14 7\\.2708")
set(gear_path "d=\"m-161\\.05 23\\.812")
# LOGO is drawn in the frame of the ISO 7200 logo's group; the F and the gear
# are the same logo in a frame 6.2407 times larger (their outlines measured
# 66.956 x 62.639 against 10.727 x 10.039), centred at (-183.617, 37.635)
# where the ISO one is centred at (5.341, 4.997).
set(gear_frame "matrix(6.2407 0 0 6.2407 -216.949 6.451)")
if(BRAND AND NOT APP_NAME)
    message(FATAL_ERROR "BRAND on needs APP_NAME, the name the program goes by")
endif()

file(GLOB templates "${SRC}/*.svg")
foreach(template ${templates})
    file(READ "${template}" text)
    set(iso_logo OFF)
    set(gear_logo OFF)
    set(named OFF)
    if(text MATCHES "<g id=\"freecad-logo\"")
        set(iso_logo ON)
    endif()
    if(text MATCHES "${gear_path}")
        set(gear_logo ON)
    endif()
    if(text MATCHES "<t(span|ext)[^>]*>[^<]*FreeCAD")
        set(named ON)
    endif()
    if(NOT iso_logo AND NOT gear_logo AND NOT named)
        continue()
    endif()
    if(BRAND AND iso_logo)
        string(REGEX REPLACE
               "(<g id=\"freecad-logo\"[^>]*>)([^<]*)(<path[^>]*>[^<]*)*<path[^>]*>([^<]*)</g>"
               "\\1\\2${logo_paths}\\4</g>" branded "${text}")
        if(branded STREQUAL text)
            message(FATAL_ERROR "the logo group in ${template} is not a group of paths")
        endif()
        string(REPLACE "hide FreeCAD Logo" "hide the logo" branded "${branded}")
        set(text "${branded}")
    endif()
    if(BRAND AND gear_logo)
        string(REGEX REPLACE
               "(<g id=\"g3813[^\"]*\"[^>]*>)([^<]*)<path[^>]*${f_path}[^>]*>[^<]*<path[^>]*${gear_path}[^>]*>([^<]*)</g>"
               "\\1\\2<g id=\"thundereal-logo-frame\" transform=\"${gear_frame}\">${logo_paths}</g>\\3</g>"
               branded "${text}")
        if(branded STREQUAL text)
            message(FATAL_ERROR "the F and the gear in ${template} are not a group of two paths")
        endif()
        set(text "${branded}")
    endif()
    if(BRAND AND named)
        string(REGEX REPLACE "(<t(span|ext)[^>]*>[^<]*)FreeCAD" "\\1${APP_NAME}" text "${text}")
    endif()
    get_filename_component(name "${template}" NAME)
    set(old "")
    if(EXISTS "${OUT}/${name}")
        file(READ "${OUT}/${name}" old)
    endif()
    if(NOT old STREQUAL text)
        file(WRITE "${OUT}/${name}" "${text}")
    endif()
endforeach()
