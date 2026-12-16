"""Hauptfenster von Verteilerly."""

from __future__ import annotations

import datetime
import json
import os
import pathlib
import shutil
import sys
import tempfile
import threading

from PySide6.QtCore import QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QScrollArea,
    QSplitter,
    QToolBar,
    QToolButton,
    QHBoxLayout,
    QVBoxLayout,
    QWidget,
)

from .. import einstellungen as einstellungsspeicher
from .. import (
    aktualisierung,
    bestand,
    erweiterungen,
    paket,
    pfade,
    projektdatei,
    pruefung,
    schreibweisen,
    sprachen,
    suche,
    verknuepfung,
)
from ..ausgabe import AusgabeFehler, csv_schreiben, pdf_schreiben, xlsx_schreiben
from ..blattvorlagen import Blattvorlagen
from ..farbcodes import (
    Kabeltypen,
    farben_eintragen,
    farben_loeschen,
    farben_verwaist_loeschen,
    farbplan,
)
from ..layout import verteilerbelegungen
from ..modell import (
    BLATTARTEN,
    LEISTEN_BUCHSTABEN,
    LEISTEN_ZAHLEN,
    RANGIERVORLAGEN,
    Aderadresse,
    Kabelabschnitt,
    ModellFehler,
    Projekt,
    Restplatz,
    UeberlaufFehler,
    fremde_vermerke,
    leistenname,
    mehrzahl,
    restleitungen_planen,
    restplaetze_auflegen,
)
from .. import URHEBER
from ..version import VERSION
from ..vorlagen import Vorlagen

#: Wie viele fremde Vermerke die Statuszeile beim Oeffnen aufzaehlt.
VERMERKE_GEZEIGT = 5

#: Wie die Leisten heissen koennen - Kennung, Beispiel und Erklaerung.
#: Die Woerter gehen beim Anzeigen durch die Uebersetzung.
LEISTENWEISEN = (
    (LEISTEN_ZAHLEN, "1, 2, 3", "Die Leisten werden gezählt"),
    (LEISTEN_BUCHSTABEN, "A, B, C", "Die Leisten tragen Buchstaben"),
)
from .dialoge import (
    BlattvorlagenDialog,
    BlattwahlDialog,
    SuchDialog,
    VerteilervorlagenDialog,
    ProjektdatenDialog,
    KabelDialog,
    NeuerVerteilerDialog,
    PaketDialog,
    PruefberichtDialog,
    RangiervorlagenDialog,
    RestleitungenDialog,
    UeberlaufDialog,
    als_vorlage_speichern,
)
from .erweiterungen import ErweiterungenDialog, Schnittstelle
from .leistenansicht import LeistenAnsicht
from .sprache import frage
from .symbol import symbol_icon
from .thema import SAETZE, anwenden
from .uebersicht import Uebersicht
from .vorschau import Vorschau
from .zoom import Zoomleiste
from ..sprachen import u

# Wohin das Über-Fenster für die Lizenztexte verweist. Das Programm
# braucht das Netz nicht - die Texte liegen auch im Arbeitsordner;
# im Netz stehen sie in jeder Sprache und immer vollständig.
LIZENZVERWEISE = (
    ("GNU GPL v3", "https://www.gnu.org/licenses/gpl-3.0.html"),
    ("GNU LGPL v3", "https://www.gnu.org/licenses/lgpl-3.0.html"),
    ("Qt-Quelltext", "https://download.qt.io/official_releases/qt/"),
)

VORLAGENORDNER = "vorlagen"
BLATTVORLAGENORDNER = "blattvorlagen"

# Die Ausgabewege: Kennung, Name auf dem Knopf, Methode. "komplett"
# schreibt die drei einzelnen hintereinander unter einem Namen.
EXPORTFORMATE = (
    ("pdf", "PDF", "pdf_ausgeben"),
    ("xlsx", "XLSX", "xlsx_ausgeben"),
    ("csv", "CSV", "csv_ausgeben"),
    ("komplett", "Komplett", "komplett_ausgeben"),
)
#: Was der Komplettexport schreibt - die Reihenfolge ist die der Arbeit.
KOMPLETTENDUNGEN = (".pdf", ".xlsx", ".csv")

#: Gespeichert wird als `.vtly` - eine einzige Endung, sonst haengt
#: Windows die Datei an `.json` und damit an jedes andere Programm.
#: Gelesen wird weiter auch die alte Schreibweise.
DATEIENDUNG = ".vtly"
DATEIFILTER = (
    "Verteilerly-Projekt (*.vtly *.vtly.json);;Alle Dateien (*)"
)
PDFFILTER = "PDF (*.pdf)"
XLSXFILTER = "Excel-Arbeitsmappe (*.xlsx)"
CSVFILTER = "CSV, Semikolon getrennt (*.csv)"
KOMPLETTFILTER = "PDF, Excel-Mappe und CSV (*.pdf)"
PAKETFILTER = "Verteilerly-Paket (*.zip)"
#: Was ein eingespieltes Paket in die laufenden Einstellungen uebernehmen
#: darf - eine Positivliste, kein Negativfilter. Alles andere bleibt, wie
#: es auf diesem Rechner steht. Eine Liste gesperrter Schluessel uebersieht
#: sonst leicht einen heiklen; vor allem darf ``rechtschreibung/zugestimmt``
#: NIE aus fremder Hand kommen - andernfalls schickt das naechste "Pruefen"
#: alle Texte an einen Server, dem auf diesem Rechner niemand zugestimmt
#: hat. Ebenso heikel: der Server selbst, die Quellpfade der Beilagen und
#: die Wahl der Erweiterungen (die entscheidet dieser Rechner, sonst
#: koennte ein Paket eine eigene Erweiterung einschalten, die hier liegt).
UEBERNAHME_EINZELN = frozenset({
    "blattvorlage", "schreibweise", "rangiervorlagen", "thema", "sprache",
    "exportformat", "pdf_blaetter", "kuerzung_zeigen", "belegung_waechst",
    "ansichtsknopf", "uebersicht", "leistenansicht", "vorschau",
    "update_pruefen", "felder_ausgeblendet", "auto_speichern",
})
#: Ganze Gruppen, die mitkommen: die Projektdaten-Vorgaben und die
#: Beschriftungen. Als Praefix, weil QSettings sie als ``briefkopf/firma``
#: fuehrt.
UEBERNAHME_GRUPPEN = ("briefkopf/", "beschriftungen/")
#: Aus der Gruppe ``rechtschreibung`` nur das Harmlose: die Sprache und ob
#: das lokale Woerterbuch an ist - NICHT server, languagetool, zugestimmt.
UEBERNAHME_RECHTSCHREIBUNG = frozenset({
    "rechtschreibung/sprache", "rechtschreibung/woerterbuch",
})


def _darf_uebernehmen(schluessel: str) -> bool:
    """Darf dieser Conf-Schluessel aus einem Paket kommen? (Audit 3)"""
    return (
        schluessel in UEBERNAHME_EINZELN
        or schluessel in UEBERNAHME_RECHTSCHREIBUNG
        or schluessel.startswith(UEBERNAHME_GRUPPEN)
    )
VORSCHAU_VERZUG = 250  # ms, damit das Tippen nicht stockt
#: Spaetestens so lange nach der ersten ungespeicherten Aenderung schreibt
#: das automatische Speichern die Datei (ms). Der Takt wird beim weiteren
#: Tippen NICHT neu aufgezogen - sonst kaeme bei durchgehender Arbeit nie
#: ein Speichern zustande.
AUTOSPEICHERN_VERZUG = 30_000

#: Wie viele Schritte sich zurücknehmen lassen. Ein Stand ist das
#: Projekt als Dict - klein genug, dass fünfzig davon nicht auffallen.
RUECKGAENGIG_SCHRITTE = 50


