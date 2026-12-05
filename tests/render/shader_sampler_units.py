"""The texture units of the bgfx shader programs: no two samplers of one
program on one unit, and the MaterialX image unit left to MaterialX.

A sampler is declared in the shader sources as SAMPLER2D(name, unit) and
its kin, and bound by number in the C++ (bgfx::setTexture(unit, ...)).
Nothing checks that a unit is free: two samplers of one program on one unit
compile, and one of them reads the other's texture. On 2026-11-25 the bulbs'
near map took unit 13 in fc_mesh_lighting.sh, the unit a MaterialX material
spliced into the mesh fragment program binds its image array to
(kImageUnit, src/Gui/Renderer/MaterialXSupportP.h, since 2026-09-01), and
every MaterialX surface with an image drew no faces until 12-05. That is
how GL shows it, silently; on Direct3D the same program does not compile at
all ("error X4500: overlapping register semantics not yet implemented
's13' / 't13'", shaderc for windows s_5_0, found by g1pro), so where an HLSL
shaderc is at hand, compiling the mesh program with a user fragment that
declares the image array is a second form of this check. This one, over the
sources, runs on every box.

Checked here, over the sources as they are (the include graph, quoted
includes followed from each program's .sc, as shaderc follows them):
  - in every program (each .sc, and the two templates a user fragment is
    spliced into, fc_mesh_fs.sh and fc_user_lighting.sh), no two samplers
    of different names on one unit;
  - in those two templates, no stock sampler on kImageUnit.

A test of the sources rather than of a build: what collides is decided by
the source text, and the generated user fragment (the other half of the
collision) is not in the tree at all -- its unit is the constant read here.
Run by ctest (tests/render/CMakeLists.txt); prints each program it reads
with a fault, and exits 1 on any.

    python3 tests/render/shader_sampler_units.py <repo root>
"""

import glob
import os
import re
import sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "..")
SHADERS = os.path.join(ROOT, "src", "Gui", "Renderer", "bgfx", "shaders")
SUPPORT = os.path.join(ROOT, "src", "Gui", "Renderer", "MaterialXSupportP.h")
# what a user fragment is spliced into: the MaterialX material into the
# mesh fragment stage, a user GLSL shader into the user lighting template
SPLICED = ("fc_mesh_fs.sh", "fc_user_lighting.sh")

INCLUDE = re.compile(r'^\s*#\s*include\s+"([^"]+)"', re.M)
SAMPLER = re.compile(r"^\s*SAMPLER[A-Z0-9]*\(\s*(\w+)\s*,\s*(\d+)\s*\)", re.M)
IMAGE_UNIT = re.compile(r"constexpr\s+int\s+kImageUnit\s*=\s*(\d+)\s*;")


def samplers(name, seen):
    """(sampler, unit, file) of a source and everything it includes"""
    path = os.path.join(SHADERS, name)
    if name in seen or not os.path.exists(path):
        return []
    seen.add(name)
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    found = [(m.group(1), int(m.group(2)), name) for m in SAMPLER.finditer(text)]
    for m in INCLUDE.finditer(text):
        found += samplers(m.group(1), seen)
    return found


def main():
    with open(SUPPORT, encoding="utf-8") as f:
        m = IMAGE_UNIT.search(f.read())
    if not m:
        print("FAIL kImageUnit not found in %s" % SUPPORT)
        return 1
    image_unit = int(m.group(1))
    programs = sorted(os.path.basename(p) for p in glob.glob(os.path.join(SHADERS, "*.sc")))
    programs += [s for s in SPLICED if s not in programs]
    faults = 0
    for prog in programs:
        found = samplers(prog, set())
        by_unit = {}
        for name, unit, where in found:
            by_unit.setdefault(unit, {})[name] = where
        for unit, names in sorted(by_unit.items()):
            if len(names) > 1:
                faults += 1
                print(
                    "FAIL %s: unit %d is taken by %s"
                    % (prog, unit, ", ".join("%s (%s)" % kv for kv in sorted(names.items())))
                )
        if prog in SPLICED and image_unit in by_unit:
            faults += 1
            print(
                "FAIL %s: unit %d is the MaterialX image unit (kImageUnit), and %s takes it"
                % (
                    prog,
                    image_unit,
                    ", ".join("%s (%s)" % kv for kv in sorted(by_unit[image_unit].items())),
                )
            )
    print("%d programs read, kImageUnit %d, %d faults" % (len(programs), image_unit, faults))
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
