"""No document in the tree carries its history, and none of ours a full path.

A saved document can carry its history (an entry named History.db). That
holds the folder the document was saved in and what saved it -- nothing for a
file that everyone reads. And a document's own text, Document.xml, can hold a
full path: a page's template, a file a property points to.

  documents_hold_no_history_test.py <source dir>

Every tracked .FCStd of the source tree (any spelling of the ending):

  - no entry of it is a history;
  - its Document.xml holds no path that starts at a drive letter or in a home
    folder. The documents in UPSTREAM came with such a path from the project
    this one is forked from; they are not ours to change and are left out of
    this second check alone.

To mend a document: save it again with the history kept beside it (preference
Document/TransactionLog = 1), and with a path that names no folder. A failure
names the document and the entry; it prints no path it found.
"""
import os
import re
import subprocess
import sys
import zipfile

# Came with a path; relative to the source dir
UPSTREAM = {
    "data/examples/ArchDetail.FCStd",
    "data/examples/DrawingExample.FCStd",
    "data/examples/draft_test_objects.FCStd",
    "data/tests/Crank.fcstd",
    "data/tests/PadTest.fcstd",
    "data/tests/PocketTest.fcstd",
    "src/Mod/CAM/CAMTests/Fixtures/test_17748_cam_profile.FCStd",
    "src/Mod/CAM/DemoParts/hole_puzzle.fcstd",
    "src/Mod/CAM/DemoParts/motor_mount_inch.fcstd",
    "src/Mod/CAM/DemoParts/strange_part_with_holes.fcstd",
}
# a drive letter and a folder; a home folder
PATH = re.compile(rb"(?<![a-z0-9])[a-z]:(\\\\|\\|/)[a-z0-9_.-]{2,}"
                  rb"|/(home|users)/[a-z0-9_.-]+|\\users\\[a-z0-9_. -]+", re.IGNORECASE)


def documents(source):
    """The tracked documents; every one under the source dir where it is no
    git checkout"""
    try:
        out = subprocess.run(["git", "-C", source, "ls-files", "-z"], capture_output=True, check=True)
        names = [n for n in out.stdout.decode("utf-8", "replace").split("\0") if n]
    except (OSError, subprocess.CalledProcessError):
        names = []
        for top in ("data", "src", "tests"):
            for folder, _, files in os.walk(os.path.join(source, top)):
                names += [os.path.relpath(os.path.join(folder, f), source).replace("\\", "/")
                          for f in files]
    return sorted(n for n in names
                  if n.lower().endswith(".fcstd") and os.path.exists(os.path.join(source, n)))


def main():
    source = sys.argv[1]
    names = documents(source)
    if len(names) < 20:
        print("FAIL: %d documents found under %s: the tree has more than that" % (len(names), source))
        return 1
    bad = archives = 0
    for name in names:
        path = os.path.join(source, name)
        if not zipfile.is_zipfile(path):
            continue          # a text named so: the AddonManager's macro samples
        archives += 1
        with zipfile.ZipFile(path) as z:
            for entry in z.namelist():
                if "history" in entry.lower():
                    bad += 1
                    print("FAIL: %s carries its history (%s)" % (name, entry))
            if name in UPSTREAM or "Document.xml" not in z.namelist():
                continue
            try:
                text = z.read("Document.xml")
            except (NotImplementedError, RuntimeError, zipfile.BadZipFile) as e:
                bad += 1
                print("FAIL: %s: its Document.xml cannot be read here (%s)" % (name, type(e).__name__))
                continue
            found = len(PATH.findall(text))
            if found:
                bad += 1
                print("FAIL: %s: its Document.xml holds %d full path%s"
                      % (name, found, "" if found == 1 else "s"))
    print("%d documents, %d of them archives, %d left out of the path check, %d fault%s"
          % (len(names), archives, len(UPSTREAM), bad, "" if bad == 1 else "s"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
