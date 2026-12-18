add_subdirectory(Base)
add_subdirectory(App)
add_subdirectory(Gui)
add_subdirectory(Misc)
add_subdirectory(Mod)
add_subdirectory(zipios++)

# A default TIMEOUT of 600 s for every row registered under tests/src that
# sets none of its own; a row's own TIMEOUT is left alone. Without one a hung
# test holds the run until somebody stops it: SceneDump_tests_run sat 7.5 h in
# process exit on one Windows box (register 630), every case passed. Last, so
# that every add_test() in the subdirectories above has run.
#
# 3.28 for get_property/set_property(TEST ... DIRECTORY); the project asks for
# 3.16, and an older cmake keeps what it had: no default timeout.
set(FC_TESTS_SRC_TIMEOUT 600)
if(CMAKE_VERSION VERSION_GREATER_EQUAL 3.28)
    function(fc_default_test_timeout dir)
        get_property(_tests DIRECTORY ${dir} PROPERTY TESTS)
        foreach(_test IN LISTS _tests)
            get_property(_own TEST ${_test} DIRECTORY ${dir} PROPERTY TIMEOUT SET)
            if(NOT _own)
                set_property(TEST ${_test} DIRECTORY ${dir}
                             PROPERTY TIMEOUT ${FC_TESTS_SRC_TIMEOUT})
            endif()
        endforeach()
        get_property(_subdirs DIRECTORY ${dir} PROPERTY SUBDIRECTORIES)
        foreach(_subdir IN LISTS _subdirs)
            fc_default_test_timeout(${_subdir})
        endforeach()
    endfunction()
    fc_default_test_timeout(${CMAKE_CURRENT_SOURCE_DIR})
endif()
