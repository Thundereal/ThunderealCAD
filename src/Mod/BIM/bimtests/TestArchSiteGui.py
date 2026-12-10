# SPDX-License-Identifier: LGPL-2.1-or-later
#
# ***************************************************************************
# *                                                                         *
# *   Copyright (c) 2025 Furgo                                              *
# *                                                                         *
# *   This file is part of FreeCAD.                                         *
# *                                                                         *
# *   FreeCAD is free software: you can redistribute it and/or modify it    *
# *   under the terms of the GNU Lesser General Public License as           *
# *   published by the Free Software Foundation, either version 2.1 of the  *
# *   License, or (at your option) any later version.                       *
# *                                                                         *
# *   FreeCAD is distributed in the hope that it will be useful, but        *
# *   WITHOUT ANY WARRANTY; without even the implied warranty of            *
# *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU      *
# *   Lesser General Public License for more details.                       *
# *                                                                         *
# *   You should have received a copy of the GNU Lesser General Public      *
# *   License along with FreeCAD. If not, see                               *
# *   <https://www.gnu.org/licenses/>.                                      *
# *                                                                         *
# ***************************************************************************

import os
import tempfile
import unittest
import FreeCAD
import Arch
from bimtests import TestArchBaseGui


class TestArchSiteGui(TestArchBaseGui.TestArchBaseGui):

    def open_and_wait_for(self, path, step):
        """Open `path` and run the event loop until the Site view provider's
        `step` has run, then return the document.

        The view-side restore is not one queued call. The view provider is
        built by the drain after the open returns (docs/DocumentLoad.md
        sec 13); two polls wait for it (_Site._restoreViewObject every
        100 ms, _ViewProviderSite._wait_for_viewobject every 50 ms), and
        only then are the properties set, migrated and constrained. A fixed
        pump of 200 ms lost that race on a slow box: the test set 13 before
        the 1..12 limit was there. So the step itself is waited for, bounded
        by the open's own time in this run -- the step run for the document
        opened: a Site made in the test's own document queues its own
        restoreConstraints, which may run during the wait.
        """
        import time

        import ArchSite

        cls = ArchSite._ViewProviderSite
        original = getattr(cls, step)
        ran = []

        def recording(proxy, vobj, *args, **kwargs):
            result = original(proxy, vobj, *args, **kwargs)
            try:
                ran.append(vobj.Object.Document.Name)
            except Exception:
                pass
            return result

        setattr(cls, step, recording)
        try:
            start = time.monotonic()
            doc = FreeCAD.openDocument(path)
            opened = time.monotonic() - start
            bound = max(10.0, 20 * opened)
            while doc.Name not in ran and time.monotonic() - start < opened + bound:
                self.pump_gui_events(20)
        finally:
            setattr(cls, step, original)
        if doc.Name not in ran:
            FreeCAD.closeDocument(doc.Name)
            self.fail(
                "the Site view provider's %s did not run within %.1f s of an open "
                "that took %.2f s" % (step, bound, opened)
            )
        return doc

    def test_view_wait_ends_when_the_document_is_closed(self):
        """The view provider's wait for its view object reads a closed
        document's object without raising: the wait ends instead."""
        import ArchSite

        doc = FreeCAD.newDocument("SiteViewWaitClosed")
        obj = doc.addObject("App::FeaturePython", "Gone")
        proxy = object.__new__(ArchSite._ViewProviderSite)
        proxy.Object = obj
        FreeCAD.closeDocument(doc.Name)

        called = []
        proxy._wait_for_viewobject(called.append)
        self.assertEqual(called, [], "the wait went on to a closed document's view object")

    def test_view_wait_is_bounded(self):
        """A view provider whose view object never arrives stops polling
        once its wait is over."""
        import ArchSite

        proxy = object.__new__(ArchSite._ViewProviderSite)
        proxy._VIEWOBJECT_WAIT_SECONDS = 0.3
        polls = []
        wait = ArchSite._ViewProviderSite._wait_for_viewobject

        def counting(*args, **kwargs):
            polls.append(1)
            return wait(proxy, *args, **kwargs)

        proxy._wait_for_viewobject = counting
        called = []
        proxy._wait_for_viewobject(called.append)
        self.pump_gui_events(800)
        after_wait = len(polls)
        self.pump_gui_events(300)
        self.assertEqual(called, [])
        self.assertEqual(
            len(polls),
            after_wait,
            "still polling %.1f s after a wait of %.1f s (%d polls)"
            % (0.8, proxy._VIEWOBJECT_WAIT_SECONDS, len(polls)),
        )

    def test_new_site_creation(self):
        """Test: creating a new Site adds the view properties and sets defaults."""
        site = Arch.makeSite()
        self.assertIsNotNone(site, "makeSite() returned None")
        self.document.recompute()
        # Wait briefly so the document loader can attach the ViewObject and let the view provider's
        # queued restore/migration callbacks (setProperties, migration, restoreConstraints) run on
        # the GUI event loop before we inspect properties.
        self.pump_gui_events()

        # ViewObject properties should exist
        vobj = site.ViewObject
        props = vobj.PropertiesList
        expected = [
            "ShowSunPosition",
            "SunDateMonth",
            "SunDateDay",
            "SunTimeHour",
            "SolarDiagramScale",
            "SolarDiagramPosition",
            "ShowHourLabels",
        ]
        for p in expected:
            self.assertIn(p, props, f"Property '{p}' missing from ViewObject")

        # Check defaults where applicable
        if hasattr(vobj, "SunDateMonth"):
            self.assertEqual(vobj.SunDateMonth, 6)
        if hasattr(vobj, "SunDateDay"):
            self.assertEqual(vobj.SunDateDay, 21)
        if hasattr(vobj, "SunTimeHour"):
            self.assertAlmostEqual(vobj.SunTimeHour, 12.0)
        if hasattr(vobj, "SolarDiagramScale"):
            self.assertAlmostEqual(vobj.SolarDiagramScale, 20000.0)

    def test_new_site_save_and_reopen(self):
        """Test: save document and reopen; view properties must be present and constrained."""
        self.printTestMessage("Save and reopen new Site...")
        site = Arch.makeSite()
        self.document.recompute()

        # Save to a temporary file
        tf = tempfile.NamedTemporaryFile(delete=False, suffix=".FCStd")
        tf.close()
        path = tf.name
        try:
            self.document.saveCopy(path)

            # Open the saved document (this returns a new Document instance),
            # and wait for its constraints to be put back
            reopened = self.open_and_wait_for(path, "restoreConstraints")
            try:
                # Find the Site object in the reopened document by checking proxy type
                found = None
                for o in reopened.Objects:
                    if hasattr(o, "Proxy") and getattr(o.Proxy, "Type", None) == "Site":
                        found = o
                        break
                self.assertIsNotNone(found, "Site object not found after reopen")

                vobj = found.ViewObject

                # 1. Verify that constraints have been reapplied by testing clamping behavior.
                # Setting an out-of-bounds value should not raise an exception but
                # should coerce the value to the nearest limit.
                vobj.SunDateMonth = 13
                self.assertEqual(
                    vobj.SunDateMonth, 12, "Property should be clamped to its max value"
                )

                vobj.SunDateMonth = 0
                self.assertEqual(
                    vobj.SunDateMonth, 1, "Property should be clamped to its min value"
                )

            finally:
                # Close reopened document to keep test isolation
                FreeCAD.closeDocument(reopened.Name)
        finally:
            try:
                os.unlink(path)
            except Exception:
                pass

    def test_legacy_site_migration(self):
        """Legacy migration test (<=1.0.0 -> newer)

        Verifies that loading a legacy (<=1.0.0) FreeCAD file triggers the view provider's restore
        path and performs a conservative migration of legacy values.

        When a Site previously saved with `SolarDiagramScale == 1.0` is loaded, the view provider's
        `loads()` restore path will detect that this is a legacy value and replace it with the
        modern default of 20 m radius (https://github.com/FreeCAD/FreeCAD/pull/22496). The migration
        is conservative: only values less-or-equal to `1.0` (or effectively zero) are considered
        legacy and will be changed.

        The test waits briefly for the loader's deferred binding and normalization callbacks to run
        before asserting the migrated value.
        """
        self.printTestMessage("Save and reopen legacy Site...")
        fixtures_dir = os.path.join(os.path.dirname(__file__), "fixtures")
        fname = os.path.join(fixtures_dir, "FC_site_simple-102.FCStd")
        if not os.path.exists(fname):
            raise unittest.SkipTest("Legacy migration fixture not found; skipping test.")

        # If fixture exists, open and validate migration
        # Wait for the view provider's migration itself, not a fixed time
        d = self.open_and_wait_for(fname, "_migrate_legacy_solar_diagram_scale")
        try:
            site = None
            for o in d.Objects:
                if hasattr(o, "Proxy") and getattr(o.Proxy, "Type", None) == "Site":
                    site = o
                    break
            assert site is not None, "No Site found in fixture document"
            vobj = site.ViewObject
            # Example assertion: SolarDiagramScale should be normalized to 20000
            self.assertAlmostEqual(getattr(vobj, "SolarDiagramScale", 1.0), 20000.0)
        finally:
            FreeCAD.closeDocument(d.Name)
