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
"""
import os

import numpy as np
from PySide import QtGui

#: a channel this far apart (of 255) counts a pixel as differing
CHANNEL_SLACK = 3
#: the share of the picture that may differ (dithering, a lone pixel): a
#: tile of another frame is thousands of pixels
SHARE_SLACK = 0.001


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
