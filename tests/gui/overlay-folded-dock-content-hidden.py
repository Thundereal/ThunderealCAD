"""A panel closed while overlaid closes; one folded paints nothing outside its slot.

The user's ruling (2026-12-05): View > Panels HONOURS the close of an
overlaid panel. Its entry, like the panel's own toggle action, used to fold
it to nothing in its overlay's splitter and keep it a member, checked: the
overlay's design for its own controls (OverlayManager's onToggleDockWidget,
"rely on its splitter size"). Now that close takes the panel out of its
overlay and its tab and closes it, the overlay's saved members follow, and
reopening it from the same entry puts it back where it was. Folding stays the
overlay's own: its splitter dragged to nothing, a tab chosen, the Tasks shown
and hidden with their panel.

And a folded panel paints nothing outside its slot. QSplitter "collapses" a
member by moving it up and left by the slot it computed, and setGeometry()
then grows the dock to its minimum size: the Transaction log's 579 x 321 in
the bottom overlay's 208 under Xvfb's 1280x1024 left 578 x 112 of it inside
the splitter, painted over the console, the Animation panel and the left
overlay's selection and property views. A folded member is now moved wholly
out of the splitter, by its real size, as QSplitter means it to be.

Claims, every dock overlaid, the Transaction log in the bottom overlay:
  - at the start no two shown docks' contents overlap (a dock in an overlay
    counted by what of it lies in the overlay's splitter, which is what the
    overlay paints);
  - closed by its toggle action: it has left the overlay, it is closed with
    its entry unchecked, the overlay's saved members leave it out, and
    nothing overlaps;
  - reopened by the action: back in its overlay in its place among its
    neighbours, open and checked, the slots as they were, saved again,
    shown inside the overlay, nothing overlapping;
  - the same closed and reopened through View > Panels, the entry clicked in
    the menu (on a headless Wayland session, where that popup does not come
    up, the entry is triggered as the click would trigger it, and an INFO
    line says so);
  - folded by the splitter (its slot set to 0, as a drag does): nothing of it
    lies in its overlay and nothing overlaps; unfolded by the splitter: shown
    inside the overlay;
  - not overlaid, the toggle action closes the dock (the control).

A press the Panels menu does not take is pressed again, and each one is said
("the menu did not take the press N s after it showed; pressed again"). On
macOS, with the steady-minimum branch under this one, the first press into
the just-shown menu was dropped: the menu, its size, the entry's geometry,
the point pressed, actionAt there and the delay (0.606 s after the popup)
were the same in both builds, and only the stacked one read "active after
the press None"; the window was quiet at idle on Linux and on macOS alike
(no move, resize, layout request or paint in 5 s, 2% CPU, both builds; a 20
px resize counted 46-48 events), so it is no relayout of ours under the
popup. Recorded as Cocoa's, cause unknown (2026-12-06): a pass there says
how often it happened instead of hiding it. Linux and Windows take the
first press.

The pointer is the test's to place. Each pick moves it onto the entry
(QTest.mouseMove moves the real pointer where QCursor.setPos does, as on
the Mac mini), so a popup opened again at the same place opened under a
pointer already resting on its entry; on the Mac that second popup then
took none of its three presses, while one opened with the pointer
elsewhere took the first (2026-12-08: from (186, 397) 4 of 4 runs failed,
from a pointer moved off the menu before each popup 4 of 4 passed). So
before each popup the pointer is put off the menu, at the window's upper
right, and the pick moves it onto the entry as a hand would.
"""
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
import shiboken6
from PySide import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import window_image  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
NAME = "Transaction log"
STEPS = []
KEEP = []
KEEP_T = {}
# a Panels pick under way: the steps after by_panels read what it did, so
# they wait for it -- a retry reopens the menu on timers of its own, and the
# claims were read before its press landed (the Mac, 55/3)
PENDING = {"pick": False, "since": 0.0}


def press_taken(menu, presses):
    """What the press made active: the entry when the menu took it (a
    module function: a forced copy of the test drops a press here, to run
    the retry where the window system takes every press)"""
    return menu.activeAction()


