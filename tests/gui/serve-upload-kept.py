"""A file a browser user uploads for a panel is kept where it lasts
(Gui/SceneWidgets.cpp, keepUpload; docs/Sandbox.md 7.22, "Where uploads are
kept"). It was written under the temporary folder and never removed, while a
panel's field -- and a saved document after it -- named it there, and the
system's sweep of that folder could take it from under them. The user chose a
lasting folder (2026-11-30): <user data>/BrowserUploads, a file kept by its
content, the folder bounded by a cap at which an upload is refused and said.

Driven through the control ops from the host's Python
(FreeCADGui.FormWidgets.control), so it needs no browser. Asserted:

  - an upload is kept under the user data folder, not the temporary one, in
    a folder of its content with the name the user gave;
  - the same bytes again under the same name are the same file, and the
    folder holds one;
  - the same bytes under another name are a second name of that file (one
    inode, where the system makes hard links), not a second copy;
  - an upload sent in pieces is kept the same way, and the pieces' folder
    ends empty;
  - at the cap an upload is refused, with a reply that names the folder,
    what it holds and the cap -- and nothing is written.

NOT COVERED by any test: the fall-back to a copy where the file system
refuses a hard link (FAT, some network shares) -- no box of ours has such a
file system for its user data, and there is no seam to force the refusal.
The code falls through to the cap check and the written-beside-and-renamed
copy (2026-11-30, on the release list as such).
"""
import base64
import json
import os
import sys
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
SHARE = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/SceneShare")
KEPT = os.path.join(FreeCAD.getUserAppDataDir(), "BrowserUploads")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def control(payload, client=7):
    payload = dict(payload)
    payload.setdefault("id", 1)
    return json.loads(FreeCADGui.FormWidgets.control(json.dumps(payload), client))


def upload(name, data):
    return control(
        {"op": "widgets.upload", "name": name, "data": base64.b64encode(data).decode()}
    )


def in_pieces(name, data):
    begun = control({"op": "upload.begin", "size": len(data), "for": "widgets.upload"})
    upload_id, piece = begun["upload"], int(begun["piece"])
    for at in range(0, len(data), piece):
        control(
            {
                "op": "upload.piece",
                "upload": upload_id,
                "at": at,
                "data": base64.b64encode(data[at : at + piece]).decode(),
            }
        )
    return control({"op": "widgets.upload", "name": name, "upload": upload_id})


def norm(path):
    """A path as the file system means it: the reply's are written with
    forward slashes, os.path.join's with the platform's (Windows: back)"""
    return os.path.normcase(os.path.normpath(path))


def files_under(root):
    out = []
    for folder, _, names in os.walk(root):
        out += [norm(os.path.join(folder, n)) for n in names]
    return sorted(out)


def inside(path, root):
    path = os.path.normcase(os.path.realpath(path))
    root = os.path.normcase(os.path.realpath(root))
    return path.startswith(root + os.sep)


def run():
    font = os.urandom(3000)
    first = upload("probe-font.ttf", font)
    path = first.get("path", "")
    check("an upload is taken (%r)" % (first.get("code"),), first.get("ok") is True, first)
    check(
        "it is kept under the user data folder, not the temporary one",
        inside(path, KEPT) and not inside(path, FreeCAD.getTempPath()),
        path,
    )
    check(
        "in a folder of its content, with the name the user gave",
        os.path.basename(path) == "probe-font.ttf"
        and len(os.path.basename(os.path.dirname(path))) == 16,
        path,
    )
    with open(path, "rb") as f:
        check("its bytes are the ones sent", f.read() == font)

    again = upload("probe-font.ttf", font)
    check(
        "the same bytes under the same name are the same file",
        again.get("path") == path,
        again.get("path"),
    )
    check(
        "and the folder holds one",
        files_under(os.path.dirname(path)) == [norm(path)],
        files_under(os.path.dirname(path)),
    )

    other = upload("renamed.ttf", font)
    second = other.get("path", "")
    check(
        "the same bytes under another name are kept beside it",
        os.path.dirname(second) == os.path.dirname(path)
        and os.path.basename(second) == "renamed.ttf",
        second,
    )
    if sys.platform != "win32":
        check(
            "as a second name of the one file, not a copy",
            os.stat(second).st_ino == os.stat(path).st_ino,
            (os.stat(second).st_ino, os.stat(path).st_ino),
        )
    else:
        # NTFS makes hard links; the file then has two names
        check(
            "as a second name of the one file, not a copy (NTFS: two links)",
            os.stat(second).st_nlink == 2 and os.stat(path).st_nlink == 2,
            (os.stat(second).st_nlink, os.stat(path).st_nlink),
        )

    pieces = in_pieces("pieced.dat", os.urandom(5000))
    check(
        "an upload in pieces is kept the same way",
        pieces.get("ok") is True and inside(pieces.get("path", ""), KEPT),
        pieces,
    )
    check(
        "and the pieces' folder ends empty",
        not os.path.exists(os.path.join(FreeCAD.getTempPath(), "BrowserUploads.pieces")),
    )

    # At the cap: what the folder holds plus this file would pass 1 MB
    before = files_under(KEPT)
    SHARE.SetInt("UploadsFolderMB", 1)
    refused = upload("too-much.bin", os.urandom(1100 * 1024))
    said = refused.get("message", "") + " " + refused.get("error", "")
    check(
        "at the cap an upload is refused (%r)" % (refused.get("code"),),
        refused.get("ok") is not True and refused.get("code") == "UploadsFull",
        refused,
    )
    check(
        "and the reply names the folder, what it holds and the cap",
        "BrowserUploads" in said and "MB" in said and "UploadsFolderMB" in said,
        said,
    )
    check("and nothing is written", files_under(KEPT) == before, files_under(KEPT))


def main():
    had = "UploadsFolderMB" in SHARE.GetInts()
    cap = SHARE.GetInt("UploadsFolderMB", 1024)
    try:
        run()
    except Exception:
        note("FAIL exception\n" + traceback.format_exc())
    if had:
        SHARE.SetInt("UploadsFolderMB", cap)
    else:
        SHARE.RemInt("UploadsFolderMB")
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1000, main)
