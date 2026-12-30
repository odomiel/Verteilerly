<p align="center">
  <img src="assets/Verteilerly.png" alt="Verteilerly" width="140">
</p>

# Verteilerly

<p align="center">
  <b>Documentation for LSA+ distribution frames in telecommunications</b><br>
  Cover sheet, frame layout and strip sheets — drawn from <b>one data model</b>
  instead of copied spreadsheets.
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPL--3.0--or--later-blue.svg" alt="License: GPL-3.0-or-later"></a>
  <img src="https://img.shields.io/badge/platform-Linux%20%7C%20Windows-lightgrey.svg" alt="Platforms: Linux and Windows">
</p>

<p align="center">
  <a href="README.de.md">Deutsche Version: README.de.md</a>
</p>

---

Whoever documents a frame with a spreadsheet keeps the same fact in several
places: the cable appears in the layout and on the strip sheet, the jumper at
both of its ends, the frame name in every title block. Verteilerly holds the
frame as a data model — bay, strip, pair, cable, jumper — and draws every
sheet from it. A jumper is **one** entry there that shows up at both ends; a
cable that is moved takes its wires and jumpers along.

The program runs on **Linux and Windows without installation**, saves into a
single project file and writes **PDF**, an **Excel workbook** and **CSV**. The
interface is available in German and English. Licence: **GPL-3.0-or-later**.

## Features

**Create a frame.** Bays, strips per bay and pairs per strip — or from a
**frame template** that holds a recurring layout (two are supplied, your own
come from *Edit ▸ Save as template*). Strips are counted or carry letters; the
frame layout can be reversed where termination starts from the right.

**Terminate cables.** A cable lies on the strips in one or more sections, may
run past the end of as many strips as it needs — the question comes as often as
the rest needs strips — and may be **shortened** (a 6-pair cable with five
pairs terminated). The **cable type** brings the wire colours with it — the
usual colour sequences are supplied, your own types are a YAML file. In the
frame overview a cable can be **moved** with the mouse (copied with Ctrl), cut
and pasted; it takes colours, designations, remarks and jumpers along.
*Terminate remaining lines* takes on all shortened lines at once — where each
rest goes is up to you, prefilled with a proposal; a right click terminates a
single line at exactly the place clicked. A line is removed completely or — if
it lies in several sections — only the piece clicked; it is shortened
afterwards and its rest can be terminated again. A line lying in several pieces
carries a number on each: *Halle Ost (1)*, *Halle Ost (2)*.

**Label the strips.** The strip view is the work surface: colour, designation,
jumper and remark per wire. A cell can be **split into two labelling fields**
(with a percentage), aligned, set bold or italic individually. Enter moves one
row down, Ctrl+C/X/V work on cells and blocks, and a click on a cable in the
layout jumps to its start.

**Jumper.** Targets are typed in the chosen notation (`3 2a`, `L3 2a`,
`L3-2a`) and kept at **both** ends. Besides targets the field accepts
**templates** — supplied are *direkt*, *defekt*, *12k*, and the list can be
changed. Everything else stays an error: a mistyped target should stand out.

**Lay out the sheets.** What stands on the sheets comes from the **project
data** (company, customer, installation and customer number, drawn, created,
revision, checked — plus freely named own fields); how it looks comes from the
**sheet template**: columns, margins, font sizes and the build of the title
block. Three templates are supplied, your own are a YAML file — or they come
out of the built-in **sheet template editor** with an immediate preview (off
by default, switched on under *Manage extensions*).
Before a template file is taken into use, *Tools* checks it and refreshes
outdated entries.

**Output.** The **preview** shows every sheet the way it will be printed
(zoomable up to true size). From it come a **PDF**, an **Excel workbook** in
the sheet layout together with data lists, and **CSV** lists for further
processing — one at a time, or all three at once under one name with
*Complete*.

