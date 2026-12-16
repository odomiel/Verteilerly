"""Silbentrennung fuer lange Woerter - ohne Qt und ohne Fremdpaket.

Ein Kabelname wie "Brandmeldezentrale" auf einer einzigen Doppelader
passt in keinen Block, solange er nur an Leerzeichen umbrechen darf.
``trennstellen()`` setzt darum an den Silbengrenzen weiche Trennstriche
(U+00AD) ein. Qt bricht dort um, wenn es muss, und zeichnet an der
Bruchstelle einen Strich; wo der Platz reicht, bleiben sie unsichtbar.

Gerechnet wird mit Liangs Verfahren, das auch TeX benutzt. Die Muster
kommen aus einer von zwei Dateiarten:

* ``hyph-de-1996.pat.txt`` (mitgeliefert in ``daten/woerterbuecher``):
  die Muster der Deutschsprachigen Trennmustermannschaft, aus einer
  grossen Wortliste erzeugt - **eine** Stufe, ein Muster je Zeile, UTF-8.
  Sie kennen die Wortfugen ("Dach-ge-schoss", "Tech-nik-raum").
* ``hyph_de_DE.dic`` im Format von LibreOffice: erste Zeile die
  Kodierung, dazu **zwei** Stufen - erst Wortfugen, nach ``NEXTLEVEL``
  die alten TeX-Silbenmuster, die jedes Teilwort fuer sich trennen. So
  rechnet auch ``libhyphen``. (Das Paket pyphen wirft beide Stufen in
  einen Topf und trennt "Da-ch-ge-schoss".) Die Datei von 2017 trennt
  dennoch manche Fuge falsch ("Tech-ni-kraum") - darum wird sie nicht
  mehr mitgeliefert; wer sie will, legt sie in den Arbeitsordner.

Fehlt jede Datei oder ist sie unlesbar, bleibt der Text, wie er ist -
eine Trennung, die das Programm aufhaelt, waere schlimmer als keine.
"""

from __future__ import annotations

import functools
import pathlib
import re

from . import pfade

#: Der weiche Trennstrich: unsichtbar, ausser an einer Bruchstelle.
WEICH = "­"
#: Die Trennmuster, gesucht in den Woerterbuchordnern - der eigene zuerst,
#: in jedem Ordner in dieser Reihenfolge.
MUSTERDATEIEN = ("hyph-de-1996.pat.txt", "hyph_de_DE.dic")
#: Kuerzere Woerter bleiben ganz: "Kabel" in "Ka-bel" zu zerlegen,
#: spart keinen Platz, der zaehlt.
MINDESTLAENGE = 6
#: So viele Buchstaben bleiben mindestens vor und hinter einer Trennung -
#: am Wort wie an jedem Teil einer Zusammensetzung ("ab-er" nicht, "a-ber"
#: nicht). Die Musterdatei sagt fuer die Wortfugen dasselbe.
LINKS_MINDESTENS = 2
RECHTS_MINDESTENS = 2

# Nur Buchstaben: Nummern, Kurzzeichen mit Ziffern und Bindestriche
# bleiben, wie sie sind.
_WORT = re.compile(r"[^\W\d_]{%d,}" % MINDESTLAENGE)
# Steuerzeilen der Musterdatei (Grossbuchstaben am Zeilenanfang).
_STEUERUNG = re.compile(r"^[A-Z][A-Z0-9_-]*(\s|$)")


class Muster:
    """Eine Stufe Trennmuster: Buchstabenfolge -> Gewichte dazwischen."""

    def __init__(self) -> None:
        self.gewichte: dict[str, tuple[int, ...]] = {}
        self.laengste = 0

    def aufnehmen(self, muster: str) -> None:
        buchstaben = []
        gewichte = [0]
        for zeichen in muster:
            if zeichen.isdigit():
                gewichte[-1] = int(zeichen)
            else:
                buchstaben.append(zeichen)
                gewichte.append(0)
        schluessel = "".join(buchstaben)
        if not schluessel:
            return
        self.gewichte[schluessel] = tuple(gewichte)
        self.laengste = max(self.laengste, len(schluessel))

    def stellen(self, wort: str, links: int, rechts: int) -> set[int]:
        """Wo ``wort`` getrennt werden darf - Zahl der Buchstaben davor.

        Liangs Verfahren: jedes Muster, das irgendwo im Wort (mit Punkt
        an beiden Enden) steht, legt seine Gewichte zwischen die
        Buchstaben; es gilt das hoechste, und ungerade heisst Trennung.
        """
        umrahmt = f".{wort.lower()}."
        werte = [0] * (len(umrahmt) + 1)
        for anfang in range(len(umrahmt)):
            for ende in range(anfang + 1, min(len(umrahmt), anfang + self.laengste) + 1):
                gewichte = self.gewichte.get(umrahmt[anfang:ende])
                if gewichte is None:
                    continue
                for versatz, gewicht in enumerate(gewichte):
                    if gewicht > werte[anfang + versatz]:
                        werte[anfang + versatz] = gewicht
        # werte[i + 1] steht zwischen wort[i - 1] und wort[i] (der Punkt
        # davor verschiebt um eins).
        return {
            stelle for stelle in range(links, len(wort) - rechts + 1)
            if werte[stelle + 1] % 2
        }


