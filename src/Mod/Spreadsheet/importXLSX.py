#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ***************************************************************************
# *   Copyright (c) 2016 Ulrich Brammer <ulrich1a@users.sourceforge.net>    *
# *                                                                         *
# *   This program is free software; you can redistribute it and/or modify  *
# *   it under the terms of the GNU General Public License (GPL)            *
# *   as published by the Free Software Foundation; either version 2 of     *
# *   the License, or (at your option) any later version.                   *
# *   for detail see the LICENCE text file.                                 *
# *                                                                         *
# *   FreeCAD is distributed in the hope that it will be useful,            *
# *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
# *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
# *   GNU Library General Public License for more details.                  *
# *                                                                         *
# *   You should have received a copy of the GNU Library General Public     *
# *   License along with FreeCAD; if not, write to the Free Software        *
# *   Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  *
# *   USA                                                                   *
# ***************************************************************************/


__title__ = "FreeCAD Spreadsheet Workbench - XLSX importer"
__author__ = "Ulrich Brammer <ulrich1a@users.sourceforge.net>"
__url__ = ["https://www.freecad.org"]

"""
This library imports an Excel-XLSX-file into FreeCAD.

Version 1.1, Nov. 2016:
Changed parser, adds rad-unit to trigonometric functions in order
to give the same result in FreeCAD.
Added factor to arcus-function in order to give the same result in FreeCAD
Added support for celltype "inlineStr"

Version 1.0:
It uses a minimal parser, in order to translate the IF-function into
the different FreeCAD version.
The other function-names are translated by search and replace.
Features:
- Imports tables defined inside Excel-document
- Set alias definitions
- Translate formulas known by FreeCAD. (see tokenDic as by version 1.1)
- set cross table references
- strings are imported
- references to cells with strings are working

known issues:
- units are not imported
- string support is minimal, the same as in FreeCAD
"""


import os
import posixpath
import re
import zipfile
import xml.dom.minidom
import FreeCAD as App

try:
    import FreeCADGui
except ValueError:
    gui = False
else:
    gui = True

if open.__module__ in ["__builtin__", "io"]:
    pythonopen = open


# The sepToken structure is used in the tokenizer functions isKey and
# getNextToken.
# sepToken defines a search tree for separator tokens with length of 1 to 3 characters
# it is also used as a list of separators between other tokens.
sepToken = {
    "(": None,
    "=": None,
    "<": "branchLower",
    ">": "branchHigher",
    ")": None,
    #  '"':None,
    #  ';':None,
    " ": None,
    ",": None,  # Separator on lists
    "!": None,  # Connector to cells on other Sheets
    "+": None,
    "-": None,
    "*": None,
    "/": None,
    "^": None,
}

branchLower = {">": None, "=": None}

branchHigher = {"=": None}


# Needed to get a reference from a string to a dict
treeDict = {"branchLower": branchLower, "branchHigher": branchHigher}

# The tokenDic is used in parseExpr.
# The tokenDic contains the following information:
# levelchange: -1: tree down, 0, +1: tree up
# replacement token
# function-state: needed to do something special in the parser
#     0 = normal, 1 = the pi-case, 2 = angle-function,
#     3 = IF-function, 4 = IF-truecase, 5 IF-falsecase


