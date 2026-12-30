# ***************************************************************************
# *   Copyright (c) 2026 FreeCAD contributors                               *
# *                                                                         *
# *   This file is part of the FreeCAD CAx development system.              *
# *                                                                         *
# *   This program is free software; you can redistribute it and/or modify  *
# *   it under the terms of the GNU Lesser General Public License (LGPL)    *
# *   as published by the Free Software Foundation; either version 2 of     *
# *   the License, or (at your option) any later version.                   *
# *                                                                         *
# *   This program is distributed in the hope that it will be useful,       *
# *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
# *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
# *   GNU Library General Public License for more details.                  *
# *                                                                         *
# *   You should have received a copy of the GNU Library General Public     *
# *   License along with this program; if not, write to the Free Software   *
# *   Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  *
# *   USA                                                                   *
# ***************************************************************************

"""Reference-counted included-file storage (App::PropertyFileIncluded).

The behaviour under test is described in docs/FileBlobsManager.md. The cases are
grouped by the concern they pin down:

  BlobStorageCases      content addressing, sharing, naming, immutability
  BlobRefCountCases     lifetime: who keeps a file alive, who deletes it
  BlobPersistenceCases  archive shape and round-trips, including the
                        forward-only-merge ordering regression (docs §4)
  BlobSaveOptionCases   ForceXML / SplitXML / PreferBinary over both writers
  BlobNamingCases       stable saved names, the content index, pruning (docs sec 13)
  BlobExportImportCases the export/import path (copyObject, clipboard)
  BlobArchiveStoreCases a reopened archive served from the pack store (docs sec 14, 15)
  BlobPackStoreCases    segments, batches, raw members, repack (docs sec 15.7-15.10)

Run headless with:  FreeCADCmd -t FileBlobs
"""

import base64
import hashlib
import os
import shutil
import tempfile
import time
import unittest
import zipfile
from xml.etree import ElementTree

import FreeCAD

import ArchiveMembers

try:
    import Part

    HAS_PART = True
except ImportError:
    HAS_PART = False

BLOB_DIR = "blobs"
BLOB_INDEX = "Content.xml"


def logIsOn():
    """The transaction log keeps what a document drops, as its history
    (docs/TransactionLogJournal.md sec 23.16), so nothing dies with it on."""
    params = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
    return params.GetInt("TransactionLog", 2) != 0


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


class BlobTestCase(unittest.TestCase):
    """Scratch directory, document bookkeeping and blob-aware assertions."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="fc_blob_test_")
        self.docs = []
        self.sources = 0
        self.history = ArchiveMembers.HistoryLeftOut()

    def tearDown(self):
        for name in list(self.docs):
            if name in FreeCAD.listDocuments():
                FreeCAD.closeDocument(name)
        shutil.rmtree(self.tmp, ignore_errors=True)
        self.history.release()

    # -- fixtures ----------------------------------------------------------

    def newDocument(self, name="BlobDoc"):
        doc = FreeCAD.newDocument(name)
        self.docs.append(doc.Name)
        # Shared entries are part of this fork's format. Stated rather than
        # inherited, so these cases do not move when the default does -- and
        # the cases that want upstream's format say so too.
        doc.SaveSchemaVersion = 5
        return doc

    def openDocument(self, path):
        doc = FreeCAD.openDocument(path)
        self.docs.append(doc.Name)
        return doc

    def sourceFile(self, name, content=b"payload"):
        """An external file to be embedded, outside any transient directory."""
        path = os.path.join(self.tmp, name)
        with open(path, "wb") as handle:
            handle.write(content)
        return path

    def fileObject(self, doc, name, content=b"payload", saveName=None):
        obj = doc.addObject("App::DocumentObjectFileIncluded", name)
        # The source is numbered rather than named after the object: what
        # the blob layer derives comes from the object and the property, not
        # from this file, and an object name is only required to be a Python
        # identifier. Named after the object, the cases that pass a name the
        # file system refuses would need the fixture itself to write "CON.src"
        # (the console, on Windows) or a path past MAX_PATH.
        self.sources += 1
        src = self.sourceFile("source%d.src" % self.sources, content)
        obj.File = (src, saveName) if saveName else src
        return obj

    def projectPath(self, name="project.TStd"):
        return os.path.join(self.tmp, name)

    def directoryPath(self, name="project_dir"):
        """An unpacked project: a directory save, which is a different writer."""
        path = os.path.join(self.tmp, name)
        os.makedirs(path)
        return path

    # -- assertions --------------------------------------------------------

    def assertContent(self, obj, expected):
        path = obj.File
        self.assertTrue(path, "property has no value")
        self.assertTrue(os.path.exists(path), "stored file is missing: %s" % path)
        with open(path, "rb") as handle:
            self.assertEqual(handle.read(), expected)

    def blobEntries(self, project):
        """The content entries of an archive -- the index describes them
        rather than being one of them, so it is not counted here."""
        names = zipfile.ZipFile(project).namelist()
        index = "%s/%s" % (BLOB_DIR, BLOB_INDEX)
        return [n for n in names if n.startswith(BLOB_DIR + "/") and n != index]

    def storedBlobs(self, doc):
        """Files actually present in the document's blob store: content with a
        file of its own, not the pack store's segments, which hold content
        until something asks for a path (docs sec 15.7)."""
        blobdir = os.path.join(doc.TransientDir, BLOB_DIR)
        if not os.path.isdir(blobdir):
            return []
        return sorted(n for n in os.listdir(blobdir) if not n.startswith("seg-"))

    def archiveCopies(self, doc):
        """The pack store's segments in the document's blob store."""
        blobdir = os.path.join(doc.TransientDir, BLOB_DIR)
        if not os.path.isdir(blobdir):
            return []
        return sorted(n for n in os.listdir(blobdir) if n.startswith("seg-"))

    def documentXml(self, project):
        return zipfile.ZipFile(project).read("Document.xml").decode("utf-8")

    def directoryBlobs(self, project):
        blobdir = os.path.join(project, BLOB_DIR)
        if not os.path.isdir(blobdir):
            return []
        return sorted(n for n in os.listdir(blobdir) if n != BLOB_INDEX)

    def blobIndex(self, project):
        """The content index of a saved project: name -> (hash, referrers)."""
        entry = "%s/%s" % (BLOB_DIR, BLOB_INDEX)
        if os.path.isdir(project):
            path = os.path.join(project, BLOB_DIR, BLOB_INDEX)
            if not os.path.exists(path):
                return {}
            with open(path, "rb") as handle:
                data = handle.read()
        else:
            archive = zipfile.ZipFile(project)
            if entry not in archive.namelist():
                return {}
            data = archive.read(entry)
        root = ElementTree.fromstring(data)
        return {n.get("n"): (n.get("h"), (n.get("r") or "").split()) for n in root}

    def blobBytes(self, project, name):
        with open(os.path.join(project, BLOB_DIR, name), "rb") as handle:
            return handle.read()

    def blobSnapshot(self, project):
        """The blob directory of an unpacked project with its bytes, index
        included -- what version control would see of it.

        Document.xml is deliberately left out: every save writes a new
        LastModifiedDate into it, so it can never be byte-identical and says
        nothing about whether the blob layer churned."""
        blobdir = os.path.join(project, BLOB_DIR)
        snapshot = {}
        if not os.path.isdir(blobdir):
            return snapshot
        for name in os.listdir(blobdir):
            with open(os.path.join(blobdir, name), "rb") as handle:
                snapshot[name] = handle.read()
        return snapshot

    def directoryXml(self, project):
        """Every XML file of an unpacked project, joined -- SplitXML decides
        which of them an object's properties ended up in."""
        parts = []
        for name in sorted(os.listdir(project)):
            if name.endswith(".xml"):
                with open(os.path.join(project, name), "rb") as handle:
                    parts.append(handle.read().decode("utf-8", "replace"))
        return "\n".join(parts)

    @staticmethod
    def sha1(content):
        return hashlib.sha1(content).hexdigest()


# ---------------------------------------------------------------------------
# storage: content addressing, sharing, naming
# ---------------------------------------------------------------------------


class BlobStorageCases(BlobTestCase):
    def testStoredInTheBlobDirectory(self):
        """The transient name is a uuid, not the hash: the store is a cache
        and nothing outside it may address a file by name. The extension is
        kept, because the path is handed to whatever consumes the content --
        before a neutral ".blob" (docs/HandsOnQueue.md entry 206): a close
        deletes the directory, and a ransomware guard watches the delete of a
        file with an image extension."""
        doc = self.newDocument()
        content = b"content addressed"
        obj = self.fileObject(doc, "File1", content, saveName="picture.png")
        name = os.path.basename(obj.File)
        self.assertEqual(os.path.basename(os.path.dirname(obj.File)), BLOB_DIR)
        self.assertNotEqual(name, self.sha1(content))
        self.assertTrue(name.endswith(".png.blob"), name)

    def testIdenticalContentIsShared(self):
        """Same bytes, different source files and names -> one file on disk."""
        doc = self.newDocument()
        first = self.fileObject(doc, "File1", b"shared", saveName="a.txt")
        second = self.fileObject(doc, "File2", b"shared", saveName="b.txt")
        self.assertEqual(first.File, second.File)
        self.assertEqual(len(self.storedBlobs(doc)), 1)

    def testDistinctContentIsNotShared(self):
        doc = self.newDocument()
        first = self.fileObject(doc, "File1", b"one")
        second = self.fileObject(doc, "File2", b"two")
        self.assertNotEqual(first.File, second.File)
        self.assertEqual(len(self.storedBlobs(doc)), 2)

    def testEmptyValue(self):
        doc = self.newDocument()
        obj = doc.addObject("App::DocumentObjectFileIncluded", "File1")
        self.assertEqual(obj.File, "")
        self.assertEqual(self.storedBlobs(doc), [])

    def testBinaryIntegrity(self):
        """Arbitrary bytes survive storage untouched (no text mangling)."""
        doc = self.newDocument()
        content = bytes(range(256)) * 64
        obj = self.fileObject(doc, "File1", content)
        self.assertContent(obj, content)

    def testStoredFileIsReadOnly(self):
        """Blobs are immutable; the stored file must not be writable."""
        doc = self.newDocument()
        obj = self.fileObject(doc, "File1", b"immutable")
        self.assertFalse(os.access(obj.File, os.W_OK))

    def testAssigningSameFileRejected(self):
        doc = self.newDocument()
        obj = self.fileObject(doc, "File1", b"payload")
        with self.assertRaises(Exception):
            obj.File = obj.File

    def testReplacingContentCreatesNewBlob(self):
        doc = self.newDocument()
        obj = self.fileObject(doc, "File1", b"first")
        first = obj.File
        obj.File = self.sourceFile("second.src", b"second")
        self.assertNotEqual(obj.File, first)
        self.assertContent(obj, b"second")

    def testReplacingContentDropsUnreferencedBlob(self):
        doc = self.newDocument()
        doc.UndoMode = 0
        obj = self.fileObject(doc, "File1", b"first")
        first = obj.File
        obj.File = self.sourceFile("second.src", b"second")
        self.assertFalse(os.path.exists(first))


