"""What the console said since this was imported, log lines included.

run.log holds what FreeCAD prints, which no log line is (Console().Log); the
log file is written by scripts/gui-test.cmd's runs alone. An observer sees all of
it, on every platform. Import it at the top of a test, before its first view:

    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import console_lines
    ...
    re.findall(r"render readback composite: (.*)", console_lines.text())
"""
import FreeCAD

# (level, text), in the order said; the level is "Log", "Msg", "Wrn", "Err", ...
said = []


class _Observer:
    def __call__(self, notifier, message, level):
        said.append((level, message))


_observer = _Observer()
FreeCAD.Console.AttachObserver(_observer)


def text(level=None):
    """All of it, or what was said at one level"""
    return "".join(m if m.endswith("\n") else m + "\n" for at, m in said
                   if level is None or at == level)