tokenDic = {
    "(": (1, "(", 0),
    "=": (0, "==", 0),
    "<>": (0, "!=", 0),
    ">=": (0, ">=", 0),
    "<=": (0, "<=", 0),
    "<": (0, "<", 0),
    ">": (0, ">", 0),
    ",": (0, ",", 0),
    ")": (-1, ")", 0),
    "!": (0, ".", 0),  # Connector to cells on other Sheets
    #  '"'  :( 2 ,'',  0),
    "+": (0, "+", 0),
    "-": (0, "-", 0),
    "*": (0, "*", 0),
    "/": (0, "/", 0),
    "^": (0, "^", 0),
    "IF": (0, "", 3),
    "ABS": (0, "abs", 0),
    "ACOS": (0, "pi/180deg*acos", 0),
    "ASIN": (0, "pi/180deg*asin", 0),
    "ATAN": (0, "pi/180deg*atan", 0),
    "ATAN2": (0, "pi/180deg*atan2", 0),
    "COS": (0, "cos", 2),
    "COSH": (0, "cosh", 2),
    "EXP": (0, "exp", 0),
    "LOG": (0, "log", 0),
    "LOG10": (0, "log10", 0),
    "MOD": (0, "mod", 0),
    "POWER": (0, "pow", 0),
    "SIN": (0, "sin", 2),
    "SINH": (0, "sinh", 2),
    "SQRT": (0, "sqrt", 0),
    "TAN": (0, "tan", 2),
    "TANH": (0, "tanh", 2),
    "AVERAGE": (0, "average", 0),
    "COUNT": (0, "count", 0),
    "MAX": (0, "max", 0),
    "MIN": (0, "min", 0),
    "STDEVA": (0, "stddev", 0),
    "SUM": (0, "sum", 0),
    "PI": (0, "pi", 1),
    "_xlfn.CEILING.MATH": (0, "ceil", 0),
    "_xlfn.FLOOR.MATH": (0, "floor", 0),
}


class exprNode(object):
    """This defines a tree class for expression parsing.
    A tree is built, to step down into the levels of the expression."""

    def __init__(self, parent, state, actIndex):
        self.state = state  # see comment: State used for Angle-functions and IF-function
        self.parent = parent  # Parent tree node
        self.lIndex = actIndex  # Index to the list of tokens
        self.result = ""


class FormulaTranslator(object):
    """This class translates a cell-formula from Excel to FreeCAD."""

    def __init__(self):
        self.tokenList = ["="]

    def translateForm(self, actExpr):
        self.getNextToken(actExpr)
        # print("tokenList: ", self.tokenList)
        self.resultTree = exprNode(None, 0, 1)
        self.resultTree.result = self.tokenList[0]
        self.parseExpr(self.resultTree)
        # print('parseResult: ', self.resultTree.result)
        return self.resultTree.result

    def getNextToken(self, theExpr):
        """This is the recursive tokenizer for an excel formula.
        It appends all identified tokens to self.tokenList."""
        # print('next Token theExpr: ', theExpr)
        # print('actTList: ', self.tokenList)
        tokenComplete = False
        keyToken = False
        if len(theExpr) > 0:
            theTok = theExpr[0]
            theExpr = theExpr[1:]
            if theTok in sepToken:
                keyToken = True
                branch = sepToken[theTok]
                while branch:
                    # print(branch, ' theExpr[0]: ',theExpr[0])
                    if theExpr[0] in treeDict[branch]:
                        branch = treeDict[branch][theExpr[0]]
                        theTok = theTok + theExpr[0]
                        theExpr = theExpr[1:]
                    else:
                        branch = None
                tokenComplete = True
                self.tokenList.append(theTok)
                self.getNextToken(theExpr)
            else:
                if len(theExpr) > 0:
                    while not tokenComplete:
                        if not self.isKey(theExpr):
                            theTok = theTok + theExpr[0]
                            theExpr = theExpr[1:]
                            if len(theExpr) == 0:
                                tokenComplete = True
                        else:
                            tokenComplete = True
                self.tokenList.append(theTok)
                self.getNextToken(theExpr)

    def isKey(self, theExpr):
        # print('look up: ', theExpr)
        keyToken = False
        lenExpr = len(theExpr)
        if theExpr[0] in sepToken:
            branch = sepToken[theExpr[0]]

            if branch is None:
                keyToken = True
            else:
                # print('There is a branch. look up: ', theExpr[1])
                if (lenExpr > 1) and (theExpr[1] in treeDict[branch]):
                    branch = treeDict[branch][theExpr[0]]
                    if branch is None:
                        keyToken = True
                    else:
                        if (lenExpr > 2) and (theExpr[2] in treeDict[branch]):
                            keyToken = True
                else:
                    keyToken = True
        return keyToken

    def parseExpr(self, treeNode):
        token = self.tokenList[treeNode.lIndex]
        treeNode.lIndex += 1
        if token in tokenDic:
            lChange, newToken, funcState = tokenDic[token]
        else:
            lChange = 0
            newToken = token
            funcState = 0
        # print('treeNode.state: ', treeNode.state, ' my.index: ', treeNode.lIndex-1, ' ', token, ' fState: ', funcState)

        if token == ",":
            if treeNode.state == 4:
                newToken = ":"
                treeNode.state = 6
            if treeNode.state == 3:
                newToken = "?"
                treeNode.state = 4

        if funcState == 3:
            funcState = 0
            newNode = exprNode(treeNode, 3, treeNode.lIndex)
            self.parseIF(newNode)
        else:
            treeNode.result = treeNode.result + newToken

        if funcState == 2:
            funcState = 0
            newNode = exprNode(treeNode, 2, treeNode.lIndex)
            self.parseAngle(newNode)
            treeNode.result = treeNode.result + ")"
        elif funcState == 1:
            treeNode.lIndex += 2  # do skip the 2 parentheses of the PI()

        if lChange == -1:
            # print 'state: ', treeNode.state, 'parent.result: ', treeNode.parent.result, ' mine: ', treeNode.result
            treeNode.parent.result = treeNode.parent.result + treeNode.result
            treeNode.parent.lIndex = treeNode.lIndex
            # print('Go one level up, state: ', treeNode.state)
            if treeNode.state < 2:
                # print(' Look up more token above')
                if treeNode.lIndex < len(self.tokenList):
                    self.parseExpr(treeNode.parent)

        elif lChange == 1:
            # print('Go one level down')
            newNode = exprNode(treeNode, 1, treeNode.lIndex)
            self.parseExpr(newNode)
            treeNode.lIndex = newNode.lIndex
        else:
            if treeNode.lIndex < len(self.tokenList):
                # print('parse to the end')
                self.parseExpr(treeNode)

    def parseIF(self, treeNode):
        # print('IF state: ', treeNode.state)
        treeNode.result = treeNode.result + "("
        treeNode.lIndex += 1
        self.parseExpr(treeNode)
        # print('IF result: ', treeNode.result)
        return

    def parseAngle(self, treeNode):
        # print('Angle state: ', treeNode.state)
        treeNode.result = treeNode.result + "(1rad*("
        treeNode.lIndex += 1
        self.parseExpr(treeNode)
        # print('angle result: ', treeNode.result)


