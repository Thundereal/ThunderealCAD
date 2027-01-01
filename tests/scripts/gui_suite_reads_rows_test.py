"""The GUI suite reads every registered row, and each row's script (register 1058).

tests/gui/CMakeLists.txt has two readers: cmake, which makes a ctest row of each
fc_add_gui_test(), and scripts/gui-test-suite.py, which reads the file by
itself -- for Windows, where cmake registers no GUI row, and for
scripts/gui-test-registered.py. What the second reads differently from the
first runs wrongly or not at all, and nothing says so: a row registered without
options had its closing bracket read as part of its script's name, and the row
after it was not read (GuiWorkerToggleStatusBar, never run on Windows from
then on); rows made in a loop were read as one, named with the loop's variable.

  gui_suite_reads_rows_test.py <ctest> <build dir> [rows|no-rows]

Claims, on any system:
  - the suite reads as many rows as the file has calls of fc_add_gui_test();
  - each row's name is a plain one, and no name comes twice;
  - each row's script is a file of tests/gui;
  - a row inside an if() that is false on this system is left out, as cmake
    does, and one under a condition the suite cannot tell, such as a variable
    that the file itself sets, is not, and is named (1681: a row for Linux
    alone ran on Windows, and failed).
With "rows", where this tree registers the GUI rows (`ctest --show-only`):
  - every row cmake registered is read by the suite, with the same script and
    the same --timeout;
  - a row the suite reads and cmake did not register is in an if() block.
Runs nothing.
"""
import json
import os
import re
import runpy
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GUI = os.path.join(REPO, "tests", "gui")
CMAKE = os.path.join(GUI, "CMakeLists.txt")


# a row each, and the systems that have it
CONDITIONS = """
fc_add_gui_test(everywhere a.py)
if(CMAKE_SYSTEM_NAME STREQUAL "Linux")
    fc_add_gui_test(linux a.py)
else()
    fc_add_gui_test(not_linux a.py)
endif()
if(UNIX AND NOT APPLE)
    fc_add_gui_test(unix_not_apple a.py)
endif()
if(CMAKE_SYSTEM_NAME STREQUAL "Linux" OR WIN32)
    fc_add_gui_test(linux_or_windows a.py)
endif()
if(WIN32)
    if(FC_ON)
        fc_add_gui_test(windows_on a.py)
    elseif(FC_OFF)
        fc_add_gui_test(windows_off a.py)
    endif()
endif()
if(EXISTS "${_some_file}")
    fc_add_gui_test(who_knows a.py)
endif()
set(_set_here ON)
if(_set_here)
    fc_add_gui_test(set_here a.py)
    if(WIN32)
        fc_add_gui_test(set_here_windows a.py)
    endif()
endif()
if(NOT _set_here)
    fc_add_gui_test(not_set_here a.py)
endif()
"""
UNSURE = {"who_knows", "set_here", "not_set_here"}
SYSTEMS = {
    "Linux": {"everywhere", "linux", "unix_not_apple", "linux_or_windows"} | UNSURE,
    "Windows": {"everywhere", "not_linux", "linux_or_windows", "windows_on",
                "set_here_windows"} | UNSURE,
    "Darwin": {"everywhere", "not_linux"} | UNSURE,
}


def main():
    ctest, build = sys.argv[1], sys.argv[2]
    expected = sys.argv[3] if len(sys.argv) > 3 else "rows"
    suite = runpy.run_path(os.path.join(REPO, "scripts", "gui-test-suite.py"),
                           run_name="gui_test_suite")
    text = suite["cmake_text"](CMAKE)
    read = suite["registered"](CMAKE)
    bad = 0

    def fail(msg):
        nonlocal bad
        bad += 1
        if bad <= 20:
            print("FAIL " + msg)

    calls = len(re.findall(r"\bfc_add_gui_test\s*\(", text))
    if len(read) != calls:
        fail("the suite reads %d rows, the file has %d calls of fc_add_gui_test()"
             % (len(read), calls))
    seen = set()
    for name, script, _ in read:
        if not re.match(r"^\w+$", name):
            fail("%s: no plain name (a row made in a loop is read once, with the variable)"
                 % name)
        if name in seen:
            fail("%s: read twice" % name)
        seen.add(name)
        if not os.path.isfile(os.path.join(GUI, script)):
            fail("%s: its script, read as '%s', is no file of tests/gui" % (name, script))

    every = set(re.findall(r"fc_add_gui_test\((\w+)", CONDITIONS))
    for system, wanted in SYSTEMS.items():
        cache = {"CMAKE_SYSTEM_NAME": system, "FC_ON": "ON", "FC_OFF": "OFF",
                 "WIN32": "1" if system == "Windows" else "",
                 "UNIX": "" if system == "Windows" else "1",
                 "APPLE": "1" if system == "Darwin" else ""}
        out, unsure = suite["left_out"](CONDITIONS, cache)
        if every - set(out) != wanted:
            fail("on %s the suite has the rows %s and not %s"
                 % (system, sorted(every - set(out)), sorted(wanted)))
        told = UNSURE | ({"set_here_windows"} if system == "Windows" else set())
        if set(unsure) != told:
            fail("on %s the suite cannot tell of %s and not of %s"
                 % (system, sorted(unsure), sorted(told)))

    if expected == "rows":
        out = subprocess.run([ctest, "--show-only=json-v1", "-R", r"^Gui.*_tests_run$"],
                             cwd=build, capture_output=True, text=True, check=True).stdout
        by_name = {name: (script, limit) for name, script, limit in read}
        made = set()
        for t in json.loads(out).get("tests", []):
            command = t.get("command", [])
            # the rows fc_add_gui_test() made: the launcher, a script, its folder
            if len(command) < 3 or os.path.basename(command[0]) != "gui-test.sh":
                continue
            made.add(t["name"])
            script = os.path.relpath(command[1], GUI).replace(os.sep, "/")
            limit = 300
            if "--timeout" in command[3:-1]:
                limit = int(command[command.index("--timeout", 3) + 1])
            if t["name"] not in by_name:
                fail("%s: registered by cmake, not read by the suite" % t["name"])
            elif by_name[t["name"]] != (script, limit):
                fail("%s: cmake has %s, the suite reads %s"
                     % (t["name"], (script, limit), by_name[t["name"]]))
        if not made:
            fail("no GUI rows found in " + build)
        # which of its rows a tree leaves out is said by the if() around them
        conditional = runpy.run_path(os.path.join(REPO, "scripts", "gui-test-registered.py"),
                                     run_name="gui_test_registered")["conditional"](text)
        for name in sorted(seen - made):
            if made and name not in conditional:
                fail("%s: read by the suite, not registered by cmake, and in no if() block"
                     % name)
        print("%d rows registered by cmake" % len(made))
    print("%d rows read by the suite, %d calls in the file, %d faults" % (len(read), calls, bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
