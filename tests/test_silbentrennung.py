"""Tests zur Silbentrennung langer Woerter."""

from . import TESTHEIM  # noqa: F401 - lenkt den Arbeitsordner um

import pathlib
import tempfile
import unittest
from unittest import mock

from verteilerly import silbentrennung
from verteilerly.silbentrennung import (
    WEICH,
    muster_lesen,
    ohne_trennstellen,
    silben,
    trennstellen,
)


def _musterdatei(inhalt: str) -> pathlib.Path:
    ordner = pathlib.Path(tempfile.mkdtemp())
    datei = ordner / "hyph_xx.dic"
    datei.write_text(inhalt, encoding="utf-8")
    return datei


class TestLiang(unittest.TestCase):
    """Das Verfahren selbst, an einer Musterdatei aus wenigen Zeilen."""

    def setUp(self):
        # Stufe 1 kennt eine Fuge, Stufe 2 trennt vor "t" und "b" nach
        # einem Vokal und nie "ch".
        self.stufen = muster_lesen(_musterdatei(
            "UTF-8\n"
            "# Kommentar\n"
            "COMPOUNDLEFTHYPHENMIN 2\n"
            "dach1ge\n"
            "NEXTLEVEL\n"
            "a1t\n"
            "e1b\n"
            "c8h\n"
            "1ge\n"
        ))

    def test_beide_stufen_werden_gelesen(self):
        fugen, silbenmuster = self.stufen
        self.assertIn("dachge", fugen.gewichte)
        self.assertIn("at", silbenmuster.gewichte)
        self.assertNotIn("NEXTLEVEL", silbenmuster.gewichte)

    def test_erst_die_fuge_dann_die_silben(self):
        self.assertEqual(silben("dachgebet", self.stufen), ["dach", "ge", "bet"])

    def test_ein_hohes_gerades_gewicht_verbietet(self):
        """c8h schlaegt jedes ungerade Muster an derselben Stelle."""
        stufen = muster_lesen(_musterdatei("UTF-8\nc1h\nc8h\n"))
        self.assertEqual(silben("machen", stufen), ["machen"])

    def test_an_den_raendern_bleiben_zwei_buchstaben(self):
        stufen = muster_lesen(_musterdatei("UTF-8\n1a\n1b\n1c\n1d\n1e\n"))
        self.assertEqual(silben("abcde", stufen), ["ab", "c", "de"])

    def test_eine_datei_ohne_zweite_stufe_traegt_nur_silben(self):
        fugen, silbenmuster = muster_lesen(_musterdatei("UTF-8\na1t\n"))
        self.assertEqual(fugen.gewichte, {})
        self.assertIn("at", silbenmuster.gewichte)

    def test_eine_pat_txt_hat_eine_stufe_und_keinen_kopf(self):
        """Das Format von hyph-utf8: ein Muster je Zeile, UTF-8."""
        ordner = pathlib.Path(tempfile.mkdtemp())
        datei = ordner / "hyph-xx.pat.txt"
        datei.write_text(".ab1c\n\u00e41\u00df\n", encoding="utf-8")
        fugen, silbenmuster = muster_lesen(datei)
        self.assertEqual(fugen.gewichte, {})
        self.assertIn(".abc", silbenmuster.gewichte)
        self.assertIn("\u00e4\u00df", silbenmuster.gewichte)

    def test_iso_8859_1_wird_gelesen(self):
        ordner = pathlib.Path(tempfile.mkdtemp())
        datei = ordner / "hyph_xx.dic"
        datei.write_bytes("ISO8859-1\nä1ß\n".encode("latin-1"))
        _fugen, silbenmuster = muster_lesen(datei)
        self.assertIn("äß", silbenmuster.gewichte)


class TestMitgeliefert(unittest.TestCase):
    """Mit den mitgelieferten Mustern der Trennmustermannschaft."""

    def test_die_musterdatei_ist_da(self):
        datei = silbentrennung.musterdatei()
        self.assertIsNotNone(datei)
        self.assertEqual(datei.name, "hyph-de-1996.pat.txt")

    def test_wortfugen_werden_richtig_getrennt(self):
        """Daran scheiterten die Muster von LibreOffice (Stand 2017)."""
        for wort, erwartet in (
            ("Dachgeschoss", "Dach-ge-schoss"),
            ("Technikraum", "Tech-nik-raum"),
            ("Hausanschluss", "Haus-an-schluss"),
            ("Telefonanlage", "Te-le-fon-an-la-ge"),
        ):
            with self.subTest(wort=wort):
                self.assertEqual(trennstellen(wort).replace(WEICH, "-"), erwartet)

    def test_ein_langes_wort_bekommt_seine_silben(self):
        self.assertEqual(
            trennstellen("Brandmeldezentrale").split(WEICH),
            ["Brand", "mel", "de", "zen", "tra", "le"],
        )

    def test_gross_und_umlaut_bleiben_erhalten(self):
        getrennt = trennstellen("Außenstelle Videoüberwachung")
        self.assertEqual(ohne_trennstellen(getrennt), "Außenstelle Videoüberwachung")
        self.assertIn(WEICH, getrennt)

    def test_kurze_woerter_ziffern_und_kurzzeichen_bleiben_ganz(self):
        for text in ("Kabel 12", "J-Y(St)Y 2x2x0,8", "BMZ", "Halle Ost"):
            with self.subTest(text=text):
                self.assertEqual(trennstellen(text), text)

    def test_ohne_musterdatei_bleibt_der_text(self):
        silbentrennung._stufen.cache_clear()
        silbentrennung.trennstellen.cache_clear()
        self.addCleanup(silbentrennung.trennstellen.cache_clear)
        self.addCleanup(silbentrennung._stufen.cache_clear)
        with mock.patch.object(silbentrennung, "musterdatei", return_value=None):
            self.assertEqual(trennstellen("Brandmeldezentrale"), "Brandmeldezentrale")


if __name__ == "__main__":
    unittest.main()
