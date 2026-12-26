/* Tells of every Python object freed by a thread that does not hold Python's
 * lock. Preloaded into FreeCAD (docs/Testing.md, "Python objects freed without
 * Python's lock").
 *
 * A C++ object that keeps a Python one lets go of it as it goes, and it may go
 * from the event queue or with an undo step, with no Python call around it. Let
 * go of without the lock, that is a crash or, most often, nothing: a test that
 * waits for the crash passes by luck. Here every such free is counted, and told
 * on stderr with where it came from:
 *
 *     FREED WITHOUT LOCK: SheetViewPy
 *     <the callers>
 *     END
 *
 * It stands in for _Py_Dealloc(), which Py_DECREF calls as the last reference
 * goes. What libpython frees within itself is bound to its own and not seen, nor
 * is a reference let go of without the lock that is not the last one.
 */
#define _GNU_SOURCE
#include <Python.h>

#include <dlfcn.h>
#include <execinfo.h>
#include <stdio.h>
#include <string.h>

#define KEPT 64

static int count;
static char names[KEPT][80];
static __thread int telling;

/* for a test, by ctypes: how many so far, and the type of the i-th */
int fc_unlocked_frees(void)
{
    return count;
}

const char* fc_unlocked_free(int i)
{
    return i >= 0 && i < count && i < KEPT ? names[i] : "";
}

void _Py_Dealloc(PyObject* op)
{
    static void (*dealloc)(PyObject*);
    static int (*initialized)(void);
    static int (*locked)(void);
    /* Looked up here and not linked: what starts the program -- a shell -- has
     * this in front of it as well, and no Python */
    if (!dealloc) {
        initialized = (int (*)(void))dlsym(RTLD_DEFAULT, "Py_IsInitialized");
        locked = (int (*)(void))dlsym(RTLD_DEFAULT, "PyGILState_Check");
        dealloc = (void (*)(PyObject*))dlsym(RTLD_NEXT, "_Py_Dealloc");
    }
    if (!telling && initialized() && !locked()) {
        void* callers[16];
        int n;
        telling = 1;
        if (count < KEPT) {
            strncpy(names[count], Py_TYPE(op)->tp_name, sizeof(names[0]) - 1);
        }
        ++count;
        dprintf(2, "FREED WITHOUT LOCK: %s\n", Py_TYPE(op)->tp_name);
        n = backtrace(callers, 16);
        backtrace_symbols_fd(callers + 1, n - 1, 2);
        dprintf(2, "END\n");
        telling = 0;
    }
    dealloc(op);
}
