"""Private test models: documents a test reads and the repository never holds.

docs/Testing.md, "Private models". A private model is a document of a user's,
kept out of the repository and out of every message: a box that has it keeps
it in a folder of its own, named by the environment variable
FC_PRIVATE_MODELS, and scripts/fetch-private-models.sh fills that folder.
What the repository holds is tests/private-models.sha256, one line a file --
the model and the golden record beside it -- so a test never reads a file
that is not the one it was written against.

A test asks `find(name)`:
  - the folder is not named, or the file is not in it: the test says
    `SKIP private model not fetched: <name>` and ends -- counted as skipped;
  - the file is there with another content than the manifest's: WrongModel,
    which the test reports as a failure, never as a skip;
  - else the path.

The fingerprint (`fingerprint`, `compare`) is what a golden record holds of a
document: per object its type, whether it is in error, and of a shape the
counts, the box, the lengths, areas and volumes. Names, types and numbers --
no geometry, nothing a model could be rebuilt from.
"""
import hashlib
import json
import os

ENV = "FC_PRIVATE_MODELS"
MANIFEST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "private-models.sha256")

# A value differs when it is off by more than both; a box's coordinate near
# zero is held by the absolute one
RELATIVE = 1e-8
ABSOLUTE = 1e-9


class NotFetched(Exception):
    """The model is not on this box; str() is the test's SKIP line"""

    def __init__(self, name):
        Exception.__init__(self, "SKIP private model not fetched: %s" % name)


class WrongModel(Exception):
    """The file is there and is not the one the manifest names"""


def manifest():
    """{file name: sha256} of tests/private-models.sha256"""
    out = {}
    with open(MANIFEST, "r", encoding="ascii") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            digest, name = line.split(None, 1)
            out[name.strip().lstrip("*")] = digest.lower()
    return out


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def folder():
    """The folder FC_PRIVATE_MODELS names, or None"""
    where = os.environ.get(ENV, "")
    return where if where and os.path.isdir(where) else None


def find(name, verify=True):
    """The path of the private file `name`; NotFetched where the box does not
    have it, WrongModel where it has another file under the name"""
    where = folder()
    path = os.path.join(where, name) if where else None
    if not path or not os.path.isfile(path):
        raise NotFetched(name)
    if verify:
        known = manifest().get(name)
        if known is None:
            raise WrongModel("%s is not in tests/private-models.sha256" % name)
        got = sha256(path)
        if got != known:
            raise WrongModel("%s has sha256 %s, the manifest names %s" % (name, got, known))
    return path


def golden_name(model):
    return os.path.splitext(model)[0] + ".golden.json"


def load_golden(model):
    with open(find(golden_name(model)), "r", encoding="utf-8") as f:
        return json.load(f)


def _number(value):
    return float("%.12g" % value)


def _shape(shape):
    if shape.isNull():
        return {"null": True}
    out = {
        "type": shape.ShapeType,
        "valid": bool(shape.isValid()),
        "counts": [len(shape.Solids), len(shape.Shells), len(shape.Faces), len(shape.Wires),
                   len(shape.Edges), len(shape.Vertexes)],
    }
    box = shape.BoundBox
    if box.isValid():
        out["box"] = [_number(v) for v in
                      (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)]
    if shape.Edges:
        out["length"] = _number(shape.Length)
    if shape.Faces:
        out["area"] = _number(shape.Area)
    # A volume is a solid's: of a shell or a compound of faces it is whatever
    # the open surface happens to enclose
    if shape.Solids:
        out["volume"] = _number(sum(s.Volume for s in shape.Solids))
    return out


def fingerprint(doc):
    """{object name: {type, error, shape}} of a document"""
    out = {}
    for obj in doc.Objects:
        entry = {"type": obj.TypeId, "error": "Invalid" in obj.State}
        if obj.isDerivedFrom("Part::Feature"):
            try:
                entry["shape"] = _shape(obj.Shape)
            except Exception as e:  # an object whose shape cannot be read says so
                entry["shape"] = {"unreadable": type(e).__name__}
        out[obj.Name] = entry
    return out


def _same(a, b):
    numbers = isinstance(a, (int, float)) and isinstance(b, (int, float))
    if not numbers or isinstance(a, bool) or isinstance(b, bool):
        return a == b
    off = abs(a - b)
    return off <= ABSOLUTE or off <= RELATIVE * max(abs(a), abs(b))


def _differs(a, b):
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() != b.keys() or any(_differs(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) != len(b) or any(_differs(x, y) for x, y in zip(a, b))
    return not _same(a, b)


def compare(got, golden):
    """The differences between two fingerprints, one line each; none when
    they agree. Lines carry names and numbers only"""
    lines = []
    for name in sorted(set(golden) - set(got)):
        lines.append("%s: missing" % name)
    for name in sorted(set(got) - set(golden)):
        lines.append("%s: not in the golden record" % name)
    for name in sorted(set(got) & set(golden)):
        a, b = got[name], golden[name]
        for key in sorted(set(a) | set(b)):
            if key not in a or key not in b:
                lines.append("%s: %s on one side only" % (name, key))
            elif key != "shape":
                if a[key] != b[key]:
                    lines.append("%s: %s %r, golden %r" % (name, key, a[key], b[key]))
            else:
                sa, sb = a[key], b[key]
                for part in sorted(set(sa) | set(sb)):
                    if part not in sa or part not in sb:
                        lines.append("%s: shape %s on one side only" % (name, part))
                    elif _differs(sa[part], sb[part]):
                        lines.append("%s: shape %s %r, golden %r"
                                     % (name, part, sa[part], sb[part]))
    return lines
