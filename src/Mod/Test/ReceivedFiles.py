# SPDX-License-Identifier: LGPL-2.1-or-later
"""A document from elsewhere: opening and saving it stays in its own files

Run with FreeCADCmd -t ReceivedFiles (registers 1358 to 1362).
"""

import os
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile

import FreeCAD

# Listens on this computer and notes what is asked for
LISTENER = """
import http.server, sys
class Noted(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        with open(sys.argv[1], "a") as f:
            f.write(self.path + "\\n")
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"5")
    def log_message(self, *args):
        pass
server = http.server.HTTPServer(("127.0.0.1", 0), Noted)
print(server.server_address[1], flush=True)
server.serve_forever()
"""


def python():
    """The interpreter beside the program, to run as a process of its own"""
    name = "python.exe" if os.name == "nt" else "python3"
    for folder in (sys.prefix, os.path.join(sys.prefix, "bin"), sys.exec_prefix):
        path = os.path.join(folder, name)
        if os.path.isfile(path):
            return path
    return None


class ReceivedFilesCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = os.path.realpath(folder.name)
        self.addCleanup(self.closeAll, set(FreeCAD.listDocuments()))

    @staticmethod
    def closeAll(before):
        for name in set(FreeCAD.listDocuments()) - before:
            FreeCAD.closeDocument(name)

    def path(self, *names):
        return os.path.join(self.dir, *names)

    def write(self, *names, data=b"data"):
        path = self.path(*names)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
        return path

    def altered(self, source, target, alter, name=lambda n: n):
        """`source` with alter(entry, bytes) for each entry's content"""
        with zipfile.ZipFile(source) as old, zipfile.ZipFile(target, "w") as new:
            for entry in old.namelist():
                new.writestr(name(entry), alter(entry, old.read(entry)))
        return target

    def files(self, folder):
        return sorted(
            os.path.relpath(os.path.join(where, name), folder).replace(os.sep, "/")
            for where, _, names in os.walk(folder)
            for name in names
        )


