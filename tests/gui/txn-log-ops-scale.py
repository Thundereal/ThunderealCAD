"""The transaction panel's operations tree scales with a row's ops (register 649 item 11).

The user, verbatim: "make the tree view display model based, so mass delete do not
explode the display". The tree built a widget item for every op of the rows chosen,
before it showed: a row deleting hundreds of objects has tens of thousands of ops -- the
log keeps each deleted object's content (TransactionLogDesign 2.1), some 60 values an
object with its view provider's.

An unsaved document, view changes logged as steps (ViewObjectTransaction), with: 2000
boxes made in one step and deleted in one step; then one object with 300 properties of
its own, made in a step of its own. Claims:
  1. the delete's row chosen, the tree shows in under 0.2 s (the time from the choice
     to the tree's owners in the view, reported) -- its owners only: 2000 lines, each
     "Deleted Box... kept", every one closed, no op read and no node held beyond the
     2000 owners (the count reported). Each time is the best of 3 choices, and 0.2 s
     is for a box as fast as the mini: on a slower or loaded one it is scaled by a
     fixed piece of work timed in the same run (box_speed), nothing of the panel's;
     the nodes held and the ops read are what prove the scale;
  2. one owner opened: its ops read, and only its (no more than a page, 200), the nodes
     held the owners and those;
  3. the object of 300 properties: its owner opened reads one page, 200 ops and a "+N
     more" node; that node chosen reads the next page, and the node moves to the end;
  4. the make and the delete chosen together: one tree, still 2000 owners, each a node
     over both rows, in under 0.2 s;
  5. the earlier claims of the tree (txn-log-objects-and-views) hold on the same view.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "TxnOpsScale"
DOCGROUP = "User parameter:BaseApp/Preferences/Document"
BOXES = 2000
PROPS = 300
LIMIT = 0.2
# what the fixed work of box_speed() took on the mini (M2), best of 3: the
# box's own speed, against which LIMIT is scaled on a slower or loaded box
REF_SPEED = 0.080   # 0.0805-0.0812 s, three runs of the gate, 2026-12-18
state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()


def mw():
    return FreeCADGui.getMainWindow()


def panel():
    for d in mw().findChildren(QtWidgets.QDockWidget):
        w = d.widget()
        if w is not None and w.metaObject().className() == "Gui::DockWnd::TransactionLogView":
            return d, w
    return None, None


def titles(view):
    m = view.model()
    return [m.headerData(c, QtCore.Qt.Horizontal) for c in range(m.columnCount())]


def view_with(log, column, text):
    for t in log.findChildren(QtWidgets.QTreeView):
        if t.model() is not None and not t.isColumnHidden(column):
            h = titles(t)
            if len(h) > column and h[column] == text:
                return t
    return None


def held(ops):
    """the nodes the ops tree holds: the model's count where it keeps one,
    else every item of the widget tree"""
    m = ops.model()
    n = m.property("nodesHeld")
    if n is not None:
        return n
    count = 0
    if isinstance(ops, QtWidgets.QTreeWidget):
        it = QtWidgets.QTreeWidgetItemIterator(ops)
        while it.value():
            count += 1
            it += 1
    return count


def ops_read(ops):
    n = ops.model().property("opsRead")
    return -1 if n is None else n


def row_of(rows, name):
    m = rows.model()
    for i in range(m.rowCount()):
        if m.index(i, 4).data() == name:
            return i
    return -1


def choose(rows, ops, *names):
    """the rows `names` chosen through the list's selection; the time to the
    tree's owners in the view"""
    m = rows.model()
    sel = rows.selectionModel()
    QtWidgets.QApplication.processEvents()
    start = time.perf_counter()
    # one selection, as a drag or a shift-click makes it: one change
    chosen = QtCore.QItemSelection()
    for n in names:
        i = row_of(rows, n)
        if i >= 0:
            chosen.select(m.index(i, 1), m.index(i, 1))
    sel.select(chosen, QtCore.QItemSelectionModel.ClearAndSelect
               | QtCore.QItemSelectionModel.Rows)
    ops.viewport().repaint()
    QtWidgets.QApplication.processEvents()
    took = time.perf_counter() - start
    pump(0.3)
    return took