# ---------------------------------------------------------------------------
# lifetime
# ---------------------------------------------------------------------------


class BlobRefCountCases(BlobTestCase):
    def testSharedFileSurvivesOneReferrer(self):
        doc = self.newDocument()
        doc.UndoMode = 0
        first = self.fileObject(doc, "File1", b"shared")
        second = self.fileObject(doc, "File2", b"shared")
        path = first.File
        doc.removeObject(first.Name)
        self.assertTrue(os.path.exists(path))
        self.assertContent(second, b"shared")

    def testLastReferrerDeletesFile(self):
        doc = self.newDocument()
        doc.UndoMode = 0
        obj = self.fileObject(doc, "File1", b"only")
        path = obj.File
        doc.removeObject(obj.Name)
        self.assertFalse(os.path.exists(path))

    def testUndoRestoresPreviousContent(self):
        doc = self.newDocument()
        doc.UndoMode = 1
        obj = self.fileObject(doc, "File1", b"first")
        doc.openTransaction("replace")
        obj.File = self.sourceFile("second.src", b"second")
        doc.commitTransaction()
        self.assertContent(obj, b"second")
        doc.undo()
        self.assertContent(obj, b"first")
        doc.redo()
        self.assertContent(obj, b"second")

    def testUndoOfDeleteRestoresContent(self):
        doc = self.newDocument()
        doc.UndoMode = 1
        obj = self.fileObject(doc, "File1", b"payload")
        doc.openTransaction("remove")
        doc.removeObject(obj.Name)
        doc.commitTransaction()
        doc.undo()
        self.assertContent(doc.getObject("File1"), b"payload")

    def testTransactionSnapshotDoesNotDuplicate(self):
        """Copy() is a refcount increment: undo state costs no extra file."""
        doc = self.newDocument()
        doc.UndoMode = 1
        obj = self.fileObject(doc, "File1", b"payload")
        doc.openTransaction("touch")
        obj.Label = "renamed"
        doc.commitTransaction()
        # Content in the pack store has a file only once asked for a path.
        self.assertContent(obj, b"payload")
        self.assertEqual(len(self.storedBlobs(doc)), 1)

    def testCopyObjectSharesContent(self):
        doc = self.newDocument()
        obj = self.fileObject(doc, "File1", b"shared")
        copies = doc.copyObject([obj])
        self.assertEqual(len(copies), 1)
        self.assertContent(copies[0], b"shared")
        self.assertEqual(len(self.storedBlobs(doc)), 1)


# ---------------------------------------------------------------------------
# persistence
# ---------------------------------------------------------------------------


class BlobPersistenceCases(BlobTestCase):
    def testRoundTrip(self):
        doc = self.newDocument()
        self.fileObject(doc, "File1", b"round trip")
        project = self.projectPath()
        doc.saveAs(project)
        FreeCAD.closeDocument(doc.Name)
        reopened = self.openDocument(project)
        self.assertContent(reopened.getObject("File1"), b"round trip")

    @unittest.skipUnless(HAS_PART, "Part module not available")
    def testOrderingFilePropertyBeforeShape(self):
        """A file property followed by any other archive entry (docs §4).

        The forward-only merge in ZipReader::readFiles dropped the blob here:
        the shape entry was written between the property and its content.
        """
        doc = self.newDocument()
        self.fileObject(doc, "File1", b"ordered")
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        project = self.projectPath()
        doc.saveAs(project)
        FreeCAD.closeDocument(doc.Name)
        reopened = self.openDocument(project)
        self.assertContent(reopened.getObject("File1"), b"ordered")
        self.assertTrue(reopened.getObject("Box").Shape.isValid())

    @unittest.skipUnless(HAS_PART, "Part module not available")
    def testOrderingFilePropertyAfterShape(self):
        doc = self.newDocument()
        doc.addObject("Part::Box", "Box")
        self.fileObject(doc, "File1", b"ordered")
        doc.recompute()
        project = self.projectPath()
        doc.saveAs(project)
        FreeCAD.closeDocument(doc.Name)
        reopened = self.openDocument(project)
        self.assertContent(reopened.getObject("File1"), b"ordered")

    @unittest.skipUnless(HAS_PART, "Part module not available")
    def testOrderingInterleaved(self):
        doc = self.newDocument()
        for index in range(3):
            self.fileObject(doc, "File%d" % index, b"payload %d" % index)
            doc.addObject("Part::Box", "Box%d" % index)
        doc.recompute()
        project = self.projectPath()
        doc.saveAs(project)
        FreeCAD.closeDocument(doc.Name)
        reopened = self.openDocument(project)
        for index in range(3):
            self.assertContent(reopened.getObject("File%d" % index), b"payload %d" % index)

    def testArchiveLayout(self):
        """The text for other programs (register 1220), Document.xml, then the blob entries,
        then everything else."""
        doc = self.newDocument()
        self.fileObject(doc, "File1", b"layout")
        project = self.projectPath()
        doc.saveAs(project)
        names = zipfile.ZipFile(project).namelist()
        self.assertEqual(names.pop(0), "README.txt")
        self.assertEqual(names[0], "Document.xml")
        self.assertTrue(names[1].startswith(BLOB_DIR + "/"))
        tail = [n for n in names[2:] if n.startswith(BLOB_DIR + "/")]
        blobs = [n for n in names if n.startswith(BLOB_DIR + "/")]
        self.assertEqual(len(tail), len(blobs) - 1, "blob entries must be contiguous")

    def testSharedContentIsOneArchiveEntry(self):
        doc = self.newDocument()
        self.fileObject(doc, "File1", b"shared", saveName="a.txt")
        self.fileObject(doc, "File2", b"shared", saveName="b.txt")
        project = self.projectPath()
        doc.saveAs(project)
        self.assertEqual(len(self.blobEntries(project)), 1)

    def testManyReferrersOneArchiveEntry(self):
        doc = self.newDocument()
        for index in range(10):
            self.fileObject(doc, "File%d" % index, b"shared")
        project = self.projectPath()
        doc.saveAs(project)
        self.assertEqual(len(self.blobEntries(project)), 1)
        FreeCAD.closeDocument(doc.Name)
        reopened = self.openDocument(project)
        for index in range(10):
            self.assertContent(reopened.getObject("File%d" % index), b"shared")
        self.assertEqual(len(self.storedBlobs(reopened)), 1)

    def testEntryNamedAfterItsReferrer(self):
        """`Object.Property` plus the extension the property stores it under,
        which is what a diff of an unpacked project has to be able to follow."""
        doc = self.newDocument()
        self.fileObject(doc, "File1", b"named", saveName="picture.png")
        project = self.projectPath()
        doc.saveAs(project)
        self.assertEqual(self.blobEntries(project), ["%s/File1.File.png" % BLOB_DIR])

    def testIndexRecordsNameHashAndReferrer(self):
        doc = self.newDocument()
        content = b"indexed"
        obj = self.fileObject(doc, "File1", content, saveName="picture.png")
        objid = obj.ID
        project = self.projectPath()
        doc.saveAs(project)
        index = self.blobIndex(project)
        self.assertEqual(list(index), ["File1.File.png"])
        digest, referrers = index["File1.File.png"]
        self.assertEqual(digest, self.sha1(content))
        self.assertEqual(referrers, ["%d:File1.File" % objid])

    def testIndexListsEveryReferrerOfSharedContent(self):
        """Shared content collapses to one file, so the index carries a list."""
        doc = self.newDocument()
        first = self.fileObject(doc, "File1", b"shared", saveName="a.txt")
        second = self.fileObject(doc, "File2", b"shared", saveName="b.txt")
        project = self.projectPath()
        doc.saveAs(project)
        index = self.blobIndex(project)
        self.assertEqual(list(index), ["File1.File.txt"])
        self.assertEqual(
            index["File1.File.txt"][1],
            ["%d:File1.File" % first.ID, "%d:File2.File" % second.ID],
        )

    def testNameFollowsTheLowestReferrer(self):
        """The name belongs to the naming referrer, not to the referrer set:
        when that object goes, the name is re-derived from the next one --
        which is what stops a stale name squatting on a reused one."""
        doc = self.newDocument()
        self.fileObject(doc, "File1", b"shared", saveName="a.txt")
        self.fileObject(doc, "File2", b"shared", saveName="b.txt")
        project = self.directoryPath()
        doc.saveAs(project)
        self.assertEqual(self.directoryBlobs(project), ["File1.File.txt"])
        doc.removeObject("File1")
        doc.save()
        self.assertEqual(self.directoryBlobs(project), ["File2.File.txt"])

    def testPropertyKeepsItsOwnName(self):
        """Sharing content must not merge the properties' file names."""
        doc = self.newDocument()
        self.fileObject(doc, "File1", b"shared", saveName="alpha.txt")
        self.fileObject(doc, "File2", b"shared", saveName="beta.txt")
        project = self.projectPath()
        doc.saveAs(project)
        xml = self.documentXml(project)
        self.assertIn('name="alpha.txt"', xml)
        self.assertIn('name="beta.txt"', xml)

    def testRestoreLeavesNoUnclaimedContent(self):
        """The restore hold is cleared, and clears only what nobody claimed."""
        doc = self.newDocument()
        self.fileObject(doc, "File1", b"claimed")
        self.fileObject(doc, "File2", b"also claimed")
        project = self.projectPath()
        doc.saveAs(project)
        FreeCAD.closeDocument(doc.Name)
        reopened = self.openDocument(project)
        # Content first: a reopened archive gives a blob its file only when
        # the path is asked for, which is what assertContent() does.
        self.assertContent(reopened.getObject("File1"), b"claimed")
        self.assertContent(reopened.getObject("File2"), b"also claimed")
        self.assertEqual(len(self.storedBlobs(reopened)), 2)

    def testResaveDropsReplacedContent(self):
        doc = self.newDocument()
        doc.UndoMode = 0
        obj = self.fileObject(doc, "File1", b"first")
        project = self.projectPath()
        doc.saveAs(project)
        obj.File = self.sourceFile("second.src", b"second")
        doc.save()
        self.assertEqual(len(self.blobEntries(project)), 1)
        FreeCAD.closeDocument(doc.Name)
        reopened = self.openDocument(project)
        self.assertContent(reopened.getObject("File1"), b"second")

    def testSaveAsRelocatesStore(self):
        """saveAs changes TransientDir; stored paths must be repaired."""
        doc = self.newDocument()
        obj = self.fileObject(doc, "File1", b"relocated")
        doc.saveAs(self.projectPath("first.TStd"))
        doc.saveAs(self.projectPath("second.TStd"))
        self.assertContent(obj, b"relocated")
        FreeCAD.closeDocument(doc.Name)
        reopened = self.openDocument(self.projectPath("second.TStd"))
        self.assertContent(reopened.getObject("File1"), b"relocated")

    def testSaveCopyKeepsDocumentUsable(self):
        doc = self.newDocument()
        obj = self.fileObject(doc, "File1", b"copy")
        doc.saveAs(self.projectPath("main.TStd"))
        doc.saveCopy(self.projectPath("copy.TStd"))
        self.assertContent(obj, b"copy")
        self.assertEqual(len(self.blobEntries(self.projectPath("copy.TStd"))), 1)

    def testRevertRestoresContent(self):
        doc = self.newDocument()
        obj = self.fileObject(doc, "File1", b"reverted")
        project = self.projectPath()
        doc.saveAs(project)
        doc.restore()
        self.assertContent(doc.getObject("File1"), b"reverted")

    def testSchemaFourFallback(self):
        """Lowering the schema keeps the per-property self-contained form."""
        doc = self.newDocument()
        self.fileObject(doc, "File1", b"legacy", saveName="legacy.txt")
        doc.SaveSchemaVersion = 4
        project = self.projectPath("project.FCStd")
        doc.saveAs(project)
        self.assertEqual(self.blobEntries(project), [])
        self.assertIn("legacy.txt", zipfile.ZipFile(project).namelist())
        FreeCAD.closeDocument(doc.Name)
        reopened = self.openDocument(project)
        self.assertContent(reopened.getObject("File1"), b"legacy")

    def testSchemaFourSharedContentIsDuplicated(self):
        """Schema 4 cannot express sharing: one entry per property."""
        doc = self.newDocument()
        self.fileObject(doc, "File1", b"shared", saveName="a.txt")
        self.fileObject(doc, "File2", b"shared", saveName="b.txt")
        doc.SaveSchemaVersion = 4
        project = self.projectPath("project.FCStd")
        doc.saveAs(project)
        names = zipfile.ZipFile(project).namelist()
        self.assertIn("a.txt", names)
        self.assertIn("b.txt", names)
        FreeCAD.closeDocument(doc.Name)
        reopened = self.openDocument(project)
        self.assertContent(reopened.getObject("File1"), b"shared")
        self.assertContent(reopened.getObject("File2"), b"shared")

    def testSchemaFourRestoreKeepsOneFileAndStagesNone(self):
        """A per-property entry is restored out of memory: six properties with
        one content come back onto one stored file, whitespace at its start
        and all, and nothing is left under the properties' own names."""
        doc = self.newDocument()
        content = b"\n \tbegins with whitespace"
        for i in range(6):
            self.fileObject(doc, "File%d" % i, content, saveName="page%d.svg" % i)
        self.fileObject(doc, "Other", b"other", saveName="other.txt")
        doc.SaveSchemaVersion = 4
        project = self.projectPath("project.FCStd")
        doc.saveAs(project)
        FreeCAD.closeDocument(doc.Name)
        reopened = self.openDocument(project)
        for i in range(6):
            self.assertContent(reopened.getObject("File%d" % i), content)
        self.assertContent(reopened.getObject("Other"), b"other")
        self.assertEqual(len(set(reopened.getObject("File%d" % i).File for i in range(6))), 1)
        self.assertEqual(len(self.storedBlobs(reopened)), 2)
        staged = [
            n for n in os.listdir(reopened.TransientDir) if n.startswith("page") or n == "other.txt"
        ]
        self.assertEqual(staged, [])

    def testUnwritableSchemaIsClamped(self):
        doc = self.newDocument()
        doc.SaveSchemaVersion = 99
        self.assertIn(doc.SaveSchemaVersion, (4, 5))


