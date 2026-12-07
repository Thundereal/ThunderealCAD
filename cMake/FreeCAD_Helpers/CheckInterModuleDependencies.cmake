macro(CheckInterModuleDependencies)
    # ==============================================================================
    #inter-module dependencies

    # Takes a dependent module followed by a variable-length list of prerequisite
    # modules. The rules are only recorded here; they are applied together at
    # the end of this macro, to a fixpoint, so that a module turned off by a
    # later rule still turns off the modules that require it, whatever the
    # order of the calls. A dependent whose prerequisite is off is turned off,
    # not an error -- a developer turns modules off to build faster, and
    # BUILD_IMPORT=OFF relies on Area, BIM, CAM, PMI and TechDraw going with it
    # -- and one warning at the end names every module turned off and why.
    # (A function, and ARGN read by name: the enclosing macro would replace a
    # written-out ARGN reference with its own empty one.)
    set(_FC_MOD_RULES "")
    function(REQUIRES_MODS dependent)
        list(JOIN ARGN "," _fc_prerequisites)
        set(_FC_MOD_RULES ${_FC_MOD_RULES} "${dependent}=${_fc_prerequisites}" PARENT_SCOPE)
    endfunction(REQUIRES_MODS)

    # Area's Python module reads DXF through Import's dxf.h (AreaDxf.cpp,
    # libarea's read_dxf), and TechDraw writes DXF through Import's
    # ImpExpDxfWrite (AppTechDrawPy.cpp): both link Import. Without these, a
    # BUILD_IMPORT=OFF configure passed and the link failed on a bare
    # Import.lib. Off with Area go CAM and BIM, which require it below.
    REQUIRES_MODS(BUILD_AREA               BUILD_PART BUILD_IMPORT)
    # Assembly links Part, Materials, PartDesign and Spreadsheet (BomObject).
    # Its Python does not load without the GUI yet (FreeCADGui, pivy, PySide
    # imported at the top of JointObject.py and Preferences.py).
    REQUIRES_MODS(BUILD_ASSEMBLY           BUILD_PART BUILD_MATERIAL BUILD_PART_DESIGN BUILD_SPREADSHEET)
    # BIM needs the 2D area engine for opening subtractions. It takes it from
    # BUILD_AREA and not from BUILD_CAM, because REQUIRES_MODS turns a
    # dependent module off rather than erroring, so depending on an optional
    # CAM workbench would make BIM disappear from any build without it.
    REQUIRES_MODS(BUILD_BIM                BUILD_PART BUILD_MESH BUILD_MESH_PART BUILD_DRAFT BUILD_AREA)
    REQUIRES_MODS(BUILD_DRAFT              BUILD_SKETCHER)
    REQUIRES_MODS(BUILD_DRAWING            BUILD_PART BUILD_SPREADSHEET)
    REQUIRES_MODS(BUILD_FEM                BUILD_PART)
    # Fluid links Part; Assembly only when that is built (FLUID_WITH_ASSEMBLY).
    REQUIRES_MODS(BUILD_FLUID              BUILD_PART)
    REQUIRES_MODS(BUILD_IDF                BUILD_PART)
    REQUIRES_MODS(BUILD_IMPORT             BUILD_PART)
    REQUIRES_MODS(BUILD_INSPECTION         BUILD_MESH BUILD_POINTS BUILD_PART)
    REQUIRES_MODS(BUILD_JTREADER           BUILD_MESH)
    # Not BUILD_SMESH: MeshPart's only use of it, Mesher.cpp/.h, is behind
    # HAVE_SMESH, and BUILD_SMESH is not an option a user can set -- it is
    # turned on by BUILD_FEM alone. Requiring it here silently disabled
    # MeshPart on every build without FEM, and with it OpenSCAD, FlatMesh and
    # BIM's SH3D importer.
    REQUIRES_MODS(BUILD_MEASURE            BUILD_PART)
    REQUIRES_MODS(BUILD_MESH_PART          BUILD_PART BUILD_MESH)
    REQUIRES_MODS(BUILD_FLAT_MESH          BUILD_MESH_PART)
    REQUIRES_MODS(BUILD_OPENSCAD           BUILD_MESH_PART BUILD_DRAFT)
    REQUIRES_MODS(BUILD_PART               BUILD_MATERIAL)
    REQUIRES_MODS(BUILD_PART_DESIGN        BUILD_SKETCHER)
    # REQUIRES_MODS(BUILD_CAM                BUILD_PART BUILD_MESH BUILD_ROBOT)
    REQUIRES_MODS(BUILD_CAM                BUILD_PART BUILD_MESH BUILD_AREA)
    REQUIRES_MODS(BUILD_PMI                BUILD_PART BUILD_IMPORT)
    REQUIRES_MODS(BUILD_REVERSEENGINEERING BUILD_PART BUILD_MESH BUILD_POINTS)
    REQUIRES_MODS(BUILD_ROBOT              BUILD_PART)
    REQUIRES_MODS(BUILD_SANDBOX            BUILD_PART BUILD_MESH)
    REQUIRES_MODS(BUILD_SKETCHER           BUILD_PART)
    # Not BUILD_DRAFT: nothing in Spreadsheet uses Draft (the rule came from
    # upstream in 2019), and requiring it dropped Spreadsheet -- and with it
    # Assembly -- from every build without Draft.
    REQUIRES_MODS(BUILD_SURFACE            BUILD_PART)
    # TechDraw links Measure (DrawViewDimension, DrawViewBalloon) and loads it
    # at import; Measure needs only Part.
    REQUIRES_MODS(BUILD_TECHDRAW           BUILD_PART BUILD_SPREADSHEET BUILD_IMPORT BUILD_MEASURE)

    # Apply the rules until none turns anything more off.
    set(_FC_MODS_TURNED_OFF "")
    set(_fc_changed TRUE)
    while(_fc_changed)
        set(_fc_changed FALSE)
        foreach(_fc_rule IN LISTS _FC_MOD_RULES)
            string(REPLACE "=" ";" _fc_rule "${_fc_rule}")
            list(GET _fc_rule 0 _fc_dependent)
            list(GET _fc_rule 1 _fc_prerequisites)
            string(REPLACE "," ";" _fc_prerequisites "${_fc_prerequisites}")
            if(${_fc_dependent})
                foreach(_fc_prerequisite IN LISTS _fc_prerequisites)
                    if(NOT ${_fc_prerequisite})
                        set(${_fc_dependent} OFF)
                        list(APPEND _FC_MODS_TURNED_OFF
                             "  ${_fc_dependent}: requires ${_fc_prerequisite}, which is off")
                        set(_fc_changed TRUE)
                        break()
                    endif()
                endforeach()
            endif()
        endforeach()
    endwhile()
    if(_FC_MODS_TURNED_OFF)
        list(JOIN _FC_MODS_TURNED_OFF "\n" _fc_report)
        message(WARNING "These modules are turned off, because a module they require is:\n"
                        "${_fc_report}\n"
                        "Turn the required module on to build them.")
    endif()
endmacro(CheckInterModuleDependencies)
