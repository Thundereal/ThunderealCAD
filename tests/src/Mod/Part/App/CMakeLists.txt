
target_sources(
    Part_tests_run
        PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/TopoShape.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/TopoShapeSearch.cpp
            # TopoShapeCache.cpp tests upstream's src/Mod/Part/App/TopoShapeCache
            # class, which this fork does not build -- the two source files are
            # commented out of src/Mod/Part/App/CMakeLists.txt because the fork
            # keeps its own cache and ShapeRelationKey inside TopoShapeEx.cpp,
            # file-local. So Part.so exports neither symbol and the suite cannot
            # link. Re-enable this together with that source, never before.
            # ${CMAKE_CURRENT_SOURCE_DIR}/TopoShapeCache.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/FaceMakerUnified.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/FeaturePartCommon.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/FeaturePartCut.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/FeaturePartFuse.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/FeaturePartRender.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/TransactionLogShape.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/ImmutableShape.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/DamagedStringTable.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/LostReads.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/ShapeDiff.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/ElementAppearance.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/OcctCacheQuery.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/OffsetFixLevel.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/FilletFixLevel.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/ThickSolidHistory.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/RefineSource.cpp
            # ${CMAKE_CURRENT_SOURCE_DIR}/FeatureFillet.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/PartTestHelpers.cpp
)