# ---------------------------------------------------------------------------
# the document's save options (docs §6.1)
# ---------------------------------------------------------------------------


class BlobSaveOptionCases(BlobTestCase):
    """ForceXML, SplitXML and PreferBinary against the blob path.

    ForceXML and SplitXML only take effect for a directory save, so most of
    these save an unpacked project -- which is also the writer autosave
    recovery uses.
    """

    def testDirectoryRoundTrip(self):
        doc = self.newDocument()
        self.fileObject(doc, "File1", b"unpacked", saveName="a.txt")
        project = self.directoryPath()
        doc.saveAs(project)
        self.assertEqual(self.directoryBlobs(project), ["File1.File.txt"])
        FreeCAD.closeDocument(doc.Name)
        reopened = self.openDocument(project)
        self.assertContent(reopened.getObject("File1"), b"unpacked")

    def testDirectorySharedContentIsOneFile(self):
        doc = self.newDocument()
        self.fileObject(doc, "File1", b"shared", saveName="a.txt")
        self.fileObject(doc, "File2", b"shared", saveName="b.txt")
        project = self.directoryPath()
        doc.saveAs(project)
        self.assertEqual(len(self.directoryBlobs(project)), 1)
        FreeCAD.closeDocument(doc.Name)
        reopened = self.openDocument(project)
        self.assertContent(reopened.getObject("File1"), b"shared")
        self.assertContent(reopened.getObject("File2"), b"shared")
        # Read in the folder, not copied into the store (TransactionLogJournal.md
        # sec 38.9): one file for both.
        self.assertEqual(self.storedBlobs(reopened), [])
        self.assertEqual(reopened.getObject("File1").File, reopened.getObject("File2").File)
        self.assertTrue(
            os.path.realpath(reopened.getObject("File1").File).startswith(
                os.path.realpath(project) + os.sep))

    def testDirectoryResaveKeepsStoredContent(self):
        """The index is what proves an existing file still holds what this
        blob holds, so a re-save skips it -- and must not lose it by
        skipping. The name alone proves nothing once names are derived."""
        doc = self.newDocument()
        self.fileObject(doc, "File1", b"unchanged", saveName="a.txt")
        project = self.directoryPath()
        doc.saveAs(project)
        stored = os.path.join(project, BLOB_DIR, "File1.File.txt")
        stamp = os.stat(stored).st_mtime_ns
        doc.save()
        self.assertTrue(os.path.exists(stored))
        self.assertEqual(os.stat(stored).st_mtime_ns, stamp, "unchanged blob rewritten")

    def testSplitXmlRoundTrip(self):
        """Object data in per-object XML files: those are written after the
        blobs, so only the up-front collect pass can have caught them."""
        doc = self.newDocument()
        self.fileObject(doc, "File1", b"split", saveName="a.txt")
        doc.SplitXML = True
        project = self.directoryPath()
        doc.saveAs(project)
        self.assertIn("File1.xml", os.listdir(project))
        self.assertEqual(self.directoryBlobs(project), ["File1.File.txt"])
        FreeCAD.closeDocument(doc.Name)
        reopened = self.openDocument(project)
        self.assertContent(reopened.getObject("File1"), b"split")

    def testNoSplitXmlRoundTrip(self):
        doc = self.newDocument()
        self.fileObject(doc, "File1", b"joined", saveName="a.txt")
        doc.SplitXML = False
        project = self.directoryPath()
        doc.saveAs(project)
        self.assertNotIn("File1.xml", os.listdir(project))
        self.assertEqual(self.directoryBlobs(project), ["File1.File.txt"])
        FreeCAD.closeDocument(doc.Name)
        reopened = self.openDocument(project)
        self.assertContent(reopened.getObject("File1"), b"joined")

    def testForceXmlInlinesContent(self):
        """Above level 3 the document carries its content itself: the same
        table, written as base64 inside Document.xml instead of as entries."""
        doc = self.newDocument()
        content = b"inlined"
        self.fileObject(doc, "File1", content, saveName="a.txt")
        doc.ForceXML = 4
        project = self.directoryPath()
        doc.saveAs(project)
        self.assertEqual(self.directoryBlobs(project), [])
        xml = self.directoryXml(project)
        self.assertIn('<Blobs Count="1">', xml)
        self.assertIn('<Blob hash="%s"' % self.sha1(content), xml)
        self.assertIn(base64.b64encode(content).decode(), xml)
        # The property form does not change with the option.
        self.assertIn('<FileIncluded hash="%s"' % self.sha1(content), xml)
        FreeCAD.closeDocument(doc.Name)
        reopened = self.openDocument(project)
        self.assertContent(reopened.getObject("File1"), content)

    def testForceXmlBlobsPrecedeTheObjects(self):
        """The table has to be ahead of everything that can refer to it."""
        doc = self.newDocument()
        self.fileObject(doc, "File1", b"ordered", saveName="a.txt")
        doc.SplitXML = False
        doc.ForceXML = 4
        project = self.directoryPath()
        doc.saveAs(project)
        with open(os.path.join(project, "Document.xml")) as handle:
            xml = handle.read()
        self.assertLess(xml.index("<Blobs "), xml.index("<Properties "))
        self.assertLess(xml.index("</Blobs>"), xml.index("<Objects "))

    def testForceXmlKeepsContentShared(self):
        """Inlining is a different place for the table, not a reason to give
        up sharing: one entry for two properties, in the file and after it."""
        doc = self.newDocument()
        self.fileObject(doc, "File1", b"shared", saveName="a.txt")
        self.fileObject(doc, "File2", b"shared", saveName="b.txt")
        doc.ForceXML = 4
        project = self.directoryPath()
        doc.saveAs(project)
        xml = self.directoryXml(project)
        self.assertIn('<Blobs Count="1">', xml)
        self.assertEqual(xml.count("<Blob hash="), 1)
        FreeCAD.closeDocument(doc.Name)
        reopened = self.openDocument(project)
        self.assertContent(reopened.getObject("File1"), b"shared")
        self.assertContent(reopened.getObject("File2"), b"shared")
        self.assertEqual(len(self.storedBlobs(reopened)), 1)

    def testForceXmlBinaryIntegrity(self):
        """Every remainder of the base64 group, since the table is base64."""
        for length in (1, 2, 3, 4, 5, 255):
            content = bytes(bytearray((i % 251) for i in range(length)))
            doc = self.newDocument("BlobDoc%d" % length)
            self.fileObject(doc, "File1", content, saveName="a.bin")
            doc.ForceXML = 4
            project = self.directoryPath("inline_%d" % length)
            doc.saveAs(project)
            name = doc.Name
            FreeCAD.closeDocument(name)
            self.docs.remove(name)
            reopened = self.openDocument(project)
            name = reopened.Name
            self.assertContent(reopened.getObject("File1"), content)
            FreeCAD.closeDocument(name)
            self.docs.remove(name)

    def testForceXmlKeepsPropertyNames(self):
        """Sharing content must not merge the names, inline form included: the
        stored file is named by hash, so the name lives on the property and has
        to survive the round trip."""
        doc = self.newDocument()
        self.fileObject(doc, "File1", b"shared", saveName="alpha.txt")
        self.fileObject(doc, "File2", b"shared", saveName="beta.txt")
        doc.ForceXML = 4
        project = self.directoryPath()
        doc.saveAs(project)
        xml = self.directoryXml(project)
        self.assertIn('name="alpha.txt"', xml)
        self.assertIn('name="beta.txt"', xml)
        FreeCAD.closeDocument(doc.Name)
        reopened = self.openDocument(project)
        resaved = self.directoryPath("resaved_dir")
        reopened.saveAs(resaved)
        again = self.directoryXml(resaved)
        self.assertIn('name="alpha.txt"', again)
        self.assertIn('name="beta.txt"', again)

    def testForceXmlBelowFourKeepsBlobEntries(self):
        """Level 3 -- the default -- is not a request for inline content."""
        doc = self.newDocument()
        self.fileObject(doc, "File1", b"entries", saveName="a.txt")
        doc.ForceXML = 3
        project = self.directoryPath()
        doc.saveAs(project)
        self.assertEqual(self.directoryBlobs(project), ["File1.File.txt"])
        self.assertIn("<FileIncluded hash=", self.directoryXml(project))

    def testForceXmlDoesNotReachTheArchive(self):
        """ForceXML is a directory-save option; a packed project ignores it."""
        doc = self.newDocument()
        self.fileObject(doc, "File1", b"packed", saveName="a.txt")
        doc.ForceXML = 4
        project = self.projectPath()
        doc.saveAs(project)
        self.assertEqual(self.blobEntries(project), ["%s/File1.File.txt" % BLOB_DIR])
        FreeCAD.closeDocument(doc.Name)
        reopened = self.openDocument(project)
        self.assertContent(reopened.getObject("File1"), b"packed")

    def testPreferBinaryLeavesContentAlone(self):
        """Stored content is opaque bytes: the option picks a format for
        generated data, and there is nothing to pick for a file."""
        doc = self.newDocument()
        content = bytes(bytearray(range(256)))
        self.fileObject(doc, "File1", content, saveName="a.bin")
        doc.PreferBinary = True
        project = self.projectPath()
        doc.saveAs(project)
        self.assertEqual(self.blobEntries(project), ["%s/File1.File.bin" % BLOB_DIR])
        FreeCAD.closeDocument(doc.Name)
        reopened = self.openDocument(project)
        self.assertContent(reopened.getObject("File1"), content)

    def testPreferBinaryInDirectoryRoundTrip(self):
        doc = self.newDocument()
        self.fileObject(doc, "File1", b"binary mode", saveName="a.bin")
        doc.PreferBinary = True
        project = self.directoryPath()
        doc.saveAs(project)
        self.assertEqual(self.directoryBlobs(project), ["File1.File.bin"])
        FreeCAD.closeDocument(doc.Name)
        reopened = self.openDocument(project)
        self.assertContent(reopened.getObject("File1"), b"binary mode")