def musterdatei() -> pathlib.Path | None:
    """Wo die Trennmuster liegen - oder ``None``."""
    for ordner in pfade.woerterbuchordner_alle():
        for name in MUSTERDATEIEN:
            datei = ordner / name
            if datei.is_file():
                return datei
    return None


def muster_lesen(datei: pathlib.Path) -> tuple[Muster, Muster]:
    """Beide Stufen aus einer Musterdatei - (Fugen, Silben).

    Eine ``.pat.txt`` (hyph-utf8) ist UTF-8 und hat nur eine Stufe: dann
    gibt es keine eigenen Fugen, die Muster kennen sie selbst. Im Format
    von LibreOffice nennt die erste Zeile die Kodierung; ``#`` leitet Kommentare ein,
    Steuerzeilen (``LEFTHYPHENMIN`` und Geschwister) werden uebergangen,
    ``NEXTLEVEL`` trennt die beiden Stufen. Eine Datei ohne zweite Stufe
    traegt ihre Silbenmuster in der ersten - dann gibt es keine Fugen.
    """
    roh = datei.read_bytes()
    if datei.name.endswith(".pat.txt"):
        silbenmuster = Muster()
        for muster in roh.decode("utf-8").split():
            silbenmuster.aufnehmen(muster)
        return Muster(), silbenmuster
    kopf, _, rumpf = roh.partition(b"\n")
    kodierung = kopf.decode("ascii", "replace").strip() or "utf-8"
    if kodierung.upper().startswith("ISO8859"):
        kodierung = "iso-8859-" + kodierung[7:].lstrip("-")
    try:
        text = rumpf.decode(kodierung)
    except (LookupError, UnicodeDecodeError):
        text = rumpf.decode("utf-8", "replace")
    stufen = [Muster()]
    for zeile in text.splitlines():
        zeile = zeile.split("#", 1)[0].strip()
        if not zeile:
            continue
        if zeile == "NEXTLEVEL":
            stufen.append(Muster())
            continue
        if _STEUERUNG.match(zeile) or "/" in zeile:
            # Steuerzeile oder Sondermuster der alten Rechtschreibung
            # ("c1k/k=k") - beides traegt hier nichts.
            continue
        stufen[-1].aufnehmen(zeile.split()[0])
    if len(stufen) == 1:
        return Muster(), stufen[0]
    return stufen[0], stufen[1]


@functools.lru_cache(maxsize=1)
def _stufen() -> tuple[Muster, Muster] | None:
    datei = musterdatei()
    if datei is None:
        return None
    try:
        return muster_lesen(datei)
    except (OSError, UnicodeDecodeError, ValueError):
        return None


def silben(wort: str, stufen: tuple[Muster, Muster] | None = None) -> list[str]:
    """``wort`` in seine Trennstuecke zerlegt - erst Fugen, dann Silben."""
    stufen = stufen if stufen is not None else _stufen()
    if stufen is None or len(wort) < LINKS_MINDESTENS + RECHTS_MINDESTENS:
        return [wort]
    fugen_muster, silben_muster = stufen
    fugen = sorted(
        fugen_muster.stellen(wort, LINKS_MINDESTENS, RECHTS_MINDESTENS)
    )
    stellen: set[int] = set(fugen)
    grenzen = [0, *fugen, len(wort)]
    for anfang, ende in zip(grenzen, grenzen[1:]):
        teil = wort[anfang:ende]
        stellen |= {
            anfang + stelle
            for stelle in silben_muster.stellen(
                teil, LINKS_MINDESTENS, RECHTS_MINDESTENS
            )
        }
    stuecke = []
    vorige = 0
    for stelle in sorted(stellen):
        stuecke.append(wort[vorige:stelle])
        vorige = stelle
    stuecke.append(wort[vorige:])
    return stuecke


@functools.lru_cache(maxsize=2048)
def trennstellen(text: str) -> str:
    """``text`` mit weichen Trennstrichen an den Silbengrenzen.

    Zwischengespeichert: die Uebersicht fragt beim Wachsen dieselben
    Namen dutzendfach.
    """
    if not text or _stufen() is None:
        return text
    return _WORT.sub(lambda wort: WEICH.join(silben(wort.group())), text)


def ohne_trennstellen(text: str) -> str:
    """Die weichen Trennstriche wieder heraus."""
    return text.replace(WEICH, "")
