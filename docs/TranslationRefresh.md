# Translation refresh

How the translatable texts of this fork are collected again from the code, and how
upstream's translations are taken into the fork's language files. Written 2026-12-30
with the tools; the numbers below were measured that day with Qt 6.11.2 against
upstream FreeCAD `929a297af6`.

The refresh has two halves and they are separate runs:

1. **The English files.** Each module that has a translations folder has one English
   file, `<name>.ts`, with every text the module's code asks for. `updatets.py` writes
   it anew from the code.
2. **The language files.** Each module has `<name>_<language>.ts` files beside it.
   `tsmerge.py` brings them in line with the English file and takes upstream's
   translations into them.

Nothing here talks to Crowdin or to any other service. Upstream's translations are read
from a checkout of upstream on the disk.

## The tools

All are in `src/Tools`, plain Python, and each tells its options with `--help`.

| Tool | What it does |
| --- | --- |
| `updatets.py` | Runs Qt's `lupdate` and `lconvert` for every module and writes the English `.ts`. Finds the modules itself. Stops with an error when something is wrong (below). |
| `tsmerge.py` | Merges upstream's translations into the language files. Never copies a file whole. Writes a report with every run. |
| `tscheck.py` | Says whether a translation is broken against its source text. `tsmerge.py` uses it; run by itself it checks language files, and `--own` lists the fork's own translations. |
| `tslib.py` | Reads a `.ts` file as text, so that a tool can change a few entries and leave every other byte alone. Run by itself it counts what a file holds. |
| `updatecrowdin.py` | Upstream's tool. Its download step copies Crowdin's files over the tree's. Do not use it here: see "Why a merge". |

`tests/scripts/translation_tools_test.py` tests them on tiny files, without FreeCAD
(`python3 tests/scripts/translation_tools_test.py`; in ctest `TranslationTools_tests_run`).

## Step by step

Work in a clean tree, in the build environment (`docs/DevEnvironment.md`), where
`lupdate6`, `lconvert6` and `lrelease6` of Qt 6 are on PATH and the `python3` that runs the
scripts has `cogapp`.

1. See what will be read: `python3 src/Tools/updatets.py --list`. The modules are the
   folders that have a translations folder (`<Mod>/Resources/translations`,
   `<Mod>/Gui/Resources/translations`, and `src/Gui/Language`). The last line names the
   folders of `src/Mod` that have none. That is no error, but a module that should be
   translated and is named there needs its folder first.
2. Write the English files: `python3 src/Tools/updatets.py` (all modules, 13 s), or
   with names for some: `python3 src/Tools/updatets.py Part BIM`. A name is the `.ts`
   name (`Arch`) or the folder (`BIM`). Read the output: per module the number of
   texts, new ones, and how many left the code.
3. Commit the English files by themselves.
4. Get upstream: a checkout of `FreeCAD/FreeCAD` at the commit wanted (a shallow clone
   will do). AddonManager's translations are in upstream's `FreeCAD/AddonManager`
   repository; get that too if they are wanted.
5. Try the merge without writing:
   `python3 src/Tools/tsmerge.py --upstream <dir> --from AddonManager=<dir>/Resources/translations --create-missing --dry-run`
   and read `tsmerge_report.txt`: the counts per file, the files it would make, then
   the lists (below).
6. Run it again without `--dry-run`. The whole tree takes about a minute and a half.
   Three things happen in that one run, so that none can be forgotten:
   - the language files are merged;
   - with `--create-missing`, a language file is made where upstream has one and the
     tree has none, for the languages the program offers (those `src/Gui/Language` has
     a file for) and only where there is a translation to take. Where the module's
     `.qrc` lists its `.qm` files by name, the new file's line is put into that `.qrc`,
     behind the last one of its kind;
   - eight modules keep compiled `.qm` files in the tree (App, AddonManager, BIM, Draft,
     Help, Inspection, OpenSCAD, Tux). For those the `.qm` of every changed or made file
     is made again with `lrelease`, into the same place. The other modules compile
     their `.ts` files when FreeCAD is built.

   When `lrelease` is not on PATH or fails on a file, the run stops and writes nothing.
   After changing a `.ts` of those eight modules by hand, `--qm-all` makes their `.qm`
   again.
7. Build, run the test above, look at the program in two languages, and commit the
   language files (with their `.qm` and `.qrc`) apart from the English ones.
   `git diff --minimal --stat` shows the true size of the change; the default diff
   overstates it.

## What `updatets.py` refuses

It ends with a status that is not 0, names the module, and leaves that module's
English file in the tree as it was, when:

- `lupdate` or `lconvert` crashes (is killed by a signal), ends with a status other
  than 0, or is not back within the time limit (`--timeout`, 120 seconds);
