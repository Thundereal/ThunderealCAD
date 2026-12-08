"""Which objects of a private model does a recompute change first?

docs/Testing.md, "Private models". A tool, not a test: run in the console by
a program of any age against a model the box has fetched,

    FC_PRIVATE_MODELS=<folder> FreeCADCmd tests/private_model_roots.py

It opens the model (PRIVATE_MODEL, scanner.FCStd without) on a copy, notes
every shape as the file holds it, recomputes the whole document in this
process, and lists the ROOTS: the objects whose own shape is another one
afterwards while nothing they depend on changed. Of each root its type, its
inputs, the counts and measures before and after, and the faces that went
and came by kind, area and edge count. Names, types and numbers only.

The same lines from two programs say where their results part: a root one of
them has and the other has not is a difference between the programs, and the
"as the file holds it" column is the program that saved the file.

ROOTS_OUT names a file to write besides the console. The script reads
nothing of the repository but itself, so that an old program can run it.
"""
import hashlib
import os
import shutil
import sys
import tempfile

import FreeCAD as App

MODEL = os.environ.get("PRIVATE_MODEL", "scanner.FCStd")
# A measure is another one beyond this, relative; face areas are compared at
# six digits. Looser than a golden record's: a root is a changed partition or
# a changed solid, not the last digits of an integral
RELATIVE = 1e-7
_out = None


def say(line=""):
    print(line)
    sys.stdout.flush()
    if _out:
        _out.write(line + "\n")
        _out.flush()


def faces(shape):
    out = []
    for f in shape.Faces:
        try:
            kind = type(f.Surface).__name__
        except Exception:
            kind = "?"
        out.append((kind, float("%.6g" % f.Area), len(f.Edges)))
    return sorted(out)


def measure(shape):
    solids = shape.Solids
    return {
        "counts": (len(solids), len(shape.Shells), len(shape.Faces), len(shape.Wires),
                   len(shape.Edges), len(shape.Vertexes)),
        "length": shape.Length if shape.Edges else 0.0,
        "area": shape.Area if shape.Faces else 0.0,
        "volume": sum(s.Volume for s in solids) if solids else 0.0,
        "faces": faces(shape),
        # Kept for the roots' validity: checking every shape of a large
        # document takes many minutes, and only the roots' is asked
        "shape": shape,
    }


def shapes(doc):
    out = {}
    for obj in doc.Objects:
        try:
            shape = getattr(obj, "Shape", None)
            if shape is None or shape.isNull():
                continue
            out[obj.Name] = measure(shape)
        except Exception as e:
            out[obj.Name] = {"unreadable": type(e).__name__}
    return out


def near(a, b):
    return abs(a - b) <= RELATIVE * max(abs(a), abs(b), 1e-12)


def same(a, b):
    if "unreadable" in a or "unreadable" in b:
        return a == b
    return (a["counts"] == b["counts"] and a["faces"] == b["faces"]
            and near(a["length"], b["length"]) and near(a["area"], b["area"])
            and near(a["volume"], b["volume"]))


def gone_and_new(a, b):
    b = list(b)
    gone = []
    for x in a:
        if x in b:
            b.remove(x)
        else:
            gone.append(x)
    return gone, b


def saved_by(path):
    """The ProgramVersion the file was written by, from its Document.xml"""
    import re
    import zipfile
    try:
        with zipfile.ZipFile(path) as z:
            head = z.open("Document.xml").read(4096).decode("utf-8", "replace")
        m = re.search(r'ProgramVersion="([^"]*)"', head)
        return m.group(1) if m else "?"
    except Exception as e:
        return "? (%s)" % type(e).__name__


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main():
    global _out
    if os.environ.get("ROOTS_OUT"):
        _out = open(os.environ["ROOTS_OUT"], "w", encoding="utf-8")
    where = os.environ.get("FC_PRIVATE_MODELS", "")
    source = os.path.join(where, MODEL)
    if not where or not os.path.isfile(source):
        say("SKIP private model not fetched: %s" % MODEL)
        return
    work = tempfile.mkdtemp(prefix="private-model-roots-")
    path = os.path.join(work, MODEL)
    shutil.copyfile(source, path)
    try:
        say("program %s, kernel %s" % (" ".join(App.Version()[:3]),
                                        getattr(__import__("Part"), "OCC_VERSION", "?")))
        say("model %s sha256 %s" % (MODEL, digest(path)))
        App.ParamGet("User parameter:BaseApp/Preferences/Workers").SetBool("RecomputeCommand",
                                                                           False)
        doc = App.openDocument(path)
        before = shapes(doc)
        saved = saved_by(path)
        try:
            doc.recompute(None, True)
        except TypeError:
            for obj in doc.Objects:
                obj.touch()
            doc.recompute()
        after = shapes(doc)
        errors = sorted(o.Name for o in doc.Objects if "Invalid" in o.State)
        say("saved by %s; %d objects, %d with a shape in the file, %d after; in error after: %d"
            % (saved, len(doc.Objects), len(before), len(after), len(errors)))

        changed = set(n for n in before if n not in after or not same(before[n], after[n]))
        changed |= set(n for n in after if n not in before)
        roots = []
        for name in sorted(changed):
            under = set(x.Name for x in doc.getObject(name).OutListRecursive)
            if not (under & changed):
                roots.append(name)
        say("changed by the recompute: %d; roots: %d %s" % (len(changed), len(roots), roots))
        for name in roots:
            obj = doc.getObject(name)
            a, b = before.get(name), after.get(name)
            say("")
            say("ROOT %s (%s)%s" % (name, obj.TypeId, " IN ERROR" if name in errors else ""))
            say("  inputs: %s" % sorted("%s:%s" % (x.Name, x.TypeId.split("::")[-1])
                                        for x in obj.OutList))
            for prop in ("Refine", "FuzzyTolerance", "_OffsetFixLevel", "_FilletFixLevel"):
                if prop in obj.PropertiesList:
                    say("  %s = %s" % (prop, getattr(obj, prop)))
            if not a or not b or "unreadable" in a or "unreadable" in b:
                say("  as the file holds it: %s; after: %s"
                    % ("unreadable" if a else "no shape", "unreadable" if b else "no shape"))
                continue
            say("  solids, shells, faces, wires, edges, vertices: %s -> %s"
                % (list(a["counts"]), list(b["counts"])))
            say("  volume %.9g -> %.9g (%+.3g)" % (a["volume"], b["volume"],
                                                   b["volume"] - a["volume"]))
            say("  area %.9g -> %.9g (%+.3g)" % (a["area"], b["area"], b["area"] - a["area"]))
            say("  valid %s -> %s" % (a["shape"].isValid(), b["shape"].isValid()))
            gone, new = gone_and_new(a["faces"], b["faces"])
            say("  faces gone %d, new %d (kind, area, edges)" % (len(gone), len(new)))
            for x in gone[:16]:
                say("    gone %s" % (x,))
            for x in new[:16]:
                say("    new  %s" % (x,))
        App.closeDocument(doc.Name)
        say("")
        say("DONE")
    finally:
        shutil.rmtree(work, ignore_errors=True)
        if _out:
            _out.close()


main()
