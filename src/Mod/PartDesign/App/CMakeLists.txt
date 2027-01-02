include_directories(
    ${CMAKE_BINARY_DIR}
    ${CMAKE_SOURCE_DIR}/src
    ${CMAKE_BINARY_DIR}/src
    ${CMAKE_CURRENT_BINARY_DIR}
    # SheetMetal/ finds the module's PreCompiled.h, as Surface's Geom/ does
    ${CMAKE_CURRENT_SOURCE_DIR}
    ${Boost_INCLUDE_DIRS}
    ${OCC_INCLUDE_DIR}
    ${QT_INCLUDE_DIR}
    ${ZLIB_INCLUDE_DIR}
    ${PYTHON_INCLUDE_DIRS}
    ${XercesC_INCLUDE_DIRS}
    ${QT_INCLUDE_DIR}
    ${CMAKE_SOURCE_DIR}/src/3rdParty/json/single_include/nlohmann/
)
link_directories(${OCC_LIBRARY_DIR})

generate_from_xml(BodyPy)
generate_from_xml(FeaturePy)
generate_from_xml(SheetMetalRulePy)
generate_from_xml(SheetMetalExtensionPy)


set(PartDesign_LIBS
    ${OCC_LIBRARIES}
    ${OCC_DEBUG_LIBRARIES}
    Part
    FreeCADApp
)

SET(Features_SRCS
    Feature.cpp
    Feature.h
    FeatureSolid.cpp
    FeatureSolid.h
    SolidBody.cpp
    SolidBody.h
    Body.cpp
    Body.h
    FeatureBase.h
    FeatureBase.cpp
)
SOURCE_GROUP("Features" FILES ${Features_SRCS})

SET(DatumFeatures_SRCS
    ShapeBinder.h
    ShapeBinder.cpp
    DatumPlane.cpp
    DatumPlane.h
    DatumLine.cpp
    DatumLine.h
    DatumPoint.cpp
    DatumPoint.h
    DatumCS.h
    DatumCS.cpp
)
SOURCE_GROUP("DatumFeatures" FILES ${DatumFeatures_SRCS})

SET(FeaturesTransformed_SRCS
    FeatureTransformed.h
    FeatureTransformed.cpp
    FeatureMirrored.h
    FeatureMirrored.cpp
    FeaturePattern.h
    FeaturePattern.cpp
    FeatureLinearPattern.h
    FeatureLinearPattern.cpp
    FeatureGenericPattern.h
    FeatureGenericPattern.cpp
    FeaturePolarPattern.h
    FeaturePolarPattern.cpp
    FeatureCircularPattern.h
    FeatureCircularPattern.cpp
    FeaturePathPattern.h
    FeaturePathPattern.cpp
    FeaturePointPattern.h
    FeaturePointPattern.cpp
    FeatureScaled.h
    FeatureScaled.cpp
    FeatureMultiTransform.h
    FeatureMultiTransform.cpp
)
SOURCE_GROUP("FeaturesTransformed" FILES ${FeaturesTransformed_SRCS})

SET(FeaturesDressUp_SRCS
    FeatureDressUp.cpp
    FeatureDressUp.h
    FeatureFillet.cpp
    FeatureFillet.h
    FeatureChamfer.cpp
    FeatureChamfer.h
    FeatureDraft.cpp
    FeatureDraft.h
    FeatureThickness.cpp
    FeatureThickness.h
    FeatureThicken.cpp
    FeatureThicken.h
    FeatureDefeaturing.cpp
    FeatureDefeaturing.h
)
SOURCE_GROUP("DressUpFeatures" FILES ${FeaturesDressUp_SRCS})

SET(FeaturesSketchBased_SRCS
    ExtrudeUntil.cpp
    ExtrudeUntil.h
    FeatureExtrude.cpp
    FeatureExtrude.h
    FeatureSketchBased.cpp
    FeatureSketchBased.h
    FeaturePad.cpp
    FeaturePad.h
    FeatureExtrusion.cpp
    FeatureExtrusion.h
    FeaturePocket.cpp
    FeaturePocket.h
    FeatureRevolved.cpp
    FeatureRevolved.h
    FeatureRevolution.cpp
    FeatureRevolution.h
    FeatureGroove.cpp
    FeatureGroove.h
    FeatureAddSub.cpp
    FeatureAddSub.h
    FeatureHole.h
    FeatureHole.cpp
    PartDesignParams.h
    PartDesignParams.cpp
    FeatureBoolean.h
    FeatureBoolean.cpp
    FeatureSplit.h
    FeatureSplit.cpp
    FeaturePrimitive.h
    FeaturePrimitive.cpp
    FeaturePipe.h
    FeaturePipe.cpp
    FeatureLoft.h
    FeatureLoft.cpp
    FeatureWrap.h
    FeatureWrap.cpp
    AuxGroup.h
    AuxGroup.cpp
    FeatureHelix.h
    FeatureHelix.cpp
)

SOURCE_GROUP("SketchBasedFeatures" FILES ${FeaturesSketchBased_SRCS})

SET(Module_SRCS
    AppPartDesign.cpp
    AppPartDesignPy.cpp
    PreCompiled.cpp
    PreCompiled.h
)
SOURCE_GROUP("Module" FILES ${Module_SRCS})