- `lupdate` says nothing, or the run leaves no `.ts` file;
- a module that has a translations folder has no source file to read;
- **a text would leave the English file while the code still asks for it.** The script
  reads the sources itself for calls that name their context, `translate("Context",
  "text")` and the `QT_TRANSLATE_NOOP` family, in C++ and Python. A text that was in
  the file, is not in the new one, and still stands in such a call, stops the run with
  the list. This is the guard against a `lupdate` that misses a way of writing a call.

Two things it does on purpose:

- `lupdate` does not read `qApp->translate(...)` nor
  `QCoreApplication::instance()->translate(...)`, and no option of it changes that. The
  tree has 540 such calls. `lupdate` is therefore given a copy of the module in a
  temporary folder in which these are spelled `QCoreApplication::translate(`, within
  their line; the sources are not changed and the `.ts` names the real files and
  lines. How a text must be marked in the code has not changed.
- Files in the table `EXCLUDED_FILES` are not given to `lupdate`. Today that is
  `src/Mod/BIM/nativeifc/ifc_selftest.py`, on which `lupdate` 6.11.2 dies. Each entry
  has its reason beside it, and the output names the file when it is left out.

A file that the build makes of a cog template (`generate_from_cog()`), such as the
`PMIGuiParams.inl` of `PMIGuiParams.cog.cpp`, is made by the script too, in the temporary
copy, under the name the module's `CMakeLists.txt` gives it. That needs `cogapp`, as the
configure of the program does; no build is needed. Without `cogapp`, or where a template
fails, hangs or gives an empty file, the run stops with an error and nothing is written.
The `.ts` names the made file beside its template (`<location filename=".../PMIGuiParams.inl">`):
no such file is in the source tree, and the line number is one of the made file. Look for
the text in the template of that name or in the table it reads (`PMIGuiParams.py`); the
output names the template of each.

Texts of files that are generated in another way are listed under their own heading and are
no error. `--extra MODULE=PATH` gives `lupdate` such a file, or a folder of the build tree
that stands for the module's folder. Nothing uses it today.

The descriptions of the program's parameters come in by these tables, and are collected as
any text. They are held back from the first round of translation, not left out of the `.ts`
files: they stay English until somebody translates them, since a parameter's description
shows only in the search over the settings and as a tooltip there. Which languages get them
is settled when the fork's own texts are translated.

## What `tsmerge.py` does, and why a merge

Upstream's language file is the wrong file for this tree. Of the 23866 texts of this
tree's code, 12228 are upstream's texts too; about 10000 are in no upstream source, and
upstream has thousands of texts this tree lacks. A copied file would show upstream's
texts and lose the fork's.

For every text of the English file, by (context, source text, comment):

- the tree's entry is marked as **the fork's own**: it stays, whatever upstream has;
- upstream has a finished translation of the very same text: it is checked, and taken
  if it passes, also where the tree has another translation;
- otherwise the tree's entry stays as it is.

An entry whose text is no longer in the English file is dropped. A text the language
file does not have comes in only with a translation; an untranslated entry changes
nothing in the program (`--add-untranslated` puts them in for work in Qt Linguist).

The check on upstream's translation (`tscheck.py`):

| Refused (HARD) | Taken and listed (SOFT) |
| --- | --- |
| `placeholder`: `%1 %2 %n` not as in the source | `html_differ`: other tags than the source, balanced |
| `pyformat`: `{}` `{name}` `%s` `%d` not as in the source | `accel_lost`, `accel_added`: the `&` accelerator |
| `plural`: wrong number of plural forms for the language | `ws_lead`, `ws_trail`: white space at the ends |
| `html`: tags not balanced | `newlines`: another number of line breaks |
| `empty`, `ctrl`: no text, control characters | |

A refused translation is not written; the tree's entry stays as it was.
`--refuse-soft` refuses the right column too.

The report, `tsmerge_report.txt` (not tracked), has one line per file with what was
done, and four lists: refused, taken with a soft fault, own translations kept though
upstream differs, and own translations dropped because their text left the code.
On 2026-12-30 a trial over the whole tree with `--create-missing` read 1153 files,
changed 949, refused 25 translations, took 738 with a soft fault, made 36 language
files (33 of Help; Lithuanian of App, Base and Inspection), listed 35 of them in a
`.qrc`, and made 255 `.qm` files.

The files keep their shape. The merge edits the text of the file: the header, line
endings, indentation, the order of entries and the `<location>` lines of entries that
stay are byte for byte what they were. Every result is checked before it is written
(well-formed, no text twice, none the English file lacks, own entries untouched), and
when one file fails nothing is written at all.

Swedish: the program asks for `sv-SE`, upstream's files are `*_sv.ts`. The tree's files
are `*_sv-SE.ts`, and the merge reads upstream's `*_sv.ts` for them.

## The fork's own translations

A translation that must stay although upstream has another is marked in the language
file, in its entry:

    <translatorcomment>fork-own: why ours differs</translatorcomment>
    <translation>our wording</translation>