# ---------------------------------------------------------------------------
# stable names, the content index, and pruning
# ---------------------------------------------------------------------------


class BlobNamingCases(BlobTestCase):
    """A project saved as a directory exists to be friendly to version
    control, which means its files must keep their names across edits, must
    actually change when their content does, and must not accumulate orphans.
    """

    def testNameSurvivesCloseReopenAndEdit(self):
        doc = self.newDocument()
        self.fileObject(doc, "File1", b"first", saveName="a.txt")
        project = self.directoryPath()
        doc.saveAs(project)
        self.assertEqual(self.directoryBlobs(project), ["File1.File.txt"])

        FreeCAD.closeDocument(doc.Name)
        reopened = self.openDocument(project)
        self.assertEqual(self.directoryBlobs(project), ["File1.File.txt"])

        reopened.getObject("File1").File = self.sourceFile("second.txt", b"second")
        reopened.save()
        self.assertEqual(self.directoryBlobs(project), ["File1.File.txt"])

    def testChangedContentReachesDisk(self):
        """The trap the stable name creates: a file existing under the right
        name no longer proves its content matches, so the skip has to compare
        against the hash the index recorded, or the old bytes stay."""
        doc = self.newDocument()
        obj = self.fileObject(doc, "File1", b"first", saveName="a.txt")
        project = self.directoryPath()
        doc.saveAs(project)
        self.assertEqual(self.blobBytes(project, "File1.File.txt"), b"first")

        obj.File = self.sourceFile("second.txt", b"second")
        doc.save()
        self.assertEqual(self.blobBytes(project, "File1.File.txt"), b"second")
        self.assertEqual(self.blobIndex(project)["File1.File.txt"][0], self.sha1(b"second"))

        FreeCAD.closeDocument(doc.Name)
        self.assertContent(self.openDocument(project).getObject("File1"), b"second")

    def testUnmodifiedResaveDoesNotChangeTheBlobs(self):
        """Two saves of an unmodified project leave the blob layer identical,
        index included -- otherwise every save is a commit."""
        doc = self.newDocument()
        self.fileObject(doc, "File1", b"stable", saveName="a.txt")
        self.fileObject(doc, "File2", b"other", saveName="b.txt")
        project = self.directoryPath()
        doc.saveAs(project)
        before = self.blobSnapshot(project)
        doc.save()
        self.assertEqual(self.blobSnapshot(project), before)

    def testOrphanIsPruned(self):
        """Nothing pruned before this: a directory project accumulated a file
        per content it ever held, and `git add -A` committed them all."""
        doc = self.newDocument()
        self.fileObject(doc, "File1", b"keep", saveName="a.txt")
        obj = self.fileObject(doc, "File2", b"drop", saveName="b.txt")
        project = self.directoryPath()
        doc.saveAs(project)
        self.assertEqual(self.directoryBlobs(project), ["File1.File.txt", "File2.File.txt"])

        doc.removeObject(obj.Name)
        doc.save()
        self.assertEqual(self.directoryBlobs(project), ["File1.File.txt"])
        self.assertEqual(list(self.blobIndex(project)), ["File1.File.txt"])

    def testReplacedContentLeavesNoOrphan(self):
        doc = self.newDocument()
        doc.UndoMode = 0
        obj = self.fileObject(doc, "File1", b"first", saveName="a.txt")
        project = self.directoryPath()
        doc.saveAs(project)
        obj.File = self.sourceFile("second.txt", b"second")
        doc.save()
        self.assertEqual(self.directoryBlobs(project), ["File1.File.txt"])

    def testANameTheFileSystemRefusesIsMadeIntoOneItTakes(self):
        """The names come from whoever made the object and the property, and
        an object's name only has to be a Python identifier.

        That admits any length -- and a directory project writes the name as a
        real file, where ext4 and APFS stop at 255 bytes. A name past that lost
        the file with nothing but a line in the report view. It admits the
        Windows device names too: CON.File.txt is the console, not a file.
        """
        doc = self.newDocument()
        self.fileObject(doc, "x" * 250, b"long", saveName="a.txt")
        self.fileObject(doc, "CON", b"device", saveName="a.txt")
        project = self.directoryPath()
        doc.saveAs(project)

        names = self.directoryBlobs(project)
        self.assertEqual(len(names), 2, names)
        for name in names:
            self.assertLessEqual(len(name.encode("utf-8")), 255, name)
            self.assertTrue(name.endswith(".txt"), name)
            self.assertNotIn(
                name.split(".")[0].upper(), ("CON", "PRN", "AUX", "NUL"), name
            )
        # And every one of them is readable again, which is the point.
        FreeCAD.closeDocument(doc.Name)
        reopened = self.openDocument(project)
        self.assertContent(reopened.getObject("x" * 250), b"long")
        self.assertContent(reopened.getObject("CON"), b"device")

    def testTwoLongNamesStayTwoFiles(self):
        """A name is cut to fit, so two names that agree up to the cut would
        otherwise become one file -- and the second would take the first's
        content. A digest of the whole name is what keeps them apart."""
        doc = self.newDocument()
        self.fileObject(doc, "y" * 240 + "aaa", b"first", saveName="a.txt")
        self.fileObject(doc, "y" * 240 + "bbb", b"second", saveName="a.txt")
        project = self.directoryPath()
        doc.saveAs(project)
        self.assertEqual(len(set(self.directoryBlobs(project))), 2)
        FreeCAD.closeDocument(doc.Name)

        reopened = self.openDocument(project)
        self.assertContent(reopened.getObject("y" * 240 + "aaa"), b"first")
        self.assertContent(reopened.getObject("y" * 240 + "bbb"), b"second")

    def testANonAsciiNameIsKeptAsItIs(self):
        """Non-ASCII is legal on every platform this runs on, and a derived
        name exists to be read -- so it is kept, not transliterated."""
        # Escaped rather than written out, because the sources here are ASCII.
        name = "\u30d1\u30fc\u30c4"
        doc = self.newDocument()
        self.fileObject(doc, name, b"part", saveName="a.txt")
        project = self.directoryPath()
        doc.saveAs(project)
        self.assertEqual(self.directoryBlobs(project), [name + ".File.txt"])
        FreeCAD.closeDocument(doc.Name)
        self.assertContent(self.openDocument(project).getObject(name), b"part")

    def testStrayFileIsNotTouched(self):
        """Only names the previous index listed may be removed, so whatever a
        user put in the directory stays there."""
        doc = self.newDocument()
        self.fileObject(doc, "File1", b"keep", saveName="a.txt")
        project = self.directoryPath()
        doc.saveAs(project)
        stray = os.path.join(project, BLOB_DIR, "notes.txt")
        with open(stray, "wb") as handle:
            handle.write(b"mine")
        doc.save()
        self.assertTrue(os.path.exists(stray))

    def testContentAddressedOrphanIsPruned(self):
        """The one exception: files a save wrote before the index existed are
        the SHA-1 of what they hold, they are ours by construction, and
        nothing else can identify them once the names have moved. Without
        this an upgraded project keeps every orphan it ever accumulated."""
        doc = self.newDocument()
        self.fileObject(doc, "File1", b"keep", saveName="a.txt")
        project = self.directoryPath()
        doc.saveAs(project)
        legacy = os.path.join(project, BLOB_DIR, self.sha1(b"an older save"))
        with open(legacy, "wb") as handle:
            handle.write(b"an older save")
        doc.save()
        self.assertFalse(os.path.exists(legacy))

    def testLegacyDirectoryProjectStillOpens(self):
        """A project written before the index existed has hash-named files and
        no index at all. Identity is the hash in Document.xml, so it restores;
        the names move on the next save, which is the whole cost."""
        doc = self.newDocument()
        self.fileObject(doc, "File1", b"legacy", saveName="a.txt")
        project = self.directoryPath()
        doc.saveAs(project)
        FreeCAD.closeDocument(doc.Name)

        blobdir = os.path.join(project, BLOB_DIR)
        os.remove(os.path.join(blobdir, BLOB_INDEX))
        os.rename(
            os.path.join(blobdir, "File1.File.txt"),
            os.path.join(blobdir, self.sha1(b"legacy")),
        )

        reopened = self.openDocument(project)
        self.assertContent(reopened.getObject("File1"), b"legacy")
        reopened.save()
        self.assertEqual(self.directoryBlobs(project), ["File1.File.txt"])

    def testArchiveCarriesTheIndex(self):
        doc = self.newDocument()
        self.fileObject(doc, "File1", b"packed", saveName="a.txt")
        project = self.projectPath()
        doc.saveAs(project)
        names = zipfile.ZipFile(project).namelist()
        self.assertIn("%s/%s" % (BLOB_DIR, BLOB_INDEX), names)
        self.assertEqual(list(self.blobIndex(project)), ["File1.File.txt"])

    def testDocumentWithoutContentHasNoBlobDirectory(self):
        doc = self.newDocument()
        doc.addObject("App::FeaturePython", "Plain")
        project = self.directoryPath()
        doc.saveAs(project)
        self.assertFalse(os.path.isdir(os.path.join(project, BLOB_DIR)))

    def testSaveAsToAnotherDirectoryWritesTheContent(self):
        """The index is read from the directory being written, not remembered
        from the last one: a save-as goes somewhere whose names mean whatever
        that directory's own index says they mean."""
        doc = self.newDocument()
        self.fileObject(doc, "File1", b"moved", saveName="a.txt")
        first = self.directoryPath("first_dir")
        doc.saveAs(first)

        # The target already holds a file under the name this save will use,
        # with content that has nothing to do with it. Remembering the first
        # directory's index would make that file look like proof of equality.
        second = self.directoryPath("second_dir")
        os.makedirs(os.path.join(second, BLOB_DIR))
        with open(os.path.join(second, BLOB_DIR, "File1.File.txt"), "wb") as handle:
            handle.write(b"someone else's")
        doc.saveAs(second)
        self.assertEqual(self.blobBytes(second, "File1.File.txt"), b"moved")
        FreeCAD.closeDocument(doc.Name)
        self.assertContent(self.openDocument(second).getObject("File1"), b"moved")