class NothingIsAskedFor(ReceivedFilesCase):
    """1360: what a document's XML names by an address is not fetched"""

    def setUp(self):
        super().setUp()
        doc = FreeCAD.newDocument("Listed")
        obj = doc.addObject("App::FeaturePython", "Obj")
        obj.addProperty("App::PropertyFloatList", "Numbers")
        obj.Numbers = [1.5, 2.5]
        obj.Label = "a <b> & \"c\" 'd'\nnew line"
        self.saved = self.path("saved.FCStd")
        doc.saveAs(self.saved)
        FreeCAD.closeDocument(doc.Name)

    def opened(self, name, declared, number=None, root=""):
        """The numbers of the document opened with `declared` in front, None
        where it is refused"""

        def alter(entry, data):
            if entry != "Document.xml":
                return data
            text = data.decode("utf-8")
            text = re.sub(r"(<\?xml[^>]*\?>)", lambda m: m.group(1) + declared, text, count=1)
            text = text.replace("<Document ", "<Document " + root, 1)
            if number:
                # the numbers in the text itself, as the format has them too
                text, count = re.subn(
                    r"<FloatList [^>]*/>",
                    '<FloatList count="2">\n%s\n2.5\n</FloatList>' % number,
                    text,
                )
                self.assertEqual(count, 1, "the numbers are not there")
            return text.encode("utf-8")

        path = self.altered(self.saved, self.path(name + ".FCStd"), alter)
        try:
            doc = FreeCAD.openDocument(path)
        except Exception:
            return None
        try:
            obj = doc.getObject("Obj")
            return list(obj.Numbers) if obj else []
        finally:
            FreeCAD.closeDocument(doc.Name)

    def testAnOrdinaryOne(self):
        self.assertEqual(self.opened("same", ""), [1.5, 2.5])
        self.assertEqual(self.opened("text", "", "3.5"), [3.5, 2.5])
        doc = FreeCAD.openDocument(self.saved)
        self.assertEqual(doc.Obj.Label, "a <b> & \"c\" 'd'\nnew line")

    def listen(self):
        """An address on this computer, and the file with what was asked there"""
        program = python()
        if not program:
            self.skipTest("no interpreter to listen with")
        asked = self.write("asked", data=b"")
        listener = subprocess.Popen(
            [program, "-I", "-c", LISTENER, asked], stdout=subprocess.PIPE, text=True
        )
        self.addCleanup(listener.stdout.close)
        self.addCleanup(listener.wait)
        self.addCleanup(listener.kill)
        return "http://127.0.0.1:%d/" % int(listener.stdout.readline()), asked

    def testOverTheNetwork(self):
        url, asked = self.listen()
        schema = (
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
            'xsi:noNamespaceSchemaLocation="%sschema" ' % url
        )
        for name, declared, number, root in (
            ("entity", '<!DOCTYPE Document [<!ENTITY n SYSTEM "%sentity">]>' % url, "&n;", ""),
            ("dtd", '<!DOCTYPE Document SYSTEM "%sdtd">' % url, None, ""),
            (
                "parameter",
                '<!DOCTYPE Document [<!ENTITY %% p SYSTEM "%sparameter">%%p;]>' % url,
                None,
                "",
            ),
            ("schema", "", None, schema),
        ):
            with self.subTest(name=name):
                self.opened(name, declared, number, root)
                with open(asked) as f:
                    self.assertNotIn("/" + name, f.read().split())

    def testOtherFiles(self):
        """Settings, an addon's description, a 3MF file"""
        url, asked = self.listen()

        def settings(path):
            group = FreeCAD.ParamGet("User parameter:Tests/ReceivedFiles")
            group.Import(path)

        def mesh(path):
            import Mesh

            packed = path + ".3mf"
            with zipfile.ZipFile(packed, "w") as z:
                z.write(path, "3D/3dmodel.model")
            Mesh.Mesh(packed)

        for name, root, read in (
            ("settings", "FCParameters", settings),
            ("description", "package", FreeCAD.Metadata),
            ("mesh", "model", mesh),
        ):
            with self.subTest(name=name):
                text = '<?xml version="1.0"?><!DOCTYPE %s SYSTEM "%s%s"><%s/>'
                path = self.write(name + ".xml", data=(text % (root, url, name, root)).encode())
                try:
                    read(path)
                except Exception:  # refused, or read without it
                    pass
                with open(asked) as f:
                    self.assertNotIn("/" + name, f.read().split())

    def testAFileOfTheUser(self):
        """Its text does not come into a value"""
        path = self.write("own.txt", data=b"77")
        url = "file://" + ("/" if os.name == "nt" else "") + path.replace(os.sep, "/")
        for name, declared in (
            ("entity", '<!DOCTYPE Document [<!ENTITY n SYSTEM "%s">]>' % url),
            ("path", '<!DOCTYPE Document [<!ENTITY n SYSTEM "own.txt">]>'),
        ):
            with self.subTest(name=name):
                numbers = self.opened("file-" + name, declared, "&n;")
                self.assertNotIn(77.0, numbers or [])

    def testOneThatUnfoldsItself(self):
        """Refused before it is written out: here a hundred thousand figures,
        three more lines make it more than a computer has"""
        declared = "<!DOCTYPE Document [<!ENTITY a0 '1111111111'>"
        for i in range(1, 5):
            declared += "<!ENTITY a%d '%s'>" % (i, ("&a%d;" % (i - 1)) * 10)
        self.assertIsNone(self.opened("unfolds", declared + "]>", "&a4;"))


SCENE = """#VRML V2.0 utf8
Shape { appearance Appearance { texture ImageTexture { url "%s" } } geometry Box { } }
"""


