"""Every GUI row keeps the GUI lock's keys (scripts/gui-test.sh, docs/Testing.md
"The GUI lock and holds").

fc_add_gui_test() gives each row FC_BUILD, GT_LOCK_WAIT and GT_HELD_EXIT=77 in
its ENVIRONMENT and SKIP_RETURN_CODE 77. A later set_tests_properties(...
PROPERTIES ENVIRONMENT ...) REPLACES that list rather than adding to it: the
row then fails under a hold (exit 4, not a skip) and gives up behind a gate
(no queueing time in its limit). Seven rows did (occt's review of
gui-test-hold, 2026-12-15). A row's own keys go in with
set_property(TEST ... APPEND PROPERTY ENVIRONMENT ...).

  gui_rows_lock_keys_test.py <ctest> <build dir> [rows|no-rows]

Reads `ctest --show-only=json-v1` of the build tree: runs nothing. The third
argument is what the configure said: "no-rows", this tree registers no GUI
rows (Windows, or a box without xvfb-run), and it is a skip (exit 77) with
nothing asked: ctest starts each test executable for its list, 5 s for each,
and one that had long not run took longer on Windows in a run of the
whole suite; "rows", the default, and finding none fails (register 572).
"""
import json
import subprocess
import sys

KEYS = ("FC_BUILD", "GT_LOCK_WAIT", "GT_HELD_EXIT")
# the test's SKIP_RETURN_CODE (tests/CMakeLists.txt)
SKIP = 77


def main():
    ctest, build = sys.argv[1], sys.argv[2]
    expected = sys.argv[3] if len(sys.argv) > 3 else "rows"
    if expected == "no-rows":
        print("SKIP this tree registers no GUI rows (tests/gui/CMakeLists.txt: no xvfb-run"
              " or .conda/run.sh; on Windows they run through scripts/gui-test-suite.py)")
        return SKIP
    listing = subprocess.run([ctest, "--show-only=json-v1", "-R", r"^Gui.*_tests_run$"],
                             cwd=build, capture_output=True, text=True)
    if listing.returncode:
        # What it said, or nobody knows: in a run of the whole suite it ended
        # with 8 once, and alone right after with 0
        print("FAIL ctest --show-only ended with %d" % listing.returncode)
        print(listing.stderr.strip() or "(nothing on stderr)")
        # an executable that could not be asked for its tests is named here
        print("\n".join(line for line in listing.stdout.splitlines()
                        if "rror" in line or "imeout" in line or "imed out" in line)[:4000])
        return 1
    tests = json.loads(listing.stdout).get("tests", [])
    rows = bad = 0
    for t in tests:
        props = {p["name"]: p["value"] for p in t.get("properties", [])}
        # the rows fc_add_gui_test() made: they run scripts/gui-test.sh
        if "gui-test" not in " ".join(t.get("command", [])):
            continue
        rows += 1
        env = {e.split("=", 1)[0]: e.split("=", 1)[1] for e in props.get("ENVIRONMENT", [])
               if "=" in e}
        missing = [k for k in KEYS if k not in env]
        if env.get("GT_HELD_EXIT", "77") != "77":
            missing.append("GT_HELD_EXIT=77")
        if props.get("SKIP_RETURN_CODE") != 77:
            missing.append("SKIP_RETURN_CODE 77")
        if missing:
            bad += 1
            print("FAIL %s: no %s" % (t["name"], ", ".join(missing)))
    print("%d GUI rows, %d without the lock's keys" % (rows, bad))
    if rows == 0:
        print("FAIL no GUI rows found")
        return 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