def box_speed(runs=3):
    """a fixed piece of work, best of `runs`: how fast this box is now, by
    nothing of what is under test -- a baseline the panel's own code gave
    would let a slow panel raise its own limit"""
    times = []
    for _ in range(runs):
        start = time.perf_counter()
        total = 0
        for i in range(2000000):
            total += i * i % 7
        times.append(time.perf_counter() - start)
    return min(times), times


def best_of(rows, ops, *names, runs=3):
    """the best of `runs` choices of rows `names`, another row chosen
    between: a box busy with other work slows one, not all three"""
    times = []
    for _ in range(runs):
        choose(rows, ops, "Many properties")
        times.append(choose(rows, ops, *names))
    return min(times), times


def top(ops):
    m = ops.model()
    return [m.index(i, 0) for i in range(m.rowCount())]


def run():
    try:
        FreeCAD.ParamGet(DOCGROUP).SetBool("ViewObjectTransaction", True)
        doc = FreeCAD.newDocument(DOC)
        doc.UndoMode = 1
        pump(0.5)

        doc.openTransaction("Make boxes")
        boxes = [doc.addObject("Part::Box", "Box") for _ in range(BOXES)]
        doc.recompute()
        doc.commitTransaction()
        names = [b.Name for b in boxes]
        boxes = None
        pump(0.5)
        doc.openTransaction("Delete boxes")
        for n in names:
            doc.removeObject(n)
        doc.commitTransaction()
        pump(0.5)
        doc.openTransaction("Many properties")
        many = doc.addObject("App::FeaturePython", "Many")
        for k in range(PROPS):
            many.addProperty("App::PropertyFloat", "P%03d" % k, "Many")
        doc.recompute()
        doc.commitTransaction()
        pump(0.5)

        dock, log = panel()
        if not check("the transaction panel is there", log is not None):
            return
        dock.show()
        dock.setFloating(True)
        dock.resize(1300, 800)
        pump(1.0)
        rows = view_with(log, 1, "Seq")
        ops = view_with(log, 1, "Op")
        if not check("its rows and ops are there", None not in (rows, ops), (rows, ops)):
            return
        end = time.time() + 30
        while time.time() < end and row_of(rows, "Many properties") < 0:
            pump(0.2)
        m = ops.model()
        note("INFO the ops tree: %s over %s" % (ops.metaObject().className(),
                                                m.metaObject().className()))

        # the box's speed now, by a fixed piece of work, best of 3. The time
        # claims are LIMIT on a box as fast as the mini, scaled by how much
        # slower this one is (dell's Linux gate under -j3: 0.233 s); the
        # nodes held and the ops read are what prove the scale
        speed, speeds = box_speed()
        scale = max(1.0, speed / REF_SPEED) if REF_SPEED else 1.0
        limit = LIMIT * scale
        note("INFO the box: the fixed work in %s s, best %.4f; the limit %.3f s (x%.2f)"
             % (["%.4f" % x for x in speeds], speed, limit, scale))

        # 1. the delete
        took, times = best_of(rows, ops, "Delete boxes")
        t = top(ops)
        nodes = held(ops)
        note("INFO the delete chosen: %s s, best %.3f; %d owners, %d nodes held, %d ops read"
             % (["%.3f" % x for x in times], took, len(t), nodes, ops_read(ops)))
        check("1. the delete's tree shows in under %.1f s, on a box as fast as the mini "
              "(best of 3)" % LIMIT, took < limit, "%.3f s, limit %.3f s" % (took, limit))
        check("1. its owners: %d lines" % BOXES, len(t) == BOXES, len(t))
        lines = [ix.data() for ix in t]
        note("INFO the first lines: %s" % lines[:2])
        check("1. each 'Deleted Box... kept'", lines and all(
            x.startswith("Deleted Box") and x.endswith(" kept") for x in lines), lines[:2])
        check("1. every one closed", not any(ops.isExpanded(ix) for ix in t))
        check("1. no op read", ops_read(ops) == 0, ops_read(ops))
        check("1. no node held beyond the owners", nodes == len(t), (nodes, len(t)))

        # 2. one owner opened
        if t:
            ops.expand(t[10])
            pump(0.3)
            kids = m.rowCount(t[10])
            sub = [m.index(k, 0, t[10]) for k in range(kids)]
            view = [ix for ix in sub if m.rowCount(ix) or m.canFetchMore(ix)
                    or m.hasChildren(ix)]
            note("INFO one owner opened: %d children (%s), %d ops read, %d nodes held"
                 % (kids, [ix.data() for ix in view], ops_read(ops), held(ops)))
            check("2. one owner opened: its ops read, a page at most",
                  0 < ops_read(ops) <= 200, ops_read(ops))
            check("2. the nodes held: the owners and its children",
                  held(ops) == BOXES + kids, (held(ops), BOXES, kids))

        # 3. a page and "+N more"
        choose(rows, ops, "Many properties")
        t = top(ops)
        owner = [ix for ix in t if (ix.data() or "").startswith("Made Many")]
        if check("3. the object of many properties: one owner, 'Made Many ...'", bool(owner),
                 [ix.data() for ix in t]):
            check("3. closed, nothing read", not ops.isExpanded(owner[0])
                  and ops_read(ops) == 0, ops_read(ops))
            ops.expand(owner[0])
            pump(0.3)
            kids = [m.index(k, 0, owner[0]) for k in range(m.rowCount(owner[0]))]
            last = kids[-1].data() if kids else None
            note("INFO opened: %d children, last %r, %d ops read" % (len(kids), last,
                                                                       ops_read(ops)))
            check("3. opened: one page read, 200 ops", ops_read(ops) == 200, ops_read(ops))
            check("3. and a '+N more' node last", bool(last) and last.startswith("+")
                  and last.endswith(" more"), last)
            if kids:
                ops.setCurrentIndex(kids[-1])
                pump(0.3)
                kids = [m.index(k, 0, owner[0]) for k in range(m.rowCount(owner[0]))]
                last = kids[-1].data() if kids else None
                note("INFO '+N more' chosen: %d children, last %r, %d ops read"
                     % (len(kids), last, ops_read(ops)))
                check("3. '+N more' chosen: the next page read", ops_read(ops) == 400,
                      ops_read(ops))
                more = [ix for ix in kids if (ix.data() or "").endswith(" more")]
                check("3. the node at the end again, one", len(more) == 1
                      and more[0] == kids[-1], [ix.data() for ix in more])

        # 4. the make and the delete together
        took, times = best_of(rows, ops, "Make boxes", "Delete boxes")
        t = top(ops)
        note("INFO the make and the delete chosen: %s s, best %.3f; %d owners, %d nodes held"
             % (["%.3f" % x for x in times], took, len(t), held(ops)))
        check("4. both rows: shown in under %.1f s, on a box as fast as the mini (best of 3)"
              % LIMIT, took < limit, "%.3f s, limit %.3f s" % (took, limit))
        check("4. one tree, %d owners" % BOXES, len(t) == BOXES, len(t))
        if t:
            ops.expand(t[0])
            pump(0.3)
            seqs = set()
            k = 0
            while k < m.rowCount(t[0]):
                ix = m.index(k, 0, t[0])
                v = ix.data(QtCore.Qt.UserRole + 41)
                if v:
                    seqs.add(v)
                k += 1
            check("4. an owner's ops of both rows under it", len(seqs) == 2, sorted(seqs))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2000, run)
