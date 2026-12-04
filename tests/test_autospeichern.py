"""Tests zu *Einstellungen ▸ Automatisch speichern*.

Gegen ein echtes Hauptfenster; dessen Conf ist die der Testreihe, der
Schluessel wird darum bewahrt. Der Takt laeuft nie ab - die Reihe hat
keine Ereignisschleife -, geprueft wird, dass er aufgezogen ist, und das
Speichern selbst wird direkt aufgerufen.
"""

from __future__ import annotations

# Erst das Paket: es legt Einstellungs- und Arbeitsordner der
# Testreihe um, bevor etwas aus verteilerly Pfade liest.
from . import TESTHEIM  # noqa: F401

import os
import pathlib
import shutil
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

ANWENDUNG = QApplication.instance() or QApplication([])

from verteilerly import projektdatei  # noqa: E402
from verteilerly.modell import Projekt, Verteiler  # noqa: E402

from . import bauteil_zurueckgeben, einstellung_bewahren  # noqa: E402

SCHLUESSEL = "auto_speichern"


class TestAutomatischSpeichern(unittest.TestCase):
    def setUp(self):
        from verteilerly import pfade
        from verteilerly.gui.hauptfenster import Hauptfenster

        conf = QSettings(str(pfade.einstellungsdatei()), QSettings.Format.IniFormat)
        einstellung_bewahren(self, conf, SCHLUESSEL)
        conf.remove(SCHLUESSEL)
        conf.sync()
        self.fenster = Hauptfenster()
        bauteil_zurueckgeben(self, self.fenster)
        # Beim Schliessen fragte ein geaendertes Fenster modal nach - und
        # offscreen antwortet niemand.
        self.fenster._darf_verwerfen = lambda *a, **k: True
        self.ordner = pathlib.Path(tempfile.mkdtemp(prefix="autospeichern-"))
        self.addCleanup(shutil.rmtree, self.ordner, True)
        self.datei = self.ordner / "Halle.vtly"
        projektdatei.speichern(
            Projekt(verteiler=Verteiler.aus_buchten([(1, 10)], "Halle", "1")),
            self.datei,
        )

    def _oeffnen_und_aendern(self, kabel="Werkstatt"):
        f = self.fenster
        self.assertTrue(f.datei_oeffnen(self.datei))
        f.projekt.verteiler.kabel_anlegen(kabel, 1, 1, 2)
        f._belegung_geaendert()

    def _einschalten(self):
        self.fenster.aktion_auto_speichern.setChecked(True)
        self.fenster.auto_speichern_schalten(True)

    def _kabel_in_der_datei(self):
        return [k.beschriftung for k in projektdatei.laden(self.datei).verteiler.kabel]

    def test_steht_unter_einstellungen_und_ist_von_haus_aus_aus(self):
        f = self.fenster
        self.assertFalse(f.aktion_auto_speichern.isChecked())
        self._oeffnen_und_aendern()
        self.assertFalse(f.speicher_takt.isActive())
        self.assertFalse(f.automatisch_speichern())
        self.assertEqual(self._kabel_in_der_datei(), [])

    def test_eine_aenderung_wird_in_die_datei_geschrieben(self):
        f = self.fenster
        self._einschalten()
        self._oeffnen_und_aendern()
        self.assertTrue(f.speicher_takt.isActive())
        self.assertTrue(f.automatisch_speichern())
        self.assertFalse(f.veraendert)
        self.assertFalse(f.speicher_takt.isActive())
        self.assertEqual(self._kabel_in_der_datei(), ["Werkstatt"])
        self.assertNotIn("•", f.windowTitle())

    def test_der_takt_speichert_von_selbst(self):
        """Mit kurzem Takt und echter Ereignisschleife - ohne Aufruf von Hand."""
        from PySide6.QtTest import QTest

        f = self.fenster
        f.speicher_takt.setInterval(50)
        self._einschalten()
        self._oeffnen_und_aendern()
        for _ in range(60):  # hoechstens drei Sekunden
            if not f.veraendert:
                break
            QTest.qWait(50)
        self.assertFalse(f.veraendert)
        self.assertEqual(self._kabel_in_der_datei(), ["Werkstatt"])

    def test_weitertippen_schiebt_das_speichern_nicht_hinaus(self):
        f = self.fenster
        self._einschalten()
        self._oeffnen_und_aendern()
        with mock.patch.object(f.speicher_takt, "start") as start:
            f.projekt.verteiler.kabel_anlegen("Lager", 1, 3, 2)
            f._belegung_geaendert()
        start.assert_not_called()

    def test_die_schaltung_steht_in_der_conf(self):
        f = self.fenster
        self._einschalten()
        self.assertTrue(f.einstellungen.value(SCHLUESSEL, False, type=bool))
        f.auto_speichern_schalten(False)
        self.assertFalse(f.einstellungen.value(SCHLUESSEL, True, type=bool))

    def test_einschalten_nimmt_schon_geaendertes_mit(self):
        f = self.fenster
        self._oeffnen_und_aendern()
        self.assertFalse(f.speicher_takt.isActive())
        self._einschalten()
        self.assertTrue(f.speicher_takt.isActive())

    def test_ausschalten_haelt_den_takt_an(self):
        f = self.fenster
        self._einschalten()
        self._oeffnen_und_aendern()
        f.aktion_auto_speichern.setChecked(False)
        f.auto_speichern_schalten(False)
        self.assertFalse(f.speicher_takt.isActive())

    def test_zuruecknehmen_wird_auch_gespeichert(self):
        """Jeder Weg, der den Merker setzt, zieht den Takt auf."""
        f = self.fenster
        self._einschalten()
        self._oeffnen_und_aendern()
        self.assertTrue(f.automatisch_speichern())
        f.rueckgaengig()
        self.assertTrue(f.veraendert)
        self.assertTrue(f.speicher_takt.isActive())
        self.assertTrue(f.automatisch_speichern())
        self.assertEqual(self._kabel_in_der_datei(), [])

    def test_ohne_datei_wird_nicht_gefragt(self):
        """Ein nie gespeicherter Verteiler braucht erst *Speichern unter*."""
        f = self.fenster
        self._einschalten()
        f._projekt_setzen(
            Projekt(verteiler=Verteiler.aus_buchten([(1, 10)], "Neu", "1")), None
        )
        f.projekt.verteiler.kabel_anlegen("Werkstatt", 1, 1, 2)
        f._belegung_geaendert()
        with mock.patch(
            "verteilerly.gui.hauptfenster.QFileDialog.getSaveFileName",
            side_effect=AssertionError("kein Dateidialog"),
        ):
            self.assertFalse(f.automatisch_speichern())
        self.assertTrue(f.veraendert)

    def test_schreibgeschuetzt_bleibt_unberuehrt(self):
        f = self.fenster
        self._einschalten()
        self._oeffnen_und_aendern()
        f.schreibschutz_setzen(True)
        self.assertFalse(f.automatisch_speichern())
        self.assertEqual(self._kabel_in_der_datei(), [])

    def test_ein_fehler_haelt_die_arbeit_nicht_an(self):
        """Kein Kasten - der Grund steht in der Statuszeile."""
        f = self.fenster
        self._einschalten()
        self._oeffnen_und_aendern()
        with mock.patch(
            "verteilerly.gui.hauptfenster.projektdatei.speichern",
            side_effect=OSError("Platte voll"),
        ), mock.patch(
            "verteilerly.gui.hauptfenster.QMessageBox.critical",
            side_effect=AssertionError("kein Kasten"),
        ):
            self.assertFalse(f.automatisch_speichern())
        self.assertIn("Platte voll", f.statusBar().currentMessage())
        self.assertTrue(f.veraendert)

    def test_reist_im_paket_mit(self):
        """Eine Vorliebe wie die Update-Pruefung, nichts Heikles."""
        from verteilerly.gui.hauptfenster import _darf_uebernehmen

        self.assertTrue(_darf_uebernehmen(SCHLUESSEL))


if __name__ == "__main__":
    unittest.main()