**A look for updates once a day** (*Settings*, switchable): the program asks
the public release list and says in the status bar when a newer version is
out. Nothing is downloaded, nothing is sent beyond the request; switched off
it **never** goes online. *Help ▸ Look for updates…* asks at the press of a
button and says in every case what came of it.

**Creating a project** (*Extensions ▸ Create project…*): a project rarely
consists of one frame. Here they stand as a list — name, frame number and
**geometry** per row (a frame template or your own numbers; a new row inherits
the choice of the last one) —, together with the **project data** once; all of
it is created in **one project folder**, with a subfolder per frame holding its
project file. **Enclosures** come along: predefined files and whole folders,
each in its subfolder — **once** into the project folder, not into every frame
folder —, so that a fresh project folder looks like the one from last time
(`Fotos/`, `Messprotokolle/Vorlage.xlsx`). Nothing is overwritten in the
process.

**Spell check** (*Extensions ▸ Spell check…*): designations, remarks, cable
names and project data are read through at the press of a button, and what
there is to object to stands in a list with its suggestion — to apply or to
jump to. Two checkers, each to be switched on separately: a **dictionary on
this computer** (Hunspell, finds typing mistakes, nothing leaves the computer
— on by default) and a **LanguageTool** server (finds grammar as well, but the
texts go out for it — off by default). Nothing goes out by itself: before the
first request to an outside address you are asked, and whoever wants to keep
their frames in the house enters a LanguageTool server of their own or leaves
it at the dictionary. Words of your own — `Melderkreis`, the terms of your
house — go into your own word list.

**A frame to try out** (*Extensions ▸ Random frame…*): only the **frame
template** is chosen, the rest is rolled by the program — cables with type and
wire colours, designations, remarks, jumpers, shortened cables and project
data. It creates a new, unsaved frame on which sheet templates, output and
operation can be shown without typing for half an hour first. The extension is
off by default and is switched on under *Manage extensions*.

**Hand over to Verteilerly_CSV2Excel** (button *To CSV2Excel* in the toolbar,
Windows only): the companion tool Verteilerly_CSV2Excel transfers a frame into
fixed Excel master tables. The extension writes the open frame as CSV or as a
project file (`.vtly`, from tool version 1.2.0) — fixed or asked every time —
and starts the tool with it; where it lies is set under *Extensions ▸ Set up
CSV2Excel…*. It is off by default and is switched on under *Manage extensions*.

**And for everyday work.** Searching across the whole frame, undo and redo of
the last fifty steps, the **last five frames** in the *File* menu, **opening
read-only**, a light and a dark appearance, backup and restore of all templates
and settings, and a log that says what the program did. It can be extended with
your own Python modules.

## Installation

### Linux — AppImage

```bash
chmod +x Verteilerly-<version>-x86_64.AppImage
./Verteilerly-<version>-x86_64.AppImage
```

The image (about 40 MB) brings **Python 3.15 and Qt along**; all it asks for
is a glibc from 2.34 (Debian 12, Ubuntu 22.04 and newer). Nothing is
installed.

On first start the program puts its templates and settings into
`~/.config/Verteilerly`, and that is where it writes. Beyond that it reads a
folder `daten` **next to the image file**, and that one first — so Verteilerly
travels on a stick together with your own templates; where no user folder can
be written, it saves there as well.

```bash
./Verteilerly-<version>-x86_64.AppImage --selbsttest   # short report: version, paths, sample PDF
```

### Windows — .exe

A single file, startable without installation: `Verteilerly_<version>.exe`.
The basic equipment is inside it; on first start the program puts it into a
folder `daten` **next to** the file, where it can be changed. For the stick
there is the PortableApps edition with its launcher.

Project files (`.vtly`) are linked by *Tools ▸ Link project files…* at the
press of a button — for the signed-in user only, without elevated rights. What
is registered is the **launcher**, not the program behind it: that is why the
link survives an update. The plain `.exe` carries its version in its name —
where the registered file is gone after an update, the start carries the link
over by itself; where it is still there, the start only reports it and the
dialog offers *Renew the link*. Where someone has chosen “Open with ▸ Always use this
app”, that choice still wins — it cannot be set from outside.

