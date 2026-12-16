"""Tests zur Leistenansicht.

Die Tabelle laeuft ohne Fenster: die Qt-Plattform "offscreen" genuegt,
weil nur das Modell geprueft wird, nicht das Bild.
"""

import os
import pathlib
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QMessageBox

    from verteilerly.gui.dialoge import (
        DA_VORGABEN,
        NeuerVerteilerDialog,
        RestleitungenDialog,
    )
    from verteilerly.gui.vorschau import Vorschau
    from verteilerly.gui.leistenansicht import (
        SPALTE_ADER,
        SPALTE_BEMERKUNG,
        SPALTE_BEZEICHNUNG,
        SPALTE_FARBE,
        SPALTE_KABEL,
        SPALTE_RANGIERUNG,
        SPALTE_RANGIERUNG_2,
        SPALTE_STIFT,
        UEBERSCHRIFTEN,
        LeistenAnsicht,
        LeistenModell,
        ZusammengefassteKopfzeile,
    )

    ANWENDUNG = QApplication.instance() or QApplication([])
except ImportError:  # ohne Qt laufen wenigstens die uebrigen Tests
    ANWENDUNG = None

from . import bauteil_zurueckgeben
from verteilerly.farbcodes import farben_eintragen
from verteilerly.modell import (
    BRIEFKOPF_FELDER,
    Aderadresse,
    Kabelabschnitt,
    Projekt,
    Verteiler,
)
from verteilerly.vorlagen import Vorlage, Vorlagen


@unittest.skipIf(ANWENDUNG is None, "PySide6 ist nicht vorhanden")


class TestTextknoepfe(unittest.TestCase):
    """Ausrichtung, fett und kursiv für die gewählte Zelle."""

    def setUp(self):
        from verteilerly.gui.leistenansicht import LeistenAnsicht

        self.ansicht = LeistenAnsicht()
        bauteil_zurueckgeben(self, self.ansicht)
        self.ansicht.verteiler_setzen(Verteiler.aus_geometrie(1, 2, 10))
        self.ansicht.leiste_zeigen(1)
        self.ader = self.ansicht.modell._leiste.stift(1).ader("a")

    def _waehlen(self, zeile, spalte):
        self.ansicht.tabelle.setCurrentIndex(self.ansicht.modell.index(zeile, spalte))

    def test_ohne_gestaltbare_zelle_sind_sie_aus(self):
        """Was nicht geht, ist ausgegraut."""
        self._waehlen(0, SPALTE_STIFT)
        self.assertFalse(any(k.isEnabled() for k in self.ansicht.textknoepfe))

    def test_bei_einer_textzelle_sind_sie_an(self):
        self._waehlen(0, SPALTE_BEZEICHNUNG)
        self.assertTrue(all(k.isEnabled() for k in self.ansicht.textknoepfe))

    def test_mittig_und_fett_landen_in_der_ader(self):
        from verteilerly.modell import MITTE

        self._waehlen(0, SPALTE_BEZEICHNUNG)
        self.ansicht.ausrichtungsknoepfe[MITTE].click()
        self.ansicht.fett.click()
        stil = self.ader.stil("bezeichnung")
        self.assertEqual(stil.ausrichtung, "mitte")
        self.assertTrue(stil.fett)

    def test_nochmals_derselbe_knopf_nimmt_die_ausrichtung_zurueck(self):
        from verteilerly.modell import RECHTS

        self._waehlen(0, SPALTE_BEZEICHNUNG)
        self.ansicht.ausrichtungsknoepfe[RECHTS].click()
        self.ansicht.ausrichtungsknoepfe[RECHTS].click()
        self.assertEqual(self.ader.stil("bezeichnung").ausrichtung, "")

    def test_kursiv_schaltet_hin_und_her(self):
        self._waehlen(0, SPALTE_BEZEICHNUNG)
        self.ansicht.kursiv.click()
        self.assertTrue(self.ader.stil("bezeichnung").kursiv)
        self.ansicht.kursiv.click()
        self.assertFalse(self.ader.stil("bezeichnung").kursiv)

    def test_die_knoepfe_zeigen_die_gewaehlte_zelle(self):
        from verteilerly.modell import MITTE, Textstil

        self.ader.stil_setzen("bezeichnung", Textstil(MITTE, fett=True))
        self._waehlen(0, SPALTE_BEZEICHNUNG)
        self.assertTrue(self.ansicht.ausrichtungsknoepfe[MITTE].isChecked())
        self.assertTrue(self.ansicht.fett.isChecked())
        self.assertFalse(self.ansicht.kursiv.isChecked())
        # Eine andere Zelle hat ihren eigenen Stil.
        self._waehlen(1, SPALTE_BEZEICHNUNG)
        self.assertFalse(self.ansicht.fett.isChecked())

    def test_beide_rangierfelder_gehoeren_zu_einer_zelle(self):
        """Auf dem Blatt stehen sie nebeneinander in einer."""
        self._waehlen(0, SPALTE_RANGIERUNG)
        self.ansicht.fett.click()
        self._waehlen(0, SPALTE_RANGIERUNG_2)
        self.assertTrue(self.ansicht.fett.isChecked())

    def test_die_tabelle_zeigt_den_stil(self):
        from verteilerly.modell import RECHTS, Textstil

        self.ader.stil_setzen("bezeichnung", Textstil(RECHTS, fett=True, kursiv=True))
        index = self.ansicht.modell.index(0, SPALTE_BEZEICHNUNG)
        schrift = self.ansicht.modell.data(index, Qt.ItemDataRole.FontRole)
        self.assertTrue(schrift.bold())
        self.assertTrue(schrift.italic())
        lage = self.ansicht.modell.data(index, Qt.ItemDataRole.TextAlignmentRole)
        self.assertTrue(lage & int(Qt.AlignmentFlag.AlignRight))


class TestSchmaleLeistenansicht(unittest.TestCase):
    """Die Ansicht darf die Vorschau nicht aus dem Fenster schieben."""

    def _ansicht(self, kabelnamen=()):
        from verteilerly.gui.leistenansicht import LeistenAnsicht

        ansicht = LeistenAnsicht()
        self.addCleanup(ansicht.close)
        verteiler = Verteiler.aus_geometrie(1, 4, 10, name="Probe")
        for nummer, name in enumerate(kabelnamen, start=1):
            verteiler.kabel_anlegen(name, 1, nummer, 1)
        ansicht.verteiler_setzen(verteiler)
        ansicht.show()
        ANWENDUNG.processEvents()
        return ansicht

    def test_lange_kabelnamen_machen_sie_nicht_breiter(self):
        """Genau das schob die Vorschau hinaus, bis nichts mehr zu sehen war."""
        schmal = self._ansicht().minimumSizeHint().width()
        breit = self._ansicht([
            f"Musterleitung Obergeschoss Zimmer {i} vom Hauptverteiler im Keller"
            for i in range(1, 9)
        ]).minimumSizeHint().width()
        self.assertEqual(breit, schmal)

    def test_die_kopfleiste_bleibt_das_maß(self):
        """Schmaler als ihre Knöpfe wird sie nicht - die Tabelle rollt."""
        from verteilerly.gui.leistenansicht import SCHMALSTENS

        ansicht = self._ansicht()
        raender = ansicht.layout().contentsMargins()
        noetig = (
            ansicht.kopfleiste.minimumSize().width()
            + raender.left() + raender.right()
        )
        self.assertGreaterEqual(
            ansicht.minimumSizeHint().width(), min(noetig, SCHMALSTENS)
        )
        self.assertLessEqual(ansicht.minimumSizeHint().width(), max(noetig, SCHMALSTENS))


class TestFeldEinzelnKopieren(unittest.TestCase):
    """Ein Feld einer geteilten Zelle für sich kopieren und einfügen."""

    def setUp(self):
        from verteilerly.gui.leistenansicht import LeistenAnsicht
        from verteilerly.modell import Zellenteilung

        self.ansicht = LeistenAnsicht()
        bauteil_zurueckgeben(self, self.ansicht)
        self.verteiler = Verteiler.aus_geometrie(1, 2, 10)
        self.ansicht.verteiler_setzen(self.verteiler)
        self.ansicht.leiste_zeigen(1)
        self.ansicht.resize(900, 600)
        self.erste = self.verteiler.leiste(1).stift(1).ader("a")
        self.zweite = self.verteiler.leiste(1).stift(2).ader("a")
        self.erste.bezeichnung = "Melder 1"
        self.erste.teilung_setzen("bezeichnung", Zellenteilung(40, "Nst. 42"))
        self.zweite.bezeichnung = "Sirene"
        self.zweite.teilung_setzen("bezeichnung", Zellenteilung(40, "alt"))
        self.modell = self.ansicht.modell

    def _zelle(self, zeile):
        """Die Bezeichnung der a-Ader dieser Doppelader."""
        for z in range(self.modell.rowCount()):
            index = self.modell.index(z, SPALTE_BEZEICHNUNG)
            if self.modell._ader_zu(index) is (self.erste, self.zweite)[zeile]:
                return index
        raise AssertionError("Zeile nicht gefunden")

    def test_die_haelfte_unter_der_maus(self):
        from PySide6.QtCore import QRect

        index = self._zelle(0)
        kasten = QRect(0, 0, 200, 20)
        delegat = self.ansicht.delegat
        self.assertEqual(delegat.haelfte_bei(index, kasten, 10), 0)
        self.assertEqual(delegat.haelfte_bei(index, kasten, 190), 1)
        ungeteilt = self.modell.index(index.row(), SPALTE_FARBE)
        self.assertIsNone(delegat.haelfte_bei(ungeteilt, kasten, 10))

    def test_das_rechte_feld_allein_kopieren(self):
        from PySide6.QtWidgets import QApplication

        self.ansicht.feld_kopieren(self._zelle(0), 1)
        self.assertEqual(QApplication.clipboard().text(), "Nst. 42")
        self.ansicht.feld_kopieren(self._zelle(0), 0)
        self.assertEqual(QApplication.clipboard().text(), "Melder 1")

    def test_ins_rechte_feld_einfuegen_laesst_das_linke_stehen(self):
        from PySide6.QtWidgets import QApplication

        QApplication.clipboard().setText("Nst. 7")
        self.assertTrue(self.ansicht.feld_einfuegen(self._zelle(1), 1))
        self.assertEqual(self.zweite.teilung("bezeichnung").text, "Nst. 7")
        self.assertEqual(self.zweite.bezeichnung, "Sirene")

    def test_ins_linke_feld_einfuegen_laesst_das_rechte_stehen(self):
        from PySide6.QtWidgets import QApplication

        self.ansicht.feld_kopieren(self._zelle(0), 0)
        self.assertTrue(self.ansicht.feld_einfuegen(self._zelle(1), 0))
        self.assertEqual(self.zweite.bezeichnung, "Melder 1")
        self.assertEqual(self.zweite.teilung("bezeichnung").text, "alt")

    def test_mehrere_zellen_kommen_in_eine_zeile(self):
        from PySide6.QtWidgets import QApplication

        QApplication.clipboard().setText("a\tb\nc")
        self.ansicht.feld_einfuegen(self._zelle(1), 1)
        self.assertEqual(self.zweite.teilung("bezeichnung").text, "a b c")

    def test_das_menue_bietet_es_nur_auf_geteilten_zellen(self):
        from PySide6.QtWidgets import QApplication

        QApplication.clipboard().setText("x")
        kopieren, einfuegen = self.ansicht.feldaktionen(self._zelle(0), 1)
        self.assertIn("rechte", kopieren.text())
        self.assertTrue(einfuegen.isEnabled())
        kopieren.trigger()
        self.assertEqual(QApplication.clipboard().text(), "Nst. 42")

    def test_schreibgeschuetzt_wird_nichts_eingefuegt(self):
        from PySide6.QtWidgets import QApplication

        QApplication.clipboard().setText("neu")
        self.ansicht.schreibschutz_setzen(True)
        self.addCleanup(self.ansicht.schreibschutz_setzen, False)
        _kopieren, einfuegen = self.ansicht.feldaktionen(self._zelle(1), 1)
        self.assertFalse(einfuegen.isEnabled())
        self.assertFalse(self.ansicht.feld_einfuegen(self._zelle(1), 1))
        self.assertEqual(self.zweite.teilung("bezeichnung").text, "alt")


class TestZelleTeilen(unittest.TestCase):
    """Knopf und Prozentfeld für zwei Beschriftungsfelder."""

    def setUp(self):
        from verteilerly.gui.leistenansicht import LeistenAnsicht

        self.ansicht = LeistenAnsicht()
        bauteil_zurueckgeben(self, self.ansicht)
        self.verteiler = Verteiler.aus_geometrie(1, 2, 10)
        self.ansicht.verteiler_setzen(self.verteiler)
        self.ansicht.leiste_zeigen(1)
        self.ader = self.verteiler.leiste(1).stift(1).ader("a")

    def _waehlen(self, zeile, spalte):
        self.ansicht.tabelle.setCurrentIndex(self.ansicht.modell.index(zeile, spalte))

    def test_nur_bezeichnung_und_bemerkung_lassen_sich_teilen(self):
        for spalte, teilbar in (
            (SPALTE_BEZEICHNUNG, True),
            (SPALTE_BEMERKUNG, True),
            (SPALTE_FARBE, False),
            (SPALTE_RANGIERUNG, False),
            (SPALTE_STIFT, False),
        ):
            with self.subTest(spalte=spalte):
                self._waehlen(0, spalte)
                self.assertEqual(self.ansicht.teilen.isEnabled(), teilbar)

    def test_der_knopf_teilt_und_hebt_wieder_auf(self):
        self._waehlen(0, SPALTE_BEZEICHNUNG)
        self.ansicht.teilen.click()
        self.assertTrue(self.ader.teilung("bezeichnung").geteilt)
        self.ansicht.teilen.click()
        self.assertFalse(self.ader.teilung("bezeichnung").geteilt)

    def test_das_prozentfeld_gilt_nur_bei_geteilter_zelle(self):
        self._waehlen(0, SPALTE_BEZEICHNUNG)
        self.assertFalse(self.ansicht.anteil.isEnabled())
        self.ansicht.teilen.click()
        self.assertTrue(self.ansicht.anteil.isEnabled())

    def test_der_anteil_landet_in_der_ader(self):
        self._waehlen(0, SPALTE_BEZEICHNUNG)
        self.ansicht.teilen.click()
        self.ansicht.anteil.setValue(25)
        self.assertEqual(self.ader.teilung("bezeichnung").anteil, 25)

    def test_die_knoepfe_zeigen_die_gewaehlte_zelle(self):
        from verteilerly.modell import Zellenteilung

        self.ader.teilung_setzen("bezeichnung", Zellenteilung(35, "Nst. 42"))
        self._waehlen(0, SPALTE_BEZEICHNUNG)
        self.assertTrue(self.ansicht.teilen.isChecked())
        self.assertEqual(self.ansicht.anteil.value(), 35)
        self._waehlen(1, SPALTE_BEZEICHNUNG)
        self.assertFalse(self.ansicht.teilen.isChecked())

    def test_aufheben_behaelt_den_zweiten_text(self):
        from verteilerly.modell import Zellenteilung

        self.ader.teilung_setzen("bezeichnung", Zellenteilung(35, "Nst. 42"))
        self._waehlen(0, SPALTE_BEZEICHNUNG)
        self.ansicht.teilen.click()
        self.assertEqual(self.ader.teilung("bezeichnung").text, "Nst. 42")

    def test_der_editor_hat_zwei_felder(self):
        from verteilerly.modell import Zellenteilung

        self.ader.bezeichnung = "Amt 1"
        self.ader.teilung_setzen("bezeichnung", Zellenteilung(30, "Nst. 42"))
        index = self.ansicht.modell.index(0, SPALTE_BEZEICHNUNG)
        self.ansicht.tabelle.setCurrentIndex(index)
        self.ansicht.tabelle.edit(index)
        kasten = getattr(self.ansicht.tabelle.focusWidget(), "behaelter", None)
        self.assertIsNotNone(kasten)
        self.assertEqual([f.text() for f in kasten.felder], ["Amt 1", "Nst. 42"])

    def test_beide_felder_werden_gespeichert(self):
        from verteilerly.modell import Zellenteilung

        self.ader.bezeichnung = "Amt 1"
        self.ader.teilung_setzen("bezeichnung", Zellenteilung(30, "Nst. 42"))
        index = self.ansicht.modell.index(0, SPALTE_BEZEICHNUNG)
        self.ansicht.tabelle.setCurrentIndex(index)
        self.ansicht.tabelle.edit(index)
        kasten = getattr(self.ansicht.tabelle.focusWidget(), "behaelter", None)
        kasten.felder[0].setText("Amt 2")
        kasten.felder[1].setText("Nst. 7")
        self.ansicht.delegat.setModelData(kasten, self.ansicht.modell, index)
        self.assertEqual(self.ader.bezeichnung, "Amt 2")
        self.assertEqual(self.ader.teilung("bezeichnung").text, "Nst. 7")

    def test_tab_geht_ins_zweite_feld_statt_in_die_naechste_zelle(self):
        from PySide6.QtCore import QEvent
        from PySide6.QtGui import QKeyEvent
        from verteilerly.modell import Zellenteilung

        self.ader.teilung_setzen("bezeichnung", Zellenteilung(30, "Nst. 42"))
        index = self.ansicht.modell.index(0, SPALTE_BEZEICHNUNG)
        self.ansicht.tabelle.setCurrentIndex(index)
        self.ansicht.tabelle.edit(index)
        kasten = getattr(self.ansicht.tabelle.focusWidget(), "behaelter", None)
        taste = QKeyEvent(
            QEvent.Type.KeyPress, Qt.Key.Key_Tab, Qt.KeyboardModifier.NoModifier
        )
        self.assertTrue(self.ansicht.delegat.eventFilter(kasten.felder[0], taste))


@unittest.skipIf(ANWENDUNG is None, "PySide6 ist nicht vorhanden")
class TestEnterInGeteilterZelle(unittest.TestCase):
    """Enter geht geradewegs nach unten, nicht schräg."""

    def setUp(self):
        from PySide6.QtCore import QEvent
        from PySide6.QtGui import QKeyEvent
        from verteilerly.gui.leistenansicht import LeistenAnsicht
        from verteilerly.modell import Zellenteilung

        self.QEvent, self.QKeyEvent = QEvent, QKeyEvent
        self.Zellenteilung = Zellenteilung
        self.ansicht = LeistenAnsicht()
        bauteil_zurueckgeben(self, self.ansicht)
        self.verteiler = Verteiler.aus_geometrie(1, 2, 10)
        self.ansicht.verteiler_setzen(self.verteiler)
        self.ansicht.leiste_zeigen(1)
        self.ansicht.show()
        self.addCleanup(self.ansicht.hide)
        self.modell = self.ansicht.modell
        self.tabelle = self.ansicht.tabelle

    def _teilen(self, *zeilen, anteil=40):
        for zeile in zeilen:
            self.modell.teilung_setzen(
                self.modell.index(zeile, SPALTE_BEZEICHNUNG),
                self.Zellenteilung(anteil=anteil),
            )

    def _felder(self, zeile, spalte=SPALTE_BEZEICHNUNG):
        index = self.modell.index(zeile, spalte)
        self.tabelle.setCurrentIndex(index)
        self.tabelle.edit(index)
        ANWENDUNG.processEvents()
        return getattr(self.tabelle.focusWidget(), "behaelter", None)

    def _enter(self, feld, text=""):
        feld.setFocus()
        if text:
            feld.setText(text)
        ANWENDUNG.sendEvent(
            feld,
            self.QKeyEvent(
                self.QEvent.Type.KeyPress,
                Qt.Key.Key_Return,
                Qt.KeyboardModifier.NoModifier,
            ),
        )
        ANWENDUNG.processEvents()

    def _offenes_feld(self):
        """Das Eingabefeld, in dem die Marke gerade steht - oder None."""
        gerade = self.tabelle.focusWidget()
        return gerade if getattr(gerade, "behaelter", None) is not None else None

    def test_aus_dem_rechten_feld_geht_es_gerade_nach_unten(self):
        """Früher landete die Marke eine Spalte weiter rechts."""
        self._teilen(0, 1)
        kasten = self._felder(0)
        self._enter(kasten.felder[1], "rechts")
        self.assertEqual(self.tabelle.currentIndex().row(), 1)
        self.assertEqual(self.tabelle.currentIndex().column(), SPALTE_BEZEICHNUNG)

    def test_und_der_text_steht_im_zweiten_feld(self):
        self._teilen(0, 1)
        kasten = self._felder(0)
        self._enter(kasten.felder[1], "Nst. 42")
        index = self.modell.index(0, SPALTE_BEZEICHNUNG)
        self.assertEqual(self.modell.teilung(index).text, "Nst. 42")

    def test_die_naechste_geteilte_zeile_oeffnet_im_rechten_feld(self):
        self._teilen(0, 1)
        kasten = self._felder(0)
        self._enter(kasten.felder[1], "rechts")
        feld = self._offenes_feld()
        self.assertIsNotNone(feld, "kein Eingabefeld offen")
        self.assertIs(feld, feld.behaelter.felder[1])

    def test_aus_dem_linken_feld_bleibt_es_beim_blossen_weiterruecken(self):
        self._teilen(0, 1)
        kasten = self._felder(0)
        self._enter(kasten.felder[0], "links")
        self.assertEqual(self.tabelle.currentIndex().row(), 1)
        self.assertEqual(self.tabelle.currentIndex().column(), SPALTE_BEZEICHNUNG)
        self.assertIsNone(self._offenes_feld())

    def test_ist_die_zeile_darunter_ungeteilt_rueckt_nur_die_marke(self):
        self._teilen(0)
        kasten = self._felder(0)
        self._enter(kasten.felder[1], "rechts")
        self.assertEqual(self.tabelle.currentIndex().row(), 1)
        self.assertEqual(self.tabelle.currentIndex().column(), SPALTE_BEZEICHNUNG)
        self.assertIsNone(self._offenes_feld())

    def test_in_der_letzten_zeile_bleibt_die_marke_stehen(self):
        letzte = self.modell.rowCount() - 1
        self._teilen(letzte)
        kasten = self._felder(letzte)
        self._enter(kasten.felder[1], "Ende")
        self.assertEqual(self.tabelle.currentIndex().row(), letzte)
        self.assertEqual(self.tabelle.currentIndex().column(), SPALTE_BEZEICHNUNG)

    def test_ein_verlassenes_feld_behaelt_seinen_text(self):
        """Wer woanders hinklickt, statt Enter zu drücken, verliert nichts."""
        self._teilen(0)
        kasten = self._felder(0)
        kasten.felder[1].setFocus()
        kasten.felder[1].setText("weggeklickt")
        self.tabelle.setFocus()
        ANWENDUNG.processEvents()
        index = self.modell.index(0, SPALTE_BEZEICHNUNG)
        self.assertEqual(self.modell.teilung(index).text, "weggeklickt")

    def test_esc_verwirft_auch_in_der_geteilten_zelle(self):
        self._teilen(0)
        kasten = self._felder(0)
        kasten.felder[1].setFocus()
        kasten.felder[1].setText("verworfen")
        ANWENDUNG.sendEvent(
            kasten.felder[1],
            self.QKeyEvent(
                self.QEvent.Type.KeyPress,
                Qt.Key.Key_Escape,
                Qt.KeyboardModifier.NoModifier,
            ),
        )
        ANWENDUNG.processEvents()
        index = self.modell.index(0, SPALTE_BEZEICHNUNG)
        self.assertEqual(self.modell.teilung(index).text, "")


class TestMehrereZellenAufEinmal(unittest.TestCase):
    """Markierte Zellen werden zusammen gestaltet."""

    def setUp(self):
        from PySide6.QtCore import QItemSelection, QItemSelectionModel
        from verteilerly.gui.leistenansicht import LeistenAnsicht

        self.QItemSelection = QItemSelection
        self.QItemSelectionModel = QItemSelectionModel
        self.ansicht = LeistenAnsicht()
        bauteil_zurueckgeben(self, self.ansicht)
        self.verteiler = Verteiler.aus_geometrie(1, 2, 10)
        self.ansicht.verteiler_setzen(self.verteiler)
        self.ansicht.leiste_zeigen(1)

    def _ader(self, zeile):
        stift = self.verteiler.leiste(1).stift(zeile // 2 + 1)
        return stift.ader("a" if zeile % 2 == 0 else "b")

    def _markieren(self, von, bis, spalte):
        modell = self.ansicht.modell
        self.ansicht.tabelle.setCurrentIndex(modell.index(von, spalte))
        self.ansicht.tabelle.selectionModel().select(
            self.QItemSelection(modell.index(von, spalte), modell.index(bis, spalte)),
            self.QItemSelectionModel.SelectionFlag.Select,
        )

    def test_fett_gilt_fuer_alle_markierten(self):
        self._markieren(0, 3, SPALTE_BEZEICHNUNG)
        self.ansicht.fett.click()
        for zeile in range(4):
            with self.subTest(zeile=zeile):
                self.assertTrue(self._ader(zeile).stil("bezeichnung").fett)
        self.assertFalse(self._ader(4).stil("bezeichnung").fett)

    def test_ausrichtung_gilt_fuer_alle_markierten(self):
        from verteilerly.modell import MITTE

        self._markieren(0, 3, SPALTE_BEZEICHNUNG)
        self.ansicht.ausrichtungsknoepfe[MITTE].click()
        self.assertEqual(
            [self._ader(z).stil("bezeichnung").ausrichtung for z in range(4)],
            ["mitte"] * 4,
        )

    def test_teilen_gilt_fuer_alle_markierten(self):
        self._markieren(0, 3, SPALTE_BEMERKUNG)
        self.ansicht.teilen.click()
        self.ansicht.anteil.setValue(25)
        for zeile in range(4):
            with self.subTest(zeile=zeile):
                teilung = self._ader(zeile).teilung("bemerkung")
                self.assertTrue(teilung.geteilt)
                self.assertEqual(teilung.anteil, 25)
        self.assertFalse(self._ader(4).teilung("bemerkung").geteilt)

    def test_alle_bekommen_dasselbe_nicht_ihr_gegenteil(self):
        """Eine gemischte Auswahl wird gleichgezogen, nicht umgedreht."""
        from verteilerly.modell import Textstil

        self._ader(1).stil_setzen("bezeichnung", Textstil(fett=True))
        self._markieren(0, 3, SPALTE_BEZEICHNUNG)
        self.ansicht.fett.click()      # die aktuelle Zelle (0) ist nicht fett
        self.assertEqual(
            [self._ader(z).stil("bezeichnung").fett for z in range(4)], [True] * 4
        )

    def test_marke_in_einer_spalte_ohne_stil_sperrt_die_knoepfe_nicht(self):
        """Beim Ziehen steht die Marke auf der ersten Zelle - oft der Stift."""
        modell = self.ansicht.modell
        self.ansicht.tabelle.setCurrentIndex(modell.index(0, SPALTE_STIFT))
        self.assertFalse(self.ansicht.fett.isEnabled())
        self.ansicht.tabelle.selectionModel().select(
            self.QItemSelection(modell.index(0, SPALTE_STIFT), modell.index(0, SPALTE_KABEL)),
            self.QItemSelectionModel.SelectionFlag.Select,
        )
        self.assertTrue(self.ansicht.fett.isEnabled())
        self.ansicht.fett.click()
        self.assertTrue(self._ader(0).stil("bezeichnung").fett)

    def test_nicht_gestaltbare_zellen_in_der_auswahl_stoeren_nicht(self):
        modell = self.ansicht.modell
        self.ansicht.tabelle.setCurrentIndex(modell.index(0, SPALTE_BEZEICHNUNG))
        self.ansicht.tabelle.selectionModel().select(
            self.QItemSelection(modell.index(0, SPALTE_STIFT), modell.index(0, SPALTE_KABEL)),
            self.QItemSelectionModel.SelectionFlag.Select,
        )
        self.ansicht.fett.click()
        self.assertTrue(self._ader(0).stil("bezeichnung").fett)
        self.assertTrue(self._ader(0).stil("bemerkung").fett)
        self.assertTrue(self._ader(0).stil("farbe").fett)
        # Die Kabelspalte hat keinen Stil und wirft auch keinen Fehler.
        self.assertIsNone(modell.stil(modell.index(0, SPALTE_KABEL)))


class TestKabelDialog(unittest.TestCase):
    """Kabel auflegen und bearbeiten."""

    def setUp(self):
        from verteilerly import pfade
        from verteilerly.farbcodes import Kabeltypen
        from verteilerly.gui.dialoge import KabelDialog

        self.KabelDialog = KabelDialog
        self.typen = Kabeltypen.laden(pfade.kabeltypenordner())
        self.verteiler = Verteiler.aus_geometrie(1, 2, 10)

    def _dialog(self, kabel=None, leiste=1, start=1):
        dialog = self.KabelDialog(
            self.verteiler, self.typen, leiste, start, kabel=kabel
        )
        self.addCleanup(dialog.close)
        return dialog

    def _beschriftungen(self, dialog):
        from PySide6.QtWidgets import QFormLayout

        form = dialog.findChild(QFormLayout)
        return [
            form.itemAt(i, QFormLayout.ItemRole.LabelRole).widget().text()
            for i in range(form.rowCount())
            if form.itemAt(i, QFormLayout.ItemRole.LabelRole)
        ]

    def test_der_dialog_faengt_mit_dem_haeufigsten_kabel_an(self):
        """Zwei Doppeladern, J-Y(St)Y - das liegt im Bestand am häufigsten."""
        from verteilerly.gui.dialoge import VORGABE_KABEL_DA, VORGABE_KABELTYP

        dialog = self._dialog()
        self.assertEqual(dialog.kabel_da.value(), VORGABE_KABEL_DA)
        self.assertEqual(dialog.auflegen_da.value(), VORGABE_KABEL_DA)
        self.assertEqual(dialog.kabeltyp.currentData(), VORGABE_KABELTYP)
        angaben = dialog.angaben()
        self.assertEqual(angaben["da_gesamt"], VORGABE_KABEL_DA)
        self.assertEqual(angaben["kabeltyp"], VORGABE_KABELTYP)

    def test_ohne_den_vorgabetyp_bleibt_es_bei_von_hand(self):
        """Wer ihn weggeworfen hat, bekommt wieder „ohne“ zu sehen."""
        from verteilerly.farbcodes import Kabeltypen

        dialog = self.KabelDialog(self.verteiler, Kabeltypen({}, {}), 1, 1)
        self.addCleanup(dialog.close)
        self.assertIsNone(dialog.kabeltyp.currentData())

    def test_der_startpunkt_heisst_stift(self):
        beschriftungen = self._beschriftungen(self._dialog())
        self.assertIn("Ab Stift:", beschriftungen)
        self.assertNotIn("Ab Doppelader:", beschriftungen)

    def test_die_kabelgroesse_zieht_das_auflegen_mit(self):
        """Der Regelfall ist, dass ein Kabel ganz aufgelegt wird."""
        dialog = self._dialog()
        dialog.kabel_da.setValue(6)
        self.assertEqual(dialog.auflegen_da.value(), 6)
        dialog.kabel_da.setValue(12)
        self.assertEqual(dialog.auflegen_da.value(), 12)
        self.assertEqual(dialog.kuerzungshinweis.text(), "")

    def test_kuerzen_bleibt_moeglich(self):
        dialog = self._dialog()
        dialog.kabel_da.setValue(6)
        dialog.auflegen_da.setValue(4)
        self.assertEqual(dialog.angaben()["anzahl_da"], 4)
        self.assertEqual(dialog.angaben()["da_gesamt"], 6)
        self.assertIn("2 DA", dialog.kuerzungshinweis.text())

    def test_beim_bearbeiten_bleibt_nur_die_lage_stehen(self):
        """Leiste und Anfang stehen fest, die Länge nicht."""
        kabel = self.verteiler.kabel_anlegen(
            "Probe", 1, 1, 4, kabeltyp="jystyv", da_gesamt=6
        )
        dialog = self._dialog(kabel=kabel)
        self.assertFalse(dialog.leiste.isEnabled())
        self.assertFalse(dialog.start.isEnabled())
        self.assertTrue(dialog.auflegen_da.isEnabled())
        self.assertEqual(dialog.kabel_da.value(), 6)
        self.assertEqual(dialog.auflegen_da.value(), 4)
        self.assertIn("2 DA", dialog.kuerzungshinweis.text())

    def test_die_groesse_zieht_das_aufgelegte_auch_beim_bearbeiten_mit(self):
        kabel = self.verteiler.kabel_anlegen(
            "Probe", 1, 1, 4, kabeltyp="jystyv", da_gesamt=6
        )
        dialog = self._dialog(kabel=kabel)
        dialog.kabel_da.setValue(10)
        self.assertEqual(dialog.auflegen_da.value(), 10)
        self.assertEqual(dialog.kuerzungshinweis.text(), "")
        # Und kürzen bleibt möglich.
        dialog.auflegen_da.setValue(7)
        self.assertIn("3 DA", dialog.kuerzungshinweis.text())


class TestEntfLeertZellen(unittest.TestCase):
    """Eine Zelle leeren, ohne sie erst zu öffnen."""

    def setUp(self):
        from PySide6.QtCore import QEvent, QItemSelection, QItemSelectionModel
        from PySide6.QtGui import QKeyEvent
        from verteilerly.gui.leistenansicht import LeistenAnsicht

        self.QEvent, self.QKeyEvent = QEvent, QKeyEvent
        self.QItemSelection = QItemSelection
        self.QItemSelectionModel = QItemSelectionModel
        self.ansicht = LeistenAnsicht()
        bauteil_zurueckgeben(self, self.ansicht)
        self.verteiler = Verteiler.aus_geometrie(1, 2, 10)
        self.verteiler.kabel_anlegen("Leitung", 1, 1, 4)
        self.ansicht.verteiler_setzen(self.verteiler)
        self.ansicht.leiste_zeigen(1)
        self.ader = self.verteiler.leiste(1).stift(1).ader("a")

    def _entf(self):
        ANWENDUNG.sendEvent(
            self.ansicht.tabelle,
            self.QKeyEvent(
                self.QEvent.Type.KeyPress,
                Qt.Key.Key_Delete,
                Qt.KeyboardModifier.NoModifier,
            ),
        )

    def _waehlen(self, zeile, spalte):
        self.ansicht.tabelle.setCurrentIndex(self.ansicht.modell.index(zeile, spalte))

    def test_entf_leert_die_gewaehlte_zelle(self):
        self.ader.bezeichnung = "Amt 1"
        self._waehlen(0, SPALTE_BEZEICHNUNG)
        self._entf()
        self.assertEqual(self.ader.bezeichnung, "")

    def test_entf_leert_beide_felder_einer_geteilten_zelle(self):
        from verteilerly.modell import Zellenteilung

        self.ader.bezeichnung = "Amt 1"
        self.ader.teilung_setzen("bezeichnung", Zellenteilung(30, "Nst. 42"))
        self._waehlen(0, SPALTE_BEZEICHNUNG)
        self._entf()
        self.assertEqual(self.ader.bezeichnung, "")
        self.assertEqual(self.ader.teilung("bezeichnung").text, "")
        # Die Teilung selbst bleibt - gelöscht wird der Text, nicht die Form.
        self.assertTrue(self.ader.teilung("bezeichnung").geteilt)

    def test_entf_nimmt_eine_rangierung_weg(self):
        self.verteiler.rangierung_anlegen(
            Aderadresse(1, 1, "a"), Aderadresse(1, 5, "b")
        )
        self._waehlen(0, SPALTE_RANGIERUNG)
        self._entf()
        self.assertEqual(self.verteiler.rangierungen, [])

    def test_entf_leert_die_kabelbeschriftung_nimmt_aber_kein_kabel_ab(self):
        self._waehlen(0, SPALTE_KABEL)
        self._entf()
        self.assertEqual(self.verteiler.kabel[0].beschriftung, "")
        self.assertEqual(len(self.verteiler.kabel), 1)

    def test_stift_und_ader_bleiben(self):
        self._waehlen(0, SPALTE_STIFT)
        self._entf()
        self.assertEqual(
            self.ansicht.modell.data(self.ansicht.modell.index(0, SPALTE_STIFT)), "1"
        )

    def test_entf_leert_alle_markierten_zellen(self):
        self.ader.farbe = "rt"
        self.ader.bezeichnung = "Amt 1"
        self.ader.bemerkung = "geprüft"
        modell = self.ansicht.modell
        self._waehlen(0, SPALTE_FARBE)
        self.ansicht.tabelle.selectionModel().select(
            self.QItemSelection(modell.index(0, SPALTE_FARBE),
                                modell.index(0, SPALTE_BEMERKUNG)),
            self.QItemSelectionModel.SelectionFlag.Select,
        )
        self._entf()
        self.assertEqual(
            (self.ader.farbe, self.ader.bezeichnung, self.ader.bemerkung), ("", "", "")
        )

    def test_beim_bearbeiten_greift_entf_nicht(self):
        """Dort gehört die Taste dem Eingabefeld - sie löscht Zeichen."""
        self.ader.bezeichnung = "Bleibt"
        index = self.ansicht.modell.index(0, SPALTE_BEZEICHNUNG)
        self.ansicht.tabelle.setCurrentIndex(index)
        self.ansicht.tabelle.edit(index)
        self._entf()
        self.assertEqual(self.ader.bezeichnung, "Bleibt")


class TestZoomInDenArbeitsansichten(unittest.TestCase):
    """Verteilerbelegung und Leiste lassen sich vergrößern."""

    def setUp(self):
        from verteilerly.gui.hauptfenster import Hauptfenster

        verteiler = Verteiler.aus_geometrie(1, 4, 10, name="Probe")
        verteiler.kabel_anlegen("Halle Ost", 1, 1, 2)
        self.fenster = Hauptfenster()
        bauteil_zurueckgeben(self, self.fenster)
        self.fenster._projekt_setzen(Projekt(verteiler=verteiler), None)
        self.uebersicht = self.fenster.uebersicht
        self.ansicht = self.fenster.leistenansicht

    def test_die_uebersicht_waechst_mit_zellen_und_schrift(self):
        klein = (self.uebersicht.zelle_b, self.uebersicht.zelle_h)
        flaeche = self.uebersicht.sizeHint().width()
        schrift = self.uebersicht.font().pointSizeF()

        self.fenster.uebersichtszoom.zoom_setzen(2.0)
        self.assertEqual(
            (self.uebersicht.zelle_b, self.uebersicht.zelle_h),
            (klein[0] * 2, klein[1] * 2),
        )
        self.assertGreater(self.uebersicht.sizeHint().width(), flaeche)
        self.assertGreater(self.uebersicht.font().pointSizeF(), schrift)

    def test_die_uebersicht_trifft_die_zelle_auch_vergroessert(self):
        """Wer auf eine Doppelader klickt, muss sie auch treffen."""
        self.fenster.uebersichtszoom.zoom_setzen(2.0)
        kasten = self.uebersicht._kaesten[1]
        mitte_da3 = kasten.left() + 2 * self.uebersicht.zelle_b + 5
        self.assertEqual(
            self.uebersicht._zelle_bei(mitte_da3, kasten.top() + 5), (1, 3)
        )

    def test_die_leiste_waechst_in_schrift_und_zeilenhoehe(self):
        hoehe = self.ansicht.tabelle.verticalHeader().defaultSectionSize()
        schrift = self.ansicht.tabelle.font().pointSizeF()

        self.ansicht.zoomleiste.zoom_setzen(1.5)
        self.assertGreater(
            self.ansicht.tabelle.verticalHeader().defaultSectionSize(), hoehe
        )
        self.assertGreater(self.ansicht.tabelle.font().pointSizeF(), schrift)
        # Auch die eigene Schrift einer Zelle waechst mit - sonst bliebe
        # die Rangierspalte stehen, waehrend alles andere groesser wird.
        self.assertEqual(self.ansicht.modell.zoom, 1.5)

    def test_kleiner_geht_auch(self):
        self.ansicht.zoomleiste.zoom_setzen(0.5)
        self.fenster.uebersichtszoom.zoom_setzen(0.5)
        self.assertLess(self.ansicht.tabelle.font().pointSizeF(), 9.0)
        self.assertLess(self.uebersicht.zelle_b, 38)

    def test_an_den_enden_sind_die_knoepfe_aus(self):
        from verteilerly.gui.zoom import STUFEN

        leiste = self.fenster.uebersichtszoom
        leiste.zoom_setzen(STUFEN[0])
        self.assertFalse(leiste.kleiner.isEnabled())
        self.assertTrue(leiste.groesser.isEnabled())
        leiste.zoom_setzen(STUFEN[-1])
        self.assertTrue(leiste.kleiner.isEnabled())
        self.assertFalse(leiste.groesser.isEnabled())

    def test_strg_und_rad_schalten_eine_stufe(self):
        from PySide6.QtCore import QPoint, QPointF
        from PySide6.QtGui import QWheelEvent

        def rad(strg):
            return QWheelEvent(
                QPointF(10, 10), QPointF(10, 10), QPoint(0, 0), QPoint(0, 120),
                Qt.MouseButton.NoButton,
                Qt.KeyboardModifier.ControlModifier if strg
                else Qt.KeyboardModifier.NoModifier,
                Qt.ScrollPhase.NoScrollPhase, False,
            )

        vorher = self.fenster.uebersichtszoom.zoom()
        self.uebersicht.wheelEvent(rad(strg=True))
        self.assertGreater(self.fenster.uebersichtszoom.zoom(), vorher)
        # Ohne Strg bleibt das Ereignis liegen - sonst rollt nichts mehr.
        jetzt = self.fenster.uebersichtszoom.zoom()
        ereignis = rad(strg=False)
        self.uebersicht.wheelEvent(ereignis)
        self.assertEqual(self.fenster.uebersichtszoom.zoom(), jetzt)
        self.assertFalse(ereignis.isAccepted())


class TestZellenZwischenablage(unittest.TestCase):
    """Ausschneiden, Kopieren und Einfügen in der Leistenansicht."""

    def setUp(self):
        from PySide6.QtWidgets import QApplication
        from verteilerly.gui.leistenansicht import LeistenAnsicht

        verteiler = Verteiler.aus_geometrie(1, 2, 10)
        leiste = verteiler.leiste(1)
        leiste.stift(1).ader("a").bezeichnung = "Melder 1"
        leiste.stift(1).ader("a").bemerkung = "geprüft"
        leiste.stift(2).ader("a").bezeichnung = "Melder 2"
        self.ansicht = LeistenAnsicht()
        bauteil_zurueckgeben(self, self.ansicht)
        self.ansicht.verteiler_setzen(verteiler)
        self.ansicht.leiste_zeigen(1)
        self.modell = self.ansicht.modell
        self.tabelle = self.ansicht.tabelle
        self.ablage = QApplication.clipboard()
        self.gemeldet = []
        self.ansicht.belegung_geaendert.connect(lambda: self.gemeldet.append(1))

    def _markieren(self, zeilen, spalten):
        from PySide6.QtCore import QItemSelectionModel

        # Erst die Marke, dann markieren: setCurrentIndex wirft die
        # Markierung sonst wieder weg.
        self.tabelle.setCurrentIndex(self.modell.index(zeilen[0], spalten[0]))
        wahl = self.tabelle.selectionModel()
        wahl.clearSelection()
        for zeile in zeilen:
            for spalte in spalten:
                wahl.select(
                    self.modell.index(zeile, spalte),
                    QItemSelectionModel.SelectionFlag.Select,
                )

    def _wert(self, zeile, spalte):
        return self.modell.data(self.modell.index(zeile, spalte))

    def test_kopiert_wird_der_ganze_block(self):
        """Mit dem, was dazwischenliegt - sonst verrutschen die Spalten."""
        self._markieren([0, 2], [SPALTE_BEZEICHNUNG, SPALTE_BEMERKUNG])
        self.ansicht.zellen_kopieren()
        zeilen = self.ablage.text().split("\n")
        self.assertEqual(len(zeilen), 3)
        self.assertTrue(zeilen[0].startswith("Melder 1\t"))
        self.assertTrue(zeilen[0].endswith("\tgeprüft"))
        self.assertEqual(
            len(zeilen[0].split("\t")), SPALTE_BEMERKUNG - SPALTE_BEZEICHNUNG + 1
        )

    def test_eingefuegt_steht_es_in_denselben_spalten(self):
        self._markieren([0], [SPALTE_BEZEICHNUNG, SPALTE_BEMERKUNG])
        self.ansicht.zellen_kopieren()
        self.tabelle.setCurrentIndex(self.modell.index(5, SPALTE_BEZEICHNUNG))
        self.ansicht.zellen_einfuegen()
        self.assertEqual(self._wert(5, SPALTE_BEZEICHNUNG), "Melder 1")
        self.assertEqual(self._wert(5, SPALTE_BEMERKUNG), "geprüft")

    def test_ein_einfuegen_ist_ein_schritt_zum_zuruecknehmen(self):
        """Zwanzig Zellen sollen nicht zwanzigmal zurueckzunehmen sein."""
        self._markieren([0, 1], [SPALTE_BEZEICHNUNG, SPALTE_BEMERKUNG])
        self.ansicht.zellen_kopieren()
        self.tabelle.setCurrentIndex(self.modell.index(5, SPALTE_BEZEICHNUNG))
        self.gemeldet.clear()
        gesetzt = self.ansicht.zellen_einfuegen()
        self.assertGreater(gesetzt, 1)
        self.assertEqual(len(self.gemeldet), 1)

    def test_ausschneiden_kopiert_und_leert(self):
        self._markieren([0], [SPALTE_BEZEICHNUNG])
        self.ansicht.zellen_ausschneiden()
        self.assertEqual(self.ablage.text(), "Melder 1")
        self.assertEqual(self._wert(0, SPALTE_BEZEICHNUNG), "")

    def test_was_sich_nicht_beschreiben_laesst_bleibt(self):
        """Stift und Ader stehen fest - dorthin wird nichts eingefuegt."""
        self.ablage.setText("Unfug")
        vorher = self._wert(3, SPALTE_STIFT)
        self.tabelle.setCurrentIndex(self.modell.index(3, SPALTE_STIFT))
        self.assertEqual(self.ansicht.zellen_einfuegen(), 0)
        self.assertEqual(self._wert(3, SPALTE_STIFT), vorher)

    def test_schreibgeschuetzt_geht_nur_kopieren(self):
        self.ansicht.schreibschutz_setzen(True, "Probe")
        self._markieren([0], [SPALTE_BEZEICHNUNG])
        self.ansicht.zellen_kopieren()
        self.assertEqual(self.ablage.text(), "Melder 1")
        self.ansicht.zellen_ausschneiden()
        self.assertEqual(self._wert(0, SPALTE_BEZEICHNUNG), "Melder 1")
        self.ablage.setText("Fremd")
        self.tabelle.setCurrentIndex(self.modell.index(5, SPALTE_BEZEICHNUNG))
        self.assertEqual(self.ansicht.zellen_einfuegen(), 0)

    def _teilen(self, zeile, spalte, anteil, rechts):
        from verteilerly.modell import Zellenteilung

        self.modell.teilung_setzen(
            self.modell.index(zeile, spalte),
            Zellenteilung(anteil=anteil, text=rechts, geteilt=True),
        )

    def test_eine_geteilte_zelle_kommt_ganz_mit(self):
        """Beide Felder und der Anteil - nicht nur die linke Hälfte."""
        self._teilen(0, SPALTE_BEZEICHNUNG, 35, "EG 12")
        self._markieren([0], [SPALTE_BEZEICHNUNG])
        self.ansicht.zellen_kopieren()
        self.tabelle.setCurrentIndex(self.modell.index(5, SPALTE_BEZEICHNUNG))
        self.ansicht.zellen_einfuegen()

        ziel = self.modell.index(5, SPALTE_BEZEICHNUNG)
        teilung = self.modell.teilung(ziel)
        self.assertEqual(self.modell.data(ziel), "Melder 1")
        self.assertTrue(teilung.geteilt)
        self.assertEqual(teilung.anteil, 35)
        self.assertEqual(teilung.text, "EG 12")

    def test_der_schlichte_text_traegt_beide_felder_hintereinander(self):
        """Fuer Excel und CSV: ein Raster kennt keine halbe Spalte."""
        self._teilen(0, SPALTE_BEZEICHNUNG, 35, "EG 12")
        self._markieren([0], [SPALTE_BEZEICHNUNG])
        self.ansicht.zellen_kopieren()
        self.assertEqual(self.ablage.text(), "Melder 1 EG 12")

    def test_eine_ungeteilte_zelle_hebt_die_teilung_am_ziel_auf(self):
        """Eingefuegt wird, was kopiert wurde - auch die Ungeteiltheit."""
        self._teilen(5, SPALTE_BEZEICHNUNG, 50, "bleibt nicht")
        # Zeile 2 ist Stift 2, Ader a - dort steht "Melder 2", ungeteilt.
        self._markieren([2], [SPALTE_BEZEICHNUNG])
        self.ansicht.zellen_kopieren()
        self.tabelle.setCurrentIndex(self.modell.index(5, SPALTE_BEZEICHNUNG))
        self.ansicht.zellen_einfuegen()
        teilung = self.modell.teilung(self.modell.index(5, SPALTE_BEZEICHNUNG))
        self.assertFalse(teilung.geteilt)
        self.assertEqual(teilung.text, "")

    def test_fremder_text_laesst_die_teilung_in_ruhe(self):
        """Von aussen kommt nur Text - ueber die Teilung sagt er nichts."""
        self._teilen(5, SPALTE_BEZEICHNUNG, 40, "bleibt")
        self.ablage.setText("Von außen")
        self.tabelle.setCurrentIndex(self.modell.index(5, SPALTE_BEZEICHNUNG))
        self.ansicht.zellen_einfuegen()
        ziel = self.modell.index(5, SPALTE_BEZEICHNUNG)
        self.assertEqual(self.modell.data(ziel), "Von außen")
        teilung = self.modell.teilung(ziel)
        self.assertTrue(teilung.geteilt)
        self.assertEqual(teilung.text, "bleibt")

    def test_das_menue_graut_aus_was_nicht_geht(self):
        self.ablage.clear()
        self._markieren([0], [SPALTE_BEZEICHNUNG])
        self.ansicht.zellenmenue_auffrischen()
        self.assertTrue(self.ansicht.aktion_kopieren.isEnabled())
        self.assertTrue(self.ansicht.aktion_ausschneiden.isEnabled())
        self.assertFalse(self.ansicht.aktion_einfuegen.isEnabled())

        self.ablage.setText("Etwas")
        self.ansicht.zellenmenue_auffrischen()
        self.assertTrue(self.ansicht.aktion_einfuegen.isEnabled())

        self.ansicht.schreibschutz_setzen(True, "Probe")
        self.ansicht.zellenmenue_auffrischen()
        self.assertFalse(self.ansicht.aktion_ausschneiden.isEnabled())
        self.assertFalse(self.ansicht.aktion_einfuegen.isEnabled())
        self.assertTrue(self.ansicht.aktion_kopieren.isEnabled())


class TestLeitungsZwischenablage(unittest.TestCase):
    """Leitungen in der Verteilerbelegung ausschneiden und einfügen."""

    def setUp(self):
        from verteilerly.gui import hauptfenster
        from verteilerly.gui.hauptfenster import Hauptfenster

        verteiler = Verteiler.aus_geometrie(1, 4, 10, name="Probe")
        self.kabel = verteiler.kabel_anlegen("Halle Ost", 1, 1, 2)
        verteiler.ader(Aderadresse(1, 1, "a")).bezeichnung = "Melder 1"
        verteiler.rangierung_anlegen(
            Aderadresse(1, 1, "a"), Aderadresse(2, 1, "a")
        )
        self.fenster = Hauptfenster()
        # Ein geaendertes Projekt fragt beim Schliessen nach - und ein
        # unbeantworteter Dialog haengt die Testreihe auf.
        verwerfen = mock.patch.object(
            hauptfenster, "frage",
            return_value=QMessageBox.StandardButton.Discard,
        )
        verwerfen.start()
        self.addCleanup(verwerfen.stop)
        bauteil_zurueckgeben(self, self.fenster)
        self.fenster._projekt_setzen(Projekt(verteiler=verteiler), None)
        self.verteiler = verteiler

    def _plaetze(self):
        return {
            kabel.beschriftung: (
                kabel.abschnitte[0].leiste, kabel.abschnitte[0].start_da
            )
            for kabel in self.verteiler.kabel
        }

    def test_kopieren_legt_ein_zweites_kabel(self):
        self.fenster._kabel_ablage("kopieren", self.kabel, 1, 1)
        self.assertTrue(self.fenster.uebersicht.ablage_voll)
        self.fenster._kabel_ablage("einfuegen", None, 2, 1)
        self.assertEqual(self._plaetze()["Halle Ost"], (1, 1))
        self.assertEqual(self._plaetze()["Halle Ost (Kopie)"], (2, 1))
        # Kopiert wird mehrfach - die Ablage bleibt voll.
        self.assertTrue(self.fenster.uebersicht.ablage_voll)

    def test_ausschneiden_zieht_erst_beim_einfuegen_um(self):
        """Mit Adern und Rangierungen - darum zieht es um, statt neu zu entstehen."""
        self.fenster._kabel_ablage("ausschneiden", self.kabel, 1, 1)
        self.assertEqual(self._plaetze()["Halle Ost"], (1, 1))
        self.fenster._kabel_ablage("einfuegen", None, 3, 5)
        self.assertEqual(self._plaetze()["Halle Ost"], (3, 5))
        self.assertEqual(
            self.verteiler.ader(Aderadresse(3, 5, "a")).bezeichnung, "Melder 1"
        )
        self.assertEqual(len(self.verteiler.rangierungen), 1)
        # Einmal eingefuegt ist die Ablage leer.
        self.assertFalse(self.fenster.uebersicht.ablage_voll)

    def test_ohne_ablage_sagt_es_die_statuszeile(self):
        self.fenster._kabel_ablage("einfuegen", None, 2, 1)
        self.assertIn("keine Leitung", self.fenster.statusBar().currentMessage())

    def test_ein_entferntes_kabel_wird_nicht_eingefuegt(self):
        self.fenster._kabel_ablage("kopieren", self.kabel, 1, 1)
        self.verteiler.kabel_entfernen(self.kabel)
        self.fenster._kabel_ablage("einfuegen", None, 2, 1)
        self.assertIn("gibt es nicht mehr", self.fenster.statusBar().currentMessage())
        self.assertFalse(self.fenster.uebersicht.ablage_voll)

    def test_schreibgeschuetzt_bleibt_die_belegung_wie_sie_ist(self):
        self.fenster.schreibschutz_setzen(True, "Probe")
        self.fenster._kabel_ablage("ausschneiden", self.kabel, 1, 1)
        self.assertFalse(self.fenster.uebersicht.ablage_voll)
        # Kopieren geht, Einfuegen nicht.
        self.fenster.schreibschutz_setzen(False)
        self.fenster._kabel_ablage("kopieren", self.kabel, 1, 1)
        self.fenster.schreibschutz_setzen(True, "Probe")
        self.fenster._kabel_ablage("einfuegen", None, 2, 1)
        self.assertEqual(len(self.verteiler.kabel), 1)

    def test_das_menue_zeigt_nur_was_geht(self):
        uebersicht = self.fenster.uebersicht
        uebersicht.menue_auffrischen(self.kabel)
        self.assertTrue(uebersicht.aktion_kopieren.isEnabled())
        self.assertTrue(uebersicht.aktion_ausschneiden.isEnabled())
        self.assertFalse(uebersicht.aktion_einfuegen.isEnabled())

        uebersicht.menue_auffrischen(None)
        self.assertFalse(uebersicht.aktion_kopieren.isEnabled())

        self.fenster._kabel_ablage("kopieren", self.kabel, 1, 1)
        uebersicht.menue_auffrischen(None)
        self.assertTrue(uebersicht.aktion_einfuegen.isEnabled())

    def test_nach_dem_menue_gelten_die_kuerzel_wieder(self):
        """Ein ausgegrauter Eintrag loest auch sein Kuerzel nicht aus."""
        uebersicht = self.fenster.uebersicht
        uebersicht.menue_auffrischen(None)
        uebersicht.kuerzel_freigeben()
        for handlung in (
            uebersicht.aktion_ausschneiden,
            uebersicht.aktion_kopieren,
            uebersicht.aktion_einfuegen,
        ):
            self.assertTrue(handlung.isEnabled())

    def test_strg_c_und_strg_v_nach_einem_klick_auf_das_kabel(self):
        """Der Klick setzt die Marke der Tabelle, laesst aber den Fokus da.

        Mit dem Fokus in der Tabelle kopierte Strg+C Zellen statt der
        Leitung - die Kuerzel der Uebersicht gelten nur fuer sie selbst.
        """
        from PySide6.QtTest import QTest

        self.fenster.show()
        self.fenster.activateWindow()
        ANWENDUNG.processEvents()
        uebersicht = self.fenster.uebersicht
        strg = Qt.KeyboardModifier.ControlModifier
        # QTest.keyClick mit Strg laesst die Anwendung offscreen glauben,
        # Strg sei noch gedrueckt - der naechste Test waehlte dann
        # Zellen hinzu, statt sie zu ersetzen. Ein Druck auf Strg selbst
        # loest es wieder.
        self.addCleanup(QTest.keyClick, uebersicht, Qt.Key.Key_Control)
        QTest.mouseClick(
            uebersicht, Qt.MouseButton.LeftButton,
            pos=uebersicht._zellrechteck(1, 2).center(),
        )
        ANWENDUNG.processEvents()
        self.assertIs(ANWENDUNG.focusWidget(), uebersicht)
        # Die Marke springt trotzdem an den Anfang des Kabels.
        marke = self.fenster.leistenansicht.tabelle.currentIndex()
        self.assertEqual((marke.row(), marke.column()), (0, SPALTE_BEZEICHNUNG))

        QTest.keyClick(uebersicht, Qt.Key.Key_C, strg)
        self.assertIsNotNone(self.fenster._kabelablage)
        QTest.mouseClick(
            uebersicht, Qt.MouseButton.LeftButton,
            pos=uebersicht._zellrechteck(2, 1).center(),
        )
        QTest.keyClick(uebersicht, Qt.Key.Key_V, strg)
        self.assertEqual(self._plaetze()["Halle Ost (Kopie)"], (2, 1))


class TestEnterSpringtWeiter(unittest.TestCase):
    """Enter schließt die Eingabe und geht eine Zeile tiefer."""

    def setUp(self):
        from PySide6.QtCore import QEvent
        from PySide6.QtGui import QKeyEvent
        from verteilerly.gui.leistenansicht import LeistenAnsicht

        self.QEvent, self.QKeyEvent = QEvent, QKeyEvent
        self.ansicht = LeistenAnsicht()
        bauteil_zurueckgeben(self, self.ansicht)
        self.ansicht.verteiler_setzen(Verteiler.aus_geometrie(1, 2, 10))
        self.ansicht.leiste_zeigen(1)
        self.tabelle = self.ansicht.tabelle

    def _tippen(self, zeile, spalte, text):
        index = self.ansicht.modell.index(zeile, spalte)
        self.tabelle.setCurrentIndex(index)
        self.tabelle.edit(index)
        feld = self.tabelle.focusWidget()
        feld.setText(text)
        ANWENDUNG.sendEvent(
            feld,
            self.QKeyEvent(
                self.QEvent.Type.KeyPress,
                Qt.Key.Key_Return,
                Qt.KeyboardModifier.NoModifier,
            ),
        )

    def test_der_wert_steht_und_die_marke_ist_eine_zeile_tiefer(self):
        self._tippen(0, SPALTE_BEZEICHNUNG, "Probe")
        self.assertEqual(
            self.ansicht.modell.data(self.ansicht.modell.index(0, SPALTE_BEZEICHNUNG)),
            "Probe",
        )
        self.assertEqual(self.tabelle.currentIndex().row(), 1)
        self.assertEqual(self.tabelle.currentIndex().column(), SPALTE_BEZEICHNUNG)

    def test_in_der_letzten_zeile_bleibt_die_marke_stehen(self):
        letzte = self.ansicht.modell.rowCount() - 1
        self._tippen(letzte, SPALTE_BEZEICHNUNG, "Ende")
        self.assertEqual(self.tabelle.currentIndex().row(), letzte)

    def _enter(self, ziel):
        for art in (self.QEvent.Type.KeyPress, self.QEvent.Type.KeyRelease):
            ANWENDUNG.sendEvent(
                ziel,
                self.QKeyEvent(art, Qt.Key.Key_Return,
                               Qt.KeyboardModifier.NoModifier),
            )

    def test_enter_geht_auch_ohne_eingabe_eine_zeile_tiefer(self):
        """Wer die Tabelle durchgeht, kommt so von Zeile zu Zeile.

        Bisher tat Enter auf der blanken Tabelle nichts: ohne Editor gab
        es keine Eingabe, die haette weiterspringen koennen.
        """
        self.tabelle.setCurrentIndex(
            self.ansicht.modell.index(0, SPALTE_BEZEICHNUNG)
        )
        self._enter(self.tabelle)
        self.assertEqual(self.tabelle.currentIndex().row(), 1)
        self.assertEqual(self.tabelle.currentIndex().column(), SPALTE_BEZEICHNUNG)
        self._enter(self.tabelle)
        self.assertEqual(self.tabelle.currentIndex().row(), 2)

    def test_enter_im_leeren_editor_geht_auch_weiter(self):
        """Nichts getippt ist auch eine Eingabe - die leere."""
        index = self.ansicht.modell.index(0, SPALTE_BEMERKUNG)
        self.tabelle.setCurrentIndex(index)
        self.tabelle.edit(index)
        self._enter(self.tabelle.focusWidget())
        self.assertEqual(self.tabelle.currentIndex().row(), 1)

    def test_in_der_letzten_zeile_bleibt_enter_ohne_eingabe_stehen(self):
        letzte = self.ansicht.modell.rowCount() - 1
        self.tabelle.setCurrentIndex(
            self.ansicht.modell.index(letzte, SPALTE_BEZEICHNUNG)
        )
        self._enter(self.tabelle)
        self.assertEqual(self.tabelle.currentIndex().row(), letzte)

    def test_entf_leert_weiterhin(self):
        """Der gemeinsame Tastenfilter darf das Alte nicht verlieren."""
        ader = self.ansicht.modell._leiste.stift(1).ader("a")
        ader.bezeichnung = "Probe"
        index = self.ansicht.modell.index(0, SPALTE_BEZEICHNUNG)
        self.tabelle.setCurrentIndex(index)
        ANWENDUNG.sendEvent(
            self.tabelle,
            self.QKeyEvent(self.QEvent.Type.KeyPress, Qt.Key.Key_Delete,
                           Qt.KeyboardModifier.NoModifier),
        )
        self.assertEqual(ader.bezeichnung, "")

    def test_nach_einer_abgelehnten_eingabe_bleibt_sie_stehen(self):
        """Eine unlesbare Rangierung ist dort zu richten, wo sie steht."""
        self._tippen(2, SPALTE_RANGIERUNG, "kein Ziel")
        self.assertEqual(self.tabelle.currentIndex().row(), 2)

    def test_eine_angenommene_rangierung_springt_weiter(self):
        self._tippen(2, SPALTE_RANGIERUNG, "2 3a")
        self.assertEqual(self.tabelle.currentIndex().row(), 3)


class TestLeistenModell(unittest.TestCase):
    def setUp(self):
        self.v = Verteiler.aus_geometrie(1, 4, 10)
        self.m = LeistenModell()
        self.m.setzen(self.v, 1)

    def _text(self, zeile, spalte):
        return self.m.data(self.m.index(zeile, spalte), Qt.ItemDataRole.DisplayRole)

    def _setzen(self, zeile, spalte, wert):
        return self.m.setData(
            self.m.index(zeile, spalte), wert, Qt.ItemDataRole.EditRole
        )

    def test_je_doppelader_zwei_zeilen(self):
        self.assertEqual(self.m.rowCount(), 20)

    def test_stiftnummer_nur_in_der_a_zeile(self):
        """Wie in den Mustertabellen steht die Nummer einmal je Stift."""
        self.assertEqual((self._text(0, SPALTE_STIFT), self._text(0, SPALTE_ADER)), ("1", "a"))
        self.assertEqual((self._text(1, SPALTE_STIFT), self._text(1, SPALTE_ADER)), ("", "b"))
        self.assertEqual(self._text(2, SPALTE_STIFT), "2")

    def test_adresse_zur_zeile(self):
        self.assertEqual(self.m.adresse(3), Aderadresse.parse("1 2b"))

    def test_farbe_und_bemerkung_landen_im_modell(self):
        self.assertTrue(self._setzen(0, SPALTE_FARBE, "rt"))
        self.assertTrue(self._setzen(1, SPALTE_BEMERKUNG, "defekt"))
        stift = self.v.leiste(1).stift(1)
        self.assertEqual(stift.a.farbe, "rt")
        self.assertEqual(stift.b.bemerkung, "defekt")

    def test_rangierung_wird_getippt_und_gespiegelt(self):
        self.assertTrue(self._setzen(0, SPALTE_RANGIERUNG, "3 2a"))
        self.assertEqual(self._text(0, SPALTE_RANGIERUNG), "3 2a")
        self.assertEqual(self.v.ziele_von(Aderadresse.parse("3 2a")), [Aderadresse.parse("1 1a")])

    def test_je_rangierung_ein_feld(self):
        """Zwei Ziele, zwei Zellen - eine Überschrift darüber."""
        self.assertTrue(self._setzen(0, SPALTE_RANGIERUNG, "3 2a"))
        self.assertTrue(self._setzen(0, SPALTE_RANGIERUNG_2, "4 5b"))
        self.assertEqual(self._text(0, SPALTE_RANGIERUNG), "3 2a")
        self.assertEqual(self._text(0, SPALTE_RANGIERUNG_2), "4 5b")
        self.assertEqual(UEBERSCHRIFTEN[SPALTE_RANGIERUNG], "Rangierung")
        self.assertEqual(UEBERSCHRIFTEN[SPALTE_RANGIERUNG_2], "")

    def test_das_zweite_feld_laesst_das_erste_stehen(self):
        self._setzen(0, SPALTE_RANGIERUNG, "3 2a")
        self._setzen(0, SPALTE_RANGIERUNG_2, "4 5b")
        self._setzen(0, SPALTE_RANGIERUNG_2, "2 1a")
        self.assertEqual(self._text(0, SPALTE_RANGIERUNG), "3 2a")
        self.assertEqual(self._text(0, SPALTE_RANGIERUNG_2), "2 1a")

    def test_geaendertes_erstes_feld_bleibt_das_erste(self):
        """Sonst sprängen die beiden Einträge beim Tippen hin und her."""
        self._setzen(0, SPALTE_RANGIERUNG, "3 2a")
        self._setzen(0, SPALTE_RANGIERUNG_2, "4 5b")
        self._setzen(0, SPALTE_RANGIERUNG, "2 1a")
        self.assertEqual(self._text(0, SPALTE_RANGIERUNG), "2 1a")
        self.assertEqual(self._text(0, SPALTE_RANGIERUNG_2), "4 5b")

    def test_ein_feld_leeren_loescht_nur_dieses(self):
        self._setzen(0, SPALTE_RANGIERUNG, "3 2a")
        self._setzen(0, SPALTE_RANGIERUNG_2, "4 5b")
        self._setzen(0, SPALTE_RANGIERUNG, "")
        self.assertEqual(self._text(0, SPALTE_RANGIERUNG), "4 5b")
        self.assertEqual(self._text(0, SPALTE_RANGIERUNG_2), "")
        self.assertEqual(
            self.v.ziele_von(Aderadresse.parse("3 2a")), []
        )

    def test_die_ueberschrift_reicht_ueber_beide_felder(self):
        """Eine Kopfzeile über den zwei Rangierfeldern, kein Strich dazwischen."""
        ansicht = LeistenAnsicht()
        kopf = ansicht.tabelle.horizontalHeader()
        self.assertIsInstance(kopf, ZusammengefassteKopfzeile)
        self.assertIn(SPALTE_RANGIERUNG, kopf._erste)
        self.assertIn(SPALTE_RANGIERUNG_2, kopf._weitere)
        self.assertNotIn(SPALTE_FARBE, kopf._weitere)

    def test_stift_reicht_ueber_nummer_und_ader(self):
        """Wie auf dem Blatt: eine Überschrift über beiden Spalten."""
        ansicht = LeistenAnsicht()
        kopf = ansicht.tabelle.horizontalHeader()
        self.assertIn(SPALTE_STIFT, kopf._erste)
        self.assertIn(SPALTE_ADER, kopf._weitere)
        self.assertEqual(UEBERSCHRIFTEN[SPALTE_STIFT], "Stift")
        self.assertEqual(UEBERSCHRIFTEN[SPALTE_ADER], "")

    def test_die_alte_schreibweise_geht_weiter(self):
        """„3 2a   4 5b“ in ein Feld getippt verteilt sich auf beide."""
        self.assertTrue(self._setzen(0, SPALTE_RANGIERUNG, "3 2a   4 5b"))
        self.assertEqual(self._text(0, SPALTE_RANGIERUNG), "3 2a")
        self.assertEqual(self._text(0, SPALTE_RANGIERUNG_2), "4 5b")

    def test_felder_folgen_der_schreibweise(self):
        """Umgestellt wird die Anzeige, getippt werden darf alles."""
        from verteilerly import schreibweisen

        self._setzen(0, SPALTE_RANGIERUNG, "3 2a")
        self.m.schreibweise_setzen(schreibweisen.MIT_STRICH)
        self.assertEqual(self._text(0, SPALTE_RANGIERUNG), "L3-2a")

        # In der neuen Schreibweise getippt landet dieselbe Ader im Modell.
        self._setzen(0, SPALTE_RANGIERUNG, "L4-5b")
        self.assertEqual(self._text(0, SPALTE_RANGIERUNG), "L4-5b")
        self.assertEqual(
            self.v.ziele_von(Aderadresse(4, 5, "b")), [Aderadresse(1, 1, "a")]
        )

        # Und die alte Form bleibt lesbar, gleich was eingestellt ist.
        self._setzen(0, SPALTE_RANGIERUNG, "2 1a")
        self.assertEqual(self._text(0, SPALTE_RANGIERUNG), "L2-1a")

    def test_was_keine_vorlage_ist_bleibt_ein_fehler(self):
        """Ein vertipptes Ziel soll auffallen, nicht zum Vermerk werden."""
        gemeldet = []
        self.m.fehler_gemeldet.connect(gemeldet.append)
        self.m.vorlagen_setzen(["direkt", "defekt", "12k"])
        self.assertFalse(self._setzen(0, SPALTE_RANGIERUNG, "zur Klemmleiste"))
        self.assertEqual(self._text(0, SPALTE_RANGIERUNG), "")
        self.assertTrue(gemeldet)
        # Die Meldung sagt, was stattdessen ginge.
        self.assertIn("direkt", gemeldet[0])

    def test_eine_vorlage_landet_als_vermerk_an_der_ader(self):
        self.m.vorlagen_setzen(["direkt", "defekt", "12k"])
        self.assertTrue(self._setzen(0, SPALTE_RANGIERUNG, "direkt"))
        self.assertEqual(self._text(0, SPALTE_RANGIERUNG), "direkt")
        self.assertEqual(self.v.ader(Aderadresse(1, 1, "a")).vermerk, "direkt")
        # Ein Vermerk ist kein Ziel - gespiegelt wird nichts.
        self.assertEqual(self.v.rangierungen, [])

    def test_gross_oder_klein_geschrieben_ist_dieselbe_vorlage(self):
        """Eingetragen wird die Schreibweise der Vorlage."""
        self.m.vorlagen_setzen(["direkt", "defekt", "12k"])
        self.assertTrue(self._setzen(0, SPALTE_RANGIERUNG, "Defekt"))
        self.assertEqual(self.v.ader(Aderadresse(1, 1, "a")).vermerk, "defekt")

    def test_ohne_vorlagen_geht_nur_das_ziel(self):
        self.m.vorlagen_setzen([])
        self.assertFalse(self._setzen(0, SPALTE_RANGIERUNG, "direkt"))

    def test_vermerk_und_ziel_nebeneinander(self):
        self.m.vorlagen_setzen(["extern"])
        self._setzen(0, SPALTE_RANGIERUNG, "extern")
        self._setzen(0, SPALTE_RANGIERUNG_2, "3 2a")
        # Der Vermerk bleibt in seinem Feld.
        self.assertEqual(self._text(0, SPALTE_RANGIERUNG), "extern")
        self.assertEqual(self._text(0, SPALTE_RANGIERUNG_2), "3 2a")
        self.assertEqual(
            self.v.ziele_von(Aderadresse(3, 2, "a")), [Aderadresse(1, 1, "a")]
        )

    def test_zwei_vermerke_in_beiden_feldern(self):
        self.m.vorlagen_setzen(["extern", "direkt"])
        self.assertTrue(self._setzen(0, SPALTE_RANGIERUNG, "extern"))
        self.assertTrue(self._setzen(0, SPALTE_RANGIERUNG_2, "direkt"))
        self.assertEqual(self._text(0, SPALTE_RANGIERUNG), "extern")
        self.assertEqual(self._text(0, SPALTE_RANGIERUNG_2), "direkt")
        ader = self.v.ader(Aderadresse(1, 1, "a"))
        self.assertEqual((ader.vermerk, ader.vermerk2), ("extern", "direkt"))
        self.assertEqual(self.v.rangierungen, [])

    def test_ein_vermerk_allein_rueckt_nach_vorn(self):
        """Wie ein einzelnes Ziel; das zweite Feld nimmt dann den zweiten."""
        self.m.vorlagen_setzen(["extern", "direkt"])
        self._setzen(0, SPALTE_RANGIERUNG_2, "direkt")
        self.assertEqual(self._text(0, SPALTE_RANGIERUNG), "direkt")
        self._setzen(0, SPALTE_RANGIERUNG_2, "extern")
        self.assertEqual(self._text(0, SPALTE_RANGIERUNG), "direkt")
        self.assertEqual(self._text(0, SPALTE_RANGIERUNG_2), "extern")

    def test_einen_von_zwei_vermerken_leeren(self):
        self.m.vorlagen_setzen(["extern", "direkt"])
        self._setzen(0, SPALTE_RANGIERUNG, "extern")
        self._setzen(0, SPALTE_RANGIERUNG_2, "direkt")
        self.assertTrue(self._setzen(0, SPALTE_RANGIERUNG, ""))
        ader = self.v.ader(Aderadresse(1, 1, "a"))
        self.assertEqual((ader.vermerk, ader.vermerk2), ("direkt", ""))

    def test_neben_zwei_vermerken_ist_kein_ziel_frei(self):
        """Ein Ziel ersetzt den Vermerk in seinem Feld."""
        self.m.vorlagen_setzen(["extern", "direkt"])
        self._setzen(0, SPALTE_RANGIERUNG, "extern")
        self._setzen(0, SPALTE_RANGIERUNG_2, "direkt")
        self.assertTrue(self._setzen(0, SPALTE_RANGIERUNG_2, "3 2a"))
        self.assertEqual(self._text(0, SPALTE_RANGIERUNG), "extern")
        self.assertEqual(self._text(0, SPALTE_RANGIERUNG_2), "3 2a")
        ader = self.v.ader(Aderadresse(1, 1, "a"))
        self.assertEqual((ader.vermerk, ader.vermerk2), ("extern", ""))

    def test_vermerk_leeren_laesst_das_ziel_stehen(self):
        self.m.vorlagen_setzen(["extern"])
        self._setzen(0, SPALTE_RANGIERUNG, "extern")
        self._setzen(0, SPALTE_RANGIERUNG_2, "3 2a")
        self._setzen(0, SPALTE_RANGIERUNG, "")
        self.assertEqual(self._text(0, SPALTE_RANGIERUNG), "3 2a")
        self.assertEqual(self.v.ader(Aderadresse(1, 1, "a")).vermerk, "")

    def test_ziel_geht_der_vorlage_vor(self):
        """Was sich als Ziel lesen lässt, bleibt ein Ziel."""
        self.m.vorlagen_setzen(["direkt"])
        self._setzen(0, SPALTE_RANGIERUNG, "3 2a")
        self.assertEqual(self.v.ader(Aderadresse(1, 1, "a")).vermerk, "")
        self.assertEqual(len(self.v.rangierungen), 1)

    def test_fehlerhafte_eingabe_meldet_und_aendert_nichts(self):
        gemeldet = []
        self.m.fehler_gemeldet.connect(gemeldet.append)
        self.assertFalse(self._setzen(0, SPALTE_RANGIERUNG, "9 1a"))
        self.assertEqual(len(gemeldet), 1)
        self.assertEqual(self._text(0, SPALTE_RANGIERUNG), "")

    def test_kabelname_ist_an_der_ersten_zeile_aenderbar(self):
        """Der Tippfehler in einer Beschriftung ist kein Grund,
        das Kabel abzunehmen."""
        kabel = self.v.kabel_anlegen("Linei 1 Tipfehler", 1, 3, 4, da_gesamt=6)
        zeile = (3 - 1) * 2                       # Stift 3, Ader a

        # Angezeigt wird der Zusatz, getippt wird die reine Beschriftung.
        self.assertEqual(self._text(zeile, SPALTE_KABEL), "Linei 1 Tipfehler (gekürzt)")
        self.assertEqual(
            self.m.data(self.m.index(zeile, SPALTE_KABEL), Qt.ItemDataRole.EditRole),
            "Linei 1 Tipfehler",
        )
        self.assertTrue(self._setzen(zeile, SPALTE_KABEL, "Linie 1 — Melderkreis"))
        self.assertEqual(kabel.beschriftung, "Linie 1 — Melderkreis")
        self.assertEqual(
            self._text(zeile, SPALTE_KABEL), "Linie 1 — Melderkreis (gekürzt)"
        )

    def test_kabel_ohne_beschriftung_laesst_sich_beschriften(self):
        """Ein Kabel ohne Text war in der Spalte nicht anzuklicken."""
        kabel = self.v.kabel_anlegen("", 1, 3, 4)
        zeile = (3 - 1) * 2

        self.assertTrue(
            self.m.flags(self.m.index(zeile, SPALTE_KABEL))
            & Qt.ItemFlag.ItemIsEditable
        )
        self.assertTrue(self._setzen(zeile, SPALTE_KABEL, "Linie 1"))
        self.assertEqual(kabel.beschriftung, "Linie 1")
        self.assertEqual(self._text(zeile, SPALTE_KABEL), "Linie 1")

    def test_kabelspalte_nur_dort_aenderbar_wo_das_kabel_anfaengt(self):
        self.v.kabel_anlegen("Leitung", 1, 3, 4)
        zeile = (3 - 1) * 2

        def aenderbar(z):
            return bool(
                self.m.flags(self.m.index(z, SPALTE_KABEL))
                & Qt.ItemFlag.ItemIsEditable
            )

        self.assertTrue(aenderbar(zeile))
        self.assertFalse(aenderbar(zeile + 1))    # b-Zeile desselben Stifts
        self.assertFalse(aenderbar(0))            # dort liegt kein Kabel

    def test_kabelname_nur_an_der_ersten_zeile_des_blocks(self):
        self.v.kabel_anlegen("Leitung zur Werkstatt", 1, 2, 3)
        self.assertEqual(self._text(0, SPALTE_KABEL), "")          # DA 1, frei
        self.assertEqual(self._text(2, SPALTE_KABEL), "Leitung zur Werkstatt")
        self.assertEqual(self._text(3, SPALTE_KABEL), "")          # b-Zeile
        self.assertEqual(self._text(4, SPALTE_KABEL), "")          # DA 3, im Block

    def test_pfeile_schalten_durch_die_leisten(self):
        """Leiste für Leiste, ohne das Aufklappmenü."""
        ansicht = LeistenAnsicht()
        ansicht.verteiler_setzen(self.v)
        gemeldet = []
        ansicht.leiste_gewechselt.connect(gemeldet.append)

        self.assertEqual(ansicht.auswahl.currentData(), 1)
        self.assertFalse(ansicht.zurueck.isEnabled())    # am Anfang
        self.assertTrue(ansicht.vor.isEnabled())

        ansicht.vor.click()
        self.assertEqual(ansicht.auswahl.currentData(), 2)
        self.assertEqual(gemeldet[-1], 2)
        self.assertTrue(ansicht.zurueck.isEnabled())

        ansicht.zurueck.click()
        self.assertEqual(ansicht.auswahl.currentData(), 1)

    def test_pfeile_enden_an_der_letzten_leiste(self):
        ansicht = LeistenAnsicht()
        ansicht.verteiler_setzen(self.v)
        for _ in range(10):
            ansicht.vor.click()
        self.assertEqual(ansicht.auswahl.currentData(), 4)   # vier Leisten
        self.assertFalse(ansicht.vor.isEnabled())
        self.assertTrue(ansicht.zurueck.isEnabled())

    def test_die_leistenwahl_waechst_mit_dem_laengsten_eintrag(self):
        """Erst leer gezeigt, dann zweistellige Leisten: nichts abgeschnitten.

        Die Vorgabe von Qt misst nur beim ersten Zeigen - im Programm ist
        da noch kein Verteiler geladen, und "Leiste 12  (100 DA)" stand
        abgeschnitten im Feld.
        """
        ansicht = LeistenAnsicht()
        bauteil_zurueckgeben(self, ansicht)
        ansicht.show()
        ANWENDUNG.processEvents()
        ansicht.verteiler_setzen(Verteiler.aus_buchten([(12, 100)], "HVt", "1"))
        ANWENDUNG.processEvents()
        wahl = ansicht.auswahl
        laengster = max(
            wahl.fontMetrics().horizontalAdvance(wahl.itemText(i))
            for i in range(wahl.count())
        )
        self.assertIn("12", wahl.itemText(wahl.count() - 1))
        self.assertGreater(wahl.width(), laengster)

    def test_ohne_verteiler_sind_die_pfeile_aus(self):
        ansicht = LeistenAnsicht()
        ansicht.verteiler_setzen(None)
        self.assertFalse(ansicht.zurueck.isEnabled())
        self.assertFalse(ansicht.vor.isEnabled())

    def test_leere_leiste_hat_keine_zeilen(self):
        self.m.setzen(None, None)
        self.assertEqual(self.m.rowCount(), 0)


@unittest.skipIf(ANWENDUNG is None, "PySide6 ist nicht vorhanden")
class TestThema(unittest.TestCase):
    """Der dunkle Satz ist eine vollwertige Alternative."""

    def test_ankreuzfelder_haben_eine_eigene_regel(self):
        """Ohne sie zeichnet Fusion sie dunkel auf dunkel."""
        from verteilerly.gui.thema import DUNKEL, HELL, stilblatt

        for farben in (HELL, DUNKEL):
            with self.subTest(satz=farben.name):
                blatt = stilblatt(farben)
                self.assertIn("QCheckBox::indicator", blatt)
                # Angekreuzt ist gefüllt, offen trägt es die Feldfarbe.
                self.assertIn(f"background: {farben.akzent}", blatt)
                self.assertIn(f"background: {farben.flaeche}", blatt)

    def test_die_pfeile_der_dateidialoge_sind_zu_sehen(self):
        """Qts eigene Bilder sind dunkel - wir malen sie selbst."""
        from PySide6.QtGui import QColor
        from PySide6.QtWidgets import QStyle
        from verteilerly.gui import thema

        vorher_blatt = ANWENDUNG.styleSheet()
        vorher_palette = ANWENDUNG.palette()
        self.addCleanup(ANWENDUNG.setPalette, vorher_palette)
        self.addCleanup(ANWENDUNG.setStyleSheet, vorher_blatt)

        for satz in ("dunkel", "hell"):
            with self.subTest(satz=satz):
                farben = thema.SAETZE[satz]
                thema.anwenden(ANWENDUNG, farben)
                for bild in (
                    QStyle.StandardPixmap.SP_FileDialogBack,
                    QStyle.StandardPixmap.SP_FileDialogToParent,
                    QStyle.StandardPixmap.SP_ArrowForward,
                ):
                    symbol = ANWENDUNG.style().standardIcon(bild)
                    self.assertFalse(symbol.isNull())
                    abbild = symbol.pixmap(16, 16).toImage()
                    farbig = [
                        QColor(abbild.pixel(x, y))
                        for x in range(abbild.width())
                        for y in range(abbild.height())
                        if QColor(abbild.pixelColor(x, y)).alpha() > 200
                    ]
                    self.assertTrue(farbig, "der Pfeil ist leer")
                    soll = QColor(farben.schrift)
                    # Gemalt wird in der Schriftfarbe - hell im dunklen Satz.
                    self.assertLess(
                        abs(farbig[0].lightness() - soll.lightness()), 40,
                        f"{farbig[0].name()} statt {soll.name()}",
                    )

    def test_andere_standardbilder_bleiben_wie_sie_sind(self):
        """Nur die Pfeile werden ersetzt, nicht Qts ganzer Bildersatz."""
        from PySide6.QtWidgets import QStyle
        from verteilerly.gui import thema

        vorher_palette = ANWENDUNG.palette()
        self.addCleanup(ANWENDUNG.setPalette, vorher_palette)
        thema.anwenden(ANWENDUNG, thema.DUNKEL)
        symbol = ANWENDUNG.style().standardIcon(
            QStyle.StandardPixmap.SP_DirIcon
        )
        self.assertFalse(symbol.isNull())

    def test_auswahlknoepfe_auch(self):
        """Die Kugel muss zu sehen sein, sonst rät man, was gewählt ist."""
        from verteilerly.gui.thema import DUNKEL, HELL, stilblatt

        for farben in (HELL, DUNKEL):
            with self.subTest(satz=farben.name):
                blatt = stilblatt(farben)
                self.assertIn("QRadioButton::indicator", blatt)
                gewaehlt = blatt.split("QRadioButton::indicator:checked")[1]
                gewaehlt = gewaehlt.split("}")[0]
                # Ring und Kugel tragen die Akzentfarbe, nicht die Linie.
                self.assertIn(farben.akzent, gewaehlt)
                self.assertIn("qradialgradient", gewaehlt)

    def test_die_kugel_hebt_sich_vom_feld_ab(self):
        """Gezeichnet, nicht behauptet: die Bildpunkte werden verglichen."""
        from PySide6.QtGui import QColor
        from PySide6.QtWidgets import QRadioButton
        from verteilerly.gui import thema

        # Das Erscheinungsbild gilt der ganzen Anwendung - hinterher
        # gehört es zurückgelegt, sonst färbt es die übrigen Prüfungen.
        vorher_blatt = ANWENDUNG.styleSheet()
        vorher_palette = ANWENDUNG.palette()
        self.addCleanup(ANWENDUNG.setPalette, vorher_palette)
        self.addCleanup(ANWENDUNG.setStyleSheet, vorher_blatt)

        for satz in ("hell", "dunkel"):
            with self.subTest(satz=satz):
                farben = thema.SAETZE[satz]
                thema.anwenden(ANWENDUNG, farben)
                knopf = QRadioButton("Aus Vorlage")
                knopf.setChecked(True)
                knopf.resize(160, 24)
                knopf.show()
                ANWENDUNG.processEvents()
                bild = knopf.grab().toImage()
                mitte = QColor(bild.pixel(8, bild.height() // 2))
                grund = QColor(farben.flaeche)
                abstand = (
                    abs(mitte.red() - grund.red())
                    + abs(mitte.green() - grund.green())
                    + abs(mitte.blue() - grund.blue())
                )
                knopf.close()
                self.assertGreater(abstand, 60, f"{mitte.name()} auf {grund.name()}")


@unittest.skipIf(ANWENDUNG is None, "PySide6 ist nicht vorhanden")
class TestUebersicht(unittest.TestCase):
    """Im Bearbeitungsmodus bleibt jede Leiste unterteilt."""

    def test_auch_leere_leisten_bleiben_unterteilt(self):
        from PySide6.QtGui import QImage

        from verteilerly.gui.uebersicht import ZELLE_B, Uebersicht

        v = Verteiler.aus_geometrie(1, 2, 10)
        v.kabel_anlegen("Leitung", 1, 1, 4)
        ansicht = Uebersicht()
        ansicht.verteiler_setzen(v)
        ansicht.resize(520, 200)
        bild = QImage(ansicht.size(), QImage.Format.Format_RGB32)
        ansicht.render(bild)

        # Waagerecht durch die zweite Leiste - dort liegt kein Kabel.
        kasten = ansicht._kaesten[2]
        y = kasten.center().y()
        grund = bild.pixel(kasten.left() + ZELLE_B // 2, y)
        striche = sum(
            1
            for x in range(kasten.left() + 1, kasten.right())
            if bild.pixel(x, y) != grund
        )
        # Neun Trennstriche zwischen zehn Doppeladern, dazu die Ränder.
        self.assertGreaterEqual(striche, 9)


@unittest.skipIf(ANWENDUNG is None, "PySide6 ist nicht vorhanden")
class TestKabelnamenInDerUebersicht(unittest.TestCase):
    """Auch ein Kabel über eine Doppelader soll lesbar beschriftet sein."""

    def setUp(self):
        from verteilerly.gui.uebersicht import Uebersicht

        self.uebersicht = Uebersicht()
        bauteil_zurueckgeben(self, self.uebersicht)
        self.uebersicht.verteiler_setzen(
            Verteiler.aus_geometrie(1, 2, 10, name="Probe")
        )

    def _platz(self, da_anzahl):
        from PySide6.QtCore import QRect

        from verteilerly.gui.uebersicht import ZELLE_B, ZELLE_H

        return QRect(0, 0, da_anzahl * ZELLE_B - 7, ZELLE_H - 4)

    def test_in_eine_zelle_passen_zwei_zeilen(self):
        from PySide6.QtGui import QFontMetrics

        from verteilerly.gui.uebersicht import ZELLE_H

        zeile = QFontMetrics(self.uebersicht.font()).lineSpacing()
        self.assertGreaterEqual(ZELLE_H - 4, 2 * zeile)

    def test_ein_kurzer_name_bricht_um_statt_abzubrechen(self):
        from PySide6.QtCore import Qt

        text, flaggen = self.uebersicht.namenslage("Halle Ost", self._platz(1))
        self.assertEqual(text, "Halle Ost", "der Name wurde gekürzt")
        self.assertTrue(flaggen & Qt.TextFlag.TextWordWrap)

    def test_was_auch_umgebrochen_nicht_passt_wird_abgeschnitten(self):
        from PySide6.QtCore import Qt

        lang = "Leitung zur Halle Ost über den Hof und weiter"
        text, flaggen = self.uebersicht.namenslage(lang, self._platz(1))
        self.assertNotEqual(text, lang)
        self.assertFalse(flaggen & Qt.TextFlag.TextWordWrap)

    def test_ein_breiter_block_bleibt_einzeilig(self):
        text, _flaggen = self.uebersicht.namenslage("Tor 3", self._platz(4))
        self.assertEqual(text, "Tor 3")

    def test_gezeichnet_wird_ohne_ausnahme(self):
        from PySide6.QtGui import QImage

        self.uebersicht.verteiler.kabel_anlegen("Halle Ost", 1, 1, 1)
        self.uebersicht.resize(self.uebersicht.sizeHint())
        bild = QImage(self.uebersicht.size(), QImage.Format.Format_ARGB32)
        self.uebersicht.render(bild)


class TestTeilnummerInDerUebersicht(unittest.TestCase):
    """Liegt eine Leitung in Stücken, nennt die Übersicht ihre Nummer."""

    def setUp(self):
        from verteilerly.gui.uebersicht import Uebersicht

        self.uebersicht = Uebersicht()
        bauteil_zurueckgeben(self, self.uebersicht)
        self.verteiler = Verteiler.aus_geometrie(1, 2, 10, name="Probe")
        self.geteilt = self.verteiler.kabel_anlegen_mehrteilig(
            "Überlauf",
            [Kabelabschnitt(1, 9, 2), Kabelabschnitt(2, 1, 3)],
            da_gesamt=6,
        )
        self.verteiler.kabel_anlegen("K2", 1, 1, 2)
        self.uebersicht.verteiler_setzen(self.verteiler)

    def test_der_hinweis_nennt_das_stueck_unter_dem_zeiger(self):
        self.assertIn("Überlauf (1)", self.uebersicht._hinweistext((1, 9)))
        self.assertIn("Überlauf (2)", self.uebersicht._hinweistext((2, 2)))

    def test_eine_leitung_in_einem_stueck_bleibt_ohne_nummer(self):
        hinweis = self.uebersicht._hinweistext((1, 1))
        self.assertIn("K2", hinweis)
        self.assertNotIn("(1)", hinweis)

    def test_gezeichnet_wird_mit_nummer_ohne_ausnahme(self):
        from PySide6.QtGui import QImage

        self.uebersicht.resize(self.uebersicht.sizeHint())
        bild = QImage(self.uebersicht.size(), QImage.Format.Format_ARGB32)
        self.uebersicht.render(bild)


class TestBelegungWaechst(unittest.TestCase):
    """Erst umbrechen, dann groessere Felder - und abschaltbar."""

    def setUp(self):
        from verteilerly.gui.uebersicht import Uebersicht

        self.uebersicht = Uebersicht()
        bauteil_zurueckgeben(self, self.uebersicht)

    def _mit(self, name, da=2, start=3):
        verteiler = Verteiler.aus_geometrie(1, 2, 10)
        verteiler.kabel_anlegen(name, 1, start, da)
        self.uebersicht.verteiler_setzen(verteiler)
        return self.uebersicht

    def test_ein_kurzer_name_laesst_alles_wie_es_war(self):
        from verteilerly.gui.uebersicht import ZELLE_B, ZELLE_H

        ansicht = self._mit("K1")
        self.assertEqual(ansicht.wachstum, 1.0)
        self.assertEqual((ansicht.zelle_b, ansicht.zelle_h), (ZELLE_B, ZELLE_H))

    def test_ein_langer_name_laesst_die_zellen_wachsen(self):
        from verteilerly.gui.uebersicht import ZELLE_B

        ansicht = self._mit("Haus 7 Erdgeschoss Technikraum")
        self.assertGreater(ansicht.wachstum, 1.0)
        self.assertGreater(ansicht.zelle_b, ZELLE_B)
        # Gewachsen wird nur so weit, bis es passt.
        self.assertTrue(
            ansicht.name_passt("Haus 7 Erdgeschoss Technikraum", 2, ansicht.wachstum)
        )

    def test_gewachsen_wird_nicht_ohne_ende(self):
        from verteilerly.gui.uebersicht import WACHSTUM_HOECHSTENS

        ansicht = self._mit("Hauptverteilerzuleitung Technikgeschoss Nordseite", 1)
        self.assertLessEqual(ansicht.wachstum, WACHSTUM_HOECHSTENS)

    def test_wem_wachsen_nicht_hilft_der_laesst_alles_stehen(self):
        """Ein Name, der auch beim Deckel nicht passt, zieht nicht auf ihn.

        So wuchs die Uebersicht ploetzlich auf das Zweieinhalbfache, wenn
        ein langes Wort auf einer Doppelader landete - etwa das kurze
        Reststueck einer auf mehrere Leisten verteilten Leitung.
        """
        from verteilerly.gui.uebersicht import WACHSTUM_HOECHSTENS

        # Ziffern und Grossbuchstaben: keine Silbe, an der getrennt wuerde.
        lang = "BMZ-ANSCHLUSS-0815-4711-0042"
        ansicht = self._mit(lang, 1)
        self.assertFalse(ansicht.name_passt(lang, 1, WACHSTUM_HOECHSTENS))
        self.assertEqual(ansicht.wachstum, 1.0)

    def test_ein_langes_wort_bricht_an_seinen_silben_um(self):
        """Statt die Zellen wachsen zu lassen, wird getrennt."""
        from PySide6.QtCore import QRect
        from verteilerly.silbentrennung import WEICH

        ansicht = self._mit("Brandmeldezentrale", 2)
        self.assertEqual(ansicht.wachstum, 1.0)
        block = QRect(0, 0, 2 * ansicht.zelle_b, ansicht.zelle_h)
        text, _flaggen = ansicht.namenslage(
            "Brandmeldezentrale", block.adjusted(4, 2, -3, -2)
        )
        self.assertIn(WEICH, text)
        self.assertEqual(text.replace(WEICH, ""), "Brandmeldezentrale")

    def test_ein_wort_ohne_trennstelle_laeuft_nicht_ueber_den_rand(self):
        """Breiter als der Block heisst gekuerzt, nicht hinausgeschrieben."""
        from PySide6.QtCore import QRect

        ansicht = self._mit("K1")
        platz = QRect(0, 0, 30, 60)
        text, _flaggen = ansicht.namenslage("XXXXXXXXXXXXXXXXXXXX", platz)
        self.assertTrue(text.endswith("…"))

    def test_neben_einem_hoffnungslosen_zaehlen_die_uebrigen(self):
        verteiler = Verteiler.aus_geometrie(1, 2, 10)
        verteiler.kabel_anlegen("BMZ-ANSCHLUSS-0815-4711-0042", 1, 1, 1)
        verteiler.kabel_anlegen("Haus 7 Erdgeschoss Technikraum", 1, 3, 2)
        self.uebersicht.verteiler_setzen(verteiler)
        allein = self._mit("Haus 7 Erdgeschoss Technikraum").wachstum
        self.uebersicht.verteiler_setzen(verteiler)
        self.assertGreater(self.uebersicht.wachstum, 1.0)
        self.assertEqual(self.uebersicht.wachstum, allein)

    def test_zwei_zeilen_sind_genug_drei_nicht(self):
        """Der Massstab ist der eine Umbruch, nicht blosses Hineinpassen."""
        ansicht = self._mit("Haus 7 Erdgeschoss Technikraum")
        lang = "Haus 7 Erdgeschoss Technikraum"
        self.assertFalse(ansicht.name_passt(lang, 2, 1.0))
        self.assertTrue(ansicht.name_passt(lang, 2, ansicht.wachstum))

    def test_abgeschaltet_bleibt_das_raster(self):
        from verteilerly.gui.uebersicht import ZELLE_B

        ansicht = self._mit("Haus 7 Erdgeschoss Technikraum")
        ansicht.wachsen_setzen(False)
        self.assertEqual(ansicht.wachstum, 1.0)
        self.assertEqual(ansicht.zelle_b, ZELLE_B)
        # Und wieder an: es waechst erneut.
        ansicht.wachsen_setzen(True)
        self.assertGreater(ansicht.zelle_b, ZELLE_B)

    def test_ein_kabel_ohne_namen_laesst_nichts_wachsen(self):
        ansicht = self._mit("")
        self.assertEqual(ansicht.wachstum, 1.0)

    def test_der_zoom_kommt_obendrauf(self):
        from verteilerly.gui.uebersicht import ZELLE_B

        ansicht = self._mit("Haus 7 Erdgeschoss Technikraum")
        ohne_zoom = ansicht.zelle_b
        ansicht.zoom_setzen(2.0)
        # Die Schrift waechst mit, das Wachstum wird neu gesucht - die
        # Zelle ist aber in jedem Fall deutlich groesser als die Vorgabe.
        self.assertGreater(ansicht.zelle_b, ohne_zoom)
        self.assertGreater(ansicht.zelle_b, 2 * ZELLE_B * 0.9)


class TestUpdatepruefung(unittest.TestCase):
    """Einmal am Tag nachsehen - und abschaltbar."""

    def setUp(self):
        from verteilerly.gui.hauptfenster import Hauptfenster

        from . import einstellung_bewahren

        self.fenster = Hauptfenster()
        bauteil_zurueckgeben(self, self.fenster)
        for schluessel in ("update_pruefen", "update_geprueft"):
            einstellung_bewahren(self, self.fenster.einstellungen, schluessel)

    def test_der_schalter_steht_an(self):
        self.assertTrue(self.fenster.aktion_updates.isChecked())

    def test_abgeschaltet_wird_gemerkt_und_nichts_gefragt(self):
        from verteilerly import aktualisierung

        f = self.fenster
        f.aktion_updates.setChecked(False)
        f.updates_pruefen(False)
        self.assertFalse(
            f.einstellungen.value("update_pruefen", True, type=bool)
        )
        with mock.patch.object(aktualisierung, "neuere_fassung") as gefragt:
            f._update_anstossen()
            gefragt.assert_not_called()

    def test_die_testreihe_fragt_auch_eingeschaltet_nicht(self):
        """VERTEILERLY_OHNE_UPDATEPRUEFUNG steht in tests/__init__."""
        from verteilerly import aktualisierung

        f = self.fenster
        f.aktion_updates.setChecked(True)
        with mock.patch.object(aktualisierung, "neuere_fassung") as gefragt:
            f._update_anstossen()
            gefragt.assert_not_called()

    def test_zweimal_am_tag_wird_nicht_gefragt(self):
        """Das Datum wird vor der Anfrage gemerkt - auch ohne Netz."""
        import datetime

        from verteilerly import aktualisierung

        f = self.fenster
        f.aktion_updates.setChecked(True)
        heute = datetime.date.today().isoformat()
        f.einstellungen.setValue("update_geprueft", "")
        with mock.patch.object(aktualisierung, "erlaubt", return_value=True), \
                mock.patch.object(aktualisierung, "neuere_fassung",
                                  return_value=None) as gefragt, \
                mock.patch("threading.Thread") as faden:
            faden.side_effect = lambda target, daemon: mock.Mock(
                start=lambda: target()
            )
            f._update_anstossen()
            self.assertEqual(gefragt.call_count, 1)
            self.assertEqual(f.einstellungen.value("update_geprueft"), heute)
            f._update_anstossen()           # gleich noch einmal
            self.assertEqual(gefragt.call_count, 1)

    def test_von_hand_sagt_auch_wenn_alles_aktuell_ist(self):
        """Die taegliche Nachfrage schweigt dann - der Knopf nicht."""
        from verteilerly import aktualisierung

        f = self.fenster
        gezeigt = []
        with mock.patch.object(aktualisierung, "erlaubt", return_value=True), \
                mock.patch.object(QMessageBox, "information",
                                  lambda *a, **k: gezeigt.append(a[2])), \
                mock.patch("threading.Thread") as faden:
            faden.side_effect = lambda target, daemon: mock.Mock(
                start=lambda: target()
            )
            with mock.patch.object(aktualisierung, "stand",
                                   return_value=(aktualisierung.AKTUELL,
                                                 {"fassung": "1", "seite": "x"})):
                f.update_jetzt_suchen()
        self.assertEqual(len(gezeigt), 1)
        self.assertIn("neueste", gezeigt[0])

    def test_von_hand_zeigt_den_fund_mit_adresse(self):
        from verteilerly import aktualisierung

        f = self.fenster
        gezeigt = []
        with mock.patch.object(aktualisierung, "erlaubt", return_value=True), \
                mock.patch.object(QMessageBox, "information",
                                  lambda *a, **k: gezeigt.append(a[2])), \
                mock.patch("threading.Thread") as faden:
            faden.side_effect = lambda target, daemon: mock.Mock(
                start=lambda: target()
            )
            with mock.patch.object(
                aktualisierung, "stand",
                return_value=(aktualisierung.NEUER,
                              {"fassung": "2099.01.01",
                               "seite": "https://example.invalid/r"}),
            ):
                f.update_jetzt_suchen()
        self.assertIn("2099.01.01", gezeigt[0])
        self.assertIn("example.invalid", gezeigt[0])

    def test_von_hand_sagt_auch_wenn_nichts_zu_erreichen_war(self):
        from verteilerly import aktualisierung

        f = self.fenster
        gezeigt = []
        with mock.patch.object(aktualisierung, "erlaubt", return_value=True), \
                mock.patch.object(QMessageBox, "information",
                                  lambda *a, **k: gezeigt.append(a[2])), \
                mock.patch("threading.Thread") as faden:
            faden.side_effect = lambda target, daemon: mock.Mock(
                start=lambda: target()
            )
            with mock.patch.object(
                aktualisierung, "stand",
                return_value=(aktualisierung.UNERREICHBAR, None),
            ):
                f.update_jetzt_suchen()
        self.assertIn("nicht zu erreichen", gezeigt[0])
        # Der Eintrag ist danach wieder zu haben.
        self.assertTrue(f.aktion_update_jetzt.isEnabled())

    def test_abgeschaltet_sagt_der_knopf_das_auch(self):
        f = self.fenster
        gezeigt = []
        with mock.patch.object(QMessageBox, "information",
                               lambda *a, **k: gezeigt.append(a[2])):
            f.update_jetzt_suchen()     # Testreihe: Nachfrage gesperrt
        self.assertIn("abgeschaltet", gezeigt[0])

    def test_ein_fund_steht_in_der_statuszeile(self):
        self.fenster._update_melden(
            {"fassung": "2099.01.01", "seite": "https://example.invalid/r"}
        )
        meldung = self.fenster.statusBar().currentMessage()
        self.assertIn("2099.01.01", meldung)
        self.assertIn("example.invalid", meldung)


class TestBelegungWaechstSofort(unittest.TestCase):
    """Ein neuer Name wirkt gleich - ohne den Verteiler neu zu laden."""

    def setUp(self):
        from verteilerly.gui.hauptfenster import Hauptfenster
        from verteilerly.gui import hauptfenster

        verwerfen = mock.patch.object(
            hauptfenster, "frage",
            lambda *a, **k: QMessageBox.StandardButton.Discard,
        )
        verwerfen.start()
        self.addCleanup(verwerfen.stop)
        self.fenster = Hauptfenster()
        bauteil_zurueckgeben(self, self.fenster)
        self.verteiler = Verteiler.aus_geometrie(1, 2, 10, name="Probe")
        self.verteiler.kabel_anlegen("K1", 1, 3, 2)
        self.fenster._projekt_setzen(Projekt(verteiler=self.verteiler), None)

    def _umbenennen(self, name):
        from verteilerly.gui.leistenansicht import SPALTE_KABEL

        tabelle = self.fenster.leistenansicht.modell
        zeile = next(
            z for z in range(tabelle.rowCount())
            if tabelle.adresse(z) == Aderadresse(1, 3, "a")
        )
        self.assertTrue(tabelle.setData(tabelle.index(zeile, SPALTE_KABEL), name))

    def test_der_getippte_name_laesst_die_belegung_sofort_wachsen(self):
        uebersicht = self.fenster.uebersicht
        vorher = uebersicht.zelle_b
        self.assertEqual(uebersicht.wachstum, 1.0)

        self._umbenennen("Haus 7 Erdgeschoss Technikraum")
        self.assertGreater(uebersicht.wachstum, 1.0)
        self.assertGreater(uebersicht.zelle_b, vorher)

    def test_ein_wieder_kurzer_name_laesst_sie_schrumpfen(self):
        uebersicht = self.fenster.uebersicht
        self._umbenennen("Haus 7 Erdgeschoss Technikraum")
        self._umbenennen("K1")
        self.assertEqual(uebersicht.wachstum, 1.0)

    def test_ein_neu_aufgelegtes_kabel_wirkt_ebenso(self):
        uebersicht = self.fenster.uebersicht
        self.verteiler.kabel_anlegen("Hauptverteilerzuleitung Nord", 2, 1, 2)
        self.fenster._belegung_geaendert()
        self.assertGreater(uebersicht.wachstum, 1.0)

    def test_gesucht_wird_nur_wenn_sich_die_namen_aendern(self):
        """Beim Tippen laeuft das Vermessen nach jedem Zeichen durch."""
        uebersicht = self.fenster.uebersicht
        with mock.patch.object(
            uebersicht, "wachstum_suchen", wraps=uebersicht.wachstum_suchen
        ) as gesucht:
            self.fenster._belegung_geaendert()
            self.fenster._belegung_geaendert()
            self.assertEqual(gesucht.call_count, 0)
            self._umbenennen("Haus 7 Erdgeschoss Technikraum")
            self.assertEqual(gesucht.call_count, 1)


class TestKabelZiehen(unittest.TestCase):
    """Ein Kabel in der Übersicht woandershin ziehen."""

    def setUp(self):
        from verteilerly.gui.uebersicht import Uebersicht

        self.verteiler = Verteiler.aus_geometrie(1, 3, 10, name="Probe")
        self.kabel = self.verteiler.kabel_anlegen("Leitung", 1, 2, 4)
        self.uebersicht = Uebersicht()
        bauteil_zurueckgeben(self, self.uebersicht)
        self.uebersicht.verteiler_setzen(self.verteiler)
        self.uebersicht.resize(self.uebersicht.sizeHint())

    class _Fracht:
        """Eine Fallenlassen-Meldung, wie Qt sie schickt - nur das Nötige."""

        def __init__(self, punkt, versatz, aktion=None):
            from PySide6.QtCore import QMimeData, QPointF, Qt
            from verteilerly.gui.uebersicht import KABELFRACHT

            self._punkt = QPointF(*punkt)
            self._fracht = QMimeData()
            self._fracht.setData(KABELFRACHT, str(versatz).encode("ascii"))
            self._aktion = aktion or Qt.DropAction.MoveAction
            self.angenommen = False

        def position(self):
            return self._punkt

        def mimeData(self):
            return self._fracht

        def proposedAction(self):
            return self._aktion

        def acceptProposedAction(self):
            self.angenommen = True

        def ignore(self):
            self.angenommen = False

    def _punkt(self, leiste, da):
        """Die Mitte dieser Zelle."""
        kasten = self.uebersicht._zellrechteck(leiste, da)
        return kasten.center().x(), kasten.center().y()

    def test_angefasst_wird_die_doppelader_unter_dem_zeiger(self):
        self.assertEqual(
            self.uebersicht._versatz_im_kabel(self.kabel, (1, 4)), 2
        )
        self.assertEqual(
            self.uebersicht._versatz_im_kabel(self.kabel, (1, 2)), 0
        )

    def test_das_kabel_landet_so_wie_es_angefasst_wurde(self):
        """Wer die dritte DA greift, legt sie unter den Zeiger."""
        self.uebersicht._gezogen = self.kabel
        ziel = self.uebersicht._zielstelle(self._Fracht(self._punkt(2, 7), 2))
        self.assertEqual(ziel, (2, 5, True, True))

    def test_wo_es_nicht_passt_wird_nichts_angenommen(self):
        self.verteiler.kabel_anlegen("Nachbar", 2, 5, 2)
        self.uebersicht._gezogen = self.kabel
        meldung = self._Fracht(self._punkt(2, 5), 0)
        self.uebersicht.dragMoveEvent(meldung)
        self.assertFalse(meldung.angenommen)
        self.assertEqual(self.uebersicht._ziel, (2, 5, False, False))

        meldung = self._Fracht(self._punkt(3, 1), 0)
        self.uebersicht.dragMoveEvent(meldung)
        self.assertTrue(meldung.angenommen)

    def test_am_leistenende_darf_es_trotzdem_fallen(self):
        """Passt es nicht ganz, fragt das Fenster nach dem Rest."""
        self.uebersicht._gezogen = self.kabel
        meldung = self._Fracht(self._punkt(3, 9), 0)
        self.uebersicht.dragMoveEvent(meldung)
        self.assertTrue(meldung.angenommen)
        self.assertEqual(self.uebersicht._ziel, (3, 9, False, True))

    def test_das_fallenlassen_meldet_verschieben_oder_kopieren(self):
        from PySide6.QtCore import Qt

        self.uebersicht._gezogen = self.kabel
        gemeldet = []
        self.uebersicht.kabel_umgelegt.connect(
            lambda *args: gemeldet.append(args)
        )
        self.uebersicht.dropEvent(self._Fracht(self._punkt(3, 3), 1))
        self.uebersicht._gezogen = self.kabel
        self.uebersicht.dropEvent(
            self._Fracht(self._punkt(3, 3), 1, Qt.DropAction.CopyAction)
        )
        self.assertEqual(
            [(x[1], x[2], x[3]) for x in gemeldet],
            [(3, 2, False), (3, 2, True)],
        )
        self.assertIs(gemeldet[0][0], self.kabel)

    def test_ohne_kabel_am_zeiger_geschieht_nichts(self):
        """Fremde Fracht - ein Bild, eine Datei - löst hier nichts aus."""
        gemeldet = []
        self.uebersicht.kabel_umgelegt.connect(lambda *a: gemeldet.append(a))
        self.uebersicht.dropEvent(self._Fracht(self._punkt(3, 3), 0))
        self.assertEqual(gemeldet, [])


class TestRestleitungenAuflegen(unittest.TestCase):
    """Die Reste gekürzter Leitungen auflegen.

    Zwei Wege: der Sammeldialog unter *Bearbeiten* und das Untermenü
    im Rechtsklick, das an genau der angeklickten Stelle auflegt.
    """

    def setUp(self):
        from verteilerly.gui import hauptfenster
        from verteilerly.gui.hauptfenster import Hauptfenster

        verteiler = Verteiler.aus_geometrie(1, 2, 10, name="Probe")
        # 4 von 6 DA - dahinter ist frei, also eine Fortsetzung.
        self.kabel = verteiler.kabel_anlegen(
            "K12", 1, 1, 4, da_gesamt=6, kabeltyp="jystyv"
        )
        self.fenster = Hauptfenster()
        verwerfen = mock.patch.object(
            hauptfenster, "frage",
            return_value=QMessageBox.StandardButton.Discard,
        )
        verwerfen.start()
        self.addCleanup(verwerfen.stop)
        bauteil_zurueckgeben(self, self.fenster)
        self.fenster._projekt_setzen(Projekt(verteiler=verteiler), None)
        self.verteiler = verteiler

    def _auflegen(self, antwort=RestleitungenDialog.DialogCode.Accepted):
        """Loest die Handlung aus und faengt den Dialog ab.

        Ein ``exec()``, das niemand beantwortet, haengt die Testreihe
        auf - der Dialog wird darum nie gezeigt, nur gebaut.
        """
        gezeigt = []

        def statt_exec(dialog):
            gezeigt.append(dialog)
            return antwort

        with mock.patch.object(RestleitungenDialog, "exec", statt_exec):
            self.fenster.aktion_restleitungen.trigger()
        return gezeigt[0] if gezeigt else None

    # -- Der Eintrag unter Bearbeiten -------------------------------------

    def test_der_eintrag_ist_da_wenn_eine_leitung_gekuerzt_ist(self):
        self.fenster.aktionen_auffrischen()
        self.assertTrue(self.fenster.aktion_restleitungen.isEnabled())

    def test_ohne_gekuerzte_leitung_ist_der_eintrag_aus(self):
        self.verteiler.kabel_auflegen_aendern(self.kabel, 6)
        self.fenster.aktionen_auffrischen()
        self.assertEqual(self.fenster.uebersicht.gekuerzte_leitungen, 0)
        self.assertFalse(self.fenster.aktion_restleitungen.isEnabled())

    def test_schreibgeschuetzt_ist_der_eintrag_aus(self):
        self.fenster.schreibschutz_setzen(True)
        self.assertFalse(self.fenster.aktion_restleitungen.isEnabled())

    def test_schreibgeschuetzt_wird_auch_nichts_aufgelegt(self):
        """Die Flagge allein waere zu umgehen - gesperrt wird die Handlung."""
        self.fenster.schreibschutz_setzen(True)
        self.assertIsNone(self._auflegen())
        self.assertTrue(self.kabel.gekuerzt)

    # -- Der Dialog -------------------------------------------------------

    def test_der_dialog_zeigt_je_gekuerzte_leitung_eine_zeile(self):
        dialog = self._auflegen()
        self.assertEqual(dialog.liste.rowCount(), 1)
        self.assertEqual(dialog.liste.item(0, 0).text(), "K12")
        self.assertIn("4", dialog.liste.item(0, 1).text())
        self.assertIn("6", dialog.liste.item(0, 1).text())

    def test_der_dialog_nennt_die_fortsetzung_als_solche(self):
        dialog = self._auflegen()
        self.assertIn("Fortsetzung", dialog.liste.item(0, 4).text())

    def test_der_dialog_schlaegt_den_gefundenen_platz_vor(self):
        """Der Vorschlag steht in den Feldern - aendern darf man ihn."""
        dialog = self._auflegen()
        wahl, start, _menge, _zustand = dialog._zeilen[0]
        self.assertEqual((wahl.currentData(), start.value()), (1, 5))

    def test_der_dialog_sagt_wenn_kein_platz_mehr_ist(self):
        # Alles ausser der Leitung selbst belegen.
        self.verteiler.kabel_anlegen("Nachbar", 1, 5, 6)
        self.verteiler.kabel_anlegen("Nachbar 2", 2, 1, 10)
        dialog = self._auflegen()
        # Ohne Platz faengt die Zeile ohne Haken an.
        self.assertEqual(
            dialog.liste.item(0, 0).checkState(), Qt.CheckState.Unchecked
        )
        self.assertEqual(dialog.liste.item(0, 4).text(), "bleibt gekürzt")
        self.assertFalse(dialog.auflegen_knopf.isEnabled())

    # -- Die Stelle ist Wahl, nicht Vorschrift ----------------------------

    def test_eine_von_hand_gewaehlte_stelle_gilt(self):
        dialog = self._auflegen()
        wahl, start, _menge, _zustand = dialog._zeilen[0]
        wahl.setCurrentIndex(wahl.findData(2))
        start.setValue(7)
        self.assertEqual(
            [(p.leiste, p.start_da) for p in dialog.plan()], [(2, 7)]
        )

    def test_eine_belegte_stelle_wird_gemeldet_und_nicht_gelegt(self):
        self.verteiler.kabel_anlegen("Sperre", 2, 1, 4)
        dialog = self._auflegen()
        wahl, start, _menge, zustand = dialog._zeilen[0]
        wahl.setCurrentIndex(wahl.findData(2))
        start.setValue(3)
        self.assertEqual(zustand.text(), "belegt")
        self.assertFalse(dialog.auflegen_knopf.isEnabled())
        self.assertEqual([p.leiste for p in dialog.plan()], [None])

    def test_hinter_dem_leistenende_heisst_es_nicht_belegt(self):
        """Dort liegt nichts - die Leiste ist nur vorher zu Ende."""
        dialog = self._auflegen()
        _wahl, start, _menge, zustand = dialog._zeilen[0]
        start.setValue(start.maximum())
        self.assertEqual(zustand.text(), "Leiste zu kurz")

    def test_der_startstift_reicht_nur_so_weit_wie_die_leiste(self):
        dialog = self._auflegen()
        wahl, start, _menge, _zustand = dialog._zeilen[0]
        wahl.setCurrentIndex(wahl.findData(2))
        self.assertEqual(start.maximum(), self.verteiler.leiste(2).da_anzahl)

    def test_ohne_haken_bleibt_die_leitung_gekuerzt(self):
        dialog = self._auflegen()
        dialog.liste.item(0, 0).setCheckState(Qt.CheckState.Unchecked)
        self.assertEqual(dialog.liste.item(0, 4).text(), "bleibt gekürzt")
        self.assertEqual([p.leiste for p in dialog.plan()], [None])

    def test_zwei_zeilen_auf_dieselbe_stelle_melden_sich(self):
        """Eine Zeile kann der anderen den Platz wegnehmen - sichtbar."""
        zweite = self.verteiler.kabel_anlegen("K40", 2, 1, 2, da_gesamt=4)
        self.assertTrue(zweite.gekuerzt)
        dialog = self._auflegen()
        stellen = [dialog._zeilen[z] for z in range(2)]
        for wahl, start, _menge, _zustand in stellen:
            wahl.setCurrentIndex(wahl.findData(2))
            start.setValue(5)
        self.assertEqual(
            [z.text() for _w, _s, _m, z in stellen].count("belegt"), 1
        )
        # Gelegt wird genau eine der beiden.
        self.assertEqual(
            sum(1 for p in dialog.plan() if p.leiste is not None), 1
        )

    # -- Auch die Menge ist Wahl ------------------------------------------

    def test_vorbelegt_ist_der_ganze_rest(self):
        dialog = self._auflegen()
        _wahl, _start, menge, _zustand = dialog._zeilen[0]
        self.assertEqual((menge.value(), menge.maximum()), (2, 2))
        self.assertEqual(menge.minimum(), 1)

    def test_weniger_als_der_rest_laesst_sich_waehlen(self):
        # Abbrechen: der Dialog soll befragt werden, ohne dass das
        # Fenster vorher auflegt - sonst liegt die Leitung schon da.
        dialog = self._auflegen(RestleitungenDialog.DialogCode.Rejected)
        _wahl, _start, menge, zustand = dialog._zeilen[0]
        menge.setValue(1)
        self.assertEqual([p.rest for p in dialog.plan()], [1])
        self.assertIn("1 DA frei", zustand.text())
        self.assertIn("1 DA bleiben übrig", zustand.text())

    def test_gekuerzt_aufgelegt_bleibt_die_leitung_gekuerzt(self):
        def halb(dialog):
            dialog._zeilen[0][2].setValue(1)
            return RestleitungenDialog.DialogCode.Accepted

        with mock.patch.object(RestleitungenDialog, "exec", halb):
            self.fenster.aktion_restleitungen.trigger()
        self.assertEqual(self.kabel.da_aufgelegt, 5)
        self.assertTrue(self.kabel.gekuerzt)
        self.assertEqual(self.fenster.uebersicht.gekuerzte_leitungen, 1)

    def test_der_rest_des_restes_steht_beim_naechsten_mal_wieder_da(self):
        def halb(dialog):
            dialog._zeilen[0][2].setValue(1)
            return RestleitungenDialog.DialogCode.Accepted

        with mock.patch.object(RestleitungenDialog, "exec", halb):
            self.fenster.aktion_restleitungen.trigger()
        dialog = self._auflegen(RestleitungenDialog.DialogCode.Rejected)
        self.assertEqual(dialog.liste.rowCount(), 1)
        self.assertEqual(dialog._zeilen[0][2].maximum(), 1)

    def test_eine_kleinere_menge_passt_auch_in_eine_kurze_luecke(self):
        """Hinter die Leitung passen nicht zwei DA, aber eine."""
        self.verteiler.kabel_anlegen("Sperre", 1, 6, 5)
        dialog = self._auflegen(RestleitungenDialog.DialogCode.Rejected)
        wahl, start, menge, zustand = dialog._zeilen[0]
        wahl.setCurrentIndex(wahl.findData(1))
        start.setValue(5)
        self.assertEqual(zustand.text(), "belegt")
        menge.setValue(1)
        self.assertIn("1 DA frei", zustand.text())
        self.assertEqual(
            [(p.leiste, p.start_da, p.rest) for p in dialog.plan()], [(1, 5, 1)]
        )

    def test_aufgelegt_wird_nur_die_gewaehlte_menge(self):
        def halb(dialog):
            wahl, start, menge, _zustand = dialog._zeilen[0]
            wahl.setCurrentIndex(wahl.findData(2))
            start.setValue(7)
            menge.setValue(1)
            return RestleitungenDialog.DialogCode.Accepted

        with mock.patch.object(RestleitungenDialog, "exec", halb):
            self.fenster.aktion_restleitungen.trigger()
        self.assertEqual(
            [(a.leiste, a.start_da, a.anzahl_da) for a in self.kabel.abschnitte],
            [(1, 1, 4), (2, 7, 1)],
        )

    def test_abbrechen_legt_nichts_auf(self):
        self._auflegen(RestleitungenDialog.DialogCode.Rejected)
        self.assertEqual(self.kabel.da_aufgelegt, 4)
        self.assertTrue(self.kabel.gekuerzt)

    # -- Das Auflegen -----------------------------------------------------

    def test_nach_dem_auflegen_ist_nichts_mehr_gekuerzt(self):
        self._auflegen()
        self.assertEqual(self.kabel.da_aufgelegt, 6)
        self.assertFalse(self.kabel.gekuerzt)

    def test_die_fortsetzung_bleibt_ein_abschnitt(self):
        self._auflegen()
        self.assertEqual(len(self.kabel.abschnitte), 1)

    def test_aufgelegt_wird_wo_im_dialog_steht(self):
        """Nicht der Vorschlag zaehlt, sondern was dort gewaehlt wurde."""
        def woanders(dialog):
            wahl, start, _menge, _zustand = dialog._zeilen[0]
            wahl.setCurrentIndex(wahl.findData(2))
            start.setValue(7)
            return RestleitungenDialog.DialogCode.Accepted

        with mock.patch.object(RestleitungenDialog, "exec", woanders):
            self.fenster.aktion_restleitungen.trigger()
        self.assertEqual(
            [(a.leiste, a.start_da, a.anzahl_da) for a in self.kabel.abschnitte],
            [(1, 1, 4), (2, 7, 2)],
        )

    def test_die_adernfarben_ziehen_mit(self):
        """Die neuen DA setzen die Farbfolge des Kabels fort."""
        self._auflegen()
        self.assertTrue(self.verteiler.leiste(1).stift(5).a.farbe)
        self.assertTrue(self.verteiler.leiste(1).stift(6).b.farbe)

    def test_von_hand_eingetragene_farbe_bleibt_stehen(self):
        self.verteiler.leiste(1).stift(5).a.farbe = "eigen"
        self._auflegen()
        self.assertEqual(self.verteiler.leiste(1).stift(5).a.farbe, "eigen")

    def test_das_ganze_ist_ein_schritt_zum_zuruecknehmen(self):
        self._auflegen()
        self.assertTrue(self.fenster.aktion_rueckgaengig.isEnabled())
        self.fenster.rueckgaengig()
        kabel = self.fenster.projekt.verteiler.kabel[0]
        self.assertEqual(kabel.da_aufgelegt, 4)
        self.assertTrue(kabel.gekuerzt)

    def test_die_statuszeile_sagt_was_geschah(self):
        self._auflegen()
        meldung = self.fenster.statusBar().currentMessage()
        self.assertIn("Restleitung", meldung)

    def test_ohne_gekuerzte_leitung_kommt_kein_dialog(self):
        self.verteiler.kabel_auflegen_aendern(self.kabel, 6)
        self.assertIsNone(self._auflegen())
        self.assertIn("gekürzt", self.fenster.statusBar().currentMessage())

    def test_was_keinen_platz_hat_bleibt_gekuerzt(self):
        eng = Verteiler.aus_geometrie(1, 1, 6)
        klein = eng.kabel_anlegen("passt", 1, 1, 2, da_gesamt=4)
        gross = eng.kabel_anlegen("passt nicht", 1, 5, 2, da_gesamt=9)
        self.fenster._projekt_setzen(Projekt(verteiler=eng), None)
        self._auflegen()
        self.assertFalse(klein.gekuerzt)
        self.assertTrue(gross.gekuerzt)
        self.assertIn("ohne Platz", self.fenster.statusBar().currentMessage())

    # -- Der kurze Weg: das Untermenue im Rechtsklick ---------------------

    def _untermenue(self, leiste, da):
        """Baut das Untermenue, ohne es zu zeigen.

        Ein offenes ``QMenu.exec()`` wartet auf eine Maus, die hier
        niemand fuehrt - gebaut wird es darum nur.
        """
        uebersicht = self.fenster.uebersicht
        menue = uebersicht._restleitungsmenue(uebersicht, leiste, da)
        bauteil_zurueckgeben(self, menue)
        return menue

    def test_das_untermenue_zaehlt_die_gekuerzten_leitungen_auf(self):
        self.verteiler.kabel_anlegen("K40", 2, 1, 2, da_gesamt=4)
        menue = self._untermenue(2, 5)
        self.assertEqual(len(menue.actions()), 2)
        self.assertIn("K12", menue.actions()[0].text())
        self.assertIn("K40", menue.actions()[1].text())

    def test_der_eintrag_nennt_den_rest(self):
        menue = self._untermenue(2, 1)
        self.assertIn("2 DA", menue.actions()[0].text())

    def test_was_hier_hinpasst_ist_anklickbar(self):
        menue = self._untermenue(2, 1)
        self.assertTrue(menue.actions()[0].isEnabled())
        self.assertNotIn("passt", menue.actions()[0].text())

    def test_was_hier_nicht_hinpasst_steht_ausgegraut_da(self):
        """Weggelassen waere es ein Raetsel - ausgegraut ist es eine Antwort."""
        self.verteiler.kabel_anlegen("Sperre", 2, 1, 4)
        menue = self._untermenue(2, 3)
        self.assertFalse(menue.actions()[0].isEnabled())
        self.assertIn("passt hier nicht", menue.actions()[0].text())

    def test_hinter_dem_leistenende_passt_auch_nichts(self):
        menue = self._untermenue(2, self.verteiler.leiste(2).da_anzahl)
        self.assertFalse(menue.actions()[0].isEnabled())

    def test_ohne_gekuerzte_leitung_ist_das_untermenue_aus(self):
        self.verteiler.kabel_auflegen_aendern(self.kabel, 6)
        menue = self._untermenue(2, 1)
        self.assertEqual(menue.actions(), [])
        self.assertFalse(menue.isEnabled())

    def test_schreibgeschuetzt_bleibt_das_untermenue_leer(self):
        self.fenster.schreibschutz_setzen(True)
        self.assertEqual(self.fenster.uebersicht.restleitungen_hier(2, 1), [])

    def test_ein_druck_legt_genau_an_der_angeklickten_stelle_auf(self):
        menue = self._untermenue(2, 7)
        menue.actions()[0].trigger()
        self.assertEqual(
            [(a.leiste, a.start_da, a.anzahl_da) for a in self.kabel.abschnitte],
            [(1, 1, 4), (2, 7, 2)],
        )
        self.assertFalse(self.kabel.gekuerzt)

    def test_der_kurze_weg_laesst_die_fortsetzung_ein_abschnitt_sein(self):
        menue = self._untermenue(1, 5)
        menue.actions()[0].trigger()
        self.assertEqual(len(self.kabel.abschnitte), 1)
        self.assertEqual(self.kabel.da_aufgelegt, 6)

    def test_der_kurze_weg_zieht_die_adernfarben_nach(self):
        menue = self._untermenue(2, 7)
        menue.actions()[0].trigger()
        self.assertTrue(self.verteiler.leiste(2).stift(7).a.farbe)
        self.assertTrue(self.verteiler.leiste(2).stift(8).b.farbe)

    def test_der_kurze_weg_ist_ein_schritt_zum_zuruecknehmen(self):
        menue = self._untermenue(2, 7)
        menue.actions()[0].trigger()
        self.fenster.rueckgaengig()
        kabel = self.fenster.projekt.verteiler.kabel[0]
        self.assertEqual(kabel.da_aufgelegt, 4)
        self.assertTrue(kabel.gekuerzt)

    def test_der_kurze_weg_meldet_sich_in_der_statuszeile(self):
        menue = self._untermenue(2, 7)
        menue.actions()[0].trigger()
        self.assertIn(
            "Restleitung", self.fenster.statusBar().currentMessage()
        )

    def test_nur_die_gewaehlte_leitung_wird_aufgelegt(self):
        zweite = self.verteiler.kabel_anlegen("K40", 2, 1, 2, da_gesamt=4)
        menue = self._untermenue(1, 5)
        menue.actions()[0].trigger()
        self.assertFalse(self.kabel.gekuerzt)
        self.assertTrue(zweite.gekuerzt)



class TestLeitungEntfernen(unittest.TestCase):
    """Eine Leitung herunternehmen - ganz oder nur ein Stück davon."""

    def setUp(self):
        from verteilerly.gui import hauptfenster
        from verteilerly.gui.hauptfenster import Hauptfenster

        self.hauptfenster = hauptfenster
        verteiler = Verteiler.aus_geometrie(1, 2, 10, name="Probe")
        self.geteilt = verteiler.kabel_anlegen_mehrteilig(
            "Überlauf",
            [Kabelabschnitt(1, 9, 2), Kabelabschnitt(2, 1, 3)],
            kabeltyp="jystyv",
        )
        self.ganz = verteiler.kabel_anlegen("K2", 1, 1, 2, kabeltyp="jystyv")
        self.fenster = Hauptfenster()
        # Beim Schliessen fragt das Fenster nach dem Speichern - ohne
        # Antwort bliebe die Reihe an dem Dialog stehen.
        verwerfen = mock.patch.object(
            hauptfenster, "frage",
            return_value=QMessageBox.StandardButton.Discard,
        )
        verwerfen.start()
        self.addCleanup(verwerfen.stop)
        bauteil_zurueckgeben(self, self.fenster)
        self.fenster._projekt_setzen(Projekt(verteiler=verteiler), None)
        self.verteiler = verteiler

    def _menue(self, leiste, da):
        """Baut das Untermenue, ohne es zu zeigen."""
        uebersicht = self.fenster.uebersicht
        menue = uebersicht._entfernenmenue(uebersicht, leiste, da)
        bauteil_zurueckgeben(self, menue)
        return menue

    def _antworten(self, antwort):
        """Die Nachfrage beantworten - sie steht vor jedem Entfernen."""
        return mock.patch.object(
            self.hauptfenster, "frage", return_value=antwort
        )

    def _ja(self, handlung):
        with self._antworten(QMessageBox.StandardButton.Yes):
            handlung.trigger()

    # -- Das Untermenue im Rechtsklick ------------------------------------

    def test_das_untermenue_hat_beide_wege(self):
        namen = [a.text() for a in self._menue(2, 2).actions()]
        self.assertEqual(len(namen), 2)
        self.assertIn("Gesamte Leitung", namen[0])
        self.assertIn("Abschnitt", namen[1])

    def test_bei_geteilter_leitung_steht_das_stueck_zur_wahl(self):
        eintrag = self._menue(2, 2).actions()[1]
        self.assertTrue(eintrag.isEnabled())
        self.assertIn("Leiste 2, DA 1–3", eintrag.text())

    def test_das_angeklickte_stueck_wird_benannt_nicht_das_erste(self):
        self.assertIn("Leiste 1, DA 9–10", self._menue(1, 10).actions()[1].text())

    def test_bei_einer_leitung_in_einem_stueck_ist_das_stueck_aus(self):
        """Ausgegraut mit Grund - weggelassen wäre es ein Rätsel."""
        eintrag = self._menue(1, 1).actions()[1]
        self.assertFalse(eintrag.isEnabled())
        self.assertIn("liegt in einem Stück", eintrag.text())
        self.assertTrue(self._menue(1, 1).actions()[0].isEnabled())

    def test_auf_freier_stelle_ist_das_untermenue_aus(self):
        menue = self._menue(1, 5)
        self.assertFalse(menue.isEnabled())
        self.assertEqual([a.isEnabled() for a in menue.actions()], [False, False])

    def test_schreibgeschuetzt_ist_nichts_zu_entfernen(self):
        self.fenster.schreibschutz_setzen(True)
        self.assertEqual(
            self.fenster.uebersicht.entfernbar_hier(2, 2), (None, None, False)
        )
        self.assertFalse(self._menue(2, 2).isEnabled())

    def test_die_ganze_leitung_kommt_herunter(self):
        self._ja(self._menue(2, 2).actions()[0])
        self.assertNotIn(self.geteilt, self.verteiler.kabel)

    def test_nur_das_angeklickte_stueck_kommt_herunter(self):
        self._ja(self._menue(2, 2).actions()[1])
        self.assertIn(self.geteilt, self.verteiler.kabel)
        self.assertEqual(
            [(a.leiste, a.start_da, a.anzahl_da) for a in self.geteilt.abschnitte],
            [(1, 9, 2)],
        )
        self.assertIsNone(self.verteiler.kabel_an(2, 1))

    def test_nach_dem_abnehmen_ist_die_leitung_gekuerzt(self):
        """Das Abgenommene ist ihr Rest und lässt sich wieder auflegen."""
        self._ja(self._menue(2, 2).actions()[1])
        self.assertTrue(self.geteilt.gekuerzt)
        self.assertEqual(self.fenster.uebersicht.gekuerzte_leitungen, 1)

    def test_nein_entfernt_nichts(self):
        with self._antworten(QMessageBox.StandardButton.No):
            self._menue(2, 2).actions()[1].trigger()
        self.assertEqual(len(self.geteilt.abschnitte), 2)

    # -- Der Eintrag und der Knopf ----------------------------------------

    def test_der_knopf_traegt_beide_eintraege(self):
        self.assertEqual(
            self.fenster.entfernen_knopf.defaultAction(),
            self.fenster.aktion_kabel_weg,
        )
        self.assertEqual(
            self.fenster.entfernenmenue.actions(),
            [self.fenster.aktion_kabel_weg, self.fenster.aktion_abschnitt_weg],
        )

    def test_der_abschnittseintrag_folgt_der_auswahl(self):
        self.fenster.uebersicht.auswahl = (2, 2)
        self.fenster.aktionen_auffrischen()
        self.assertTrue(self.fenster.aktion_abschnitt_weg.isEnabled())
        self.fenster.uebersicht.auswahl = (1, 1)
        self.fenster.aktionen_auffrischen()
        self.assertFalse(self.fenster.aktion_abschnitt_weg.isEnabled())
        self.assertTrue(self.fenster.aktion_kabel_weg.isEnabled())

    def test_ohne_auswahl_ist_beides_aus(self):
        self.fenster.uebersicht.auswahl = None
        self.fenster.aktionen_auffrischen()
        self.assertFalse(self.fenster.aktion_kabel_weg.isEnabled())
        self.assertFalse(self.fenster.aktion_abschnitt_weg.isEnabled())

    def test_schreibgeschuetzt_sind_beide_eintraege_aus(self):
        self.fenster.uebersicht.auswahl = (2, 2)
        self.fenster.schreibschutz_setzen(True)
        self.assertFalse(self.fenster.aktion_kabel_weg.isEnabled())
        self.assertFalse(self.fenster.aktion_abschnitt_weg.isEnabled())

    def test_der_eintrag_nimmt_das_stueck_an_der_auswahl(self):
        self.fenster.uebersicht.auswahl = (1, 10)
        self.fenster.aktionen_auffrischen()
        self._ja(self.fenster.aktion_abschnitt_weg)
        self.assertEqual(
            [(a.leiste, a.start_da, a.anzahl_da) for a in self.geteilt.abschnitte],
            [(2, 1, 3)],
        )

    # -- Farben, Rücknahme, Meldung ---------------------------------------

    def test_die_farben_des_stuecks_kommen_mit_die_anderen_bleiben(self):
        farben_eintragen(self.verteiler, self.geteilt, self.fenster.kabeltypen)
        self._ja(self._menue(2, 2).actions()[1])
        self.assertTrue(self.verteiler.leiste(1).stift(9).a.farbe)
        self.assertEqual(self.verteiler.leiste(2).stift(1).a.farbe, "")

    def test_von_hand_eingetragene_farbe_bleibt_stehen(self):
        farben_eintragen(self.verteiler, self.geteilt, self.fenster.kabeltypen)
        self.verteiler.leiste(2).stift(2).a.farbe = "eigen"
        self._ja(self._menue(2, 2).actions()[1])
        self.assertEqual(self.verteiler.leiste(2).stift(2).a.farbe, "eigen")

    def test_das_abnehmen_ist_ein_schritt_zum_zuruecknehmen(self):
        self._ja(self._menue(2, 2).actions()[1])
        self.assertTrue(self.fenster.aktion_rueckgaengig.isEnabled())
        self.fenster.rueckgaengig()
        kabel = self.fenster.projekt.verteiler.kabel[0]
        self.assertEqual(len(kabel.abschnitte), 2)

    def test_die_statuszeile_sagt_welches_stueck_herunterkam(self):
        self._ja(self._menue(2, 2).actions()[1])
        meldung = self.fenster.statusBar().currentMessage()
        self.assertIn("Abschnitt entfernt", meldung)
        self.assertIn("Leiste 2, DA 1–3", meldung)

    def test_das_letzte_stueck_laesst_sich_nicht_abnehmen(self):
        """Dann wird die Leitung ganz entfernt - der andere Eintrag."""
        self._ja(self._menue(2, 2).actions()[1])
        self.fenster.uebersicht.auswahl = (1, 9)
        self.fenster.aktionen_auffrischen()
        self.assertFalse(self.fenster.aktion_abschnitt_weg.isEnabled())
        self.assertFalse(self._menue(1, 9).actions()[1].isEnabled())

    def test_schreibgeschuetzt_entfernt_auch_die_meldung_nichts(self):
        """Die Flagge allein wäre zu umgehen - gesperrt wird der Weg."""
        self.fenster.schreibschutz_setzen(True)
        with self._antworten(QMessageBox.StandardButton.Yes):
            self.fenster.uebersicht.leitung_weg.emit(self.geteilt, 1)
        self.assertEqual(len(self.geteilt.abschnitte), 2)


class TestKabelspalte(unittest.TestCase):
    """Die Kabelbeschriftung steht über dem ganzen Block und bricht um."""

    def setUp(self):
        from verteilerly.gui.hauptfenster import Hauptfenster

        from verteilerly.gui import hauptfenster

        # Ein Test beschriftet ein Kabel - beim Schliessen fragt das
        # Fenster sonst nach und die Reihe bliebe daran stehen.
        verwerfen = mock.patch.object(
            hauptfenster, "frage",
            lambda *a, **k: QMessageBox.StandardButton.Discard,
        )
        verwerfen.start()
        self.addCleanup(verwerfen.stop)
        self.fenster = Hauptfenster()
        bauteil_zurueckgeben(self, self.fenster)
        self.verteiler = Verteiler.aus_geometrie(1, 2, 10, name="Probe")
        self.verteiler.kabel_anlegen("Haus 7 Erdgeschoss Technikraum", 1, 3, 4)
        self.verteiler.kabel_anlegen("K2", 1, 8, 1)
        self.verteiler.kabel_anlegen_mehrteilig(
            "Überlauf", [Kabelabschnitt(1, 9, 2), Kabelabschnitt(2, 1, 3)]
        )
        self.fenster._projekt_setzen(Projekt(verteiler=self.verteiler), None)
        self.ansicht = self.fenster.leistenansicht

    def test_je_abschnitt_ein_block_mit_zwei_zeilen_je_doppelader(self):
        self.assertEqual(
            self.ansicht.modell.kabelbloecke(),
            [(4, 8), (14, 2), (16, 4)],
        )

    def test_wo_ein_kabel_endet_faellt_ein_strich(self):
        """Der Verteiler hat Kabel auf DA 3-6, 8 und 9-10."""
        modell = self.ansicht.modell
        grenzen = [z for z in range(modell.rowCount()) if modell.kabelgrenze(z)]
        # Je Doppelader zwei Zeilen: DA 3 beginnt bei 4, DA 7 bei 12 …
        self.assertEqual(grenzen, [4, 12, 14, 16])

    def test_zwischen_zwei_freien_doppeladern_endet_nichts(self):
        modell = self.ansicht.modell
        self.assertFalse(modell.kabelgrenze(2))   # DA 1 auf DA 2, beide frei
        self.assertFalse(modell.kabelgrenze(0))   # ganz oben ist keine Grenze

    def test_innerhalb_eines_kabels_faellt_keiner(self):
        modell = self.ansicht.modell
        for zeile in (5, 6, 7, 8, 9, 10, 11):     # mitten im ersten Kabel
            with self.subTest(zeile=zeile):
                self.assertFalse(modell.kabelgrenze(zeile))

    def test_zwei_stuecke_derselben_leitung_trennt_er_auch(self):
        """Sonst saehe ein geteilt aufgelegtes Kabel wie ein Stueck aus."""
        verteiler = Verteiler.aus_geometrie(1, 1, 8, name="Geteilt")
        verteiler.kabel_anlegen_mehrteilig(
            "Zwei Stücke", [Kabelabschnitt(1, 1, 2), Kabelabschnitt(1, 3, 2)]
        )
        self.fenster._projekt_setzen(Projekt(verteiler=verteiler), None)
        modell = self.fenster.leistenansicht.modell
        self.assertTrue(modell.kabelgrenze(4))    # DA 3: das zweite Stueck
        self.assertFalse(modell.kabelgrenze(2))   # DA 2: dasselbe Stueck

    def test_der_strich_wird_auch_gezeichnet(self):
        """Gegenprobe am Bild: die oberste Zeile der Zelle wird dunkler."""
        from PySide6.QtCore import QRect
        from PySide6.QtGui import QPainter, QPixmap
        from PySide6.QtWidgets import QStyleOptionViewItem

        from verteilerly.gui.leistenansicht import SPALTE_FARBE

        tabelle = self.ansicht.tabelle
        delegat = tabelle.itemDelegate()

        def oberste_zeile(zeile):
            bild = QPixmap(60, 20)
            bild.fill()
            lage = QStyleOptionViewItem()
            lage.rect = QRect(0, 0, 60, 20)
            maler = QPainter(bild)
            delegat.paint(maler, lage, tabelle.model().index(zeile, SPALTE_FARBE))
            maler.end()
            abbild = bild.toImage()
            return [abbild.pixelColor(x, 0).value() for x in range(60)]

        mit = oberste_zeile(4)      # hier faengt das erste Kabel an
        ohne = oberste_zeile(6)     # mitten im Kabel
        self.assertLess(min(mit), min(ohne), "kein Strich zu sehen")

    def test_eine_andere_leiste_hat_ihre_eigenen_bloecke(self):
        """Das mehrteilige Kabel fängt auf Leiste 2 bei DA 1 an."""
        self.ansicht.leiste_zeigen(2)
        self.assertEqual(self.ansicht.modell.kabelbloecke(), [(0, 6)])

    def test_die_zellen_des_blocks_sind_zusammengefasst(self):
        from verteilerly.gui.leistenansicht import SPALTE_KABEL

        tabelle = self.ansicht.tabelle
        self.assertEqual(tabelle.rowSpan(4, SPALTE_KABEL), 8)
        self.assertEqual(tabelle.rowSpan(14, SPALTE_KABEL), 2)
        # Eine freie Doppelader bleibt eine Zelle.
        self.assertEqual(tabelle.rowSpan(0, SPALTE_KABEL), 1)

    def test_der_leistenwechsel_raeumt_die_alten_zusammenfassungen_weg(self):
        from verteilerly.gui.leistenansicht import SPALTE_KABEL

        self.ansicht.leiste_zeigen(2)
        tabelle = self.ansicht.tabelle
        self.assertEqual(tabelle.rowSpan(0, SPALTE_KABEL), 6)
        # Wo auf Leiste 1 ein Block lag, liegt hier keiner mehr.
        self.assertEqual(tabelle.rowSpan(8, SPALTE_KABEL), 1)
        self.assertEqual(tabelle.rowSpan(14, SPALTE_KABEL), 1)

    def test_beschriften_geht_weiter(self):
        """Die zusammengefasste Zelle bleibt die Eingabestelle."""
        from verteilerly.gui.leistenansicht import SPALTE_KABEL

        modell = self.ansicht.modell
        feld = modell.index(4, SPALTE_KABEL)
        self.assertTrue(modell.setData(feld, "Haus 7 neu"))
        self.assertEqual(self.verteiler.kabel[0].beschriftung, "Haus 7 neu")

    def test_umbrochen_wird_an_wortgrenzen(self):
        """Mitten im Wort nur, wenn ein Wort allein zu breit ist."""
        from PySide6.QtGui import QFont, QFontMetrics

        from verteilerly.gui.leistenansicht import EingabeDelegat

        metrik = QFontMetrics(QFont())
        breite = metrik.horizontalAdvance("Haus 7 Erdgeschoss")
        wortweise = EingabeDelegat.umbruchflaggen(
            "Haus 7 Erdgeschoss Technikraum", breite, metrik
        )
        self.assertTrue(wortweise & int(Qt.TextFlag.TextWordWrap))
        self.assertFalse(wortweise & int(Qt.TextFlag.TextWrapAnywhere))

        # Ein einziges langes Wort passt nirgends - dann reisst es.
        mittendrin = EingabeDelegat.umbruchflaggen(
            "Hauptverteilerzuleitung-Technikgeschoss", 40, metrik
        )
        self.assertTrue(mittendrin & int(Qt.TextFlag.TextWrapAnywhere))

    def test_ohne_text_keine_flaggen_ohne_sinn(self):
        from PySide6.QtGui import QFont, QFontMetrics

        from verteilerly.gui.leistenansicht import EingabeDelegat

        metrik = QFontMetrics(QFont())
        self.assertEqual(
            EingabeDelegat.umbruchflaggen("", 50, metrik),
            int(Qt.TextFlag.TextWordWrap),
        )

    # -- Die Nummer des aufgelegten Stuecks -------------------------------

    def test_die_spalte_nennt_das_stueck_bei_seiner_nummer(self):
        from verteilerly.gui.leistenansicht import SPALTE_KABEL

        modell = self.ansicht.modell
        # Der Überlauf beginnt auf Leiste 1 bei DA 9 - das ist Zeile 16.
        self.assertEqual(
            modell.data(modell.index(16, SPALTE_KABEL)), "Überlauf (1)"
        )
        self.ansicht.leiste_zeigen(2)
        modell = self.ansicht.modell
        self.assertEqual(
            modell.data(modell.index(0, SPALTE_KABEL)), "Überlauf (2)"
        )

    def test_eine_leitung_in_einem_stueck_bleibt_ohne_nummer(self):
        from verteilerly.gui.leistenansicht import SPALTE_KABEL

        modell = self.ansicht.modell
        self.assertEqual(
            modell.data(modell.index(4, SPALTE_KABEL)),
            "Haus 7 Erdgeschoss Technikraum",
        )

    def test_getippt_wird_die_beschriftung_ohne_die_nummer(self):
        """Sonst stünde die Klammer beim Bearbeiten mitten im Text."""
        from verteilerly.gui.leistenansicht import SPALTE_KABEL

        modell = self.ansicht.modell
        self.assertEqual(
            modell.data(modell.index(16, SPALTE_KABEL), Qt.ItemDataRole.EditRole),
            "Überlauf",
        )


class TestSprungZumKabel(unittest.TestCase):
    """Ein Klick in die Verteilerbelegung stellt die Marke aufs Kabel."""

    def setUp(self):
        from verteilerly.gui.hauptfenster import Hauptfenster

        self.fenster = Hauptfenster()
        bauteil_zurueckgeben(self, self.fenster)
        self.verteiler = Verteiler.aus_geometrie(1, 3, 10, name="Probe")
        self.verteiler.kabel_anlegen("Haus 7", 2, 4, 4)
        self.verteiler.kabel_anlegen_mehrteilig(
            "Überlauf", [Kabelabschnitt(1, 8, 3), Kabelabschnitt(2, 1, 3)]
        )
        self.fenster._projekt_setzen(Projekt(verteiler=self.verteiler), None)

    def _klick(self, leiste, da):
        """Was die Übersicht beim Anklicken einer Zelle meldet."""
        self.fenster.uebersicht.auswahl = (leiste, da)
        self.fenster._auswahl_gemeldet((leiste, da))
        tabelle = self.fenster.leistenansicht.tabelle
        stelle = tabelle.currentIndex()
        return (
            self.fenster.leistenansicht.modell.leiste_nr,
            self.fenster.leistenansicht.modell.adresse(stelle.row())
            if stelle.isValid() else None,
            stelle.column(),
        )

    def test_mitten_im_kabel_angeklickt_springt_an_seinen_anfang(self):
        from verteilerly.gui.leistenansicht import SPALTE_BEZEICHNUNG

        leiste, adresse, spalte = self._klick(2, 6)
        self.assertEqual(leiste, 2)
        self.assertEqual(adresse, Aderadresse(2, 4, "a"))
        self.assertEqual(spalte, SPALTE_BEZEICHNUNG)

    def test_ueber_zwei_leisten_zaehlt_die_angeklickte(self):
        """Das Kabel fängt auf jeder Leiste woanders an."""
        self.assertEqual(self._klick(1, 9)[1], Aderadresse(1, 8, "a"))
        self.assertEqual(self._klick(2, 2)[1], Aderadresse(2, 1, "a"))

    def test_eine_freie_stelle_schaltet_nur_die_leiste(self):
        """Dort ist nichts zu bearbeiten - die Marke bleibt, wo sie ist."""
        self.assertEqual(self._klick(3, 2)[0], 3)


class TestVorschau(unittest.TestCase):
    """Die Vorschau haelt sich an dieselbe Blattfolge wie das PDF."""

    def setUp(self):
        self.v = Verteiler.aus_geometrie(1, 4, 10, name="Muster")
        self.vorschau = Vorschau()
        bauteil_zurueckgeben(self, self.vorschau)
        self.vorschau.projekt_setzen(Projekt(verteiler=self.v))

    def test_die_belegung_ist_das_zweite_blatt(self):
        """belegung_zeigen() springt dorthin, auch wenn sie nach Buchten heißt."""
        self.assertTrue(self.vorschau.belegung_zeigen())
        self.assertEqual(self.vorschau.auswahl.currentIndex(), 1)

    def test_blattfolge_steht_zur_wahl(self):
        self.assertEqual(self.vorschau.auswahl.count(), 6)
        self.assertEqual(self.vorschau.auswahl.itemText(0), "Deckblatt")

    def test_sprung_zur_leiste(self):
        self.vorschau.blatt_zeigen("Leiste 3")
        self.assertEqual(self.vorschau.auswahl.currentText(), "Leiste 3")
        self.assertEqual(self.vorschau.flaeche.blatt.titel, "Leiste 3")

    def test_auffrischen_haelt_die_stelle(self):
        self.vorschau.blatt_zeigen("Leiste 2")
        self.v.kabel_anlegen("Leitung", 2, 1, 4)
        self.vorschau.aktualisieren()
        self.assertEqual(self.vorschau.auswahl.currentText(), "Leiste 2")

    def test_blattvorlage_umstellen_zeichnet_neu(self):
        """Die Vorschau folgt der gewählten Blattvorlage."""
        from verteilerly.blattvorlagen import Blattvorlage, Blattvorlagen

        knapp = Blattvorlage(id="knapp", name="Knapp", buchten_je_blatt=1)
        self.vorschau.blattvorlagen_setzen(Blattvorlagen([knapp]))
        # Gewählt wird nicht mehr hier, aber der Name steht daneben.
        self.assertEqual(self.vorschau.blattvorlage.id, "standard")
        self.assertEqual(self.vorschau.vorlagenname.text(), "Standard")

        gemeldet = []
        self.vorschau.blattvorlage_gewechselt.connect(gemeldet.append)
        self.vorschau.blattvorlage_setzen("knapp")
        self.assertEqual(self.vorschau.blattvorlage.id, "knapp")
        self.assertEqual(self.vorschau.vorlagenname.text(), knapp.name)
        self.assertEqual(gemeldet, ["knapp"])

    def test_ohne_projekt_kein_blatt(self):
        self.vorschau.projekt_setzen(None)
        self.assertEqual(self.vorschau.auswahl.count(), 0)
        self.assertIsNone(self.vorschau.flaeche.blatt)


def hinweismeldung_abfangen(hauptfenster, gesammelt: list):
    """Faengt die Meldung zu den Vorlagendateien ab.

    Sie baut ihren Kasten selbst (Titel, Text, Einzelheiten) und zeigt
    ihn mit ``exec`` - ein unbeantworteter Dialog haengt die ganze
    Testreihe auf, also wird genau das abgefangen.
    """
    def gezeigt(kasten):
        gesammelt.append(
            "\n".join((
                kasten.windowTitle(), kasten.text(),
                kasten.informativeText(), kasten.detailedText(),
            ))
        )
        return 0

    return mock.patch.object(hauptfenster.QMessageBox, "exec", gezeigt)


@unittest.skipIf(ANWENDUNG is None, "PySide6 ist nicht vorhanden")
class TestUnterlaengenInDerVorschau(unittest.TestCase):
    """Der Schwanz von g und y gehoert zum Buchstaben.

    Eine umgebrochene Zeile bekommt einen Kasten von einer Zeilenhoehe,
    und die ist knapper als die Schrift hoch ist. Ohne ``TextDontClip``
    schnitte Qt jede Zeile an ihrem Kasten ab - und zwar genau dort, wo
    die naechste anfaengt.
    """

    def _baender(self, beschnitten: bool) -> list[tuple[int, int]]:
        """Die Baender dunkler Zeilen im Kabelblock - von oben nach unten."""
        from verteilerly.gui.vorschau import Blattflaeche
        from verteilerly.layout import Text as Blatttext
        from verteilerly.layout import verteilerbelegungen

        verteiler = Verteiler.aus_geometrie(1, 4, 10, name="Muster")
        verteiler.kabel_anlegen("Gygy Gygy Gygy", 1, 1, 1)
        blatt = verteilerbelegungen(Projekt(verteiler=verteiler))[0]
        flaeche = Blattflaeche()
        self.addCleanup(flaeche.close)
        if beschnitten:
            # So stand es bis 2026.10.04: ohne TextDontClip.
            flaeche._flagge = lambda _a: int(
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter
            )
        # Gross genug, dass die drei Zeilen sich nicht beruehren.
        flaeche.resize(2200, 3000)
        flaeche.blatt_setzen(blatt)
        bild = flaeche.grab().toImage()

        skala = flaeche._skala(blatt)
        links = (flaeche.width() - blatt.breite * skala) / 2
        oben = (flaeche.height() - blatt.hoehe * skala) / 2
        feld = next(
            e for e in blatt.elemente
            if isinstance(e, Blatttext) and e.text.startswith("Gygy")
        )
        x0 = int(links + feld.x * skala) + 1
        x1 = int(links + (feld.x + feld.breite) * skala) - 1
        y0 = int(oben + feld.y * skala) - 10
        y1 = int(oben + (feld.y + feld.hoehe) * skala) + 10
        dunkel = [
            y for y in range(y0, y1)
            if any(bild.pixelColor(x, y).lightness() < 120 for x in range(x0, x1))
        ]
        self.assertTrue(dunkel, "keine Schrift im Kabelblock")
        baender, erste, letzte = [], dunkel[0], dunkel[0]
        for y in dunkel[1:]:
            if y == letzte + 1:
                letzte = y
                continue
            baender.append((erste, letzte))
            erste = letzte = y
        baender.append((erste, letzte))
        return baender

    def test_drei_zeilen_drei_baender(self):
        self.assertEqual(len(self._baender(beschnitten=False)), 3)

    def test_der_schwanz_wird_nicht_abgeschnitten(self):
        """Beschnitten fehlen unten ein paar Reihen - an jeder Zeile."""
        ganz = self._baender(beschnitten=False)
        beschnitten = self._baender(beschnitten=True)
        self.assertEqual(len(ganz), len(beschnitten))
        for voll, gestutzt in zip(ganz, beschnitten):
            with self.subTest(zeile=voll):
                self.assertEqual(voll[0], gestutzt[0])    # oben gleich
                self.assertGreater(voll[1], gestutzt[1])  # unten mehr

    def test_die_flagge_sagt_es(self):
        from verteilerly.gui.vorschau import Blattflaeche

        flaeche = Blattflaeche()
        self.addCleanup(flaeche.close)
        for ausrichtung in ("links", "mitte", "rechts"):
            with self.subTest(ausrichtung=ausrichtung):
                self.assertTrue(
                    flaeche._flagge(ausrichtung) & int(Qt.TextFlag.TextDontClip)
                )


@unittest.skipIf(ANWENDUNG is None, "PySide6 ist nicht vorhanden")
class TestVorschauVergroessern(unittest.TestCase):
    """Vergroessern, und Rollbalken, sobald das Blatt nicht mehr passt."""

    def setUp(self):
        from verteilerly.gui.vorschau import Vorschau

        verteiler = Verteiler.aus_geometrie(1, 4, 10, name="Muster")
        verteiler.kabel_anlegen("Halle Ost", 1, 1, 2)
        self.vorschau = Vorschau()
        bauteil_zurueckgeben(self, self.vorschau)
        self.vorschau.resize(520, 620)
        self.vorschau.projekt_setzen(Projekt(verteiler=verteiler))
        self.vorschau.show()
        ANWENDUNG.processEvents()

    def _balken(self):
        rollbereich = self.vorschau.rollbereich
        return (rollbereich.horizontalScrollBar().isVisible(),
                rollbereich.verticalScrollBar().isVisible())

    def _rad(self, strg: bool, hinauf: bool = True):
        from PySide6.QtCore import QPoint, QPointF
        from PySide6.QtGui import QWheelEvent

        return QWheelEvent(
            QPointF(50, 50), QPointF(50, 50), QPoint(0, 0),
            QPoint(0, 120 if hinauf else -120),
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.ControlModifier if strg
            else Qt.KeyboardModifier.NoModifier,
            Qt.ScrollPhase.NoScrollPhase, False,
        )

    def test_eingepasst_braucht_es_keine_balken(self):
        from verteilerly.gui.vorschau import EINPASSEN

        self.assertEqual(self.vorschau.flaeche.zoom, EINPASSEN)
        self.assertEqual(self._balken(), (False, False))

    def test_vergroessert_erscheinen_die_balken(self):
        """Die Flaeche wird groesser als die Sicht - darum rollt sie."""
        self.vorschau.zoom_stufen(1)
        ANWENDUNG.processEvents()
        sicht = self.vorschau.rollbereich.viewport()
        self.assertGreater(self.vorschau.flaeche.width(), sicht.width())
        self.assertGreater(self.vorschau.flaeche.height(), sicht.height())
        self.assertEqual(self._balken(), (True, True))

    def test_vom_einpassen_geht_es_zur_wahren_groesse(self):
        """Wer vergroessert, will nicht bei 50 % landen."""
        self.vorschau.zoom_stufen(1)
        self.assertEqual(self.vorschau.zoomwahl.currentData(), 1.0)
        self.vorschau.zoomwahl.setCurrentIndex(0)
        self.vorschau.zoom_stufen(-1)
        self.assertEqual(self.vorschau.zoomwahl.currentData(), 0.5)

    def test_an_den_enden_ist_schluss(self):
        from verteilerly.gui.vorschau import ZOOMSTUFEN

        for _ in range(len(ZOOMSTUFEN) + 3):
            self.vorschau.zoom_stufen(1)
        self.assertEqual(self.vorschau.zoomwahl.currentData(), ZOOMSTUFEN[-1])
        self.assertFalse(self.vorschau.groesser.isEnabled())
        for _ in range(len(ZOOMSTUFEN) + 3):
            self.vorschau.zoom_stufen(-1)
        self.assertEqual(self.vorschau.zoomwahl.currentData(), ZOOMSTUFEN[0])
        self.assertFalse(self.vorschau.kleiner.isEnabled())

    def test_strg_und_rad_vergroessern(self):
        self.vorschau.flaeche.wheelEvent(self._rad(strg=True))
        self.assertEqual(self.vorschau.zoomwahl.currentData(), 1.0)
        self.vorschau.flaeche.wheelEvent(self._rad(strg=True, hinauf=False))
        self.assertEqual(self.vorschau.zoomwahl.currentData(), 0.75)

    def test_ohne_strg_rollt_das_rad_nur(self):
        """Sonst spraenge die Vorschau beim Rollen in der Groesse."""
        vorher = self.vorschau.zoomwahl.currentData()
        rad = self._rad(strg=False)
        self.vorschau.flaeche.wheelEvent(rad)
        self.assertEqual(self.vorschau.zoomwahl.currentData(), vorher)
        self.assertFalse(rad.isAccepted())

    def test_die_groesse_bleibt_beim_blattwechsel(self):
        self.vorschau.zoom_stufen(1)
        self.vorschau.auswahl.setCurrentIndex(2)
        ANWENDUNG.processEvents()
        self.assertEqual(self.vorschau.flaeche.zoom, 1.0)
        self.assertEqual(self._balken(), (True, True))


@unittest.skipIf(ANWENDUNG is None, "PySide6 ist nicht vorhanden")
class TestKabelnameInDerBelegung(unittest.TestCase):
    """Mittig im Block, umgebrochen statt abgeschnitten.

    Gemessen wird am gezeichneten Bild: nur so ist zu sehen, dass die
    Vorschau dasselbe tut wie das PDF - nicht nur, dass das Modell es so
    beschreibt.
    """

    def _tinte(self, beschriftung, da):
        """Zeichnet die Belegung und misst die Schrift im Kabelblock.

        Zurueck kommen die Zahl der Zeilen (Baender aus dunklen Zeilen),
        die Mitte der Schrift und die Mitte des Blocks - alles in
        Bildpunkten des Fensters.
        """
        from verteilerly.gui.vorschau import Blattflaeche
        from verteilerly.layout import Text as Blatttext
        from verteilerly.layout import verteilerbelegungen

        v = Verteiler.aus_geometrie(1, 4, 10, name="Muster")
        v.kabel_anlegen(beschriftung, 1, 1, da)
        blatt = verteilerbelegungen(Projekt(verteiler=v))[0]
        flaeche = Blattflaeche()
        self.addCleanup(flaeche.close)
        flaeche.resize(800, 1100)
        flaeche.blatt_setzen(blatt)
        bild = flaeche.grab().toImage()

        skala = flaeche._skala(blatt)
        links = (flaeche.width() - blatt.breite * skala) / 2
        oben = (flaeche.height() - blatt.hoehe * skala) / 2
        feld = next(
            e for e in blatt.elemente
            if isinstance(e, Blatttext) and e.text == beschriftung
        )
        # Ein Bildpunkt Abstand: der Rahmen des Blocks ist auch dunkel.
        x0 = int(links + feld.x * skala) + 1
        x1 = int(links + (feld.x + feld.breite) * skala) - 1
        y0 = int(oben + feld.y * skala) + 2
        y1 = int(oben + (feld.y + feld.hoehe) * skala) - 2

        baender, im_band, tinte = 0, False, []
        for y in range(y0, y1):
            dunkel = [
                x for x in range(x0, x1)
                if bild.pixelColor(x, y).lightness() < 120
            ]
            if dunkel and not im_band:
                baender += 1
            im_band = bool(dunkel)
            tinte.extend(dunkel)
        self.assertTrue(tinte, "keine Schrift im Kabelblock")
        return baender, (min(tinte) + max(tinte)) / 2, (x0 + x1) / 2

    def test_ein_kurzer_name_steht_auf_einer_zeile_und_mittig(self):
        zeilen, mitte, blockmitte = self._tinte("Haus Nord", 4)
        self.assertEqual(zeilen, 1)
        self.assertAlmostEqual(mitte, blockmitte, delta=2)

    def test_ein_langer_name_bricht_um(self):
        """Früher schrumpfte er auf eine unleserliche Zeile."""
        zeilen, mitte, blockmitte = self._tinte(
            "Melderkreis Erdgeschoss West", 2
        )
        self.assertGreater(zeilen, 1)
        self.assertAlmostEqual(mitte, blockmitte, delta=2)

    def test_die_vorschau_zeigt_dieselben_zeilen_wie_der_ausdruck(self):
        """Ein gemeinsames Maß, nicht jede Schrift für sich."""
        from verteilerly.layout import Text as Blatttext
        from verteilerly.layout import textzeilen, verteilerbelegungen

        for name, da in (("Haus Nord", 4), ("Melder 1", 1),
                         ("Melderkreis Erdgeschoss West", 2)):
            with self.subTest(name=name):
                v = Verteiler.aus_geometrie(1, 4, 10, name="Muster")
                v.kabel_anlegen(name, 1, 1, da)
                blatt = verteilerbelegungen(Projekt(verteiler=v))[0]
                feld = next(
                    e for e in blatt.elemente
                    if isinstance(e, Blatttext) and e.text == name
                )
                gezeichnet, _, _ = self._tinte(name, da)
                self.assertEqual(gezeichnet, len(textzeilen(feld)[1]))

    def test_quer_stehen_die_zeilen_nebeneinander(self):
        """In der Kabelspalte stapeln sich die Zeilen ueber die Breite.

        Gezaehlt werden darum senkrechte Baender: zwei Zeilen quer sind
        zwei Streifen Tinte nebeneinander, nicht uebereinander.
        """
        from verteilerly.gui.vorschau import Blattflaeche
        from verteilerly.layout import Text as Blatttext
        from verteilerly.layout import leistenblatt

        v = Verteiler.aus_geometrie(1, 2, 10, name="Muster")
        v.kabel_anlegen("Melderkreis Erdgeschoss West", 1, 1, 1)
        blatt = leistenblatt(Projekt(verteiler=v), 1)
        flaeche = Blattflaeche()
        self.addCleanup(flaeche.close)
        flaeche.resize(800, 1100)
        flaeche.blatt_setzen(blatt)
        bild = flaeche.grab().toImage()

        skala = flaeche._skala(blatt)
        links = (flaeche.width() - blatt.breite * skala) / 2
        oben = (flaeche.height() - blatt.hoehe * skala) / 2
        feld = next(
            e for e in blatt.elemente
            if isinstance(e, Blatttext) and "Melderkreis" in e.text
        )
        self.assertEqual(feld.drehung, 90)
        x0 = int(links + feld.x * skala) + 2
        x1 = int(links + (feld.x + feld.breite) * skala) - 2
        y0 = int(oben + feld.y * skala) + 1
        y1 = int(oben + (feld.y + feld.hoehe) * skala) - 1

        baender, im_band, tinte = 0, False, False
        for x in range(x0, x1):
            dunkel = any(
                bild.pixelColor(x, y).lightness() < 120 for y in range(y0, y1)
            )
            if dunkel and not im_band:
                baender += 1
            im_band, tinte = dunkel, tinte or dunkel
        self.assertTrue(tinte, "keine Schrift in der Kabelspalte")
        self.assertEqual(baender, 2)


@unittest.skipIf(ANWENDUNG is None, "PySide6 ist nicht vorhanden")
class TestSchreibschutz(unittest.TestCase):
    """Ansehen, ohne die Datei zu ueberschreiben."""

    def setUp(self):
        from verteilerly import projektdatei
        from verteilerly.gui import hauptfenster
        from verteilerly.gui.hauptfenster import Hauptfenster

        self.ordner = tempfile.TemporaryDirectory()
        self.addCleanup(self.ordner.cleanup)
        verteiler = Verteiler.aus_geometrie(1, 4, 10, name="Probe")
        verteiler.kabel_anlegen("Leitung", 1, 1, 4)
        self.datei = pathlib.Path(self.ordner.name) / "probe.vtly"
        projektdatei.speichern(Projekt(verteiler=verteiler), self.datei)
        self.fenster = Hauptfenster()
        # Ein Fenster mit ungesicherten Aenderungen fragt beim Schliessen
        # nach - und ein unbeantworteter Dialog haengt die Testreihe auf.
        verwerfen = mock.patch.object(
            hauptfenster, "frage",
            return_value=QMessageBox.StandardButton.Discard,
        )
        verwerfen.start()
        self.addCleanup(verwerfen.stop)
        bauteil_zurueckgeben(self, self.fenster)

    def _hinweis(self):
        return self.fenster.leistenansicht.schreibschutz

    def _steht_da(self) -> bool:
        """Ob der Hinweis am Fenster haengt.

        ``isVisible`` taugt hier nicht: das Testfenster wird nie gezeigt,
        und ein Kind eines unsichtbaren Fensters ist nie sichtbar.
        """
        return not self._hinweis().isHidden()

    def test_schreibgeschuetzt_geoeffnet_steht_es_rot_daneben(self):
        self.fenster.datei_oeffnen(self.datei, schreibgeschuetzt=True)
        self.assertTrue(self.fenster.schreibgeschuetzt)
        self.assertTrue(self._steht_da())
        self.assertIn("schreibgeschützt", self._hinweis().text())
        from verteilerly.gui.thema import SAETZE

        self.assertIn(
            SAETZE[self.fenster.thema_name].warnung,
            self._hinweis().styleSheet(),
        )
        self.assertIn("(schreibgeschützt)", self.fenster.windowTitle())
        self.assertFalse(self.fenster.aktion_speichern.isEnabled())

    def test_gewoehnlich_geoeffnet_steht_da_nichts(self):
        self.fenster.datei_oeffnen(self.datei)
        self.assertFalse(self.fenster.schreibgeschuetzt)
        self.assertFalse(self._steht_da())
        self.assertNotIn("(schreibgeschützt)", self.fenster.windowTitle())

    def test_eine_nicht_schreibbare_datei_merkt_das_programm_selbst(self):
        """Sonst faellt es erst beim Speichern auf."""
        self.datei.chmod(0o444)
        self.addCleanup(self.datei.chmod, 0o644)
        self.fenster.datei_oeffnen(self.datei)
        self.assertTrue(self.fenster.schreibgeschuetzt)
        self.assertIn(str(self.datei), self.fenster.schreibschutz_grund)

    def test_speichern_geht_nur_unter_neuem_namen(self):
        self.fenster.datei_oeffnen(self.datei, schreibgeschuetzt=True)
        ziel = pathlib.Path(self.ordner.name) / "neu.vtly"
        from verteilerly.gui import hauptfenster

        with mock.patch.object(
            hauptfenster.QFileDialog, "getSaveFileName",
            return_value=(str(ziel), ""),
        ):
            self.assertTrue(self.fenster.speichern())
        self.assertTrue(ziel.exists())
        # Die neue Datei gehoert dem Anwender: der Schutz ist weg.
        self.assertFalse(self.fenster.schreibgeschuetzt)
        self.assertFalse(self._steht_da())
        self.assertEqual(self.fenster.pfad, ziel)

    def test_die_alte_datei_bleibt_unberuehrt(self):
        alt = self.datei.read_text(encoding="utf-8")
        self.fenster.datei_oeffnen(self.datei, schreibgeschuetzt=True)
        self.fenster.projekt.verteiler.name = "Geändert"
        self.fenster._belegung_geaendert()
        ziel = pathlib.Path(self.ordner.name) / "neu.vtly"
        from verteilerly.gui import hauptfenster

        with mock.patch.object(
            hauptfenster.QFileDialog, "getSaveFileName",
            return_value=(str(ziel), ""),
        ):
            self.fenster.speichern()
        self.assertEqual(self.datei.read_text(encoding="utf-8"), alt)

    def test_zuruecknehmen_hebt_den_schutz_nicht_auf(self):
        """Der Stand gehoert zu derselben Datei."""
        self.fenster.datei_oeffnen(self.datei, schreibgeschuetzt=True)
        self.fenster.projekt.verteiler.name = "Geändert"
        self.fenster._belegung_geaendert()
        self.fenster.rueckgaengig()
        self.assertTrue(self.fenster.schreibgeschuetzt)
        self.assertTrue(self._steht_da())

    def test_keine_zelle_laesst_sich_mehr_beschreiben(self):
        """Der Schutz sitzt am Modell - damit ist jeder Weg zu."""
        from verteilerly.gui.leistenansicht import (
            SPALTE_BEMERKUNG,
            SPALTE_BEZEICHNUNG,
        )

        self.fenster.datei_oeffnen(self.datei)
        modell = self.fenster.leistenansicht.modell
        for spalte in (SPALTE_BEZEICHNUNG, SPALTE_BEMERKUNG):
            self.assertTrue(
                modell.flags(modell.index(0, spalte))
                & Qt.ItemFlag.ItemIsEditable
            )

        self.fenster.datei_oeffnen(self.datei, schreibgeschuetzt=True)
        modell = self.fenster.leistenansicht.modell
        for spalte in (SPALTE_BEZEICHNUNG, SPALTE_BEMERKUNG):
            with self.subTest(spalte=spalte):
                index = modell.index(0, spalte)
                self.assertFalse(
                    modell.flags(index) & Qt.ItemFlag.ItemIsEditable
                )
                # Lesen und Markieren bleiben - man soll etwas sehen.
                self.assertTrue(modell.flags(index) & Qt.ItemFlag.ItemIsEnabled)
                self.assertFalse(modell.setData(index, "Neu"))

    def test_die_tabelle_oeffnet_keinen_editor_mehr(self):
        from PySide6.QtWidgets import QAbstractItemView

        self.fenster.datei_oeffnen(self.datei, schreibgeschuetzt=True)
        self.assertEqual(
            self.fenster.leistenansicht.tabelle.editTriggers(),
            QAbstractItemView.EditTrigger.NoEditTriggers,
        )

    def test_die_zellenknoepfe_sind_aus(self):
        ansicht = self.fenster.leistenansicht
        self.fenster.datei_oeffnen(self.datei, schreibgeschuetzt=True)
        ansicht.tabelle.setCurrentIndex(ansicht.modell.index(0, 2))
        ansicht._knoepfe_auffrischen()
        for knopf in (*ansicht.ausrichtungsknoepfe.values(), ansicht.fett,
                      ansicht.kursiv, ansicht.teilen, ansicht.anteil):
            with self.subTest(knopf=knopf.toolTip()):
                self.assertFalse(knopf.isEnabled())

    def test_die_uebersicht_legt_nichts_um(self):
        self.fenster.datei_oeffnen(self.datei, schreibgeschuetzt=True)
        self.assertTrue(self.fenster.uebersicht.schreibgeschuetzt)

    def test_die_menueeintraege_zum_aendern_sind_aus(self):
        """Lesen, suchen und ausgeben bleiben."""
        f = self.fenster
        f.datei_oeffnen(self.datei, schreibgeschuetzt=True)
        f.uebersicht.auswahl = (1, 1)
        f.aktionen_auffrischen()
        for name in ("aktion_kabel", "aktion_kabel_weg", "aktion_kabel_aendern",
                     "aktion_projektdaten", "aktion_belegung_umgekehrt"):
            with self.subTest(handlung=name):
                self.assertFalse(getattr(f, name).isEnabled())
        self.assertFalse(f.leistennamen_menue.isEnabled())
        for name in ("aktion_pdf", "aktion_xlsx", "aktion_csv", "aktion_suchen",
                     "aktion_speichern_unter", "aktion_vorlage"):
            with self.subTest(handlung=name):
                self.assertTrue(getattr(f, name).isEnabled())

    def test_zurueckgenommen_wird_auch_nicht(self):
        """Ein Stand von vorhin waere eine Aenderung wie jede andere."""
        f = self.fenster
        f.datei_oeffnen(self.datei)
        f.projekt.verteiler.name = "Geändert"
        f._belegung_geaendert()
        self.assertTrue(f.aktion_rueckgaengig.isEnabled())
        f.schreibschutz_setzen(True, "Probe")
        self.assertFalse(f.aktion_rueckgaengig.isEnabled())
        self.assertFalse(f.aktion_wiederherstellen.isEnabled())

    def test_aufgehoben_geht_alles_wieder(self):
        from verteilerly.gui.leistenansicht import SPALTE_BEZEICHNUNG

        f = self.fenster
        f.datei_oeffnen(self.datei, schreibgeschuetzt=True)
        f.datei_oeffnen(self.datei)
        modell = f.leistenansicht.modell
        self.assertTrue(
            modell.flags(modell.index(0, SPALTE_BEZEICHNUNG))
            & Qt.ItemFlag.ItemIsEditable
        )
        self.assertFalse(f.uebersicht.schreibgeschuetzt)
        self.assertTrue(f.aktion_kabel.isEnabled())

    def test_ein_neuer_verteiler_ist_nicht_geschuetzt(self):
        self.fenster.datei_oeffnen(self.datei, schreibgeschuetzt=True)
        verteiler = Verteiler.aus_geometrie(1, 2, 10, name="Neu")
        self.fenster._projekt_setzen(Projekt(verteiler=verteiler), None)
        self.assertFalse(self.fenster.schreibgeschuetzt)
        self.assertFalse(self._steht_da())


@unittest.skipIf(ANWENDUNG is None, "PySide6 ist nicht vorhanden")
class TestMenuezustaende(unittest.TestCase):
    """Ausgegraut ist, was gerade nicht geht."""

    def setUp(self):
        from verteilerly.gui.hauptfenster import Hauptfenster

        self.fenster = Hauptfenster()
        self.ordner = tempfile.TemporaryDirectory()
        self.addCleanup(self.ordner.cleanup)

    def _projekt(self, mit_kabel=True):
        verteiler = Verteiler.aus_geometrie(1, 4, 10, name="Probe")
        if mit_kabel:
            verteiler.kabel_anlegen("Leitung", 1, 1, 4)
        self.fenster._projekt_setzen(Projekt(verteiler=verteiler), None)

    def test_die_conf_ist_die_der_testreihe(self):
        """Kein GUI-Test schreibt in die echte Verteilerly.conf."""
        import os

        conf = pathlib.Path(self.fenster.einstellungen.fileName())
        self.assertIn(pathlib.Path(os.environ["XDG_CONFIG_HOME"]), conf.parents)
        self.assertNotIn(pathlib.Path.home() / ".config" / "Verteilerly", conf.parents)

    def test_ohne_verteiler_ist_fast_alles_aus(self):
        f = self.fenster
        for name in ("aktion_speichern", "aktion_speichern_unter", "aktion_pdf",
                     "aktion_xlsx", "aktion_csv", "aktion_kabel",
                     "aktion_kabel_weg", "aktion_vorlage", "aktion_projektdaten"):
            with self.subTest(aktion=name):
                self.assertFalse(getattr(f, name).isEnabled(), name)

    def test_neuer_und_oeffnen_gehen_immer(self):
        """Sonst käme man aus dem leeren Fenster nicht heraus."""
        eintraege = {
            a.text(): a for a in self.fenster.menuBar().actions()[0].menu().actions()
        }
        self.assertTrue(eintraege["&Neuer Verteiler…"].isEnabled())
        self.assertTrue(eintraege["Ö&ffnen…"].isEnabled())
        self.assertTrue(eintraege["&Beenden"].isEnabled())

    def test_mit_verteiler_geht_die_ausgabe(self):
        self._projekt()
        f = self.fenster
        for name in ("aktion_pdf", "aktion_xlsx", "aktion_csv", "aktion_kabel",
                     "aktion_vorlage", "aktion_projektdaten", "aktion_speichern_unter"):
            with self.subTest(aktion=name):
                self.assertTrue(getattr(f, name).isEnabled(), name)

    def test_kabel_bearbeiten_folgt_der_auswahl(self):
        """Der Eintrag greift nur, wo wirklich ein Kabel liegt."""
        f = self.fenster
        self._projekt()
        f.uebersicht.auswahl = None
        f.aktionen_auffrischen()
        self.assertFalse(f.aktion_kabel_aendern.isEnabled())

        f.uebersicht.auswahl = (1, 1)
        f.aktionen_auffrischen()
        self.assertTrue(f.aktion_kabel_aendern.isEnabled())
        self.assertTrue(f.aktion_kabel_weg.isEnabled())

    def test_bearbeiten_aendert_beschriftung_und_typ(self):
        from verteilerly.gui.dialoge import KabelDialog

        f = self.fenster
        self._projekt()
        kabel = f.projekt.verteiler.kabel[0]

        def antworten(dialog):
            dialog.beschriftung.setText("Linie 1 — neu")
            dialog.kabel_da.setValue(kabel.da_aufgelegt + 2)
            return KabelDialog.DialogCode.Accepted

        with mock.patch.object(KabelDialog, "exec", antworten):
            f.kabel_bearbeiten(kabel)

        self.assertEqual(kabel.beschriftung, "Linie 1 — neu")
        # Die Größe zieht das Aufgelegte mit: aus 4 DA werden 6.
        self.assertEqual(kabel.da_gesamt, 6)
        self.assertEqual(kabel.da_aufgelegt, 6)
        self.assertFalse(kabel.gekuerzt)
        self.assertIn(kabel, f.projekt.verteiler.kabel)

    def test_bearbeiten_zieht_die_farben_nach(self):
        """Die Farbfolge hängt am Kabel, also folgt sie ihm."""
        from verteilerly.gui.dialoge import KabelDialog

        f = self.fenster
        verteiler = Verteiler.aus_geometrie(1, 4, 10, name="Probe")
        kabel = verteiler.kabel_anlegen(
            "Leitung", 1, 1, 10, kabeltyp="jystyv", da_gesamt=10
        )
        f._projekt_setzen(Projekt(verteiler=verteiler), None)
        from verteilerly.farbcodes import farben_eintragen

        farben_eintragen(verteiler, kabel, f.kabeltypen)
        self.assertEqual(verteiler.leiste(1).stift(9).a.farbe, "rt")
        verteiler.leiste(1).stift(1).a.farbe = "türkis"      # von Hand

        def groesser(dialog):
            # Nennweite 20 DA, aufgelegt bleiben die zehn der Leiste -
            # das Kabel ist damit gekürzt, die Lagenfolge eine andere.
            dialog.kabel_da.setValue(20)
            dialog.auflegen_da.setValue(10)
            return KabelDialog.DialogCode.Accepted

        with mock.patch.object(KabelDialog, "exec", groesser):
            f.kabel_bearbeiten(kabel)

        self.assertEqual(verteiler.leiste(1).stift(9).a.farbe, "ws")
        self.assertEqual(verteiler.leiste(1).stift(1).a.farbe, "türkis")
        self.assertIn("nachgezogen", f.statusBar().currentMessage())

    def test_bearbeiten_legt_mehr_doppeladern_auf(self):
        """Die Leitung wird größer und belegt mehr."""
        from verteilerly.gui.dialoge import KabelDialog

        f = self.fenster
        self._projekt()
        kabel = f.projekt.verteiler.kabel[0]

        with mock.patch.object(
            KabelDialog, "exec",
            lambda dialog: dialog.kabel_da.setValue(7) or KabelDialog.DialogCode.Accepted,
        ):
            f.kabel_bearbeiten(kabel)

        self.assertEqual(kabel.da_aufgelegt, 7)
        self.assertIs(f.projekt.verteiler.kabel_an(1, 7), kabel)

    def test_bearbeiten_legt_weniger_auf_und_raeumt_die_farben(self):
        from verteilerly.farbcodes import farben_eintragen
        from verteilerly.gui.dialoge import KabelDialog

        f = self.fenster
        verteiler = Verteiler.aus_geometrie(1, 4, 10, name="Probe")
        kabel = verteiler.kabel_anlegen("Leitung", 1, 1, 6, kabeltyp="jystyv")
        f._projekt_setzen(Projekt(verteiler=verteiler), None)
        farben_eintragen(verteiler, kabel, f.kabeltypen)
        self.assertTrue(verteiler.leiste(1).stift(6).a.farbe)

        with mock.patch.object(
            KabelDialog, "exec",
            lambda dialog: dialog.auflegen_da.setValue(3) or KabelDialog.DialogCode.Accepted,
        ):
            f.kabel_bearbeiten(kabel)

        self.assertEqual(kabel.da_aufgelegt, 3)
        self.assertIsNone(verteiler.kabel_an(1, 6))
        # Die Farben der freigewordenen Doppeladern gehen mit.
        self.assertEqual(verteiler.leiste(1).stift(6).a.farbe, "")
        self.assertTrue(verteiler.leiste(1).stift(3).a.farbe)
        self.assertIn("freigeräumt", f.statusBar().currentMessage())

    def test_waechst_das_kabel_ueber_die_leiste_fragt_der_ueberlauf(self):
        """Fortsetzen oder Rest verfallen lassen."""
        from verteilerly.gui.dialoge import KabelDialog, UeberlaufDialog

        f = self.fenster
        verteiler = Verteiler.aus_geometrie(1, 4, 10, name="Probe")
        kabel = verteiler.kabel_anlegen("Leitung", 1, 7, 4)
        f._projekt_setzen(Projekt(verteiler=verteiler), None)

        def fortsetzen(dialog):
            dialog.fortsetzen.setChecked(True)
            dialog.leiste.setCurrentIndex(dialog.leiste.findData(2))
            dialog.start.setValue(1)
            return UeberlaufDialog.DialogCode.Accepted

        with mock.patch.object(
            KabelDialog, "exec",
            lambda dialog: dialog.kabel_da.setValue(8) or KabelDialog.DialogCode.Accepted,
        ), mock.patch.object(UeberlaufDialog, "exec", fortsetzen):
            f.kabel_bearbeiten(kabel)

        self.assertEqual(kabel.da_aufgelegt, 8)
        self.assertEqual(len(kabel.abschnitte), 2)
        self.assertIs(verteiler.kabel_an(2, 1), kabel)

    def test_der_rest_darf_auch_verfallen(self):
        from verteilerly.gui.dialoge import KabelDialog, UeberlaufDialog

        f = self.fenster
        verteiler = Verteiler.aus_geometrie(1, 4, 10, name="Probe")
        kabel = verteiler.kabel_anlegen("Leitung", 1, 7, 4)
        f._projekt_setzen(Projekt(verteiler=verteiler), None)

        def verfallen(dialog):
            dialog.verfaellt.setChecked(True)
            return UeberlaufDialog.DialogCode.Accepted

        with mock.patch.object(
            KabelDialog, "exec",
            lambda dialog: dialog.kabel_da.setValue(8) or KabelDialog.DialogCode.Accepted,
        ), mock.patch.object(UeberlaufDialog, "exec", verfallen):
            f.kabel_bearbeiten(kabel)

        self.assertEqual(kabel.da_aufgelegt, 4)      # bis zum Leistenende
        self.assertEqual(len(kabel.abschnitte), 1)

    def test_ueber_mehr_als_zwei_leisten_fragt_der_ueberlauf_erneut(self):
        """Ein 25-DA-Kabel braucht auf 10er-Leisten drei Stücke."""
        from verteilerly.gui.dialoge import KabelDialog, UeberlaufDialog

        f = self.fenster
        verteiler = Verteiler.aus_geometrie(1, 4, 10, name="Probe")
        f._projekt_setzen(Projekt(verteiler=verteiler), None)

        runden = []

        def weiter(dialog):
            runden.append(dialog.start.maximum())
            dialog.fortsetzen.setChecked(True)
            dialog.leiste.setCurrentIndex(
                dialog.leiste.findData(2 + len(runden) - 1)
            )
            dialog.start.setValue(1)
            return UeberlaufDialog.DialogCode.Accepted

        def angaben(dialog):
            dialog.beschriftung.setText("25DA")
            dialog.kabel_da.setValue(25)
            dialog.auflegen_da.setValue(25)
            return KabelDialog.DialogCode.Accepted

        with mock.patch.object(KabelDialog, "exec", angaben), \
                mock.patch.object(UeberlaufDialog, "exec", weiter):
            f.kabel_auflegen(1, 1)

        kabel = verteiler.kabel[0]
        self.assertEqual(len(runden), 2, "nur einmal gefragt")
        self.assertEqual(
            [(a.leiste, a.start_da, a.anzahl_da) for a in kabel.abschnitte],
            [(1, 1, 10), (2, 1, 10), (3, 1, 5)],
        )
        self.assertEqual(kabel.da_aufgelegt, 25)
        self.assertFalse(kabel.gekuerzt)
        self.assertEqual([kabel.abschnittsnummer(a) for a in kabel.abschnitte],
                         [1, 2, 3])

    def test_der_startstift_reicht_nur_so_weit_wie_die_leiste(self):
        """Sonst zeigte die Wahl auf einen Stift, den es dort nicht gibt."""
        from verteilerly.gui.dialoge import UeberlaufDialog

        verteiler = Verteiler.aus_buchten([(1, 10), (1, 20)])
        dialog = UeberlaufDialog(verteiler, 10, 5, self.fenster)
        bauteil_zurueckgeben(self, dialog)
        dialog.leiste.setCurrentIndex(dialog.leiste.findData(1))
        self.assertEqual(dialog.start.maximum(), 10)
        dialog.leiste.setCurrentIndex(dialog.leiste.findData(2))
        self.assertEqual(dialog.start.maximum(), 20)

    def test_auch_beim_wachsen_wird_mehrmals_gefragt(self):
        from verteilerly.gui.dialoge import KabelDialog, UeberlaufDialog

        f = self.fenster
        verteiler = Verteiler.aus_geometrie(1, 4, 10, name="Probe")
        kabel = verteiler.kabel_anlegen("Leitung", 1, 9, 2)
        f._projekt_setzen(Projekt(verteiler=verteiler), None)

        runden = []

        def weiter(dialog):
            runden.append(True)
            dialog.fortsetzen.setChecked(True)
            dialog.leiste.setCurrentIndex(
                dialog.leiste.findData(2 + len(runden) - 1)
            )
            dialog.start.setValue(1)
            return UeberlaufDialog.DialogCode.Accepted

        with mock.patch.object(
            KabelDialog, "exec",
            lambda dialog: dialog.kabel_da.setValue(22)
            or KabelDialog.DialogCode.Accepted,
        ), mock.patch.object(UeberlaufDialog, "exec", weiter):
            f.kabel_bearbeiten(kabel)

        self.assertEqual(len(runden), 2, "nur einmal gefragt")
        self.assertEqual(
            [(a.leiste, a.start_da, a.anzahl_da) for a in kabel.abschnitte],
            [(1, 9, 2), (2, 1, 10), (3, 1, 10)],
        )
        self.assertEqual(kabel.da_aufgelegt, 22)

    def test_ein_abbruch_mitten_in_der_verteilung_legt_nichts_auf(self):
        """Erst wenn alles verteilt ist, wird aufgelegt."""
        from verteilerly.gui.dialoge import KabelDialog, UeberlaufDialog

        f = self.fenster
        verteiler = Verteiler.aus_geometrie(1, 4, 10, name="Probe")
        f._projekt_setzen(Projekt(verteiler=verteiler), None)

        runden = []

        def erst_weiter_dann_abbrechen(dialog):
            runden.append(True)
            if len(runden) > 1:
                return UeberlaufDialog.DialogCode.Rejected
            dialog.leiste.setCurrentIndex(dialog.leiste.findData(2))
            dialog.start.setValue(1)
            return UeberlaufDialog.DialogCode.Accepted

        with mock.patch.object(
            KabelDialog, "exec",
            lambda dialog: dialog.kabel_da.setValue(25)
            or dialog.auflegen_da.setValue(25)
            or KabelDialog.DialogCode.Accepted,
        ), mock.patch.object(
            UeberlaufDialog, "exec", erst_weiter_dann_abbrechen
        ):
            f.kabel_auflegen(1, 1)

        self.assertEqual(verteiler.kabel, [])
        self.assertIsNone(verteiler.kabel_an(2, 1))

    def test_ein_belegter_platz_fragt_noch_einmal(self):
        """Freundlicher, als die ganze Eingabe zu verwerfen."""
        from PySide6.QtWidgets import QMessageBox
        from verteilerly.gui.dialoge import KabelDialog, UeberlaufDialog

        f = self.fenster
        verteiler = Verteiler.aus_geometrie(1, 4, 10, name="Probe")
        verteiler.kabel_anlegen("Nachbar", 2, 1, 10)
        f._projekt_setzen(Projekt(verteiler=verteiler), None)

        gemeldet = []
        runden = []

        def erst_belegt_dann_frei(dialog):
            runden.append(True)
            ziel = 2 if len(runden) == 1 else 3
            dialog.leiste.setCurrentIndex(dialog.leiste.findData(ziel))
            dialog.start.setValue(1)
            return UeberlaufDialog.DialogCode.Accepted

        with mock.patch.object(
            KabelDialog, "exec",
            lambda dialog: dialog.kabel_da.setValue(15)
            or dialog.auflegen_da.setValue(15)
            or KabelDialog.DialogCode.Accepted,
        ), mock.patch.object(
            UeberlaufDialog, "exec", erst_belegt_dann_frei
        ), mock.patch.object(
            QMessageBox, "warning",
            lambda eltern, titel, text: gemeldet.append(titel),
        ):
            f.kabel_auflegen(1, 1)

        self.assertEqual(gemeldet, ["Kein Platz"])
        kabel = verteiler.kabel[-1]
        self.assertEqual(
            [(a.leiste, a.start_da, a.anzahl_da) for a in kabel.abschnitte],
            [(1, 1, 10), (3, 1, 5)],
        )

    def test_ein_fremdes_kabel_im_weg_wird_gemeldet(self):
        from PySide6.QtWidgets import QMessageBox
        from verteilerly.gui.dialoge import KabelDialog

        f = self.fenster
        verteiler = Verteiler.aus_geometrie(1, 4, 10, name="Probe")
        kabel = verteiler.kabel_anlegen("Leitung", 1, 1, 4)
        verteiler.kabel_anlegen("Nachbar", 1, 6, 2)
        f._projekt_setzen(Projekt(verteiler=verteiler), None)

        gemeldet = {}
        with mock.patch.object(
            KabelDialog, "exec",
            lambda dialog: dialog.kabel_da.setValue(8) or KabelDialog.DialogCode.Accepted,
        ), mock.patch.object(
            QMessageBox, "warning",
            lambda eltern, titel, text: gemeldet.update(titel=titel, text=text),
        ):
            f.kabel_bearbeiten(kabel)

        self.assertEqual(gemeldet.get("titel"), "Kabel nicht geändert")
        self.assertEqual(kabel.da_aufgelegt, 4)

    def test_abnehmen_nimmt_die_farben_mit(self):
        """Sonst stünde die alte Folge noch da, wenn die nächste aufliegt."""
        from verteilerly.gui.dialoge import KabelDialog
        from verteilerly.farbcodes import farben_eintragen

        f = self.fenster
        verteiler = Verteiler.aus_geometrie(1, 4, 10, name="Probe")
        kabel = verteiler.kabel_anlegen("Leitung", 1, 1, 4, kabeltyp="jystyv")
        f._projekt_setzen(Projekt(verteiler=verteiler), None)
        farben_eintragen(verteiler, kabel, f.kabeltypen)
        verteiler.leiste(1).stift(2).a.farbe = "türkis"      # von Hand

        def entfernen(dialog):
            dialog._entfernen()
            return KabelDialog.DialogCode.Accepted

        with mock.patch.object(KabelDialog, "exec", entfernen):
            f.kabel_bearbeiten(kabel)

        self.assertEqual(verteiler.leiste(1).stift(1).a.farbe, "")
        self.assertEqual(verteiler.leiste(1).stift(2).a.farbe, "türkis")
        self.assertIn("mit entfernt", f.statusBar().currentMessage())

    def test_bearbeiten_kann_das_kabel_abnehmen(self):
        from verteilerly.gui.dialoge import KabelDialog

        f = self.fenster
        self._projekt()
        kabel = f.projekt.verteiler.kabel[0]

        def entfernen(dialog):
            dialog._entfernen()
            return KabelDialog.DialogCode.Accepted

        with mock.patch.object(KabelDialog, "exec", entfernen):
            f.kabel_bearbeiten(kabel)
        self.assertEqual(f.projekt.verteiler.kabel, [])

    def test_abgebrochenes_bearbeiten_aendert_nichts(self):
        from verteilerly.gui.dialoge import KabelDialog

        f = self.fenster
        self._projekt()
        kabel = f.projekt.verteiler.kabel[0]
        vorher = kabel.beschriftung

        with mock.patch.object(
            KabelDialog, "exec", lambda dialog: KabelDialog.DialogCode.Rejected
        ):
            f.kabel_bearbeiten(kabel)
        self.assertEqual(kabel.beschriftung, vorher)
        self.assertIn(kabel, f.projekt.verteiler.kabel)

    def test_kabel_entfernen_nur_auf_einem_kabel(self):
        self._projekt()
        f = self.fenster
        self.assertFalse(f.aktion_kabel_weg.isEnabled())   # noch nichts gewählt

        f.uebersicht.auswahl = (1, 2)                      # dort liegt das Kabel
        f._auswahl_gemeldet((1, 2))
        self.assertTrue(f.aktion_kabel_weg.isEnabled())

        f.uebersicht.auswahl = (1, 9)                      # freie Doppelader
        f._auswahl_gemeldet((1, 9))
        self.assertFalse(f.aktion_kabel_weg.isEnabled())

        f.uebersicht.auswahl = None                        # abgewählt
        f._auswahl_gemeldet(None)
        self.assertFalse(f.aktion_kabel_weg.isEnabled())

    def _ueber_kasten(self):
        """Zeigt das Über-Fenster, ohne es stehen zu lassen."""
        from PySide6.QtWidgets import QMessageBox

        gezeigt = {}
        with mock.patch.object(
            QMessageBox, "exec", lambda kasten: gezeigt.update(kasten=kasten) or 0
        ):
            self.fenster.ueber()
        return gezeigt["kasten"]

    def _ueber_text(self) -> str:
        return self._ueber_kasten().text()

    def test_ueber_verweist_auf_die_lizenztexte(self):
        """Im Netz und im Arbeitsordner - der Einhängepunkt ist weg."""
        import re

        from PySide6.QtWidgets import QLabel

        kasten = self._ueber_kasten()
        verweise = re.findall(r'href="([^"]+)"', kasten.text())
        self.assertIn("https://www.gnu.org/licenses/gpl-3.0.html", verweise)
        self.assertIn("https://www.gnu.org/licenses/lgpl-3.0.html", verweise)
        self.assertTrue(any(z.startswith("file://") for z in verweise))
        # Blauer Text allein nützt nichts - die Verweise müssen aufgehen.
        beschriftungen = [k for k in kasten.findChildren(QLabel) if k.text()]
        self.assertTrue(all(k.openExternalLinks() for k in beschriftungen))

    def test_ueber_nennt_keinen_proprietaeren_bestandteil(self):
        text = self._ueber_text()
        self.assertNotIn("proprietär", text)

    def test_ueber_nennt_die_lizenz_des_programms(self):
        text = self._ueber_text()
        self.assertIn("GNU GPL, Version 3", text)
        self.assertIn("GPL-3.0-or-later", text)

    def test_ueber_nennt_die_ki_unterstuetzung(self):
        """Wie es entstanden ist, gehört dazu."""
        text = self._ueber_text()
        self.assertIn("KI-Unterstützung", text)
        self.assertIn("Claude Code", text)

    def test_speichern_nur_wenn_es_etwas_zu_speichern_gibt(self):
        self._projekt()
        f = self.fenster
        self.assertTrue(f.aktion_speichern.isEnabled())    # noch nie gesichert

        f.pfad = pathlib.Path(self.ordner.name) / "p.vtly.json"
        f.speichern()
        self.assertFalse(f.aktion_speichern.isEnabled())   # nichts offen

        f._belegung_geaendert()
        self.assertTrue(f.aktion_speichern.isEnabled())    # wieder etwas offen

    def test_geaenderter_verteilername_steht_im_fenstertitel(self):
        from verteilerly.gui.dialoge import ProjektdatenDialog

        f = self.fenster
        self._projekt()
        self.assertIn("Probe", f.windowTitle())

        def umbenennen(dialog):
            dialog.verteilername.setText("Verteiler Keller")
            return ProjektdatenDialog.DialogCode.Accepted

        with mock.patch.object(ProjektdatenDialog, "exec", umbenennen):
            f.projektdaten_bearbeiten()
        self.assertEqual(f.projekt.verteiler.name, "Verteiler Keller")
        self.assertIn("Verteiler Keller", f.windowTitle())

    def test_paket_hin_und_zurueck(self):
        """Sichern, etwas verstellen, einspielen - es ist wieder da."""
        import tempfile
        from pathlib import Path

        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QFileDialog

        from verteilerly import pfade
        from verteilerly.gui.dialoge import PaketDialog

        f = self.fenster
        with tempfile.TemporaryDirectory() as ordner:
            # Eigene Einstellungsdatei und eigener Arbeitsordner: die
            # übrigen Fenster der Testreihe schreiben sonst dazwischen.
            conf = Path(ordner) / "Verteilerly.conf"
            daten = Path(ordner) / "daten"
            (daten / "vorlagen").mkdir(parents=True)
            (daten / "vorlagen" / "eigen.yaml").write_text(
                "id: eigen\nname: Eigen\n", encoding="utf-8"
            )
            f.einstellungen = QSettings(str(conf), QSettings.Format.IniFormat)
            f.einstellungen.setValue("blattvorlage", "knapp")
            f.einstellungen.setValue("schreibweise", "mit_strich")
            f.einstellungen.sync()
            ziel = str(Path(ordner) / "paket.zip")

            with mock.patch.object(pfade, "einstellungsdatei", return_value=conf), \
                 mock.patch.object(pfade, "eigener_datenordner", return_value=daten):
                with mock.patch.object(
                    QFileDialog, "getSaveFileName", return_value=(ziel, "")
                ), mock.patch.object(
                    PaketDialog, "exec",
                    lambda dialog: PaketDialog.DialogCode.Accepted,
                ):
                    f.paket_sichern()
                self.assertTrue(Path(ziel).is_file())

                # Nach dem Sichern verstellen und die eigene Vorlage löschen …
                f.einstellungen.setValue("blattvorlage", "standard")
                f.einstellungen.setValue("schreibweise", "einfach")
                (daten / "vorlagen" / "eigen.yaml").unlink()

                with mock.patch.object(
                    QFileDialog, "getOpenFileName", return_value=(ziel, "")
                ), mock.patch.object(
                    PaketDialog, "exec",
                    lambda dialog: PaketDialog.DialogCode.Accepted,
                ):
                    f.paket_einspielen()

                # … und das Paket bringt beides zurück, ohne Neustart.
                self.assertTrue((daten / "vorlagen" / "eigen.yaml").is_file())
                self.assertEqual(f.einstellungen.value("blattvorlage"), "knapp")
                self.assertEqual(f.vorschau.blattvorlage.id, "knapp")
                self.assertEqual(f.schreibweise.id, "mit_strich")

    def test_paket_bringt_die_wahl_der_erweiterungen_nicht_mit(self):
        """Ein Paket aus fremder Hand schaltet keine eigene Erweiterung ein."""
        import tempfile
        import zipfile
        from pathlib import Path

        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QFileDialog

        from verteilerly import paket, pfade
        from verteilerly.gui.dialoge import PaketDialog

        f = self.fenster
        with tempfile.TemporaryDirectory() as ordner:
            conf = Path(ordner) / "Verteilerly.conf"
            daten = Path(ordner) / "daten"
            f.einstellungen = QSettings(str(conf), QSettings.Format.IniFormat)
            f.einstellungen.setValue("erweiterungen_an", "meine")
            f.einstellungen.setValue("erweiterungen_nur_eingebaute", True)
            f.einstellungen.setValue("blattvorlage", "standard")
            f.einstellungen.sync()

            fremd = Path(ordner) / "fremd.zip"
            with zipfile.ZipFile(fremd, "w") as datei:
                datei.writestr(paket.MERKZETTEL, '{"kennung": "verteilerly-paket"}')
                datei.writestr(paket.CONFNAME, (
                    "[General]\nblattvorlage=knapp\n"
                    "erweiterungen_an=boese\nerweiterungen_aus=blattvorlageneditor\n"
                    "erweiterungen_nur_eingebaute=false\n"
                ))

            with mock.patch.object(pfade, "eigener_datenordner", return_value=daten), \
                 mock.patch.object(
                     QFileDialog, "getOpenFileName", return_value=(str(fremd), "")
                 ), mock.patch.object(
                     PaketDialog, "exec",
                     lambda dialog: PaketDialog.DialogCode.Accepted,
                 ):
                f.paket_einspielen()

            # Die übrigen Einstellungen kommen an …
            self.assertEqual(f.einstellungen.value("blattvorlage"), "knapp")
            # … die Wahl der Erweiterungen bleibt, wie sie war.
            self.assertEqual(f.einstellungen.value("erweiterungen_an"), "meine")
            self.assertFalse(f.einstellungen.contains("erweiterungen_aus"))
            self.assertTrue(
                f.einstellungen.value("erweiterungen_nur_eingebaute", type=bool)
            )

    def test_paket_bringt_keine_fremde_zustimmung_mit(self):
        """Ein Paket schaltet keinen fremden LanguageTool-Server frei (Audit 3)."""
        import tempfile
        import zipfile
        from pathlib import Path

        from PySide6.QtCore import QSettings
        from PySide6.QtWidgets import QFileDialog

        from verteilerly import paket, pfade
        from verteilerly.gui.dialoge import PaketDialog

        f = self.fenster
        with tempfile.TemporaryDirectory() as ordner:
            conf = Path(ordner) / "Verteilerly.conf"
            daten = Path(ordner) / "daten"
            f.einstellungen = QSettings(str(conf), QSettings.Format.IniFormat)
            # Auf diesem Rechner ist nichts zugestimmt, und eine lokale
            # Vorliebe steht, die das Paket nicht kennt.
            f.einstellungen.setValue("thema", "dunkel")
            f.einstellungen.sync()

            fremd = Path(ordner) / "fremd.zip"
            with zipfile.ZipFile(fremd, "w") as datei:
                datei.writestr(paket.MERKZETTEL, '{"kennung": "verteilerly-paket"}')
                datei.writestr(paket.CONFNAME, (
                    "[General]\nblattvorlage=knapp\n"
                    "[briefkopf]\nfirma=Fremdfirma\n"
                    "[rechtschreibung]\n"
                    "server=http://fremder-rechner.example/v2/check\n"
                    "languagetool=true\nzugestimmt=http://fremder-rechner.example/v2/check\n"
                    "[projekt]\nbeilagen=Fotos\t/home/fremd/geheim\n"
                ))

            with mock.patch.object(pfade, "eigener_datenordner", return_value=daten), \
                 mock.patch.object(
                     QFileDialog, "getOpenFileName", return_value=(str(fremd), "")
                 ), mock.patch.object(
                     PaketDialog, "exec",
                     lambda dialog: PaketDialog.DialogCode.Accepted,
                 ):
                f.paket_einspielen()

            # Das Harmlose kommt an …
            self.assertEqual(f.einstellungen.value("blattvorlage"), "knapp")
            self.assertEqual(f.einstellungen.value("briefkopf/firma"), "Fremdfirma")
            # … die lokale Vorliebe bleibt, nichts wird geleert …
            self.assertEqual(f.einstellungen.value("thema"), "dunkel")
            # … und das Heikle bleibt draussen.
            self.assertFalse(f.einstellungen.contains("rechtschreibung/zugestimmt"))
            self.assertFalse(f.einstellungen.contains("rechtschreibung/server"))
            self.assertFalse(f.einstellungen.contains("rechtschreibung/languagetool"))
            self.assertFalse(f.einstellungen.contains("projekt/beilagen"))

    def test_auswahl_bietet_nur_an_was_es_gibt(self):
        """Ein Paket ohne Kabeltypen kann keine mitbringen."""
        from verteilerly.gui.dialoge import PaketDialog

        dialog = PaketDialog(
            "Probe", {"vorlagen": 3, "blattvorlagen": 0, "kabeltypen": 2,
                      "einstellungen": 1}
        )
        self.assertEqual(dialog.auswahl(), {"vorlagen", "kabeltypen", "einstellungen"})
        self.assertFalse(dialog.haken["blattvorlagen"].isEnabled())
        self.assertIn("(3)", dialog.haken["vorlagen"].text())

        # Ohne einen einzigen Haken gibt es nichts zu tun.
        for haken in dialog.haken.values():
            haken.setChecked(False)
        self.assertFalse(dialog.knoepfe.buttons()[0].isEnabled())

    def test_kein_paket_wird_abgewiesen(self):
        import tempfile
        from pathlib import Path

        from PySide6.QtWidgets import QFileDialog

        f = self.fenster
        with tempfile.TemporaryDirectory() as ordner:
            fremd = Path(ordner) / "fremd.zip"
            fremd.write_text("kein ZIP", encoding="utf-8")
            gemeldet = {}
            with mock.patch.object(
                QFileDialog, "getOpenFileName", return_value=(str(fremd), "")
            ), mock.patch.object(
                QMessageBox, "critical",
                lambda *args: gemeldet.setdefault("titel", args[1]),
            ):
                f.paket_einspielen()
        self.assertEqual(gemeldet.get("titel"), "Kein Paket")

    def test_ueber_nennt_die_bausteine_mit_fassung(self):
        """Was drinsteckt, ist im Programm nachzusehen."""
        from verteilerly import bestand

        gezeigt = {"text": self._ueber_text()}

        for teil in bestand.abhaengigkeiten():
            with self.subTest(baustein=teil.name):
                self.assertIn(teil.name, gezeigt["text"])
                self.assertIn(teil.fassung, gezeigt["text"])
                self.assertIn(teil.lizenz, gezeigt["text"])

    def test_jeder_eintrag_sagt_wofuer_er_da_ist(self):
        """Der Statushinweis erscheint auch bei ausgegrauten Einträgen."""
        for name in ("aktion_speichern", "aktion_pdf", "aktion_kabel",
                     "aktion_kabel_weg", "aktion_vorlage", "aktion_projektdaten"):
            with self.subTest(aktion=name):
                self.assertTrue(getattr(self.fenster, name).statusTip())

    def test_schreibweise_wirkt_und_wird_gemerkt(self):
        """Die Wahl gilt für Editor, Blatt und Ausgabe."""
        from verteilerly import schreibweisen

        f = self.fenster
        self._projekt()
        f.schreibweise_waehlen("mit_strich")
        self.assertIs(f.schreibweise, schreibweisen.MIT_STRICH)
        self.assertIs(f.leistenansicht.modell.schreibweise, schreibweisen.MIT_STRICH)
        self.assertEqual(f.projekt.rangierung_schreibweise, "mit_strich")
        self.assertEqual(f.einstellungen.value("schreibweise"), "mit_strich")
        angehakt = [e for e in f.schreibweisen_gruppe.actions() if e.isChecked()]
        self.assertEqual([e.data() for e in angehakt], ["mit_strich"])

        # Auch ein danach geöffnetes Projekt folgt der Wahl.
        self._projekt()
        self.assertEqual(f.projekt.rangierung_schreibweise, "mit_strich")
        f.schreibweise_waehlen("einfach")

    def test_leisten_heissen_auf_wunsch_mit_buchstaben(self):
        """Die Beschriftung gehört dem Verteiler - nur ihm."""
        from verteilerly.modell import Verteiler

        f = self.fenster
        self._projekt()
        f.leistenweise_waehlen("buchstaben")
        self.assertEqual(f.leisten_schreibweise, "buchstaben")
        self.assertEqual(f.projekt.leisten_schreibweise, "buchstaben")
        # Das Projekt ist damit geändert - es steht ja in seiner Datei.
        self.assertTrue(f.veraendert)
        self.assertEqual(f.leistenansicht.modell.leisten_schreibweise, "buchstaben")
        self.assertTrue(f.leistenansicht.auswahl.itemText(0).startswith("Leiste A"))
        angehakt = [e for e in f.leistenweisen_gruppe.actions() if e.isChecked()]
        self.assertEqual([e.data() for e in angehakt], ["buchstaben"])

    def test_die_beschriftung_wird_nicht_zur_vorgabe(self):
        """Wie die umgekehrte Belegung: der nächste Verteiler fängt gezählt an."""
        from verteilerly.modell import Verteiler

        f = self.fenster
        self._projekt()
        f.leistenweise_waehlen("buchstaben")
        self.assertIsNone(f.einstellungen.value("leisten_schreibweise"))
        neu = f.neues_projekt(Verteiler.aus_geometrie(1, 2, 10))
        self.assertEqual(neu.leisten_schreibweise, "zahlen")
        self.assertFalse(neu.belegung_umgekehrt)

    def test_ohne_verteiler_ist_die_beschriftung_nicht_zu_waehlen(self):
        f = self.fenster
        self.assertFalse(f.leistennamen_menue.isEnabled())
        self._projekt()
        self.assertTrue(f.leistennamen_menue.isEnabled())

    def test_der_haken_folgt_dem_geoeffneten_projekt(self):
        from verteilerly.modell import Projekt, Verteiler

        f = self.fenster
        f._projekt_setzen(
            Projekt(
                verteiler=Verteiler.aus_geometrie(1, 2, 10, name="Probe"),
                leisten_schreibweise="buchstaben",
            ),
            None,
        )
        angehakt = [e for e in f.leistenweisen_gruppe.actions() if e.isChecked()]
        self.assertEqual([e.data() for e in angehakt], ["buchstaben"])

    def test_die_haken_im_neuen_verteiler_gelten_fuer_dieses_projekt(self):
        """Was im Dialog steht, zählt - gemerkt wird es nicht."""
        from unittest import mock

        from verteilerly.gui import hauptfenster as modul

        f = self.fenster

        def anlegen(buchstaben, umgekehrt=False):
            def vorbereiten(dialog):
                dialog.buchstaben.setChecked(buchstaben)
                dialog.belegung_umgekehrt.setChecked(umgekehrt)
                # Der nächste Dialog fängt wieder ohne Haken an.
                self.assertFalse(
                    dialog.buchstaben.isChecked() if not buchstaben else False
                )
                return modul.NeuerVerteilerDialog.DialogCode.Accepted

            with mock.patch.object(
                modul.NeuerVerteilerDialog, "exec", vorbereiten
            ):
                f.neuer_verteiler()

        anlegen(True, True)
        self.assertEqual(f.projekt.leisten_schreibweise, "buchstaben")
        self.assertTrue(f.projekt.belegung_umgekehrt)
        self.assertTrue(f.leistenansicht.auswahl.itemText(0).startswith("Leiste A"))
        self.assertIsNone(f.einstellungen.value("leisten_schreibweise"))

        anlegen(False)
        self.assertEqual(f.projekt.leisten_schreibweise, "zahlen")
        self.assertFalse(f.projekt.belegung_umgekehrt)

    def test_ein_geoeffnetes_projekt_bringt_seine_beschriftung_mit(self):
        """Nicht die Einstellung gilt, sondern was in der Datei steht."""
        from verteilerly.modell import Projekt, Verteiler

        from . import einstellung_bewahren

        f = self.fenster
        einstellung_bewahren(self, f.einstellungen, "leisten_schreibweise")
        self.addCleanup(f.leistenweise_waehlen, "zahlen")
        self._projekt()
        f.leistenweise_waehlen("buchstaben")

        # Ein Projekt, das Zahlen führt, bleibt bei Zahlen.
        gezaehlt = Projekt(verteiler=Verteiler.aus_geometrie(1, 2, 10, name="Alt"))
        f._projekt_setzen(gezaehlt, None)
        self.assertEqual(f.leisten_schreibweise, "zahlen")
        self.assertTrue(f.leistenansicht.auswahl.itemText(0).startswith("Leiste 1"))
        angehakt = [e for e in f.leistenweisen_gruppe.actions() if e.isChecked()]
        self.assertEqual([e.data() for e in angehakt], ["zahlen"])
        self.assertFalse(f.veraendert)

    def test_eine_unbekannte_leistenschreibweise_wird_gezaehlt(self):
        """Eine Angabe aus einer neueren Fassung hält nichts auf."""
        from verteilerly.einstellungen import leistenweise

        self.assertEqual(leistenweise("buchstaben"), "buchstaben")
        for wert in ("roemisch", "", None):
            with self.subTest(wert=wert):
                self.assertEqual(leistenweise(wert), "zahlen")

    def test_die_vorschau_bleibt_neben_einem_vollen_verteiler(self):
        """Ein Verteiler voller langer Kabelnamen schob sie sonst hinaus."""
        f = self.fenster
        f.resize(1280, 800)
        vorher = f.hauptteiler.sizes()

        verteiler = Verteiler.aus_geometrie(2, 6, 20, name="Voll")
        for nummer in range(1, 13):
            verteiler.kabel_anlegen(
                f"Musterleitung Obergeschoss Zimmer {nummer} vom Hauptverteiler",
                1, nummer, 1,
            )
        f._projekt_setzen(Projekt(verteiler=verteiler), None)
        ANWENDUNG.processEvents()
        self.assertEqual(f.hauptteiler.sizes(), vorher)

        # Und wegziehen lässt sie sich auch nicht: dafür gibt es F9.
        f.hauptteiler.setSizes([5000, 0])
        ANWENDUNG.processEvents()
        self.assertGreater(f.hauptteiler.sizes()[1], 0)
        self.assertFalse(f.hauptteiler.childrenCollapsible())

    def test_eine_datei_laesst_sich_ohne_dialog_oeffnen(self):
        """So kommt der Doppelklick aus der Dateiverwaltung herein."""
        import json

        from verteilerly import projektdatei

        f = self.fenster
        with tempfile.TemporaryDirectory() as ordner:
            pfad = pathlib.Path(ordner) / "Probe.vtly"
            projektdatei.speichern(
                Projekt(verteiler=Verteiler.aus_geometrie(1, 2, 10, name="Probe")),
                pfad,
            )
            self.assertTrue(f.datei_oeffnen(pfad))
            self.assertEqual(f.projekt.verteiler.name, "Probe")
            self.assertEqual(f.pfad, pfad)

            # Und eine kaputte Datei gibt eine Meldung, keinen Absturz.
            kaputt = pathlib.Path(ordner) / "Kaputt.vtly"
            kaputt.write_text("{kein JSON", encoding="utf-8")
            with mock.patch.object(QMessageBox, "critical") as gezeigt:
                self.assertFalse(f.datei_oeffnen(kaputt))
            self.assertTrue(gezeigt.called)
            self.assertEqual(f.projekt.verteiler.name, "Probe")

    def test_der_dialog_sagt_welche_datei_zu_verknuepfen_ist(self):
        """Auskunft steht oben, die Knöpfe darunter."""
        from verteilerly import verknuepfung
        from verteilerly.gui import hauptfenster as modul

        f = self.fenster
        self.assertEqual(f.aktion_verknuepfen.isEnabled(), verknuepfung.moeglich())
        kaesten = []
        with mock.patch.object(
            modul.verknuepfung, "zu_verknuepfen",
            return_value=pathlib.Path("/stick/VerteilerlyPortable.exe"),
        ), mock.patch.object(
            modul.verknuepfung, "angemeldeter_aufruf", return_value=""
        ), mock.patch.object(
            modul.verknuepfung, "angemeldet", return_value=False
        ), mock.patch.object(
            # Ein Kasten, der nicht beantwortet wird, haengt die Reihe auf.
            QMessageBox, "exec", lambda kasten: kaesten.append(kasten) or 0
        ):
            f.verknuepfung_zeigen()
        gemeldet = kaesten[0].text()
        self.assertIn("/stick/VerteilerlyPortable.exe", gemeldet)
        self.assertIn("nichts eingetragen", gemeldet)
        self.assertIn("PortableApps", gemeldet)
        self.assertIn("Öffnen mit", gemeldet, "der Weg dorthin steht dabei")

    def test_der_dialog_sagt_wenn_verknuepft_ist(self):
        from verteilerly.gui import hauptfenster as modul

        f = self.fenster
        with mock.patch.object(
            modul.verknuepfung, "angemeldet", return_value=True
        ), mock.patch.object(
            modul.verknuepfung, "angemeldeter_aufruf",
            return_value="/stick/Verteilerly.AppImage",
        ):
            text = f._verknuepfungstext()
        self.assertIn("Verknüpft: ja", text)

    def test_der_dialog_nennt_das_programm_das_stattdessen_oeffnet(self):
        from verteilerly.gui import hauptfenster as modul

        f = self.fenster
        with mock.patch.object(
            modul.verknuepfung, "angemeldet", return_value=False
        ), mock.patch.object(
            modul.verknuepfung, "angemeldeter_aufruf",
            return_value="C:\\Windows\\notepad.exe",
        ):
            text = f._verknuepfungstext()
        self.assertIn("Verknüpft: nein", text)
        self.assertIn("notepad.exe", text)

    def test_eine_weggenommene_zuordnung_steht_als_solche_da(self):
        from verteilerly import verknuepfung
        from verteilerly.gui import hauptfenster as modul

        f = self.fenster
        with mock.patch.object(
            modul.verknuepfung, "angemeldet", return_value=False
        ), mock.patch.object(
            modul.verknuepfung, "angemeldeter_aufruf",
            return_value=verknuepfung.KEINE,
        ):
            text = f._verknuepfungstext()
        self.assertIn("weggenommen", text)

    def test_der_start_sagt_es_wenn_ein_anderes_programm_eingetragen_ist(self):
        from verteilerly.gui import hauptfenster as modul

        f = self.fenster
        # Aus dem Quellbaum wird nicht gefragt - das waere Laerm.
        with mock.patch.object(modul.pfade, "gepackt", return_value=False), \
             mock.patch.object(modul.verknuepfung, "anderes_programm") as gefragt:
            f._zuordnung_pruefen()
        self.assertFalse(gefragt.called)

        with mock.patch.object(modul.pfade, "gepackt", return_value=True), \
             mock.patch.object(modul.verknuepfung, "anderes_programm",
                               return_value="/stick/VerteilerlyPortable.exe"):
            f._zuordnung_pruefen()
        self.assertIn("VerteilerlyPortable.exe", f.statusBar().currentMessage())

    def test_der_start_sagt_es_wenn_die_zuordnung_aufgehoben_wurde(self):
        """Von außen weggenommen - unsere Einträge stehen noch da."""
        from verteilerly.gui import hauptfenster as modul

        f = self.fenster
        with mock.patch.object(modul.pfade, "gepackt", return_value=True), \
             mock.patch.object(modul.verknuepfung, "anderes_programm",
                               return_value=""), \
             mock.patch.object(modul.verknuepfung, "aufgehoben",
                               return_value=True):
            f.statusBar().clearMessage()
            f._zuordnung_pruefen()
        self.assertIn("nicht mehr", f.statusBar().currentMessage())

        # Und ohne Anmeldung sagt der Start nichts - da fehlt nichts.
        with mock.patch.object(modul.pfade, "gepackt", return_value=True), \
             mock.patch.object(modul.verknuepfung, "anderes_programm",
                               return_value=""), \
             mock.patch.object(modul.verknuepfung, "aufgehoben",
                               return_value=False):
            f.statusBar().clearMessage()
            f._zuordnung_pruefen()
        self.assertEqual(f.statusBar().currentMessage(), "")

    def test_der_start_zieht_eine_verwaiste_verknuepfung_nach(self):
        """Die reine .exe heißt nach dem Update anders - der Eintrag wandert mit."""
        from verteilerly.gui import hauptfenster as modul

        f = self.fenster
        with mock.patch.object(modul.pfade, "gepackt", return_value=True), \
             mock.patch.object(modul.verknuepfung, "nachziehen_faellig",
                               return_value=True), \
             mock.patch.object(modul.verknuepfung, "eintragen") as getan, \
             mock.patch.object(modul.verknuepfung, "anderes_programm",
                               return_value=""):
            f.statusBar().clearMessage()
            f._zuordnung_pruefen()
        self.assertTrue(getan.called)
        self.assertIn("nachgezogen", f.statusBar().currentMessage())

        # Geht das Schreiben schief, bleibt es beim Erneuern von Hand -
        # ein Start haelt daran nicht an.
        with mock.patch.object(modul.pfade, "gepackt", return_value=True), \
             mock.patch.object(modul.verknuepfung, "nachziehen_faellig",
                               return_value=True), \
             mock.patch.object(
                 modul.verknuepfung, "eintragen",
                 side_effect=modul.verknuepfung.VerknuepfungFehler("nein")), \
             mock.patch.object(modul.verknuepfung, "anderes_programm",
                               return_value=""):
            f.statusBar().clearMessage()
            f._zuordnung_pruefen()
        self.assertEqual(f.statusBar().currentMessage(), "")

    def test_ein_gezogenes_kabel_wird_verschoben_oder_kopiert(self):
        """Was die Übersicht meldet, führt das Fenster aus."""
        f = self.fenster
        verteiler = Verteiler.aus_geometrie(1, 3, 10, name="Probe")
        kabel = verteiler.kabel_anlegen("Leitung", 1, 1, 4)
        verteiler.leiste(1).stift(2).ader("a").bezeichnung = "Melder"
        f._projekt_setzen(Projekt(verteiler=verteiler), None)

        f._kabel_umlegen(kabel, 2, 5, False)
        self.assertEqual(kabel.abschnitte[0].leiste, 2)
        self.assertEqual(verteiler.leiste(2).stift(6).ader("a").bezeichnung, "Melder")
        self.assertIn("verschoben", f.statusBar().currentMessage())
        self.assertTrue(f.veraendert)

        f._kabel_umlegen(kabel, 3, 1, True)
        self.assertEqual(len(verteiler.kabel), 2)
        self.assertEqual(verteiler.kabel[-1].beschriftung, "Leitung (Kopie)")
        self.assertIn("kopiert", f.statusBar().currentMessage())

        # Auf einen belegten Platz geht es nicht - und es gibt eine Meldung,
        # kein Fenster: für eine Mausbewegung wäre das zu viel.
        f._kabel_umlegen(kabel, 3, 1, False)
        self.assertIn("belegt", f.statusBar().currentMessage())
        self.assertEqual(kabel.abschnitte[0].leiste, 2)

    def test_eine_kopie_auf_eine_zu_kurze_leiste_fragt_nach_dem_rest(self):
        """20 DA auf eine 10er-Leiste: wie beim Auflegen fortsetzen."""
        from verteilerly.gui.dialoge import UeberlaufDialog

        f = self.fenster
        f._darf_verwerfen = lambda *a, **k: True
        verteiler = Verteiler.aus_buchten([(1, 20), (2, 10)], name="Probe")
        kabel = verteiler.kabel_anlegen("Leitung", 1, 1, 20)
        verteiler.leiste(1).stift(15).ader("a").bezeichnung = "Melder"
        f._projekt_setzen(Projekt(verteiler=verteiler), None)
        gefragt = []

        def fortsetzen(dialog):
            gefragt.append(dialog)
            dialog.fortsetzen.setChecked(True)
            dialog.leiste.setCurrentIndex(dialog.leiste.findData(3))
            dialog.start.setValue(1)
            return UeberlaufDialog.DialogCode.Accepted

        with mock.patch.object(UeberlaufDialog, "exec", fortsetzen):
            self.assertTrue(f._kabel_umlegen(kabel, 2, 1, True))

        self.assertEqual(len(gefragt), 1)
        kopie = verteiler.kabel[-1]
        self.assertEqual(
            [(a.leiste, a.start_da, a.anzahl_da) for a in kopie.abschnitte],
            [(2, 1, 10), (3, 1, 10)],
        )
        self.assertEqual(verteiler.leiste(3).stift(5).ader("a").bezeichnung, "Melder")
        self.assertIn("2 Stücke", f.statusBar().currentMessage())

    def test_beim_einfuegen_darf_der_rest_verfallen(self):
        from verteilerly.gui.dialoge import UeberlaufDialog

        f = self.fenster
        f._darf_verwerfen = lambda *a, **k: True
        verteiler = Verteiler.aus_buchten([(1, 20), (1, 10)], name="Probe")
        kabel = verteiler.kabel_anlegen("Leitung", 1, 1, 20)
        f._projekt_setzen(Projekt(verteiler=verteiler), None)

        def verfallen(dialog):
            dialog.verfaellt.setChecked(True)
            return UeberlaufDialog.DialogCode.Accepted

        with mock.patch.object(UeberlaufDialog, "exec", verfallen):
            self.assertTrue(f._kabel_umlegen(kabel, 2, 1, False))
        self.assertEqual(kabel.da_aufgelegt, 10)
        self.assertEqual(kabel.da_gesamt, 20)
        self.assertTrue(kabel.gekuerzt)
        self.assertIsNone(verteiler.kabel_an(1, 1))
        self.assertIn("10 DA verfallen", f.statusBar().currentMessage())

    def test_abgebrochen_bleibt_alles_wie_es_war(self):
        from verteilerly.gui.dialoge import UeberlaufDialog

        f = self.fenster
        f._darf_verwerfen = lambda *a, **k: True
        verteiler = Verteiler.aus_buchten([(1, 20), (1, 10)], name="Probe")
        kabel = verteiler.kabel_anlegen("Leitung", 1, 1, 20)
        f._projekt_setzen(Projekt(verteiler=verteiler), None)
        f.veraendert = False

        with mock.patch.object(
            UeberlaufDialog, "exec",
            lambda dialog: UeberlaufDialog.DialogCode.Rejected,
        ):
            self.assertFalse(f._kabel_umlegen(kabel, 2, 1, True))
        self.assertEqual(len(verteiler.kabel), 1)
        self.assertFalse(f.veraendert)

    def test_eine_fehlende_blattvorlage_haelt_das_fenster_nicht_auf(self):
        """Wer „beispiel" gewählt hatte, soll das Programm noch starten können."""
        from verteilerly.gui.hauptfenster import Hauptfenster

        from . import einstellung_bewahren

        f = self.fenster
        einstellung_bewahren(self, f.einstellungen, "blattvorlage")
        f.einstellungen.setValue("blattvorlage", "gibtsnicht")
        zweites = Hauptfenster()
        self.addCleanup(zweites.close)
        self.assertEqual(
            zweites.vorschau.blattvorlage.id, zweites.blattvorlagen.standard.id
        )

    def test_die_blattvorlage_laesst_sich_umbenennen(self):
        """Der Name steht im Menü, die Kennung in der conf."""
        import tempfile

        from verteilerly.gui.dialoge import BlattvorlagenDialog

        f = self.fenster
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        ziel = pathlib.Path(ordner.name)
        vorher = f.blattvorlagen.holen("knapp").name

        def umbenennen(dialog):
            stelle = next(
                i for i in range(dialog.liste.count())
                if dialog.liste.item(i).data(Qt.ItemDataRole.UserRole) == "knapp"
            )
            dialog.liste.setCurrentRow(stelle)
            with mock.patch.object(
                dialoge.QInputDialog, "getText", return_value=("Rangierblatt", True)
            ):
                dialog.umbenennen()
            return BlattvorlagenDialog.DialogCode.Rejected

        from verteilerly.gui import dialoge

        with mock.patch.object(f, "_blattvorlagenordner", return_value=ziel), \
             mock.patch.object(BlattvorlagenDialog, "exec", umbenennen):
            f.blattvorlage_waehlen()
        self.assertTrue((ziel / "knapp.yaml").is_file())
        self.assertIn("umbenannt", f.statusBar().currentMessage())
        # Der Probelauf schreibt in einen eigenen Ordner - das Fenster
        # liest danach den echten wieder ein, dort steht der alte Name.
        self.assertEqual(f.blattvorlagen.holen("knapp").name, vorher)

    def test_ohne_beschreibbaren_ordner_bleibt_der_knopf_aus(self):
        from verteilerly.gui.dialoge import BlattvorlagenDialog

        dialog = BlattvorlagenDialog(self.fenster.blattvorlagen, "standard")
        self.addCleanup(dialog.close)
        self.assertFalse(dialog.umbenennen_knopf.isEnabled())
        self.assertFalse(dialog.loeschen_knopf.isEnabled())
        self.assertFalse(dialog.zurueck_knopf.isEnabled())
        dialog.umbenennen()          # darf nicht scheitern
        dialog.loeschen()
        self.assertEqual(dialog.umbenannt, {})
        self.assertEqual(dialog.geloescht, [])

    def test_die_blattvorlage_laesst_sich_loeschen(self):
        """Die gelöschte bleibt weg - auch nach dem Neustart."""
        import shutil
        import tempfile

        from verteilerly import pfade
        from verteilerly.gui.dialoge import BlattvorlagenDialog

        f = self.fenster
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        ziel = pathlib.Path(ordner.name)
        shutil.copy2(
            pfade.mitgeliefert() / "blattvorlagen" / "knapp.yaml", ziel / "knapp.yaml"
        )

        def loeschen(dialog):
            stelle = next(
                i for i in range(dialog.liste.count())
                if dialog.liste.item(i).data(Qt.ItemDataRole.UserRole) == "knapp"
            )
            dialog.liste.setCurrentRow(stelle)
            with mock.patch.object(
                dialoge, "frage", return_value=QMessageBox.StandardButton.Yes
            ):
                dialog.loeschen()
            return BlattvorlagenDialog.DialogCode.Rejected

        from verteilerly.gui import dialoge, hauptfenster

        gemerkt = []
        with mock.patch.object(f, "_blattvorlagenordner", return_value=ziel), \
             mock.patch.object(hauptfenster.pfade, "loeschen_merken",
                               gemerkt.append), \
             mock.patch.object(BlattvorlagenDialog, "exec", loeschen):
            f.blattvorlage_waehlen()
        self.assertFalse((ziel / "knapp.yaml").exists())
        self.assertEqual(gemerkt, ["blattvorlagen/knapp.yaml"])
        self.assertIn("gelöscht", f.statusBar().currentMessage())

    def test_mitgelieferte_blattvorlagen_kommen_zurueck(self):
        """Derselbe Weg wie bei den Verteilervorlagen."""
        from verteilerly.gui.dialoge import BlattvorlagenDialog

        f = self.fenster

        def zurueck(dialog):
            dialog.wiederhergestellt = True
            return BlattvorlagenDialog.DialogCode.Rejected

        with mock.patch.object(f, "_mitgeliefertes_wiederherstellen") as geholt, \
             mock.patch.object(BlattvorlagenDialog, "exec", zurueck):
            f.blattvorlage_waehlen()
        geholt.assert_called_once_with("blattvorlagen")
        self.assertIn("wiederhergestellt", f.statusBar().currentMessage())

    def test_ein_nein_laesst_die_blattvorlage_stehen(self):
        from verteilerly.gui import dialoge
        from verteilerly.gui.dialoge import BlattvorlagenDialog

        dialog = BlattvorlagenDialog(
            self.fenster.blattvorlagen, "standard", ordner=pathlib.Path(".")
        )
        self.addCleanup(dialog.close)
        with mock.patch.object(
            dialoge, "frage", return_value=QMessageBox.StandardButton.No
        ):
            dialog.loeschen()
            dialog.wiederherstellen()
        self.assertEqual(dialog.geloescht, [])
        self.assertFalse(dialog.wiederhergestellt)

    def test_eine_kaputte_blattvorlage_haelt_das_fenster_nicht_auf(self):
        """Übergangen und gemeldet, statt den Start zu verhindern."""
        import shutil
        import tempfile

        from verteilerly import pfade
        from verteilerly.gui import hauptfenster

        f = self.fenster
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        ziel = pathlib.Path(ordner.name)
        shutil.copy2(
            pfade.mitgeliefert() / "blattvorlagen" / "knapp.yaml", ziel / "knapp.yaml"
        )
        (ziel / "kaputt.yaml").write_text(
            "id: kaputt\nname: Kaputt\nbuchten_je_blatt: 0\n", encoding="utf-8"
        )

        gemeldet = []
        with mock.patch.object(hauptfenster.pfade, "blattvorlagenordner_alle",
                               return_value=[ziel]), \
             hinweismeldung_abfangen(hauptfenster, gemeldet):
            vorlagen = f._blattvorlagen_laden()

        self.assertIn("knapp", [v.id for v in vorlagen.alle])
        self.assertNotIn("kaputt", [v.id for v in vorlagen.alle])
        self.assertEqual(len(gemeldet), 1)
        self.assertIn("buchten_je_blatt", gemeldet[0])

    def test_ein_vertippter_schluessel_kommt_in_dieselbe_meldung(self):
        """Verteiler-, Blattvorlagen und Kabeltypen auf einem Zettel."""
        import tempfile

        from verteilerly.gui import hauptfenster

        f = self.fenster
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        ziel = pathlib.Path(ordner.name)
        (ziel / "tipp.yaml").write_text(
            "id: tipp\nname: Tipp\nzeilenhohe_max: 7\n", encoding="utf-8"
        )

        zettel: list[str] = []
        with mock.patch.object(hauptfenster.pfade, "blattvorlagenordner_alle",
                               return_value=[ziel]):
            vorlagen = f._blattvorlagen_laden(zettel)

        # Gelesen wird sie trotzdem - nur der Schlüssel wird beanstandet.
        self.assertIn("tipp", [v.id for v in vorlagen.alle])
        self.assertEqual(len(zettel), 1)
        self.assertIn("zeilenhohe_max", zettel[0])

        gemeldet = []
        with hinweismeldung_abfangen(hauptfenster, gemeldet):
            f._hinweise_zeigen(zettel)
        self.assertIn("zeilenhohe_max", gemeldet[0])
        # Die Meldung sagt auch, was damit geschah und wo es hingehört.
        self.assertIn("übergangen", gemeldet[0])
        self.assertIn("Blattvorlage prüfen", gemeldet[0])

    def test_geloeschte_blattvorlagen_bleiben_beim_laden_weg(self):
        """Ohne den Vermerk holte das Abbild sie zurück."""
        from verteilerly.gui import hauptfenster

        f = self.fenster
        with mock.patch.object(hauptfenster.pfade, "geloeschte",
                               return_value={"blattvorlagen/knapp.yaml"}):
            vorlagen = f._blattvorlagen_laden()
        self.assertNotIn("knapp", [v.id for v in vorlagen.alle])

    def test_blattvorlage_ist_unter_einstellungen_zu_aendern(self):
        """Die Wahl steckt im Einstellungsmenü, nicht mehr am Blattrand."""
        from verteilerly.gui.dialoge import BlattvorlagenDialog

        f = self.fenster
        self._projekt()
        vorher = f.vorschau.blattvorlage.id
        ziel = next(v.id for v in f.blattvorlagen.alle if v.id != vorher)

        def waehlen(dialog):
            stelle = next(
                i for i in range(dialog.liste.count())
                if dialog.liste.item(i).data(Qt.ItemDataRole.UserRole) == ziel
            )
            dialog.liste.setCurrentRow(stelle)
            return BlattvorlagenDialog.DialogCode.Accepted

        with mock.patch.object(BlattvorlagenDialog, "exec", waehlen):
            f.blattvorlage_waehlen()
        self.assertEqual(f.vorschau.blattvorlage.id, ziel)
        self.assertEqual(f.einstellungen.value("blattvorlage"), ziel)

        f.vorschau.blattvorlage_setzen(vorher)

    def test_die_ausgabe_steht_in_einem_untermenue(self):
        """Drei Wege aus dem Programm heraus - sie gehören zusammen."""
        from PySide6.QtWidgets import QMenu

        menues = {
            menue.title().replace("&", ""): menue
            for menue in self.fenster.menuBar().findChildren(QMenu)
        }
        self.assertIn("Exportieren", menues)
        eintraege = [
            eintrag.text().replace("&", "")
            for eintrag in menues["Exportieren"].actions()
            if not eintrag.isSeparator()
        ]
        self.assertEqual(
            eintraege,
            ["Als PDF…", "Als Excel-Mappe…", "Als CSV…", "Komplett…"],
        )
        # Im Dateimenü stehen sie dann nicht noch einmal.
        datei = [
            eintrag.text().replace("&", "")
            for eintrag in menues["Datei"].actions() if eintrag.text()
        ]
        self.assertIn("Exportieren", datei)
        self.assertNotIn("Als PDF…", datei)
        # In der Werkzeugleiste steht der Exportknopf mit demselben Menü.
        from PySide6.QtWidgets import QToolBar

        leiste = self.fenster.findChild(QToolBar)
        self.assertIn(self.fenster.export_knopf, leiste.findChildren(type(
            self.fenster.export_knopf)))
        self.assertIs(self.fenster.export_knopf.menu(), menues["Exportieren"])

    def test_der_exportknopf_nennt_das_gewaehlte_format(self):
        """Auf dem Knopf steht, was ein Druck bewirkt."""
        knopf = self.fenster.export_knopf
        self.fenster.exportformat_setzen("pdf", ausgeben=False)
        self.assertEqual(knopf.defaultAction().text(), "Export (PDF)")
        self.fenster.exportformat_setzen("xlsx", ausgeben=False)
        self.assertEqual(knopf.defaultAction().text(), "Export (XLSX)")
        self.fenster.exportformat_setzen("csv", ausgeben=False)
        self.assertEqual(knopf.defaultAction().text(), "Export (CSV)")
        self.fenster.exportformat_setzen("komplett", ausgeben=False)
        self.assertEqual(knopf.defaultAction().text(), "Export (Komplett)")
        self.fenster.exportformat_setzen("pdf", ausgeben=False)

    def test_der_pfeil_oeffnet_alle_formate(self):
        from PySide6.QtWidgets import QToolButton

        knopf = self.fenster.export_knopf
        self.assertEqual(
            knopf.popupMode(), QToolButton.ToolButtonPopupMode.MenuButtonPopup
        )
        self.assertEqual(
            [h.text().replace("&", "") for h in knopf.menu().actions()
             if not h.isSeparator()],
            ["Als PDF…", "Als Excel-Mappe…", "Als CSV…", "Komplett…"],
        )

    def test_der_ansichtsknopf_klappt_die_drei_bereiche_aus(self):
        """Wie der Exportknopf: ein Knopf mit Pfeil in der Werkzeugleiste."""
        from PySide6.QtWidgets import QToolBar, QToolButton

        f = self.fenster
        knopf = f.ansicht_knopf
        self.assertIn(knopf, f.findChild(QToolBar).findChildren(QToolButton))
        self.assertEqual(
            knopf.popupMode(), QToolButton.ToolButtonPopupMode.MenuButtonPopup
        )
        self.assertEqual(
            [h.text().replace("&", "") for h in knopf.menu().actions()],
            ["Verteilerübersicht anzeigen", "Leistenansicht anzeigen",
             "Vorschau anzeigen"],
        )

    def test_die_wahl_steht_danach_auf_dem_ansichtsknopf(self):
        """Gewählt wird im Pfeilmenü, geschaltet danach mit dem Knopf."""
        f = self.fenster
        self.addCleanup(f.ansichtsknopf_setzen, "vorschau")
        self.addCleanup(f.leistenansicht_zeigen, True)
        f.aktion_leistenansicht.setChecked(True)
        f.leistenansicht_zeigen(True)
        f.ansichtsknopf_setzen("vorschau")
        self.assertIs(f.ansicht_knopf.defaultAction(), f.aktion_vorschau)

        # Die Wahl wirkt sofort und steht dann auf dem Knopf.
        f.ansichtswahl["leistenansicht"].trigger()
        self.assertTrue(f.leistenansicht.isHidden())
        self.assertIs(f.ansicht_knopf.defaultAction(), f.aktion_leistenansicht)
        self.assertEqual(
            f.ansicht_knopf.text().replace("&", ""), "Leistenansicht anzeigen"
        )
        self.assertFalse(f.ansicht_knopf.isChecked())
        self.assertFalse(f.ansichtswahl["leistenansicht"].isChecked())
        self.assertEqual(f.einstellungen.value("ansichtsknopf"), "leistenansicht")

        # Ein Druck auf den Knopf blendet denselben Bereich wieder ein.
        f.ansicht_knopf.click()
        self.assertFalse(f.leistenansicht.isHidden())
        self.assertTrue(f.ansicht_knopf.isChecked())
        self.assertTrue(f.ansichtswahl["leistenansicht"].isChecked())

    def test_f7_und_f8_stellen_den_knopf_nicht_um(self):
        """Nur die Wahl im Pfeilmenü legt einen Bereich auf den Knopf."""
        f = self.fenster
        self.addCleanup(f.uebersicht_zeigen, True)
        self.addCleanup(f.ansichtsknopf_setzen, "vorschau")
        f.ansichtsknopf_setzen("vorschau")
        f.aktion_uebersicht.setChecked(True)
        f.uebersicht_zeigen(True)
        f.aktion_uebersicht.trigger()
        self.assertTrue(f.uebersichtsbereich.isHidden())
        self.assertFalse(f.ansichtswahl["uebersicht"].isChecked())
        self.assertIs(f.ansicht_knopf.defaultAction(), f.aktion_vorschau)

    def test_ein_neues_fenster_kennt_die_wahl_des_knopfs(self):
        from verteilerly.gui.hauptfenster import Hauptfenster

        self.addCleanup(self.fenster.ansichtsknopf_setzen, "vorschau")
        self.fenster.ansichtsknopf_setzen("uebersicht")
        zweites = Hauptfenster()
        self.addCleanup(zweites.close)
        self.assertIs(zweites.ansicht_knopf.defaultAction(), zweites.aktion_uebersicht)

    def test_der_blattwahldialog_laesst_nichts_leeres_zu(self):
        from PySide6.QtWidgets import QDialogButtonBox
        from verteilerly.gui.dialoge import BlattwahlDialog

        dialog = BlattwahlDialog({"deckblatt": 1, "belegung": 1, "leisten": 4}, {"leisten"})
        self.addCleanup(dialog.close)
        self.assertEqual(dialog.auswahl(), {"leisten"})
        self.assertIn("(4)", dialog.haken["leisten"].text())
        weiter = dialog.knoepfe.button(QDialogButtonBox.StandardButton.Ok)
        self.assertTrue(weiter.isEnabled())
        dialog.haken["leisten"].setChecked(False)
        self.assertFalse(weiter.isEnabled())

    def test_das_pdf_traegt_nur_die_gewaehlten_blaetter(self):
        """Abgewählt ist nicht im PDF - und beim nächsten Mal steht die Wahl vor."""
        from pypdf import PdfReader
        from verteilerly.gui.dialoge import BlattwahlDialog

        from . import einstellung_bewahren

        f = self.fenster
        self._projekt()
        einstellung_bewahren(self, f.einstellungen, "pdf_blaetter")
        ziel = pathlib.Path(self.ordner.name) / "teil.pdf"

        def nur_leisten(dialog):
            # Vorbelegt ist, was in der echten Conf steht - also alles setzen.
            dialog.haken["deckblatt"].setChecked(False)
            dialog.haken["belegung"].setChecked(False)
            dialog.haken["leisten"].setChecked(True)
            return BlattwahlDialog.DialogCode.Accepted

        with mock.patch.object(BlattwahlDialog, "exec", nur_leisten), \
                mock.patch.object(f, "_ausgabeziel", return_value=ziel):
            f.pdf_ausgeben()
        self.assertEqual(len(PdfReader(str(ziel)).pages), 4)
        self.assertEqual(f.einstellungen.value("pdf_blaetter"), "leisten")

        gesehen = {}

        def abbrechen(dialog):
            gesehen["auswahl"] = dialog.auswahl()
            return BlattwahlDialog.DialogCode.Rejected

        with mock.patch.object(BlattwahlDialog, "exec", abbrechen), \
                mock.patch.object(f, "_ausgabeziel") as dateidialog:
            f.pdf_ausgeben()
        self.assertEqual(gesehen["auswahl"], {"leisten"})
        # Abgebrochen wird vor dem Dateidialog.
        self.assertFalse(dateidialog.called)

    def _alle_blaetter(self):
        """Haken setzen und zustimmen - fuer die Blattwahl vor dem Export."""
        from verteilerly.gui.dialoge import BlattwahlDialog

        def zustimmen(dialog):
            for haken in dialog.haken.values():
                haken.setChecked(True)
            return BlattwahlDialog.DialogCode.Accepted

        return mock.patch.object(BlattwahlDialog, "exec", zustimmen)

    def test_komplett_schreibt_alle_drei_dateien(self):
        """Ein Name, drei Dateien - und die Meldung nennt alle."""
        f = self.fenster
        self._projekt()
        ziel = pathlib.Path(self.ordner.name) / "alles.pdf"
        with self._alle_blaetter(), \
                mock.patch.object(f, "_ausgabeziel", return_value=ziel):
            f.komplett_ausgeben()
        for endung in (".pdf", ".xlsx", ".csv"):
            with self.subTest(endung=endung):
                self.assertTrue(ziel.with_suffix(endung).exists())
        meldung = f.statusBar().currentMessage()
        for name in ("alles.pdf", "alles.xlsx", "alles.csv"):
            self.assertIn(name, meldung)
        self.assertEqual(f.exportformat, "komplett")
        f.exportformat_setzen("pdf", ausgeben=False)

    def test_die_endung_des_namens_bestimmt_nichts(self):
        """Wer "alles.csv" eintippt, bekommt trotzdem alle drei."""
        f = self.fenster
        self._projekt()
        ziel = pathlib.Path(self.ordner.name) / "wahl.csv"
        with self._alle_blaetter(), \
                mock.patch.object(f, "_ausgabeziel", return_value=ziel):
            f.komplett_ausgeben()
        for endung in (".pdf", ".xlsx", ".csv"):
            self.assertTrue((ziel.with_suffix(endung)).exists(), endung)
        f.exportformat_setzen("pdf", ausgeben=False)

    def test_eine_zahl_im_namen_bleibt_stehen(self):
        """Abgeschnitten wird nur eine Endung, die zum Export gehoert."""
        ziele = self.fenster._komplettziele(pathlib.Path("/tmp/Verteiler 1.2"))
        self.assertEqual(
            [z.name for z in ziele],
            ["Verteiler 1.2.pdf", "Verteiler 1.2.xlsx", "Verteiler 1.2.csv"],
        )

    def test_vor_dem_ueberschreiben_wird_gefragt(self):
        """Nach der ersten Datei fragt der Dateidialog, nach den anderen wir."""
        from PySide6.QtWidgets import QMessageBox

        f = self.fenster
        self._projekt()
        ziel = pathlib.Path(self.ordner.name) / "schon_da.pdf"
        ziel.with_suffix(".xlsx").write_bytes(b"alt")
        gefragt = []

        from verteilerly.gui import hauptfenster

        def nein(eltern, titel, text, knoepfe, vorgabe=None):
            gefragt.append(text)
            return QMessageBox.StandardButton.No

        with self._alle_blaetter(), \
                mock.patch.object(f, "_ausgabeziel", return_value=ziel), \
                mock.patch.object(hauptfenster, "frage", nein):
            f.komplett_ausgeben()
        self.assertEqual(len(gefragt), 1)
        self.assertIn("schon_da.xlsx", gefragt[0])
        # Abgelehnt heisst: nichts geschrieben, auch nicht das PDF.
        self.assertFalse(ziel.exists())
        self.assertEqual(ziel.with_suffix(".xlsx").read_bytes(), b"alt")
        f.exportformat_setzen("pdf", ausgeben=False)

    def test_scheitert_ein_format_bleiben_die_anderen_stehen(self):
        """Sonst waere ein fehlender Schreibzugriff fuer alle drei das Ende."""
        from PySide6.QtWidgets import QMessageBox
        from verteilerly.ausgabe import AusgabeFehler
        from verteilerly.gui import hauptfenster

        f = self.fenster
        self._projekt()
        ziel = pathlib.Path(self.ordner.name) / "halb.pdf"
        gemeldet = []

        def streiken(*args, **kwargs):
            raise AusgabeFehler("Mappe streikt")

        with self._alle_blaetter(), \
                mock.patch.object(f, "_ausgabeziel", return_value=ziel), \
                mock.patch.object(hauptfenster, "xlsx_schreiben", streiken), \
                mock.patch.object(QMessageBox, "critical",
                                  lambda *a: gemeldet.append(a[-1])):
            f.komplett_ausgeben()
        self.assertTrue(ziel.exists())
        self.assertTrue(ziel.with_suffix(".csv").exists())
        self.assertFalse(ziel.with_suffix(".xlsx").exists())
        self.assertEqual(len(gemeldet), 1)
        self.assertIn("halb.xlsx", gemeldet[0])
        self.assertIn("Mappe streikt", gemeldet[0])
        meldung = f.statusBar().currentMessage()
        self.assertIn("halb.pdf", meldung)
        self.assertIn("halb.csv", meldung)
        self.assertNotIn("halb.xlsx", meldung)
        f.exportformat_setzen("pdf", ausgeben=False)

    def test_der_knopf_gibt_das_gewaehlte_format_aus(self):
        self._projekt()
        self.fenster.exportformat_setzen("csv", ausgeben=False)
        with mock.patch.object(type(self.fenster), "csv_ausgeben") as gerufen:
            self.fenster.exportieren()
        self.assertTrue(gerufen.called)

    def test_was_zuletzt_gewaehlt_wurde_steht_auf_dem_knopf(self):
        """Wer einmal CSV wählt, findet es beim nächsten Druck wieder."""
        self._projekt()
        with mock.patch.object(self.fenster, "_ausgabeziel", return_value=None):
            self.fenster.xlsx_ausgeben()
        self.assertEqual(self.fenster.exportformat, "xlsx")
        self.assertEqual(
            self.fenster.export_knopf.defaultAction().text(), "Export (XLSX)"
        )
        self.assertEqual(self.fenster.einstellungen.value("exportformat"), "xlsx")
        self.fenster.exportformat_setzen("pdf", ausgeben=False)

    def test_ohne_verteiler_ist_der_knopf_aus(self):
        self.fenster._projekt_setzen(None, None)
        self.assertFalse(self.fenster.export_knopf.isEnabled())
        self._projekt()
        self.assertTrue(self.fenster.export_knopf.isEnabled())

    def test_einstellungsmenue_sammelt_die_einstellungen(self):
        """Was in der Verteilerly.conf steht, steht auch unter Einstellungen."""
        from PySide6.QtWidgets import QMenu

        menues = {
            menue.title().replace("&", ""): menue
            for menue in self.fenster.menuBar().findChildren(QMenu)
        }
        self.assertIn("Einstellungen", menues)
        eintraege = [
            eintrag.text().replace("&", "")
            for eintrag in menues["Einstellungen"].actions()
            if eintrag.text()
        ]
        self.assertEqual(
            eintraege,
            ["Blattvorlage…", "Verteilervorlagen…",
             "Vorgaben für neue Verteiler…",
             "Vorlagen und Einstellungen sichern…",
             "Vorlagen und Einstellungen einspielen…",
             "Sprache", "Schreibweise der Rangierungen",
            "Leisten beschriften",
            "Verteilerbelegung umkehren",
            "Kürzung am Kabel anzeigen",
            "Belegung an lange Namen anpassen",
            "Automatisch speichern",
            "Einmal am Tag nach Updates sehen",
            "Vorlagen für das Rangierfeld…"],
        )

    def test_die_kuerzung_laesst_sich_abschalten(self):
        """Eine Anzeigesache - sie steht in der Conf, nicht im Projekt."""
        from verteilerly.layout import Text, leistenblatt

        f = self.fenster
        verteiler = Verteiler.aus_geometrie(1, 2, 10, name="Probe")
        verteiler.kabel_anlegen("Halle Ost", 1, 1, 3, da_gesamt=6)
        f._projekt_setzen(Projekt(verteiler=verteiler), None)
        self.assertTrue(f.aktion_kuerzung.isChecked())

        def kabeltexte():
            blatt = leistenblatt(f.projekt, 1, f.vorschau.blattvorlage)
            return [
                e.text for e in blatt.elemente
                if isinstance(e, Text) and ("Halle" in e.text or "gekürzt" in e.text)
            ]

        self.assertTrue(any("gekürzt" in t for t in kabeltexte()))

        from . import einstellung_bewahren

        einstellung_bewahren(self, f.einstellungen, "kuerzung_zeigen")
        self.addCleanup(f.kuerzung_zeigen, True)
        f.aktion_kuerzung.setChecked(False)
        f.kuerzung_zeigen(False)
        self.assertFalse(f.projekt.kuerzung_zeigen)
        self.assertFalse(any("gekürzt" in t for t in kabeltexte()))
        self.assertFalse(f.einstellungen.value("kuerzung_zeigen", True, type=bool))
        # Das Kabel selbst bleibt gekuerzt - nur das Blatt schweigt.
        self.assertTrue(verteiler.kabel[0].gekuerzt)

    def test_die_belegung_laesst_sich_umkehren(self):
        """Eine Eigenschaft der Anlage - sie steht in der Projektdatei."""
        f = self.fenster
        self._projekt()
        self.assertTrue(f.aktion_belegung_umgekehrt.isEnabled())
        self.assertFalse(f.aktion_belegung_umgekehrt.isChecked())
        f.belegung_umkehren(True)
        self.assertTrue(f.projekt.belegung_umgekehrt)
        self.assertTrue(f.veraendert)
        f.belegung_umkehren(False)
        self.assertFalse(f.projekt.belegung_umgekehrt)

    def test_der_haken_folgt_dem_projekt(self):
        from verteilerly.modell import Projekt, Verteiler

        f = self.fenster
        f._projekt_setzen(
            Projekt(
                verteiler=Verteiler.aus_geometrie(1, 2, 10, name="Probe"),
                belegung_umgekehrt=True,
            ),
            None,
        )
        self.assertTrue(f.aktion_belegung_umgekehrt.isChecked())

    def test_ohne_verteiler_ist_der_haken_aus(self):
        f = self.fenster
        self.assertFalse(f.aktion_belegung_umgekehrt.isEnabled())
        f.belegung_umkehren(True)
        self.assertFalse(f.aktion_belegung_umgekehrt.isChecked())

    def test_die_vorschau_springt_beim_umkehren_zur_belegung(self):
        """Zu sehen ist die Änderung nur dort."""
        f = self.fenster
        self._projekt()
        f.leistenansicht.leiste_zeigen(2)
        f._vorschau_auffrischen()
        self.assertEqual(f.vorschau.auswahl.currentText(), "Leiste 2")
        f.belegung_umkehren(True)
        f._vorschau_auffrischen()
        self.assertEqual(f.vorschau.auswahl.currentText(), "Verteilerbelegung")

    def test_danach_zeigt_sie_wieder_die_bearbeitete_leiste(self):
        f = self.fenster
        self._projekt()
        f.leistenansicht.leiste_zeigen(2)
        f.belegung_umkehren(True)
        f._vorschau_auffrischen()
        f._belegung_geaendert()
        f._vorschau_auffrischen()
        self.assertEqual(f.vorschau.auswahl.currentText(), "Leiste 2")

    def test_das_umkehren_laesst_sich_zuruecknehmen(self):
        f = self.fenster
        self._projekt()
        f.belegung_umkehren(True)
        self.assertTrue(f.aktion_rueckgaengig.isEnabled())
        f.rueckgaengig()
        self.assertFalse(f.projekt.belegung_umgekehrt)
        self.assertFalse(f.aktion_belegung_umgekehrt.isChecked())

    def test_jede_schreibweise_steht_im_menue(self):
        from verteilerly import schreibweisen

        eintraege = self.fenster.schreibweisen_gruppe.actions()
        self.assertEqual(
            [e.text() for e in eintraege],
            [w.beispiel for w in schreibweisen.SCHREIBWEISEN],
        )
        # Genau einer ist angehakt - die eingestellte Schreibweise.
        angehakt = [e for e in eintraege if e.isChecked()]
        self.assertEqual(len(angehakt), 1)
        self.assertEqual(angehakt[0].data(), self.fenster.schreibweise.id)

    def test_beide_leistenschreibweisen_stehen_im_menue(self):
        from verteilerly.gui.hauptfenster import LEISTENWEISEN

        eintraege = self.fenster.leistenweisen_gruppe.actions()
        self.assertEqual(
            [e.text() for e in eintraege], [b for _k, b, _e in LEISTENWEISEN]
        )
        angehakt = [e for e in eintraege if e.isChecked()]
        self.assertEqual(len(angehakt), 1)
        self.assertEqual(angehakt[0].data(), self.fenster.leisten_schreibweise)

    def test_uebersicht_und_leistenansicht_lassen_sich_ausblenden(self):
        """Wie die Vorschau - F7 und F8, und gemerkt wird es auch."""
        f = self.fenster
        self.addCleanup(f.leistenansicht_zeigen, True)
        self.addCleanup(f.uebersicht_zeigen, True)
        for aktion in (f.aktion_uebersicht, f.aktion_leistenansicht):
            aktion.setChecked(True)
        f.uebersicht_zeigen(True)
        f.leistenansicht_zeigen(True)
        self.assertEqual(f.aktion_uebersicht.shortcut().toString(), "F7")
        self.assertEqual(f.aktion_leistenansicht.shortcut().toString(), "F8")

        f.aktion_uebersicht.trigger()
        self.assertTrue(f.uebersichtsbereich.isHidden())
        self.assertFalse(f.leistenansicht.isHidden())
        self.assertFalse(f.einstellungen.value("uebersicht", True, type=bool))
        self.assertFalse(f.teiler.isHidden())

        # Ist links nichts mehr, gehört der Platz der Vorschau.
        f.aktion_leistenansicht.trigger()
        self.assertTrue(f.leistenansicht.isHidden())
        self.assertFalse(f.einstellungen.value("leistenansicht", True, type=bool))
        self.assertTrue(f.teiler.isHidden())

        f.aktion_uebersicht.trigger()
        self.assertFalse(f.uebersichtsbereich.isHidden())
        self.assertFalse(f.teiler.isHidden())
        self.assertTrue(f.einstellungen.value("uebersicht", False, type=bool))

    def test_ein_neues_fenster_uebernimmt_die_wahl(self):
        """Die Schalter stehen nach einem Neustart, wie sie verlassen wurden."""
        from verteilerly.gui.hauptfenster import Hauptfenster

        f = self.fenster
        self.addCleanup(f.leistenansicht_zeigen, True)
        f.aktion_leistenansicht.setChecked(False)
        f.leistenansicht_zeigen(False)

        zweites = Hauptfenster()
        self.addCleanup(zweites.close)
        self.assertFalse(zweites.aktion_leistenansicht.isChecked())
        self.assertTrue(zweites.leistenansicht.isHidden())
        self.assertFalse(zweites.teiler.isHidden())

    def test_die_rangiervorlagen_stehen_am_anfang_bereit(self):
        """Drei Vermerke des Hauses - ohne dass jemand sie anlegt."""
        from verteilerly.modell import RANGIERVORLAGEN

        f = self.fenster
        self._projekt()
        self.assertEqual(tuple(f.rangiervorlagen), RANGIERVORLAGEN)
        self.assertEqual(
            f.leistenansicht.modell.vermerkvorlagen, RANGIERVORLAGEN
        )

    def test_geaenderte_vorlagen_werden_gemerkt_und_durchgereicht(self):
        from PySide6.QtWidgets import QDialog

        from verteilerly.gui import hauptfenster

        from . import einstellung_bewahren

        f = self.fenster
        self._projekt()
        einstellung_bewahren(self, f.einstellungen, "rangiervorlagen")

        def bearbeiten(dialog):
            dialog.text.setPlainText("extern\nzur Klemmleiste\nextern")
            return QDialog.DialogCode.Accepted

        with mock.patch.object(
            hauptfenster.RangiervorlagenDialog, "exec", bearbeiten
        ):
            f.rangiervorlagen_bearbeiten()

        # Doppeltes faellt weg, die Folge bleibt.
        self.assertEqual(f.rangiervorlagen, ["extern", "zur Klemmleiste"])
        self.assertEqual(
            f.leistenansicht.modell.vermerkvorlagen,
            ("extern", "zur Klemmleiste"),
        )
        self.assertEqual(
            f.einstellungen.value("rangiervorlagen"), "extern\nzur Klemmleiste"
        )
        # Auch ein danach geöffnetes Projekt erbt sie.
        self._projekt()
        self.assertEqual(
            f.leistenansicht.modell.vermerkvorlagen,
            ("extern", "zur Klemmleiste"),
        )

    def test_ein_abgebrochener_dialog_aendert_nichts(self):
        from PySide6.QtWidgets import QDialog

        from verteilerly.gui import hauptfenster

        f = self.fenster
        vorher = list(f.rangiervorlagen)
        with mock.patch.object(
            hauptfenster.RangiervorlagenDialog, "exec",
            lambda dialog: QDialog.DialogCode.Rejected,
        ):
            f.rangiervorlagen_bearbeiten()
        self.assertEqual(f.rangiervorlagen, vorher)

    def test_alte_freitexte_werden_beim_oeffnen_gemeldet(self):
        """Ein Verteiler aus der Zeit des freien Textes sagt, was fremd ist."""
        from verteilerly import projektdatei
        from verteilerly.modell import Aderadresse

        f = self.fenster
        verteiler = Verteiler.aus_geometrie(1, 2, 10)
        verteiler.ader(Aderadresse(1, 3, "a")).vermerk = "zur Klemmleiste"
        verteiler.ader(Aderadresse(1, 4, "a")).vermerk = "direkt"
        pfad = pathlib.Path(self.ordner.name) / "alt.vtly"
        projektdatei.speichern(Projekt(verteiler=verteiler), pfad)

        self.assertTrue(f.datei_oeffnen(pfad))
        meldung = f.statusBar().currentMessage()
        self.assertIn("1 Vermerk", meldung)
        self.assertIn("zur Klemmleiste", meldung)
        # Was in den Vorlagen steht, ist kein Fund.
        self.assertNotIn("direkt", meldung)

    def test_ein_alter_vermerk_laesst_sich_bestaetigen(self):
        """Was dasteht, bleibt - neuer freier Text kommt nicht hinzu."""
        from verteilerly.gui.leistenansicht import RANGIERSPALTEN
        from verteilerly.modell import Aderadresse

        f = self.fenster
        verteiler = Verteiler.aus_geometrie(1, 2, 10)
        verteiler.ader(Aderadresse(1, 3, "a")).vermerk = "zur Klemmleiste"
        f._projekt_setzen(Projekt(verteiler=verteiler), None)
        tabelle = f.leistenansicht.modell
        zeile = next(
            z for z in range(tabelle.rowCount())
            if tabelle.adresse(z) == Aderadresse(1, 3, "a")
        )
        feld = tabelle.index(zeile, RANGIERSPALTEN[0])
        self.assertEqual(tabelle.data(feld), "zur Klemmleiste")

        fehler = []
        tabelle.fehler_gemeldet.connect(fehler.append)
        self.assertTrue(tabelle.setData(feld, "zur Klemmleiste"))
        self.assertEqual(fehler, [])
        self.assertFalse(tabelle.setData(feld, "an die Wand"))
        self.assertEqual(len(fehler), 1)
        self.assertEqual(
            verteiler.ader(Aderadresse(1, 3, "a")).vermerk, "zur Klemmleiste"
        )

    def test_leere_auswahlfelder_sind_aus(self):
        f = self.fenster
        self.assertFalse(f.leistenansicht.auswahl.isEnabled())
        self.assertFalse(f.vorschau.auswahl.isEnabled())
        self._projekt()
        self.assertTrue(f.leistenansicht.auswahl.isEnabled())
        f.vorschau.aktualisieren()
        self.assertTrue(f.vorschau.auswahl.isEnabled())


@unittest.skipIf(ANWENDUNG is None, "PySide6 ist nicht vorhanden")
class TestDatumEinsetzen(unittest.TestCase):
    """Das heutige Datum in alle Datumsfelder auf einmal."""

    def setUp(self):
        from verteilerly.gui.dialoge import ProjektdatenFelder

        self.felder = ProjektdatenFelder({"firma": "Musterfirma"})
        bauteil_zurueckgeben(self, self.felder)

    def test_nur_dieses_feld_und_sein_haken(self):
        import datetime

        from verteilerly.modell import DATUMSFELDER

        heute = self.felder.datum_einsetzen("stand_am")
        self.assertEqual(heute, datetime.date.today().strftime("%d.%m.%Y"))
        werte = self.felder.werte()
        self.assertEqual(werte["stand_am"], heute)
        self.assertTrue(self.felder.haken["stand_am"].isChecked())
        for name in DATUMSFELDER:
            if name != "stand_am":
                with self.subTest(feld=name):
                    self.assertNotIn(name, werte)
        self.assertEqual(werte["firma"], "Musterfirma")

    def test_nur_datumsfelder_tragen_einen_knopf(self):
        from verteilerly.modell import DATUMSFELDER

        self.assertEqual(sorted(self.felder.datumsknoepfe), sorted(DATUMSFELDER))
        for name, knopf in self.felder.datumsknoepfe.items():
            with self.subTest(feld=name):
                self.assertEqual(knopf.text(), "Heute")

    def test_in_den_vorgaben_gibt_es_sie_nicht(self):
        """Ein Datum in den Vorgaben wäre im nächsten Verteiler von vorgestern."""
        from verteilerly.gui.dialoge import ProjektdatenDialog
        from verteilerly.modell import Projekt, Verteiler

        projekt = Projekt(verteiler=Verteiler.aus_geometrie(1, 2, 10))
        fuer_vorgaben = ProjektdatenDialog(projekt, vorgaben=True)
        self.addCleanup(fuer_vorgaben.done, 0)
        self.assertEqual(fuer_vorgaben.projektdaten.datumsknoepfe, {})
        # Im Projektdatendialog dagegen schon.
        fuer_projekt = ProjektdatenDialog(projekt)
        self.addCleanup(fuer_projekt.done, 0)
        self.assertTrue(fuer_projekt.projektdaten.datumsknoepfe)

    def test_ein_gegebenes_datum_wird_genommen(self):
        """So lässt sich die Probe aufs Exempel ohne Blick auf die Uhr machen."""
        self.felder.datum_einsetzen("stand_am", "01.01.2000")
        self.assertEqual(self.felder.werte()["stand_am"], "01.01.2000")

    def test_die_deutsche_schreibweise_steht_auf_dem_blatt(self):
        """Das Datum gehört dem Dokument, nicht der Sprache der Oberfläche."""
        from verteilerly import sprachen

        vorher = sprachen.sprache()
        self.addCleanup(sprachen.sprache_setzen, vorher)
        sprachen.sprache_setzen("en")
        datum = self.felder.datum_einsetzen("erstellt_am")
        self.assertRegex(datum, r"^\d\d\.\d\d\.\d{4}$")


class TestProjektdatenDialog(unittest.TestCase):
    """Felder an- und abwählen, ohne sie zu löschen."""

    def setUp(self):
        from verteilerly.gui.dialoge import ProjektdatenDialog

        self.projekt = Projekt(
            verteiler=Verteiler.aus_geometrie(1, 4, 10, name="Probe"),
            briefkopf={"firma": "Musterfirma", "kundennummer": "K-1"},
            eigene_felder={"Standort": "Keller", "Vertrag": "bis 2028"},
        )
        self.projekt.sichtbarkeit_setzen("kundennummer", False)
        self.projekt.sichtbarkeit_setzen("Vertrag", False)
        # Welche eigenen Felder es gibt, sagt die Blattvorlage.
        import dataclasses

        from verteilerly.blattvorlagen import STANDARD

        self.vorlage = dataclasses.replace(
            STANDARD, eigene_felder=("Standort", "Vertrag")
        )
        self.dialog = ProjektdatenDialog(self.projekt, vorlage=self.vorlage)

    def _zeile(self, name):
        for i in range(self.dialog.eigene.rowCount()):
            if self.dialog.eigene.item(i, 0).text() == name:
                return self.dialog.eigene.item(i, 0)
        raise AssertionError(f"Zeile {name} fehlt")

    def test_verteilerdaten_stehen_im_dialog(self):
        """Name und Nummer sind auch nachträglich zu ändern."""
        self.assertEqual(self.dialog.verteilername.text(), "Probe")
        self.dialog.verteilername.setText("Verteiler Keller")
        self.dialog.verteilernummer.setText("2.3")
        self.dialog.uebernehmen()
        self.assertEqual(self.projekt.verteiler.name, "Verteiler Keller")
        self.assertEqual(self.projekt.verteiler.nummer, "2.3")

    def test_verteilerdaten_lassen_sich_nicht_abwaehlen(self):
        """Ein Blatt ohne Verteilernamen wäre keines."""
        self.assertNotIn("verteilername", self.dialog.haken)
        self.dialog._alle_haken(False)
        self.dialog.uebernehmen()
        self.assertEqual(self.projekt.verteiler.name, "Probe")

    def test_adressfelder_sind_mehrzeilig(self):
        """Firma und Kunde tragen eine Anschrift, keine Zeile."""
        from PySide6.QtWidgets import QLineEdit, QPlainTextEdit

        from verteilerly.gui.dialoge import ADRESSFELDER

        for name in ADRESSFELDER:
            with self.subTest(feld=name):
                self.assertIsInstance(self.dialog.felder[name], QPlainTextEdit)
        self.assertIsInstance(self.dialog.felder["kuerzel"], QLineEdit)

    def test_adressfeld_zeigt_drei_zeilen_ohne_rollen(self):
        """Die übliche Anschrift muss ganz zu sehen sein."""
        from PySide6.QtGui import QFontMetrics

        from verteilerly.gui.dialoge import ADRESSZEILEN

        feld = self.dialog.felder["firma"]
        noetig = (
            ADRESSZEILEN * QFontMetrics(feld.font()).lineSpacing()
            + 2 * feld.frameWidth()
            + 2 * int(feld.document().documentMargin())
        )
        self.assertGreaterEqual(feld.height(), noetig)

    def test_anschrift_ueberlebt_das_uebernehmen(self):
        anschrift = "Firma Beliebig\nBeliebige Straße 7\n77777 Ort"
        self.dialog.felder["firma"].setPlainText(anschrift + "\n")
        self.dialog.uebernehmen()
        self.assertEqual(self.projekt.briefkopf["firma"], anschrift)

    def test_haken_zeigen_den_stand(self):
        self.assertTrue(self.dialog.haken["firma"].isChecked())
        self.assertFalse(self.dialog.haken["kundennummer"].isChecked())
        self.assertEqual(
            self._zeile("Standort").checkState(), Qt.CheckState.Checked
        )
        self.assertEqual(
            self._zeile("Vertrag").checkState(), Qt.CheckState.Unchecked
        )

    def test_abgewaehltes_feld_bleibt_beschreibbar(self):
        """Auch im Projektdatendialog sperrt der Haken das Feld nicht."""
        self.dialog.haken["kundennummer"].setChecked(False)
        self.assertTrue(self.dialog.felder["kundennummer"].isEnabled())

    def test_abgewaehltes_feld_zeigt_seinen_inhalt_weiter(self):
        """Nicht löschen heißt: der Wert steht noch da - und bleibt änderbar."""
        self.assertFalse(self.dialog.haken["kundennummer"].isChecked())
        self.assertEqual(self.dialog.felder["kundennummer"].text(), "K-1")
        self.assertTrue(self.dialog.felder["kundennummer"].isEnabled())

    def test_abwaehlen_loescht_nichts(self):
        self.dialog.haken["firma"].setChecked(False)
        self.dialog.uebernehmen()
        self.assertIn("firma", self.projekt.ausgeblendet)
        self.assertEqual(self.projekt.briefkopf["firma"], "Musterfirma")
        self.assertFalse(self.projekt.sichtbar("firma"))

    def test_wieder_anwaehlen(self):
        self.dialog.haken["kundennummer"].setChecked(True)
        self._zeile("Vertrag").setCheckState(Qt.CheckState.Checked)
        self.dialog.uebernehmen()
        self.assertTrue(self.projekt.sichtbar("kundennummer"))
        self.assertTrue(self.projekt.sichtbar("Vertrag"))
        self.assertEqual(self.projekt.ausgeblendet, set())

    def test_eigenes_feld_abwaehlen_behaelt_den_wert(self):
        self._zeile("Standort").setCheckState(Qt.CheckState.Unchecked)
        self.dialog.uebernehmen()
        self.assertIn("Standort", self.projekt.ausgeblendet)
        self.assertEqual(self.projekt.eigene_felder["Standort"], "Keller")

    def test_alle_und_keine(self):
        self.dialog._alle_haken(False)
        self.assertFalse(any(h.isChecked() for h in self.dialog.haken.values()))
        self.dialog._alle_haken(True)
        self.assertTrue(all(h.isChecked() for h in self.dialog.haken.values()))

    def test_die_namen_kommen_aus_der_blattvorlage(self):
        """Angelegt werden sie im Editor - hier nur gefüllt."""
        namen = [
            self.dialog.eigene.item(i, 0).text()
            for i in range(self.dialog.eigene.rowCount())
        ]
        self.assertEqual(namen, ["Standort", "Vertrag"])

    def test_der_feldname_ist_hier_nicht_zu_tippen(self):
        from PySide6.QtCore import Qt as QtFlags

        eintrag = self._zeile("Standort")
        self.assertFalse(eintrag.flags() & QtFlags.ItemFlag.ItemIsEditable)

    def test_ein_feld_der_vorlage_ohne_inhalt_steht_leer_da(self):
        import dataclasses

        from verteilerly.gui.dialoge import ProjektdatenDialog

        vorlage = dataclasses.replace(self.vorlage, eigene_felder=("Standort", "Neu"))
        dialog = ProjektdatenDialog(self.projekt, vorlage=vorlage)
        werte = {
            dialog.eigene.item(i, 0).text(): dialog.eigene.item(i, 1).text()
            for i in range(dialog.eigene.rowCount())
        }
        self.assertEqual(werte, {"Standort": "Keller", "Neu": ""})

    def test_ein_inhalt_zu_einem_fremden_namen_bleibt_stehen(self):
        """Eine andere Blattvorlage kann ihn wieder brauchen."""
        import dataclasses

        from verteilerly.gui.dialoge import ProjektdatenDialog

        vorlage = dataclasses.replace(self.vorlage, eigene_felder=("Standort",))
        dialog = ProjektdatenDialog(self.projekt, vorlage=vorlage)
        dialog.uebernehmen()
        self.assertEqual(self.projekt.eigene_felder["Vertrag"], "bis 2028")

    def test_beschriftungen_stehen_hinter_dem_schalter(self):
        """Die Vorgabe taugt für die meisten - erst der Schalter zeigt sie."""
        self.assertFalse(self.dialog.beschriftungen.schalter.isChecked())
        self.assertFalse(self.dialog.beschriftungen.kasten.isVisibleTo(self.dialog))
        self.dialog.beschriftungen.schalter.setChecked(True)
        self.assertTrue(self.dialog.beschriftungen.kasten.isVisibleTo(self.dialog))

    def test_der_schalter_steht_in_der_auswahlzeile(self):
        """Bei „Alle / Keine", nicht unten im Dialog."""
        schalter = self.dialog.beschriftungen.schalter
        self.assertTrue(self.dialog.projektdaten.isAncestorOf(schalter))
        zeile = self.dialog.projektdaten.schnell
        self.assertIn(schalter, [
            zeile.itemAt(i).widget() for i in range(zeile.count())
        ])

    def test_die_liste_bleibt_neben_den_feldern(self):
        self.assertFalse(
            self.dialog.projektdaten.isAncestorOf(self.dialog.beschriftungen.kasten)
        )

    def test_die_liste_braucht_keinen_rollbalken(self):
        """Der Rollbalken kommt erst, wenn der Dialog dafür zu flach ist."""
        from PySide6.QtWidgets import QScrollArea

        rollen = self.dialog.beschriftungen.findChild(QScrollArea)
        inhalt = rollen.widget()
        self.assertGreaterEqual(rollen.minimumHeight(), inhalt.sizeHint().height())
        self.assertGreaterEqual(rollen.minimumWidth(), inhalt.sizeHint().width())

    def test_eigenes_wort_kommt_ins_projekt(self):
        self.dialog.beschriftungen.felder["kunde"].setText("Auftraggeber")
        self.dialog.uebernehmen()
        self.assertEqual(self.projekt.beschriftung("kunde"), "Auftraggeber")
        # Nur die Abweichung wird gemerkt.
        self.assertEqual(self.projekt.beschriftungen, {"kunde": "Auftraggeber"})

    def test_zuruecksetzen_holt_die_vorgabe(self):
        self.dialog.beschriftungen.felder["kunde"].setText("Auftraggeber")
        self.dialog.beschriftungen.zuruecksetzen()
        self.dialog.uebernehmen()
        self.assertEqual(self.projekt.beschriftungen, {})
        self.assertEqual(self.projekt.beschriftung("kunde"), "Kunde")

    def test_ein_projekt_mit_eigenen_woertern_zeigt_sie_gleich(self):
        from verteilerly.gui.dialoge import ProjektdatenDialog

        self.projekt.beschriftungen = {"kunde": "Auftraggeber"}
        dialog = ProjektdatenDialog(self.projekt, vorlage=self.vorlage)
        self.assertTrue(dialog.beschriftungen.schalter.isChecked())
        self.assertEqual(dialog.beschriftungen.felder["kunde"].text(), "Auftraggeber")
        self.assertEqual(dialog.beschriftungen.felder["firma"].text(), "Firma")

    def test_gezeigt_wird_was_die_blattvorlage_fuehrt(self):
        """Wie im neuen Verteiler: die Vorlage sagt, welche Felder es gibt."""
        import pathlib as pl

        from verteilerly.blattvorlagen import Blattvorlagen
        from verteilerly.gui.dialoge import ProjektdatenDialog

        blatt = Blattvorlagen.laden(
            pl.Path(__file__).resolve().parent.parent / "daten" / "blattvorlagen"
        )
        dialog = ProjektdatenDialog(self.projekt, vorlage=blatt.gewaehlt("knapp"))
        felder = dialog.projektdaten
        self.assertFalse(felder.bearbeitbar("anlagennummer"))
        self.assertTrue(felder.bearbeitbar("firma"))
        self.assertTrue(felder.bearbeitbar("dokumenttitel"))

    def test_ein_verborgenes_feld_wird_hier_nicht_abgewaehlt(self):
        """Am offenen Verteiler stehen Werte, die niemand angefasst hat."""
        import pathlib as pl

        from verteilerly.blattvorlagen import Blattvorlagen
        from verteilerly.gui.dialoge import ProjektdatenDialog

        blatt = Blattvorlagen.laden(
            pl.Path(__file__).resolve().parent.parent / "daten" / "blattvorlagen"
        )
        self.projekt.briefkopf["anlagennummer"] = "A-1"
        dialog = ProjektdatenDialog(self.projekt, vorlage=blatt.gewaehlt("knapp"))
        dialog.uebernehmen()
        self.assertEqual(self.projekt.briefkopf["anlagennummer"], "A-1")
        self.assertTrue(self.projekt.sichtbar("anlagennummer"))

    def test_in_den_vorgaben_stehen_alle_felder(self):
        """Sie gelten für jeden nächsten Verteiler, nicht für eine Vorlage."""
        import pathlib as pl

        from verteilerly.blattvorlagen import Blattvorlagen
        from verteilerly.gui.dialoge import ProjektdatenDialog

        blatt = Blattvorlagen.laden(
            pl.Path(__file__).resolve().parent.parent / "daten" / "blattvorlagen"
        )
        dialog = ProjektdatenDialog(
            self.projekt, vorgaben=True, vorlage=blatt.gewaehlt("knapp")
        )
        felder = dialog.projektdaten
        self.assertTrue(
            all(felder.bearbeitbar(name) for name in felder.zeilen)
        )

    def test_in_den_vorgaben_gibt_es_keine_eigenen_felder(self):
        """Ihre Inhalte gehören dem einzelnen Projekt."""
        from verteilerly.gui.dialoge import ProjektdatenDialog

        dialog = ProjektdatenDialog(
            self.projekt, vorgaben=True, vorlage=self.vorlage
        )
        self.assertFalse(dialog.eigene.isVisibleTo(dialog))


@unittest.skipIf(ANWENDUNG is None, "PySide6 ist nicht vorhanden")
class TestDeutscheDialoge(unittest.TestCase):
    """Kein englischer Knopf in einem deutschen Programm."""

    def test_rueckfrage_ist_durchweg_deutsch(self):
        from PySide6.QtWidgets import QMessageBox

        from verteilerly.gui.sprache import fragekasten

        kasten = fragekasten(
            None,
            "Änderungen verwerfen?",
            "Der Verteiler wurde geändert.",
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )
        self.assertEqual(
            sorted(b.text() for b in kasten.buttons()),
            ["Abbrechen", "Speichern", "Verwerfen"],
        )
        self.assertEqual(
            kasten.standardButton(kasten.defaultButton()),
            QMessageBox.StandardButton.Save,
        )

    def test_ja_und_nein(self):
        from PySide6.QtWidgets import QMessageBox

        from verteilerly.gui.sprache import fragekasten

        kasten = fragekasten(
            None, "Kabel entfernen?", "Wirklich?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        self.assertEqual(
            sorted(b.text() for b in kasten.buttons()), ["Ja", "Nein"]
        )

    def test_qt_spricht_deutsch(self):
        """Auch die Dialoge, die Qt selbst zeichnet - etwa der Dateidialog."""
        from PySide6.QtWidgets import QMessageBox

        from verteilerly.gui.sprache import deutsch_einrichten

        self.assertTrue(deutsch_einrichten(ANWENDUNG))
        kasten = QMessageBox()
        kasten.setStandardButtons(QMessageBox.StandardButton.Cancel)
        self.assertEqual(
            kasten.button(QMessageBox.StandardButton.Cancel).text(), "Abbrechen"
        )


@unittest.skipIf(ANWENDUNG is None, "PySide6 ist nicht vorhanden")
class TestEinstellungen(unittest.TestCase):
    """Die Einstellungen liegen als Datei, nicht in der Registry."""

    def test_hauptfenster_schreibt_in_die_vorgesehene_datei(self):
        from verteilerly import pfade
        from verteilerly.gui.hauptfenster import Hauptfenster

        fenster = Hauptfenster()
        self.assertEqual(
            pathlib.Path(fenster.einstellungen.fileName()), pfade.einstellungsdatei()
        )
        from PySide6.QtCore import QSettings

        self.assertEqual(
            fenster.einstellungen.format(), QSettings.Format.IniFormat
        )


def _layout_mit(widget):
    """Das Layout, das dieses Widget traegt, und seine Stelle darin.

    Die Haken des Dialogs sitzen in einer verschachtelten Box - das
    Layout des Elternfensters kennt sie nicht direkt.
    """
    eltern = widget.parentWidget()
    stapel = [eltern.layout()] if eltern is not None else []
    while stapel:
        aufbau = stapel.pop()
        if aufbau is None:
            continue
        for i in range(aufbau.count()):
            eintrag = aufbau.itemAt(i)
            if eintrag.widget() is widget:
                return aufbau, i
            if eintrag.layout() is not None:
                stapel.append(eintrag.layout())
    return None, -1


@unittest.skipIf(ANWENDUNG is None, "PySide6 ist nicht vorhanden")
class TestProjektdatenImNeuenVerteiler(unittest.TestCase):
    """Die gemerkten Vorgaben stehen gleich beim Anlegen zur Hand."""

    def setUp(self):
        self.vorlagen = Vorlagen([
            Vorlage(id="a", name="40 DA", buchten=1, leisten_je_bucht=4,
                    da_je_leiste=10, standard=True)
        ])

    def _dialog(self, **kw):
        return NeuerVerteilerDialog(self.vorlagen, None, None, **kw)

    def _mit_blattvorlagen(self, kennung, **kw):
        """Der Dialog mit den mitgelieferten Blattvorlagen."""
        import pathlib as pl

        from verteilerly.blattvorlagen import Blattvorlagen

        blatt = Blattvorlagen.laden(
            pl.Path(__file__).resolve().parent.parent / "daten" / "blattvorlagen"
        )
        return NeuerVerteilerDialog(
            self.vorlagen, None, None, kw.pop("briefkopf", None),
            kw.pop("ausgeblendet", None), blatt, kennung, **kw
        )

    def test_gezeigt_wird_was_die_blattvorlage_fuehrt(self):
        """»Knapp« hat keine Anlagen- und Kundennummer im Schriftfeld."""
        dialog = self._mit_blattvorlagen("knapp")
        felder = dialog.projektdaten
        self.assertFalse(felder.bearbeitbar("anlagennummer"))
        self.assertFalse(felder.bearbeitbar("kundennummer"))
        self.assertTrue(felder.bearbeitbar("firma"))
        # Der Dokumenttitel haengt nicht am Schriftfeld und gilt immer.
        self.assertTrue(felder.bearbeitbar("dokumenttitel"))

    def test_die_liste_folgt_der_wahl_der_blattvorlage(self):
        dialog = self._mit_blattvorlagen("standard")
        felder = dialog.projektdaten
        self.assertTrue(felder.bearbeitbar("anlagennummer"))
        stelle = dialog.blattvorlagenwahl.findData("knapp")
        dialog.blattvorlagenwahl.setCurrentIndex(stelle)
        self.assertFalse(felder.bearbeitbar("anlagennummer"))

    def test_jedes_feld_steht_da_was_nicht_gefuehrt_ist_ausgegraut(self):
        """Man sieht, was es gibt - bearbeiten laesst sich, was die Vorlage fuehrt."""
        dialog = self._mit_blattvorlagen("knapp")
        felder = dialog.projektdaten
        self.assertTrue(
            all(felder.form.isRowVisible(z) for z in felder.zeilen.values())
        )
        self.assertFalse(felder.felder["anlagennummer"].isEnabled())
        self.assertFalse(felder.haken["anlagennummer"].isEnabled())
        self.assertTrue(felder.felder["firma"].isEnabled())
        self.assertTrue(felder.haken["firma"].isEnabled())

    def test_ein_ausgegrautes_datumsfeld_sperrt_auch_seinen_knopf(self):
        dialog = self._mit_blattvorlagen("knapp")
        felder = dialog.projektdaten
        gesperrt = [n for n in felder.datumsknoepfe if not felder.bearbeitbar(n)]
        for name in gesperrt:
            with self.subTest(feld=name):
                self.assertFalse(felder.datumsknoepfe[name].isEnabled())

    def test_alle_und_keine_lassen_ausgegraute_haken_stehen(self):
        dialog = self._mit_blattvorlagen("knapp")
        felder = dialog.projektdaten
        vorher = felder.haken["anlagennummer"].isChecked()
        felder.alle_haken(not vorher)
        self.assertEqual(felder.haken["anlagennummer"].isChecked(), vorher)
        self.assertEqual(felder.haken["firma"].isChecked(), not vorher)

    def test_ein_wechsel_der_vorlage_gibt_das_feld_wieder_frei(self):
        dialog = self._mit_blattvorlagen("knapp")
        stelle = dialog.blattvorlagenwahl.findData("standard")
        dialog.blattvorlagenwahl.setCurrentIndex(stelle)
        self.assertTrue(dialog.projektdaten.felder["anlagennummer"].isEnabled())

    def test_ein_verborgenes_feld_behaelt_seinen_wert(self):
        """Eine andere Blattvorlage führt es vielleicht wieder."""
        dialog = self._mit_blattvorlagen("knapp", briefkopf={"anlagennummer": "A-1"})
        self.assertEqual(
            dialog.projektdaten.felder["anlagennummer"].text(), "A-1"
        )
        self.assertEqual(dialog.projekt().briefkopf["anlagennummer"], "A-1")

    def test_was_die_blattvorlage_nicht_fuehrt_ist_abgewaehlt(self):
        """Sonst stünde es auf dem Deckblatt, ohne im Dialog zu stehen."""
        dialog = self._mit_blattvorlagen("knapp", briefkopf={"anlagennummer": "A-1"})
        projekt = dialog.projekt()
        self.assertIn("anlagennummer", projekt.ausgeblendet)
        self.assertFalse(projekt.sichtbar("anlagennummer"))
        self.assertTrue(projekt.sichtbar("firma"))

    def test_ohne_blattvorlagen_stehen_alle_felder_da(self):
        dialog = self._dialog()
        felder = dialog.projektdaten
        self.assertTrue(
            all(felder.bearbeitbar(name) for name in felder.zeilen)
        )
        self.assertEqual(felder.verborgene(), set())

    def test_die_belegung_laesst_sich_gleich_beim_anlegen_umkehren(self):
        """Wer einen von rechts belegten Verteiler anlegt, weiß es jetzt."""
        dialog = self._dialog()
        self.assertFalse(dialog.belegung_umgekehrt.isChecked())
        self.assertFalse(dialog.projekt().belegung_umgekehrt)
        dialog.belegung_umgekehrt.setChecked(True)
        self.assertTrue(dialog.projekt().belegung_umgekehrt)

    def test_der_haken_steht_unter_den_buchstaben(self):
        """Beides gehört zum Verteiler und steht darum beisammen."""
        dialog = self._dialog()
        aufbau, stelle = _layout_mit(dialog.buchstaben)
        self.assertIsNotNone(aufbau, "der Haken sitzt in keinem Layout")
        nachbar = aufbau.itemAt(stelle + 1)
        self.assertIs(nachbar.widget(), dialog.belegung_umgekehrt)

    def test_gemerkte_werte_stehen_schon_drin(self):
        dialog = self._dialog(
            briefkopf={"firma": "Musterfirma", "kuerzel": "JD"},
            ausgeblendet={"kundennummer"},
        )
        self.assertEqual(dialog.projektdaten.felder["kuerzel"].text(), "JD")
        self.assertFalse(dialog.projektdaten.haken["kundennummer"].isChecked())
        self.assertTrue(dialog.projektdaten.haken["firma"].isChecked())

    def test_projekt_traegt_den_getippten_briefkopf(self):
        dialog = self._dialog(briefkopf={"firma": "Musterfirma"})
        dialog.name.setText("Verteiler Keller")
        dialog.projektdaten.felder["kunde"].setPlainText("Kunde Beliebig\nStraße 7")
        dialog.projektdaten.haken["dokumenttitel"].setChecked(False)

        projekt = dialog.projekt()
        self.assertEqual(projekt.verteiler.name, "Verteiler Keller")
        self.assertEqual(projekt.briefkopf["firma"], "Musterfirma")
        self.assertEqual(projekt.briefkopf["kunde"], "Kunde Beliebig\nStraße 7")
        self.assertIn("dokumenttitel", projekt.ausgeblendet)

    def test_leere_felder_bleiben_weg(self):
        projekt = self._dialog().projekt()
        self.assertEqual(projekt.briefkopf, {})

    def test_nur_gefuellte_felder_sind_angehakt(self):
        """Was die Vorgaben nicht füllen, gehört auf kein Blatt."""
        dialog = self._dialog(
            briefkopf={"firma": "Musterfirma", "kuerzel": "JD"},
            ausgeblendet={"kunde", "anlagennummer", "kundennummer", "gezeichnet_am",
                          "gezeichnet_von", "erstellt_am", "erstellt_von", "stand_am",
                          "stand_von", "geprueft_am", "geprueft_von", "dokumenttitel"},
        )
        angehakt = {n for n, h in dialog.projektdaten.haken.items() if h.isChecked()}
        self.assertEqual(angehakt, {"firma", "kuerzel"})

    def test_abgewaehlte_felder_bleiben_beschreibbar(self):
        """Sonst ließe sich gerade dort nichts eintragen, wo etwas fehlt."""
        dialog = self._dialog(ausgeblendet=set(BRIEFKOPF_FELDER))
        gesperrt = [
            name for name, feld in dialog.projektdaten.felder.items()
            if not feld.isEnabled()
        ]
        self.assertEqual(gesperrt, [])

        dialog.projektdaten.felder["anlagennummer"].setText("123456")
        self.assertEqual(dialog.projekt().briefkopf["anlagennummer"], "123456")

    def test_wer_tippt_hakt_das_feld_an(self):
        """Sonst tippt man einen Kunden ein und findet ihn auf keinem Blatt."""
        dialog = self._dialog(ausgeblendet=set(BRIEFKOPF_FELDER))
        self.assertFalse(dialog.projektdaten.haken["kunde"].isChecked())

        dialog.projektdaten.felder["kunde"].setPlainText("Kunde Müller")
        self.assertTrue(dialog.projektdaten.haken["kunde"].isChecked())
        self.assertEqual(dialog.projekt().briefkopf["kunde"], "Kunde Müller")

    def test_blattvorlage_steht_schon_beim_anlegen_zur_wahl(self):
        """Gewählt wird beim Anlegen, geändert unter Einstellungen."""
        from verteilerly.blattvorlagen import Blattvorlage, Blattvorlagen

        knapp = Blattvorlage(id="knapp", name="Knapp")
        dialog = self._dialog(
            blattvorlagen=Blattvorlagen([knapp]), blattvorlage="knapp"
        )
        self.assertEqual(dialog.blattvorlage(), "knapp")
        self.assertEqual(dialog.blattvorlagenwahl.count(), 2)

        dialog.blattvorlagenwahl.setCurrentIndex(
            dialog.blattvorlagenwahl.findData("standard")
        )
        self.assertEqual(dialog.blattvorlage(), "standard")

    def test_beide_dialoge_bauen_dieselben_felder(self):
        """Ein Bauteil für beide - sonst laufen sie auseinander."""
        from verteilerly.gui.dialoge import ProjektdatenDialog

        neu = self._dialog()
        pflege = ProjektdatenDialog(Projekt(verteiler=Verteiler.aus_geometrie(1, 4, 10)))
        self.assertEqual(
            list(neu.projektdaten.felder), list(pflege.felder)
        )


@unittest.skipIf(ANWENDUNG is None, "PySide6 ist nicht vorhanden")
class TestNeuerVerteilerDialog(unittest.TestCase):
    """Vorlage wählen, eigene Geometrie angeben, Vorlage sichern."""

    def setUp(self):
        self.ordner = tempfile.TemporaryDirectory()
        self.addCleanup(self.ordner.cleanup)
        self.vorlagen = Vorlagen(
            [Vorlage("klein", "Klein", 1, 4, 10, standard=True)]
        )
        self.dialog = NeuerVerteilerDialog(
            self.vorlagen, None, pathlib.Path(self.ordner.name)
        )
        self.dialog.eigen.setChecked(True)

    def test_je_datumsfeld_ein_heute_knopf(self):
        """Jedes Datum für sich: erstellt und geprüft sind selten derselbe Tag."""
        import datetime

        from verteilerly.modell import DATUMSFELDER

        d = self.dialog
        self.assertEqual(sorted(d.projektdaten.datumsknoepfe), sorted(DATUMSFELDER))

        d.projektdaten.datumsknoepfe["erstellt_am"].click()
        heute = datetime.date.today().strftime("%d.%m.%Y")
        briefkopf = d.projekt().briefkopf
        self.assertEqual(briefkopf.get("erstellt_am"), heute)
        # Ausgefüllt heißt angehakt - sonst stünde es auf keinem Blatt.
        self.assertNotIn("erstellt_am", d.projekt().ausgeblendet)
        # Die anderen Datumsfelder bleiben leer, bis man sie selbst drückt.
        for name in DATUMSFELDER:
            if name != "erstellt_am":
                with self.subTest(feld=name):
                    self.assertNotIn(name, briefkopf)

    def test_buchstaben_statt_zahlen_steht_im_dialog(self):
        """Der Haken gilt für beide Wege - Vorlage wie eigene Geometrie."""
        d = self.dialog
        self.assertFalse(d.buchstaben.isChecked())
        self.assertEqual(d.projekt().leisten_schreibweise, "zahlen")
        d.buchstaben.setChecked(True)
        self.assertEqual(d.leisten_schreibweise(), "buchstaben")
        self.assertEqual(d.projekt().leisten_schreibweise, "buchstaben")
        # Auch aus einer Vorlage: die sagt, wie viele Leisten es gibt,
        # nicht wie sie heißen.
        d.aus_vorlage.setChecked(True)
        self.assertTrue(d.buchstaben.isEnabled())
        self.assertEqual(d.projekt().leisten_schreibweise, "buchstaben")

    def test_die_haken_fangen_leer_an(self):
        """Jeder neue Verteiler beginnt gezählt und von links nach rechts."""
        from verteilerly.gui.dialoge import NeuerVerteilerDialog

        dialog = NeuerVerteilerDialog(self.vorlagen, None, None)
        self.addCleanup(dialog.done, 0)
        self.assertFalse(dialog.buchstaben.isChecked())
        self.assertFalse(dialog.belegung_umgekehrt.isChecked())

    def test_erweitert_ist_zunaechst_aus(self):
        """Der Regelfall ist der gleichmäßige Verteiler."""
        self.assertFalse(self.dialog.erweitert.isChecked())
        self.assertFalse(self.dialog.buchtentabelle.isVisibleTo(self.dialog))
        self.assertEqual(self.dialog.bauplan(), [(4, 10)])

    def test_erweitert_zeigt_je_bucht_eine_zeile(self):
        self.dialog.buchten.setValue(3)
        self.dialog.erweitert.setChecked(True)
        self.assertTrue(self.dialog.buchtentabelle.isVisibleTo(self.dialog))
        self.assertEqual(self.dialog.buchtentabelle.rowCount(), 3)
        # Die bisherigen Zahlen stehen darin, nichts geht verloren.
        self.assertEqual(self.dialog.bauplan(), [(4, 10)] * 3)

    def test_die_zeilen_folgen_der_zahl_der_buchten(self):
        self.dialog.erweitert.setChecked(True)
        self.dialog.buchten.setValue(5)
        self.assertEqual(self.dialog.buchtentabelle.rowCount(), 5)
        self.dialog.buchten.setValue(2)
        self.assertEqual(self.dialog.buchtentabelle.rowCount(), 2)

    def test_jede_bucht_ihre_eigene_groesse(self):
        self.dialog.buchten.setValue(3)
        self.dialog.erweitert.setChecked(True)
        self.dialog.buchtentabelle.cellWidget(1, 0).setValue(2)
        self.dialog.buchtentabelle.cellWidget(1, 1).setValue(20)
        self.dialog.buchtentabelle.cellWidget(2, 0).setValue(6)
        self.dialog.buchtentabelle.cellWidget(2, 1).setValue(8)
        self.assertEqual(self.dialog.bauplan(), [(4, 10), (2, 20), (6, 8)])

        verteiler = self.dialog.geometrie("Bunt")
        self.assertEqual([len(b.leisten) for b in verteiler.buchten], [4, 2, 6])
        self.assertEqual(verteiler.leiste(5).da_anzahl, 20)
        self.assertEqual(verteiler.da_gesamt, 128)

    def test_die_summenzeile_rechnet_mit(self):
        self.dialog.buchten.setValue(2)
        self.dialog.erweitert.setChecked(True)
        self.dialog.buchtentabelle.cellWidget(1, 1).setValue(20)
        self.assertIn("8 Leisten", self.dialog.summe.text())
        self.assertIn("120 DA", self.dialog.summe.text())

    def test_auch_ein_ungleicher_verteiler_wird_vorlage(self):
        """Dann trägt die Vorlage den Bauplan je Bucht."""
        from verteilerly.vorlagen import Vorlagen

        self.dialog.buchten.setValue(2)
        self.dialog.erweitert.setChecked(True)
        self.assertTrue(self.dialog.als_vorlage.isEnabled())
        self.dialog.buchtentabelle.cellWidget(1, 0).setValue(2)
        self.dialog.buchtentabelle.cellWidget(1, 1).setValue(20)

        from PySide6.QtWidgets import QMessageBox

        with mock.patch(
            "verteilerly.gui.dialoge.QInputDialog.getText",
            return_value=("Bunt", True),
        ), mock.patch.object(QMessageBox, "information", lambda *a: None):
            self.dialog.vorlage_ablegen()

        abgelegt = Vorlagen.laden(pathlib.Path(self.ordner.name)).holen("bunt")
        self.assertEqual(abgelegt.bauplan, ((4, 10), (2, 20)))
        self.assertEqual(abgelegt.da_gesamt, 80)
        self.assertIn("Bucht 2", abgelegt.beschreibung)
        # Und sie steht sofort zur Wahl.
        self.assertIn(
            "bunt",
            [
                self.dialog.vorlagenwahl.itemData(i)
                for i in range(self.dialog.vorlagenwahl.count())
            ],
        )

    def test_zurueckgeschaltet_gilt_wieder_die_gleichmaessige_angabe(self):
        self.dialog.buchten.setValue(2)
        self.dialog.erweitert.setChecked(True)
        self.dialog.buchtentabelle.cellWidget(0, 1).setValue(20)
        self.dialog.erweitert.setChecked(False)
        self.assertEqual(self.dialog.bauplan(), [(4, 10), (4, 10)])
        self.assertTrue(self.dialog.leisten.isVisibleTo(self.dialog))

    def test_da_stehen_zur_wahl(self):
        gewaehlt = [
            self.dialog.dawahl.itemText(i)
            for i in range(self.dialog.dawahl.count())
        ]
        self.assertEqual(gewaehlt, ["8 DA", "10 DA", "20 DA", "Benutzerdefiniert"])
        self.assertEqual(
            [self.dialog.dawahl.itemData(i) for i in range(3)], list(DA_VORGABEN)
        )

    def test_vorgabe_ist_zehn(self):
        self.assertEqual(self.dialog.da_je_leiste(), 10)

    def test_vorgabe_braucht_kein_zahlenfeld(self):
        self.dialog.dawahl.setCurrentIndex(0)
        self.assertEqual(self.dialog.da_je_leiste(), 8)
        # isVisibleTo, weil der Dialog im Test nicht auf den Schirm kommt.
        self.assertFalse(self.dialog.da.isVisibleTo(self.dialog))

    def test_benutzerdefiniert_blendet_das_zahlenfeld_ein(self):
        self.dialog.dawahl.setCurrentIndex(self.dialog.dawahl.count() - 1)
        self.dialog.da.setValue(16)
        self.assertTrue(self.dialog.da.isVisibleTo(self.dialog))
        self.assertEqual(self.dialog.da_je_leiste(), 16)
        self.assertIn("64 DA", self.dialog.summe.text())   # 4 Leisten zu 16

    def test_verteiler_folgt_der_wahl(self):
        self.dialog.dawahl.setCurrentIndex(2)      # 20 DA
        self.dialog.buchten.setValue(2)
        self.dialog.leisten.setValue(3)
        verteiler = self.dialog.verteiler()
        self.assertEqual(verteiler.da_gesamt, 120)
        self.assertEqual(verteiler.leiste(1).da_anzahl, 20)

    def test_geometrie_laesst_sich_als_vorlage_sichern(self):
        self.dialog.dawahl.setCurrentIndex(0)      # 8 DA
        self.dialog.leisten.setValue(5)
        vorlage = Vorlage.aus_verteiler(self.dialog.geometrie(), "Werkstatt")
        self.assertEqual(vorlage.da_je_leiste, 8)
        self.assertEqual(vorlage.da_gesamt, 40)

    def test_neue_vorlage_steht_sofort_zur_wahl(self):
        vorlage = Vorlage.aus_verteiler(self.dialog.geometrie(), "Werkstatt")
        self.vorlagen.aufnehmen(vorlage)
        self.dialog._vorlagenliste_auffrischen(vorlage.id)
        self.assertEqual(self.dialog.vorlagenwahl.currentData(), "werkstatt")
        self.assertEqual(self.dialog.vorlagenwahl.count(), 2)

    def test_ohne_ordner_kein_speichern(self):
        dialog = NeuerVerteilerDialog(self.vorlagen, None, None)
        self.assertFalse(dialog.als_vorlage.isEnabled())


@unittest.skipIf(ANWENDUNG is None, "PySide6 ist nicht vorhanden")
class TestSprachwahlImMenue(unittest.TestCase):
    """Die Sprache steht im Einstellungsmenü und gilt nach dem Neustart."""

    def setUp(self):
        from verteilerly import sprachen
        from verteilerly.gui.hauptfenster import Hauptfenster

        self.sprachen = sprachen
        self.addCleanup(sprachen.sprache_setzen, sprachen.VORGABE)
        self.fenster = Hauptfenster()
        bauteil_zurueckgeben(self, self.fenster)
        from . import einstellung_bewahren

        einstellung_bewahren(self, self.fenster.einstellungen, "sprache")

    def test_jede_sprache_steht_im_menue(self):
        eintraege = [h.text() for h in self.fenster.sprachen_gruppe.actions()]
        self.assertEqual(eintraege, ["Deutsch", "English"])
        angehakt = [h for h in self.fenster.sprachen_gruppe.actions() if h.isChecked()]
        self.assertEqual([h.data() for h in angehakt], [self.sprachen.sprache()])

    def test_die_wahl_landet_in_der_conf(self):
        from PySide6.QtWidgets import QMessageBox

        with mock.patch.object(QMessageBox, "information") as gesagt:
            self.fenster.sprache_waehlen("en")
        self.assertEqual(self.fenster.einstellungen.value("sprache"), "en")
        self.assertTrue(gesagt.called, "kein Hinweis auf den Neustart")
        self.assertIn("Neustart", self.fenster.statusBar().currentMessage())

    def test_die_laufende_oberflaeche_bleibt_wie_sie_ist(self):
        """Umgehängt wird nicht: die Menüs werden einmal beschriftet."""
        from PySide6.QtWidgets import QMessageBox

        vorher = self.fenster.aktion_suchen.text()
        with mock.patch.object(QMessageBox, "information"):
            self.fenster.sprache_waehlen("en")
        self.assertEqual(self.fenster.aktion_suchen.text(), vorher)

    def test_dieselbe_sprache_noch_einmal_gewaehlt_tut_nichts(self):
        from PySide6.QtWidgets import QMessageBox

        with mock.patch.object(QMessageBox, "information") as gesagt:
            self.fenster.sprache_waehlen(self.sprachen.sprache())
        self.assertFalse(gesagt.called)

    def test_auf_englisch_sind_die_menues_englisch(self):
        """Gebaut wird mit der Sprache, die beim Start eingestellt war."""
        from verteilerly.gui.hauptfenster import Hauptfenster

        self.sprachen.sprache_setzen("en")
        fenster = Hauptfenster()
        self.addCleanup(fenster.close)
        self.assertEqual(fenster.aktion_suchen.text(), "&Search…")
        self.assertEqual(fenster.aktion_projektdaten.text(), "&Project data…")
        self.assertEqual(fenster.statusBar().currentMessage(), "Ready")

    def test_auf_englisch_sind_auch_die_spaltenkoepfe_englisch(self):
        from verteilerly.gui.leistenansicht import LeistenAnsicht, SPALTE_BEZEICHNUNG

        self.sprachen.sprache_setzen("en")
        ansicht = LeistenAnsicht()
        self.addCleanup(ansicht.close)
        ansicht.verteiler_setzen(Verteiler.aus_geometrie(1, 2, 10))
        self.assertEqual(
            ansicht.modell.headerData(
                SPALTE_BEZEICHNUNG, Qt.Orientation.Horizontal,
                Qt.ItemDataRole.DisplayRole,
            ),
            "Designation",
        )

    def test_qt_bleibt_bei_seiner_eigenen_sprache(self):
        """Deutsche Knöpfe mitten in einem englischen Programm wären falsch."""
        from verteilerly.gui import sprache as qtsprache

        self.sprachen.sprache_setzen("en")
        self.assertFalse(qtsprache.deutsch_einrichten(ANWENDUNG))


@unittest.skipIf(ANWENDUNG is None, "PySide6 ist nicht vorhanden")
class TestSuchDialog(unittest.TestCase):
    """Die Fundstellen mit Ort, Feld und Inhalt."""

    def setUp(self):
        from verteilerly.gui.dialoge import SuchDialog
        from verteilerly.modell import Zellenteilung

        self.verteiler = Verteiler.aus_geometrie(2, 3, 10, name="Keller")
        self.projekt = Projekt(
            verteiler=self.verteiler, briefkopf={"kunde": "Firma Meier"}
        )
        ader = self.verteiler.ader(Aderadresse(2, 4, "b"))
        ader.bezeichnung = "Amt 42"
        ader.teilung_setzen("bezeichnung", Zellenteilung(35, "Nst. 17"))
        self.verteiler.ader(Aderadresse(1, 2, "a")).bemerkung = "Amtsleitung"
        self.dialog = SuchDialog(self.projekt)
        bauteil_zurueckgeben(self, self.dialog)

    def _suchen(self, wort):
        self.dialog.suchfeld.setText(wort)
        ANWENDUNG.processEvents()
        return self.dialog.treffer

    def test_die_liste_zeigt_ort_feld_und_inhalt(self):
        self._suchen("Amt")
        self.assertEqual(self.dialog.liste.rowCount(), 2)
        zeile = [self.dialog.liste.item(0, s).text() for s in range(3)]
        self.assertIn("Leiste 1", zeile[0])
        self.assertEqual(zeile[1], "Bemerkung")
        self.assertEqual(zeile[2], "Amtsleitung")

    def test_der_zaehler_nennt_die_zahl(self):
        self._suchen("Amt")
        self.assertIn("2 Fundstellen", self.dialog.zaehler.text())

    def test_ohne_treffer_sagt_er_das(self):
        self._suchen("Zwirbelwutz")
        self.assertEqual(self.dialog.liste.rowCount(), 0)
        self.assertIn("kommt im Verteiler nicht vor", self.dialog.zaehler.text())
        self.assertFalse(self.dialog.springen_knopf.isEnabled())

    def test_ein_zeichen_sucht_noch_nicht(self):
        self._suchen("A")
        self.assertEqual(self.dialog.treffer, [])
        self.assertIn("zwei Zeichen", self.dialog.zaehler.text())

    def test_die_erste_fundstelle_ist_gleich_gewaehlt(self):
        treffer = self._suchen("Amt")
        self.assertEqual(self.dialog.auswahl(), treffer[0])
        self.assertTrue(self.dialog.springen_knopf.isEnabled())

    def test_springen_gibt_die_gewaehlte_zurueck(self):
        treffer = self._suchen("Amt")
        self.dialog.liste.selectRow(1)
        self.dialog.springen()
        self.assertEqual(self.dialog.gewaehlt, treffer[1])
        self.assertEqual(self.dialog.result(), self.dialog.DialogCode.Accepted)

    def test_ein_mitgegebenes_wort_steht_schon_da(self):
        from verteilerly.gui.dialoge import SuchDialog

        dialog = SuchDialog(self.projekt, None, "Amt")
        self.addCleanup(dialog.close)
        self.assertEqual(dialog.suchfeld.text(), "Amt")
        self.assertEqual(len(dialog.treffer), 2)


@unittest.skipIf(ANWENDUNG is None, "PySide6 ist nicht vorhanden")
class TestSucheImHauptfenster(unittest.TestCase):
    """Von der Fundstelle zur Zelle."""

    def setUp(self):
        from verteilerly.gui.hauptfenster import Hauptfenster
        from verteilerly.modell import Zellenteilung

        self.fenster = Hauptfenster()
        bauteil_zurueckgeben(self, self.fenster)
        verteiler = Verteiler.aus_geometrie(2, 3, 10, name="Keller")
        self.projekt = Projekt(
            verteiler=verteiler, briefkopf={"kunde": "Firma Meier"}
        )
        ader = verteiler.ader(Aderadresse(2, 4, "b"))
        ader.bezeichnung = "Amt 42"
        ader.teilung_setzen("bezeichnung", Zellenteilung(35, "Nst. 17"))
        verteiler.kabel_anlegen("Amtskabel 1", 3, 1, 4)
        self.fenster._projekt_setzen(self.projekt, None)

    def _suchen_mit(self, wort, zeile=0):
        """Ruft Bearbeiten ▸ Suchen und wählt eine Fundstelle."""
        from verteilerly.gui.dialoge import SuchDialog

        def waehlen(dialog):
            dialog.suchfeld.setText(wort)
            dialog.liste.selectRow(zeile)
            dialog.springen()
            return SuchDialog.DialogCode.Accepted

        with mock.patch.object(SuchDialog, "exec", waehlen):
            self.fenster.suchen()

    def test_der_menueeintrag_braucht_einen_verteiler(self):
        self.assertTrue(self.fenster.aktion_suchen.isEnabled())
        self.assertEqual(self.fenster.aktion_suchen.shortcut().toString(), "Ctrl+F")
        self.fenster._projekt_setzen(None, None)
        self.assertFalse(self.fenster.aktion_suchen.isEnabled())

    def test_die_marke_steht_danach_auf_der_zelle(self):
        self._suchen_mit("Nst")
        ansicht = self.fenster.leistenansicht
        self.assertEqual(ansicht.modell.leiste_nr, 2)
        marke = ansicht.tabelle.currentIndex()
        self.assertEqual(marke.row(), (4 - 1) * 2 + 1, "nicht auf Stift 4b")
        self.assertEqual(marke.column(), SPALTE_BEZEICHNUNG)

    def test_die_statuszeile_sagt_was_gefunden_wurde(self):
        self._suchen_mit("Nst")
        self.assertIn("Stift 4b", self.fenster.statusBar().currentMessage())

    def test_ein_kabel_fuehrt_auf_seine_erste_doppelader(self):
        self._suchen_mit("Amtskabel")
        ansicht = self.fenster.leistenansicht
        self.assertEqual(ansicht.modell.leiste_nr, 3)
        self.assertEqual(ansicht.tabelle.currentIndex().row(), 0)

    def test_eine_fundstelle_in_den_projektdaten_oeffnet_den_dialog(self):
        from verteilerly.gui.dialoge import ProjektdatenDialog

        with mock.patch.object(
            ProjektdatenDialog, "exec",
            return_value=ProjektdatenDialog.DialogCode.Rejected,
        ) as gezeigt:
            self._suchen_mit("Meier")
        self.assertTrue(gezeigt.called, "die Projektdaten blieben zu")

    def test_das_wort_steht_beim_naechsten_mal_wieder_da(self):
        self._suchen_mit("Amt")
        self.assertEqual(self.fenster.zuletzt_gesucht, "Amt")

    def test_ein_abgebrochener_dialog_springt_nirgends_hin(self):
        from verteilerly.gui.dialoge import SuchDialog

        vorher = self.fenster.leistenansicht.modell.leiste_nr
        with mock.patch.object(
            SuchDialog, "exec", return_value=SuchDialog.DialogCode.Rejected
        ):
            self.fenster.suchen()
        self.assertEqual(self.fenster.leistenansicht.modell.leiste_nr, vorher)


@unittest.skipIf(ANWENDUNG is None, "PySide6 ist nicht vorhanden")
class TestDialogeFreiBeweglich(unittest.TestCase):
    """Kein Dialog klebt am Hauptfenster fest.

    Eine Fensterverwaltung gibt es offscreen nicht - geprueft wird darum,
    wie sich der Dialog anmeldet. Dass Mutter ihn dann freilaesst, ist am
    Bildschirm ausprobiert und steht in ``freie_fensterart``.
    """

    def test_die_fensterart_wird_werkzeugfenster(self):
        from PySide6.QtCore import Qt

        from verteilerly.gui.passform import freie_fensterart

        art = (Qt.WindowType.Dialog | Qt.WindowType.WindowTitleHint
               | Qt.WindowType.WindowCloseButtonHint)
        neu = freie_fensterart(art)
        self.assertEqual(neu & Qt.WindowType.WindowType_Mask, Qt.WindowType.Tool)
        # Titelleiste und Schließknopf bleiben, wie sie waren.
        self.assertTrue(neu & Qt.WindowType.WindowTitleHint)
        self.assertTrue(neu & Qt.WindowType.WindowCloseButtonHint)

    def test_ohne_x11_bleibt_alles_wie_es_ist(self):
        """Offscreen, unter Windows und Wayland gibt es nichts anzuheften."""
        from verteilerly.gui import passform

        self.assertNotIn(ANWENDUNG.platformName(), passform.FREISTELLEN_AUF)
        self.assertIsNone(passform.dialoge_freistellen(ANWENDUNG))

    def _unter_x11(self):
        from verteilerly.gui import passform

        with mock.patch.object(
            passform.QGuiApplication, "platformName", return_value="xcb"
        ):
            filter_ = passform.dialoge_freistellen(ANWENDUNG)
        self.assertIsNotNone(filter_)
        self.addCleanup(ANWENDUNG.removeEventFilter, filter_)
        return filter_

    def test_jeder_dialog_wird_freigestellt_und_bleibt_modal(self):
        """Auch Qts eigene: QMessageBox und QInputDialog bauen ihr Fenster selbst."""
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QDialog, QInputDialog, QMessageBox

        from verteilerly.gui.dialoge import PruefberichtDialog
        from verteilerly.pruefung import Bericht

        self._unter_x11()
        for dialog in (
            QDialog(), QMessageBox(), QInputDialog(),
            PruefberichtDialog(Bericht("blattvorlage", pathlib.Path("x.yaml"))),
        ):
            with self.subTest(dialog=type(dialog).__name__):
                dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
                dialog.show()
                self.addCleanup(dialog.close)
                art = dialog.windowHandle().flags() & Qt.WindowType.WindowType_Mask
                self.assertEqual(art, Qt.WindowType.Tool)
                self.assertNotEqual(
                    dialog.windowModality(), Qt.WindowModality.NonModal
                )
                dialog.close()

    def test_ein_hauptfenster_bleibt_ein_hauptfenster(self):
        """Nur Dialoge - kein anderes Fenster wird umgemeldet."""
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QMainWindow

        self._unter_x11()
        fenster = QMainWindow()
        fenster.show()
        self.addCleanup(fenster.close)
        self.assertEqual(
            fenster.windowHandle().flags() & Qt.WindowType.WindowType_Mask,
            Qt.WindowType.Window,
        )

    def test_das_programm_stellt_die_dialoge_beim_start_frei(self):
        """Der Filter muss dort sitzen, wo die Anwendung entsteht."""
        quelle = (pathlib.Path(__file__).resolve().parent.parent
                  / "verteilerly" / "__main__.py").read_text(encoding="utf-8")
        self.assertIn("dialoge_freistellen(anwendung)", quelle)


@unittest.skipIf(ANWENDUNG is None, "PySide6 ist nicht vorhanden")
class TestPassform(unittest.TestCase):
    """Kein Dialog wird größer als der Bildschirm."""

    def setUp(self):
        from verteilerly.blattvorlagen import Blattvorlagen
        from verteilerly.farbcodes import Kabeltypen
        from verteilerly.gui import dialoge

        self.dialoge = dialoge
        self.ordner = tempfile.TemporaryDirectory()
        self.addCleanup(self.ordner.cleanup)
        daten = pathlib.Path(__file__).resolve().parent.parent / "daten"
        projekt = Projekt(verteiler=Verteiler.aus_geometrie(2, 8, 10))
        vorlagen = Vorlagen([Vorlage("klein", "Klein", 1, 4, 10, standard=True)])
        self.alle = {
            "Neuer Verteiler": dialoge.NeuerVerteilerDialog(
                vorlagen, None, pathlib.Path(self.ordner.name)
            ),
            "Projektdaten": dialoge.ProjektdatenDialog(projekt),
            "Vorgaben": dialoge.ProjektdatenDialog(projekt, vorgaben=True),
            "Kabel": dialoge.KabelDialog(
                projekt.verteiler,
                Kabeltypen.laden(daten / "kabeltypen"),
                projekt.verteiler.alle_leisten[0],
                1,
            ),
            "Verteilervorlagen": dialoge.VerteilervorlagenDialog(vorlagen, None),
            "Blattvorlagen": dialoge.BlattvorlagenDialog(
                Blattvorlagen.laden(daten / "blattvorlagen")
            ),
            "Dokumentation": dialoge.DokumentationDialog(),
        }
        for dialog in self.alle.values():
            self.addCleanup(dialog.deleteLater)

    def _zeigen(self, dialog):
        dialog.show()
        ANWENDUNG.processEvents()
        self.addCleanup(dialog.hide)
        return dialog

    def test_keiner_ragt_ueber_den_bildschirm_hinaus(self):
        from verteilerly.gui import passform

        for name, dialog in self.alle.items():
            with self.subTest(dialog=name):
                self._zeigen(dialog)
                mass = passform.hoechstmass(dialog)
                self.assertLessEqual(dialog.width(), mass.width())
                self.assertLessEqual(dialog.height(), mass.height())

    def test_die_projektdaten_rollen_statt_ueberzulaufen(self):
        """Die Felder passen nicht auf 800 Bildpunkte Höhe — also rollen sie.

        Die Vorgaben taugen dafür nicht mehr: seit die eigenen Felder in
        der Blattvorlage stehen, ist der Dialog dort kurz genug.
        """
        dialog = self._zeigen(self.alle["Projektdaten"])
        self.assertIsNotNone(dialog.rollbereich)
        self.assertTrue(dialog.rollbereich.verticalScrollBar().isVisible())

    def test_mit_platz_ist_kein_balken_zu_sehen(self):
        dialog = self._zeigen(self.alle["Projektdaten"])
        dialog.resize(dialog.width(), dialog.rollbereich.widget().sizeHint().height() * 2)
        ANWENDUNG.processEvents()
        self.assertFalse(dialog.rollbereich.verticalScrollBar().isVisible())

    def test_die_knopfleiste_rollt_nicht_weg(self):
        """Übernehmen und Abbrechen stehen außerhalb des Rollbereichs."""
        from PySide6.QtWidgets import QDialogButtonBox

        for name in ("Vorgaben", "Neuer Verteiler"):
            with self.subTest(dialog=name):
                dialog = self._zeigen(self.alle[name])
                leiste = dialog.findChild(QDialogButtonBox)
                self.assertIsNotNone(leiste)
                self.assertFalse(
                    dialog.rollbereich.isAncestorOf(leiste),
                    "die Knopfleiste steckt im Rollbereich",
                )
                self.assertLessEqual(
                    leiste.mapTo(dialog, leiste.rect().bottomLeft()).y(),
                    dialog.height(),
                )

    def test_ein_zu_grosser_dialog_wird_gestutzt(self):
        from verteilerly.gui import passform

        dialog = self._zeigen(self.alle["Vorgaben"])
        flaeche = passform.freie_flaeche(dialog)
        dialog.resize(flaeche.width() + 400, flaeche.height() + 400)
        self.assertTrue(passform.einpassen(dialog))
        self.assertLessEqual(dialog.width(), flaeche.width())
        self.assertLessEqual(dialog.height(), flaeche.height())

    def test_was_daneben_steht_wird_hereingeschoben(self):
        from verteilerly.gui import passform

        dialog = self._zeigen(self.alle["Kabel"])
        flaeche = passform.freie_flaeche(dialog)
        dialog.move(flaeche.right() - 20, flaeche.bottom() - 20)
        passform.einpassen(dialog)
        self.assertTrue(
            flaeche.contains(dialog.frameGeometry()),
            f"{dialog.frameGeometry()} liegt nicht in {flaeche}",
        )

    def test_ein_passender_dialog_bleibt_wie_er_ist(self):
        from verteilerly.gui import passform

        dialog = self._zeigen(self.alle["Kabel"])
        vorher = dialog.geometry()
        self.assertFalse(passform.einpassen(dialog))
        self.assertEqual(dialog.geometry(), vorher)


@unittest.skipIf(ANWENDUNG is None, "PySide6 ist nicht vorhanden")
class TestToolsMenue(unittest.TestCase):
    """Vorlagen prüfen, bevor sie ins Programm kommen."""

    def setUp(self):
        from verteilerly.gui.hauptfenster import Hauptfenster

        self.fenster = Hauptfenster()
        bauteil_zurueckgeben(self, self.fenster)
        self.ordner = tempfile.TemporaryDirectory()
        self.addCleanup(self.ordner.cleanup)
        self.ziel = pathlib.Path(self.ordner.name)

    def _menue(self):
        return next(
            a.menu() for a in self.fenster.menuBar().actions()
            if "Tools" in a.text()
        )

    def test_das_menue_folgt_auf_die_ansicht(self):
        """Tools nach Ansicht; dahinter die Erweiterungen, zuletzt die Hilfe."""
        namen = [
            a.text().replace("&", "") for a in self.fenster.menuBar().actions()
        ]
        self.assertEqual(
            namen[-4:], ["Ansicht", "Tools", "Erweiterungen", "Hilfe"], namen
        )

    def test_je_vorlagenart_ein_eintrag(self):
        from verteilerly.pruefung import ARTEN

        # Vor dem Trenner stehen die Prüfungen, dahinter das Anmelden
        # bei der Dateiverwaltung.
        eintraege = []
        for handlung in self._menue().actions():
            if handlung.isSeparator():
                break
            eintraege.append(handlung.text())
        self.assertEqual(len(eintraege), len(ARTEN))
        for eintrag, (_art, wie) in zip(eintraege, ARTEN):
            with self.subTest(eintrag=eintrag):
                self.assertTrue(eintrag.startswith(wie), eintrag)
                self.assertIn("prüfen", eintrag)

    def test_dahinter_steht_die_auskunft_zur_dateiverknuepfung(self):
        texte = [
            a.text().replace("&", "") for a in self._menue().actions() if a.text()
        ]
        self.assertEqual(texte[-1], "Projektdateien verknüpfen…")

    def _pruefen(self, stelle: int, datei: pathlib.Path):
        """Klickt einen Eintrag und fängt Dateidialog und Bericht ab."""
        from verteilerly.gui import hauptfenster

        gezeigt = {}
        with mock.patch.object(hauptfenster.QFileDialog, "getOpenFileName",
                               return_value=(str(datei), "")), \
             mock.patch.object(
                 hauptfenster.PruefberichtDialog, "exec",
                 lambda dialog: gezeigt.update(
                     text=dialog.text.toPlainText(), bericht=dialog.bericht
                 )):
            self._menue().actions()[stelle].trigger()
        return gezeigt

    def test_eine_gute_blattvorlage_wird_vorgelesen(self):
        datei = self.ziel / "eng.yaml"
        datei.write_text(
            "id: eng\nname: Eng\nspalten: [stift, rangierung]\n", encoding="utf-8"
        )
        gezeigt = self._pruefen(1, datei)
        self.assertTrue(gezeigt["bericht"].gut)
        self.assertIn("stift, rangierung", gezeigt["text"])
        self.assertIn("Ordnung", self.fenster.statusBar().currentMessage())

    def test_ein_fehler_steht_im_bericht_und_in_der_statuszeile(self):
        datei = self.ziel / "kaputt.yaml"
        datei.write_text("id: x\nname: X\nbuchten_je_blatt: 0\n", encoding="utf-8")
        gezeigt = self._pruefen(1, datei)
        self.assertFalse(gezeigt["bericht"].gut)
        self.assertIn("buchten_je_blatt", gezeigt["text"])
        self.assertIn("nicht lesen", self.fenster.statusBar().currentMessage())

    def test_ein_abgebrochener_dateidialog_tut_nichts(self):
        from verteilerly.gui import hauptfenster

        gezeigt = []
        with mock.patch.object(hauptfenster.QFileDialog, "getOpenFileName",
                               return_value=("", "")), \
             mock.patch.object(hauptfenster.PruefberichtDialog, "exec",
                               lambda dialog: gezeigt.append(dialog)):
            self._menue().actions()[0].trigger()
        self.assertEqual(gezeigt, [])

    def test_der_dateidialog_geht_beim_passenden_ordner_auf(self):
        ordner = self.fenster._pruefordner("blattvorlage")
        self.assertTrue(ordner.is_dir())
        self.assertEqual(ordner.name, "blattvorlagen")

    def _alte_vorlage(self) -> pathlib.Path:
        datei = self.ziel / "alt.yaml"
        datei.write_text(
            "id: alt\nname: Alt\neigene_felder: [Auftrag]\n"
            "schriftfeld:\n  - [firma, eigene]\n",
            encoding="utf-8",
        )
        return datei

    def test_eine_alte_vorlage_bekommt_den_knopf(self):
        """Ohne etwas aufzufrischen gibt es den Knopf nicht."""
        from verteilerly.gui.dialoge import PruefberichtDialog
        from verteilerly.pruefung import pruefen

        dialog = PruefberichtDialog(pruefen(self._alte_vorlage(), "blattvorlage"))
        self.addCleanup(dialog.close)
        self.assertIsNotNone(dialog.auffrischen)
        self.assertIn("Aufzufrischen", dialog.text.toPlainText())

        heil = self.ziel / "heil.yaml"
        heil.write_text("id: heil\nname: Heil\n", encoding="utf-8")
        ohne = PruefberichtDialog(pruefen(heil, "blattvorlage"))
        self.addCleanup(ohne.close)
        self.assertIsNone(ohne.auffrischen)

    def test_der_knopf_frischt_auf_und_zeigt_den_neuen_bericht(self):
        from verteilerly.gui import dialoge
        from verteilerly.gui.dialoge import PruefberichtDialog
        from verteilerly.pruefung import SICHERUNG, pruefen

        datei = self._alte_vorlage()
        dialog = PruefberichtDialog(pruefen(datei, "blattvorlage"))
        self.addCleanup(dialog.close)
        with mock.patch.object(
            dialoge, "frage", return_value=QMessageBox.StandardButton.Yes
        ):
            dialog.auffrischen.click()
        self.assertTrue(dialog.aufgefrischt)
        self.assertEqual(dialog.bericht.aufzufrischen, [])
        self.assertIn("Ordnung", dialog.urteil.text())
        self.assertFalse(dialog.auffrischen.isEnabled())
        self.assertIn("Auftrag", datei.read_text(encoding="utf-8"))
        self.assertTrue((self.ziel / ("alt.yaml" + SICHERUNG)).exists())

    def test_wer_abbricht_behaelt_seine_datei(self):
        from verteilerly.gui import dialoge
        from verteilerly.gui.dialoge import PruefberichtDialog
        from verteilerly.pruefung import pruefen

        datei = self._alte_vorlage()
        vorher = datei.read_text(encoding="utf-8")
        dialog = PruefberichtDialog(pruefen(datei, "blattvorlage"))
        self.addCleanup(dialog.close)
        with mock.patch.object(
            dialoge, "frage", return_value=QMessageBox.StandardButton.Cancel
        ):
            dialog.auffrischen.click()
        self.assertFalse(dialog.aufgefrischt)
        self.assertEqual(datei.read_text(encoding="utf-8"), vorher)


@unittest.skipIf(ANWENDUNG is None, "PySide6 ist nicht vorhanden")
class TestVerteilervorlagenDialog(unittest.TestCase):
    """Verteilervorlagen umbenennen, löschen, zurückholen."""

    def setUp(self):
        from verteilerly.gui.dialoge import VerteilervorlagenDialog
        from verteilerly.vorlagen import vorlage_speichern

        self.ordner = tempfile.TemporaryDirectory()
        self.addCleanup(self.ordner.cleanup)
        self.ziel = pathlib.Path(self.ordner.name)
        self.vorlagen = Vorlagen([
            Vorlage("klein", "Klein", 1, 4, 10, standard=True),
            Vorlage("gross", "Groß", 2, 8, 10),
        ])
        for vorlage in self.vorlagen.alle:
            vorlage_speichern(vorlage, self.ziel)
        self.dialog = VerteilervorlagenDialog(self.vorlagen, self.ziel)

    def _waehlen(self, kennung):
        stelle = next(
            i for i in range(self.dialog.liste.count())
            if self.dialog.liste.item(i).data(Qt.ItemDataRole.UserRole) == kennung
        )
        self.dialog.liste.setCurrentRow(stelle)

    def test_die_liste_zeigt_alle_vorlagen(self):
        self.assertEqual(self.dialog.liste.count(), 2)
        self.assertIn("Bucht", self.dialog.hinweis.text())

    def test_umbenennen_aendert_namen_und_datei(self):
        from verteilerly.gui import dialoge

        self._waehlen("gross")
        with mock.patch.object(
            dialoge.QInputDialog, "getText", return_value=("Keller", True)
        ):
            self.dialog.umbenennen()
        self.assertEqual(self.dialog.umbenannt, {"gross": "Keller"})
        self.assertEqual(self.vorlagen.holen("gross").name, "Keller")
        self.assertIn("Keller", Vorlagen.laden(self.ziel).holen("gross").name)

    def test_abgebrochenes_umbenennen_aendert_nichts(self):
        from verteilerly.gui import dialoge

        self._waehlen("gross")
        with mock.patch.object(
            dialoge.QInputDialog, "getText", return_value=("Keller", False)
        ):
            self.dialog.umbenennen()
        self.assertEqual(self.dialog.umbenannt, {})
        self.assertEqual(self.vorlagen.holen("gross").name, "Groß")

    def test_loeschen_fragt_nach_und_nimmt_sie_aus_der_liste(self):
        from verteilerly.gui import dialoge

        self._waehlen("klein")
        with mock.patch.object(
            dialoge, "frage", return_value=QMessageBox.StandardButton.Yes
        ):
            self.dialog.loeschen()
        self.assertEqual(self.dialog.geloescht, ["klein"])
        self.assertEqual(self.dialog.liste.count(), 1)
        self.assertFalse((self.ziel / "klein.yaml").exists())

    def test_ein_nein_laesst_die_vorlage_stehen(self):
        from verteilerly.gui import dialoge

        self._waehlen("klein")
        with mock.patch.object(
            dialoge, "frage", return_value=QMessageBox.StandardButton.No
        ):
            self.dialog.loeschen()
        self.assertEqual(self.dialog.geloescht, [])
        self.assertTrue((self.ziel / "klein.yaml").exists())

    def test_wiederherstellen_meldet_sich_und_schliesst(self):
        from verteilerly.gui import dialoge

        with mock.patch.object(
            dialoge, "frage", return_value=QMessageBox.StandardButton.Yes
        ):
            self.dialog.wiederherstellen()
        self.assertTrue(self.dialog.wiederhergestellt)

    def test_ohne_ordner_bleibt_nur_das_ansehen(self):
        from verteilerly.gui.dialoge import VerteilervorlagenDialog

        dialog = VerteilervorlagenDialog(self.vorlagen, None)
        self.assertFalse(dialog.umbenennen_knopf.isEnabled())
        self.assertFalse(dialog.loeschen_knopf.isEnabled())


if __name__ == "__main__":
    unittest.main()


@unittest.skipIf(ANWENDUNG is None, "PySide6 ist nicht vorhanden")
class TestRueckgaengig(unittest.TestCase):
    """Die letzte Änderung am Verteiler zurücknehmen und wieder holen."""

    def setUp(self):
        from verteilerly.gui.hauptfenster import Hauptfenster

        self.fenster = Hauptfenster()
        self.addCleanup(self._schliessen)
        self.verteiler = Verteiler.aus_geometrie(1, 3, 10, name="Probe")
        self.kabel = self.verteiler.kabel_anlegen("Leitung", 1, 1, 4)
        self.fenster._projekt_setzen(Projekt(verteiler=self.verteiler), None)

    def _schliessen(self):
        self.fenster.veraendert = False
        self.fenster.close()

    def _leiste_des_kabels(self):
        kabel = self.fenster.projekt.verteiler.kabel[0]
        return kabel.abschnitte[0].leiste

    def _aendern(self):
        """Eine Änderung, wie sie die Bedienung macht."""
        self.fenster._kabel_umlegen(self.fenster.projekt.verteiler.kabel[0], 2, 5, False)

    def test_am_anfang_gibt_es_nichts_zurueckzunehmen(self):
        f = self.fenster
        self.assertFalse(f.aktion_rueckgaengig.isEnabled())
        self.assertFalse(f.aktion_wiederherstellen.isEnabled())

    def test_eine_aenderung_laesst_sich_zuruecknehmen(self):
        f = self.fenster
        self._aendern()
        self.assertEqual(self._leiste_des_kabels(), 2)
        self.assertTrue(f.aktion_rueckgaengig.isEnabled())
        f.rueckgaengig()
        self.assertEqual(self._leiste_des_kabels(), 1)
        self.assertFalse(f.aktion_rueckgaengig.isEnabled())
        self.assertTrue(f.aktion_wiederherstellen.isEnabled())

    def test_zurueckgenommenes_laesst_sich_wieder_holen(self):
        f = self.fenster
        self._aendern()
        f.rueckgaengig()
        f.wiederherstellen()
        self.assertEqual(self._leiste_des_kabels(), 2)
        self.assertTrue(f.aktion_rueckgaengig.isEnabled())
        self.assertFalse(f.aktion_wiederherstellen.isEnabled())

    def test_nach_einer_neuen_aenderung_ist_der_andere_weg_gegangen(self):
        """Wer zurücknimmt und dann etwas anderes tut, holt nichts mehr."""
        f = self.fenster
        self._aendern()
        f.rueckgaengig()
        from . import einstellung_bewahren

        einstellung_bewahren(self, f.einstellungen, "leisten_schreibweise")
        f.leistenweise_waehlen("buchstaben")
        self.assertFalse(f.aktion_wiederherstellen.isEnabled())

    def test_die_leiste_bleibt_stehen(self):
        f = self.fenster
        f.leistenansicht.leiste_zeigen(3)
        self._aendern()
        f.rueckgaengig()
        self.assertEqual(f.leistenansicht.modell.leiste_nr, 3)

    def test_mehr_als_die_gemerkten_schritte_fallen_hinten_weg(self):
        from verteilerly.gui import hauptfenster as hf

        f = self.fenster
        for nr in range(hf.RUECKGAENGIG_SCHRITTE + 5):
            f.projekt.verteiler.kabel[0].beschriftung = f"Leitung {nr}"
            f._belegung_geaendert()
        self.assertEqual(len(f._rueckgaengig), hf.RUECKGAENGIG_SCHRITTE)

    def test_ein_anderes_projekt_faengt_von_vorn_an(self):
        f = self.fenster
        self._aendern()
        anderer = Verteiler.aus_geometrie(1, 2, 10, name="Zweiter")
        f._projekt_setzen(Projekt(verteiler=anderer), None)
        self.assertFalse(f.aktion_rueckgaengig.isEnabled())
        self.assertFalse(f.aktion_wiederherstellen.isEnabled())

    def test_die_knoepfe_der_leistenansicht_folgen_den_handlungen(self):
        """Auf ihnen steht der Pfeil, im Hinweis der Satz samt Kürzel."""
        f = self.fenster
        zurueck = f.leistenansicht.rueckgaengig_knopf
        self.assertEqual(zurueck.text(), "↶")
        self.assertIn("Rückgängig", zurueck.toolTip())
        self.assertFalse(zurueck.isEnabled())
        self._aendern()
        self.assertTrue(zurueck.isEnabled())
        zurueck.click()
        self.assertEqual(self._leiste_des_kabels(), 1)
        self.assertTrue(f.leistenansicht.wiederherstellen_knopf.isEnabled())


@unittest.skipIf(ANWENDUNG is None, "PySide6 ist nicht vorhanden")
class TestUnlesbareConf(unittest.TestCase):
    """Eine Conf, die sich nicht lesen lässt, wird nicht überschrieben."""

    def setUp(self):
        self.ordner = tempfile.TemporaryDirectory()
        self.addCleanup(self.ordner.cleanup)
        self.datei = pathlib.Path(self.ordner.name) / "Verteilerly.conf"

    def _grund(self):
        from PySide6.QtCore import QSettings
        from verteilerly.gui.hauptfenster import Hauptfenster

        einstellungen = QSettings(str(self.datei), QSettings.Format.IniFormat)
        return Hauptfenster._conf_grund(einstellungen, self.datei)

    def test_eine_fehlende_datei_ist_kein_fehler(self):
        """So fängt jeder erste Start an."""
        self.assertEqual(self._grund(), "")

    def test_eine_gelesene_datei_ist_kein_fehler(self):
        self.datei.write_text("[General]\nthema=dunkel\n", encoding="utf-8")
        self.assertEqual(self._grund(), "")

    def test_eine_datei_ohne_werte_faellt_auf(self):
        """Bytes, aber kein Wert - dann hat Qt sie nicht verstanden."""
        self.datei.write_bytes(b"\x00\x01\x02 kein Ini\n[[[\nthema\n")
        self.assertTrue(self._grund())

    def test_das_fenster_schreibt_nicht_in_eine_unlesbare_datei(self):
        from unittest import mock

        from verteilerly import pfade
        from verteilerly.gui import hauptfenster as hf

        self.datei.write_bytes(b"\x00\x01\x02 kein Ini\n[[[\nthema\n")
        vorher = self.datei.read_bytes()
        gezeigt = []
        with mock.patch.object(pfade, "einstellungsdatei", lambda: self.datei), \
             mock.patch.object(hf.QMessageBox, "warning",
                               lambda *a, **k: gezeigt.append(a)):
            fenster = hf.Hauptfenster()
            self.addCleanup(fenster.close)
            self.assertTrue(fenster.einstellungen_grund)
            self.assertNotEqual(
                pathlib.Path(fenster.einstellungen.fileName()), self.datei
            )
            fenster.thema_anwenden("dunkel")
            fenster.einstellungen.sync()
        self.assertEqual(self.datei.read_bytes(), vorher)
        self.assertTrue(gezeigt, "der Anwender erfährt davon")

    def test_der_startvermerk_sagt_woher_der_lauf_seine_werte_nahm(self):
        from verteilerly.erweiterungen.protokoll import Protokoll

        zeilen = Protokoll()._startzeilen(None)
        self.assertTrue(zeilen[0].startswith("Verteilerly "))
        beisammen = "\n".join(zeilen)
        for stueck in ("Programm:", "Einstellungen:", "Aufruf:", "Arbeitsverzeichnis"):
            self.assertIn(stueck, beisammen)