class VrmlStaysInItsFolder(ReceivedFilesCase):
    """1359: the pictures and scenes of a VRML object"""

    def saved(self, *names):
        """A document of a VRML object with files of these names beside its
        own, as the view lists them"""
        folder = self.path("scene", "deep", "er")
        os.makedirs(folder)
        scene = self.path("scene", "deep", "er", "scene.wrl")
        with open(scene, "w") as f:
            f.write(SCENE % names[0])
        doc = FreeCAD.newDocument("Vrml")
        obj = doc.addObject("App::VRMLObject", "Scene")
        obj.VrmlFile = scene
        urls = []
        for name in names:
            path = folder + "/" + name
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(("content of " + name).encode())
            urls.append(path)
        obj.Urls = urls
        path = self.path("vrml.FCStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        return path

    def resources(self, doc):
        """The resources' files and what is in them"""
        found = []
        for url in doc.Scene.Urls:
            content = None
            if os.path.isfile(url):
                with open(url, "rb") as f:
                    content = f.read().decode()
            found.append((os.path.realpath(url), content))
        return found

    def assertInside(self, doc):
        root = os.path.realpath(doc.TransientDir) + os.sep
        for url, _ in self.resources(doc):
            self.assertTrue(url.startswith(root), url)

    def testOrdinaryOnesKeepTheirContent(self):
        names = ["wood.png", "sub/stone.png", "part.wrl"]
        doc = FreeCAD.openDocument(self.saved(*names))
        self.assertInside(doc)
        contents = ["content of " + name for name in names]
        self.assertEqual([c for _, c in self.resources(doc)], contents)
        again = self.path("again.FCStd")
        doc.saveAs(again)
        FreeCAD.closeDocument(doc.Name)
        doc = FreeCAD.openDocument(again)
        self.assertEqual([c for _, c in self.resources(doc)], contents)

    def testOnesBesideTheFolder(self):
        """"../maps/wood.png" is a lawful name in a VRML file"""
        names = ["../maps/wood.png", "../../maps/wood.png", "../part.wrl", "../../part.wrl"]
        if os.name != "nt":
            names.append("photo 12:30.png")
        doc = FreeCAD.openDocument(self.saved(*names))
        self.assertInside(doc)
        contents = ["content of " + name for name in names]
        self.assertEqual([c for _, c in self.resources(doc)], contents)
        again = self.path("again.FCStd")
        doc.saveAs(again)
        FreeCAD.closeDocument(doc.Name)
        doc = FreeCAD.openDocument(again)
        self.assertInside(doc)
        self.assertEqual([c for _, c in self.resources(doc)], contents)

    def testTwoOfOneName(self):
        """1434: from folders that are not the scene's, one of them with a name
        that begins as that one's does; each keeps its own content"""
        folder = self.path("scene", "deep", "er")
        os.makedirs(folder)
        scene = os.path.join(folder, "scene.wrl")
        with open(scene, "w") as f:
            f.write(SCENE % "wood.png")
        doc = FreeCAD.newDocument("Vrml")
        obj = doc.addObject("App::VRMLObject", "Scene")
        obj.VrmlFile = scene
        parts = [("other",), ("scene", "deep", "erx"), ("scene", "deep", "er"), ("third",)]
        urls = []
        for where in parts:
            os.makedirs(self.path(*where), exist_ok=True)
            urls.append(self.path(*where, "wood.png"))
            with open(urls[-1], "wb") as f:
                f.write(("content of " + where[-1]).encode())
        obj.Urls = urls
        names = list(obj.Resources)
        self.assertEqual(len(set(names)), len(urls), names)
        # the scene finds its own by this name
        self.assertEqual(names[2], "Scene/wood.png")
        for name in names:
            self.assertTrue(name.startswith("Scene/"), names)
        contents = ["content of " + where[-1] for where in parts]
        path = self.path("two.FCStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        for again in ("once.FCStd", "twice.FCStd"):
            doc = FreeCAD.openDocument(path)
            self.assertInside(doc)
            self.assertEqual([c for _, c in self.resources(doc)], contents)
            path = self.path(again)
            doc.saveAs(path)
            FreeCAD.closeDocument(doc.Name)

    @unittest.skipUnless(os.name == "nt", "a path has one form here")
    def testAPathInAnotherForm(self):
        """1434: / for \\, and letters in another case, are the same folder; 1507:
        letters of any alphabet"""
        # The last one is three bytes in UTF-8, and two in the other case
        for name in ("scene", "sc\u00e8ne \u0434", "sc\u1e9ene \u2c65"):
            with self.subTest(name=ascii(name)):
                self.pathInAnotherForm(name)

    def pathInAnotherForm(self, name):
        folder = self.path(name)
        os.makedirs(os.path.join(folder, "sub"))
        scene = os.path.join(folder, "scene.wrl")
        with open(scene, "w") as f:
            f.write(SCENE % "sub/wood.png")
        picture = os.path.join(folder, "sub", "wood.png")
        with open(picture, "wb") as f:
            f.write(b"wood")
        doc = FreeCAD.newDocument("Vrml")
        obj = doc.addObject("App::VRMLObject", "Scene")
        for given in (scene, scene.replace("\\", "/"), scene.upper()):
            obj.VrmlFile = given
            for url in (picture, picture.replace("\\", "/")):
                obj.Urls = [url]
                self.assertEqual(list(obj.Resources), ["Scene/sub/wood.png"])
        FreeCAD.closeDocument(doc.Name)

    def oneFile(self, first, second):
        """Whether this folder takes the two names for one file"""
        path = self.path("tried", first)
        self.write("tried", first)
        one = os.path.exists(self.path("tried", second))
        os.remove(path)
        return one

    def testTwoNamesOfOneFile(self):
        """1507: two names the disk has one file for, by the case of a letter or,
        on macOS, by the way it is written: neither is written over the other"""
        pairs = [
            ("wood.png", "WOOD.png"),
            ("w\u00f6od.png", "W\u00d6OD.PNG"),
            ("\u0434.png", "\u0414.PNG"),
            # one character, and a letter with a mark after it
            ("w\u00f6od.png", "wo\u0308od.png"),
            ("W\u00d6OD.PNG", "wo\u0308od.png"),
            # the capitals of sharp s are two letters
            ("\u00df.png", "SS.png"),
        ]
        pairs = [pair for pair in pairs if self.oneFile(*pair)]
        if not pairs:
            self.skipTest("each of these names is a file of its own here")
        for name, other in pairs:
            with self.subTest(name=ascii(name), other=ascii(other)):
                doc = FreeCAD.newDocument("Vrml")
                obj = doc.addObject("App::VRMLObject", "Scene")
                urls = []
                for where, each in (("first", name), ("second", other)):
                    os.makedirs(self.path(where), exist_ok=True)
                    urls.append(self.path(where, each))
                    with open(urls[-1], "wb") as f:
                        f.write(("content of " + where).encode())
                obj.Urls = urls
                path = self.path("two.FCStd")
                doc.saveAs(path)
                FreeCAD.closeDocument(doc.Name)
                doc = FreeCAD.openDocument(path)
                contents = [c for _, c in self.resources(doc)]
                self.assertEqual(contents, ["content of first", "content of second"])
                FreeCAD.closeDocument(doc.Name)

    def testOneNameTwiceInADocument(self):
        """1434: the second is not written over the first. What it holds is not asked:
        an archive's entry is found by its name, which gives the first one twice"""
        source = self.saved("wood.png", "rock.png")

        def alter(entry, data):
            if entry == "Document.xml":
                return data.replace(b"Scene/rock.png", b"Scene/wood.png")
            return data

        path = self.altered(
            source, self.path("twice.FCStd"), alter, lambda e: e.replace("rock.png", "wood.png")
        )
        doc = FreeCAD.openDocument(path)
        self.assertInside(doc)
        self.assertEqual(list(doc.Scene.Resources), ["Scene/wood.png", "Scene/wood-2.png"])
        (first, content), (second, _) = self.resources(doc)
        self.assertNotEqual(first, second)
        self.assertEqual(content, "content of wood.png")

    def testNamesThatLeadOut(self):
        """Nothing is written outside, under any of them"""
        source = self.saved("wood.png", "part.wrl")
        target = self.path("target")
        os.makedirs(target)
        plain = target.replace(os.sep, "/")
        up = "../" * 24 + plain.lstrip("/").split(":/")[-1]
        for i, start in enumerate((up, plain, "Scene/" + up, up.replace("/", "\\"))):
            with self.subTest(start=start):
                new = {"Scene/wood.png": start + "/new.png", "Scene/part.wrl": start + "/new.wrl"}

                def alter(entry, data):
                    if entry == "Document.xml":
                        for old, name in new.items():
                            data = data.replace(old.encode(), name.encode())
                    return data

                def rename(entry):
                    for old, name in new.items():
                        if entry.endswith("." + old):
                            return name.split("/")[0] + "." + name
                    return entry

                path = self.altered(source, self.path("out%d.FCStd" % i), alter, rename)
                doc = FreeCAD.openDocument(path)
                self.assertEqual(self.files(target), [])
                for url in doc.Scene.Urls:
                    root = os.path.realpath(doc.TransientDir) + os.sep
                    self.assertTrue(not url or os.path.realpath(url).startswith(root), url)
                FreeCAD.closeDocument(doc.Name)

    def testAFileOfTheUserStaysOut(self):
        """A save takes no file into the document that the document names only"""
        own = self.write("own", "wood.png", data=b"the user's own")
        source = self.saved("wood.png")
        up = "../" * 24 + own.replace(os.sep, "/").lstrip("/").split(":/")[-1]

        def alter(entry, data):
            if entry != "Document.xml":
                return data
            text = data.decode()
            text = text.replace('"Scene/wood.png"', '"%s"' % up)
            urls = (
                '<Property name="Urls" type="App::PropertyStringList">'
                '<StringList count="1"><String value="%s"/></StringList></Property>' % own
            )
            text, count = re.subn(r'(<Property name="VrmlFile")', lambda m: urls + m.group(1), text)
            self.assertEqual(count, 1)
            return re.sub(
                r'<Properties Count="(\d+)"([^>]*>\s*(?:<_Property[^>]*>\s*)*<Property name="[^"]*"'
                r'(?:(?!</Properties>).)*name="Urls")',
                lambda m: '<Properties Count="%d"%s' % (int(m.group(1)) + 1, m.group(2)),
                text,
                count=1,
                flags=re.S,
            ).encode()

        # the entry itself is not there
        path = self.path("names.FCStd")
        with zipfile.ZipFile(source) as old, zipfile.ZipFile(path, "w") as new:
            for entry in old.namelist():
                if not entry.endswith("wood.png"):
                    new.writestr(entry, alter(entry, old.read(entry)))
        doc = FreeCAD.openDocument(path)
        again = self.path("again.FCStd")
        doc.saveAs(again)
        with zipfile.ZipFile(again) as z:
            for entry in z.namelist():
                self.assertNotIn(b"the user's own", z.read(entry), entry)


class AFolderDocument(ReceivedFilesCase):
    """1362, 1359: a document that is a folder has the files of that folder"""

    def setUp(self):
        super().setUp()
        doc = FreeCAD.newDocument("Folder")
        obj = doc.addObject("App::FeaturePython", "Obj")
        obj.addProperty("App::PropertyFileIncluded", "File")
        obj.File = self.write("in.txt", data=b"its content")
        self.folder = self.path("folder")
        os.makedirs(self.folder)
        doc.saveAs(self.folder)
        FreeCAD.closeDocument(doc.Name)
        self.blob = self.path("folder", "blobs", "Obj.File.txt")
        self.assertTrue(os.path.isfile(self.blob), self.files(self.folder))

    def content(self, doc):
        with open(doc.Obj.File, "rb") as f:
            return f.read()

    def testAnOrdinaryOne(self):
        doc = FreeCAD.openDocument(self.folder)
        self.assertEqual(self.content(doc), b"its content")
        doc.addObject("App::FeaturePython", "Other")
        doc.save()

    def testAListWithNamesFromOutside(self):
        """They are left alone, and the document can be saved"""
        own = self.write("own.txt", data=b"the user's own")
        listed = self.path("folder", "blobs", "Content.xml")
        with open(listed) as f:
            text = f.read()
        names = "".join(
            '<F n="%s" h="00"/>' % name for name in ("../../own.txt", own.replace(os.sep, "/"))
        )
        with open(listed, "w") as f:
            f.write(text.replace("<F ", names + "<F ", 1))
        doc = FreeCAD.openDocument(self.folder)
        doc.addObject("App::FeaturePython", "Other")
        doc.save()
        self.assertEqual(self.content(doc), b"its content")
        with open(own, "rb") as f:
            self.assertEqual(f.read(), b"the user's own")

    def testALinkThatLeadsOut(self):
        """No file is read through one"""
        own = self.write("own.txt", data=b"the user's own")
        os.remove(self.blob)
        try:
            os.symlink(own, self.blob)
        except (OSError, NotImplementedError):
            self.skipTest("no links here")
        doc = FreeCAD.openDocument(self.folder)
        file = doc.Obj.File
        if file:
            self.assertNotEqual(self.content(doc), b"the user's own")
        archive = self.path("archive.FCStd")
        try:
            doc.saveAs(archive)
        except Exception:
            return
        with zipfile.ZipFile(archive) as z:
            for entry in z.namelist():
                self.assertNotIn(b"the user's own", z.read(entry), entry)

    def testALinkThatLeadsOutIsKeptBySaves(self):
        """What it is for is not dropped: the value names its file still, and
        has it once the file is there"""
        own = self.write("own.txt", data=b"the user's own")
        os.remove(self.blob)
        try:
            os.symlink(own, self.blob)
        except (OSError, NotImplementedError):
            self.skipTest("no links here")
        doc = FreeCAD.openDocument(self.folder)
        for name in ("Other", "Another"):
            doc.addObject("App::FeaturePython", name)
            doc.save()
            self.assertTrue(os.path.islink(self.blob), self.files(self.folder))
        with open(own, "rb") as f:
            self.assertEqual(f.read(), b"the user's own")
        FreeCAD.closeDocument(doc.Name)
        os.remove(self.blob)
        with open(self.blob, "wb") as f:
            f.write(b"its content")
        doc = FreeCAD.openDocument(self.folder)
        self.assertIsNotNone(doc.getObject("Another"))
        self.assertEqual(self.content(doc), b"its content")

    def testItsContentGivenAgainIsSavedBesideTheLink(self):
        """A file of its own, the link and what it leads to as they were"""
        own = self.write("own.txt", data=b"the user's own")
        os.remove(self.blob)
        try:
            os.symlink(own, self.blob)
        except (OSError, NotImplementedError):
            self.skipTest("no links here")
        doc = FreeCAD.openDocument(self.folder)
        doc.Obj.File = self.write("again.txt", data=b"its content")
        doc.save()
        FreeCAD.closeDocument(doc.Name)
        self.assertTrue(os.path.islink(self.blob), self.files(self.folder))
        with open(own, "rb") as f:
            self.assertEqual(f.read(), b"the user's own")
        doc = FreeCAD.openDocument(self.folder)
        self.assertEqual(self.content(doc), b"its content")

    def testTheFolderByALink(self):
        """Where the folder itself is reached by one, its files are its own"""
        link = self.path("link")
        try:
            os.symlink(self.folder, link, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("no links here")
        doc = FreeCAD.openDocument(link)
        self.assertEqual(self.content(doc), b"its content")
