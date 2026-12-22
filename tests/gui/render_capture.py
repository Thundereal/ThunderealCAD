"""Render-backend captures a picture row can trust, for the tests that read
their pixels.

Not a test itself (it is registered nowhere): a picture row imports it from
beside it, as the TechDraw page rows import techdraw_page_grab.

dump_whole() takes the view's render dump twice (View3DInventor.
saveRenderDump, which waits for a complete frame itself) and compares the
two. A still scene renders the same picture twice; two that differ mean the
capture itself came back wrong -- on one Windows box's integrated GPU under
six parallel jobs (register 549) a dump came back as tiles of different
frames, or black over the model with garbage beside it, and a water-tint
claim then failed, or passed because its few samples landed on good
pixels. A row claims the capture whole first, as its own check, so a bad
frame says what it is; no retry, no skip.

    import os, sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from render_capture import dump_whole  # noqa: E402

    pixels, whole, detail = dump_whole(view, path)
    check("the capture is whole: two dumps of the still scene agree", whole, detail)

Two dumps agree on a frame that is wrong the same way every time: on the
same box's GPU some processes drew black bands of whole rows, about 64 high,
over the scene, identical in every dump of that process -- the frame itself,
not its capture: the view's own framebuffer shows the same bands (opwin,
register 632). no_dark_bands() reads the picture itself: over a part of the
picture where the scene has no black -- a lit, light floor -- no run of rows
near black.

    clear, detail = no_dark_bands(pixels, box)
    check("the capture has no black bands over the floor", clear, detail)

need_one_size(a, b) raises SizesDiffer, with both sizes, for two pictures of
different sizes: a row that compares two pictures calls it first, so that a
view that changed its size is a failure that says so.
"""
import os

import numpy as np
from PySide import QtGui

#: a channel this far apart (of 255) counts a pixel as differing
CHANNEL_SLACK = 3
#: the share of the picture that may differ (dithering, a lone pixel): a
#: tile of another frame is thousands of pixels
SHARE_SLACK = 0.001
#: a pixel whose brightest channel (of 255) is under this is near black
DARK_LEVEL = 8
#: a row is dark where more than this share of its pixels in the box is
DARK_ROW_SHARE = 0.5


class SizesDiffer(ValueError):
    """Two pictures of different sizes were to be compared"""


def picture_size(picture):
    """(width, height) of a QImage or of an h x w x channels array"""
    if isinstance(picture, np.ndarray):
        return picture.shape[1], picture.shape[0]
    return picture.width(), picture.height()


def need_one_size(first, second):
    """Raises SizesDiffer, saying both sizes, unless the two pictures are of
    one size. Called before two pictures of a view are compared: a view whose
    size changed between them (a task panel wider than the time before) has
    no pixel to compare with, and counted as "all of them differ" it failed a
    claim that nothing changed with a number that says nothing, and PASSED a
    claim that something did (register 879)."""
    a, b = picture_size(first), picture_size(second)
    if a != b:
        raise SizesDiffer("the two pictures are of different sizes, %dx%d and %dx%d: nothing "
                          "to compare" % (a + b))


def pixels(path):
    """the image at \\a path as an h x w x 3 array of 0..255 floats"""
    image = QtGui.QImage(path).convertToFormat(QtGui.QImage.Format_RGB888)
    w, h = image.width(), image.height()
    raw = np.frombuffer(image.constBits(), dtype=np.uint8, count=h * image.bytesPerLine())
    return raw.reshape(h, image.bytesPerLine())[:, : w * 3].reshape(h, w, 3).astype(np.float64)


def dump_whole(view, path, **dump_args):
    """The view's render dump at \\a path, taken twice; the second beside it
    as <name>-again<ext>.

    Returns (pixels of the first, whole, detail): whole when the two agree
    -- no more than SHARE_SLACK of the pixels differing by more than
    CHANNEL_SLACK in a channel -- and detail the numbers either way: the
    share differing, the most a channel moved, and where the differing
    pixels lie (their bounding box), which is what to look at in the two
    files."""
    args = {"metadata": False}
    args.update(dump_args)
    stem, ext = os.path.splitext(path)
    again = stem + "-again" + ext
    view.saveRenderDump(path, **args)
    view.saveRenderDump(again, **args)
    first, second = pixels(path), pixels(again)
    if first.shape != second.shape:
        return first, False, "the two dumps are %s and %s" % (first.shape, second.shape)
    moved = np.abs(first - second).max(axis=2)
    differing = moved > CHANNEL_SLACK
    share = float(differing.mean())
    detail = "%.4f of the pixels differ, a channel by %.0f at most" % (share, float(moved.max()))
    if differing.any():
        ys, xs = np.nonzero(differing)
        detail += ", within x %d-%d, y %d-%d (%s, %s)" % (
            xs.min(), xs.max(), ys.min(), ys.max(),
            os.path.basename(path), os.path.basename(again))
    return first, share <= SHARE_SLACK, detail


def no_dark_bands(pixels, box):
    """Whether the picture (as pixels() gives it, 0..255) has no band of dark
    rows inside \\a box (x0, y0, x1, y1, image rows top down, ends included):
    a row is dark where more than DARK_ROW_SHARE of its pixels in the box are
    near black (brightest channel under DARK_LEVEL). For a box where the scene
    has no black, so that any dark row is the capture's.

    Returns (clear, detail): detail the box, the dark share of it, and the
    runs of dark rows as y ranges, which is what to look at in the file."""
    h, w = pixels.shape[:2]
    x0, y0, x1, y1 = (int(round(v)) for v in box)
    x0, x1 = max(0, min(x0, x1)), min(w - 1, max(x0, x1))
    y0, y1 = max(0, min(y0, y1)), min(h - 1, max(y0, y1))
    if x1 <= x0 or y1 <= y0:
        return False, "the box %s is not in the %dx%d picture" % (box, w, h)
    part = pixels[y0 : y1 + 1, x0 : x1 + 1]
    dark = part.max(axis=2) < DARK_LEVEL
    rows = dark.mean(axis=1) > DARK_ROW_SHARE
    runs = []
    start = None
    for i, on in enumerate(list(rows) + [False]):
        if on and start is None:
            start = i
        elif not on and start is not None:
            runs.append((y0 + start, y0 + i - 1))
            start = None
    detail = "box x %d-%d, y %d-%d: %.4f of it near black, dark rows %s" % (
        x0, x1, y0, y1, float(dark.mean()),
        ", ".join("%d-%d" % r for r in runs) if runs else "none")
    return not runs, detail
