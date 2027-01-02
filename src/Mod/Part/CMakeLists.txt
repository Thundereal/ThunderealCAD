
add_subdirectory(App)
if(BUILD_GUI)
    add_subdirectory(Gui)
endif(BUILD_GUI)

set(Part_Scripts
    Init.py
    JoinFeatures.py
    MakeBottle.py
    PartEnums.py
    TestPartApp.py
)

if(BUILD_GUI)
    list (APPEND Part_Scripts
          InitGui.py
          TestPartGui.py
    )
endif(BUILD_GUI)

set(AttachmentEditor_Scripts
    AttachmentEditor/__init__.py
    AttachmentEditor/Commands.py
    AttachmentEditor/FrozenClass.py
    AttachmentEditor/TaskAttachmentEditor.py
    AttachmentEditor/TaskAttachmentEditor.ui
)

set(PartElements_Scripts
    PartElements/__init__.py
)

if(BUILD_GUI)
    list (APPEND PartElements_Scripts
          PartElements/TaskElements.py
    )
endif(BUILD_GUI)

set(BasicShapes_Scripts
    BasicShapes/__init__.py
    BasicShapes/Shapes.py
    BasicShapes/Utils.py
)

if(BUILD_GUI)
    list (APPEND BasicShapes_Scripts
          BasicShapes/ShapeContent.py
          BasicShapes/CommandShapes.py
          BasicShapes/ViewProviderShapes.py
          BasicShapes/TaskTube.ui
    )
endif(BUILD_GUI)

set(BOPTools_Scripts
    BOPTools/__init__.py
    BOPTools/BOPFeatures.py
    BOPTools/GeneralFuseResult.py
    BOPTools/JoinAPI.py
    BOPTools/JoinFeatures.py
    BOPTools/ShapeMerge.py
    BOPTools/SplitAPI.py
    BOPTools/SplitFeatures.py
    BOPTools/Utils.py
)

set(CompoundTools_Scripts
    CompoundTools/__init__.py
    CompoundTools/_CommandCompoundFilter.py
    CompoundTools/_CommandExplodeCompound.py
    CompoundTools/CompoundFilter.py
    CompoundTools/Explode.py
)

set(Part_tests
    parttests/__init__.py
    parttests/Geom2d_tests.py
    parttests/part_test_objects.py
    parttests/regression_tests.py
    parttests/MeshServiceTest.py
    parttests/TestFaceMakerUnifiedPlanar.py
    parttests/TestFaceMakerUnifiedNonPlanar.py
    parttests/ShapeListTest.py
    parttests/CurveOnSurfaceTest.py
    parttests/GeometrySaveTest.py
    parttests/ShapeContentsSaveTest.py
    parttests/MeshFaceNormalsSaveTest.py
    parttests/MigrationVersionTest.py
    parttests/DeferredShapeUndoTest.py
    parttests/UndoOutOfErrorTest.py
    parttests/ShapeDiffTest.py
    parttests/TextOutOfPythonTest.py
    parttests/TopoShapeListTest.py
    parttests/ColorPerFaceTest.py
    parttests/ElementAppearanceTest.py
    parttests/ExportKeepsFileTest.py
    parttests/DamagedEntryTest.py
    parttests/EntryLengthTest.py
    parttests/LostFileSaveTest.py
    parttests/FolderValuesTest.py
    parttests/HeldAtTheOpenTest.py
    parttests/UnreadFileKeptTest.py
    parttests/UnreadObjectTest.py
    parttests/UnreadPieceTest.py
    parttests/LostFileReadersTest.py
    parttests/OtherLanguageTest.py
    parttests/UnreadFileTest.py
    parttests/CountInTextTest.py
    parttests/CountOfItemsTest.py
    parttests/ClosedFacesTest.py
    parttests/LostListsTest.py
    parttests/ElementNameTest.py
    parttests/ElementTest.py
    parttests/ElementsPanelTest.py
    parttests/HLRProjectionTest.py
    parttests/OddTextTest.py
    parttests/PrimitiveNamesTest.py
    parttests/TestLinkArray.py
    parttests/FilletCornerTest.py
    parttests/occt_fork.py
    parttests/OffsetFacesTest.py
    parttests/OffsetFixLevelTest.py
    parttests/Offset2DTest.py
    parttests/dome_fillet_r3.brep
    parttests/FilletFixLevelTest.py
    parttests/KernelReportTest.py
    parttests/ShapeCacheUnlistedTest.py
    parttests/LinkInItselfTest.py
    parttests/issue631_arm.brep
)

add_custom_target(PartScripts ALL SOURCES
    ${Part_Scripts}
    ${AttachmentEditor_Scripts}
    ${PartElements_Scripts}
    ${BasicShapes_Scripts}
    ${BOPTools_Scripts}
    ${CompoundTools_Scripts}
    ${Part_tests}
)

fc_target_copy_resource(PartScripts
    ${CMAKE_CURRENT_SOURCE_DIR}
    ${CMAKE_BINARY_DIR}/Mod/Part
    ${Part_Scripts}
    ${AttachmentEditor_Scripts}
    ${PartElements_Scripts}
    ${BasicShapes_Scripts}
    ${BOPTools_Scripts}
    ${CompoundTools_Scripts}
    ${Part_tests}
)

INSTALL(
    FILES
        ${Part_Scripts}
    DESTINATION
        Mod/Part
)

INSTALL(
    FILES
        ${AttachmentEditor_Scripts}
    DESTINATION
        Mod/Part/AttachmentEditor
)

INSTALL(
    FILES
        ${BasicShapes_Scripts}
    DESTINATION
        Mod/Part/BasicShapes
)

INSTALL(
    FILES
        ${PartElements_Scripts}
    DESTINATION
        Mod/Part/PartElements
)

INSTALL(
    FILES
        ${BOPTools_Scripts}
    DESTINATION
        Mod/Part/BOPTools
)

INSTALL(
    FILES
        ${CompoundTools_Scripts}
    DESTINATION
        Mod/Part/CompoundTools
)

INSTALL(
    FILES
        ${Part_tests}
    DESTINATION
        Mod/Part/parttests
)