The comment begins with `fork-own`; the rest is free. It is the field Qt Linguist shows
as "Translator comments", so it can be set there or by hand. Tried with Qt 6.11.2 and
in the test: `lupdate` and `lconvert` keep it, `lrelease` accepts it, and the merge
does not touch the entry. `python3 src/Tools/tscheck.py --own <files>` lists them.
Today no entry is marked: every language file of the tree is still a file of upstream.

Without the mark, a translation changed here is replaced the next time upstream has
another one for that text. Mark it when it is changed.

## Running it again at the text freeze

The same steps. Both tools can be run any number of times: a second run on the same
input changes nothing. What to look at again:

- the output of `updatets.py --list`, for modules that still have no translations
  folder (PMI, Surface, Fluid and Import had none on 2026-12-30);
- `EXCLUDED_FILES`: try without each entry, and take out the ones `lupdate` no longer
  dies on;
- the "REFUSED" list of the report: those texts stay untranslated or old until upstream
  mends them or somebody translates them here (and marks them own);
- the count of plural forms per language in `tscheck.py` (`PLURALS`), if a language
  was added: it was measured with `lupdate`, and a language missing there is not
  checked for it.

## What is not covered

- **Translating.** The texts that only this fork has get no translation from any of
  this. They show in English until somebody translates them.
- **`tr("text")` calls in the check.** The guard against dropped texts reads only calls
  that name their context. A `tr()` call takes its context from the class around it;
  if `lupdate` ever missed those, this check would not see it.
- **Texts a build generates by other means than cog**: see `--extra`.
- **Languages the program does not offer.** Upstream has da, ga-IE, he, lo, ms and ta;
  `src/Gui/Language/Translator.cpp` does not offer them and the Gui has no file for
  them, so no file is made for them. The few such files the tree has are merged like
  any other and shown by nothing.
- **Qt's own translations** (`qt_*.qm`) and anything outside the modules' folders.
- **Modules upstream moved or dropped.** Drawing and Web have no upstream files now;
  their entries are only brought in line with the English file.
- **Windows and macOS.** The tools and their test are plain Python, name no path of
  any machine and were read for what would break there, but they were run on Linux
  only.

## Proposal: build the kept `.qm` files like the rest (not done)

290 compiled `.qm` files are in the tree for eight modules. Every refresh changes most
of them (255 were written in the trial above): binary files nobody can review, and a `.qm` that does
not match its `.ts` shows wrong texts without a word. The other twenty (eighteen
workbenches, the Gui and Base) have none: their CMake file calls
`qt_find_and_add_translation(QM_SRCS "Resources/translations/*_*.ts" <build folder>)`,
which runs `lrelease` at build time into the build tree, and `qt_create_resource_file`
writes the list of them there (`cMake/FreeCAD_Helpers/SetupQt.cmake`). `lrelease` is a
build requirement already.

Read on 2026-12-30, why the eight differ, and what is left of the reason:

- **Inspection** is a C++ Gui module like those eighteen workbenches. Its `Gui/CMakeLists.txt` only
  has `qt_add_resources(... Resources/Inspection.qrc)`, and `Inspection.qrc` names 33
  `.qm` files. Nothing in the module asks for that; it was never moved to the way the
  others use. No reason is left. The three lines of, say, `Points/Gui/CMakeLists.txt`
  do it, and the 33 files and their lines in the `.qrc` go.
- **AddonManager, BIM, Draft, Help, OpenSCAD, Tux** are Python workbenches without a
  compiled Gui library. `PYSIDE_WRAP_RC(... Resources/<name>.qrc)`
  (`cMake/FreeCAD_Helpers/SetupShibokenAndPyside.cmake`) runs `rcc` over the `.qrc` of
  the source tree and makes `<name>_rc.py`. A `.qrc` names its files beside itself, so
  the `.qm` have to lie in the source tree when `rcc` runs. That is the reason, and
  it is one of convenience: the macro takes one `.qrc` per Python module. What would
  be needed is a second, generated `.qrc` of the build tree with the `.qm` built
  there, made into a second Python module (`<name>_translations_rc.py`) that the
  workbench imports where it imports `<name>_rc`; or a macro that gives `rcc` both
  lists for one module. Either is a small CMake change and one import line per
  workbench.
- **App**: no CMake file names `src/App/Resources/App.qrc`; only `updatecrowdin.py`
  does. The file lists `App_<lang>.qm` without the `translations/` folder they lie
  in. Nothing was found that compiles or installs App's `.qm`, so the 33 files seem
  to be loaded by nothing, and App's texts to show untranslated. This wants a look
  in the running program first. If so, App's `.ts` can be built with the Gui's,
  whose list has the `/translations` prefix the program reads, and `App.qrc` and
  the `.qm` go.

Proposed: do these three, one commit each, and take the 290 files out. The `.qm` step
and the `.qrc` step of `tsmerge.py` then have nothing to do and can stay as they are.
Until then they are what keeps the eight modules right.