# Sheet metal's geometry, no document (docs/SheetMetal.md sec 4.5)
SET(SheetMetal_SRCS
    SheetMetal/BendAllowance.cpp
    SheetMetal/BendAllowance.h
    SheetMetal/Fold.cpp
    SheetMetal/Fold.h
    SheetMetal/Curve.cpp
    SheetMetal/Curve.h
    SheetMetal/Dxf.cpp
    SheetMetal/Dxf.h
    SheetMetal/Flat.cpp
    SheetMetal/Flat.h
    SheetMetal/Model.cpp
    SheetMetal/Model.h
    SheetMetal/Pieces.cpp
    SheetMetal/Pieces.h
    SheetMetal/Profile.cpp
    SheetMetal/Profile.h
    SheetMetal/Recognise.cpp
    SheetMetal/Recognise.h
    SheetMetal/Refold.cpp
    SheetMetal/Refold.h
    SheetMetal/Svg.cpp
    SheetMetal/Svg.h
    FeatureSheetMetalFlatPattern.cpp
    FeatureSheetMetalFlatPattern.h
    FeatureSheetMetalRule.cpp
    FeatureSheetMetalRule.h
    FeatureSheetMetalBaseWall.cpp
    FeatureSheetMetalBaseWall.h
    FeatureSheetMetalConvert.cpp
    FeatureSheetMetalConvert.h
    FeatureSheetMetalExtendWall.cpp
    FeatureSheetMetalExtendWall.h
    FeatureSheetMetalHem.cpp
    FeatureSheetMetalHem.h
    FeatureSheetMetalCornerClosure.cpp
    FeatureSheetMetalCornerClosure.h
    FeatureSheetMetalRip.cpp
    FeatureSheetMetalRip.h
    FeatureSheetMetalCrossBreak.cpp
    FeatureSheetMetalCrossBreak.h
    FeatureSheetMetalForm.cpp
    FeatureSheetMetalForm.h
    FeatureSheetMetalTabSlot.cpp
    FeatureSheetMetalTabSlot.h
    FeatureSheetMetalLoftedFlange.cpp
    FeatureSheetMetalLoftedFlange.h
    FeatureSheetMetalCutout.cpp
    FeatureSheetMetalCutout.h
    FeatureSheetMetalFold.cpp
    FeatureSheetMetalFold.h
    FeatureSheetMetalTab.cpp
    FeatureSheetMetalTab.h
    FeatureSheetMetalJoin.cpp
    FeatureSheetMetalJoin.h
    FeatureSheetMetalBendCuts.cpp
    FeatureSheetMetalBendCuts.h
    SheetMetalCheck.cpp
    SheetMetalCheck.h
    SheetMetalFlat.cpp
    SheetMetalFlat.h
    FeatureSheetMetalFlange.cpp
    FeatureSheetMetalFlange.h
    PropertySheetModel.cpp
    PropertySheetModel.h
    SheetMetalExtension.cpp
    SheetMetalExtension.h
)

# The bend table of a drawing is a spreadsheet (docs/SheetMetal.md sec 5.6)
if(BUILD_SPREADSHEET)
    list(APPEND SheetMetal_SRCS
        FeatureSheetMetalBendTable.cpp
        FeatureSheetMetalBendTable.h
    )
    list(APPEND PartDesign_LIBS Spreadsheet)
    add_definitions(-DPARTDESIGN_WITH_SPREADSHEET)
endif()
SOURCE_GROUP("SheetMetal" FILES ${SheetMetal_SRCS})

SET(Python_SRCS
    BodyPy.xml
    BodyPyImp.cpp
    FeaturePy.xml
    FeaturePyImp.cpp
    SheetMetalRulePy.xml
    SheetMetalRulePyImp.cpp
    SheetMetalExtensionPy.xml
    SheetMetalExtensionPyImp.cpp
)
SOURCE_GROUP("Python" FILES ${Python_SRCS})

SET(PartDesign_SRCS
    ${Features_SRCS}
    ${DatumFeatures_SRCS}
    ${FeaturesTransformed_SRCS}
    ${FeaturesSketchBased_SRCS}
    ${FeaturesDressUp_SRCS}
    ${SheetMetal_SRCS}
    ${Module_SRCS}
    ${Python_SRCS}
)

add_library(PartDesign SHARED ${PartDesign_SRCS})
target_link_libraries(PartDesign ${PartDesign_LIBS})

if(FREECAD_USE_PCH)
    add_definitions(-D_PreComp_)
    GET_MSVC_PRECOMPILED_SOURCE("PreCompiled.cpp" PartDesign_CPP_SRCS ${PartDesign_SRCS})
    ADD_MSVC_PRECOMPILED_HEADER(PartDesign PreCompiled.h PreCompiled.cpp PartDesign_CPP_SRCS)
endif(FREECAD_USE_PCH)

SET_BIN_DIR(PartDesign _PartDesign /Mod/PartDesign)
SET_PYTHON_PREFIX_SUFFIX(PartDesign)

INSTALL(TARGETS PartDesign DESTINATION ${CMAKE_INSTALL_LIBDIR})