# ---------------------------------------------------------------------------
# export / import (clipboard, cross-document copy)
# ---------------------------------------------------------------------------


class BlobExportImportCases(BlobTestCase):
    def testCopyAcrossDocuments(self):
        source = self.newDocument("BlobSource")
        target = self.newDocument("BlobTarget")
        obj = self.fileObject(source, "File1", b"copied")
        copies = target.copyObject([obj])
        self.assertContent(copies[0], b"copied")
        self.assertEqual(len(self.storedBlobs(target)), 1)

    def testCopyTargetOwnsItsContent(self):
        """The target document must not depend on the source staying open."""
        source = self.newDocument("BlobSource")
        target = self.newDocument("BlobTarget")
        obj = self.fileObject(source, "File1", b"owned")
        copies = target.copyObject([obj])
        FreeCAD.closeDocument(source.Name)
        self.assertContent(copies[0], b"owned")
        project = self.projectPath("target.TStd")
        target.saveAs(project)
        FreeCAD.closeDocument(target.Name)
        reopened = self.openDocument(project)
        self.assertContent(reopened.Objects[0], b"owned")

    def testCopySharedContentStaysShared(self):
        source = self.newDocument("BlobSource")
        target = self.newDocument("BlobTarget")
        first = self.fileObject(source, "File1", b"shared", saveName="a.txt")
        second = self.fileObject(source, "File2", b"shared", saveName="b.txt")
        copies = target.copyObject([first, second])
        # A copy's content is restored out of memory into the pack store, and
        # has a file only once asked for a path.
        self.assertEqual(len(set(copy.File for copy in copies)), 1)
        self.assertEqual(len(self.storedBlobs(target)), 1)
        project = self.projectPath("target.TStd")
        target.saveAs(project)
        self.assertEqual(len(self.blobEntries(project)), 1)

    def testCopyCarriesOnlyTheExportedSubset(self):
        """A clipboard buffer must not carry blobs of unrelated objects."""
        source = self.newDocument("BlobSource")
        target = self.newDocument("BlobTarget")
        wanted = self.fileObject(source, "File1", b"wanted")
        self.fileObject(source, "File2", b"unrelated")
        copies = target.copyObject([wanted])
        # As above: asked for its path first. What the store holds without a
        # file is not seen by the count, so the saved target is counted too.
        self.assertContent(copies[0], b"wanted")
        self.assertEqual(len(self.storedBlobs(target)), 1)
        project = self.projectPath("target.TStd")
        target.saveAs(project)
        self.assertEqual(len(self.blobEntries(project)), 1)

    @unittest.skipUnless(HAS_PART, "Part module not available")
    def testCopyFromASavedDocumentCarriesItsContent(self):
        """The copy is exported from the target, but the source's properties
        answer to the source's manager. Once the source had been saved with
        shared entries, that manager still said so during the export, and the
        shapes were written as a hash the fragment did not carry -- found
        again only because the source was open, with a warning (entry 166:
        a binder's temporary copy of scanner.TStd)."""
        source = self.newDocument("BlobSource")
        target = self.newDocument("BlobTarget")
        box = source.addObject("Part::Feature", "Box")
        box.Shape = Part.makeBox(1, 2, 3)
        self.fileObject(source, "File1", b"carried")
        source.saveAs(self.projectPath("source.TStd"))
        heard = []

        def listen(notifier, message, level):
            if "was missing" in message:
                heard.append(message)

        FreeCAD.Console.AttachObserver(listen)
        try:
            copies = target.copyObject([box, source.getObject("File1")])
        finally:
            FreeCAD.Console.DetachObserver(listen)
        self.assertEqual(heard, [])
        self.assertAlmostEqual(copies[0].Shape.Volume, 6.0)
        self.assertContent(copies[1], b"carried")


# ---------------------------------------------------------------------------
# a string property whose stored form is a shared file
# ---------------------------------------------------------------------------


