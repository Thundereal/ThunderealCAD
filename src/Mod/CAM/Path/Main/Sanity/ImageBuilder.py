# SPDX-License-Identifier: LGPL-2.1-or-later

# ***************************************************************************
# *   Copyright (c) 2024 Ondsel <development@ondsel.com>                    *
# *   Copyright (c) 2025 Billy Huddleston <billy@ivdc.com>                  *
# *                                                                         *
# *   This file is part of the FreeCAD CAx development system.              *
# *                                                                         *
# *   This program is free software; you can redistribute it and/or modify  *
# *   it under the terms of the GNU Lesser General Public License (LGPL)    *
# *   as published by the Free Software Foundation; either version 2 of     *
# *   the License, or (at your option) any later version.                   *
# *   for detail see the LICENCE text file.                                 *
# *                                                                         *
# *   FreeCAD is distributed in the hope that it will be useful,            *
# *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
# *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
# *   GNU Lesser General Public License for more details.                   *
# *                                                                         *
# *   You should have received a copy of the GNU Library General Public     *
# *   License along with FreeCAD; if not, write to the Free Software        *
# *   Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  *
# *   USA                                                                   *
# *                                                                         *
# ***************************************************************************

from PySide import QtGui, QtCore
import FreeCAD
import FreeCADGui
import Path.Log
import os
import tempfile

if False:
    Path.Log.setLevel(Path.Log.Level.DEBUG, Path.Log.thisModule())
    Path.Log.trackModule(Path.Log.thisModule())
else:
    Path.Log.setLevel(Path.Log.Level.INFO, Path.Log.thisModule())


class ImageBuilder:
    def __init__(self, file_path):
        self.file_path = file_path

    def build_image(self, obj, image_name, as_bytes=False, view="default"):
        raise NotImplementedError("Subclass must implement abstract method")

    def save_image(self, image):
        raise NotImplementedError("Subclass must implement abstract method")


class ImageBuilderFactory:
    @staticmethod
    def get_image_builder(file_path, **kwargs):
        if not FreeCAD.GuiUp:
            return DummyImageBuilder(file_path)
        if (
            os.environ.get("WAYLAND_DISPLAY")
            or os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland"
        ):
            Path.Log.warning(
                "Wayland session detected: skipping GUI image generation to avoid segfaults"
            )
            return DummyImageBuilder(file_path)
        try:
            return GuiImageBuilder(file_path, **kwargs)
        except Exception as e:
            Path.Log.warning(f"GuiImageBuilder init failed: {e}, falling back to DummyImageBuilder")
            return DummyImageBuilder(file_path)


class DummyImageBuilder(ImageBuilder):
    def __init__(self, file_path):
        Path.Log.debug("Initializing dummyimagebuilder")
        super().__init__(file_path)

    def build_image(self, obj, imageName, as_bytes=False, view="default"):
        if as_bytes:
            return b""
        return self.file_path


