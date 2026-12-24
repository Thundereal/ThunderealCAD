# SPDX-License-Identifier: LGPL-2.1-or-later

"""What a list of objects to export comes to, for the OBJ and DAE exporters.

They export (object, sub-object path) pairs, so that something in a link or a
part is written where it is. Draft.get_group_contents() took such pairs in this
fork until Draft was taken from upstream (2026-08-20), and takes objects only
since: both exporters raised for everything (register 913).
"""

# Not Arch, which takes from importDAE and importDAE from here: whoever came
# first found the other half made (register 1016)
import ArchCommands
import Draft
from draftutils import groups


def expand(pairs):
    """The pairs to write for the pairs given, each once: a group comes to what
    is in it, a wall or a structure brings its windows and rebars, and what is
    part of another object of the list is left out"""
    found = []

    def add(parent, sub):
        if (parent, sub) not in found:
            found.append((parent, sub))

    for parent, sub in pairs:
        obj = parent.getSubObject(sub, retType=1) if sub else parent
        if not obj:
            # the exporter says so itself
            add(parent, sub)
            continue
        if not groups.is_group(obj):
            add(parent, sub)
        elif obj.isDerivedFrom("Part::Feature"):
            # a group with a shape of its own, a site with its terrain; any
            # other has none, or its children's, which come by themselves
            add(parent, sub)
        for child in Draft.get_group_contents([obj], walls=True):
            if child is obj:
                continue
            # by the way it was reached, for its place, where there is one
            path = sub + child.Name + "." if sub else ""
            if path and parent.getSubObject(path, retType=1):
                add(parent, path)
            else:
                add(child, "")

    whole = [parent for parent, sub in found if not sub]
    kept = ArchCommands.pruneIncluded(whole)
    return [(parent, sub) for parent, sub in found if sub or parent in kept]