class BlobStringPropertyCases(BlobTestCase):
    """App::PropertyStringIncluded: PropertyString's value, the blob store's
    persistence. Shader sources are what it carries -- a MaterialX document is
    kilobytes of XML, and the same document assigned twice used to go into
    Document.xml twice."""

    # Above PropertyStringIncluded::inlineLimit(), so it earns a file.
    LONG = "<materialx version='1.39'>\n" + ("  <!-- padding -->\n" * 40) + "</materialx>\n"
    OTHER = "<materialx version='1.39'>\n" + ("  <!-- other -->\n" * 40) + "</materialx>\n"
    SHORT = "vec4 main() { return vec4(1.0); }"

    def program(self, doc, name="Prog", source=None, dialect="MATERIALX"):
        obj = doc.addObject("App::ShaderProgram", name)
        obj.Dialect = dialect
        obj.FragmentProgram = self.LONG if source is None else source
        return obj

    def testLongSourceLeavesDocumentXml(self):
        doc = self.newDocument()
        self.program(doc)
        project = self.projectPath()
        doc.saveAs(project)
        self.assertNotIn("materialx version", self.documentXml(project))
        self.assertEqual(len(self.blobEntries(project)), 1)

    def testShortSourceStaysInline(self):
        """A file per one-line source costs more than it saves."""
        doc = self.newDocument()
        self.program(doc, source=self.SHORT, dialect="GLSL")
        project = self.projectPath()
        doc.saveAs(project)
        self.assertIn("vec4 main()", self.documentXml(project))
        self.assertEqual(self.blobEntries(project), [])

    def testRoundTrip(self):
        doc = self.newDocument()
        self.program(doc)
        project = self.projectPath()
        doc.saveAs(project)
        FreeCAD.closeDocument(doc.Name)
        reopened = self.openDocument(project)
        self.assertEqual(reopened.Objects[0].FragmentProgram, self.LONG)

    def testIdenticalSourcesShareOneEntry(self):
        """The whole point: one document assigned twice costs one entry."""
        doc = self.newDocument()
        self.program(doc, "Prog1")
        self.program(doc, "Prog2")
        project = self.projectPath()
        doc.saveAs(project)
        self.assertEqual(len(self.blobEntries(project)), 1)
        FreeCAD.closeDocument(doc.Name)
        reopened = self.openDocument(project)
        for obj in reopened.Objects:
            self.assertEqual(obj.FragmentProgram, self.LONG)

    def testDistinctSourcesAreNotShared(self):
        doc = self.newDocument()
        self.program(doc, "Prog1", self.LONG)
        self.program(doc, "Prog2", self.OTHER)
        project = self.projectPath()
        doc.saveAs(project)
        self.assertEqual(len(self.blobEntries(project)), 2)

    def testEntryNamedAfterTheDialect(self):
        """An unpacked project shows the source under a name that says what it
        is: the dialect decides the extension."""
        doc = self.newDocument()
        self.program(doc, "Prog")
        project = self.directoryPath()
        doc.saveAs(project)
        names = self.directoryBlobs(project)
        self.assertEqual(len(names), 1)
        self.assertTrue(names[0].endswith(".mtlx"), names[0])
        self.assertIn("FragmentProgram", names[0])

    def testEditReplacesTheStoredContent(self):
        doc = self.newDocument()
        obj = self.program(doc)
        project = self.projectPath()
        doc.saveAs(project)
        obj.FragmentProgram = self.OTHER
        doc.save()
        self.assertEqual(len(self.blobEntries(project)), 1)
        FreeCAD.closeDocument(doc.Name)
        reopened = self.openDocument(project)
        self.assertEqual(reopened.Objects[0].FragmentProgram, self.OTHER)

    def testUndoRestoresPreviousSource(self):
        doc = self.newDocument()
        doc.UndoMode = 1
        obj = self.program(doc)
        doc.openTransaction("edit")
        obj.FragmentProgram = self.OTHER
        doc.commitTransaction()
        doc.undo()
        self.assertEqual(obj.FragmentProgram, self.LONG)

    def testSchemaFourKeepsTheContentInline(self):
        """There is no store below schema 5, so the text goes where it always
        went: sharing is forfeited, content never is."""
        doc = self.newDocument()
        doc.SaveSchemaVersion = 4
        self.program(doc)
        project = self.projectPath("project.FCStd")
        doc.saveAs(project)
        self.assertIn("materialx version", self.documentXml(project))
        FreeCAD.closeDocument(doc.Name)
        reopened = self.openDocument(project)
        self.assertEqual(reopened.Objects[0].FragmentProgram, self.LONG)

    def testDocumentWrittenAsAPlainStringStillRestores(self):
        """The migration: these properties were App::PropertyString, and a
        document that states that type must still read back."""
        doc = self.newDocument()
        doc.SaveSchemaVersion = 4  # the inline spelling, as it was written then
        self.program(doc)
        project = self.projectPath("project.FCStd")
        doc.saveAs(project)
        FreeCAD.closeDocument(doc.Name)

        rewritten = self.projectPath("legacy.FCStd")
        target = zipfile.ZipFile(rewritten, "w", zipfile.ZIP_DEFLATED)
        for item, data in ArchiveMembers.members(project):
            if item.filename == "Document.xml":
                data = data.replace(
                    b'type="App::PropertyStringIncluded"', b'type="App::PropertyString"'
                )
            target.writestr(item, data)
        target.close()

        reopened = self.openDocument(rewritten)
        self.assertEqual(reopened.Objects[0].FragmentProgram, self.LONG)


# ---------------------------------------------------------------------------
# the archive copy: restored content served without a file each (docs sec 14)
# ---------------------------------------------------------------------------


class BlobArchiveStoreCases(BlobTestCase):
    """A reopened archive serves its content out of one copy of the file, and a
    blob gets a file of its own only when something asks for its path."""

    PARAMS = "User parameter:BaseApp/Preferences/Document"

    def setUp(self):
        super().setUp()
        self.params = FreeCAD.ParamGet(self.PARAMS)
        # Stated, so these cases do not move with the default.
        self.params.SetBool("ArchiveBlobStore", True)

    def tearDown(self):
        self.params.RemBool("ArchiveBlobStore")
        super().tearDown()

    def savedProject(self, contents):
        doc = self.newDocument()
        for index, content in enumerate(contents):
            self.fileObject(doc, "File%d" % index, content)
        project = self.projectPath()
        doc.saveAs(project)
        FreeCAD.closeDocument(doc.Name)
        return project

    def testReopenWritesNoFileForTheContent(self):
        project = self.savedProject([b"one", b"two", b"three"])
        reopened = self.openDocument(project)
        self.assertEqual(self.storedBlobs(reopened), [])
        self.assertEqual(len(self.archiveCopies(reopened)), 1)

    def testAskingForAPathWritesThatFileOnly(self):
        project = self.savedProject([b"one", b"two"])
        reopened = self.openDocument(project)
        self.assertContent(reopened.getObject("File0"), b"one")
        self.assertEqual(len(self.storedBlobs(reopened)), 1)
        self.assertContent(reopened.getObject("File1"), b"two")
        self.assertEqual(len(self.storedBlobs(reopened)), 2)

    def testBinaryContentSurvivesTheCopy(self):
        payload = bytes(range(256)) * 64 + b"\n\r\n\x00"
        project = self.savedProject([b"\n leading whitespace", payload])
        reopened = self.openDocument(project)
        self.assertContent(reopened.getObject("File0"), b"\n leading whitespace")
        self.assertContent(reopened.getObject("File1"), payload)

    def testSaveOverTheOriginalKeepsTheContent(self):
        """What the copy is for: the save replaces the file the document was
        opened from while none of the content has been written out of it."""
        project = self.savedProject([b"kept", b"also kept"])
        reopened = self.openDocument(project)
        reopened.getObject("File0").Label = "touched"
        reopened.save()
        self.assertEqual(self.storedBlobs(reopened), [])
        archive = zipfile.ZipFile(project)
        saved = sorted(
            self.sha1(ArchiveMembers.read(archive, n)) for n in self.blobEntries(project)
        )
        archive.close()
        self.assertEqual(saved, sorted([self.sha1(b"kept"), self.sha1(b"also kept")]))
        FreeCAD.closeDocument(reopened.Name)
        again = self.openDocument(project)
        self.assertContent(again.getObject("File0"), b"kept")
        self.assertContent(again.getObject("File1"), b"also kept")

    def testSaveAsMovesTheCopyWithTheDirectory(self):
        """Save-as renames the transient directory, which Windows refuses
        while a file in it is open -- and reading one blob opens the copy."""
        project = self.savedProject([b"read first", b"read after the move"])
        reopened = self.openDocument(project)
        self.assertContent(reopened.getObject("File0"), b"read first")
        before = reopened.TransientDir
        reopened.saveAs(self.projectPath("second.TStd"))
        self.assertNotEqual(reopened.TransientDir, before)
        self.assertFalse(os.path.exists(before))
        self.assertEqual(len(self.archiveCopies(reopened)), 1)
        self.assertContent(reopened.getObject("File1"), b"read after the move")
        FreeCAD.closeDocument(reopened.Name)
        again = self.openDocument(self.projectPath("second.TStd"))
        self.assertContent(again.getObject("File1"), b"read after the move")

    def testClosingRemovesTheTransientDirectory(self):
        project = self.savedProject([b"one", b"two"])
        reopened = self.openDocument(project)
        # Opens the copy, and leaves File1 still served from it.
        self.assertContent(reopened.getObject("File0"), b"one")
        transient = reopened.TransientDir
        FreeCAD.closeDocument(reopened.Name)
        self.assertFalse(os.path.exists(transient))

    @unittest.skipIf(logIsOn(), "the transaction log keeps the content")
    def testLastReferrerTakesTheCopyWithIt(self):
        project = self.savedProject([b"only"])
        reopened = self.openDocument(project)
        reopened.UndoMode = 0
        self.assertEqual(len(self.archiveCopies(reopened)), 1)
        reopened.removeObject("File0")
        # The store's worker deletes a segment with nothing live in it.
        deadline = time.time() + 10
        while self.archiveCopies(reopened) and time.time() < deadline:
            time.sleep(0.05)
        self.assertEqual(self.archiveCopies(reopened), [])

    def testCopyAcrossDocumentsTakesTheContent(self):
        project = self.savedProject([b"crossing"])
        reopened = self.openDocument(project)
        target = self.newDocument("BlobTarget")
        copied = target.copyObject(reopened.getObject("File0"))
        FreeCAD.closeDocument(reopened.Name)
        self.assertContent(copied, b"crossing")

    def testSwitchedOffWritesAFileEach(self):
        self.params.SetBool("ArchiveBlobStore", False)
        project = self.savedProject([b"one", b"two"])
        reopened = self.openDocument(project)
        self.assertEqual(len(self.storedBlobs(reopened)), 2)
        self.assertEqual(self.archiveCopies(reopened), [])

    @unittest.skipUnless(HAS_PART, "Part module not available")
    def testShapeParsesOutOfTheCopy(self):
        doc = self.newDocument()
        box = doc.addObject("Part::Feature", "Box")
        box.Shape = Part.makeBox(1, 2, 3)
        project = self.projectPath()
        doc.saveAs(project)
        self.assertTrue(self.blobEntries(project), "the shape was not saved as a blob")
        FreeCAD.closeDocument(doc.Name)
        reopened = self.openDocument(project)
        self.assertAlmostEqual(reopened.getObject("Box").Shape.Volume, 6.0)
        self.assertEqual(self.storedBlobs(reopened), [])


# ---------------------------------------------------------------------------
# the pack store: segments, batches, raw members (docs sec 15.7-15.10)
# ---------------------------------------------------------------------------