def off_the_menu():
    """The pointer put off where the Panels menu opens (at the window's
    (200, 200)), so the pick moves it onto the entry; where it went is said"""
    w = mw()
    spot = w.mapToGlobal(QtCore.QPoint(w.width() * 7 // 8, w.height() // 4))
    QtGui.QCursor.setPos(spot)
    settle(100)
    now = QtGui.QCursor.pos()
    KEEP_T["off"] = (spot.x(), spot.y(), now.x(), now.y())


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def mw():
    return FreeCADGui.getMainWindow()


def cls(w):
    return w.metaObject().className()


def dock(name=NAME):
    for d in mw().findChildren(QtWidgets.QDockWidget):
        if d.objectName() == name:
            return d
    return None


def bottom():
    for w in mw().findChildren(QtWidgets.QWidget):
        if cls(w) == "Gui::OverlayTabWidget" and w.objectName() == "OverlayBottom":
            return w
    return None


def splitter():
    tab = bottom()
    for w in (tab.findChildren(QtWidgets.QSplitter) if tab else []):
        return w
    return None


def rect(w):
    return QtCore.QRect(w.mapTo(mw(), QtCore.QPoint(0, 0)), w.size())


def slot():
    sp, d = splitter(), dock()
    if sp is None or d is None or sp.indexOf(d) < 0:
        return None
    return sp.sizes()[sp.indexOf(d)]


def painted(d):
    """The part of a dock's content that can be painted: its rect, and for a
    dock in an overlay only what lies inside the overlay's splitter -- what
    the overlay's effect renders"""
    w = d.widget()
    if w is None or not w.isVisible() or w.width() <= 0 or w.height() <= 0:
        return QtCore.QRect()
    # a child is drawn clipped to its parent: what of the content can show is
    # within its dock, and for a dock in an overlay within the splitter. The
    # cut cannot hide a dock drawn over a neighbour: the dock's own rectangle
    # against its slot is a claim of its own (members_in_slots, check_fit),
    # and a content laid out wider than its dock is said in where_now()'s
    # INFO lines
    r = rect(w).intersected(rect(d))
    holder = d.parentWidget()
    if isinstance(holder, QtWidgets.QSplitter):
        r = r.intersected(rect(holder))
    return r


def overlaps():
    shown = [(d.objectName(), painted(d)) for d in mw().findChildren(QtWidgets.QDockWidget)]
    shown = [(n, r) for n, r in shown if not r.isEmpty()]
    return [(a, b, ar.intersected(br).getRect()) for i, (a, ar) in enumerate(shown)
            for b, br in shown[i + 1:] if ar.intersects(br)]


def settle(ms=600):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()


def folded(how):
    check("folded by %s: its slot is 0" % how, slot() == 0, slot())
    check("folded by %s: nothing of it lies in its overlay" % how, painted(dock()).isEmpty(),
          painted(dock()).getRect())
    check("folded by %s: no two shown docks' contents overlap" % how, overlaps() == [], overlaps())


def whole(how):
    d = dock()
    w = d.widget()
    tab = bottom()
    inside = tab is not None and w is not None and not painted(d).isEmpty() \
        and rect(tab).left() - 2 <= rect(w).left() and rect(w).right() <= rect(tab).right() + 2 \
        and rect(tab).top() - 2 <= rect(w).top()
    check("%s: its content is shown, inside the overlay" % how,
          slot() and inside, (slot(), rect(w).getRect() if w else None,
                              rect(tab).getRect() if tab else None))
    check("%s: no two shown docks' contents overlap" % how, overlaps() == [], overlaps())


# Each dock's layout's own size constraint, before any overlay: what a dock
# is to have back when it leaves one, however cramped the overlay was. (Its
# minimum is not read here: a dock never shown has had no layout activated,
# and reads 0 x 0; its own minimum is its layout's, own_minimum().)
CONSTRAINT_BEFORE = {}


def constraints():
    return {d.objectName(): (d.layout().sizeConstraint() if d.layout() else None)
            for d in mw().findChildren(QtWidgets.QDockWidget)}


def minimums():
    return {d.objectName(): (d.minimumWidth(), d.minimumHeight())
            for d in mw().findChildren(QtWidgets.QDockWidget)}


def own_minimum(d):
    """What a dock's content needs: its layout's minimum, which the layout
    imposes on it (QDockWidgetLayout, SetMinAndMaxSize) unless it yields"""
    m = d.layout().minimumSize() if d.layout() else d.minimumSizeHint()
    return (m.width(), m.height())


def fit_state(name):
    """(need, room, fits) for an overlay: its shown, unfolded members' own
    minimums and its handles as laid out, against the splitter's extent"""
    sp = overlay_splitter(name)
    across = sp.orientation() == QtCore.Qt.Horizontal
    need = sum(own_minimum(sp.widget(i))[0 if across else 1] for i, size in enumerate(sp.sizes())
               if size > 0 and sp.widget(i).isVisible())
    need += sum((sp.handle(i).width() if across else sp.handle(i).height())
                for i in range(1, sp.count()) if sp.handle(i).isVisible())
    room = sp.width() if across else sp.height()
    return need, room, need <= room


def check_fit(how, name):
    """Whole when its members fit: their own minimums, each slot holding its
    member's; cramped when they do not: each yields, laid out inside its slot"""
    sp = overlay_splitter(name)
    need, room, fits = fit_state(name)
    across = sp.orientation() == QtCore.Qt.Horizontal
    live = [(sp.widget(i).objectName(), (sp.widget(i).minimumWidth(), sp.widget(i).minimumHeight()),
             own_minimum(sp.widget(i)), size) for i, size in enumerate(sp.sizes())]
    if fits:
        check("%s: %s holds its members (%d of %d): own minimums, each slot holding them"
              % (how, name, need, room),
              all(m == own for _, m, own, _ in live)
              and all(size >= own[0 if across else 1] for _, _, own, size in live if size > 0),
              live)
    else:
        check("%s: %s cannot hold its members (%d of %d): they yield, each inside its slot"
              % (how, name, need, room),
              all(m == (1, 1) for _, m, _, size in live if size > 0)
              and members_in_slots(name) == [], (live, members_in_slots(name)))


def overlay(name):
    for w in mw().findChildren(QtWidgets.QWidget):
        if cls(w) == "Gui::OverlayTabWidget" and w.objectName() == name:
            return w
    return None


def overlay_splitter(name):
    tab = overlay(name)
    for w in (tab.findChildren(QtWidgets.QSplitter) if tab else []):
        return w
    return None


def layout_now():
    out = []
    for name in ("OverlayLeft", "OverlayRight", "OverlayTop", "OverlayBottom"):
        sp = overlay_splitter(name)
        if sp is not None and sp.isVisible():
            out.append((name, sp.width(), sp.height(), tuple(sp.sizes())))
    return tuple(out), tuple(overlaps())


def wait_settled(limit=10.0):
    """Until two looks at every overlay's sizes and the docks' overlaps, 200 ms
    apart, are the same: a layout still coming in is not read as one"""
    begun = time.monotonic()
    last = layout_now()
    while time.monotonic() - begun < limit:
        settle(200)
        now = layout_now()
        if now == last:
            return True, round(time.monotonic() - begun, 2)
        last = now
    return False, round(time.monotonic() - begun, 2)


def members_in_slots(name):
    """Each member of an overlay laid out within its slot, along the
    splitter's direction: (member, its extent, its slot) of each that is not"""
    sp = overlay_splitter(name)
    if sp is None:
        return ["no %s" % name]
    across = sp.orientation() == QtCore.Qt.Horizontal
    out = []
    for i, size in enumerate(sp.sizes()):
        w = sp.widget(i)
        if size == 0 or not w.isVisible():
            continue
        extent = w.width() if across else w.height()
        if extent > size + 1:
            out.append((w.objectName(), extent, size))
    return out


def describe(name):
    sp = overlay_splitter(name)
    if sp is None:
        return "no %s" % name
    across = sp.orientation() == QtCore.Qt.Horizontal
    return "window %dx%d, %s %dx%d, sizes %s, minimums %s" % (
        mw().width(), mw().height(), name, sp.width(), sp.height(), sp.sizes(),
        [(sp.widget(i).objectName(),
          sp.widget(i).minimumWidth() if across else sp.widget(i).minimumHeight())
         for i in range(sp.count())])


def resize_window(width, height):
    """The window resized, and waited for until the overlays have followed it:
    they lay themselves out from a timer after the window's resize (10 ms
    here; g1pro's Windows desktop still showed the 1000 px window's splitter
    after the next two equal looks, so a settle alone read a stale room)"""
    mw().showNormal()
    before = layout_now()
    old = (mw().width(), mw().height())
    mw().resize(width, height)
    if (width, height) == old:
        return
    until = time.monotonic() + 5.0
    while time.monotonic() < until:
        settle(50)
        if (mw().width(), mw().height()) != old and layout_now() != before:
            return
    note("INFO the overlays did not follow a resize to %dx%d within 5 s (window %dx%d)"
         % (width, height, mw().width(), mw().height()))


def start():
    assert FreeCAD.getUserConfigDir().startswith(os.environ["FREECAD_USER_HOME"])
    CONSTRAINT_BEFORE.update(constraints())
    FreeCAD.newDocument("Folded")
    if bottom() is None or not bottom().isVisible():
        FreeCADGui.runCommand("Std_DockOverlayAll")


START = {}
BOTTOM_PARAM = "User parameter:BaseApp/MainWindow/DockWindows/OverlayBottom"


def saved_members():
    return [n for n in FreeCAD.ParamGet(BOTTOM_PARAM).GetString("Widgets", "").split(",") if n]


def at_start():
    ok, took = wait_settled()
    check("at the start the layout settles (two equal looks 200 ms apart)", ok, "%s s" % took)
    note("INFO at the start: " + describe("OverlayBottom"))
    START["window"] = (mw().width(), mw().height())
    START["minimums"] = {d.objectName(): own_minimum(d)
                         for d in mw().findChildren(QtWidgets.QDockWidget)}
    check_fit("at the start", "OverlayBottom")
    d = dock()
    if not check("the Transaction log is a member of the bottom overlay",
                 d is not None and slot() is not None, slot()):
        raise RuntimeError("no Transaction log in the bottom overlay")
    if not d.toggleViewAction().isChecked():
        d.toggleViewAction().trigger()
        settle()
    check("at the start no two shown docks' contents overlap", overlaps() == [], overlaps())
    sp = splitter()
    START["index"] = sp.indexOf(d)
    START["sizes"] = sp.sizes()
    START["members"] = [sp.widget(i).objectName() for i in range(sp.count())]


def closed(how):
    d = dock()
    # hidden in the main window, its layout re-imposes the docked minimum
    # (title bar included) only when shown: what is checked is that it is its
    # layout's to impose again, not the yielded 1 x 1
    check("closed by %s: its layout's constraint is back, its minimum not yielded" % how,
          constraints().get(NAME) == CONSTRAINT_BEFORE.get(NAME)
          and minimums().get(NAME) != (1, 1),
          (minimums().get(NAME), constraints().get(NAME), CONSTRAINT_BEFORE.get(NAME)))
    check("closed by %s: it has left the overlay" % how, slot() is None, slot())
    check("closed by %s: it is closed, its entry unchecked" % how,
          not d.isVisible() and not d.toggleViewAction().isChecked(),
          (d.isVisible(), d.toggleViewAction().isChecked()))
    check("closed by %s: the overlay's saved members leave it out" % how,
          NAME not in saved_members(), saved_members())
    check("closed by %s: no two shown docks' contents overlap" % how, overlaps() == [], overlaps())


def back(how):
    d = dock()
    sp = splitter()
    members = [sp.widget(i).objectName() for i in range(sp.count())] if sp else []
    check("reopened by %s: back in its overlay, in its place among its neighbours" % how,
          members == START["members"] and sp.indexOf(d) == START["index"],
          (members, START["members"]))
    check("reopened by %s: open, its entry checked, its slots as they were" % how,
          d.isVisible() and d.toggleViewAction().isChecked() and sp.sizes() == START["sizes"],
          (d.isVisible(), d.toggleViewAction().isChecked(), sp.sizes(), START["sizes"]))
    check("reopened by %s: the overlay's saved members have it again" % how,
          NAME in saved_members(), saved_members())
    whole("reopened by " + how)


def close_by_action():
    dock().toggleViewAction().trigger()


def after_close_by_action():
    closed("its toggle action")


def reopen_by_action():
    dock().toggleViewAction().trigger()


def after_reopen_by_action():
    back("its toggle action")


def panels_action():
    """View > Panels's own entry in the View menu. The ACTION is kept, never
    a menu: on PySide 6.11.1 (the mini, macOS) a QMenu wrapper that
    QAction.menu() gave is dead after the next menu() call or a turn of the
    event loop ("Internal C++ object (QMenu) already deleted"), so a menu is
    fetched from its action where it is used"""
    for act in mw().menuBar().actions():
        if act.text().replace("&", "") != "View":
            continue
        view = act.menu()
        if view is None:
            continue
        for sub in view.actions():
            if sub.text().replace("&", "") == "Panels":
                return sub
    return None


def by_panels():
    """View > Panels, the dock's entry clicked in the shown menu; the menu is
    closed after a deadline whatever happens"""
    act = panels_action()
    if not check("there is a View > Panels menu", act is not None and act.menu() is not None):
        return
    KEEP.append(act)

    def panels():
        return act.menu()

    def state():
        d = dock()
        a = d.toggleViewAction() if d is not None else None
        return (a.isChecked() if a is not None else None, d.isVisible() if d is not None else None)

    def said(path, entry, menu, before, entry_before):
        # what the pick did, 300 ms on: the macOS stack's picks came out one
        # off (the first closed nothing, the second closed it), so each says
        # which path it took and what changed (measured, not acted on)
        settle(300)
        note("INFO Panels pick by %s: menu visible %s, the active popup %s, entry %r "
             "checked %s -> %s, the dock's toggle action (checked, dock visible) %s -> %s, "
             "the entry is the dock's toggle action %s" % (
                 path, before["visible"], before["popup"], entry.text(), entry_before,
                 entry.isChecked(), before["state"], state(),
                 dock() is not None and entry is dock().toggleViewAction()))

    def pick():
        try:
            pick_once()
        finally:
            PENDING["pick"] = False

    def pick_once():
        # FreeCAD makes the entries as the menu shows
        menu = panels()
        entries = [x for x in menu.actions() if x.text().replace("&", "").startswith(NAME)]
        if not check("the Panels menu lists the dock", bool(entries), len(entries)):
            menu.close()
            return
        before = {"visible": menu.isVisible(),
                  "popup": QtWidgets.QApplication.activePopupWidget() is menu,
                  "state": state()}
        entry_before = entries[0].isChecked()
        if not menu.isVisible():
            # the Wayland path: a popup shown from a timer on a private
            # headless compositor does not come up, so the entry is
            # triggered as the click would trigger it
            note("INFO the Panels menu did not show (%s): its entry triggered as a click would"
                 % QtGui.QGuiApplication.platformName())
            entries[0].trigger()
            said("trigger", entries[0], menu, before, entry_before)
            return
        at = menu.actionGeometry(entries[0]).center()
        # the click itself, for the Mac whose first click stacked on the
        # steady-minimum branch changed nothing (measured, not acted on)
        shown_for = time.monotonic() - KEEP_T.get("popup", time.monotonic())
        # names, read now: a reopened menu is filled again and its old
        # entries deleted, so an action kept across a retry is gone
        name = lambda a: a.text() if a is not None else None
        hit_before = name(menu.actionAt(at))
        active_before = name(menu.activeAction())
        QTest.mouseMove(menu, at)
        active_moved = name(menu.activeAction())
        # A press the menu did not take -- no active action after it -- is
        # tried again, said each time: Cocoa dropped the first press into
        # the just-shown popup over the stacked build's window (cause not
        # known), and a pass there must say that it happened. Not into the
        # same popup at once: pressed three times a millisecond apart, the
        # Mac's popup then refused every press after (the reopen's too). So
        # the button is let go, the popup closed, the event loop given its
        # time, and the menu opened again and waited for as the first was.
        presses = 0
        active_pressed = None
        while True:
            QTest.mousePress(menu, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, at)
            presses += 1
            active_pressed = press_taken(menu, presses)
            if active_pressed is not None or presses >= 3:
                break
            note("INFO the menu did not take the press %.3f s after it showed; opened again "
                 "and pressed again" % (time.monotonic() - KEEP_T.get("popup", time.monotonic())))
            # let go off the menu: on the entry a release could trigger it, if
            # the press had reached the menu after all
            QTest.mouseRelease(menu, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier,
                               QtCore.QPoint(-20, -20))
            if menu.isVisible():
                menu.close()
            settle(150)
            off_the_menu()
            KEEP_T["popup"] = time.monotonic()
            panels().popup(mw().mapToGlobal(QtCore.QPoint(200, 200)))
            settle(600)
            menu = panels()
            entries = [x for x in menu.actions()
                       if x.text().replace("&", "").startswith(NAME)]
            if not entries or not menu.isVisible():
                break
            at = menu.actionGeometry(entries[0]).center()
            QTest.mouseMove(menu, at)
        if active_pressed is None:
            check("a press on the Panels menu's entry is taken within three presses", False,
                  "clicked at %s, actionAt %r" % ((at.x(), at.y()), menu.actionAt(at).text()
                                                 if menu.actionAt(at) else None))
            menu.close()
            return
        QTest.mouseRelease(menu, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, at)
        note("INFO Panels click: menu geometry %s, size %s against its hint %s, the entry's "
             "actionGeometry %s, clicked at %s (global %s), actionAt there %r, active before "
             "%r / after the move %r / after the press %r (presses %d), %.3f s after the popup was asked for; "
             "the pointer put off the menu at %s, read back %s"
             % (menu.geometry().getRect(), (menu.width(), menu.height()),
                (menu.sizeHint().width(), menu.sizeHint().height()),
                menu.actionGeometry(entries[0]).getRect(), (at.x(), at.y()),
                (menu.mapToGlobal(at).x(), menu.mapToGlobal(at).y()), hit_before,
                active_before, active_moved, name(active_pressed), presses, shown_for,
                KEEP_T.get("off", (None,) * 4)[:2], KEEP_T.get("off", (None,) * 4)[2:]))
        said("click", entries[0], menu, before, entry_before)

    def close():
        menu = panels() if shiboken6.isValid(act) else None
        if menu is not None and menu.isVisible():
            menu.close()

    PENDING["pick"] = True
    PENDING["since"] = time.monotonic()
    QtCore.QTimer.singleShot(600, pick)
    # a deadline past the retries' reopenings (0.6 s, then 0.75 s each)
    QtCore.QTimer.singleShot(5000, close)
    off_the_menu()
    KEEP_T["popup"] = time.monotonic()
    panels().popup(mw().mapToGlobal(QtCore.QPoint(200, 200)))


def after_close_by_panels():
    closed("its Panels entry")


def after_reopen_by_panels():
    back("its Panels entry")


def fold_by_splitter():
    """The overlay's own control: its splitter dragged to nothing for the dock"""
    sp, d = splitter(), dock()
    sizes = sp.sizes()
    i = sp.indexOf(d)
    j = (i + 1) % len(sizes)
    sizes[j] += sizes[i]
    sizes[i] = 0
    sp.setSizes(sizes)


def where_now(how):
    """For a run elsewhere to say what happened: the fit, the yield, and the
    Transaction log's dock and content against its slot"""
    need, room, fits = fit_state("OverlayBottom")
    d = dock()
    note("INFO %s: need %d of room %d (%s), yielding %s, slot %s, dock %s, content %s, "
         "content minimum %s / hint %d" % (
             how, need, room, "fits" if fits else "does not fit", yielding(), slot(),
             rect(d).getRect(), rect(d.widget()).getRect() if d.widget() else None,
             (d.widget().minimumWidth() if d.widget() else None),
             d.widget().minimumSizeHint().width() if d.widget() else -1))


def after_fold_by_splitter():
    where_now("folded by the splitter")
    folded("its splitter")


def unfold_by_splitter():
    sp, d = splitter(), dock()
    sizes = sp.sizes()
    i = sp.indexOf(d)
    give = max(200, max(sizes) // 2)
    j = sizes.index(max(sizes))
    sizes[j] -= give
    sizes[i] = give
    sp.setSizes(sizes)


def after_unfold_by_splitter():
    where_now("unfolded by the splitter")
    whole("unfolded by the splitter")


# A window narrower than the bottom overlay's members' minimums add up to
# (44 + 579 + 406 + 44 and three 18 px handles, 1127 under Xvfb): the
# members' minimums yield to their slots, so each is laid out inside its slot
# and nothing of one paints over the next (the Transaction log was laid out
# at its 579 in a 424 slot, over the Animation panel, 137 px)
def narrow():
    resize_window(1000, 700)


def after_narrow():
    ok, took = wait_settled()
    note("INFO narrow window (settled %s, %s s): %s" % (ok, took, describe("OverlayBottom")))
    check("a narrow window: no two shown docks' contents overlap", overlaps() == [], overlaps())
    check("a narrow window: each bottom member lies within its slot",
          members_in_slots("OverlayBottom") == [], members_in_slots("OverlayBottom"))
    check_fit("a narrow window", "OverlayBottom")
    try:
        # the screen under Xvfb, the window's own grab on Windows, where the
        # screen is the user's or black (window_picture.py)
        window_image().save(os.path.join(OUT, "narrow.png"))
    except Exception as e:
        note("INFO no picture: %r" % e)


def fold_unfold_yielded(name, how):
    """Members that do not fit, yielded; the one with the largest minimum
    folded by the splitter (the rest then fit: the yield ends) and unfolded
    again (they do not: they must yield again). g1pro's Windows runs that
    started yielded: the unfold brought the need back over the room with
    nothing to decide again, and the Transaction log, its own minimum back,
    lay 68-80 px over the Animation panel"""
    sp = overlay_splitter(name)
    need, room, fits = fit_state(name)
    if fits:
        note("SKIP %s, a member folded and unfolded while yielded: %s holds its members here "
             "(%d of %d)" % (how, name, need, room))
        return
    across = sp.orientation() == QtCore.Qt.Horizontal
    before = sp.sizes()
    shown = [i for i, size in enumerate(before) if size > 0 and sp.widget(i).isVisible()]
    i = max(shown, key=lambda k: own_minimum(sp.widget(k))[0 if across else 1])
    member = sp.widget(i).objectName()
    sizes = list(before)
    j = shown[(shown.index(i) + 1) % len(shown)]
    sizes[j] += sizes[i]
    sizes[i] = 0
    sp.setSizes(sizes)
    ok, took = wait_settled()
    need2, room2, fits2 = fit_state(name)
    note("INFO %s, %s folded by the splitter: need %d of room %d, %s" % (
        how, member, need2, room2, describe(name)))
    check_fit("%s, %s folded by the splitter" % (how, member), name)
    sp.setSizes(before)
    ok, took = wait_settled()
    need3, room3, fits3 = fit_state(name)
    note("INFO %s, %s unfolded by the splitter: need %d of room %d, %s" % (
        how, member, need3, room3, describe(name)))
    check("%s, %s unfolded by the splitter: no two shown docks' contents overlap"
          % (how, member), overlaps() == [], overlaps())
    check_fit("%s, %s unfolded by the splitter" % (how, member), name)


def fold_unfold_bottom():
    fold_unfold_yielded("OverlayBottom", "a narrow window")


def fold_unfold_left():
    """The left overlay at a height where folding its largest member makes the
    rest fit and unfolding it does not (the short window leaves 73 px, under
    what even two of its members need)"""
    sp = overlay_splitter("OverlayLeft")
    resize_window(START["window"][0], 700)
    wait_settled()
    need, room, fits = fit_state("OverlayLeft")
    big = max(own_minimum(sp.widget(k))[1] for k in range(sp.count()) if sp.widget(k).isVisible())
    target = need - big // 2
    for _ in range(3):
        need, room, fits = fit_state("OverlayLeft")
        if abs(room - target) <= 2:
            break
        resize_window(START["window"][0], mw().height() + (target - room))
        wait_settled()
    note("INFO the left overlay at need %d of room %d (the largest member's minimum %d)"
         % (need, room, big))
    fold_unfold_yielded("OverlayLeft", "a window %d px high" % mw().height())
    resize_window(*START["window"])
    wait_settled()


def yielding():
    return dock().minimumWidth() <= 1


def across_the_threshold():
    """Small steps of the window's width down across where the members stop
    fitting and back up. The members' minimums are read at each step, as the
    overlay reads them (a content's minimum can move: the Transaction log's
    594 to 685 from run to run on Windows), and the yield must be on exactly
    while the splitter is narrower than they need -- so it switches once at
    each crossing and never back and forth"""
    sp = overlay_splitter("OverlayBottom")
    resize_window(START["window"][0], 700)
    wait_settled()
    need, room, _ = fit_state("OverlayBottom")
    edge = mw().width() - sp.width()
    threshold = need + edge
    states = []
    for width in (threshold + 9, threshold + 3, threshold + 1, threshold - 1, threshold - 3,
                  threshold - 9, threshold - 3, threshold - 1, threshold + 1, threshold + 3,
                  threshold + 9):
        resize_window(width, 700)
        wait_settled(4.0)
        need, room, fits = fit_state("OverlayBottom")
        states.append((width, room, need, yielding()))
    note("INFO across the threshold (window %d): (window, room, need, yielding) %s"
         % (threshold, states))
    wrong = [s for s in states if s[3] != (s[1] < s[2])]
    check("across the threshold: yielding exactly while the splitter is narrower than "
          "the members need, read at each step", wrong == [], (wrong, states))
    crossings = sum(1 for a, b in zip(states, states[1:]) if (a[1] < a[2]) != (b[1] < b[2]))
    switches = sum(1 for a, b in zip(states, states[1:]) if a[3] != b[3])
    check("... switching once at each crossing, not back and forth",
          switches == crossings and crossings >= 2, (switches, crossings))


def moving_minimum():
    """A member's content whose minimum grows past the room while the window
    stays as it is -- its rows, its fonts -- is followed: the members yield,
    and when it shrinks back they have their minimums again"""
    resize_window(*START["window"])
    wait_settled()
    sp = overlay_splitter("OverlayBottom")
    content = dock().widget()
    need, room, fits = fit_state("OverlayBottom")
    if not fits:
        note("INFO a moving minimum: the window does not hold the members to begin with "
             "(%d of %d); not measured" % (need, room))
        return
    old = content.minimumWidth()
    # Windows' range of the Transaction log's minimum (594 to 685, from run to
    # run, g1pro): each is held where it fits -- the fresh read decides, not
    # a value pinned when it last yielded
    for value in (594, 685):
        content.setMinimumWidth(value)
        wait_settled()
        n, r, f = fit_state("OverlayBottom")
        check("the content's minimum at %d: %s, as %d of %d says"
              % (value, "held whole" if f else "yielding", n, r),
              yielding() == (not f), (n, r, yielding()))
    content.setMinimumWidth(old)
    wait_settled()
    need, room, fits = fit_state("OverlayBottom")
    grown = own_minimum(dock())[0] + (room - need) + 40
    content.setMinimumWidth(grown)
    ok, took = wait_settled()
    need2, room2, fits2 = fit_state("OverlayBottom")
    check("a content's minimum grown past the room, the window as it was: the members yield",
          not fits2 and yielding() and members_in_slots("OverlayBottom") == [],
          (need2, room2, yielding(), members_in_slots("OverlayBottom")))
    # shrunk to just inside the room, no resize: the members get their own
    # minimums back -- and the slots they had while yielding must take them
    # (g1pro's r2: restored at a room it fit, then 74 px over the Animation)
    content.setMinimumWidth(own_minimum(dock())[0] - (need2 - room2) - 10)
    ok, took = wait_settled()
    need4, room4, fits4 = fit_state("OverlayBottom")
    check("shrunk to just inside the room: the members have their own minimums again, "
          "each inside its slot, nothing overlapping",
          fits4 and not yielding() and members_in_slots("OverlayBottom") == []
          and overlaps() == [],
          (need4, room4, yielding(), members_in_slots("OverlayBottom"), overlaps()))
    content.setMinimumWidth(old)
    ok, took = wait_settled()
    need3, room3, fits3 = fit_state("OverlayBottom")
    check("... shrunk back: the members have their own minimums again, nothing overlapping",
          fits3 and not yielding() and overlaps() == [],
          (need3, room3, yielding(), overlaps()))


def widen():
    resize_window(*START["window"])


def after_widen():
    ok, took = wait_settled()
    note("INFO widened again (settled %s, %s s): %s" % (ok, took, describe("OverlayBottom")))
    sp = splitter()
    check_fit("widened again", "OverlayBottom")
    # (Not the start's slots: QSplitter does not give those back after a
    # narrowing, yield or no yield -- [147, 579, 428, 44] from [169, 579, 406,
    # 44] under Xvfb both with the yield and on 9c4c13902f without it.)
    check("widened again: no two shown docks' contents overlap", overlaps() == [], overlaps())


# The same for a left overlay, whose members are stacked: a short window
def short():
    # short enough that the left overlay cannot hold its members' minimums,
    # not so short that it has no room at all (420 left it 0 high)
    resize_window(START["window"][0], 540)


def after_short():
    ok, took = wait_settled()
    note("INFO short window (settled %s, %s s): %s" % (ok, took, describe("OverlayLeft")))
    left = overlay_splitter("OverlayLeft")
    check("a short window: the left overlay is there, cramped",
          left is not None and left.isVisible() and left.height() > 0, describe("OverlayLeft"))
    check("a short window: no two shown docks' contents overlap", overlaps() == [], overlaps())
    check("a short window: each left member lies within its slot",
          members_in_slots("OverlayLeft") == [], members_in_slots("OverlayLeft"))
    check_fit("a short window", "OverlayLeft")
    resize_window(*START["window"])


def not_overlaid():
    wait_settled()
    FreeCADGui.runCommand("Std_DockOverlayAll")


def control():
    d = dock()
    if not d.toggleViewAction().isChecked():
        d.toggleViewAction().trigger()
        settle()
    d.toggleViewAction().trigger()


def after_control():
    d = dock()
    check("not overlaid, the toggle action closes the dock (the control)",
          bottom() is None or slot() is None,
          (d.toggleViewAction().isChecked(), d.isVisible(), slot()))
    check("and it is closed", not d.isVisible() and not d.toggleViewAction().isChecked(),
          (d.toggleViewAction().isChecked(), d.isVisible()))
    # Docked, a dock's layout imposes the minimum it needs there (its title
    # bar included: the Selection view 210 x 108 docked, 210 x 63 overlaid),
    # so it is compared with no overlay's value: its own constraint back, and
    # not the yielded 1 x 1
    changed = {n: (c, CONSTRAINT_BEFORE.get(n)) for n, c in constraints().items()
               if n in CONSTRAINT_BEFORE and c != CONSTRAINT_BEFORE[n]}
    changed.update({n: m for n, m in minimums().items() if m == (1, 1)})
    check("overlays off: every dock has its own layout constraint back, its minimum not yielded",
          changed == {}, changed)


def finish():
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


def advance():
    # not past a Panels pick that has yet to act or fail for good
    if PENDING["pick"]:
        if time.monotonic() - PENDING["since"] < 10.0:
            QtCore.QTimer.singleShot(200, advance)
            return
        note("INFO the Panels pick did not finish within 10 s; the steps go on")
        PENDING["pick"] = False
    if not STEPS:
        finish()
        return
    step = STEPS.pop(0)
    try:
        step()
    except Exception:
        note("ABORT in %s: %s" % (step.__name__, traceback.format_exc().replace("\n", " | ")))
        STEPS[:] = []
    QtCore.QTimer.singleShot(1500, advance)


STEPS[:] = [start, at_start, close_by_action, after_close_by_action, reopen_by_action,
            after_reopen_by_action, by_panels, after_close_by_panels, by_panels,
            after_reopen_by_panels, fold_by_splitter, after_fold_by_splitter, unfold_by_splitter,
            after_unfold_by_splitter, narrow, after_narrow, fold_unfold_bottom, across_the_threshold, moving_minimum,
            widen,
            after_widen, short, after_short, fold_unfold_left, not_overlaid, control, after_control]
QtCore.QTimer.singleShot(3000, advance)
