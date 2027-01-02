if(BUILD_EXPR_IMAGE_HOST)
    set(ExpressionImageHost_TEST_SRC
        ${CMAKE_CURRENT_SOURCE_DIR}/ExpressionImageHost.cpp)
    if(BUILD_EXPR_PYODIDE_HOST)
        list(APPEND ExpressionImageHost_TEST_SRC
            ${CMAKE_CURRENT_SOURCE_DIR}/ExpressionPyodide.cpp)
    endif()
else()
    set(ExpressionImageHost_TEST_SRC)
endif()

target_sources(
    Tests_run
        PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/Application.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/BlobNames.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/NamesOnly.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/BrandText.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/Branding.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/CacheSweep.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/Document.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/BackupOrder.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/SaveFails.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/ServiceWorkers.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/Expression.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/ExpressionSecurity.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/ExpressionSecurityRuntime.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/FileElsewhere.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/FormulaText.cpp
            ${ExpressionImageHost_TEST_SRC}
            ${CMAKE_CURRENT_SOURCE_DIR}/LibraryPaths.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/LinkWays.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/License.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/LocalSockets.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/Metadata.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/OriginalHeld.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/ParamRegistry.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/ParamThreads.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/Property.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/ProjectFile.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/PartGroupMode.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/PropertyStep.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/ProxyImport.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/Sentence.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/TransactionLog.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/TransactionMeasure.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/TypeImport.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/TypeRename.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/UnreadPiece.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/WriteScope.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/LinksInCommands.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/XLinkOwnerClosed.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/XLinkSnapshot.cpp
)
set_source_files_properties(${CMAKE_CURRENT_SOURCE_DIR}/FormulaText.cpp
    TARGET_DIRECTORY Tests_run
    PROPERTIES COMPILE_DEFINITIONS
    "FC_TEST_FORMULAS=\"${CMAKE_CURRENT_SOURCE_DIR}/FormulaTexts.txt\"")
# Its calls go to real helpers, which the console program runs
set_source_files_properties(${CMAKE_CURRENT_SOURCE_DIR}/ServiceWorkers.cpp
    TARGET_DIRECTORY Tests_run
    PROPERTIES COMPILE_DEFINITIONS "FC_TEST_CONSOLE_PROGRAM=\"$<TARGET_FILE:FreeCADMainCmd>\"")
add_dependencies(Tests_run FreeCADMainCmd)

# The curves of an animation track and the animation codec of the property
# types (docs/Animation.md sec 3.12, 4): App alone, with Qt Core for checking
# the easing against QEasingCurve.
add_executable(Animation_tests_run ${CMAKE_CURRENT_SOURCE_DIR}/Animation.cpp)
target_include_directories(Animation_tests_run PRIVATE
    ${CMAKE_SOURCE_DIR}
    ${CMAKE_SOURCE_DIR}/src
    ${CMAKE_BINARY_DIR}/src
    ${Python3_INCLUDE_DIRS}
    ${XercesC_INCLUDE_DIRS}
    ${QtCore_INCLUDE_DIRS})
target_link_libraries(Animation_tests_run gtest_main FreeCADApp FreeCADBase ${QtCore_LIBRARIES})
add_test(NAME Animation_tests_run COMMAND Animation_tests_run)

# The deferred archive-entry restore (docs/DocumentLoad.md §14) is App's own
# machinery -- park, serve, cancel, flush -- and is tested with a stand-in
# property rather than Part's shape, so the suite links no geometry kernel.
# An executable of its own, like the other focused suites here.
add_executable(DeferredLoad_tests_run ${CMAKE_CURRENT_SOURCE_DIR}/DeferredLoad.cpp)
target_include_directories(DeferredLoad_tests_run PRIVATE
    ${CMAKE_SOURCE_DIR}
    ${CMAKE_SOURCE_DIR}/src
    ${CMAKE_BINARY_DIR}/src
    ${Python3_INCLUDE_DIRS}
    ${XercesC_INCLUDE_DIRS})
