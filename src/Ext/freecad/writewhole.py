# SPDX-License-Identifier: LGPL-2.1-or-later

"""A file written whole or not at all, for an exporter written in Python.

Base::writeWhole() (src/Base/WriteWhole.h, register 900) for the exporters
that open the file themselves (register 902), by the same rules:

    with writewhole.whole(filename) as path:
        with open(path, "w") as f:
            ...

The block is given a name beside the file, with no extension of its own: tell
a library that goes by the extension its format, or take whole_with_others().
Only what the block finished takes the file's place; where it raises, what it
left half way is removed and the file is as it was. A writer that opens its
file first and fails after left half of one where a good one was.

Where another program holds the file, or it is someone else's, it cannot be
replaced and is written over. Should that fail half way -- the disk full, a
network folder gone -- what was finished is kept, and the exception names it.

The file keeps its rights and its owner. A link is followed; a file that
cannot be written is refused before the block runs. Where the folder takes no
new file, the file itself is written.
"""

import contextlib
import os
import shutil
import stat
import sys
import tempfile


@contextlib.contextmanager
def whole(filename):
    """The name to write to instead of filename; see the module"""
    target = _target(filename)
    try:
        handle, path = tempfile.mkstemp(prefix=os.path.basename(target) + ".", dir=_folder(target))
        os.close(handle)
    except OSError:
        if not os.path.exists(target):
            raise
        yield target
        return
    os.remove(path)
    keep = []
    try:
        yield path
        if not os.path.exists(path):
            raise OSError("Nothing was written: " + str(filename))
        _put(target, path, filename, keep)
    finally:
        if not keep and os.path.exists(path):
            os.remove(path)


@contextlib.contextmanager
def whole_with_others(filename):
    """The same for a writer that makes other files beside its own and names
    them after it, as OBJ its .mtl, or that goes by the extension: it is given
    the file's own name in a new folder, and all that is in there after is put
    in place, the file itself last."""
    target = _target(filename)
    try:
        folder = tempfile.mkdtemp(prefix=os.path.basename(target) + ".", dir=_folder(target))
    except OSError:
        if not os.path.exists(target):
            raise
        yield target
        return
    path = os.path.join(folder, os.path.basename(target))
    keep = []
    try:
        yield path
        if not os.path.exists(path):
            raise OSError("Nothing was written: " + str(filename))
        others = sorted(n for n in os.listdir(folder) if n != os.path.basename(path))
        # every one is asked before the first is put
        places = [(os.path.join(folder, n), _target(os.path.join(_folder(target), n)))
                  for n in others]
        for written, place in places:
            _put(place, written, place, keep)
        _put(target, path, filename, keep)
    finally:
        if not keep:
            shutil.rmtree(folder, ignore_errors=True)


def _folder(path):
    return os.path.dirname(path) or os.curdir


def _target(filename):
    """The file, or what it leads to if it is a link; refused if it cannot be
    written"""
    target = os.fspath(filename)
    if os.path.islink(target):
        target = os.path.realpath(target)
    if os.path.exists(target) and not os.access(target, os.W_OK):
        raise PermissionError("Cannot open file: " + str(filename))
    return target


def _put(target, written, filename, keep):
    """What was written, put where the target is or is to be"""
    if not os.path.exists(target):
        os.rename(written, target)
        return
    if _replace(target, written):
        return
    try:
        # not emptied by opening it: one that cannot be written is as it was
        with open(target, "r+b"):
            pass
    except OSError as e:
        raise OSError("Cannot replace file: " + str(filename)) from e
    try:
        shutil.copyfile(written, target)
    except OSError as e:
        keep.append(written)
        raise OSError("Writing over the file failed half way. The export is in %s, not in: %s"
                      % (written, filename)) from e


def _replace(target, written):
    """The target replaced, its rights and owner as they were; False, with
    nothing changed, where that cannot be"""
    if sys.platform == "win32":
        import ctypes

        # its rights, its attributes and what else is kept with it stay
        replace = ctypes.WinDLL("kernel32", use_last_error=True).ReplaceFileW
        replace.argtypes = [ctypes.c_wchar_p] * 3 + [ctypes.c_uint32] + [ctypes.c_void_p] * 2
        replace.restype = ctypes.c_int
        return bool(replace(os.path.abspath(target), os.path.abspath(written), None, 0,
                            None, None))
    try:
        was, now = os.stat(target), os.stat(written)
        # another's file, or one of several names: written over, not replaced
        if was.st_uid != now.st_uid or was.st_nlink != 1:
            return False
        if was.st_gid != now.st_gid:
            os.chown(written, -1, was.st_gid)
        os.chmod(written, stat.S_IMODE(was.st_mode))
        os.replace(written, target)
    except OSError:
        return False
    return True