### From the source tree

```bash
python3 -m venv --without-pip .venv                 # Debian: ensurepip is missing
curl -sS https://bootstrap.pypa.io/get-pip.py | .venv/bin/python3
.venv/bin/pip install -r requirements.txt
.venv/bin/python3 -m verteilerly
```

What is needed is a current Python 3 — development and builds use **3.15** —
and the four packages from `requirements.txt`: PySide6 (interface), ReportLab
(PDF), openpyxl (Excel) and PyYAML (templates). The tests add pypdf, packaging
adds PyInstaller.

## Building

One call, two platforms — building always happens **on** the target platform,
PyInstaller packs the Python that calls it:

```bash
.venv/bin/python3 werkzeuge/bauen.py                 # AppImage (Linux) or .exe (Windows)
.venv/bin/python3 werkzeuge/bauen.py --sauber        # empty build and output folder first
.venv/bin/python3 werkzeuge/bauen.py --ohne-pruefung # without looking at PyPI
```

The result lands in `auslieferung/`. The first build of a day looks whether
there are newer versions of the dependencies or of the Python base and reports
them — it never aborts over that, and without a network it carries on.

**Linux** (`werkzeuge/appimage.py`): the base is a python-appimage with Python
3.15; the system libraries come from Debian bookworm instead of from the build
machine, so that the glibc floor stays the same. Qt is cut down to what the
program touches — that keeps it at 40 instead of 60 MB.

**Windows** (`build_windows.ps1` with `Verteilerly.spec`), on a Windows
machine:

```powershell
powershell -ExecutionPolicy Bypass -File build_windows.ps1
```

The version is the release date (`year.month.day`, further builds of the same
day with `b2`, `b3` …). It is set from the git tags:

```bash
.venv/bin/python3 werkzeuge/release.py            # show the next version
.venv/bin/python3 werkzeuge/release.py --setzen   # write, commit, tag
```

A **release** is made from the built files. Where the repository is mirrored,
the mirror only carries branches and tags — releases and their attachments are
added by `werkzeuge/github_release.py`:

```bash
python3 werkzeuge/github_release.py --probe auslieferung/Verteilerly-*   # show first
python3 werkzeuge/github_release.py auslieferung/Verteilerly-*           # then create
```

It waits until the tag has arrived, creates the release (or takes an existing
one), uploads the files and verifies each by SHA256. The repository slug and
the token live **outside** the repository — in `$VERTEILERLY_GITHUB_SLUG` and
`$GITHUB_TOKEN` or as `github_repo` and `github_token` in the working folder;
the token only needs *Contents: Read and write*.

## Manual

The user manual is the documentation the program shows under *Help ▸
Documentation*. It is set as a PDF with:

```bash
.venv/bin/python3 werkzeuge/handbuch.py              # German and English
.venv/bin/python3 werkzeuge/handbuch.py --sprache en # one language only
```

The files land in `auslieferung/` — `Verteilerly-Handbuch-<version>.pdf` and
`Verteilerly-Manual-<version>.pdf`, with a title page, a table of contents and
page numbers.

## Tests

Checking is done with `unittest`, without a screen (the GUI tests run
offscreen). The whole suite takes about a minute:

```bash
.venv/bin/python3 -m unittest discover -s tests -t .   # all tests
.venv/bin/python3 -m unittest tests.test_layout        # one file
```

## Licence

Large parts of this project were created with the help of AI (Claude Code).

Verteilerly is under the **GPL-3.0-or-later** (`LICENSE`). The bundled
components are under LGPL, BSD, MIT and PSF; their texts are in `lizenzen/`,
every source with its address in `lizenzen/QUELLEN.txt`. *Help ▸ About
Verteilerly* shows in the program what is currently loaded, with version and
licence.