def getText(nodelist):
    rc = []
    for node in nodelist:
        if node.nodeType == node.TEXT_NODE:
            rc.append(node.data)
        return "".join(rc)


def _allText(element):
    """the text of every <t> under element, but not phonetic runs (<rPh>)"""
    parts = []
    for t in element.getElementsByTagName("t"):
        parent = t.parentNode
        if parent is not None and parent.nodeName == "rPh":
            continue
        parts.append("".join(n.data for n in t.childNodes if n.nodeType == n.TEXT_NODE))
    return "".join(parts)


def _warn(text):
    App.Console.PrintWarning("XLSX import: " + text + "\n")


# 'Sheet name'!  or  Sheet1!  in a formula (register 816)
_quotedSheet = re.compile(r"'((?:[^']|'')+)'!")
_plainSheet = re.compile(r"(?<![\w.'])([A-Za-z_][\w.]*)!")
_stringLiteral = re.compile(r'"((?:[^"]|"")*)"')
_identifier = re.compile(r"(?<![\w.<>!$])([A-Za-z_][\w.]*)(?![\w(!])")


class _Book(object):
    """What the importer knows of the workbook while translating its formulas."""

    def __init__(self):
        self.sheets = []  # (name, sheet object, worksheet path in the zip)
        self.labels = {}  # Excel sheet name -> FreeCAD label
        self.names = {}  # defined name (lower case) -> (Excel sheet name, alias)
        self.strings = []
        self.formulas = []  # (sheet, ref, formula, cached value, cell type)

    def translate(self, formula, sheetName):
        """Excel formula -> FreeCAD expression text (starting with '=')"""
        held = []

        def hold(text):
            held.append(text)
            return "\x01%d\x01" % (len(held) - 1)

        def literal(m):
            return hold("<<" + m.group(1).replace('""', '"') + ">>")

        def quoted(m):
            name = m.group(1).replace("''", "'")
            return hold("<<" + self.labels.get(name, name) + ">>") + "!"

        def plain(m):
            name = m.group(1)
            if name not in self.labels:
                return m.group(0)
            return hold("<<" + self.labels[name] + ">>") + "!"

        def name(m):
            found = self.names.get(m.group(1).lower())
            if not found or found[0] == sheetName:
                return m.group(0)
            return hold("<<" + self.labels.get(found[0], found[0]) + ">>." + found[1])

        text = _stringLiteral.sub(literal, formula)
        text = _quotedSheet.sub(quoted, text)
        text = _plainSheet.sub(plain, text)
        text = _identifier.sub(name, text)
        result = FormulaTranslator().translateForm(text)
        for i, piece in enumerate(held):
            result = result.replace("\x01%d\x01" % i, piece)
        return result


