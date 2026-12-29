# Spreadsheet's own App tests: an executable of its own, registered with one
# add_test like TechDraw's
add_executable(SpreadsheetRestore_tests_run
    ${CMAKE_CURRENT_SOURCE_DIR}/App/CellTexts.cpp)
target_include_directories(SpreadsheetRestore_tests_run PUBLIC
    ${CMAKE_SOURCE_DIR}
    ${CMAKE_SOURCE_DIR}/src
    ${CMAKE_BINARY_DIR}/src
    ${Python3_INCLUDE_DIRS}
    ${XercesC_INCLUDE_DIRS}
    ${QtCore_INCLUDE_DIRS}
)
target_link_libraries(SpreadsheetRestore_tests_run gtest_main Spreadsheet)
# Importing the module is what registers its types, and a test binary is not
# where the program looks for modules: it is handed the built ones' folders
target_compile_definitions(SpreadsheetRestore_tests_run PRIVATE
    FC_BUILD_LIB_DIR="${CMAKE_BINARY_DIR}/lib"
    FC_BUILD_MOD_SPREADSHEET_DIR="${CMAKE_BINARY_DIR}/Mod/Spreadsheet")
add_test(NAME SpreadsheetRestore_tests_run COMMAND SpreadsheetRestore_tests_run)