target_link_libraries(DeferredLoad_tests_run gtest_main FreeCADApp FreeCADBase)
add_test(NAME DeferredLoad_tests_run COMMAND DeferredLoad_tests_run)

# The per field material storage (docs/ShapeAppearanceDesign.md §3) is a
# property and nothing else -- no document, no view provider, no renderer --
# so it gets an executable of its own like the suites below.
add_executable(PropertyAppearanceList_tests_run
               ${CMAKE_CURRENT_SOURCE_DIR}/PropertyAppearanceList.cpp)
target_include_directories(PropertyAppearanceList_tests_run PRIVATE
    ${CMAKE_SOURCE_DIR}
    ${CMAKE_SOURCE_DIR}/src
    ${CMAKE_BINARY_DIR}/src
    ${Python3_INCLUDE_DIRS}
    ${XercesC_INCLUDE_DIRS})
target_link_libraries(PropertyAppearanceList_tests_run gtest_main FreeCADApp FreeCADBase)
add_test(NAME PropertyAppearanceList_tests_run COMMAND PropertyAppearanceList_tests_run)

# The look of a shape's elements, held by the object
# (docs/ShapeAppearanceDesign.md sec 14): the property on an object with no
# shape, so App alone.
add_executable(PropertyElementAppearance_tests_run
               ${CMAKE_CURRENT_SOURCE_DIR}/PropertyElementAppearance.cpp)
target_include_directories(PropertyElementAppearance_tests_run PRIVATE
    ${CMAKE_SOURCE_DIR}
    ${CMAKE_SOURCE_DIR}/src
    ${CMAKE_BINARY_DIR}/src
    ${Python3_INCLUDE_DIRS}
    ${XercesC_INCLUDE_DIRS})
target_link_libraries(PropertyElementAppearance_tests_run gtest_main FreeCADApp FreeCADBase)
add_test(NAME PropertyElementAppearance_tests_run COMMAND PropertyElementAppearance_tests_run)

# The multi-file blob referrer (docs/MaterialStorage.md sec 16): a named set
# of files a document travels with. Needs a real document for its blob store
# and its save/reopen, and nothing else -- an executable of its own like the
# focused suites above.
add_executable(PropertyFileIncludedList_tests_run
               ${CMAKE_CURRENT_SOURCE_DIR}/PropertyFileIncludedList.cpp)
target_include_directories(PropertyFileIncludedList_tests_run PRIVATE
    ${CMAKE_SOURCE_DIR}
    ${CMAKE_SOURCE_DIR}/src
    ${CMAKE_BINARY_DIR}/src
    ${Python3_INCLUDE_DIRS}
    ${XercesC_INCLUDE_DIRS})
target_link_libraries(PropertyFileIncludedList_tests_run gtest_main FreeCADApp FreeCADBase)
add_test(NAME PropertyFileIncludedList_tests_run COMMAND PropertyFileIncludedList_tests_run)

add_executable(MaterialXDocument_tests_run
               ${CMAKE_CURRENT_SOURCE_DIR}/MaterialXDocument.cpp)
target_include_directories(MaterialXDocument_tests_run PRIVATE
    ${CMAKE_SOURCE_DIR}
    ${CMAKE_SOURCE_DIR}/src
    ${CMAKE_BINARY_DIR}/src
    ${Python3_INCLUDE_DIRS}
    ${XercesC_INCLUDE_DIRS})
target_link_libraries(MaterialXDocument_tests_run gtest_main FreeCADApp FreeCADBase)
add_test(NAME MaterialXDocument_tests_run COMMAND MaterialXDocument_tests_run)