def _cachedContent(value, cellType):
    """Excel's value of a cell as sheet content"""
    if cellType == "b":
        return "=True" if value.strip() in ("1", "true", "TRUE") else "=False"
    if cellType in ("n", ""):
        return value
    return "'" + value  # text: str, s, e (an error), d (an ISO date), inlineStr


def handleWorkSheet(theDom, actSheet, strList, book=None, sheetName=None):
    rows = theDom.getElementsByTagName("row")
    for row in rows:
        handleCells(row.getElementsByTagName("c"), actSheet, strList, book, sheetName)
    # merged ranges (register 819)
    for merge in theDom.getElementsByTagName("mergeCell"):
        ref = merge.getAttribute("ref")
        try:
            actSheet.mergeCells(ref)
        except Exception as e:
            _warn("%s: the merged range %s is not merged: %s" % (actSheet.Label, ref, e))


def handleCells(cellList, actCellSheet, sList, book=None, sheetName=None):
    book = book or _Book()
    for cell in cellList:
        ref = cell.getAttribute("r")
        cellType = cell.getAttribute("t") or "n"
        values = cell.getElementsByTagName("v")
        value = getText(values[0].childNodes) if values and values[0].childNodes else None
        formulas = cell.getElementsByTagName("f")
        formula = getText(formulas[0].childNodes) if formulas and formulas[0].childNodes else None

        if formula:
            text = book.translate(formula, sheetName)
            actCellSheet.set(ref, text)
            book.formulas.append((actCellSheet, ref, formula, value, cellType))
        elif cellType == "inlineStr":
            inline = cell.getElementsByTagName("is")
            if inline:
                actCellSheet.set(ref, "'" + _allText(inline[0]))
        elif value is None:
            continue
        elif cellType == "s":
            actCellSheet.set(ref, "'" + sList[int(value)])
        else:
            actCellSheet.set(ref, _cachedContent(value, cellType))


def _keepExcelsValues(book):
    """A formula that did not translate -- kept as text, or failing where Excel
    had a value -- takes Excel's value, and the user is told (register 817)."""
    for sheet, ref, formula, value, cellType in book.formulas:
        content = sheet.getContents(ref)
        computed = getattr(sheet, ref, None)
        # a formula that cannot be read is given as typed, and is its own value
        # (register 821); a text would have a quote before its '='
        unreadable = content.startswith("=") and computed == content
        failed = (
            unreadable
            or content.startswith("'")
            or (isinstance(computed, str) and computed.startswith("ERR:") and cellType != "e")
        )
        if not failed:
            continue
        if value is None:
            _warn(
                "%s.%s: the formula =%s has no FreeCAD form and no value saved; "
                "it is kept as text" % (sheet.Label, ref, formula)
            )
            continue
        sheet.set(ref, _cachedContent(value, cellType))
        _warn(
            "%s.%s: the formula =%s has no FreeCAD form; Excel's value %s is kept"
            % (sheet.Label, ref, formula, value)
        )