class BlobPackStoreCases(BlobTestCase):
    """Content lives in a few zip segments, compressed once, and a save copies
    the members as they are."""

    PARAMS = "User parameter:BaseApp/Preferences/Document"

    def setUp(self):
        super().setUp()
        self.params = FreeCAD.ParamGet(self.PARAMS)
        self.params.SetBool("ArchiveBlobStore", True)

    def tearDown(self):
        self.params.RemBool("ArchiveBlobStore")
        self.params.RemInt("BlobSegmentSize")
        self.params.RemBool("ArchiveRandomAccess")
        super().tearDown()

    def segments(self, doc):
        blobdir = os.path.join(doc.TransientDir, BLOB_DIR)
        if not os.path.isdir(blobdir):
            return []
        return sorted(n for n in os.listdir(blobdir) if n.startswith("seg-"))

    def waitFor(self, predicate, timeout=10.0):
        deadline = time.time() + timeout
        while not predicate() and time.time() < deadline:
            time.sleep(0.05)
        return predicate()

    @staticmethod
    def payloads(count, size):
        # Incompressible, so a segment fills at the size asked for.
        return [os.urandom(size) for _ in range(count)]

    def savedProject(self, contents):
        doc = self.newDocument()
        for index, content in enumerate(contents):
            self.fileObject(doc, "File%d" % index, content)
        project = self.projectPath()
        doc.saveAs(project)
        return doc, project

    def testNewContentHasNoFileUntilAskedFor(self):
        doc = self.newDocument()
        obj = doc.addObject("App::DocumentObjectFileIncluded", "File")
        obj.File = self.sourceFile("source.src", b"kept in memory")
        self.assertEqual(self.storedBlobs(doc), [])
        self.assertContent(obj, b"kept in memory")
        self.assertEqual(len(self.storedBlobs(doc)), 1)

    def testSaveCopiesMembersCompressed(self):
        doc, project = self.savedProject([b"alpha " * 200, b"beta " * 300])
        with zipfile.ZipFile(project) as archive:
            methods = {
                archive.getinfo(n).compress_type for n in self.blobEntries(project)
            }
            contents = sorted(ArchiveMembers.read(archive, n) for n in self.blobEntries(project))
        # zstd where the build has it, else deflate: compressed either way,
        # and by the store, not again by the save.
        self.assertTrue(methods <= {ArchiveMembers.ZSTD_METHOD, zipfile.ZIP_DEFLATED}, methods)
        self.assertEqual(contents, sorted([b"alpha " * 200, b"beta " * 300]))
        # The save was a batch: the content is in a segment now.
        self.assertTrue(self.segments(doc))
        FreeCAD.closeDocument(doc.Name)
        reopened = self.openDocument(project)
        self.assertContent(reopened.getObject("File0"), b"alpha " * 200)
        self.assertContent(reopened.getObject("File1"), b"beta " * 300)

    def testSegmentsRollOverAtTheCap(self):
        self.params.SetInt("BlobSegmentSize", 16)
        contents = self.payloads(20, 3000)
        doc, project = self.savedProject(contents)
        self.assertGreaterEqual(len(self.segments(doc)), 3)
        self.assertEqual(self.storedBlobs(doc), [])
        FreeCAD.closeDocument(doc.Name)
        # Split on open into capped segments, and no file for any content.
        reopened = self.openDocument(project)
        self.assertGreaterEqual(len(self.segments(reopened)), 3)
        self.assertEqual(self.storedBlobs(reopened), [])
        for index, content in enumerate(contents):
            self.assertContent(reopened.getObject("File%d" % index), content)

    def testOneGenerationPerSegment(self):
        self.params.SetInt("BlobSegmentSize", 16)
        doc = self.newDocument()
        project = self.projectPath()
        for step in range(4):
            self.fileObject(doc, "File%d" % step, os.urandom(1000))
            if step == 0:
                doc.saveAs(project)
            else:
                doc.save()
        numbers = [n.split(".")[0] for n in self.segments(doc)]
        self.assertEqual(len(numbers), len(set(numbers)), self.segments(doc))
        self.assertFalse([n for n in self.segments(doc) if n.endswith(".tmp")])

    def testASaveRewritesNoMoreThanTheAppendCap(self):
        # docs/TransactionLogJournal.md sec 37.4 P8: adding to a segment rewrites it
        # whole, so past BlobAppendSize the batch starts a new one; what a
        # save writes is its content and at most that much of the old.
        self.params.SetInt("BlobSegmentSize", 64)
        self.params.SetInt("BlobAppendSize", 4)
        # The history out of the file: a save's own member besides the
        # content, which this measures without.
        mode = self.params.GetInt("TransactionLog", 2)
        self.params.SetInt("TransactionLog", 1)
        try:
            doc = self.newDocument()
            project = self.projectPath()
            seen = {}
            written = []
            contents = []
            for step in range(20):
                contents.append(os.urandom(1000))
                self.fileObject(doc, "File%d" % step, contents[-1])
                if step == 0:
                    doc.saveAs(project)
                else:
                    doc.save()
                blobdir = os.path.join(doc.TransientDir, BLOB_DIR)
                for name in self.segments(doc):
                    if name not in seen:
                        try:
                            seen[name] = os.path.getsize(os.path.join(blobdir, name))
                        except FileNotFoundError:
                            continue  # a later generation replaced it already
                        written.append(seen[name])
            # Each segment written holds at most the cap, one batch over it
            # and the zip's own records.
            self.assertTrue(written)
            self.assertLess(max(written), 4096 + 1000 + 2048, written)
            self.assertGreater(len(written), 3)
            for step, content in enumerate(contents):
                self.assertContent(doc.getObject("File%d" % step), content)
        finally:
            self.params.RemInt("BlobAppendSize")
            self.params.SetInt("TransactionLog", mode)

    @unittest.skipIf(logIsOn(), "the transaction log keeps the content")
    def testDeadContentIsDroppedFromTheSegments(self):
        self.params.SetInt("BlobSegmentSize", 16)
        contents = self.payloads(12, 3000)
        doc, project = self.savedProject(contents)
        doc.UndoMode = 0
        blobdir = os.path.join(doc.TransientDir, BLOB_DIR)

        def stored():
            return sum(os.path.getsize(os.path.join(blobdir, n)) for n in self.segments(doc))

        before = stored()
        for index in range(10):
            doc.removeObject("File%d" % index)
        # The last save holds what it wrote until the next one.
        doc.save()
        self.assertTrue(self.waitFor(lambda: stored() < before / 2), (before, stored()))
        self.assertContent(doc.getObject("File10"), contents[10])
        self.assertContent(doc.getObject("File11"), contents[11])

    def testForwardOnlyReadPacksToo(self):
        doc, project = self.savedProject([b"one", b"two", b"three"])
        FreeCAD.closeDocument(doc.Name)
        self.params.SetBool("ArchiveRandomAccess", False)
        reopened = self.openDocument(project)
        self.assertEqual(self.storedBlobs(reopened), [])
        self.assertTrue(self.segments(reopened))
        self.assertContent(reopened.getObject("File2"), b"three")

    @unittest.skipUnless(HAS_PART, "Part module not available")
    def testShapesArePackedAtSave(self):
        doc = self.newDocument()
        for index in range(20):
            box = doc.addObject("Part::Feature", "Box%d" % index)
            box.Shape = Part.makeBox(1 + index, 2, 3)
        project = self.projectPath()
        doc.saveAs(project)
        shapes = [n for n in self.blobEntries(project) if n.endswith(".brp")]
        self.assertEqual(len(shapes), 20)
        # A save of an imported model used to be a file per shape.
        # A stored name ends in ".brp.blob" (docs/HandsOnQueue.md entry 206)
        self.assertEqual(
            [n for n in self.storedBlobs(doc) if n.endswith((".brp", ".brp.blob"))], []
        )
        self.assertTrue(self.segments(doc))
        FreeCAD.closeDocument(doc.Name)
        reopened = self.openDocument(project)
        self.assertAlmostEqual(reopened.getObject("Box19").Shape.Volume, 20 * 6.0)


