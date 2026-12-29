# SPDX-License-Identifier: LGPL-2.1-or-later

"""Names, choices, formulas and numbers in the form of a solver's or mesher's own file

A name is written in the signs the format has for one. What has a meaning to the program, a
choice, a formula, a list of numbers, is written as it is, or the object and the property are
named that have to be changed.
"""

__title__ = "Texts for the input files of solvers and meshers"
__url__ = "https://www.freecad.org"

## \addtogroup FEM
#  @{

import re
import unicodedata

import FreeCAD

_NUMBER = r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eEdD][+-]?[0-9]+)?"


class TextError(ValueError):
    """A text of an object cannot be written, it says which and why"""


def _refuse(obj, what, why):
    raise TextError(f"{obj.Label} ({obj.Name}), {what}: {why}")


def _is_control(sign):
    # line and paragraph separators end a line for some readers too
    return unicodedata.category(sign) in ("Cc", "Zl", "Zp")


def in_quotes(obj, what, text, quote):
    """A text with a meaning, between two of quote"""

    if any(_is_control(sign) for sign in text):
        _refuse(obj, what, "a line end or another control character cannot be written")
    if quote in text:
        _refuse(obj, what, f"the sign {quote} cannot be written")
    return text


def choice(obj, what, known, older=None):
    """The value of a list of choices, one of the known ones. older: choices of earlier versions and today's for them"""

    value = getattr(obj, what)
    known = tuple(known)
    if older and value in older:
        FreeCAD.Console.PrintMessage(
            f"{obj.Label} ({obj.Name}), {what}: '{value}' of an earlier version is taken as "
            f"'{older[value]}'\n"
        )
        return older[value]
    if value not in known:
        _refuse(obj, what, f"'{value}' is none of {', '.join(known)}")
    return value


def one_line(text):
    """A name on one line: a line end in it becomes a space"""

    return "".join(" " if _is_control(sign) else sign for sign in text)


def elements(obj, names=None):
    """Names of elements an object refers to, as Face3 or Part.Face3: those given, or the
    first of its references"""

    if names is None:
        names = obj.References[0][1] if obj.References else ()
    for name in names:
        # an object as a whole has none
        if name and not re.fullmatch(r"(\w+\.)*(Solid|Face|Edge|Vertex)[0-9]+", name):
            _refuse(obj, "References", f"'{one_line(name)}' is no element")
    return names


def in_parameter(obj, what):
    """The value of a parameter in a line of CalculiX: a comma begins the next one"""

    return in_quotes(obj, what, getattr(obj, what), ",")


def numbers(obj, what, line=None):
    """A line of numbers: 0.0, 1.5. A place between two commas may be empty, the solver has a
    value of its own for it. line: one of a list of texts"""

    if line is None:
        line = getattr(obj, what)
    for number in re.split("[, \t]", line):
        if number and not re.fullmatch(_NUMBER, number):
            _refuse(obj, what, f"'{one_line(line)}' is no list of numbers")
    return line


def number_lines(obj, what):
    """A list of texts, each a line of numbers"""

    return [numbers(obj, what, line) for line in getattr(obj, what)]


# -------------------------------------------------------------------------------------------
# Elmer. These signs have a meaning of their own in its format

_ELMER_SIGNS = "$#!"

# What a formula of MATC is made of: its mathematics, conditions and tx, the variable
MATC_NAMES = frozenset("""
    abs acos asin atan atan2 ceil cos cosh exp floor ln log max min mod pow sin sinh sqrt
    sum tan tanh
    det diag eig eye hesse inv jacob lud ones rand resize size trace vector where zeros
    pi true false
    if then else for while begin end
    tx
    """.split())


def elmer_name(text):
    """A name in quotes, without the signs that have a meaning in Elmer's format"""

    text = one_line(text).replace('"', "'")
    return "".join("_" if sign in _ELMER_SIGNS else sign for sign in text)


class ElmerVariable(str):
    """A value that depends on another, checked: it is written without quotes"""


def elmer_string(what, text):
    """Any text between quotes, on its way into the file"""

    if not isinstance(text, ElmerVariable) and any(
        _is_control(sign) or sign in _ELMER_SIGNS or sign == '"' for sign in text
    ):
        raise TextError(f"{what}: '{one_line(text)}' cannot be written")
    return text


def elmer_text(obj, what):
    """A text with a meaning to Elmer, a variable's name"""

    text = getattr(obj, what)
    try:
        return elmer_string(what, text)
    except TextError:
        _refuse(obj, what, f"'{one_line(text)}' cannot be written")


def _matc_problem(text):
    for sign in text:
        if _is_control(sign) or sign in _ELMER_SIGNS or sign in '"@\\':
            return f"the sign {sign!r} cannot be used in a formula"
    known = set(MATC_NAMES)
    depth = 0
    begins = True  # of a statement that is always run
    tokens = re.findall(
        r"(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eEdD][+-]?[0-9]+)?|[^\W0-9][\w.`]*|==|\S", text
    )
    for i, token in enumerate(tokens):
        if re.match(r"[^\W0-9]|[.`][^\W0-9]", token):
            follows = tokens[i + 1] if i + 1 < len(tokens) else ""
            if begins and depth == 0 and follows == "=" and token not in MATC_NAMES:
                known.add(token)
            elif token not in known:
                return f"'{token}' is not known in a formula"
        elif token in "([{":
            depth += 1
        elif token in ")]}":
            depth -= 1
        elif token == "`":
            return "the sign '`' cannot be used in a formula"
        begins = token == ";"
    return ""


_VARIABLE = r'(?:"[\w .:\[\]-]+"|[\w .:\[\]-]+)'
_DEPENDS = rf"Variable\s+{_VARIABLE}(?:\s*,\s*{_VARIABLE})*\s*;?\s*Real\b"
_MATC = re.compile(rf'{_DEPENDS}\s+MATC\s+"(?P<formula>[^"]*)"\s*', re.IGNORECASE)
_TABLE = re.compile(
    rf"{_DEPENDS}(?:\s+(?:cubic|monotone|linear))?[\s;]+{_NUMBER}(?:[\s;]+{_NUMBER})*[\s;]+End\s*",
    re.IGNORECASE,
)


def elmer_formula(obj, what):
    """A value that depends on another: a formula of MATC or a table of numbers"""

    text = getattr(obj, what)
    if any(_is_control(sign) for sign in text):
        _refuse(obj, what, "a line end or another control character cannot be written")
    if not text.startswith("Variable"):
        # written between quotes
        return elmer_text(obj, what)
    matc = _MATC.fullmatch(text)
    if matc:
        problem = _matc_problem(matc["formula"])
        if problem:
            _refuse(obj, what, problem)
    elif not _TABLE.fullmatch(text):
        _refuse(
            obj,
            what,
            'only a formula (Variable ...; Real MATC "...") or a table of numbers '
            "(Variable ...; Real; 0 1; 2 3; End) can be written",
        )
    return ElmerVariable(text)


##  @}
