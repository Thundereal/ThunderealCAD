# -*- coding: utf-8 -*-
# ***************************************************************************
# *   Copyright (c) 2022 Zheng Lei (realthunder) <realthunder.dev@gmail.com>*
# *                                                                         *
# *   This program is free software; you can redistribute it and/or modify  *
# *   it under the terms of the GNU Lesser General Public License (LGPL)    *
# *   as published by the Free Software Foundation; either version 2 of     *
# *   the License, or (at your option) any later version.                   *
# *   for detail see the LICENCE text file.                                 *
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
# *                                                                         *
# ***************************************************************************
'''Auto code generator for parameters in Preferences/Document
'''
import sys
from os import sys, path

# import Tools/params_utils.py
sys.path.append(path.join(path.dirname(path.dirname(path.abspath(__file__))), 'Tools'))
import params_utils

from params_utils import ParamBool, ParamInt, ParamString, ParamUInt, ParamFloat

NameSpace = 'App'
ClassName = 'DocumentParams'
ParamPath = 'User parameter:BaseApp/Preferences/Document'
ClassDoc = 'Convenient class to obtain App::Document related parameters'
Signal = True

Params = [
    ParamString('prefAuthor', "",
        title = 'Author name',
        doc = "Author name given to new documents as their creator. Also written as\n"
              "the last modifier on save when that option is on. Leave empty to stay\n"
              "anonymous."),
    ParamBool('prefSetAuthorOnSave', False,
        title = 'Set author on save',
        doc = "Write the author name from the preferences into a document's 'Last\n"
              "modified by' field each time it is saved."),
    ParamString('prefCompany', "",
        title = 'Company',
        doc = "Company name given to new documents."),
    ParamInt('prefLicenseType', 0,
        title = 'Default license',
        doc = "License given to new documents, as a position in the license list.\n"
              "0 is All rights reserved, 1 to 12 the Creative Commons licenses,\n"
              "13 Public Domain, 14 FreeArt, 15 to 17 the CERN hardware licences;\n"
              "18 (Other) leaves the license empty."),
    ParamString('prefLicenseUrl', "",
        title = 'License URL',
        doc = "Address of the license text given to new documents. Empty uses the\n"
              "address that belongs to the license chosen from the list."),
    ParamInt('CompressionLevel', 7,
        doc = "How hard a document file is compressed when saved, from 0 (none,\n"
              "fastest) to 9 (smallest, slowest). Has no effect on a document saved\n"
              "as a directory."),
    ParamBool('CheckExtension', True,
        doc = "Add .TStd (.FCStd for the standard format) to the file name when a\n"
              "document is saved under a name without either extension, so that a\n"
              "save cannot overwrite an unrelated file by accident."),
    ParamInt('ForceXML', 3,
        title = 'Force XML',
        doc = "How much object data new documents keep inside the XML when saved\n"
              "as a directory. 0 none, 1 lists, 2 also meshes, points and text\n"
              "shapes, 3 also binary shapes, 4 and up also included files."),
    ParamInt('BlobCompression', 0,
        title = 'Content compression',
        doc = "How new documents compress the content their file carries --\n"
              "shapes, included files, the history: 0 zstd, 1 deflate. Any zip\n"
              "tool extracts deflate, and the extracted folder opens as the\n"
              "document; zstd reads back about twice as fast. Has no effect on a\n"
              "document saved as a directory."),
    ParamBool('FolderSaveSync', True,
        title = 'Sync a directory save to disk',
        doc = "Flush the files a save of a document kept as a directory changed to\n"
              "the disk before the save counts as done, so that a power loss leaves\n"
              "the previous save or this one, whole. Costs a disk flush per changed\n"
              "file; turn it off on a slow network drive."),
    ParamBool('SplitXML', True,
        title = 'Split XML',
        doc = "Give each object an XML file of its own in new documents saved as a\n"
              "directory, instead of one file for the whole document. Has no effect\n"
              "on a document saved as a single file."),
    ParamBool('PreferBinary', False,
        doc = "Save the object data of new documents in binary instead of text\n"
              "form. Files get smaller but compare poorly under version control.\n"
              "Each document carries its own copy of this choice."),
    # The long form, kept here; the documentation shown is the short one below.
    # Largest list property, in bytes of values, still written inline
    # in the XML instead of taking an archive entry of its own. An
    # entry costs around 190 bytes of zip headers before any content,
    # and one more thing for the reader to open, which a one-element
    # colour list has no way of paying back. Written in the same form
    # the reader has always used for lists that cannot be streamed, so
    # the file stays readable by FreeCAD versions without this option.
    # Set to 0 to give every list an entry, as before.
    ParamInt('InlineListSize', 64,
        title="Largest list saved inline (bytes)",
        doc="Lists up to this size, in bytes, are saved inside the document's main XML instead "
            "of as a file of their own in the .FCStd archive. Small lists make a smaller file "
            "inline. 0 saves every list as a file of its own."),
    ParamBool('ArchiveRandomAccess', True,
        title="Open files by their table of contents",
        doc="For diagnosis: open a document file through the archive's table of contents, "
            "reading each part only when it is needed. Leave it on. Off, the whole file is read "
            "from front to back in one pass."),
    # The long form, kept here; the documentation shown is the short one below.
    # Keep a document's included files in a pack store: a few zip
    # segment files in the transient directory instead of a file per
    # blob (docs/FileBlobsManager.md sec 15.7-15.10). An opened archive
    # is split into segments, new content is compressed once and
    # batched into them, and a save copies the members as they are. A
    # blob gets a file of its own only when something asks for a path.
    # Turn off for a file per blob, which on a monitored filesystem
    # costs a file create per blob.
    ParamBool('ArchiveBlobStore', True,
        doc='Keep a document\'s included files in a pack store: a few zip\n'
            'segment files in the transient directory instead of a file per\n'
            'blob. A blob gets a file of its own only when something asks for\n'
            'a path. Turn off for a file per blob.'),
    ParamInt('BlobSegmentSize', 64 * 1024,
        doc='Cap of one pack store segment, in KB. A segment is rewritten\n'
            'whole when content is added to it or dropped from it, so this\n'
            'bounds the cost of every such rewrite. Content over a quarter of\n'
            'it is kept as a file of its own.'),
    ParamInt('BlobAppendSize', 1024,
        title="Pack file growth limit (KB)",
        doc="Size, in KB, a pack file of the document's included files may reach while new "
            "content is added to it. Adding rewrites the pack file whole, so this bounds what "
            "each change writes; past it a new one is started, and small ones are merged in the "
            "background. Below 4 counts as 4; at most the 'Blob Segment Size' setting."),
    # The long form, kept here; the documentation shown is the short one below.
    # Park shape archive entries during restore and read each one on
    # first real use instead of before the document opens, so the
    # window is up while shapes stream in with the progressive visual
    # fill. Requires ArchiveRandomAccess. An entry not yet served is
    # read when anything asks for the shape -- visual build, script,
    # save -- so the value is never observably missing; the trade is
    # that the document must not be rewritten externally while loads
    # are pending. Off by default until gated on the large references.
    ParamBool('DeferShapeLoad', True,
        doc="When opening a document, read each shape on first use instead of\n"
            "before the window comes up. Requires ArchiveRandomAccess. The file\n"
            "must not be rewritten by another program while shapes are still to be\n"
            "read. Off by default."),
    # The long form, kept here; the documentation shown is the short one below.
    # Write every material card into the document, including the
    # stock ones.
    #
    # A stock card used to be left out: the hash says which card it
    # was, and any installation holding the same library can produce
    # the content again. That holds only while the library does not
    # move. It moved -- retuning the default appearance changed the
    # Default card, and every document written before it then named a
    # hash no installed card answers to, losing the material outright
    # rather than degrading to the uuid. A shipped library is not a
    # fixed point, so a document cannot be built on the assumption
    # that it is.
    #
    # Carrying the content costs almost nothing now that identical
    # cards are stored once per document: a model whose objects all
    # share one card writes that card once, whatever the object
    # count. Turn off to write only the hash of a stock card, which
    # is smaller by that one card and readable only by an
    # installation whose library still matches.
    ParamBool('SaveMaterialCards', True,
        doc="Write every material card used into the document, including the\n"
            "stock ones, so the document does not depend on the installed material\n"
            "library. Off writes only a reference to a stock card, which is lost\n"
            "if the library changes."),
    # The long form, kept here; the documentation shown is the short one below.
    # Store each 2D curve of a shape once, and leave out the ones
    # reading the file back computes again anyway.
    #
    # Two things, because they are the same bargain. A pcurve computed
    # twice used to be written twice, which on a real project is the
    # largest single duplication inside a shape file; and a pcurve on a
    # planar face need not be stored at all, since the kernel projects
    # the 3D curve onto the plane when it finds none. Neither changes
    # the geometry that comes back: a merged pcurve is the identical
    # curve, and a dropped one is checked against the projection that
    # will replace it before it is dropped.
    #
    # Applies to shapes written as ASCII BRep. Turn off to write what
    # the kernel holds, entry for entry.
    ParamBool('DedupShapePCurves', True,
        doc="Write each 2D curve of a shape once, and leave out those on planar\n"
            "faces, which are computed again on reading. The geometry read back is\n"
            "the same. Applies to shapes written as ASCII BRep."),
    # The long form, kept here; the documentation shown is the short one below.
    # Write a shape's file from the shape alone, not from what was
    # done with it.
    #
    # An edge keeps a 2D curve for every face built on it, including
    # faces of other objects: extruding a sketch's face gives the
    # sketch's own edges a curve on each side face, and those were saved
    # with the sketch. Some flags record what was last done to a shape
    # rather than what it is. With this on, curves on surfaces that no
    # face of the saved shape carries are left out and those flags are
    # written as constants, so an unchanged shape saves to the same bytes
    # (docs/TransactionLogJournal.md sec 23.12). Nothing the shape needs is
    # lost. Needs the realthunder OCCT fork; ignored without it.
    ParamBool('StableShapeBytes', True,
        doc='Write a shape\'s file from the shape alone, not from what was\n'
            'done with it: 2D curves on surfaces no face of the saved shape\n'
            'carries are left out, so an unchanged shape saves to the same\n'
            'bytes. Nothing the shape needs is lost. Needs the realthunder OCCT\n'
            'fork; ignored without it.'),
    # The long form, kept here; the documentation shown is the short one below.
    # Store one file for parts that are the same shape in different
    # places, and record each copy's relative placement instead of writing
    # the geometry again.
    #
    # Content addressing already shares parts whose bytes match, which
    # an exporter that bakes each placement into the coordinates
    # defeats: the same part at twenty positions is twenty distinct
    # contents. Two instances are only merged once the rigid motion
    # between them has been recovered and checked sub-shape by
    # sub-shape, so a mirrored instance or a near-miss is written out
    # in full rather than merged.
    ParamBool('DedupCongruentShapes', True,
        title="Dedup Congruent Shapes",
        doc="Store one shape file for parts that are the same shape in different "
            "places, with each copy's relative placement. Parts are merged only "
            "after that placement has been checked sub-shape by sub-shape."),
    # The long form, kept here; the documentation shown is the short one below.
    # Let a shape file name the surfaces and curves another shape file
    # already holds instead of writing its own copy of them.
    #
    # Each shape file carries its own table of surfaces, 3D curves and
    # 2D curves, so a face two parts have in common is written once per
    # part. On a real project those tables are most of the bytes and
    # about half of what they hold repeats between files. An entry may
    # instead name a file and a position in its table, and the reader
    # then puts the entry it parsed there into this file.
    #
    # Off by default: it makes a shape file depend on another one for
    # its geometry, not only for whole sub-shapes, so a file that goes
    # missing costs more than it did. Applies to shapes written as
    # ASCII BRep inside a document; an exported file names nothing.
    ParamBool('DedupCrossFileGeometry', False,
        doc="Let a shape file refer to surfaces and curves another shape file of\n"
            "the same document already holds instead of writing them again.\n"
            "Smaller files, but a shape file then depends on another for its\n"
            "geometry. Off by default."),
    ParamBool('AutoRemoveFile', True,
        doc = "Delete the files a document no longer uses from its directory when\n"
              "it is saved as a directory. Turn off to leave the files of removed\n"
              "objects in place."),
    ParamBool('AutoNameDynamicProperty', False,
        doc = "Rename a property added to an object when its name is empty, not a\n"
              "valid name or already taken, instead of refusing to add it. A\n"
              "warning reports the name chosen."),
    ParamBool('BackupPolicy', True,
        title = 'Backup Policy',
        doc = "Save a document to a temporary file first and move it over the old "
              "file only once the write succeeded, keeping backups as configured. "
              "Turn off to keep no backup, whatever the backup settings say."),
    ParamBool('CreateBackupFiles', True,
        doc = "Keep the previous version of a document file as a backup each time\n"
              "it is saved. When off the old file is deleted once the new one is\n"
              "written."),
    ParamBool('UseFCBakExtension', True,
        doc = "Name a backup after the document, with the date of the replaced\n"
              "file and the extension .TBak (.FCBak for a .FCStd file). When off a\n"
              "backup is the document file name followed by a number, as in\n"
              "Part.TStd1."),
    ParamString('SaveBackupDateFormat', "%Y%m%d-%H%M%S",
        doc = "Date format used in the names of .TBak and .FCBak backup files, in strftime\n"
              "notation. A dot in the format is written as a dash."),
    ParamInt('CountBackupFiles', 1,
        doc = "How many backup files are kept for one document. The oldest are\n"
              "deleted when a save would exceed the number. 0 keeps none."),
    ParamBool('OptimizeRecompute', True,
        doc = "Recompute an object only when one of its properties really changed.\n"
              "Writing a property the value it already has then leaves the object\n"
              "untouched. Turn off to recompute on every write."),
    ParamBool('CanAbortRecompute', True,
        doc = "Allow stopping a recompute: Edit > Stop, its key (Ctrl+Shift+R by "
              "default), or the stop button beside the progress bar. What the stop "
              "leaves is marked for the next recompute. Off, a recompute always runs "
              "to its end. Costs a little recompute time. Holding the Stop key also "
              "frees a progress display that is stuck."),
    ParamBool('UseHasher', True,
        doc = "Store the generated element names of new documents as short\n"
              "references into a string table of the document instead of in full.\n"
              "Each document carries its own copy of this choice."),
    ParamBool('ViewObjectTransaction', False,
        doc = "Let a change to a view property alone, such as colour or visibility,\n"
              "create an undo step whatever command made it. When off only the\n"
              "commands that ask for it do."),
    ParamBool('WarnRecomputeOnRestore', True,
        doc = "Ask to recompute after opening a document that needs it to be\n"
              "brought up to date with this version. When off the document opens\n"
              "without the question and is left as it is."),
    ParamBool('NoPartialLoading', False,
        doc = "Load every externally linked document in full. When off a document\n"
              "opened only because another links to it loads just the linked\n"
              "objects and what they depend on, and cannot be edited until\n"
              "reloaded."),
    ParamBool('SaveThumbnail', True,
        doc = "Save a preview picture of the 3D view into new documents each time\n"
              "they are saved. Each document carries its own copy of this choice."),
    ParamBool('ThumbnailNoBackground', False,
        doc = "Leave the view background out of the thumbnail saved with a\n"
              "document, so the picture has a transparent background."),
    ParamBool('AddThumbnailLogo', True,
        doc = "Put the application icon in the bottom right corner of the thumbnail\n"
              "saved with a document."),
    ParamInt('ThumbnailSampleSize', 0,
        doc = "Number of antialiasing samples used to render the thumbnail saved\n"
              "with a document. 0 renders without antialiasing."),
    ParamInt('ThumbnailSize', 256,
        doc = "Width and height, in pixels, of the thumbnail saved with a document.\n"
              "Values outside 64 to 1024 are brought into that range."),
    ParamBool('DuplicateLabels', False,
        doc = "Allow several objects of one document to carry the same label. When\n"
              "off a label already in use gets a number added to make it unique."),
    ParamBool('UndoGroupByInput', True,
        title="Testing: close the undo step after each input",
        doc = "For testing: closes the undo step a click or key press opened once its work is "
              "done. Leave it on. A step is kept open while a command, a task panel or an edit "
              "is active or a mouse button is held. Off, the step stays open until the next one "
              "starts, so later changes can end up in it."),
    ParamBool('TransactionOnRecompute', False,
        doc = "Record a recompute started with the Refresh command as an undo step.\n"
              "When off, refreshing leaves the undo and redo history alone."),
    ParamBool('UndoImplicitLogOff', True,
        title="Testing: undo stray changes with the log off",
        doc = "For testing: keeps changes made outside an undo step undoable when the 'Where the "
              "change history is kept' setting is 0. Leave it on. Such a change is then taken "
              "back together with the undo step before it. Off, it is not recorded and cannot be "
              "undone."),
    ParamBool('RecomputeOnUndo', False,
        title="Recompute after undo and redo",
        doc = "Recompute the document after an undo or redo that leaves objects needing a "
              "recompute, such as a TechDraw view whose projection an undo cannot restore. Off, "
              "they stay marked until the next recompute."),
    ParamInt('TransactionLog', 2,
        title="Where the change history is kept",
        doc="Where the history of changes is kept. 2 (default): each save writes it into the "
            "file. 1: it is kept only while the document is open, in its temporary folder. 0 is "
            "for testing only and switches the transaction log off; leave it at 1 or 2."),
    ParamBool('TransactionLogIdentity', False,
        title="Record user and computer name in history",
        doc="Record your user and computer name in the change history of the transaction log. "
            "Has no effect in this version. Off by default, for privacy."),
    ParamInt('TransactionLogDerived', 1,
        title="Keep recomputed values in history",
        doc="What the transaction log keeps of values an object's recompute writes, such as its "
            "shape. 0: only that they changed, no value. 1 (default): a copy that may be dropped "
            "past the 'History cache size' setting. 2: a copy that is always kept."),
    ParamInt('TransactionLogSnapshotTransactions', 200,
        title="Undo steps between unnamed versions",
        doc="Take an unnamed version of the document every this many undo steps since the last "
            "version; 0 for none. Unnamed versions are also taken at each auto-recovery save "
            "(the 'Save auto-recovery information' and 'Auto-recovery interval' settings); "
            "together they bound how much a crash recovery replays."),
    ParamInt('TransactionLogKeepVersions', 5,
        title="Unnamed versions kept",
        doc="How many unnamed versions the transaction log keeps. When a new one is taken, the "
            "oldest unnamed ones over this count are dropped; named versions and the newest "
            "version of each branch are never dropped. The versions of copies saved with Save a "
            "Copy are counted apart, up to the same number. 0 keeps all. In a saved file at least "
            "one is kept per branch."),
    ParamInt('TransactionLogCacheSize', 256,
        title="History cache size (MB)",
        doc="Size limit, in MB, of the recomputed shapes the change history keeps only for undo. "
            "Past it, the oldest, largest and quickest to recompute are dropped until three "
            "quarters of the limit is left; an undo back to a dropped one recomputes it. The "
            "newest value of each property and what a version needs always stay. 0 sets no "
            "limit."),
    ParamInt('TransactionLogCacheValues', 10000,
        doc='The same budget as TransactionLogCacheSize, in values. 0 sets none.'),
    ParamBool('TransactionLogPullOnSave', True,
        title="Merge saves made elsewhere before saving",
        doc="Before a save, bring in and merge what another copy of the program saved into the "
            "same file since it was opened here; a conflict stops the save at the merge. Off, "
            "the save writes over those changes. Either way, two saves never write the file at "
            "once."),
    ParamInt('FileOpenerExpiryDays', 30,
        title="Forget other computers' open files after (days)",
        doc="Days after which the program on another computer that had a file open, but has not "
            "opened or saved it since, is taken as gone. Until then the file counts as open "
            "there, as noted in the .~<name>.open file beside it. 0 never forgets one."),
    ParamInt('TransactionLogCoalesceSeconds', 3,
        title="Merge quick repeated edits (s)",
        doc="Quick repeated edits of one property become one undo step. An edit by hand of the "
            "same single property as the step before it, under the same step name and within "
            "this many seconds of it, is merged into that step and its row of the transaction "
            "log, as a spin box makes them. 0 never merges."),
    ParamInt('TransactionLogKeepNamed', 10,
        title="Named versions saved in a file",
        doc="How many named versions a saved file carries in its history, newest first; older "
            "history is left out of the file. A version a branch was made from and a pinned "
            "version are always kept. 0 carries every named version; below 0 carries the whole "
            "history. A file can carry its own count, set from a script."),
    ParamInt('TransactionLogCompactSize', 256,
        title="Clean up unused history names at (KB)",
        doc="Size, in KB, of unused names the change history may hold before it cleans them up "
            "on its own. Checked after a trim, a branch deletion or a squash. 0 never cleans up "
            "on its own."),
    ParamInt('ClosePinnedVersion', 0,
        title="Close a version no link pins",
        doc="What happens to a document showing a pinned version of a file when the last link "
            "pinned to that version goes. 0: ask. 1: close it. 2: keep it open. Without the GUI, "
            "0 keeps it open."),
    ParamInt('TransactionLogDeltaHops', 8,
        doc='How long a reverse-delta chain the transaction log allows (sec\n'
            '23.2): an entity superseded by a newer one is re-encoded as a\n'
            'patch against it unless the chain below it would then be this\n'
            'many hops from a full entity. 0 stores everything full.'),
    ParamInt('TransactionLogDeltaRatio', 50,
        title="Largest stored difference (percent)",
        doc="Percent of a value's full compressed size up to which the transaction log stores an "
            "older value as its difference from the newer one. A larger difference keeps the "
            "older value in full."),
    ParamBool('TransactionLogVerify', False,
        title="Diagnostic: check history versions against a save",
        doc="For diagnosing the document history: checks each version it records against a fresh "
            "save. Leave it off. On, recording a version takes longer, and a property that "
            "changed without the history noticing is reported as an error in the report view. "
            "Always on in a debug build."),
    ParamInt('MergeConflictSide', 0,
        title="Starting side for merge conflicts",
        doc="The side each conflict starts on when a merge, or applying rows, is previewed. 0 "
            "(default): ours. 1: theirs. 2: none, so a side must be picked for each conflict "
            "before anything is merged. The side shown is what is merged unless another is "
            "picked."),
    ParamBool('RelativeStringID', True,
        doc = "Write the ids in a document's string table as differences from the\n"
              "id before, which makes the saved file smaller. Turn off to write\n"
              "every id in full."),
    ParamBool('HashIndexedName', True,
        doc='Encode a mapped name\'s trailing index apart from its text, as upstream\n'
            'FreeCAD does. Sets the mode of new documents only: a document keeps the\n'
            'mode it was saved in, and one saved before the mode was stored gets the\n'
            'one its string table was written in.'),
    ParamBool('EnableMaterialEdit', True,
        doc = "Show appearance properties in the property view with an editor for\n"
              "their colours, shininess and transparency. When off they are not\n"
              "listed. Applies to objects created or loaded afterwards."),
    ParamBool('MCPServerAutoStart', False,
        doc='Start the MCP debug console server (freecad.mcp_console) when the\n'
            'application starts. Toggled by the Tools -> MCP Server menu action.'),
    ParamInt('MCPServerPort', 8765,
        doc='Port the MCP debug console server listens on. If it is already in\n'
            'use the server takes the next free port after it, so the port it\n'
            'ends up on is reported in the console and in the Tools -> MCP\n'
            'Server tooltip.'),
    ParamBool('AutoSaveEnabled', True,
        title = 'Save auto-recovery information',
        doc = "Save auto-recovery information of the open documents at regular\n"
              "intervals. Takes effect at once."),
    ParamInt('AutoSaveTimeout', 15,
        title = 'Auto-recovery interval',
        doc = "Minutes between two saves of auto-recovery information. 1 to 60.\n"
              "Takes effect at once."),
    ParamBool('AutoSaveCompressed', True,
        title = 'Compress auto-recovery files',
        doc = "Write auto-recovery information as one compressed file per\n"
              "document instead of separate uncompressed files. Takes effect at\n"
              "the next save of it."),
    ParamBool('SaveBinaryBrep', True,
        title = 'Binary shapes in auto-recovery files',
        doc = "Write shapes in binary BREP format into a compressed\n"
              "auto-recovery file. Read at each save of it."),
    ParamBool('RecoveryEnabled', True,
        title = 'Run file recovery at startup',
        doc = "Look at startup for documents a crashed session left behind and\n"
              "offer to recover them."),
    ParamBool('CreateNewDoc', False,
        title = 'Create new document at startup',
        doc = "Create an empty document when the program starts with none\n"
              "open."),
    ParamBool('UsingUndo', True,
        title = 'Allow undo and redo',
        doc = "Record undo and redo steps for documents. Applies to documents\n"
              "created or opened afterwards."),
    ParamInt('MaxUndoSize', 20,
        title = 'Maximum undo steps',
        doc = "Largest number of undo steps kept for a document. Applies to\n"
              "documents created or opened afterwards."),
    ParamBool('ChangeViewProviderTouchDocument', True,
        title = 'View changes modify the document',
        doc = "Mark a document as modified when a view property of one of its\n"
              "objects changes. Applies to documents created or opened\n"
              "afterwards."),
    ParamInt('JsonIndent', 2,
        title = 'JSON indentation',
        doc = "Indentation of the JSON text the properties of Python objects are\n"
              "saved as."),
    ParamBool('PreferCompactFormat', True,
        title = 'Last format chosen for a new file',
        doc = "The compact format was chosen the last time a file was saved under\n"
              "a new name, and is what the next such save starts on. Stored by\n"
              "the Save As dialog."),
    ParamBool('WarnCompactFormat', True,
        title = 'Warn about the compact format',
        doc = "The warning shown when a save comes out in the compact format is\n"
              "still to be shown. The program switches it off when the warning\n"
              "is dismissed for good."),
]

def declare():
    params_utils.declare_begin(sys.modules[__name__])
    params_utils.declare_end(sys.modules[__name__])

def define():
    params_utils.define(sys.modules[__name__])