@unittest.skipUnless(HAS_PART, "Part module not available")
class BlobAppearanceImageCases(BlobTestCase):
    """The images an appearance names, those of the whole object as those of
    one face: with it when the document is opened, and in the file again when
    that is saved (register 1290)"""

    SLOTS = ("basecolor", "metallic-roughness", "normal", "emissive", "occlusion")

    def box(self, doc, name="Whole"):
        obj = doc.addObject("Part::Feature", name)
        obj.Shape = Part.makeBox(1, 1, 1)
        return obj

    def image(self, content):
        self.sources += 1
        return self.sourceFile("image%d.png" % self.sources, content)

    def put(self, obj, content, slot="basecolor", face=None):
        where = () if face is None else (face,)
        obj.ShapeAppearance.setTextureFile(*where, slot, self.image(content))

    def look(self, obj, slot="basecolor", face=0):
        """The bytes of the image, None where none is named, "lost" where the
        name has no content"""
        looks = obj.ShapeAppearance
        name = looks.getTexture(face).get(slot)
        if not name:
            return None
        path = looks.getTextureFile(name)
        if not path or not os.path.exists(path):
            return "lost"
        with open(path, "rb") as handle:
            return handle.read()

    def twice(self, doc):
        """Saved, opened, saved again with a change, and opened: each opened
        document and its file"""
        paths = [self.projectPath("%s%d.TStd" % (doc.Name, n)) for n in (1, 2)]
        for path in paths:
            doc.saveAs(path)
            FreeCAD.closeDocument(doc.Name)
            doc = self.openDocument(path)
            yield doc, path
            doc.Objects[0].Label = "changed"

    def testAnImageOfTheWholeObjectIsKept(self):
        doc = self.newDocument()
        obj = self.box(doc)
        for slot in self.SLOTS:
            self.put(obj, slot.encode(), slot)
        for n, (opened, path) in enumerate(self.twice(doc)):
            with self.subTest(opened=n + 1):
                whole = opened.getObject("Whole")
                self.assertEqual(
                    [self.look(whole, slot) for slot in self.SLOTS],
                    [slot.encode() for slot in self.SLOTS],
                )
                kept = [e for e in self.blobEntries(path) if ".ElementAppearance." in e]
                self.assertEqual(len(kept), len(self.SLOTS), kept)

    def testAStandardFileIsSaidToKeepNoImage(self):
        """The standard format has no place for one: said as the file is
        written, with the name that keeps it (register 1220). The document
        that is open still has it"""
        doc = self.newDocument()
        obj = self.box(doc)
        self.put(obj, b"not in the file")
        heard = []

        def listen(notifier, message, level):
            if "standard format" in message:
                heard.append(message)

        FreeCAD.Console.AttachObserver(listen)
        self.addCleanup(FreeCAD.Console.DetachObserver, listen)
        path = self.projectPath("standard.FCStd")
        doc.saveAs(path)
        self.assertEqual(len(heard), 1, heard)
        self.assertIn("texture images", heard[0])
        self.assertIn("standard.TStd", heard[0])
        self.assertEqual(self.look(obj), b"not in the file")
        FreeCAD.closeDocument(doc.Name)
        opened = self.openDocument(path).getObject("Whole")
        self.assertIn(self.look(opened), (None, "lost"))

    def testFacesOfTheirOwnBesideTheWholeObjectsImage(self):
        doc = self.newDocument()
        obj = self.box(doc)
        obj.ShapeAppearance = [
            FreeCAD.Material(DiffuseColor=(1.0, 0.0, 0.0) if n == 1 else (0.5, 0.5, 0.5))
            for n in range(6)
        ]
        self.put(obj, b"whole")
        self.put(obj, b"one face", face=2)
        expected = [b"whole", b"whole", b"one face", b"whole", b"whole", b"whole"]
        self.assertEqual([self.look(obj, face=n) for n in range(6)], expected)
        for n, (opened, _) in enumerate(self.twice(doc)):
            with self.subTest(opened=n + 1):
                whole = opened.getObject("Whole")
                self.assertEqual([self.look(whole, face=n) for n in range(6)], expected)

    def testTwoObjectsShareOneImage(self):
        doc = self.newDocument()
        for name in ("One", "Two"):
            self.put(self.box(doc, name), b"shared")
        for n, (opened, path) in enumerate(self.twice(doc)):
            with self.subTest(opened=n + 1):
                self.assertEqual(
                    [self.look(opened.getObject(name)) for name in ("One", "Two")],
                    [b"shared", b"shared"],
                )
                kept = [e for e in self.blobEntries(path) if ".ElementAppearance." in e]
                self.assertEqual(len(kept), 1, kept)

    def testTheFilesOfAMaterialXLookAreKept(self):
        """Its manifest, and the files that names: asked for in a way of their
        own, which the images are not to disturb"""
        doc = self.newDocument()
        obj = self.box(doc)
        self.put(obj, b"an image beside it")
        files = {"look.mtlx": b"<materialx/>", "map.png": b"a map"}
        looks = obj.ShapeAppearance
        names = {n: looks.insertTextureFile(self.image(c)) for n, c in files.items()}
        lines = ["FreeCAD MaterialX 1", "document look.mtlx"]
        lines += ["file %s %s" % (h, n) for n, h in names.items()]
        manifest = ("\n".join(lines) + "\n").encode()
        name = looks.insertTextureFile(self.image(manifest))
        look = looks[0]
        look.MaterialX = name
        obj.ShapeAppearance = look
        for n, (opened, _) in enumerate(self.twice(doc)):
            with self.subTest(opened=n + 1):
                whole = opened.getObject("Whole")
                self.assertEqual(whole.ShapeAppearance[0].MaterialX, name)
                for key, content in list(files.items()) + [(None, manifest)]:
                    path = whole.ShapeAppearance.getTextureFile(names.get(key, name))
                    self.assertTrue(path and os.path.exists(path), key or "the manifest")
                    with open(path, "rb") as handle:
                        self.assertEqual(handle.read(), content)
                self.assertEqual(self.look(whole), b"an image beside it")

    def without(self, path, word, damaged):
        """The file with the first image of that name taken out, or damaged"""
        members = ArchiveMembers.members(path)
        entry = [info.filename for info, _ in members if word in info.filename][0]
        out = self.projectPath("without.TStd")
        with zipfile.ZipFile(out, "w") as archive:
            for info, data in members:
                if info.filename != entry:
                    archive.writestr(info, data)
                elif damaged:
                    info.compress_type = zipfile.ZIP_STORED
                    archive.writestr(info, b"?" * len(data))
        return out

    def contentOf(self, path, word):
        return [d for info, d in ArchiveMembers.members(path) if word in info.filename]

    def testALookWithoutItsImageIsALookStill(self):
        """An image that is missing, or damaged, costs the image alone: the
        colours, the transparency and the other images are what they were, and
        a save writes them so (register 1341)"""
        blue, red = (0.0, 0.0, 1.0), (1.0, 0.0, 0.0)

        def told(obj, faces):
            looks = obj.ShapeAppearance
            return [
                (
                    tuple(round(c, 2) for c in looks.getDiffuseColor(n)[:3]),
                    round(looks.getTransparency(n), 2),
                    self.look(obj, "normal", n),
                    self.look(obj, "basecolor", n),
                )
                for n in range(faces)
            ]

        for faces in (1, 6):
            for damaged in (False, True):
                with self.subTest(faces=faces, damaged=damaged):
                    doc = self.newDocument()
                    obj = self.box(doc)
                    if faces > 1:
                        obj.ShapeAppearance = [
                            FreeCAD.Material(DiffuseColor=red if n == 1 else blue)
                            for n in range(faces)
                        ]
                    else:
                        obj.ShapeAppearance.setDiffuseColor(0, blue)
                        obj.ShapeAppearance.setTransparency(0, 0.5)
                    self.put(obj, b"the first image")
                    self.put(obj, b"another image", "normal")
                    had = told(obj, faces)
                    self.assertEqual(had[0][2:], (b"another image", b"the first image"))
                    path = self.projectPath("look%d%d.TStd" % (faces, damaged))
                    doc.saveAs(path)
                    FreeCAD.closeDocument(doc.Name)
                    path = self.without(path, ".basecolor", damaged)
                    # What there is of a damaged one stays as it is, for a repair
                    bytes_left = self.contentOf(path, ".basecolor")
                    self.assertEqual(bytes_left, [b"?" * len(b"the first image")] * damaged)
                    for n in range(3):
                        doc = self.openDocument(path)
                        self.assertEqual(
                            told(doc.getObject("Whole"), faces),
                            [look[:3] + ("lost",) for look in had],
                            n,
                        )
                        path = self.projectPath("again%d%d%d.TStd" % (faces, damaged, n))
                        doc.saveAs(path)
                        FreeCAD.closeDocument(doc.Name)
                        self.assertEqual(self.contentOf(path, ".basecolor"), bytes_left, n)
                    # The image put back into the last of them: it is named still
                    with zipfile.ZipFile(path, "a") as archive:
                        archive.writestr(BLOB_DIR + "/put-back.png", b"the first image")
                    whole = self.openDocument(path).getObject("Whole")
                    self.assertEqual(told(whole, faces), had)
                    FreeCAD.closeDocument(whole.Document.Name)

    def testALookWithoutItsMaterialXFileIsALookStill(self):
        doc = self.newDocument()
        obj = self.box(doc)
        obj.ShapeAppearance.setDiffuseColor(0, (0.0, 0.0, 1.0))
        looks = obj.ShapeAppearance
        manifest = b"FreeCAD MaterialX 1\ndocument look.mtlx\n"
        name = looks.insertTextureFile(self.image(manifest))
        look = looks[0]
        look.MaterialX = name
        obj.ShapeAppearance = look
        path = self.projectPath("materialx.TStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        members = ArchiveMembers.members(path)
        entry = [info.filename for info, data in members if data == manifest][0]
        path = self.without(path, entry, False)
        for n in range(2):
            whole = self.openDocument(path).getObject("Whole")
            self.assertEqual(
                tuple(round(c, 2) for c in whole.ShapeAppearance.getDiffuseColor(0)[:3]),
                (0.0, 0.0, 1.0),
            )
            self.assertEqual(whole.ShapeAppearance[0].MaterialX, name)
            path = self.projectPath("materialx%d.TStd" % n)
            whole.Document.saveAs(path)
            FreeCAD.closeDocument(whole.Document.Name)

    def testUndoToAnImageFromTheFile(self):
        doc = self.newDocument()
        self.put(self.box(doc), b"undone to")
        path = self.projectPath()
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        doc = self.openDocument(path)
        doc.UndoMode = 1
        obj = doc.getObject("Whole")
        doc.openTransaction("no image")
        obj.ShapeAppearance.clearTexture()
        doc.commitTransaction()
        self.assertIsNone(self.look(obj))
        doc.undo()
        self.assertEqual(self.look(obj), b"undone to")
        again = self.projectPath("again.TStd")
        doc.saveAs(again)
        FreeCAD.closeDocument(doc.Name)
        self.assertEqual(self.look(self.openDocument(again).getObject("Whole")), b"undone to")

    def testACopyInAnotherDocumentHasTheImage(self):
        doc = self.newDocument()
        self.put(self.box(doc), b"copied")
        path = self.projectPath()
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        doc = self.openDocument(path)
        other = self.newDocument("Other")
        copy = other.copyObject(doc.getObject("Whole"))
        FreeCAD.closeDocument(doc.Name)
        self.assertEqual(self.look(copy), b"copied")
        for n, (opened, _) in enumerate(self.twice(other)):
            with self.subTest(opened=n + 1):
                self.assertEqual(self.look(opened.Objects[0]), b"copied")

    def testASaveSaysWhichObjectNamesAnImageThatIsNotThere(self):
        """The file was damaged, or written before the mend: said once for
        each object, of those that name one"""
        doc = self.newDocument()
        for name in ("Lost", "Plain"):
            self.box(doc, name).Label = name + " box"
        self.put(doc.getObject("Lost"), b"gone")
        path = self.projectPath()
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        members = ArchiveMembers.members(path)
        with zipfile.ZipFile(path, "w") as archive:
            for info, data in members:
                if ".basecolor" not in info.filename:
                    archive.writestr(info, data)
        heard = []

        def listen(notifier, message, level):
            if "is not in what is saved" in message:
                heard.append(message)

        FreeCAD.Console.AttachObserver(listen)
        self.addCleanup(FreeCAD.Console.DetachObserver, listen)
        doc = self.openDocument(path)
        self.assertEqual(self.look(doc.getObject("Lost")), "lost")
        for name in ("first.TStd", "second.TStd"):
            doc.saveAs(self.projectPath(name))
        self.assertEqual(len(heard), 1, heard)
        self.assertIn("Lost box", heard[0])
        self.put(doc.getObject("Lost"), b"put on again")
        doc.saveAs(self.projectPath("third.TStd"))
        self.assertEqual(len(heard), 1, heard)