def handleWorkBook(theBook, sheetDict, Doc, rels=None, book=None):
    """Adds a sheet per Excel sheet, labelled with its name (register 816),
    found through its r:id (register 814); then the defined names that name
    one cell become aliases (register 815)."""
    book = book or _Book()
    rns = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    for sheet in theBook.getElementsByTagName("sheet"):
        sheetName = sheet.getAttribute("name")
        rid = sheet.getAttributeNS(rns, "id") or sheet.getAttribute("r:id")
        path = (rels or {}).get(rid)
        if not path:
            path = "xl/worksheets/sheet" + sheet.getAttribute("sheetId") + ".xml"
        obj = Doc.addObject("Spreadsheet::Sheet", sheetName)
        obj.Label = sheetName
        book.labels[sheetName] = obj.Label
        book.sheets.append((sheetName, obj, path))
        sheetDict[sheetName] = (obj, path)

    single = re.compile(r"^(?:'((?:[^']|'')+)'|([^'!]+))!\$?([A-Za-z]+)\$?([0-9]+)$")
    for theAlias in theBook.getElementsByTagName("definedName"):
        aliasName = theAlias.getAttribute("name")
        aliasRef = (getText(theAlias.childNodes) or "").strip().lstrip("=")
        if aliasName.startswith("_xlnm."):
            continue  # Excel's own: print area, filter range
        m = single.match(aliasRef)
        if not m:
            _warn("the name '%s' (%s) is not one cell; it is not imported" % (aliasName, aliasRef))
            continue
        sheetName = m.group(1).replace("''", "'") if m.group(1) else m.group(2)
        if sheetName not in sheetDict:
            _warn("the name '%s' (%s) names no sheet of the book" % (aliasName, aliasRef))
            continue
        try:
            sheetDict[sheetName][0].setAlias((m.group(3) + m.group(4)).upper(), aliasName)
        except Exception as e:
            _warn("the name '%s' (%s) is not imported: %s" % (aliasName, aliasRef, e))
            continue
        book.names[aliasName.lower()] = (sheetName, aliasName)
    return book


def handleStrings(theStr, sList):
    # one string per <si>, every run of it (rich text) joined
    for si in theStr.getElementsByTagName("si"):
        sList.append(_allText(si))


def _relationships(z):
    """r:id -> path in the zip, from xl/_rels/workbook.xml.rels (register 814)"""
    rels = {}
    if "xl/_rels/workbook.xml.rels" not in z.namelist():
        return rels
    dom = xml.dom.minidom.parse(z.open("xl/_rels/workbook.xml.rels"))
    for rel in dom.getElementsByTagName("Relationship"):
        target = rel.getAttribute("Target")
        if target.startswith("/"):
            path = target[1:]
        else:
            path = posixpath.normpath(posixpath.join("xl", target))
        rels[rel.getAttribute("Id")] = path
    dom.unlink()
    return rels


def _importBook(nameXLSX, theDoc):
    sheetDict = dict()
    stringList = []
    with zipfile.ZipFile(nameXLSX) as z:
        theBook = xml.dom.minidom.parse(z.open("xl/workbook.xml"))
        book = handleWorkBook(theBook, sheetDict, theDoc, _relationships(z))
        theBook.unlink()

        if "xl/sharedStrings.xml" in z.namelist():
            theStrings = xml.dom.minidom.parse(z.open("xl/sharedStrings.xml"))
            handleStrings(theStrings, stringList)
            theStrings.unlink()
        book.strings = stringList

        for sheetName, theSheet, path in book.sheets:
            if path not in z.namelist():
                _warn("the sheet '%s' (%s) is not in the file" % (sheetName, path))
                continue
            myDom = xml.dom.minidom.parse(z.open(path))
            handleWorkSheet(myDom, theSheet, stringList, book, sheetName)
            myDom.unlink()

    # This is needed more than once, otherwise some references are not calculated!
    theDoc.recompute()
    theDoc.recompute()
    theDoc.recompute()
    _keepExcelsValues(book)
    theDoc.recompute()
    return theDoc


def open(nameXLSX):
    if len(nameXLSX) > 0:
        # named after the file (register 820)
        stem = os.path.splitext(os.path.basename(nameXLSX))[0]
        theDoc = App.newDocument(stem, stem)
        return _importBook(nameXLSX, theDoc)


def insert(nameXLSX, docname):
    try:
        theDoc = App.getDocument(docname)
    except NameError:
        theDoc = App.newDocument(docname)
    App.ActiveDocument = theDoc
    _importBook(nameXLSX, theDoc)