# The restore-drain scope (docs/DocumentLoad.md §13) is App's own machinery
# too -- a status bit and the two touch paths that honor it -- and needs no
# more than a document with an object in it. Its own executable for the same
# reason as the suite above.
add_executable(RestoreDrain_tests_run ${CMAKE_CURRENT_SOURCE_DIR}/RestoreDrain.cpp)
target_include_directories(RestoreDrain_tests_run PRIVATE
    ${CMAKE_SOURCE_DIR}
    ${CMAKE_SOURCE_DIR}/src
    ${CMAKE_BINARY_DIR}/src
    ${Python3_INCLUDE_DIRS}
    ${XercesC_INCLUDE_DIRS})
target_link_libraries(RestoreDrain_tests_run gtest_main FreeCADApp FreeCADBase)
add_test(NAME RestoreDrain_tests_run COMMAND RestoreDrain_tests_run)

# The recompute passing over an object that waits for its inputs
# (DocumentObject::waitsForInputs, register 297): the engine's own rule,
# shown on a plain object with no workbench in it.
add_executable(HalfRead_tests_run ${CMAKE_CURRENT_SOURCE_DIR}/HalfRead.cpp)
target_include_directories(HalfRead_tests_run PRIVATE
    ${CMAKE_SOURCE_DIR}
    ${CMAKE_SOURCE_DIR}/src
    ${CMAKE_BINARY_DIR}/src
    ${Python3_INCLUDE_DIRS}
    ${XercesC_INCLUDE_DIRS})
target_link_libraries(HalfRead_tests_run gtest_main FreeCADApp FreeCADBase)
add_test(NAME HalfRead_tests_run COMMAND HalfRead_tests_run)

add_executable(WaitsForInputs_tests_run ${CMAKE_CURRENT_SOURCE_DIR}/WaitsForInputs.cpp)
target_include_directories(WaitsForInputs_tests_run PRIVATE
    ${CMAKE_SOURCE_DIR}
    ${CMAKE_SOURCE_DIR}/src
    ${CMAKE_BINARY_DIR}/src
    ${Python3_INCLUDE_DIRS}
    ${XercesC_INCLUDE_DIRS})
target_link_libraries(WaitsForInputs_tests_run gtest_main FreeCADApp FreeCADBase)
add_test(NAME WaitsForInputs_tests_run COMMAND WaitsForInputs_tests_run)

# The element-map core -- IndexedName, MappedName, MappedElement, the
# StringHasher that backs them, ElementMap itself, and ComplexGeoData's
# serialization of the map -- is the oldest part of the topological-naming
# work and the least covered. These suites arrived from upstream in 2023 and
# then sat unbuilt in Tests_run for two years. Give them an executable of
# their own, like the suites above, so they actually run.
#
# ElementMap.cpp drives the map through ComplexGeoData rather than
# constructing Data::ElementMap, which this fork keeps inside its own
# translation unit. See the comment at the top of that file, and
# docs/UpstreamNameMap.md section 7.
add_executable(Toponaming_tests_run
    ${CMAKE_CURRENT_SOURCE_DIR}/ComplexGeoData.cpp
    ${CMAKE_CURRENT_SOURCE_DIR}/ElementMap.cpp
    ${CMAKE_CURRENT_SOURCE_DIR}/ElementNamingUtils.cpp
    ${CMAKE_CURRENT_SOURCE_DIR}/IndexedName.cpp
    ${CMAKE_CURRENT_SOURCE_DIR}/MappedElement.cpp
    ${CMAKE_CURRENT_SOURCE_DIR}/MappedName.cpp
    ${CMAKE_CURRENT_SOURCE_DIR}/StringHasher.cpp)
target_include_directories(Toponaming_tests_run PRIVATE
    ${CMAKE_SOURCE_DIR}
    ${CMAKE_SOURCE_DIR}/src
    ${CMAKE_BINARY_DIR}/src
    ${Python3_INCLUDE_DIRS}
    ${XercesC_INCLUDE_DIRS})
target_link_libraries(Toponaming_tests_run gtest_main FreeCADApp FreeCADBase
    ${QtCore_LIBRARIES} fmt::fmt)
add_test(NAME Toponaming_tests_run COMMAND Toponaming_tests_run)