class Hauptfenster(QMainWindow):
    #: Eine neuere Fassung ist zu haben. Das Signal kommt aus dem Faden
    #: der Nachfrage - gezeichnet wird daraufhin im Fenster, dort wo Qt
    #: es erwartet.
    update_gefunden = Signal(object)
    #: Ergebnis der Nachfrage von Hand: (Stand, Fund oder None).
    update_geantwortet = Signal(str, object)

    def __init__(self) -> None:
        super().__init__()
        # Was beim Lesen der Einstellungen und der Vorlagen auffiel, kommt
        # hier zusammen und wird einmal gezeigt - nicht dreimal
        # hintereinander.
        self.hinweise: list[str] = []
        # Als Datei an einem bekannten Ort, nicht in der Registry:
        # unter Windows liegt sie neben dem Programm.
        self.einstellungen = self._einstellungen_oeffnen()
        self._grundausstattung_sichern()
        self.vorlagen = self._vorlagen_laden(self.hinweise)
        self.blattvorlagen = self._blattvorlagen_laden(self.hinweise)
        try:
            self.kabeltypen = Kabeltypen.laden(
                pfade.kabeltypenordner(), self.hinweise
            )
        except (OSError, ModellFehler) as fehler:
            self.hinweise.append(str(fehler))
            self.kabeltypen = Kabeltypen({}, {})
        self._hinweise_zeigen()

        self.projekt: Projekt | None = None
        self.pfad: pathlib.Path | None = None
        self._veraendert = False
        #: Diese Datei wird nicht zurueckgeschrieben - entweder, weil sie
        #: so geoeffnet wurde, oder weil sie auf der Platte schreibgeschuetzt
        #: ist. Geaendert werden darf trotzdem; der Weg hinaus ist
        #: "Speichern unter".
        self.schreibgeschuetzt = False
        self.schreibschutz_grund = ""
        #: Was in der Leitungsablage liegt: (Kabel, als Kopie). Ein
        #: ausgeschnittenes Kabel bleibt liegen, bis es eingefuegt wird -
        #: dann zieht es um und nimmt seine Rangierungen mit. Wer es
        #: gleich entfernte und spaeter neu anlegte, verloere sie.
        self._kabelablage: tuple | None = None
        # Die Staende fuer das Zuruecknehmen: was war, was rueckgaengig
        # gemacht wurde, und der Stand seit der letzten Aenderung.
        #: Soll die Vorschau beim naechsten Auffrischen die
        #: Verteilerbelegung zeigen? Das Umkehren sieht man nur dort.
        self._vorschau_belegung = False
        self._rueckgaengig: list[dict] = []
        self._wiederherstellen: list[dict] = []
        self._stand: dict | None = None
        self.thema_name = str(self.einstellungen.value("thema", "hell"))
        # Wie Rangierungen geschrieben werden - eine Anzeigesache,
        # darum in der Einstellungsdatei und nicht in der Projektdatei.
        self.schreibweise = schreibweisen.holen(
            self.einstellungen.value("schreibweise", schreibweisen.STANDARD.id)
        )
        # Freitext im Rangierfeld - aus, bis er gebraucht wird.
        # Die Vermerke, die das Rangierfeld neben Zielen annimmt. Sie
        # stehen in der Conf: eine Gewohnheit des Hauses, nicht eine
        # Eigenschaft des Verteilers.
        self.rangiervorlagen = self._rangiervorlagen_lesen()
        # Das zuletzt gesuchte Wort steht beim naechsten Aufruf wieder da;
        # es gehoert zur Sitzung, nicht in die Einstellungsdatei.
        self.zuletzt_gesucht = ""

        self.setWindowIcon(symbol_icon())
        self._oberflaeche_bauen()
        self._aktionen_bauen()
        # Erst jetzt gibt es beides: die Knoepfe in der Leistenansicht
        # bekommen die Handlungen des Fensters.
        self.leistenansicht.bearbeitungsaktionen_setzen(
            self.aktion_rueckgaengig, self.aktion_wiederherstellen
        )
        self.thema_anwenden(self.thema_name)
        self._projekt_setzen(None, None)
        if self.einstellungen_grund:
            QMessageBox.warning(
                self,
                u("Einstellungen"),
                u("Die Einstellungen in {0} ließen sich nicht lesen ({1}).\n\n"
                  "Die Datei bleibt unberührt — was Sie in diesem Lauf "
                  "einstellen, wird darum nicht gemerkt. Schließen Sie das "
                  "Programm, sehen Sie sich die Datei an, und legen Sie sie "
                  "notfalls beiseite: beim nächsten Start wird sie neu "
                  "angelegt.").format(pfade.einstellungsdatei(), self.einstellungen_grund),
            )
        if self.ausgelegt:
            self.statusBar().showMessage(
                u("{0} Dateien nach {1} gelegt — dort sind sie änderbar").format(len(self.ausgelegt), pfade.eigener_datenordner()),
                12000,
            )
        self._zuordnung_pruefen()

    def _zuordnung_pruefen(self) -> None:
        """Sagt es, wenn der Doppelklick ein anderes Verteilerly oeffnet.

        Eine portable Ausgabe liegt, wo der Anwender sie hinlegt, und
        heisst, wie sie heisst. Zieht sie um oder tritt eine andere Ausgabe
        daneben, oeffnet der Doppelklick weiter die eingetragene Datei -
        mit deren eigener Conf. Das sah bisher aus wie verlorene
        Einstellungen. Gefragt wird nur im **gepackten** Programm: aus dem
        Quellbaum wechselt der Aufruf mit jedem Python, das waere Laerm.
        Und nur gesagt, nicht getan - angemeldet wird auf Wunsch. Die
        eine Ausnahme ist `nachziehen_faellig()`: ist die eingetragene
        Datei weg, war es ein Update, und der Eintrag wird stillschweigend
        nachgezogen (die reine .exe traegt ihre Fassung im Namen, ein
        Update ist dort also eine andere Datei).
        """
        if not pfade.gepackt():
            return
        nachgezogen = self._verknuepfung_nachziehen()
        if verknuepfung.zustand() == verknuepfung.VERALTET:
            self.statusBar().showMessage(
                u("Die Verknüpfung der Projektdateien zeigt auf einen anderen "
                  "Pfad — erneuern unter Tools"),
                15000,
            )
            return
        fremd = verknuepfung.anderes_programm()
        if nachgezogen and not fremd:
            self.statusBar().showMessage(
                u("Die Verknüpfung der Projektdateien wurde auf diese Fassung "
                  "nachgezogen"),
                12000,
            )
            return
        if fremd:
            self.statusBar().showMessage(
                u("Ein Doppelklick auf eine Projektdatei öffnet zurzeit {0} — "
                  "nachsehen unter Tools").format(fremd),
                15000,
            )
        elif verknuepfung.aufgehoben():
            # Angemeldet waren wir, aber der Doppelklick kommt nicht mehr
            # bei uns an - das sagt sonst niemand.
            self.statusBar().showMessage(
                u("Ein Doppelklick auf eine Projektdatei öffnet Verteilerly "
                  "nicht mehr — nachsehen unter Tools"),
                15000,
            )

    def _verknuepfung_nachziehen(self) -> bool:
        """Zieht den eigenen Eintrag auf diese Fassung - wenn das ansteht.

        Gefragt wird `verknuepfung.nachziehen_faellig()`: nur wenn die
        eingetragene Datei nicht mehr da ist. Geht es schief, ist nichts
        verloren - der Dialog bietet das Erneuern weiter von Hand an.
        """
        if not verknuepfung.nachziehen_faellig():
            return False
        try:
            verknuepfung.eintragen()
        except verknuepfung.VerknuepfungFehler:
            return False
        return True

    # -- Einstellungen oeffnen ---------------------------------------------

    def _einstellungen_oeffnen(self) -> QSettings:
        """Die Verteilerly.conf - und was ist, wenn sie sich nicht lesen laesst.

        Ein QSettings, das seine Datei nicht lesen kann, sagt das **nur**
        in ``status()``: danach verhaelt es sich wie ein frisches
        Programm, und das erste ``setValue`` schreibt die Vorgaben in die
        Datei - die Einstellungen des Anwenders waeren weg, ohne dass
        jemand etwas gemerkt haette. Liegt die Datei also da und gibt doch
        nichts her, wird in eine wegwerfbare Datei geschrieben: lieber ein
        Lauf ohne Gedaechtnis als eine ueberschriebene Conf. Gesagt wird
        es dem Anwender mit den anderen Hinweisen des Starts.
        """
        datei = pfade.einstellungsdatei()
        einstellungen = QSettings(str(datei), QSettings.Format.IniFormat)
        self.einstellungen_grund = self._conf_grund(einstellungen, datei)
        if not self.einstellungen_grund:
            return einstellungen
        ersatz = (
            pathlib.Path(tempfile.gettempdir())
            / f"Verteilerly-ungemerkt-{os.getpid()}.conf"
        )
        ersatz.unlink(missing_ok=True)
        return QSettings(str(ersatz), QSettings.Format.IniFormat)

    @staticmethod
    def _conf_grund(einstellungen: QSettings, datei: pathlib.Path) -> str:
        """Warum diese Conf nicht zu gebrauchen ist - oder ein leerer Satz.

        Eine Datei, die es nicht gibt, ist kein Fehler: so faengt jeder
        erste Start an. Verdaechtig ist eine Datei, die da ist und
        trotzdem keinen einzigen Wert hergibt - dann hat Qt sie entweder
        nicht gelesen oder nicht verstanden.
        """
        if einstellungen.status() == QSettings.Status.AccessError:
            return u("kein Zugriff")
        if einstellungen.status() == QSettings.Status.FormatError:
            return u("die Datei ist nicht lesbar")
        try:
            vorhanden = datei.is_file() and datei.stat().st_size > 0
        except OSError:
            return u("kein Zugriff")
        if vorhanden and not einstellungen.allKeys():
            return u("kein Wert darin gelesen")
        return ""

    # -- Aufbau ------------------------------------------------------------

    def _oberflaeche_bauen(self) -> None:
        self.uebersicht = Uebersicht()
        self.uebersicht.stelle_aktiviert.connect(self.kabel_auflegen)
        self.uebersicht.kabel_aktiviert.connect(self._kabel_angeklickt)
        self.uebersicht.auswahl_geaendert.connect(self._auswahl_gemeldet)
        self.uebersicht.kabel_umgelegt.connect(self._kabel_umlegen)
        self.uebersicht.kabel_zwischenablage.connect(self._kabel_ablage)
        self.uebersicht.restleitung_hierher.connect(self._restleitung_hierher)
        self.uebersicht.leitung_weg.connect(self._leitung_weg)

        self.uebersicht.zoom_gerollt.connect(
            lambda richtung: self.uebersichtszoom.stufen_gehen(richtung)
        )

        rollbereich = QScrollArea()
        rollbereich.setWidget(self.uebersicht)
        rollbereich.setWidgetResizable(True)
        rollbereich.setFrameShape(QScrollArea.Shape.NoFrame)

        # Die Zoomleiste steht ueber der Belegung - wie die der Vorschau
        # ueber dem Blatt. Rechts, damit sie nicht ins Auge springt.
        self.uebersichtszoom = Zoomleiste()
        self.uebersichtszoom.gewaehlt.connect(self.uebersicht.zoom_setzen)
        zoomzeile = QHBoxLayout()
        zoomzeile.setContentsMargins(0, 0, 0, 4)
        zoomzeile.addWidget(QLabel(u("Verteilerbelegung")))
        zoomzeile.addStretch(1)
        zoomzeile.addWidget(self.uebersichtszoom)

        oben = QWidget()
        obenaufbau = QVBoxLayout(oben)
        obenaufbau.setContentsMargins(0, 0, 0, 0)
        obenaufbau.addLayout(zoomzeile)
        obenaufbau.addWidget(rollbereich)
        self.uebersichtsbereich = oben

        self.leistenansicht = LeistenAnsicht()
        self.leistenansicht.zoom_gerollt.connect(
            lambda richtung: self.leistenansicht.zoomleiste.stufen_gehen(richtung)
        )
        self.leistenansicht.belegung_geaendert.connect(self._belegung_geaendert)
        self.leistenansicht.fehler_gemeldet.connect(self._fehler_zeigen)
        self.leistenansicht.vorlagen_gewuenscht.connect(
            self.rangiervorlagen_bearbeiten
        )
        self.leistenansicht.leiste_gewechselt.connect(self._leiste_gewechselt)

        self.teiler = QSplitter(Qt.Orientation.Vertical)
        self.teiler.addWidget(oben)
        self.teiler.addWidget(self.leistenansicht)
        self.teiler.setStretchFactor(0, 0)
        self.teiler.setStretchFactor(1, 1)
        self.teiler.setSizes([230, 470])

        # Die Vorschau steht neben der Eingabe, nicht hinter einem Export.
        self.vorschau = Vorschau()
        self.vorschau.blattvorlagen_setzen(
            self.blattvorlagen, str(self.einstellungen.value("blattvorlage", ""))
        )
        self.vorschau.blattvorlage_gewechselt.connect(self._blattvorlage_gemerkt)
        self.vorschau_takt = QTimer(self)
        self.vorschau_takt.setSingleShot(True)
        self.vorschau_takt.setInterval(VORSCHAU_VERZUG)
        self.vorschau_takt.timeout.connect(self._vorschau_auffrischen)
        self.speicher_takt = QTimer(self)
        self.speicher_takt.setSingleShot(True)
        self.speicher_takt.setInterval(AUTOSPEICHERN_VERZUG)
        self.speicher_takt.timeout.connect(self.automatisch_speichern)

        self.hauptteiler = QSplitter(Qt.Orientation.Horizontal)
        self.hauptteiler.addWidget(self.teiler)
        self.hauptteiler.addWidget(self.vorschau)
        self.hauptteiler.setStretchFactor(0, 3)
        self.hauptteiler.setStretchFactor(1, 2)
        self.hauptteiler.setSizes([760, 520])
        # Keine Seite laesst sich ganz wegziehen: die Vorschau war sonst
        # mit einem Griff verschwunden, ohne dass man wusste, wohin. Wer
        # sie loswerden will, nimmt den Schalter dafuer (F9).
        self.hauptteiler.setChildrenCollapsible(False)

        self.setCentralWidget(self.hauptteiler)
        self.statusBar().showMessage(u("Bereit"))
        self.resize(1320, 820)

        # Erst das Fenster, dann die Nachfrage: sie laeuft nebenher und
        # meldet sich nur, wenn es etwas Neueres gibt.
        self.update_gefunden.connect(self._update_melden)
        self.update_geantwortet.connect(self._update_antwort)
        QTimer.singleShot(2000, self._update_anstossen)

    def _aktionen_bauen(self) -> None:
        datei = self.menuBar().addMenu(u("&Datei"))
        werkzeuge = QToolBar(u("Werkzeuge"))
        werkzeuge.setMovable(False)
        self.addToolBar(werkzeuge)

        def aktion(text, ausloeser, kuerzel=None, in_leiste=False, menue=datei,
                   hinweis=""):
            handlung = QAction(text, self)
            handlung.triggered.connect(ausloeser)
            if kuerzel:
                handlung.setShortcut(QKeySequence(kuerzel))
            if hinweis:
                # Steht in der Statuszeile, sobald der Eintrag berührt wird -
                # auch wenn er ausgegraut ist. So ist ablesbar, was fehlt.
                handlung.setStatusTip(hinweis)
            menue.addAction(handlung)
            if in_leiste:
                werkzeuge.addAction(handlung)
            return handlung

        aktion(u("&Neuer Verteiler…"), self.neuer_verteiler, "Ctrl+N", True,
               hinweis=u("Einen Verteiler aus einer Vorlage oder eigenen Maßen anlegen"))
        aktion(u("Ö&ffnen…"), self.oeffnen, "Ctrl+O", True,
               hinweis=u("Eine gespeicherte Verteilerdatei öffnen"))
        aktion(u("Schreibgeschützt öffne&n…"), self.schreibgeschuetzt_oeffnen,
               "Ctrl+Shift+O",
               hinweis=u("Ansehen, ohne die Datei zu überschreiben"))
        # Die letzten Projektdateien - gebaut wird der Inhalt in
        # ``zuletzt_menue_auffrischen``, nach jedem Oeffnen und Speichern.
        self.zuletzt_menue = datei.addMenu(u("&Zuletzt geöffnet"))
        self.zuletzt_menue.setToolTipsVisible(True)
        self.zuletzt_menue_auffrischen()
        self.aktion_speichern = aktion(
            u("&Speichern"), self.speichern, "Ctrl+S", True,
            hinweis=u("Den Verteiler speichern"),
        )
        self.aktion_speichern_unter = aktion(
            u("Speichern &unter…"), self.speichern_unter, "Ctrl+Shift+S",
            hinweis=u("Den Verteiler unter einem anderen Namen speichern"),
        )
        datei.addSeparator()
        # Drei Wege aus dem Programm heraus - sie gehören zusammen und
        # stehen darum in einem eigenen Untermenü.
        self.exportmenue = datei.addMenu(u("&Exportieren"))
        self.exportmenue.setToolTipsVisible(True)
        self.aktion_pdf = aktion(
            u("Als &PDF…"), self.pdf_ausgeben, "Ctrl+E", menue=self.exportmenue,
            hinweis=u("Deckblatt, Verteilerbelegung und Leistenblätter"),
        )
        self.aktion_xlsx = aktion(
            u("Als &Excel-Mappe…"), self.xlsx_ausgeben, menue=self.exportmenue,
            hinweis=u("Die Blätter im Blattbild, dahinter die Daten je Ader"),
        )
        self.aktion_csv = aktion(
            u("Als &CSV…"), self.csv_ausgeben, menue=self.exportmenue,
            hinweis=u("Belegung, Kabel und Projektdaten als Textdatei"),
        )
        self.exportmenue.addSeparator()
        self.aktion_komplett = aktion(
            u("&Komplett…"), self.komplett_ausgeben, menue=self.exportmenue,
            hinweis=u("Alle drei Formate auf einmal, unter einem Namen"),
        )
        self._exportknopf_bauen(werkzeuge)
        datei.addSeparator()
        aktion(u("&Beenden"), self.close, "Ctrl+Q")

        bearbeiten = self.menuBar().addMenu(u("&Bearbeiten"))
        self.aktion_rueckgaengig = aktion(
            u("&Rückgängig"), self.rueckgaengig, "Ctrl+Z", False, bearbeiten,
            hinweis=u("Nimmt die letzte Änderung am Verteiler zurück"),
        )
        self.aktion_wiederherstellen = aktion(
            u("Wieder&herstellen"), self.wiederherstellen, "Ctrl+Y", False,
            bearbeiten,
            hinweis=u("Stellt wieder her, was zuletzt zurückgenommen wurde"),
        )
        bearbeiten.addSeparator()
        # Knoepfe der Erweiterungen (``Schnittstelle.werkzeugknopf``) stellen
        # sich vor diesen Trenner - hinter Export, vor Kabel auflegen.
        self.werkzeugleiste = werkzeuge
        self.werkzeuganker = werkzeuge.addSeparator()
        # Was davon ein offenes Projekt braucht, graut ``aktionen_auffrischen`` aus.
        self.projektknoepfe: list[QAction] = []
        self.aktion_kabel = aktion(
            u("&Kabel auflegen…"), self.kabel_auflegen, "Ctrl+K", True, bearbeiten,
            hinweis=u("Ein Kabel auf eine Leiste legen"),
        )
        self.aktion_kabel_aendern = aktion(
            u("Kabel &bearbeiten…"), self.kabel_bearbeiten, "Ctrl+Shift+E", True,
            bearbeiten,
            hinweis=u("Beschriftung, Kabeltyp und Größe eines aufgelegten Kabels ändern"),
        )
        self.aktion_kabel_weg = aktion(
            u("Kabel &entfernen"), self.kabel_entfernen, "Ctrl+Shift+K", False,
            bearbeiten,
            hinweis=u("Erst eine Doppelader mit Kabel auswählen"),
        )
        self.aktion_abschnitt_weg = aktion(
            u("Nur diesen &Abschnitt entfernen"), self.abschnitt_entfernen,
            menue=bearbeiten,
            hinweis=u("Von einer geteilt aufgelegten Leitung nur das Stück "
                      "an der Auswahl abnehmen"),
        )
        self._entfernenknopf_bauen(werkzeuge)
        self.aktion_restleitungen = aktion(
            u("&Restleitungen auflegen…"), self.restleitungen_auflegen,
            menue=bearbeiten,
            hinweis=u("Die Reste aller gekürzten Leitungen auf freie "
                      "Doppeladern legen"),
        )
        self.aktion_vorlage = aktion(
            u("Als &Vorlage speichern…"), self.vorlage_ablegen, menue=bearbeiten,
            hinweis=u("Die Maße dieses Verteilers als Vorlage ablegen"),
        )
        bearbeiten.addSeparator()
        self.aktion_suchen = aktion(
            u("S&uchen…"), self.suchen, "Ctrl+F", True, bearbeiten,
            hinweis=u("Bezeichnungen, Bemerkungen, Rangierungen, Kabel und "
                    "Projektdaten durchsuchen"),
        )
        self.aktion_projektdaten = aktion(
            u("&Projektdaten…"),
            self.projektdaten_bearbeiten,
            "Ctrl+B",
            True,
            bearbeiten,
            hinweis=u("Name und Nummer des Verteilers, Stammdaten und eigene Felder — "
                    "was im Schriftfeld jedes Blattes steht"),
        )

        self.aktion_vorlagen = QAction(u("&Vorlagen für das Rangierfeld…"), self)
        self.aktion_vorlagen.setStatusTip(
            u("Welche Vermerke das Rangierfeld neben Zielen annimmt — "
            "etwa „direkt“, „defekt“ oder „12k“")
        )
        self.aktion_vorlagen.triggered.connect(self.rangiervorlagen_bearbeiten)

        einstellungen = self.menuBar().addMenu(u("&Einstellungen"))
        aktion(
            u("&Blattvorlage…"), self.blattvorlage_waehlen, "Ctrl+Shift+B",
            menue=einstellungen,
            hinweis=u("Wie die Blätter aussehen — Spalten, Schriftgrößen, Ränder"),
        )
        aktion(
            u("&Verteilervorlagen…"), self.vorlagen_verwalten, "Ctrl+Shift+V",
            menue=einstellungen,
            hinweis=u("Vorlagen umbenennen, löschen und die mitgelieferten "
                    "zurückholen"),
        )
        aktion(
            u("&Vorgaben für neue Verteiler…"), self.vorgaben_bearbeiten,
            menue=einstellungen,
            hinweis=u("Firma, Kürzel und was sonst bei jedem Verteiler gleich ist"),
        )
        einstellungen.addSeparator()
        aktion(
            u("Vorlagen und Einstellungen &sichern…"), self.paket_sichern,
            menue=einstellungen,
            hinweis=u("Vorlagen, Kabeltypen und Einstellungen in eine Datei packen"),
        )
        aktion(
            u("Vorlagen und Einstellungen &einspielen…"), self.paket_einspielen,
            menue=einstellungen,
            hinweis=u("Ein gesichertes Paket in den Arbeitsordner zurückholen"),
        )
        einstellungen.addSeparator()

        ansicht = self.menuBar().addMenu(u("&Ansicht"))
        self.aktion_thema = QAction(u("&Dunkles Erscheinungsbild"), self)
        self.aktion_thema.setCheckable(True)
        self.aktion_thema.setChecked(self.thema_name == "dunkel")
        self.aktion_thema.setShortcut(QKeySequence("Ctrl+D"))
        self.aktion_thema.triggered.connect(
            lambda an: self.thema_anwenden("dunkel" if an else "hell")
        )
        ansicht.addAction(self.aktion_thema)

        sprachmenue = einstellungen.addMenu(u("&Sprache"))
        sprachmenue.setToolTipsVisible(True)
        self.sprachen_gruppe = QActionGroup(self)
        self.sprachen_gruppe.setExclusive(True)
        for kennung, wie in sprachen.SPRACHEN:
            handlung = QAction(wie, self)
            handlung.setCheckable(True)
            handlung.setChecked(kennung == sprachen.sprache())
            handlung.setData(kennung)
            handlung.setStatusTip(
                u("Die Sprache der Oberfläche — sie gilt nach einem Neustart")
            )
            handlung.triggered.connect(
                lambda _an=False, kennung=kennung: self.sprache_waehlen(kennung)
            )
            self.sprachen_gruppe.addAction(handlung)
            sprachmenue.addAction(handlung)

        rangierungen = einstellungen.addMenu(u("Schreibweise der &Rangierungen"))
        rangierungen.setToolTipsVisible(True)
        self.schreibweisen_gruppe = QActionGroup(self)
        self.schreibweisen_gruppe.setExclusive(True)
        for weise in schreibweisen.SCHREIBWEISEN:
            handlung = QAction(weise.beispiel, self)
            handlung.setCheckable(True)
            handlung.setChecked(weise.id == self.schreibweise.id)
            handlung.setData(weise.id)
            handlung.setStatusTip(weise.beschreibung)
            handlung.setToolTip(weise.beschreibung)
            handlung.triggered.connect(
                lambda _an=False, kennung=weise.id: self.schreibweise_waehlen(kennung)
            )
            self.schreibweisen_gruppe.addAction(handlung)
            rangierungen.addAction(handlung)

        leistennamen = einstellungen.addMenu(u("&Leisten beschriften"))
        leistennamen.setToolTipsVisible(True)
        self.leistennamen_menue = leistennamen.menuAction()
        self.leistenweisen_gruppe = QActionGroup(self)
        self.leistenweisen_gruppe.setExclusive(True)
        for kennung, beispiel, erklaerung in LEISTENWEISEN:
            handlung = QAction(beispiel, self)
            handlung.setCheckable(True)
            handlung.setChecked(kennung == LEISTEN_ZAHLEN)
            handlung.setData(kennung)
            handlung.setStatusTip(u(erklaerung))
            handlung.setToolTip(u(erklaerung))
            handlung.triggered.connect(
                lambda _an=False, kennung=kennung: self.leistenweise_waehlen(kennung)
            )
            self.leistenweisen_gruppe.addAction(handlung)
            leistennamen.addAction(handlung)
        self.aktion_belegung_umgekehrt = QAction(
            u("Verteilerbelegung &umkehren"), self
        )
        self.aktion_belegung_umgekehrt.setCheckable(True)
        self.aktion_belegung_umgekehrt.setStatusTip(
            u("Die Doppeladern stehen von rechts nach links — wie an einem "
              "Verteiler, der von rechts belegt wird")
        )
        self.aktion_belegung_umgekehrt.triggered.connect(self.belegung_umkehren)
        einstellungen.addAction(self.aktion_belegung_umgekehrt)
        # Dass ein Kabel gekuerzt aufliegt, steht am Kabel selbst und in
        # den Datenlisten; auf dem Blatt ist es eine Anzeigesache - und
        # wer es dort nicht braucht, bekommt den Platz fuer den Namen.
        self.aktion_kuerzung = QAction(u("&Kürzung am Kabel anzeigen"), self)
        self.aktion_kuerzung.setCheckable(True)
        self.aktion_kuerzung.setChecked(
            self.einstellungen.value("kuerzung_zeigen", True, type=bool)
        )
        self.aktion_kuerzung.setStatusTip(
            u("„gekürzt: 3 von 4 DA“ am Kabel — ohne diesen Zusatz steht der "
              "Name dort größer")
        )
        self.aktion_kuerzung.triggered.connect(self.kuerzung_zeigen)
        einstellungen.addAction(self.aktion_kuerzung)
        # Lange Kabelnamen in der Verteilerbelegung: erst umbrechen, dann
        # groessere Felder. Wer die gewohnte Rastergroesse will, schaltet
        # es ab und nimmt den gekuerzten Namen in Kauf.
        self.aktion_belegung_waechst = QAction(
            u("Belegung an lange &Namen anpassen"), self
        )
        self.aktion_belegung_waechst.setCheckable(True)
        self.aktion_belegung_waechst.setChecked(
            self.einstellungen.value("belegung_waechst", True, type=bool)
        )
        self.aktion_belegung_waechst.setStatusTip(
            u("Passt ein Kabelname auch umgebrochen nicht in seinen Block, "
              "werden die Felder der Verteilerbelegung größer")
        )
        self.aktion_belegung_waechst.triggered.connect(self.belegung_wachsen)
        einstellungen.addAction(self.aktion_belegung_waechst)
        # Automatisch speichern: von Haus aus aus - es ueberschreibt die
        # Projektdatei ohne Rueckfrage, das soll man selbst gewollt haben.
        self.aktion_auto_speichern = QAction(u("&Automatisch speichern"), self)
        self.aktion_auto_speichern.setCheckable(True)
        self.aktion_auto_speichern.setChecked(
            self.einstellungen.value("auto_speichern", False, type=bool)
        )
        self.aktion_auto_speichern.setStatusTip(
            u("Schreibt einen geänderten Verteiler nach spätestens {0} Sekunden "
              "in seine Datei — nicht bei einem ungespeicherten oder "
              "schreibgeschützten").format(AUTOSPEICHERN_VERZUG // 1000)
        )
        self.aktion_auto_speichern.triggered.connect(self.auto_speichern_schalten)
        einstellungen.addAction(self.aktion_auto_speichern)
        # Einmal am Tag nachsehen, ob es eine neuere Fassung gibt. Wer
        # das nicht will, schaltet es hier ab - dann geht das Programm
        # nie ins Netz.
        self.aktion_updates = QAction(u("Einmal am Tag nach &Updates sehen"), self)
        self.aktion_updates.setCheckable(True)
        self.aktion_updates.setChecked(
            self.einstellungen.value("update_pruefen", True, type=bool)
        )
        self.aktion_updates.setStatusTip(
            u("Fragt die öffentliche Releaseliste; heruntergeladen wird nichts")
        )
        self.aktion_updates.triggered.connect(self.updates_pruefen)
        einstellungen.addAction(self.aktion_updates)
        # Die Uebersicht steht schon; was in der Conf stand, gilt ab jetzt.
        self.uebersicht.wachsen_setzen(self.aktion_belegung_waechst.isChecked())
        einstellungen.addAction(self.aktion_vorlagen)

        # Wie die Vorschau lassen sich Verteileruebersicht und Leistenansicht
        # ausblenden: wer nur tippt, gibt der Leistenansicht die ganze Hoehe,
        # wer nur das Blatt sehen will, der Vorschau das ganze Fenster.
        self.aktion_uebersicht = QAction(u("Verteiler&übersicht anzeigen"), self)
        self.aktion_uebersicht.setCheckable(True)
        self.aktion_uebersicht.setShortcut(QKeySequence("F7"))
        self.aktion_uebersicht.setChecked(
            self.einstellungen.value("uebersicht", True, type=bool)
        )
        self.aktion_uebersicht.triggered.connect(self.uebersicht_zeigen)
        ansicht.addAction(self.aktion_uebersicht)

        self.aktion_leistenansicht = QAction(u("&Leistenansicht anzeigen"), self)
        self.aktion_leistenansicht.setCheckable(True)
        self.aktion_leistenansicht.setShortcut(QKeySequence("F8"))
        self.aktion_leistenansicht.setChecked(
            self.einstellungen.value("leistenansicht", True, type=bool)
        )
        self.aktion_leistenansicht.triggered.connect(self.leistenansicht_zeigen)
        ansicht.addAction(self.aktion_leistenansicht)
        self.uebersicht_zeigen(self.aktion_uebersicht.isChecked())
        self.leistenansicht_zeigen(self.aktion_leistenansicht.isChecked())

        self.aktion_vorschau = QAction(u("&Vorschau anzeigen"), self)
        self.aktion_vorschau.setCheckable(True)
        self.aktion_vorschau.setShortcut(QKeySequence("F9"))
        self.aktion_vorschau.setChecked(
            self.einstellungen.value("vorschau", True, type=bool)
        )
        self.aktion_vorschau.triggered.connect(self.vorschau_zeigen)
        ansicht.addAction(self.aktion_vorschau)
        werkzeuge.addSeparator()
        self._ansichtsknopf_bauen(werkzeuge)
        self.vorschau_zeigen(self.aktion_vorschau.isChecked())

        werkzeugmenue = self.menuBar().addMenu(u("&Tools"))
        werkzeugmenue.setToolTipsVisible(True)
        for art, wie in pruefung.ARTEN:
            aktion(
                u("{0} prüfen…").format(u(wie)),
                lambda _an=False, art=art: self.vorlage_pruefen(art),
                menue=werkzeugmenue,
                hinweis=u("Eine Vorlagendatei lesen und sagen, was darin steht "
                          "— bevor sie in den Arbeitsordner kommt"),
            )

        werkzeugmenue.addSeparator()
        self.aktion_verknuepfen = aktion(
            u("&Projektdateien verknüpfen…"),
            self.verknuepfung_zeigen,
            menue=werkzeugmenue,
            hinweis=u("Sagt, mit welcher Datei die Projektdateien zu "
                      "verknüpfen sind und ob sie es sind"),
        )
        self.aktion_verknuepfen.setEnabled(verknuepfung.moeglich())

        # Erweiterungen tragen sich oberhalb des Trenners ein; darunter
        # steht, womit man sie ein- und ausschaltet. "E&rweiterungen":
        # Alt+E gehoert schon den Einstellungen.
        self.erweiterungsmenue = self.menuBar().addMenu(u("E&rweiterungen"))
        self.erweiterungsmenue.setToolTipsVisible(True)
        self._erweiterungstrenner = self.erweiterungsmenue.addSeparator()
        aktion(u("Erweiterungen &verwalten…"), self.erweiterungen_verwalten,
               menue=self.erweiterungsmenue,
               hinweis=u("Eingebaute und eigene Erweiterungen ein- und ausschalten"))
        self._erweiterungen_einrichten()

        hilfe = self.menuBar().addMenu(u("&Hilfe"))
        aktion(u("&Dokumentation"), self.dokumentation, "F1", menue=hilfe,
               hinweis=u("Was das Programm kann und wie es bedient wird"))
        hilfe.addSeparator()
        # Von Hand nachsehen - unabhaengig davon, ob die taegliche
        # Nachfrage eingeschaltet ist. Wer hier drueckt, will es wissen.
        self.aktion_update_jetzt = aktion(
            u("&Nach Updates sehen…"), self.update_jetzt_suchen, menue=hilfe,
            hinweis=u("Fragt jetzt, ob eine neuere Fassung veröffentlicht ist"),
        )
        aktion(u("Ü&ber Verteilerly"), self.ueber, menue=hilfe)

    # -- Darstellung -------------------------------------------------------

    def thema_anwenden(self, name: str) -> None:
        """Umschalten zwischen hellem und dunklem Erscheinungsbild."""
        from PySide6.QtWidgets import QApplication

        farben = SAETZE.get(name, SAETZE["hell"])
        self.thema_name = farben.name
        anwenden(QApplication.instance(), farben)
        self.uebersicht.farben_setzen(farben)
        self.leistenansicht.farben_setzen(farben)
        self.vorschau.farben_setzen(farben)
        self.einstellungen.setValue("thema", self.thema_name)

    def sprache_waehlen(self, kennung: str) -> None:
        """Die Sprache der Oberfläche merken.

        Gewechselt wird beim nächsten Start: die Menüs, Dialoge und
        Beschriftungen werden einmal beschriftet, wenn das Fenster
        entsteht. Sie hinterher umzuhängen hieße, jedes Widget zweimal zu
        bauen - für eine Einstellung, die selten geändert wird.
        """
        if kennung == sprachen.sprache():
            return
        self.einstellungen.setValue("sprache", kennung)
        self.einstellungen.sync()
        for handlung in self.sprachen_gruppe.actions():
            handlung.setChecked(handlung.data() == kennung)
        QMessageBox.information(
            self,
            u("Sprache"),
            u("Die Oberfläche steht beim nächsten Start auf {0}.").format(
                sprachen.name(kennung)
            ),
        )
        self.statusBar().showMessage(
            u("Sprache: {0} — gilt nach einem Neustart").format(
                sprachen.name(kennung)
            ),
            8000,
        )

    def schreibweise_waehlen(self, kennung: str) -> None:
        """Stellt um, wie Rangierungen geschrieben werden.

        Getippt werden darf weiter jede Form; nur die Anzeige folgt der
        Wahl - im Editor, auf dem Blatt und in Excel und CSV.
        """
        self.schreibweise = schreibweisen.holen(kennung)
        self.einstellungen.setValue("schreibweise", self.schreibweise.id)
        self._schreibweise_anwenden()
        self.statusBar().showMessage(
            u("Rangierungen werden als {0} geschrieben").format(self.schreibweise.beispiel), 6000
        )

    def blattvorlage_waehlen(self) -> None:
        """Auf eine andere Blattvorlage umstellen oder sie umbenennen."""
        dialog = BlattvorlagenDialog(
            self.blattvorlagen, self.vorschau.blattvorlage.id, self,
            ordner=self._blattvorlagenordner(),
            quellen=self._blattvorlagenquellen(),
        )
        genommen = dialog.exec() == BlattvorlagenDialog.DialogCode.Accepted

        for kennung in dialog.geloescht:
            # Eine mitgelieferte Vorlage liegt im Abbild weiter; ohne
            # Vermerk legte der nächste Start sie wieder aus.
            pfade.loeschen_merken(f"{BLATTVORLAGENORDNER}/{kennung}.yaml")
        if dialog.wiederhergestellt:
            self._mitgeliefertes_wiederherstellen(BLATTVORLAGENORDNER)

        if dialog.umbenannt or dialog.geloescht or dialog.wiederhergestellt:
            # Die Dateien liegen jetzt anders - neu einlesen, damit Dialog,
            # Vorschau und Ausgabe dasselbe führen.
            self.blattvorlagen = self._blattvorlagen_laden()
            self.vorschau.blattvorlagen_setzen(
                self.blattvorlagen, self.vorschau.blattvorlage.id
            )
            gesagt = []
            if dialog.umbenannt:
                gesagt.append(
                    mehrzahl(len(dialog.umbenannt), "Blattvorlage", "Blattvorlagen")
                    + u(" umbenannt")
                )
            if dialog.geloescht:
                gesagt.append(
                    mehrzahl(len(dialog.geloescht), "Blattvorlage", "Blattvorlagen")
                    + u(" gelöscht")
                )
            if dialog.wiederhergestellt:
                gesagt.append(u("mitgelieferte Blattvorlagen wiederhergestellt"))
            satz = ", ".join(gesagt)
            self.statusBar().showMessage(satz[:1].upper() + satz[1:], 8000)

        if genommen:
            self.vorschau.blattvorlage_setzen(dialog.gewaehlt())

    def _blattvorlagenordner(self):
        """Wohin eine umbenannte Blattvorlage geschrieben wird."""
        try:
            return pfade.eigener_datenordner() / BLATTVORLAGENORDNER
        except OSError:
            return None

    def _blattvorlagenquellen(self) -> list:
        """Woher ihre Datei kommen kann, wenn sie im Arbeitsordner fehlt."""
        try:
            return list(pfade.blattvorlagenordner_alle())
        except OSError:
            return []

    def _rangiervorlagen_lesen(self) -> list[str]:
        """Die gemerkten Vorlagen; ohne Eintrag die drei des Hauses.

        Gespeichert wird ein Text mit Zeilenumbruechen - eine Liste in
        der Conf laese QSettings je nach Fassung als Text oder als
        Liste zurueck, und dann stuende dort einmal „['direkt']".
        """
        gemerkt = self.einstellungen.value("rangiervorlagen", None)
        if gemerkt is None:
            return list(RANGIERVORLAGEN)
        if isinstance(gemerkt, str):
            gemerkt = gemerkt.splitlines()
        return [str(wert).strip() for wert in gemerkt if str(wert).strip()]

    def rangiervorlagen_bearbeiten(self) -> None:
        """Zeigt die Vorlagen des Rangierfeldes und merkt die Aenderung."""
        dialog = RangiervorlagenDialog(self.rangiervorlagen, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self.rangiervorlagen = dialog.vorlagen()
        self.einstellungen.setValue(
            "rangiervorlagen", "\n".join(self.rangiervorlagen)
        )
        self.leistenansicht.vorlagen_setzen(self.rangiervorlagen)
        self.statusBar().showMessage(
            mehrzahl(len(self.rangiervorlagen), "Vorlage", "Vorlagen")
            + u(" für das Rangierfeld"),
            6000,
        )

    def leistenweise_waehlen(self, kennung: str) -> None:
        """Stellt um, wie die Leisten dieses Verteilers heissen.

        Die Beschriftung gehoert zum **Verteiler** - sie steht in seiner
        Projektdatei, nicht in den Einstellungen des Programms. Eine
        Vorgabe fuer den naechsten neuen gibt es darum nicht; wie bei der
        umgekehrten Belegung faengt jeder neue gezaehlt an und bekommt
        seine Beschriftung im Dialog oder hier. Gezaehlt wird innen weiter
        ab 1, und getippt werden darf beides, gleich was eingestellt ist.
        """
        kennung = einstellungsspeicher.leistenweise(kennung)
        if self.projekt is not None and self.projekt.leisten_schreibweise != kennung:
            self._stand_merken()
            self.projekt.leisten_schreibweise = kennung
            self.veraendert = True
            self._titel_setzen()
            self.aktionen_auffrischen()
        self._leistenweise_anwenden()
        beispiel = dict((k, b) for k, b, _e in LEISTENWEISEN)[kennung]
        self.statusBar().showMessage(
            u("Die Leisten heißen {0}").format(beispiel), 6000
        )

    def belegung_umkehren(self, an: bool) -> None:
        """Dreht die Leserichtung der Verteilerbelegung des offenen Projekts.

        Eine Eigenschaft der Anlage, nicht des Programms: sie steht in der
        Projektdatei und laesst sich zuruecknehmen. Nur das Blattbild der
        Belegung dreht sich - DA 1 bleibt DA 1.
        """
        if self.projekt is None:
            self.aktion_belegung_umgekehrt.setChecked(False)
            return
        if self.projekt.belegung_umgekehrt == bool(an):
            return
        self._stand_merken()
        self.projekt.belegung_umgekehrt = bool(an)
        self.veraendert = True
        self._titel_setzen()
        self.aktionen_auffrischen()
        # Zu sehen ist die Aenderung nur auf der Belegung - also dorthin.
        self._vorschau_anstossen(belegung=True)
        self.statusBar().showMessage(
            u("Die Verteilerbelegung läuft von rechts nach links")
            if an
            else u("Die Verteilerbelegung läuft von links nach rechts"),
            6000,
        )

    @property
    def leisten_schreibweise(self) -> str:
        """Wie die Leisten des offenen Verteilers heissen.

        Ohne Projekt sind die Leisten gezaehlt - dann ist ohnehin nichts
        zu beschriften.
        """
        if self.projekt is not None:
            return einstellungsspeicher.leistenweise(
                self.projekt.leisten_schreibweise
            )
        return LEISTEN_ZAHLEN

    def _leistenname(self, nummer: int) -> str:
        """Wie diese Leiste gerade heisst - "3" oder "C"."""
        return leistenname(nummer, self.leisten_schreibweise)

    def _leistenweise_anwenden(self) -> None:
        """Traegt die Beschriftung in Menue, Ansichten und Vorschau."""
        weise = self.leisten_schreibweise
        for handlung in self.leistenweisen_gruppe.actions():
            handlung.setChecked(handlung.data() == weise)
        self.leistenansicht.leisten_schreibweise_setzen(weise)
        self.uebersicht.leisten_schreibweise_setzen(weise)
        self._vorschau_anstossen()

    def _schreibweise_anwenden(self) -> None:
        # Der Haken folgt dem Zustand, nicht dem Klick: so stimmt das
        # Menue auch, wenn die Schreibweise von anderswo gesetzt wird.
        for handlung in self.schreibweisen_gruppe.actions():
            handlung.setChecked(handlung.data() == self.schreibweise.id)
        self.leistenansicht.schreibweise_setzen(self.schreibweise)
        if self.projekt is not None:
            self.projekt.rangierung_schreibweise = self.schreibweise.id
        self._vorschau_anstossen()

    @property
    def veraendert(self) -> bool:
        """Steht etwas Ungespeichertes da?"""
        return self._veraendert

    @veraendert.setter
    def veraendert(self, wert: bool) -> None:
        # Jeder Weg, der etwas aendert, setzt diesen Merker - darum haengt
        # das automatische Speichern hier und nicht an den einzelnen Wegen
        # (Zuruecknehmen, Leisten beschriften, Belegung umkehren ...).
        self._veraendert = bool(wert)
        takt = getattr(self, "speicher_takt", None)
        if takt is None:
            return
        if self._veraendert:
            self._auto_speichern_anstossen()
        else:
            takt.stop()

    def _titel_setzen(self) -> None:
        teile = ["Verteilerly"]
        if self.projekt is not None:
            name = self.projekt.verteiler.name or u("ohne Namen")
            teile.append(name if not self.pfad else f"{name} — {self.pfad.name}")
        if self.schreibgeschuetzt:
            teile.append(u("(schreibgeschützt)"))
        if self.veraendert:
            teile.append("•")
        self.setWindowTitle("  ".join(teile))

    def schreibschutz_setzen(self, an: bool, grund: str = "") -> None:
        """Nichts laesst sich aendern, und es steht rot daneben.

        Gesperrt wird an jeder Stelle, an der geaendert wird: die
        Leistenansicht gibt keine beschreibbare Zelle mehr her, die
        Uebersicht nimmt kein Kabel mehr an und legt keines um, und die
        Menueeintraege, die am Projekt arbeiten, sind aus
        (``aktionen_auffrischen``). Gelesen, markiert, gesucht und
        ausgegeben wird weiter.
        """
        self.schreibgeschuetzt = bool(an)
        self.schreibschutz_grund = grund if an else ""
        self.leistenansicht.schreibschutz_setzen(
            self.schreibgeschuetzt, self.schreibschutz_grund
        )
        self.uebersicht.schreibschutz_setzen(self.schreibgeschuetzt)
        self.aktionen_auffrischen()

    def _fehler_zeigen(self, text: str) -> None:
        self.statusBar().showMessage(text, 8000)

    def _auswahl_gemeldet(self, stelle) -> None:
        # Auch das Abwählen zählt: „Kabel entfernen“ muss dann wieder aus.
        self.aktionen_auffrischen()
        if stelle is None or self.projekt is None:
            return
        leiste, da = stelle
        kabel = self.projekt.verteiler.kabel_an(leiste, da)
        erste = kabel.erste_da(leiste) if kabel is not None else None
        if erste is not None:
            # Wer ein Kabel anklickt, will seine Adern bearbeiten: die
            # Marke springt auf die erste Doppelader, die es auf dieser
            # Leiste belegt - nicht auf die angeklickte Zelle. Ueber
            # mehrere Leisten hinweg zaehlt die angeklickte. Der Fokus
            # bleibt in der Uebersicht: dort haengen Strg+C und Strg+V
            # an der Leitung, und mit dem Fokus in der Tabelle kopierten
            # sie Zellen statt des Kabels.
            self.leistenansicht.stelle_zeigen(
                Aderadresse(leiste, erste, "a"), fokus=False
            )
        else:
            self.leistenansicht.leiste_zeigen(leiste)
        if kabel is not None:
            self.statusBar().showMessage(u("Leiste {0}, DA {1} — {2}").format(
                self._leistenname(leiste), da, kabel.beschriftung))
        else:
            self.statusBar().showMessage(u("Leiste {0}, DA {1} — frei").format(
                self._leistenname(leiste), da))

    # -- Zurücknehmen ------------------------------------------------------

    def _stand_merken(self) -> None:
        """Legt den Stand *vor* dieser Änderung auf den Stapel.

        Gehalten wird das Projekt als Dict - dieselbe Gestalt, in der es
        auch in seiner Datei steht. Damit taugt ein Stand fuer alles, was
        sich am Verteiler aendern laesst, ohne dass jede Aenderung ihr
        eigenes Rueckwaerts braeuchte.
        """
        if self.projekt is None or self._stand is None:
            return
        self._rueckgaengig.append(self._stand)
        del self._rueckgaengig[:-RUECKGAENGIG_SCHRITTE]
        # Ein neuer Weg: was zurueckgenommen war, ist nicht mehr zu holen.
        self._wiederherstellen.clear()
        self._stand = projektdatei.als_dict(self.projekt)

    def _stand_zeigen(self, stand: dict) -> None:
        """Setzt das Projekt auf einen gemerkten Stand zurück.

        Die gewaehlte Leiste bleibt, wo sie war: wer einen Tippfehler
        zuruecknimmt, will nicht auf Leiste 1 landen.
        """
        leiste = self.leistenansicht.modell.leiste_nr
        projekt = projektdatei.aus_dict(stand)
        self._projekt_setzen(projekt, self.pfad, vorgeschichte=True)
        self.veraendert = True
        self._titel_setzen()
        if leiste is not None:
            self.leistenansicht.leiste_zeigen(leiste)

    def rueckgaengig(self) -> None:
        """Nimmt die letzte Änderung am Verteiler zurück."""
        if self.projekt is None or not self._rueckgaengig:
            return
        self._wiederherstellen.append(projektdatei.als_dict(self.projekt))
        self._stand_zeigen(self._rueckgaengig.pop())
        self.statusBar().showMessage(
            u("Rückgängig gemacht — noch {0} Schritte möglich").format(
                len(self._rueckgaengig)
            ),
            6000,
        )

    def wiederherstellen(self) -> None:
        """Stellt wieder her, was zuletzt zurückgenommen wurde."""
        if self.projekt is None or not self._wiederherstellen:
            return
        self._rueckgaengig.append(projektdatei.als_dict(self.projekt))
        self._stand_zeigen(self._wiederherstellen.pop())
        self.statusBar().showMessage(u("Wiederhergestellt"), 6000)

    def _belegung_geaendert(self) -> None:
        self._stand_merken()
        self.veraendert = True
        # Neu vermessen, nicht nur neu zeichnen: ein frisch getippter
        # Kabelname kann die Felder der Belegung wachsen lassen, und das
        # soll sofort zu sehen sein - nicht erst, wenn der Verteiler das
        # naechste Mal geladen wird.
        self.uebersicht.aktualisieren()
        self._titel_setzen()
        self.aktionen_auffrischen()
        self._vorschau_anstossen()

    def auto_speichern_schalten(self, an: bool) -> None:
        """Schaltet das automatische Speichern - eine Sache des Rechners."""
        self.einstellungen.setValue("auto_speichern", bool(an))
        self.statusBar().showMessage(
            u("Geänderte Verteiler werden automatisch gespeichert") if an
            else u("Es wird nicht mehr automatisch gespeichert"),
            6000,
        )
        if an:
            # Was schon geaendert dasteht, kommt auch dran.
            self._auto_speichern_anstossen()
        else:
            self.speicher_takt.stop()

    def _auto_speichern_anstossen(self) -> None:
        """Zieht den Takt auf, wenn er nicht schon laeuft.

        Nicht neu aufgezogen: wer ohne Pause weitertippt, bekaeme sonst
        nie ein Speichern. Gespeichert wird also spaetestens
        ``AUTOSPEICHERN_VERZUG`` nach der ersten offenen Aenderung.
        """
        if (
            self.aktion_auto_speichern.isChecked()
            and self.veraendert
            and not self.speicher_takt.isActive()
        ):
            self.speicher_takt.start()

    def automatisch_speichern(self) -> bool:
        """Schreibt den Verteiler in seine Datei, ohne zu fragen.

        Nur, wo es nichts zu fragen gibt: eine Datei muss es schon geben
        (sonst braeuchte es den Dateidialog), und schreibgeschuetzt
        bleibt schreibgeschuetzt. Ein Fehler kommt in die Statuszeile,
        nicht in einen Kasten - ein Speichern im Hintergrund soll die
        Arbeit nicht anhalten. Der Stapel zum Zuruecknehmen bleibt.
        """
        if not (
            self.aktion_auto_speichern.isChecked()
            and self.projekt is not None
            and self.pfad is not None
            and self.veraendert
            and not self.schreibgeschuetzt
        ):
            return False
        try:
            projektdatei.speichern(self.projekt, self.pfad)
        except OSError as fehler:
            self.statusBar().showMessage(
                u("Automatisch speichern fehlgeschlagen: {0}").format(fehler)
            )
            return False
        self.veraendert = False
        self._titel_setzen()
        self.aktionen_auffrischen()
        self.statusBar().showMessage(
            u("Automatisch gespeichert: {0}").format(self.pfad.name), 6000
        )
        return True

    def updates_pruefen(self, an: bool) -> None:
        """Schaltet die taegliche Nachfrage nach einer neueren Fassung."""
        self.einstellungen.setValue("update_pruefen", bool(an))
        self.statusBar().showMessage(
            u("Einmal am Tag wird nach einer neueren Fassung gesehen") if an
            else u("Es wird nicht mehr nach Updates gesehen"),
            6000,
        )
        if an:
            self._update_anstossen()

    def _update_anstossen(self) -> None:
        """Sieht nach, wenn es dran ist - in einem eigenen Faden.

        Der Start soll daran nicht haengen: die Anfrage laeuft neben dem
        Fenster her, und was dabei herauskommt, meldet ein Signal. Geht
        etwas schief, kommt nichts - gemeldet wird nur ein Fund.
        """
        if not self.aktion_updates.isChecked() or not aktualisierung.erlaubt():
            return
        if not aktualisierung.faellig(
            str(self.einstellungen.value("update_geprueft", "") or "")
        ):
            return
        # Gemerkt wird vor der Anfrage: ohne Netz soll es nicht bei jedem
        # Start aufs Neue versucht werden.
        self.einstellungen.setValue(
            "update_geprueft", datetime.date.today().isoformat()
        )

        def nachsehen():
            gefunden = aktualisierung.neuere_fassung()
            if not gefunden:
                return
            try:
                self.update_gefunden.emit(gefunden)
            except RuntimeError:
                pass        # Fenster ist inzwischen zu - dann eben nicht

        threading.Thread(target=nachsehen, daemon=True).start()

    def update_jetzt_suchen(self) -> None:
        """Sieht jetzt nach - und sagt in jedem Fall, was herauskam."""
        if not aktualisierung.erlaubt():
            QMessageBox.information(
                self, u("Nach Updates sehen"),
                u("Die Nachfrage ist an diesem Platz abgeschaltet."),
            )
            return
        self.aktion_update_jetzt.setEnabled(False)
        self.statusBar().showMessage(u("Sehe nach, ob es etwas Neueres gibt…"))
        self.einstellungen.setValue(
            "update_geprueft", datetime.date.today().isoformat()
        )

        def nachsehen():
            wie, gefunden = aktualisierung.stand()
            try:
                self.update_geantwortet.emit(wie, gefunden)
            except RuntimeError:
                pass        # Fenster ist inzwischen zu

        threading.Thread(target=nachsehen, daemon=True).start()

    def _update_antwort(self, wie: str, gefunden: object) -> None:
        """Zeigt, was die Nachfrage von Hand ergeben hat."""
        self.aktion_update_jetzt.setEnabled(True)
        self.statusBar().clearMessage()
        titel = u("Nach Updates sehen")
        if wie == aktualisierung.NEUER and isinstance(gefunden, dict):
            QMessageBox.information(
                self, titel,
                u("Neuere Fassung {0} ist verfügbar.\n\n{1}").format(
                    gefunden.get("fassung", ""), gefunden.get("seite", "")
                ),
            )
        elif wie == aktualisierung.AKTUELL:
            QMessageBox.information(
                self, titel,
                u("Diese Fassung ist die neueste: {0}").format(VERSION),
            )
        else:
            QMessageBox.information(
                self, titel,
                u("Die Releaseliste war nicht zu erreichen. Bitte prüfen "
                  "Sie die Internetverbindung."),
            )

    def _update_melden(self, gefunden: dict) -> None:
        """Sagt in der Statuszeile, dass es etwas Neueres gibt."""
        self.statusBar().showMessage(
            u("Neuere Fassung {0} ist verfügbar: {1}").format(
                gefunden.get("fassung", ""), gefunden.get("seite", "")
            ),
            30000,
        )

    def belegung_wachsen(self, an: bool) -> None:
        """Duerfen die Felder der Verteilerbelegung fuer lange Namen wachsen?

        Eine Anzeigesache des Bearbeitungsfensters: sie steht in der
        ``Verteilerly.conf`` und ruehrt weder das Projekt noch das Blatt
        an - auf dem Blatt entscheidet die Blattvorlage ueber die Groesse.
        """
        self.einstellungen.setValue("belegung_waechst", bool(an))
        self.uebersicht.wachsen_setzen(bool(an))
        self.statusBar().showMessage(
            u("Die Belegung passt sich langen Kabelnamen an") if an
            else u("Die Belegung behält ihre Feldgröße — lange Namen werden "
                   "gekürzt"),
            6000,
        )

    def kuerzung_zeigen(self, an: bool) -> None:
        """Schaltet den Zusatz am gekuerzten Kabel ein und aus.

        Eine Anzeigesache wie die Schreibweise der Rangierungen: sie
        steht in der ``Verteilerly.conf``, nicht in der Projektdatei -
        am Kabel aendert sich nichts, nur am Blatt.
        """
        self.einstellungen.setValue("kuerzung_zeigen", bool(an))
        if self.projekt is not None:
            self.projekt.kuerzung_zeigen = bool(an)
        self.leistenansicht.aktualisieren()
        self._vorschau_anstossen()
        self.statusBar().showMessage(
            u("Kürzung am Kabel wird angezeigt") if an
            else u("Kürzung am Kabel wird nicht angezeigt — der Name steht "
                   "dort größer"),
            6000,
        )

    def _blattvorlage_gemerkt(self, kennung: str) -> None:
        self.einstellungen.setValue("blattvorlage", kennung)
        self.statusBar().showMessage(
            u("Blattvorlage: {0}").format(self.blattvorlagen.holen(kennung).name), 6000
        )

    def _leiste_gewechselt(self, nummer: int) -> None:
        """Die Vorschau folgt der bearbeiteten Leiste."""
        self.vorschau.blatt_zeigen(f"Leiste {self._leistenname(nummer)}")

    def vorschau_zeigen(self, an: bool) -> None:
        self.vorschau.setVisible(an)
        self.einstellungen.setValue("vorschau", bool(an))
        if an:
            self._vorschau_auffrischen()

    def uebersicht_zeigen(self, an: bool) -> None:
        """Blendet die Verteileruebersicht ein oder aus."""
        self.uebersichtsbereich.setVisible(an)
        self.einstellungen.setValue("uebersicht", bool(an))
        self._linke_seite_anpassen()

    def leistenansicht_zeigen(self, an: bool) -> None:
        """Blendet die Leistenansicht ein oder aus."""
        self.leistenansicht.setVisible(an)
        self.einstellungen.setValue("leistenansicht", bool(an))
        self._linke_seite_anpassen()

    def _linke_seite_anpassen(self) -> None:
        """Sind Uebersicht und Leistenansicht aus, gehoert der Platz der Vorschau."""
        self.teiler.setVisible(
            not (self.uebersichtsbereich.isHidden() and self.leistenansicht.isHidden())
        )

    def _vorschau_anstossen(self, belegung: bool = False) -> None:
        """Sammelt schnelle Aenderungen, statt bei jedem Tastendruck neu zu bauen.

        ``belegung`` laesst die Vorschau danach die Verteilerbelegung
        zeigen - fuer Aenderungen, die man nur dort sieht.
        """
        self._vorschau_belegung = self._vorschau_belegung or belegung
        if self.vorschau.isVisible():
            self.vorschau_takt.start()

    def _vorschau_auffrischen(self) -> None:
        self.vorschau.aktualisieren()
        # Wer eine Aenderung am Belegungsblatt angestossen hat, will sie
        # auch sehen: dieses Blatt geht dann dem der gewaehlten Leiste vor.
        if self._vorschau_belegung:
            self._vorschau_belegung = False
            if self.vorschau.belegung_zeigen():
                return
        nummer = self.leistenansicht.modell.leiste_nr
        if nummer is not None:
            self.vorschau.blatt_zeigen(f"Leiste {self._leistenname(nummer)}")

    # -- Projekt -----------------------------------------------------------

    def _projekt_setzen(
        self,
        projekt: Projekt | None,
        pfad: pathlib.Path | None,
        vorgeschichte: bool = False,
        schreibgeschuetzt: bool = False,
        grund: str = "",
    ) -> None:
        """Zeigt ein Projekt - ein neues, ein geoeffnetes, ein zurueckgenommenes.

        ``vorgeschichte`` behaelt die Staende zum Zuruecknehmen. Nur das
        Zuruecknehmen selbst setzt es: ein anderes Projekt hat eine
        andere Vorgeschichte, und ein Stand von vorhin gehoerte zu einem
        anderen Verteiler - und derselben Datei, also bleibt dabei auch
        der Schreibschutz stehen.
        """
        self.projekt = projekt
        self.pfad = pfad
        self.veraendert = False
        if not vorgeschichte:
            self.schreibschutz_setzen(schreibgeschuetzt, grund)
        if not vorgeschichte:
            self._rueckgaengig.clear()
            self._wiederherstellen.clear()
        self._stand = (
            projektdatei.als_dict(projekt) if projekt is not None else None
        )
        verteiler = projekt.verteiler if projekt else None
        if projekt is not None:
            projekt.rangierung_schreibweise = self.schreibweise.id
            projekt.kuerzung_zeigen = self.aktion_kuerzung.isChecked()
        self.uebersicht.verteiler_setzen(verteiler)
        self.leistenansicht.verteiler_setzen(verteiler)
        self.leistenansicht.schreibweise_setzen(self.schreibweise)
        self.leistenansicht.vorlagen_setzen(self.rangiervorlagen)
        # Wie die Leisten heissen, bringt das Projekt mit - Menue und
        # Ansichten folgen ihm, nicht umgekehrt.
        self._leistenweise_anwenden()
        self.vorschau.projekt_setzen(projekt)
        self.aktionen_auffrischen()
        self._titel_setzen()

    def aktionen_auffrischen(self) -> None:
        """Graut aus, was gerade nicht geht.

        Ein Menüeintrag, der nichts tun kann, soll das zeigen, statt beim
        Anklicken eine Meldung zu bringen. Der Statushinweis am Eintrag
        sagt, was fehlt - er erscheint auch bei ausgegrauten Einträgen.
        """
        offen = self.projekt is not None
        # Schreibgeschuetzt bleibt alles zu lesen, zu suchen und
        # auszugeben - nur geaendert wird nichts mehr.
        aenderbar = offen and not self.schreibgeschuetzt
        # Der Haken zeigt, wie das offene Projekt dasteht - ohne Projekt
        # gibt es nichts zu umkehren.
        self.aktion_belegung_umgekehrt.setEnabled(aenderbar)
        self.aktion_belegung_umgekehrt.setChecked(
            offen and self.projekt.belegung_umgekehrt
        )
        # Ebenso die Beschriftung: sie gehoert dem offenen Verteiler.
        self.leistennamen_menue.setEnabled(aenderbar)
        for handlung in self.leistenweisen_gruppe.actions():
            handlung.setChecked(handlung.data() == self.leisten_schreibweise)
        self.aktion_rueckgaengig.setEnabled(
            aenderbar and bool(self._rueckgaengig)
        )
        self.aktion_wiederherstellen.setEnabled(
            aenderbar and bool(self._wiederherstellen)
        )
        for handlung in (
            self.aktion_speichern_unter,
            self.aktion_pdf,
            self.aktion_xlsx,
            self.aktion_csv,
            self.aktion_vorlage,
            self.aktion_suchen,
            self.aktion_export,
        ):
            handlung.setEnabled(offen)
        for handlung in (self.aktion_kabel, self.aktion_projektdaten):
            handlung.setEnabled(aenderbar)
        self.export_knopf.setEnabled(offen)
        self.exportmenue.setEnabled(offen)
        for handlung in getattr(self, "projektknoepfe", ()):
            handlung.setEnabled(offen)

        # Speichern nur, wenn es etwas zu speichern gibt: ungesicherte
        # Änderungen oder eine Datei, die es noch nicht gibt.
        self.aktion_speichern.setEnabled(
            offen and not self.schreibgeschuetzt
            and (self.veraendert or self.pfad is None)
        )
        hat_kabel = self._kabel_der_auswahl() is not None
        self.aktion_kabel_weg.setEnabled(hat_kabel and not self.schreibgeschuetzt)
        # Nur bei einer geteilt aufgelegten Leitung ist ein einzelnes
        # Stück eine eigene Wahl.
        self.aktion_abschnitt_weg.setEnabled(
            self._abschnitt_der_auswahl() is not None
            and not self.schreibgeschuetzt
        )
        self.aktion_kabel_aendern.setEnabled(
            hat_kabel and not self.schreibgeschuetzt
        )
        # Nur wenn es ueberhaupt etwas aufzulegen gibt.
        self.aktion_restleitungen.setEnabled(
            aenderbar and self.uebersicht.gekuerzte_leitungen > 0
        )

    def _kabel_der_auswahl(self):
        """Das Kabel an der ausgewählten Doppelader, wenn dort eines liegt."""
        if self.projekt is None or self.uebersicht.auswahl is None:
            return None
        leiste, da = self.uebersicht.auswahl
        return self.projekt.verteiler.kabel_an(leiste, da)

    def _abschnittsort(self, abschnitt) -> str:
        """Wo ein Stück liegt - in der eingestellten Schreibweise."""
        return u("Leiste {0}, DA {1}–{2}").format(
            leistenname(abschnitt.leiste, self.leisten_schreibweise),
            abschnitt.start_da,
            abschnitt.end_da,
        )

    def _abschnitt_der_auswahl(self):
        """Kabel und Stücknummer an der Auswahl - nur bei geteilter Leitung.

        Liegt die Leitung in einem Stück, gibt es nichts einzeln
        abzunehmen: dann wird sie ganz entfernt, und das sagt der andere
        Eintrag.
        """
        kabel = self._kabel_der_auswahl()
        if kabel is None or len(kabel.abschnitte) < 2:
            return None
        leiste, da = self.uebersicht.auswahl
        nummer = self.projekt.verteiler.kabel_abschnitt_an(kabel, leiste, da)
        return None if nummer is None else (kabel, nummer)

    def _darf_verwerfen(self) -> bool:
        if not self.veraendert:
            return True
        antwort = frage(
            self,
            u("Änderungen verwerfen?"),
            u("Der Verteiler wurde geändert und noch nicht gespeichert."),
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )
        if antwort == QMessageBox.StandardButton.Save:
            return self.speichern()
        return antwort == QMessageBox.StandardButton.Discard

    def neuer_verteiler(self) -> None:
        if not self._darf_verwerfen():
            return
        # Die gemerkten Vorgaben stehen schon im Dialog und sind dort für
        # diesen Verteiler zu ändern.
        gemerkt, ausgeblendet = einstellungsspeicher.briefkopf_laden(
            self.einstellungen
        )
        # Angehakt ist jedes Feld, auch ein leeres - abgewaehlt ist nur,
        # was in den Vorgaben ausdruecklich abgewaehlt steht.
        dialog = NeuerVerteilerDialog(
            self.vorlagen, self, self._vorlagenordner(), gemerkt, ausgeblendet,
            self.blattvorlagen, self.vorschau.blattvorlage.id,
        )
        if dialog.exec() != NeuerVerteilerDialog.DialogCode.Accepted:
            return
        self.vorschau.blattvorlage_setzen(dialog.blattvorlage())
        # Was der Dialog trägt, gilt; die Vorgaben füllen nur auf.
        projekt = self.neues_projekt(dialog.projekt())
        self._projekt_setzen(projekt, None)
        uebernommen = len(projekt.briefkopf)
        self.statusBar().showMessage(
            u("Neuer Verteiler: {0} DA auf {1}").format(
                self.projekt.verteiler.da_gesamt,
                mehrzahl(len(self.projekt.verteiler.alle_leisten), "Leiste", "Leisten"),
            )
            + (
                u(", {0} Felder Projektdaten übernommen").format(uebernommen)
                if uebernommen
                else ""
            )
        )

    def neues_projekt(self, angaben) -> Projekt:
        """Ein frisches Projekt mit den gemerkten Vorgaben.

        ``angaben`` ist ein Verteiler oder ein fertiges Projekt; im
        zweiten Fall bleibt stehen, was schon eingetragen ist - ergaenzt
        wird nur, was fehlt.
        """
        if isinstance(angaben, Projekt):
            projekt = angaben
        else:
            # Kein Dialog, kein Haken: gezaehlte Leisten, Belegung von
            # links nach rechts - beides gehoert dem Verteiler und ist
            # unter Einstellungen zu aendern.
            projekt = Projekt(verteiler=angaben)
        return einstellungsspeicher.briefkopf_uebernehmen(
            self.einstellungen, projekt
        )

    def paket_sichern(self) -> None:
        """Vorlagen, Kabeltypen und Einstellungen in eine Datei packen."""
        vorhanden = paket.bestand(
            pfade.eigener_datenordner(), pfade.einstellungsdatei()
        )
        wahl = PaketDialog(
            "Vorlagen und Einstellungen sichern",
            vorhanden,
            self,
            u("Was soll in das Paket?"),
            u("Sichern…"),
        )
        if wahl.exec() != PaketDialog.DialogCode.Accepted:
            return
        teile = wahl.auswahl()

        vorschlag = pathlib.Path.home() / f"Verteilerly-{VERSION}.zip"
        name, _ = QFileDialog.getSaveFileName(
            self, u("Vorlagen und Einstellungen sichern"), str(vorschlag), PAKETFILTER
        )
        if not name:
            return
        # Was gleich eingepackt wird, soll auf der Platte stehen.
        self.einstellungen.sync()
        try:
            bericht = paket.sichern(
                pathlib.Path(name),
                pfade.eigener_datenordner(),
                pfade.einstellungsdatei(),
                teile,
            )
        except paket.PaketFehler as fehler:
            QMessageBox.critical(self, u("Nicht gesichert"), str(fehler))
            return
        self.statusBar().showMessage(
            u("Gesichert nach {0}: {1}").format(name, self._paketbericht(bericht)), 12000
        )

    def paket_einspielen(self) -> None:
        """Ein gesichertes Paket zurueckholen."""
        name, _ = QFileDialog.getOpenFileName(
            self, u("Vorlagen und Einstellungen einspielen"), "", PAKETFILTER
        )
        if not name:
            return
        try:
            vorschau = paket.inhalt(pathlib.Path(name))
        except paket.PaketFehler as fehler:
            QMessageBox.critical(self, u("Kein Paket"), str(fehler))
            return

        wahl = PaketDialog(
            u("Paket einspielen"),
            vorschau,
            self,
            u(
                "Erstellt am {0} mit Verteilerly {1}. Was soll eingespielt "
                "werden? Gleichnamige Dateien im Arbeitsordner werden "
                "ersetzt; alles andere bleibt stehen."
            ).format(
                vorschau.get("erstellt", u("unbekannt")),
                vorschau.get("version", "?"),
            ),
            u("Einspielen"),
        )
        if wahl.exec() != PaketDialog.DialogCode.Accepted:
            return
        teile = wahl.auswahl()

        # Die Einstellungen gehen nicht als Datei an ihren Platz, sondern
        # Wert fuer Wert durch die laufenden QSettings: ein Dateitausch
        # unter ihnen faellt ihnen nicht zuverlaessig auf.
        with tempfile.TemporaryDirectory() as ordner:
            zwischen = pathlib.Path(ordner) / paket.CONFNAME
            try:
                bericht = paket.einspielen(
                    pathlib.Path(name),
                    pfade.eigener_datenordner(),
                    zwischen,
                    teile,
                )
            except paket.PaketFehler as fehler:
                QMessageBox.critical(self, u("Nicht eingespielt"), str(fehler))
                return
            if bericht.get("einstellungen"):
                self._einstellungen_uebernehmen(zwischen)

        self._nach_dem_einspielen()
        self.statusBar().showMessage(
            u("Eingespielt: {0}").format(self._paketbericht(bericht)), 12000
        )

    def _paketbericht(self, bericht: dict) -> str:
        teile = [
            f"{bericht.get(name, 0)} {u(beschriftung)}"
            for name, beschriftung in (
                ("vorlagen", "Verteilervorlagen"),
                ("blattvorlagen", "Blattvorlagen"),
                ("kabeltypen", "Kabeltypen"),
            )
        ]
        if bericht.get("einstellungen"):
            teile.append(u("die Einstellungen"))
        return ", ".join(teile)

    def _einstellungen_uebernehmen(self, datei: pathlib.Path) -> None:
        """Traegt die uebernehmbaren Werte einer eingespielten Datei ein.

        Nur die Positivliste ``_darf_uebernehmen`` kommt mit; alles andere
        bleibt, wie es auf diesem Rechner steht. So kann ein Paket aus
        fremder Hand weder eine Zustimmung zum Senden an einen fremden
        Server mitliefern noch eine Erweiterung einschalten (Audit 3).
        Geleert wird dabei nichts: ein hier gesetzter Schluessel, den das
        Paket nicht kennt, soll stehen bleiben.
        """
        quelle = QSettings(str(datei), QSettings.Format.IniFormat)
        for schluessel in quelle.allKeys():
            if _darf_uebernehmen(schluessel):
                self.einstellungen.setValue(schluessel, quelle.value(schluessel))
        self.einstellungen.sync()

    def _nach_dem_einspielen(self) -> None:
        """Das Eingespielte gilt sofort - ohne Neustart."""
        self.vorlagen = self._vorlagen_laden()
        self.blattvorlagen = self._blattvorlagen_laden()
        self.kabeltypen = Kabeltypen.laden(pfade.kabeltypenordner())

        self.vorschau.blattvorlagen_setzen(
            self.blattvorlagen, str(self.einstellungen.value("blattvorlage", ""))
        )
        self.thema_anwenden(str(self.einstellungen.value("thema", self.thema_name)))
        self.schreibweise = schreibweisen.holen(
            self.einstellungen.value("schreibweise", self.schreibweise.id)
        )
        self.rangiervorlagen = self._rangiervorlagen_lesen()
        self.leistenansicht.vorlagen_setzen(self.rangiervorlagen)
        self._schreibweise_anwenden()
        self._leistenweise_anwenden()
        self.vorschau.aktualisieren()

    def vorgaben_bearbeiten(self) -> None:
        """Was bei jedem neuen Verteiler schon dastehen soll.

        Firma, Kürzel, Ersteller - was sich nicht von Verteiler zu
        Verteiler ändert. Gemerkt wird nur, was hier eingetragen ist;
        bearbeitete Projektdaten ändern die Vorgaben nicht mehr von
        selbst, sonst überschriebe der letzte Kunde sie ungefragt.
        """
        briefkopf, ausgeblendet = einstellungsspeicher.briefkopf_laden(
            self.einstellungen
        )
        muster = Projekt(
            briefkopf=briefkopf,
            ausgeblendet=ausgeblendet,
            beschriftungen=einstellungsspeicher.beschriftungen_laden(
                self.einstellungen
            ),
        )
        dialog = ProjektdatenDialog(muster, self, vorgaben=True, quelle=self.projekt)
        if dialog.exec() != ProjektdatenDialog.DialogCode.Accepted:
            return
        dialog.uebernehmen()
        einstellungsspeicher.briefkopf_sichern(self.einstellungen, muster)
        self.statusBar().showMessage(
            u("Vorgaben gemerkt: {0} Felder stehen im nächsten neuen Verteiler schon da").format(len(muster.briefkopf)),
            8000,
        )

    def oeffnen(self) -> None:
        self._oeffnen_lassen(False)

    def schreibgeschuetzt_oeffnen(self) -> None:
        """Dieselbe Datei, nur ohne Weg zurueck auf die Platte."""
        self._oeffnen_lassen(True)

    def _oeffnen_lassen(self, schreibgeschuetzt: bool) -> None:
        if not self._darf_verwerfen():
            return
        titel = (
            u("Verteiler schreibgeschützt öffnen") if schreibgeschuetzt
            else u("Verteiler öffnen")
        )
        name, _ = QFileDialog.getOpenFileName(self, titel, "", DATEIFILTER)
        if name:
            self.datei_oeffnen(pathlib.Path(name), schreibgeschuetzt)

    def datei_oeffnen(
        self, pfad: pathlib.Path, schreibgeschuetzt: bool = False
    ) -> bool:
        """Oeffnet diese Datei - aus dem Dialog wie vom Doppelklick.

        Der Weg ueber die Dateiverwaltung kommt ohne Dialog hierher; was
        schiefgeht, wird darum hier gemeldet und nicht weitergereicht.

        Schreibgeschuetzt ist die Datei auch dann, wenn das Dateisystem
        sie nicht schreiben laesst: sonst faende man es erst beim
        Speichern heraus, mit der Arbeit im Ruecken.
        """
        pfad = pathlib.Path(pfad)
        try:
            projekt = projektdatei.laden(pfad)
        except (ModellFehler, OSError) as fehler:
            QMessageBox.critical(self, u("Öffnen fehlgeschlagen"), str(fehler))
            return False
        grund = ""
        if schreibgeschuetzt:
            grund = u("So geöffnet: {0}").format(pfad)
        elif not os.access(pfad, os.W_OK):
            schreibgeschuetzt = True
            grund = u("Die Datei lässt sich nicht schreiben: {0}").format(pfad)
        self._projekt_setzen(
            projekt, pfad, schreibgeschuetzt=schreibgeschuetzt, grund=grund
        )
        meldung = (
            u("Schreibgeschützt geöffnet: {0}").format(pfad) if schreibgeschuetzt
            else u("Geöffnet: {0}").format(pfad)
        )
        fremde = self._fremde_vermerke()
        if fremde:
            # Die Statuszeile hat nur eine Zeile: ein Verteiler voller
            # alter Vermerke nennt die ersten, nicht alle.
            gezeigt = ", ".join(fremde[:VERMERKE_GEZEIGT])
            if len(fremde) > VERMERKE_GEZEIGT:
                gezeigt += " …"
            meldung += u(" — {0} stehen nicht in den Vorlagen: {1}").format(
                mehrzahl(len(fremde), "Vermerk", "Vermerke"), gezeigt
            )
        self.statusBar().showMessage(meldung)
        self._zuletzt_merken(pfad)
        return True

    # -- Zuletzt geoeffnet --------------------------------------------------

    def _zuletzt_merken(self, pfad: pathlib.Path) -> None:
        einstellungsspeicher.zuletzt_merken(self.einstellungen, pfad)
        self.zuletzt_menue_auffrischen()

    def zuletzt_menue_auffrischen(self) -> None:
        """Baut *Datei ▸ Zuletzt geöffnet* aus der Conf neu.

        Je Datei ein Eintrag mit Nummer und Dateinamen, der ganze Pfad steht
        im Hinweis; tragen zwei denselben Namen, kommt der Ordner dazu.
        Ob eine Datei noch da ist, wird erst beim Oeffnen gefragt - ein
        Netzlaufwerk soll das Menue nicht aufhalten. Die Eintraege tragen
        die Eigenschaft ``verlauf``: sie wechseln und stehen darum nicht in
        der Kuerzeltabelle der Hilfe.
        """
        menue = self.zuletzt_menue
        menue.clear()
        pfade = [pathlib.Path(p) for p in einstellungsspeicher.zuletzt_geoeffnet(self.einstellungen)]
        namen = [p.name for p in pfade]
        for nummer, pfad in enumerate(pfade, start=1):
            name = pfad.name
            if namen.count(name) > 1:
                name = f"{name} — {pfad.parent.name or pfad.parent}"
            handlung = menue.addAction(f"&{nummer} {name.replace('&', '&&')}")
            handlung.setToolTip(str(pfad))
            handlung.setStatusTip(str(pfad))
            handlung.setProperty("verlauf", True)
            handlung.triggered.connect(
                lambda _an=False, ziel=pfad: self.zuletzt_oeffnen(ziel)
            )
        if not pfade:
            leer = menue.addAction(u("(noch keine)"))
            leer.setEnabled(False)
            leer.setProperty("verlauf", True)
        menue.addSeparator()
        leeren = menue.addAction(u("Liste &leeren"))
        leeren.setStatusTip(u("Vergisst die zuletzt geöffneten Verteiler"))
        leeren.setEnabled(bool(pfade))
        leeren.triggered.connect(self.zuletzt_leeren)

    def zuletzt_oeffnen(self, pfad: pathlib.Path) -> bool:
        """Oeffnet einen Eintrag der Liste - wie *Öffnen*, nur ohne Dialog."""
        if not self._darf_verwerfen():
            return False
        if not pathlib.Path(pfad).is_file():
            einstellungsspeicher.zuletzt_vergessen(self.einstellungen, pfad)
            self.zuletzt_menue_auffrischen()
            QMessageBox.warning(
                self, u("Öffnen fehlgeschlagen"),
                u("Die Datei gibt es nicht mehr; sie ist aus der Liste genommen:\n{0}").format(pfad),
            )
            return False
        return self.datei_oeffnen(pathlib.Path(pfad))

    def zuletzt_leeren(self) -> None:
        einstellungsspeicher.zuletzt_vergessen(self.einstellungen)
        self.zuletzt_menue_auffrischen()

    def _fremde_vermerke(self) -> list[str]:
        """Vermerke des offenen Projekts, die keine Vorlage kennt.

        Ein Verteiler aus der Zeit des freien Textes kann beliebige
        Vermerke tragen. Sie bleiben stehen und lassen sich auch
        bestaetigen; damit sie nicht unbemerkt die einzigen ihrer Art
        bleiben, sagt das Oeffnen, welche es sind - wer sie braucht,
        nimmt sie in die Vorlagen auf.
        """
        if self.projekt is None:
            return []
        return fremde_vermerke(self.projekt, self.rangiervorlagen)

    def speichern(self) -> bool:
        if self.projekt is None:
            return False
        # Schreibgeschuetzt gibt es nur einen Weg: unter neuem Namen.
        # Auch die Rueckfrage beim Schliessen kommt hier vorbei.
        if self.pfad is None or self.schreibgeschuetzt:
            return self.speichern_unter()
        try:
            projektdatei.speichern(self.projekt, self.pfad)
        except OSError as fehler:
            QMessageBox.critical(self, u("Speichern fehlgeschlagen"), str(fehler))
            return False
        self.veraendert = False
        self._titel_setzen()
        self.aktionen_auffrischen()
        self.statusBar().showMessage(u("Gespeichert: {0}").format(self.pfad))
        self._zuletzt_merken(self.pfad)
        return True

    def speichern_unter(self) -> bool:
        if self.projekt is None:
            return False
        vorschlag = self.projekt.verteiler.name or "verteiler"
        name, _ = QFileDialog.getSaveFileName(
            self, u("Verteiler speichern"), f"{vorschlag}{DATEIENDUNG}", DATEIFILTER
        )
        if not name:
            return False
        self.pfad = pathlib.Path(name)
        # Die neue Datei gehoert dem Anwender - der Schutz galt der alten.
        self.schreibschutz_setzen(False)
        return self.speichern()

    # -- Ausgabe -----------------------------------------------------------

    def _ausgabeziel(self, endung: str, filter_: str) -> pathlib.Path | None:
        """Schlaegt den Projektnamen als Dateinamen vor."""
        if self.projekt is None:
            return None
        stamm = self.pfad.name.split(".")[0] if self.pfad else ""
        stamm = stamm or self.projekt.verteiler.name or "verteiler"
        ordner = self.pfad.parent if self.pfad else pathlib.Path.home()
        name, _ = QFileDialog.getSaveFileName(
            self, u("Ausgeben nach"), str(ordner / f"{stamm}{endung}"), filter_
        )
        return pathlib.Path(name) if name else None

    # -- Export ------------------------------------------------------------

    def _exportknopf_bauen(self, werkzeuge) -> None:
        """Ein Knopf mit Pfeil: links das gewählte Format, rechts die Wahl.

        Auf dem Knopf steht, was ein Druck bewirkt - "Export (PDF)". Der
        Pfeil öffnet dasselbe Menü, das auch unter *Datei ▸ Exportieren*
        steht; was dort gewählt wird, steht danach auf dem Knopf und
        bleibt bis zum nächsten Mal.
        """
        self.aktion_export = QAction(self)
        self.aktion_export.triggered.connect(self.exportieren)
        self.export_knopf = QToolButton(self)
        self.export_knopf.setDefaultAction(self.aktion_export)
        self.export_knopf.setMenu(self.exportmenue)
        self.export_knopf.setPopupMode(
            QToolButton.ToolButtonPopupMode.MenuButtonPopup
        )
        self.export_knopf.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextOnly
        )
        werkzeuge.addWidget(self.export_knopf)
        self.exportformat_setzen(
            str(self.einstellungen.value("exportformat", "pdf")), ausgeben=False
        )

    def _entfernenknopf_bauen(self, werkzeuge) -> None:
        """Ein Knopf mit Pfeil wie beim Export: links die ganze Leitung.

        Ein Druck nimmt die Leitung ganz herunter - das ist der
        Regelfall, und er behaelt sein Kürzel. Der Pfeil klappt dieselben
        zwei Einträge auf, die auch unter *Bearbeiten* stehen; liegt die
        Leitung nur in einem Stück, ist der zweite ausgegraut.
        """
        self.entfernenmenue = QMenu(self)
        self.entfernenmenue.setToolTipsVisible(True)
        self.entfernenmenue.addAction(self.aktion_kabel_weg)
        self.entfernenmenue.addAction(self.aktion_abschnitt_weg)
        self.entfernen_knopf = QToolButton(self)
        self.entfernen_knopf.setDefaultAction(self.aktion_kabel_weg)
        self.entfernen_knopf.setMenu(self.entfernenmenue)
        self.entfernen_knopf.setPopupMode(
            QToolButton.ToolButtonPopupMode.MenuButtonPopup
        )
        self.entfernen_knopf.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextOnly
        )
        werkzeuge.addWidget(self.entfernen_knopf)

    def _ansichtsaktionen(self) -> dict[str, QAction]:
        """Die drei Bereiche des Fensters und ihre Schalter unter *Ansicht*."""
        return {
            "uebersicht": self.aktion_uebersicht,
            "leistenansicht": self.aktion_leistenansicht,
            "vorschau": self.aktion_vorschau,
        }

    def _ansichtsknopf_bauen(self, werkzeuge) -> None:
        """Ein Knopf mit Pfeil wie der Exportknopf: links der gewaehlte Bereich.

        Auf dem Knopf steht, welchen Bereich ein Druck ein- und ausblendet;
        eingedrueckt ist er, solange der Bereich zu sehen ist. Der Pfeil
        klappt die drei Bereiche auf - eine Wahl dort schaltet sofort und
        legt den Bereich auf den Knopf. Die Eintraege sind eigene Aktionen,
        deren Haken den Schaltern unter *Ansicht* folgen: haengten dort
        dieselben Aktionen, stellten auch F7/F8 den Knopf um.
        """
        self.ansichtsmenue = QMenu(self)
        self.ansichtswahl: dict[str, QAction] = {}
        for kennung, aktion in self._ansichtsaktionen().items():
            eintrag = QAction(aktion.text(), self.ansichtsmenue)
            eintrag.setCheckable(True)
            eintrag.setChecked(aktion.isChecked())
            aktion.toggled.connect(eintrag.setChecked)
            eintrag.triggered.connect(
                lambda _an=False, kennung=kennung: self._ansicht_gewaehlt(kennung)
            )
            self.ansichtsmenue.addAction(eintrag)
            self.ansichtswahl[kennung] = eintrag
        self.ansicht_knopf = QToolButton(self)
        self.ansicht_knopf.setMenu(self.ansichtsmenue)
        self.ansicht_knopf.setPopupMode(
            QToolButton.ToolButtonPopupMode.MenuButtonPopup
        )
        self.ansicht_knopf.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextOnly
        )
        werkzeuge.addWidget(self.ansicht_knopf)
        self.ansichtsknopf_setzen(
            str(self.einstellungen.value("ansichtsknopf", "vorschau"))
        )

    def ansichtsknopf_setzen(self, kennung: str) -> None:
        """Legt fest, welchen Bereich ein Druck auf den Knopf schaltet."""
        aktionen = self._ansichtsaktionen()
        if kennung not in aktionen:
            kennung = "vorschau"
        self.ansicht_knopf.setDefaultAction(aktionen[kennung])
        self.ansichtsknopf = kennung
        self.einstellungen.setValue("ansichtsknopf", kennung)

    def _ansicht_gewaehlt(self, kennung: str) -> None:
        """Wie beim Export: die Wahl wirkt sofort und bleibt auf dem Knopf."""
        self.ansichtsknopf_setzen(kennung)
        self._ansichtsaktionen()[kennung].trigger()

    def exportformat_setzen(self, kennung: str, ausgeben: bool = True) -> None:
        """Merkt das Format, beschriftet den Knopf - und gibt aus."""
        bekannt = {k: (name, ruf) for k, name, ruf in EXPORTFORMATE}
        if kennung not in bekannt:
            kennung = "pdf"
        self.exportformat = kennung
        self.einstellungen.setValue("exportformat", kennung)
        name = bekannt[kennung][0]
        self.aktion_export.setText(u("Export ({0})").format(name))
        hinweis = u("Gibt den Verteiler als {0} aus; der Pfeil wählt das Format").format(
            name
        )
        self.aktion_export.setStatusTip(hinweis)
        self.aktion_export.setToolTip(hinweis)
        if ausgeben:
            getattr(self, bekannt[kennung][1])()

    def exportieren(self) -> None:
        """Der Knopf selbst: ausgeben, was daneben steht."""
        bekannt = {k: ruf for k, _, ruf in EXPORTFORMATE}
        getattr(self, bekannt.get(self.exportformat, "pdf_ausgeben"))()

    def pdf_ausgeben(self) -> None:
        """PDF ist das Pflichtformat - welche Blaetter hinein, fragt ein Dialog."""
        self._format_merken("pdf")
        if self.projekt is None:
            return
        blattarten = self._pdf_blaetter_waehlen()
        if not blattarten:
            return
        ziel = self._ausgabeziel(".pdf", PDFFILTER)
        if ziel is None:
            return
        vorlage = self.vorschau.blattvorlage
        self._ausgeben(
            lambda: pdf_schreiben(self.projekt, ziel, vorlage, blattarten), ziel
        )

    def _pdf_blaetter_waehlen(self) -> set[str] | None:
        """Fragt, welche Blattarten ins PDF kommen - die letzte Wahl steht vor.

        Gemerkt wird als Text mit Kommas: eine Liste gibt QSettings bei
        einem einzigen Eintrag als blossen Text zurueck.
        """
        gemerkt = str(self.einstellungen.value("pdf_blaetter", ",".join(BLATTARTEN)))
        gewaehlt = {art for art in gemerkt.split(",") if art in BLATTARTEN}
        anzahlen = {
            "deckblatt": 1,
            "belegung": len(verteilerbelegungen(self.projekt, self.vorschau.blattvorlage)),
            "leisten": len(self.projekt.verteiler.alle_leisten),
        }
        dialog = BlattwahlDialog(anzahlen, gewaehlt or set(BLATTARTEN), self)
        if dialog.exec() != BlattwahlDialog.DialogCode.Accepted:
            return None
        auswahl = dialog.auswahl()
        self.einstellungen.setValue(
            "pdf_blaetter", ",".join(art for art in BLATTARTEN if art in auswahl)
        )
        return auswahl

    def xlsx_ausgeben(self) -> None:
        self._format_merken("xlsx")
        ziel = self._ausgabeziel(".xlsx", XLSXFILTER)
        if ziel is None:
            return
        # Dieselbe Blattvorlage wie für die Vorschau und das PDF.
        self._ausgeben(
            lambda: xlsx_schreiben(self.projekt, ziel, self.vorschau.blattvorlage),
            ziel,
        )

    def csv_ausgeben(self) -> None:
        self._format_merken("csv")
        ziel = self._ausgabeziel(".csv", CSVFILTER)
        if ziel is None:
            return
        self._ausgeben(lambda: csv_schreiben(self.projekt, ziel), ziel)

    def komplett_ausgeben(self) -> None:
        """Alle drei Formate in einem Zug - ein Name, drei Dateien.

        Gefragt wird einmal: welche Blattarten ins PDF kommen und wie die
        Dateien heissen sollen. Die Endung bestimmt dabei nichts, sie wird
        ersetzt - wer "Halle Ost.pdf" waehlt, bekommt auch "Halle Ost.xlsx"
        und "Halle Ost.csv" daneben.
        """
        self._format_merken("komplett")
        if self.projekt is None:
            return
        blattarten = self._pdf_blaetter_waehlen()
        if not blattarten:
            return
        ziel = self._ausgabeziel(".pdf", KOMPLETTFILTER)
        if ziel is None:
            return
        ziele = self._komplettziele(ziel)
        # Nach der ersten Datei hat der Dateidialog schon gefragt; die
        # beiden anderen schreibt sonst niemand sichtbar ueber.
        weitere = [pfad for pfad in ziele[1:] if pfad.exists()]
        if weitere and not self._ueberschreiben_erlaubt(weitere):
            return
        vorlage = self.vorschau.blattvorlage
        arbeiten = (
            (ziele[0], lambda: pdf_schreiben(self.projekt, ziele[0], vorlage, blattarten)),
            (ziele[1], lambda: xlsx_schreiben(self.projekt, ziele[1], vorlage)),
            (ziele[2], lambda: csv_schreiben(self.projekt, ziele[2])),
        )
        geschrieben, gescheitert = [], []
        for datei, arbeit in arbeiten:
            try:
                arbeit()
            except (AusgabeFehler, OSError) as fehler:
                # Dateiname und Grund - keine Woerter, also ohne u().
                gescheitert.append(f"{datei.name}: {fehler}")
            else:
                geschrieben.append(datei.name)
        if gescheitert:
            # Was durchkam, bleibt liegen - gemeldet wird beides.
            QMessageBox.critical(
                self,
                u("Ausgabe fehlgeschlagen"),
                "\n".join(gescheitert),
            )
        if geschrieben:
            self.statusBar().showMessage(
                u("Geschrieben: {0}").format(", ".join(geschrieben))
            )

    def _komplettziele(self, ziel: pathlib.Path) -> list[pathlib.Path]:
        """Aus dem gewaehlten Namen die drei Dateinamen.

        Abgeschnitten wird nur eine Endung, die zum Export gehoert: ein
        Name wie "Verteiler 1.2" soll seine Zahl behalten.
        """
        stamm = ziel.name
        for endung in KOMPLETTENDUNGEN:
            if stamm.lower().endswith(endung):
                stamm = stamm[: -len(endung)]
                break
        return [ziel.with_name(stamm + endung) for endung in KOMPLETTENDUNGEN]

    def _ueberschreiben_erlaubt(self, dateien: list[pathlib.Path]) -> bool:
        """Fragt nach, bevor der Komplettexport Fremdes ueberschreibt."""
        antwort = frage(
            self,
            u("Überschreiben?"),
            u("Diese Dateien gibt es schon:\n{0}\nSollen sie überschrieben werden?").format(
                "\n".join(datei.name for datei in dateien)
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return antwort == QMessageBox.StandardButton.Yes

    def _format_merken(self, kennung: str) -> None:
        """Was zuletzt gewählt wurde, steht danach auf dem Knopf."""
        if getattr(self, "exportformat", None) != kennung:
            self.exportformat_setzen(kennung, ausgeben=False)

    def _ausgeben(self, arbeit, ziel: pathlib.Path) -> None:
        try:
            arbeit()
        except (AusgabeFehler, OSError) as fehler:
            QMessageBox.critical(self, u("Ausgabe fehlgeschlagen"), str(fehler))
            return
        self.statusBar().showMessage(u("Geschrieben: {0}").format(ziel))

    # -- Kabel -------------------------------------------------------------

    def kabel_auflegen(self, leiste: int | None = None, start_da: int | None = None) -> None:
        """Kabel auflegen, samt Rückfrage bei Überlauf."""
        if self.projekt is None:
            return
        verteiler = self.projekt.verteiler
        if leiste is None or not isinstance(leiste, int):
            stelle = self.uebersicht.auswahl or (verteiler.alle_leisten[0].nummer, 1)
            leiste, start_da = stelle
        dialog = KabelDialog(
            verteiler, self.kabeltypen, leiste, start_da or 1, self,
            leisten=self.leisten_schreibweise,
        )
        if dialog.exec() != KabelDialog.DialogCode.Accepted:
            return

        angaben = dialog.angaben()
        try:
            kabel = verteiler.kabel_anlegen(
                angaben["beschriftung"],
                angaben["leiste"],
                angaben["start_da"],
                angaben["anzahl_da"],
                kabeltyp=angaben["kabeltyp"],
                da_gesamt=angaben["da_gesamt"],
            )
        except UeberlaufFehler as ueberlauf:
            kabel = self._ueberlauf_klaeren(angaben, ueberlauf)
            if kabel is None:
                return
        except ModellFehler as fehler:
            QMessageBox.warning(self, u("Kabel nicht aufgelegt"), str(fehler))
            return

        gefuellt = farben_eintragen(verteiler, kabel, self.kabeltypen)
        self._belegung_geaendert()
        self.leistenansicht.aktualisieren()

        meldung = u("Kabel aufgelegt: {0} DA").format(kabel.da_aufgelegt)
        if gefuellt:
            meldung += u(", {0} Adernfarben eingetragen").format(gefuellt)
        meldung += self._lagenhinweis(kabel)
        self.statusBar().showMessage(meldung, 12000)

    def _lagenhinweis(self, kabel) -> str:
        """Warnt, wenn die Lagenaufteilung dieser Kabelgröße fehlt.

        Sonst bliebe unbemerkt, dass ab der zweiten Lage keine rote a-Ader
        gesetzt wurde - eine falsche Farbe fällt auf dem Blatt niemandem auf.
        """
        if not kabel.kabeltyp:
            return ""
        try:
            typ = self.kabeltypen.holen(kabel.kabeltyp)
        except ModellFehler:
            return ""
        if typ.lagen_bekannt(kabel.da_gesamt):
            return ""
        return (
            f" — Achtung: für {kabel.da_gesamt or kabel.da_aufgelegt} DA ist keine "
            "Lagenaufteilung hinterlegt, nur die erste Doppelader ist rot"
        )

    def _ueberlauf_klaeren(self, angaben: dict, ueberlauf: UeberlaufFehler):
        """Fortsetzen oder Rest verfallen lassen.

        Gefragt wird so oft, wie der Rest Leisten braucht - erst wenn
        alles verteilt ist, wird aufgelegt. So liegt nach einem Abbruch
        auch nichts halb da.
        """
        verteiler = self.projekt.verteiler
        erster = Kabelabschnitt(
            angaben["leiste"], angaben["start_da"], ueberlauf.passend
        )
        weitere = self._ueberlauf_verteilen(
            ueberlauf.rest,
            ueberlauf.passend,
            {
                (erster.leiste, erster.start_da + i)
                for i in range(erster.anzahl_da)
            },
        )
        if weitere is None:
            return None

        try:
            return verteiler.kabel_anlegen_mehrteilig(
                angaben["beschriftung"],
                [erster, *weitere],
                kabeltyp=angaben["kabeltyp"],
                da_gesamt=angaben["da_gesamt"],
            )
        except ModellFehler as fehler:
            QMessageBox.warning(self, u("Kabel nicht aufgelegt"), str(fehler))
            return None

    def _ueberlauf_verteilen(
        self,
        rest: int,
        verteilt: int,
        vergeben: set[tuple[int, int]],
        ausser=None,
    ) -> list | None:
        """Die Fortsetzungen eines Überlaufs - so viele Runden wie nötig.

        Ein Kabel über drei und mehr Leisten läuft hier mehrmals durch:
        jede Runde nimmt so viel, wie auf die gewählte Leiste geht, und
        für den Überrest fragt der Dialog erneut. Geplant wird dabei
        nur - **geändert wird am Verteiler nichts**, darum zählt
        ``vergeben`` mit, was die vorigen Runden schon verplant haben.

        ``None`` heißt abgebrochen; eine leere Liste heißt, der Rest
        verfällt. ``ausser`` ist ein Kabel, das gerade umzieht - seine
        eigenen Plätze sind für es frei.
        """
        verteiler = self.projekt.verteiler
        abschnitte: list[Kabelabschnitt] = []
        while rest > 0:
            dialog = UeberlaufDialog(
                verteiler, verteilt, rest, self,
                leisten=self.leisten_schreibweise,
                weiter=bool(abschnitte),
            )
            if dialog.exec() != UeberlaufDialog.DialogCode.Accepted:
                return None
            wahl, leiste, start = dialog.entscheidung()
            if wahl != UeberlaufDialog.FORTSETZEN:
                return abschnitte
            passend = verteiler.freie_laenge(
                leiste, start, rest, vergeben, ausser=ausser
            )
            if not passend:
                # Nichts frei: noch einmal fragen ist freundlicher, als
                # die ganze Eingabe zu verwerfen.
                QMessageBox.warning(
                    self,
                    u("Kein Platz"),
                    u("Auf Leiste {0} ab DA {1} ist nichts frei.").format(
                        leistenname(leiste, self.leisten_schreibweise), start
                    ),
                )
                continue
            abschnitte.append(Kabelabschnitt(leiste, start, passend))
            vergeben.update((leiste, start + i) for i in range(passend))
            rest -= passend
            verteilt += passend
        return abschnitte

    def _kabel_angeklickt(self, kabel) -> None:
        """Doppelklick auf ein Kabel: bearbeiten."""
        self.kabel_bearbeiten(kabel)

    def kabel_bearbeiten(self, kabel=None) -> None:
        """Beschriftung, Kabeltyp und Größe eines Kabels ändern.

        Leiste und Startpunkt bleiben, wie sie sind - dort hängt das
        Kabel. Wie viel davon aufliegt, wächst und schrumpft dagegen am
        Ende; passt die Verlängerung nicht mehr, fragt der Überlaufdialog
        wie beim Auflegen. Der Dialog trägt auch den Knopf zum
        Entfernen.
        """
        if self.projekt is None:
            return
        kabel = kabel if kabel is not None else self._kabel_der_auswahl()
        if kabel is None:
            return

        abschnitt = kabel.abschnitte[0]
        dialog = KabelDialog(
            self.projekt.verteiler, self.kabeltypen,
            abschnitt.leiste, abschnitt.start_da, self, kabel=kabel,
            leisten=self.leisten_schreibweise,
        )
        if dialog.exec() != KabelDialog.DialogCode.Accepted:
            return

        angaben = dialog.angaben()
        if angaben["entfernen"]:
            self._kabel_abnehmen(kabel)
            return

        # Der bisherige Farbplan ist der Massstab: was noch genau so
        # dasteht, hat die Automatik gesetzt und darf ihr folgen.
        vorher = farbplan(self.projekt.verteiler, kabel, self.kabeltypen)

        kabel.beschriftung = angaben["beschriftung"]
        kabel.kabeltyp = angaben["kabeltyp"]
        if not self._auflegen_aendern(kabel, angaben["anzahl_da"]):
            return
        kabel.da_gesamt = max(angaben["da_gesamt"], kabel.da_aufgelegt)

        gefuellt = farben_eintragen(
            self.projekt.verteiler, kabel, self.kabeltypen,
            ueberschreiben=angaben["farben_neu"], statt=vorher,
        )
        geleert = farben_verwaist_loeschen(
            self.projekt.verteiler, vorher,
            farbplan(self.projekt.verteiler, kabel, self.kabeltypen),
        )
        self._belegung_geaendert()
        self.leistenansicht.aktualisieren()

        meldung = u("Kabel geändert: {0}").format(kabel.beschriftung or u("ohne Beschriftung"))
        if gefuellt:
            meldung += u(", {0} Adernfarben nachgezogen").format(gefuellt)
            meldung += self._lagenhinweis(kabel)
        if geleert:
            meldung += u(", {0} Adernfarben freigeräumt").format(geleert)
        self.statusBar().showMessage(meldung, 8000)

    def _auflegen_aendern(self, kabel, anzahl_da: int) -> bool:
        """Legt mehr oder weniger Doppeladern auf.

        Gibt zurueck, ob es geklappt hat; bei einem Ueberlauf entscheidet
        der Anwender, ob fortgesetzt wird oder der Rest verfaellt.
        """
        verteiler = self.projekt.verteiler
        try:
            verteiler.kabel_auflegen_aendern(kabel, anzahl_da)
            return True
        except UeberlaufFehler as ueberlauf:
            return self._ueberlauf_beim_wachsen(kabel, ueberlauf)
        except ModellFehler as fehler:
            QMessageBox.warning(self, u("Kabel nicht geändert"), str(fehler))
            return False

    def _ueberlauf_beim_wachsen(self, kabel, ueberlauf: UeberlaufFehler) -> bool:
        """Das Kabel wächst über seine Leiste hinaus - auch über mehrere.

        Geplant wird erst ganz, dann aufgelegt: wer die Frage abbricht,
        findet das Kabel so vor, wie es war.
        """
        verteiler = self.projekt.verteiler
        # Was das Wachsen auf der eigenen Leiste noch belegen wird,
        # gilt für die Planung schon als vergeben.
        letzter = kabel.abschnitte[-1]
        weiter = letzter.start_da + letzter.anzahl_da
        zusatz = ueberlauf.passend - kabel.da_aufgelegt
        vergeben = {(letzter.leiste, weiter + i) for i in range(zusatz)}
        weitere = self._ueberlauf_verteilen(
            ueberlauf.rest, ueberlauf.passend, vergeben
        )
        if weitere is None:
            return False

        try:
            # So weit es auf der eigenen Leiste geht, geht es zuerst.
            verteiler.kabel_auflegen_aendern(kabel, ueberlauf.passend)
            for abschnitt in weitere:
                verteiler.kabel_verlaengern(
                    kabel, abschnitt.leiste, abschnitt.start_da,
                    abschnitt.anzahl_da,
                )
        except ModellFehler as fehler:
            QMessageBox.warning(self, u("Kabel nicht geändert"), str(fehler))
            return False
        return True

    def kabel_entfernen(self) -> None:
        """Der Eintrag ist nur da anklickbar, wo wirklich ein Kabel liegt."""
        kabel = self._kabel_der_auswahl()
        if kabel is not None:
            self._kabel_weg_fragen(kabel)

    def abschnitt_entfernen(self) -> None:
        """Nur das Stück an der Auswahl - die Leitung bleibt liegen."""
        gewaehlt = self._abschnitt_der_auswahl()
        if gewaehlt is not None:
            self._abschnitt_weg_fragen(*gewaehlt)

    def _leitung_weg(self, kabel, nummer: int) -> None:
        """Aus dem Rechtsklickmenü: die ganze Leitung (-1) oder ein Stück."""
        if self.projekt is None or kabel is None or self.schreibgeschuetzt:
            return
        if nummer < 0:
            self._kabel_weg_fragen(kabel)
        elif 0 <= nummer < len(kabel.abschnitte):
            self._abschnitt_weg_fragen(kabel, nummer)

    def _kabel_weg_fragen(self, kabel) -> None:
        """Die ganze Leitung - mit Nachfrage, denn sie ist danach weg."""
        antwort = frage(
            self,
            u("Kabel entfernen?"),
            u("Das Kabel „{0}“ von der Leiste nehmen?\nSeine Adernfarben werden mit entfernt; von Hand eingetragene bleiben stehen.").format(kabel.beschriftung),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if antwort == QMessageBox.StandardButton.Yes:
            self._kabel_abnehmen(kabel)

    def _abschnitt_weg_fragen(self, kabel, nummer: int) -> None:
        """Ein Stück einer geteilt aufgelegten Leitung - mit Nachfrage."""
        abschnitt = kabel.abschnitte[nummer]
        antwort = frage(
            self,
            u("Abschnitt entfernen?"),
            u("Von der Leitung „{0}“ nur das Stück auf {1} abnehmen?\nDie Leitung bleibt liegen und ist danach gekürzt — ihr Rest lässt sich wieder auflegen.").format(
                kabel.beschriftung or u("ohne Beschriftung"),
                self._abschnittsort(abschnitt),
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if antwort == QMessageBox.StandardButton.Yes:
            self._abschnitt_abnehmen(kabel, nummer)

    def _kabel_ablage(self, was: str, kabel, leiste: int, start_da: int) -> None:
        """Ausschneiden, Kopieren und Einfuegen einer Leitung.

        Ausgeschnitten wird nicht sofort entfernt: das Kabel bleibt
        liegen, bis es eingefuegt wird, und **zieht dann um** - mit
        seinen Adern und seinen Rangierungen. Entfernen und spaeter neu
        auflegen verloere die Rangierungen, denn die haengen an der
        Ader, nicht am Kabel.
        """
        if self.projekt is None:
            return
        if was in ("ausschneiden", "kopieren"):
            if kabel is None or (was == "ausschneiden" and self.schreibgeschuetzt):
                return
            self._kabelablage = (kabel, was == "kopieren")
            self.uebersicht.ablage_voll = True
            name = kabel.beschriftung or u("ohne Beschriftung")
            self.statusBar().showMessage(
                u("Kopiert: {0} — zum Einfügen eine freie Stelle wählen")
                .format(name)
                if was == "kopieren"
                else u("Ausgeschnitten: {0} — beim Einfügen zieht die Leitung "
                       "um").format(name),
                8000,
            )
            return
        if self.schreibgeschuetzt:
            return
        if self._kabelablage is None:
            self.statusBar().showMessage(
                u("Es liegt keine Leitung in der Ablage"), 6000
            )
            return
        kabel, als_kopie = self._kabelablage
        if kabel not in self.projekt.verteiler.kabel:
            # Zwischenzeitlich entfernt oder ein anderes Projekt.
            self._kabelablage_leeren()
            self.statusBar().showMessage(
                u("Die Leitung in der Ablage gibt es nicht mehr"), 6000
            )
            return
        if not self._kabel_umlegen(kabel, leiste, start_da, als_kopie):
            return
        if not als_kopie:
            # Ausgeschnitten wird einmal eingefuegt - danach ist die
            # Ablage leer, sonst zoege dasselbe Kabel beim naechsten
            # Einfuegen noch einmal um.
            self._kabelablage_leeren()

    def _kabelablage_leeren(self) -> None:
        self._kabelablage = None
        self.uebersicht.ablage_voll = False

    def _kabel_umlegen(self, kabel, leiste: int, start_da: int, kopieren: bool) -> bool:
        """Ein Kabel wurde woandershin gezogen: verschieben oder kopieren.

        Gezogen wird in der Verteileruebersicht (mit Strg wird kopiert),
        eingefuegt aus der Ablage. **Passt es am Ziel nicht ganz auf die
        Leiste**, fragt der Ueberlaufdialog wie beim Auflegen: auf einer
        anderen Leiste fortsetzen - so oft wie noetig - oder den Rest
        verfallen lassen. Geplant wird erst ganz, dann umgelegt; wer
        abbricht, findet alles, wie es war. Liegt schon am Zielplatz
        etwas, sagt es die Statuszeile. Zurueck kommt, ob umgelegt wurde.
        """
        if self.projekt is None:
            return False
        verteiler = self.projekt.verteiler
        name = kabel.beschriftung or u("ohne Beschriftung")
        anzahl = kabel.da_aufgelegt
        ausser = None if kopieren else kabel
        abschnitte = None
        passend = verteiler.freie_laenge(
            leiste, start_da, anzahl, ausser=ausser
        )
        if 0 < passend < anzahl:
            erster = Kabelabschnitt(leiste, start_da, passend)
            weitere = self._ueberlauf_verteilen(
                anzahl - passend,
                passend,
                {(leiste, start_da + i) for i in range(passend)},
                ausser=ausser,
            )
            if weitere is None:
                self.statusBar().showMessage(
                    u("Abgebrochen — die Leitung bleibt, wo sie ist"), 6000
                )
                return False
            abschnitte = [erster, *weitere]
        rangierungen_vorher = len(verteiler.rangierungen)
        try:
            if kopieren:
                verteiler.kabel_kopieren(
                    kabel, leiste, start_da,
                    u("{0} (Kopie)").format(kabel.beschriftung)
                    if kabel.beschriftung
                    else "",
                    abschnitte=abschnitte,
                )
            else:
                verteiler.kabel_verschieben(
                    kabel, leiste, start_da, abschnitte=abschnitte
                )
        except ModellFehler as fehler:
            self.statusBar().showMessage(str(fehler), 8000)
            return False
        self._belegung_geaendert()
        self.leistenansicht.aktualisieren()
        self.aktionen_auffrischen()
        wohin = u("Leiste {0}, ab DA {1}").format(
            self._leistenname(leiste), start_da
        )
        meldung = (u("Kabel kopiert: {0} nach {1}") if kopieren
                   else u("Kabel verschoben: {0} nach {1}")).format(name, wohin)
        if abschnitte is not None:
            gelegt = sum(a.anzahl_da for a in abschnitte)
            if len(abschnitte) > 1:
                meldung += u(", verteilt auf {0} Stücke").format(len(abschnitte))
            if gelegt < anzahl:
                meldung += u(", {0} DA verfallen").format(anzahl - gelegt)
        weggefallen = rangierungen_vorher - len(verteiler.rangierungen)
        if weggefallen > 0:
            meldung += u(", {0} Rangierungen entfallen").format(weggefallen)
        self.statusBar().showMessage(meldung, 10000)
        return True

    def restleitungen_auflegen(self) -> None:
        """Die Reste aller gekuerzten Leitungen auf freie DA legen.

        Der Sammelweg aus dem Menue *Bearbeiten*: vorgeschlagen wird im
        Modell, **gewaehlt im Dialog** - dort stehen Leiste und
        Startstift je Zeile zur Wahl, und eine Zeile ohne Haken bleibt
        gekuerzt. Wer nur **eine** Leitung an eine bestimmte Stelle
        legen will, nimmt das Rechtsklickmenue der Uebersicht.
        """
        if self.projekt is None or self.schreibgeschuetzt:
            return
        verteiler = self.projekt.verteiler
        plan = restleitungen_planen(verteiler)
        if not plan:
            self.statusBar().showMessage(
                u("Keine Leitung ist gekürzt — es liegt nichts an"), 6000
            )
            return

        dialog = RestleitungenDialog(
            verteiler, plan, self, leisten=self.leisten_schreibweise
        )
        if dialog.exec() != RestleitungenDialog.DialogCode.Accepted:
            return
        # Gelegt wird, was im Dialog steht - nicht der Vorschlag: dort
        # sind Leiste und Stift je Zeile zu aendern.
        self._reste_auflegen(dialog.plan())

    def _restleitung_hierher(self, kabel, leiste: int, da: int) -> None:
        """Den Rest **dieser** Leitung genau hier auflegen.

        Der kurze Weg aus dem Rechtsklickmenue der Uebersicht: keine
        Rueckfrage, keine Wahl - die Stelle ist der Klick, und das Menue
        bietet nur an, was dort auch hinpasst.
        """
        if self.projekt is None or self.schreibgeschuetzt or kabel is None:
            return
        rest = kabel.auflegbarer_rest()
        if rest < 1:
            return
        self._reste_auflegen([Restplatz(kabel, rest, leiste, da)])

    def _reste_auflegen(self, plan) -> None:
        """Legt einen fertigen Plan auf - samt Farben und Meldung.

        Der gemeinsame Teil beider Wege. Die Adernfarben ziehen mit: die
        neuen Doppeladern setzen die Folge des Kabels fort, von Hand
        Eingetragenes bleibt stehen. Das Ganze ist **ein** Schritt zum
        Zuruecknehmen.
        """
        verteiler = self.projekt.verteiler
        # Der bisherige Farbplan ist der Massstab fuer das Nachziehen:
        # was noch genau so dasteht, hat die Automatik gesetzt.
        vorher = {
            id(platz.kabel): farbplan(verteiler, platz.kabel, self.kabeltypen)
            for platz in plan
        }
        try:
            aufgelegt = restplaetze_auflegen(verteiler, plan)
        except ModellFehler as fehler:
            QMessageBox.warning(self, u("Restleitungen nicht aufgelegt"), str(fehler))
            return
        if not aufgelegt:
            return

        gefuellt = sum(
            farben_eintragen(
                verteiler, platz.kabel, self.kabeltypen,
                statt=vorher.get(id(platz.kabel)),
            )
            for platz in aufgelegt
        )
        self._belegung_geaendert()
        self.leistenansicht.aktualisieren()
        self.aktionen_auffrischen()

        # mehrzahl() uebersetzt seine Woerter selbst - darum ohne u(…).
        meldung = mehrzahl(
            len(aufgelegt), "Restleitung", "Restleitungen"
        ) + u(" aufgelegt")
        ohne = len(plan) - len(aufgelegt)
        if ohne:
            meldung += u(", {0} ohne Platz").format(ohne)
        if gefuellt:
            meldung += u(", {0} Adernfarben nachgezogen").format(gefuellt)
        self.statusBar().showMessage(meldung, 8000)

    def _kabel_abnehmen(self, kabel) -> None:
        # Die Farbfolge gehoert zum Kabel: ist es weg, gehoert sie nicht
        # mehr in die Leiste - sonst stuende sie noch da, wenn die
        # naechste Leitung mit einer anderen Folge aufliegt.
        geleert = farben_loeschen(self.projekt.verteiler, kabel, self.kabeltypen)
        self.projekt.verteiler.kabel_entfernen(kabel)
        self._belegung_geaendert()
        self.leistenansicht.aktualisieren()
        self.aktionen_auffrischen()
        meldung = u("Kabel entfernt: {0}").format(kabel.beschriftung or u("ohne Beschriftung"))
        if geleert:
            meldung += u(", {0} Adernfarben mit entfernt").format(geleert)
        self.statusBar().showMessage(meldung, 8000)

    def _abschnitt_abnehmen(self, kabel, nummer: int) -> None:
        """Nur dieses Stück herunter: die Leitung bleibt und ist gekürzt."""
        abschnitt = kabel.abschnitte[nummer]
        # Die Farben dieses Stücks gehören nicht mehr in die Leiste; die
        # der übrigen Abschnitte bleiben, wo sie sind.
        geleert = farben_loeschen(
            self.projekt.verteiler, kabel, self.kabeltypen, abschnitt=abschnitt
        )
        try:
            self.projekt.verteiler.kabel_abschnitt_entfernen(kabel, nummer)
        except ModellFehler as fehler:
            QMessageBox.warning(self, u("Abschnitt nicht entfernt"), str(fehler))
            return
        self._belegung_geaendert()
        self.leistenansicht.aktualisieren()
        self.aktionen_auffrischen()
        meldung = u("Abschnitt entfernt: {0} auf {1}").format(
            kabel.beschriftung or u("ohne Beschriftung"),
            self._abschnittsort(abschnitt),
        )
        if geleert:
            meldung += u(", {0} Adernfarben mit entfernt").format(geleert)
        self.statusBar().showMessage(meldung, 8000)

    # -- Sonstiges ---------------------------------------------------------

    def _grundausstattung_sichern(self) -> None:
        """Beim ersten Start die mitgelieferten Dateien auslegen.

        Erst danach sind Vorlagen und Kabeltypen fuer den Anwender
        erreichbar - im AppImage liegen sie sonst im Nur-Lese-Abbild.
        """
        try:
            self.ausgelegt = pfade.grundausstattung_auslegen()
        except OSError:
            self.ausgelegt = []

    def vorlage_pruefen(self, art: str) -> None:
        """Eine Vorlagendatei prüfen, bevor sie eingespielt wird.

        Gelesen wird sie mit denselben Funktionen wie im Betrieb; der
        Bericht sagt, ob sie taugt, was darin steht und was auffiel.
        """
        wie = dict(pruefung.ARTEN).get(art, art)
        name, _ = QFileDialog.getOpenFileName(
            self,
            u("{0} prüfen").format(u(wie)),
            str(self._pruefordner(art)),
            u("Vorlagendateien (*.yaml *.yml);;Alle Dateien (*)"),
        )
        if not name:
            return
        bericht = pruefung.pruefen(pathlib.Path(name), art)
        dialog = PruefberichtDialog(bericht, self)
        dialog.exec()
        if dialog.aufgefrischt and art == "blattvorlage":
            # Die Datei auf der Platte ist eine andere als die geladene.
            self.blattvorlagen_neu_laden()
        self.statusBar().showMessage(
            f"{pathlib.Path(name).name}: {dialog.bericht.urteil}", 8000
        )

    def _pruefordner(self, art: str) -> pathlib.Path:
        """Wo der Dateidialog aufgeht - beim passenden Unterordner."""
        unterordner = {
            "vorlage": VORLAGENORDNER,
            "blattvorlage": BLATTVORLAGENORDNER,
            "kabeltypen": "kabeltypen",
        }.get(art, "")
        try:
            ordner = pfade.eigener_datenordner() / unterordner
            if ordner.is_dir():
                return ordner
        except OSError:
            pass
        return pathlib.Path.home()

    def _blattvorlagen_laden(self, hinweise=None) -> Blattvorlagen:
        """Alle Blattvorlagen; eigene gehen vor mitgelieferten.

        Eine selbst geschriebene Vorlage kann Fehler haben. Sie wird dann
        uebergangen, der Grund kommt auf den Zettel ``hinweise`` - das
        Programm laeuft mit den uebrigen weiter.
        """
        try:
            orte = list(reversed(pfade.blattvorlagenordner_alle()))
            weg = pfade.geloeschte()
        except OSError:
            orte, weg = [], set()
        eigener = hinweise if hinweise is not None else []
        vorher = len(eigener)
        vorlagen = Blattvorlagen.aus_ordnern(orte, weg, eigener)
        if hinweise is None and len(eigener) > vorher:
            self._hinweise_zeigen(eigener)
        return vorlagen

    # -- Erweiterungen ------------------------------------------------------

    def _erweiterungswahl(self) -> tuple[set[str], set[str]]:
        """(eingeschaltete fremde, ausgeschaltete eingebaute) aus der Conf."""
        return (
            erweiterungen.wahl_lesen(self.einstellungen.value("erweiterungen_an", "")),
            erweiterungen.wahl_lesen(self.einstellungen.value("erweiterungen_aus", "")),
        )

    def _ohne_fremde(self) -> bool:
        """Nur fuer diesen Lauf abgeschaltet - ``--ohne-fremde-erweiterungen``."""
        return bool(os.environ.get(erweiterungen.OHNE_FREMDE))

    def _verankerung_lesen(self) -> dict:
        """Der gemerkte Fingerabdruck je eingeschalteter fremder Erweiterung.

        Steht als JSON in der Conf (``erweiterungen_verankert``). Was sich
        nicht lesen laesst, gilt als nicht verankert - dann wird nichts
        blockiert, nur beim naechsten Einschalten neu gemerkt.
        """
        try:
            gemerkt = json.loads(self.einstellungen.value("erweiterungen_verankert", "") or "{}")
            return gemerkt if isinstance(gemerkt, dict) else {}
        except (ValueError, TypeError):
            return {}

    def _nur_eingebaute(self) -> bool:
        """Auf Dauer abgeschaltet - der Haken in *Erweiterungen verwalten*.

        Von Haus aus gesetzt: wer eigene Erweiterungen will, nimmt ihn
        bewusst heraus.
        """
        return self.einstellungen.value(
            "erweiterungen_nur_eingebaute", True, type=bool
        )

    def _erweiterungen_einrichten(self) -> None:
        """Findet die Erweiterungen und laesst die eingeschalteten sich eintragen.

        Was dabei schiefgeht, nimmt das Programm nicht mit: die Erweiterung
        wird uebergangen, der Grund einmal gezeigt und im Dialog
        *Erweiterungen verwalten* festgehalten.
        """
        try:
            orte = pfade.erweiterungsordner_alle()
        except OSError:
            orte = []
        self.erweiterungen = erweiterungen.finden(orte)
        an, aus = self._erweiterungswahl()
        verankert = self._verankerung_lesen()
        uebergangen = []
        veraendert = []
        for fund in self.erweiterungen:
            if not erweiterungen.eingeschaltet(fund, an, aus):
                continue
            if not fund.eingebaut and (self._ohne_fremde() or self._nur_eingebaute()):
                continue
            # An der Stelle einer eingeschalteten eigenen Erweiterung kann
            # anderer Code liegen, wenn jemand dort schreiben darf. Weicht
            # sie vom Fingerabdruck beim Einschalten ab, wird sie nicht
            # geladen, sondern zur erneuten Bestaetigung gemeldet (Audit 9).
            if not fund.eingebaut and erweiterungen.abweichung(fund, verankert):
                fund.fehler = u("hat sich seit dem Einschalten geändert")
                veraendert.append(u(fund.name))
                continue
            erweiterungen.laden(fund)
            if fund.erweiterung is not None and not fund.fehler:
                try:
                    fund.erweiterung.einrichten(Schnittstelle(
                        self, self.erweiterungsmenue, self._erweiterungstrenner, fund
                    ))
                except Exception as fehler:  # noqa: BLE001 - Code einer Erweiterung
                    fund.fehler = f"{type(fehler).__name__}: {fehler}"
            if fund.fehler:
                uebergangen.append(f"{u(fund.name)}: {fund.fehler}")
        if uebergangen:
            QMessageBox.warning(
                self, u("Erweiterungen übergangen"),
                u("Diese Erweiterungen wurden nicht geladen; das Programm läuft "
                  "ohne sie weiter.\n\n{0}").format("\n".join(uebergangen)),
            )
        if veraendert:
            QMessageBox.warning(
                self, u("Erweiterungen geändert"),
                u("Diese eigenen Erweiterungen haben sich geändert, seit Sie sie "
                  "eingeschaltet haben, und wurden aus Sicherheit nicht geladen. "
                  "Prüfen Sie, ob das so sein soll, und schalten Sie sie unter "
                  "»Erweiterungen verwalten« erneut ein.\n\n{0}").format(
                      "\n".join(veraendert)),
            )

    def verknuepfung_zeigen(self) -> None:
        """Sagt, wie es um die Verknuepfung steht - und bietet an, sie zu setzen.

        Unter **Windows** traegt das Programm sie auf Wunsch selbst ein
        (nur fuer diesen Benutzer, ohne erhoehte Rechte). Unter Linux
        bleibt es bei der Auskunft: dort wird in der Dateiverwaltung
        verknuepft.
        """
        if not verknuepfung.moeglich():
            return
        titel = u("Projektdateien verknüpfen")
        kasten = QMessageBox(self)
        kasten.setWindowTitle(titel)
        kasten.setText(self._verknuepfungstext())
        schliessen = kasten.addButton(QMessageBox.StandardButton.Close)
        eintragen = aufheben = None
        if sys.platform.startswith("win") and verknuepfung.zu_verknuepfen():
            stand = verknuepfung.zustand()
            eintragen = kasten.addButton(
                u("Verknüpfung erneuern") if stand == verknuepfung.VERALTET
                else u("Jetzt verknüpfen"),
                QMessageBox.ButtonRole.AcceptRole,
            )
            if verknuepfung.eigene_eintraege():
                aufheben = kasten.addButton(
                    u("Verknüpfung aufheben"), QMessageBox.ButtonRole.DestructiveRole
                )
            kasten.setDefaultButton(eintragen)
        else:
            kasten.setDefaultButton(schliessen)
        kasten.exec()
        gedrueckt = kasten.clickedButton()
        if eintragen is not None and gedrueckt is eintragen:
            self._verknuepfung_setzen(verknuepfung.eintragen, titel,
                                      u("Projektdateien öffnen jetzt Verteilerly"))
        elif aufheben is not None and gedrueckt is aufheben:
            self._verknuepfung_setzen(verknuepfung.aufheben, titel,
                                      u("Die Verknüpfung ist aufgehoben"))

    def _verknuepfung_setzen(self, tun, titel: str, meldung: str) -> None:
        """Traegt ein oder hebt auf - und sagt, was dabei herauskam."""
        try:
            tun()
        except verknuepfung.VerknuepfungFehler as fehler:
            QMessageBox.warning(self, titel, str(fehler))
            return
        self.statusBar().showMessage(meldung, 8000)

    def _verknuepfungstext(self) -> str:
        """Der ganze Auskunftstext - Datei, Zustand und der Weg dorthin."""
        ziel = verknuepfung.zu_verknuepfen()
        eingetragen = verknuepfung.angemeldeter_aufruf()
        teile = [
            u("Ein Doppelklick auf eine Projektdatei ({0}) öffnet Verteilerly, "
              "sobald die Dateiverwaltung sie mit der richtigen Datei "
              "verknüpft hat.").format(DATEIENDUNG)
        ]
        teile.append(
            u("Zu verknüpfen ist:\n{0}").format(ziel)
            if ziel is not None
            else u("Zu verknüpfen ist: nichts — dieses Verteilerly läuft aus "
                   "dem Quelltext, nicht als fertiges Programm.")
        )
        teile.append(
            u("Bei der PortableApps-Ausgabe ist das die "
              "VerteilerlyPortable.exe, nicht das Programm in "
              "App\\Verteilerly; als AppImage die Abbilddatei selbst.")
        )
        if verknuepfung.zustand() == verknuepfung.VERALTET:
            teile.append(
                u("Verknüpft: veraltet — eingetragen ist Verteilerly, aber "
                  "unter einem anderen Pfad:\n{0}\n\nDas passiert, wenn das "
                  "Programm umgezogen oder umbenannt wurde. Ein Update an "
                  "derselben Stelle ändert nichts daran.").format(
                      verknuepfung.eingetragener_befehl() or eingetragen)
            )
        elif verknuepfung.angemeldet():
            teile.append(u("Verknüpft: ja — Projektdateien öffnen Verteilerly."))
        elif eingetragen == verknuepfung.KEINE:
            teile.append(
                u("Verknüpft: nein — die Zuordnung ist ausdrücklich "
                  "weggenommen, es öffnet niemand.")
            )
        elif eingetragen:
            teile.append(
                u("Verknüpft: nein — geöffnet wird zurzeit:\n{0}").format(
                    eingetragen
                )
            )
        else:
            teile.append(u("Verknüpft: nein — es ist nichts eingetragen."))
        if sys.platform.startswith("win"):
            teile.append(
                u("Unter Windows trägt Verteilerly das auf Wunsch selbst ein "
                  "— nur für diesen Benutzer, ohne erhöhte Rechte. Hat jemand "
                  "schon „Öffnen mit ▸ Immer diese App“ gewählt, gilt weiter "
                  "diese Wahl: sie lässt sich von außen nicht setzen.")
            )
        else:
            teile.append(
                u("So wird verknüpft: Rechtsklick auf eine Projektdatei ▸ "
                  "Öffnen mit ▸ Andere Anwendung — und dort die Datei von "
                  "oben wählen.")
            )
        return "\n\n".join(teile)

    def erweiterungen_verwalten(self) -> None:
        """Erweiterungen ein- und ausschalten - wirksam ab dem naechsten Start."""
        an, aus = self._erweiterungswahl()
        try:
            ordner = pfade.erweiterungsordner()
        except OSError:
            ordner = None
        nur_eingebaute = self._nur_eingebaute()
        dialog = ErweiterungenDialog(
            self.erweiterungen, an, aus, ordner, self._ohne_fremde(), self,
            nur_eingebaute=nur_eingebaute,
        )
        if dialog.exec() != ErweiterungenDialog.DialogCode.Accepted:
            return
        neu_an, neu_aus = dialog.wahl()
        neu_nur_eingebaute = dialog.nur_eingebaute()
        if (neu_an, neu_aus, neu_nur_eingebaute) == (an, aus, nur_eingebaute):
            return
        self.einstellungen.setValue("erweiterungen_an", erweiterungen.wahl_schreiben(neu_an))
        self.einstellungen.setValue("erweiterungen_aus", erweiterungen.wahl_schreiben(neu_aus))
        self.einstellungen.setValue("erweiterungen_nur_eingebaute", neu_nur_eingebaute)
        # Die eingeschalteten eigenen Erweiterungen werden jetzt verankert:
        # das Fenster merkt sich ihren Fingerabdruck, damit ein spaeterer
        # Tausch an derselben Stelle beim naechsten Start auffaellt (Audit 9).
        self.einstellungen.setValue(
            "erweiterungen_verankert",
            json.dumps(erweiterungen.verankerung(self.erweiterungen, neu_an)),
        )
        self.statusBar().showMessage(
            u("Die Wahl der Erweiterungen gilt ab dem nächsten Start"), 8000
        )

    def blattvorlagen_neu_laden(self) -> None:
        """Liest die Blattvorlagen neu ein - etwa nach dem Speichern einer neuen."""
        self.blattvorlagen = self._blattvorlagen_laden()
        self.vorschau.blattvorlagen_setzen(
            self.blattvorlagen, self.vorschau.blattvorlage.id
        )

    def _hinweise_zeigen(self, hinweise=None) -> None:
        """Zeigt einmal, was beim Lesen der Vorlagendateien auffiel.

        Die Meldung sagt dreierlei, weil der Anwender dreierlei wissen
        muss: was aufgefallen ist, was das Programm damit gemacht hat
        und wo er es in Ordnung bringt. "Beanstandet" allein liess ihn
        mit einer Warnung sitzen, zu der es nichts zu tun gab.
        """
        gesammelt = self.hinweise if hinweise is None else hinweise
        if not gesammelt:
            return
        try:
            ordner = str(pfade.eigener_datenordner())
        except OSError:
            ordner = ""
        kasten = QMessageBox(self)
        kasten.setIcon(QMessageBox.Icon.Information)
        kasten.setWindowTitle(
            mehrzahl(len(gesammelt), "Anmerkung", "Anmerkungen")
            + u(" zu den Vorlagendateien")
        )
        kasten.setText(
            u("Beim Lesen der Vorlagen ist Folgendes aufgefallen. Die "
              "betroffenen Angaben wurden übergangen; das Programm läuft "
              "mit allen Vorlagen weiter.")
        )
        kasten.setInformativeText(
            "\n\n".join(f"•  {zeile}" for zeile in gesammelt)
        )
        kasten.setDetailedText(
            u("Vorlagen liegen in:\n{0}\n\nEine Blattvorlage lässt sich "
              "unter Tools ▸ Blattvorlage prüfen… nachsehen und auf den "
              "heutigen Stand bringen; die alte Fassung bleibt dabei "
              "daneben liegen.").format(ordner or "—")
        )
        kasten.exec()

    def _vorlagen_laden(self, hinweise=None) -> Vorlagen:
        """Alle Vorlagenordner zusammen; eigene gehen vor mitgelieferten.

        Was der Anwender geloescht hat, bleibt draussen - die
        mitgelieferte Datei liegt im Abbild weiter.
        """
        try:
            orte = list(reversed(pfade.vorlagenordner_alle()))
            weg = pfade.geloeschte()
        except OSError:
            orte, weg = [], set()
        return Vorlagen.aus_ordnern(orte, weg, hinweise)

    def _vorlagenordner(self):
        """Wohin eigene Vorlagen kommen - None, wenn dort nichts geht."""
        try:
            return pfade.eigener_vorlagenordner()
        except OSError:
            return None

    def vorlage_ablegen(self) -> None:
        """Die Geometrie des offenen Verteilers als Vorlage sichern."""
        if self.projekt is None:
            return
        verteiler = self.projekt.verteiler
        als_vorlage_speichern(
            self,
            verteiler,
            self.vorlagen,
            self._vorlagenordner(),
            vorschlag=verteiler.name or f"{verteiler.da_gesamt} DA",
            beschreibung=u("Nach dem Verteiler {0}.").format(verteiler.name) if verteiler.name else "",
        )

    def vorlagen_verwalten(self) -> None:
        """Verteilervorlagen umbenennen, löschen, zurückholen."""
        dialog = VerteilervorlagenDialog(
            self.vorlagen, self._vorlagenordner(), self
        )
        dialog.exec()

        for kennung in dialog.geloescht:
            # Eine mitgelieferte Vorlage liegt im Abbild weiter; ohne
            # Vermerk legte der nächste Start sie wieder aus.
            pfade.loeschen_merken(f"{VORLAGENORDNER}/{kennung}.yaml")
        if dialog.wiederhergestellt:
            self._vorlagen_wiederherstellen()

        self.vorlagen = self._vorlagen_laden()
        if dialog.geloescht or dialog.umbenannt or dialog.wiederhergestellt:
            gesagt = []
            if dialog.umbenannt:
                gesagt.append(mehrzahl(len(dialog.umbenannt), "Vorlage", "Vorlagen")
                              + u(" umbenannt"))
            if dialog.geloescht:
                gesagt.append(mehrzahl(len(dialog.geloescht), "Vorlage", "Vorlagen")
                              + u(" gelöscht"))
            if dialog.wiederhergestellt:
                gesagt.append(u("mitgelieferte Vorlagen wiederhergestellt"))
            satz = ", ".join(gesagt)
            self.statusBar().showMessage(satz[:1].upper() + satz[1:], 8000)

    def _vorlagen_wiederherstellen(self) -> None:
        """Holt die mitgelieferten Verteilervorlagen zurück."""
        self._mitgeliefertes_wiederherstellen(VORLAGENORDNER)

    def _mitgeliefertes_wiederherstellen(self, unterordner: str) -> None:
        """Legt einen Unterordner wieder so hin, wie er ausgeliefert wurde.

        Derselbe Weg für Verteiler- und Blattvorlagen: erst
        die Löschvermerke aufheben, dann die mitgelieferten Dateien
        zurückkopieren. Eigene bleiben liegen - sie heißen anders.
        """
        try:
            ordner = pfade.eigener_datenordner() / unterordner
        except OSError:
            return
        pfade.loeschvermerke_aufheben(unterordner)
        quelle = pfade.mitgeliefert()
        if quelle is None or not (quelle / unterordner).is_dir():
            return
        try:
            ordner.mkdir(parents=True, exist_ok=True)
            for datei in sorted((quelle / unterordner).glob("*.yaml")):
                shutil.copy2(datei, ordner / datei.name)
        except OSError as fehler:
            QMessageBox.warning(self, u("Nicht wiederhergestellt"), str(fehler))
            return
        # Der Merkzettel gilt danach wieder: die Dateien liegen so da,
        # wie sie ausgelegt wurden.
        self.ausgelegt = pfade.grundausstattung_auslegen()

    def suchen(self) -> None:
        """Im Verteiler suchen und zur Fundstelle springen."""
        if self.projekt is None:
            return
        dialog = SuchDialog(
            self.projekt, self.schreibweise, self.zuletzt_gesucht, self
        )
        if dialog.exec() != SuchDialog.DialogCode.Accepted:
            self.zuletzt_gesucht = dialog.suchfeld.text()
            return
        self.zuletzt_gesucht = dialog.suchfeld.text()
        self._zur_fundstelle(dialog.gewaehlt)

    def _zur_fundstelle(self, fund) -> None:
        """Zeigt, wo das Gesuchte steht - in der Leiste oder im Dialog."""
        if fund is None:
            return
        if fund.bereich == suche.PROJEKTDATEN:
            # Dort steht es nicht in einer Zelle, sondern in einem Feld:
            # der Dialog ist die Fundstelle.
            self.projektdaten_bearbeiten()
            return
        if fund.adresse is None:
            return
        if self.leistenansicht.stelle_zeigen(fund.adresse, fund.feld):
            self.statusBar().showMessage(
                u("{0} · {1}: {2}").format(fund.ort, fund.beschriftung, fund.text), 8000
            )

    def projektdaten_bearbeiten(self) -> None:
        if self.projekt is None:
            return
        dialog = ProjektdatenDialog(
            self.projekt, self, vorlage=self.vorschau.blattvorlage
        )
        if dialog.exec() == ProjektdatenDialog.DialogCode.Accepted:
            dialog.uebernehmen()
            self._belegung_geaendert()
            # Der Verteilername steht im Fenstertitel - er kann sich
            # gerade geändert haben.
            self._titel_setzen()
            self.leistenansicht.aktualisieren()
            self.statusBar().showMessage(
                u("Projektdaten übernommen"), 8000
            )

    def ueber(self) -> None:
        """Fassung, Bausteine und Lizenzen - alles auf einen Blick."""

        def tabelle(zeilen) -> str:
            # Ohne <br> zwischen den Zeilen: das Trennzeichen der Tabelle
            # ist die Zeile selbst, sonst klafft dazwischen eine Lücke.
            return (
                "<table cellpadding='3' cellspacing='0'>"
                + "".join(zeilen)
                + "</table>"
            )

        bausteine = tabelle(
            f"<tr><td>{teil.name}</td>"
            f"<td><b>{teil.fassung}</b></td>"
            f"<td>{teil.lizenz}</td>"
            f"<td>{teil.aufgabe}</td></tr>"
            for teil in bestand.abhaengigkeiten()
        )
        umgebung = tabelle(
            f"<tr><td>{name}</td><td>{wert}</td></tr>"
            for name, wert in bestand.umgebung()
        )

        # Die Lizenzen stehen als Verweis da: im Netz immer zu erreichen,
        # und ausgelegt im Arbeitsordner auch ohne Netz.
        ordner = bestand.lizenzordner()
        verweise = " · ".join(
            f'<a href="{ziel}">{name}</a>' for name, ziel in LIZENZVERWEISE
        )
        vor_ort = (
            "<br>"
            + u("Im Arbeitsordner:")
            + f' <a href="{pathlib.Path(ordner).as_uri()}">{ordner}</a>'
            if ordner
            else ""
        )

        kasten = QMessageBox(self)
        kasten.setIconPixmap(self.windowIcon().pixmap(64, 64))
        kasten.setWindowTitle(u("Über Verteilerly"))
        kasten.setTextFormat(Qt.TextFormat.RichText)
        # Ohne diese beiden Zeilen sind die Verweise nur blauer Text.
        kasten.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextBrowserInteraction
        )
        kasten.setText(
            f"<b>Verteilerly {VERSION}</b><br>"
            + u("Dokumentation für LSA+-Verteiler in der Fernmeldetechnik.")
            + u(
                "<p>© 2026 {0} — freie Software unter der "
                "<b>GNU GPL, Version 3 oder später</b>. Ohne jede Gewährleistung.</p>"
            ).format(URHEBER)
            + u(
                "<p><i>Mit KI-Unterstützung entwickelt: Teile des Quelltextes "
                "sind mit Claude Code (Anthropic) erarbeitet.</i></p>"
            )
            + f"<p><b>{u('Bausteine')}</b></p>{bausteine}"
            + f"<p><b>{u('Lizenztexte')}</b><br>{verweise}{vor_ort}</p>"
            + f"<p><b>{u('Umgebung')}</b></p>{umgebung}"
        )
        for kind in kasten.findChildren(QLabel):
            kind.setOpenExternalLinks(True)
        kasten.exec()

    def dokumentation(self) -> None:
        """Die Dokumentation im Programm."""
        from .dialoge import DokumentationDialog

        DokumentationDialog(self).exec()

    def closeEvent(self, ereignis) -> None:
        if self._darf_verwerfen():
            ereignis.accept()
        else:
            ereignis.ignore()