class GuiImageBuilder(ImageBuilder):
    """
    Takes pictures of objects in a 3D view of the document. The document is not
    touched: what is hidden for a picture is hidden in that view alone, and the view
    is as before after each of them.
    """

    def __init__(self, file_path):
        super().__init__(file_path)
        Path.Log.debug("Initializing GuiImageBuilder")
        self.doc = FreeCADGui.ActiveDocument
        views = self.doc.mdiViewsOfType("Gui::View3DInventor")
        if not views:
            raise RuntimeError("the document has no 3D view")
        active = self.doc.ActiveView
        self.view = active if active in views else views[0]

    @staticmethod
    def drawn_with(obj):
        """The object, what a plain group holds, and the stock of a job"""
        found = [obj]
        for o in found:
            held = o.Group if o.isDerivedFrom("App::DocumentObjectGroup") else []
            for other in held + [getattr(o, "Stock", None)]:
                if other and other not in found:
                    found.append(other)
        return found

    def prepare_view(self, obj, view="default"):
        """Shows the object alone, seen whole"""
        Path.Log.debug("CAM - Preparing view\n")
        shown = self.drawn_with(obj)
        self.show_in_view(
            True, {o.Name: "1" if o in shown else "0" for o in self.doc.Document.Objects}
        )
        self.view.setAnimationEnabled(False)
        self.view.setCameraType("Orthographic")
        if view == "headon":
            self.view.viewFront()
        else:
            self.view.viewIsometric()
        FreeCADGui.updateGui()
        self.view.fitAll()

    def show_in_view(self, own, visible):
        """The view's own visibilities, which do not make a saved document a changed one"""
        for name, value in (("PerViewVisibilities", own), ("ObjectVisibilities", visible)):
            status = self.view.getPropertyStatus(name)
            self.view.setPropertyStatus(name, "NoModify")
            setattr(self.view, name, value)
            if "NoModify" not in status:
                self.view.setPropertyStatus(name, "-NoModify")

    def record_state(self):
        """What a picture changes"""
        return {
            "camera_type": self.view.getCameraType(),
            "camera": self.view.getCamera(),
            "animation": self.view.isAnimationEnabled(),
            "own": self.view.PerViewVisibilities,
            "visible": dict(self.view.ObjectVisibilities),
        }

    def restore_state(self, state):
        self.show_in_view(state["own"], state["visible"])
        self.view.setCameraType(state["camera_type"])
        self.view.setCamera(state["camera"])
        self.view.setAnimationEnabled(state["animation"])

    def build_image(self, obj, image_name, as_bytes=False, view="default"):
        """
        Makes an image of the target object. Returns either the image as bytes or a filename.
        On failure, logs a warning and returns b"" (as_bytes) or "" (file path).
        """
        Path.Log.debug("CAM - Building image\n")
        try:
            state = self.record_state()
            try:
                self.prepare_view(obj, view=view)
                if as_bytes:
                    return self.capture_image_to_bytes()
                file_path = os.path.join(self.file_path, image_name)
                self.capture_image(file_path)
                return f"{file_path}_t.png"
            finally:
                self.restore_state(state)
        except Exception as e:
            Path.Log.warning(f"Image capture failed for {image_name}: {e}")
            return b"" if as_bytes else ""

    def capture_image(self, file_path):
        Path.Log.debug("CAM - capture image to file\n")
        # 800x800 pixels for better quality on high-DPI displays
        self.view.saveImage(file_path + ".png", 800, 800, "Current")
        self.view.saveImage(file_path + "_t.png", 800, 800, "Transparent")

    def capture_image_to_bytes(self):
        """The picture as bytes; the view writes files only, so by a temporary one"""
        Path.Log.debug("CAM - capture image to bytes\n")
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "image.png")
            self.view.saveImage(path, 800, 800, "Transparent")
            with open(path, "rb") as f:
                return f.read()


class NonGuiImageBuilder(ImageBuilder):
    def __init__(self, file_path):
        super().__init__(file_path)
        Path.Log.debug("nonguiimagebuilder")

    def build_image(self, obj, image_name, as_bytes=False, view="default"):
        """
        Generates a headless picture of a 3D object and saves it as a PNG and optionally a PostScript file.

        Args:
        - obj: The 3D object to generate an image for.
        - image_name: Base name for the output image file without extension.

        Returns:
        - A boolean indicating the success of the operation.
        """
        # Ensure the 'Part' and 'coin' modules are available, along with necessary attributes/methods.
        if not hasattr(obj, "Shape") or not hasattr(obj.Shape, "writeInventor"):
            Path.Log.debug("Object does not have the required attributes.")
            return False

        try:
            # Generate Inventor data from the object's shape
            iv = obj.Shape.writeInventor()

            # Prepare Inventor data for rendering
            inp = coin.SoInput()
            inp.setBuffer(iv)
            data = coin.SoDB.readAll(inp)

            if data is None:
                Path.Log.debug("Failed to read Inventor data.")
                return False

            # Setup the scene
            base = coin.SoBaseColor()
            base.rgb.setValue(0.6, 0.7, 1.0)
            data.insertChild(base, 0)

            root = coin.SoSeparator()
            light = coin.SoDirectionalLight()
            cam = coin.SoOrthographicCamera()
            root.addChild(cam)
            root.addChild(light)
            root.addChild(data)

            # Camera and rendering setup
            axo = coin.SbRotation(-0.353553, -0.146447, -0.353553, -0.853553)
            viewport = coin.SbViewportRegion(400, 400)
            cam.orientation.setValue(axo)
            cam.viewAll(root, viewport)
            off = coin.SoOffscreenRenderer(viewport)
            root.ref()
            ret = off.render(root)
            root.unref()
            if as_bytes:
                qimg = off.getQImage()
                buffer = QtCore.QBuffer()
                buffer.open(QtCore.QIODevice.WriteOnly)
                qimg.save(buffer, "PNG")
                return buffer.data().data()
            else:
                if off.isWriteSupported("PNG"):
                    file_path = f"{self.file_path}{os.path.sep}{image_name}.png"
                    off.writeToFile(file_path, "PNG")
                    return file_path
                else:
                    Path.Log.debug("PNG format is not supported.")
                    return False

        except Exception as e:
            print(f"An error occurred: {e}")
            return False
