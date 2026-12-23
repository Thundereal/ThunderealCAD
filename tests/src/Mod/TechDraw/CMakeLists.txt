# TechDraw's own App tests. An executable of its own, linking TechDraw and
# what it needs, registered with one add_test like the focused suites in
# tests/src/Mod/Part.
add_executable(TechDrawRestore_tests_run
    ${CMAKE_CURRENT_SOURCE_DIR}/App/RestoreOwnership.cpp
    ${CMAKE_CURRENT_SOURCE_DIR}/App/FormatOwnership.cpp
    ${CMAKE_CURRENT_SOURCE_DIR}/App/FaceHoles.cpp
    ${CMAKE_CURRENT_SOURCE_DIR}/App/CosmeticCopyOwnership.cpp
    ${CMAKE_CURRENT_SOURCE_DIR}/App/HatchColors.cpp
    ${CMAKE_CURRENT_SOURCE_DIR}/App/CentreLineLayout.cpp)
target_include_directories(TechDrawRestore_tests_run PUBLIC
    ${CMAKE_SOURCE_DIR}
    ${CMAKE_SOURCE_DIR}/src
    ${CMAKE_BINARY_DIR}/src
    ${OCC_INCLUDE_DIR}
    ${Python3_INCLUDE_DIRS}
    ${XercesC_INCLUDE_DIRS}
    ${QtCore_INCLUDE_DIRS}
    ${QtGui_INCLUDE_DIRS}
)
target_link_directories(TechDrawRestore_tests_run PRIVATE
    ${OCC_LIBRARY_DIR}
)
target_link_libraries(TechDrawRestore_tests_run gtest_main TechDraw)
add_test(NAME TechDrawRestore_tests_run COMMAND TechDrawRestore_tests_run)
