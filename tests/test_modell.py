"""Tests zum Datenmodell."""

# Erst das Paket: es legt Einstellungs- und Arbeitsordner der
# Testreihe um, bevor etwas aus verteilerly Pfade liest.
from . import TESTHEIM  # noqa: F401

import pathlib
import unittest

from verteilerly import modell, schreibweisen
from verteilerly.modell import (
    RANGIERVORLAGEN,
    Aderadresse,
    Kabel,
    Kabelabschnitt,
    ModellFehler,
    Projekt,
    UeberlaufFehler,
    Verteiler,
    adressen_lesen,
    adressen_schreiben,
)


class TestGeometrie(unittest.TestCase):
    def test_mustermasse(self):
        """Die drei Muster ergeben ihre bekannte DA-Zahl."""
        for buchten, leisten, da, erwartet in [
            (1, 4, 10, 40),   # 40 DA in vier Leisten
            (1, 2, 20, 40),   # 40 DA in zwei Leisten
            (2, 6, 10, 120),  # 120 DA in zwei Buchten
        ]:
            with self.subTest(geometrie=(buchten, leisten, da)):
                self.assertEqual(
                    Verteiler.aus_geometrie(buchten, leisten, da).da_gesamt, erwartet
                )

    def test_leisten_laufen_ueber_buchten_durch(self):
        """Bucht 1 traegt Leiste 1-6, Bucht 2 die Leisten 7-12."""
        v = Verteiler.aus_geometrie(2, 6, 10)
        self.assertEqual([l.nummer for l in v.buchten[0].leisten], list(range(1, 7)))
        self.assertEqual([l.nummer for l in v.buchten[1].leisten], list(range(7, 13)))

    def test_leere_geometrie_abgelehnt(self):
        with self.assertRaises(ModellFehler):
            Verteiler.aus_geometrie(1, 0, 10)

    def test_unbekannte_leiste(self):
        v = Verteiler.aus_geometrie(1, 4, 10)
        with self.assertRaises(ModellFehler):
            v.leiste(5)
        with self.assertRaises(ModellFehler):
            v.leiste(1).stift(11)


class TestAderadresse(unittest.TestCase):
    def test_lesen_und_schreiben(self):
        """Format '<Leiste> <Stift><Ader>'."""
        adresse = Aderadresse.parse("3 2a")
        self.assertEqual((adresse.leiste, adresse.stift, adresse.seite), (3, 2, "a"))
        self.assertEqual(str(adresse), "3 2a")

    def test_toleriert_leerraum_und_grossschreibung(self):
        self.assertEqual(str(Aderadresse.parse("  12   7B ")), "12 7b")

    def test_liest_jede_schreibweise(self):
        """Getippt werden darf jede Form, gleich welche eingestellt ist."""
        gemeint = Aderadresse(3, 2, "a")
        for text in ["3 2a", "L3 2a", "L3-2a", "l3-2a", "3-2a"]:
            with self.subTest(text=text):
                self.assertEqual(Aderadresse.parse(text), gemeint)

    def test_schreibt_in_der_gewaehlten_schreibweise(self):
        adresse = Aderadresse(3, 2, "a")
        self.assertEqual(adresse.anzeige(schreibweisen.EINFACH), "3 2a")
        self.assertEqual(adresse.anzeige(schreibweisen.STRICH), "3-2a")
        self.assertEqual(adresse.anzeige(schreibweisen.MIT_L), "L3 2a")
        self.assertEqual(adresse.anzeige(schreibweisen.MIT_STRICH), "L3-2a")
        # Ohne Angabe bleibt es bei der Grundform - so steht es auch in
        # der Projektdatei.
        self.assertEqual(adresse.anzeige(), str(adresse))

    def test_unlesbares_abgelehnt(self):
        for text in ["", "3", "3 2c", "abc", "3 2a x"]:
            with self.subTest(text=text), self.assertRaises(ModellFehler):
                Aderadresse.parse(text)

    def test_die_leiste_darf_ihr_buchstabe_sein(self):
        """Wer Buchstaben eingestellt hat, tippt auch welche."""
        self.assertEqual(Aderadresse.parse("C 2a"), Aderadresse(3, 2, "a"))
        self.assertEqual(Aderadresse.parse("c-2a"), Aderadresse(3, 2, "a"))
        # Ein einzelnes L ist die Leiste, kein Zierat - mit Nummer dahinter
        # bleibt es der Zierat.
        self.assertEqual(Aderadresse.parse("L 2a"), Aderadresse(12, 2, "a"))
        self.assertEqual(Aderadresse.parse("L3 2a"), Aderadresse(3, 2, "a"))

    def test_buchstaben_stehen_auch_in_der_anzeige(self):
        from verteilerly.modell import LEISTEN_BUCHSTABEN

        adresse = Aderadresse(3, 2, "a")
        self.assertEqual(
            adresse.anzeige(schreibweisen.MIT_L, LEISTEN_BUCHSTABEN), "LC 2a"
        )
        self.assertEqual(adresse.anzeige(None, LEISTEN_BUCHSTABEN), "C 2a")
        # Gespeichert wird weiter die Nummer.
        self.assertEqual(str(adresse), "3 2a")


class TestLeistennamen(unittest.TestCase):
    """Leisten heißen 1, 2, 3 - oder A, B, C."""

    def test_aus_der_nummer_wird_ein_buchstabe(self):
        from verteilerly.modell import LEISTEN_BUCHSTABEN, leistenname

        namen = [leistenname(n, LEISTEN_BUCHSTABEN) for n in (1, 3, 26, 27, 28, 53)]
        self.assertEqual(namen, ["A", "C", "Z", "AA", "AB", "BA"])
        # Gezählt bleibt gezählt.
        self.assertEqual(leistenname(3), "3")

    def test_und_wieder_zurueck(self):
        from verteilerly.modell import (
            LEISTEN_BUCHSTABEN,
            leistenname,
            leistennummer,
        )

        for nummer in (1, 2, 26, 27, 100):
            with self.subTest(nummer=nummer):
                self.assertEqual(
                    leistennummer(leistenname(nummer, LEISTEN_BUCHSTABEN)), nummer
                )
        self.assertEqual(leistennummer("12"), 12)
        self.assertEqual(leistennummer("c"), 3)

    def test_was_keine_leiste_ist_wird_abgewiesen(self):
        from verteilerly.modell import leistennummer

        for text in ("", "  ", "A1", "-", "Ä"):
            with self.subTest(text=text), self.assertRaises(ModellFehler):
                leistennummer(text)

    def test_das_projekt_kennt_seine_schreibweise(self):
        from verteilerly.modell import LEISTEN_BUCHSTABEN, Projekt

        projekt = Projekt(verteiler=Verteiler.aus_geometrie(1, 2, 10))
        self.assertEqual(projekt.leistenname(2), "2")
        projekt.leisten_schreibweise = LEISTEN_BUCHSTABEN
        self.assertEqual(projekt.leistenname(2), "B")


class TestKabel(unittest.TestCase):
    def setUp(self):
        self.v = Verteiler.aus_geometrie(1, 4, 10)

    def test_anlegen_und_belegung(self):
        kabel = self.v.kabel_anlegen("4DA zu Wohnzimmer", 1, 1, 4)
        self.assertEqual(kabel.da_aufgelegt, 4)
        self.assertIs(self.v.kabel_an(1, 4), kabel)
        self.assertIsNone(self.v.kabel_an(1, 5))

    def test_freie_startposition_und_mehrere_kabel(self):
        """Mehrere Kabel je Leiste, Startposition frei."""
        self.v.kabel_anlegen("erstes", 1, 1, 4)
        zweites = self.v.kabel_anlegen("zweites", 1, 5, 2)
        self.assertEqual(zweites.abschnitte[0].start_da, 5)
        self.assertEqual(len(self.v.kabel), 2)

    def test_ueberlappung_abgelehnt(self):
        self.v.kabel_anlegen("erstes", 1, 1, 4)
        with self.assertRaises(ModellFehler):
            self.v.kabel_anlegen("zweites", 1, 4, 2)

    def test_ueberlauf_meldet_rest(self):
        """Passt es nicht, wird mit passend/rest gefragt."""
        with self.assertRaises(UeberlaufFehler) as gefangen:
            self.v.kabel_anlegen("6DA", 1, 8, 6)
        self.assertEqual((gefangen.exception.passend, gefangen.exception.rest), (3, 3))

    def test_fortsetzung_auf_anderer_leiste(self):
        """Der Rest laeuft auf einer waehlbaren Leiste weiter."""
        kabel = self.v.kabel_anlegen_mehrteilig(
            "6DA ueber zwei Leisten",
            [Kabelabschnitt(1, 8, 3), Kabelabschnitt(2, 1, 3)],
        )
        self.assertEqual(kabel.da_aufgelegt, 6)
        self.assertFalse(kabel.gekuerzt)
        # Die Kabel-DA zaehlt ueber den Leistenwechsel hinweg durch.
        self.assertEqual(
            kabel.positionen(),
            [(1, 1, 8), (2, 1, 9), (3, 1, 10), (4, 2, 1), (5, 2, 2), (6, 2, 3)],
        )

    def test_rest_verfaellt(self):
        """Nur der passende Teil wird aufgelegt."""
        kabel = self.v.kabel_anlegen_mehrteilig(
            "6DA, Rest verfaellt", [Kabelabschnitt(1, 8, 3)], da_gesamt=6
        )
        self.assertEqual(kabel.da_aufgelegt, 3)
        self.assertTrue(kabel.gekuerzt)

    def test_kuerzen(self):
        """Von einem 6-DA-Kabel werden nur 5 DA aufgelegt."""
        kabel = self.v.kabel_anlegen("6DA, 5 aufgelegt", 1, 1, 5, da_gesamt=6)
        self.assertEqual((kabel.da_gesamt, kabel.da_aufgelegt), (6, 5))
        self.assertTrue(kabel.gekuerzt)
        self.assertIsNone(self.v.kabel_an(1, 6))

    def test_mehr_auflegen_als_das_kabel_hat(self):
        with self.assertRaises(ModellFehler):
            self.v.kabel_anlegen("4DA", 1, 1, 5, da_gesamt=4)


class TestRangierung(unittest.TestCase):
    def setUp(self):
        self.v = Verteiler.aus_geometrie(1, 4, 10)
        self.a = Aderadresse.parse("1 1a")
        self.b = Aderadresse.parse("3 2a")

    def test_gegenstelle_ohne_zweiten_datensatz(self):
        """Ein Objekt, an beiden Enden sichtbar."""
        self.v.rangierung_anlegen(self.a, self.b)
        self.assertEqual(len(self.v.rangierungen), 1)
        self.assertEqual([str(z) for z in self.v.ziele_von(self.a)], ["3 2a"])
        self.assertEqual([str(z) for z in self.v.ziele_von(self.b)], ["1 1a"])

    def test_zwei_rangierungen_je_feld(self):
        """Bis zu zwei - die dritte wird abgewiesen."""
        self.v.rangierung_anlegen(self.a, self.b)
        self.v.rangierung_anlegen(self.a, Aderadresse.parse("4 5a"))
        self.assertEqual(len(self.v.ziele_von(self.a)), 2)
        with self.assertRaises(ModellFehler):
            self.v.rangierung_anlegen(self.a, Aderadresse.parse("2 7a"))

    def test_loeschen_wirkt_auf_beide_enden(self):
        """Es kann keine halbe Rangierung zurueckbleiben."""
        self.v.rangierung_anlegen(self.a, self.b)
        self.v.rangierung_entfernen(self.b, self.a)  # Richtung egal
        self.assertEqual(self.v.ziele_von(self.a), [])
        self.assertEqual(self.v.ziele_von(self.b), [])

    def test_pruefungen(self):
        """Selbstbezug, unbekanntes Ziel, Doppeleintrag."""
        with self.assertRaises(ModellFehler):
            self.v.rangierung_anlegen(self.a, self.a)
        with self.assertRaises(ModellFehler):
            self.v.rangierung_anlegen(self.a, Aderadresse.parse("9 1a"))
        self.v.rangierung_anlegen(self.a, self.b)
        with self.assertRaises(ModellFehler):
            self.v.rangierung_anlegen(self.b, self.a)

    def test_entfernen_was_es_nicht_gibt(self):
        with self.assertRaises(ModellFehler):
            self.v.rangierung_entfernen(self.a, self.b)


class TestAdresstexte(unittest.TestCase):
    """Die Rangierspalte wird getippt - Text hin und zurueck."""

    def test_zwei_adressen_lesen(self):
        self.assertEqual(
            adressen_lesen("3 2a   5 4a"),
            [Aderadresse(3, 2, "a"), Aderadresse(5, 4, "a")],
        )

    def test_leerer_text_ergibt_nichts(self):
        self.assertEqual(adressen_lesen("   "), [])

    def test_schreiben_ist_die_umkehrung(self):
        text = "3 2a   5 4b"
        self.assertEqual(adressen_schreiben(adressen_lesen(text)), text)

    def test_fremder_text_wird_abgewiesen(self):
        for text in ["3 2a xyz", "Leiste 3", "3 2c"]:
            with self.subTest(text=text), self.assertRaises(ModellFehler):
                adressen_lesen(text)


class TestVermerk(unittest.TestCase):
    """Im Rangierfeld darf auch ein Freitext stehen."""

    def setUp(self):
        self.v = Verteiler.aus_geometrie(1, 4, 10)
        self.a = Aderadresse.parse("1 1a")
        self.b = Aderadresse.parse("3 2a")

    def test_vermerk_steht_neben_dem_ziel(self):
        self.v.rangierung_anlegen(self.a, self.b)
        self.v.vermerk_setzen(self.a, "zur Klemmleiste")
        self.assertEqual(
            self.v.rangiereintraege(self.a), ["3 2a", "zur Klemmleiste"]
        )
        self.assertEqual(self.v.rangierfeld(self.a), "3 2a   zur Klemmleiste")

    def test_vermerk_behaelt_sein_feld(self):
        """Die Einträge tauschen die Plätze nicht."""
        self.v.vermerk_setzen(self.a, "extern", zuerst=True)
        self.v.rangierung_anlegen(self.a, self.b)
        self.assertEqual(self.v.rangiereintraege(self.a), ["extern", "3 2a"])

    def test_vermerk_wird_nicht_gespiegelt(self):
        """Er meint kein Ziel - die Gegenstelle geht ihn nichts an."""
        self.v.vermerk_setzen(self.a, "extern")
        self.assertEqual(self.v.ader(self.b).vermerk, "")

    def test_zwei_vermerke_fuellen_beide_felder(self):
        self.v.vermerke_setzen(self.a, ["direkt", "12k"])
        self.assertEqual(self.v.rangiereintraege(self.a), ["direkt", "12k"])
        self.assertEqual(self.v.rangierfeld(self.a), "direkt   12k")

    def test_zwei_vermerke_neben_einem_ziel_gehen_nicht(self):
        self.v.rangierung_anlegen(self.a, self.b)
        with self.assertRaises(ModellFehler):
            self.v.vermerke_setzen(self.a, ["direkt", "12k"])
        self.assertEqual(self.v.ader(self.a).vermerk2, "")

    def test_ein_einzelner_vermerk_raeumt_den_zweiten(self):
        self.v.vermerke_setzen(self.a, ["direkt", "12k"])
        self.v.vermerk_setzen(self.a, "defekt")
        self.assertEqual(self.v.rangiereintraege(self.a), ["defekt"])

    def test_fremde_vermerke_sehen_auch_den_zweiten(self):
        from verteilerly.modell import Projekt, fremde_vermerke

        self.v.vermerke_setzen(self.a, ["direkt", "zur Wand"])
        self.assertEqual(
            fremde_vermerke(Projekt(verteiler=self.v), ["direkt"]), ["zur Wand"]
        )

    def test_ohne_freies_feld_wird_abgewiesen(self):
        self.v.rangierung_anlegen(self.a, self.b)
        self.v.rangierung_anlegen(self.a, Aderadresse.parse("4 5b"))
        with self.assertRaises(ModellFehler):
            self.v.vermerk_setzen(self.a, "passt nicht mehr")

    def test_leeren_raeumt_auch_die_stelle(self):
        self.v.vermerk_setzen(self.a, "extern", zuerst=True)
        self.v.vermerk_setzen(self.a, "")
        self.assertEqual(self.v.rangiereintraege(self.a), [])
        self.assertFalse(self.v.ader(self.a).vermerk_zuerst)

    def test_vermerk_folgt_der_schreibweise_nicht(self):
        self.v.rangierung_anlegen(self.a, self.b)
        self.v.vermerk_setzen(self.a, "extern")
        self.assertEqual(
            self.v.rangiereintraege(self.a, schreibweisen.MIT_STRICH),
            ["L3-2a", "extern"],
        )


class TestErsteDaDesKabels(unittest.TestCase):
    """Wo ein Kabel auf einer Leiste anfaengt."""

    def setUp(self):
        self.v = Verteiler.aus_geometrie(1, 3, 10)
        self.kabel = self.v.kabel_anlegen("Haus 7", 2, 4, 4)
        self.lang = self.v.kabel_anlegen_mehrteilig(
            "Ueberlauf", [Kabelabschnitt(1, 8, 3), Kabelabschnitt(2, 1, 3)]
        )

    def test_der_anfang_des_abschnitts(self):
        self.assertEqual(self.kabel.erste_da(2), 4)

    def test_je_leiste_ein_anderer_anfang(self):
        self.assertEqual(self.lang.erste_da(1), 8)
        self.assertEqual(self.lang.erste_da(2), 1)

    def test_auf_einer_fremden_leiste_nichts(self):
        self.assertIsNone(self.kabel.erste_da(1))

    def test_mehrere_abschnitte_auf_einer_leiste(self):
        """Gefragt ist der kleinste Anfang, nicht der erste in der Liste."""
        kabel = Kabel("Zwei Stuecke", [Kabelabschnitt(3, 7, 2), Kabelabschnitt(3, 2, 2)])
        self.assertEqual(kabel.erste_da(3), 2)


class TestFremdeVermerke(unittest.TestCase):
    """Welche Vermerke in keiner Vorlage stehen."""

    def setUp(self):
        self.projekt = Projekt(verteiler=Verteiler.aus_geometrie(1, 2, 10))
        self.v = self.projekt.verteiler

    def _vermerk(self, adresse, text):
        self.v.vermerk_setzen(Aderadresse.parse(adresse), text)

    def test_nur_was_keine_vorlage_kennt(self):
        self._vermerk("1 1a", "direkt")
        self._vermerk("1 2a", "zur Klemmleiste")
        self.assertEqual(
            modell.fremde_vermerke(self.projekt, RANGIERVORLAGEN),
            ["zur Klemmleiste"],
        )

    def test_gross_und_klein_sind_dieselbe_vorlage(self):
        self._vermerk("1 1a", "Direkt")
        self.assertEqual(modell.fremde_vermerke(self.projekt, RANGIERVORLAGEN), [])

    def test_jeder_text_steht_nur_einmal(self):
        self._vermerk("1 1a", "n.b.")
        self._vermerk("1 2b", "n.b.")
        self._vermerk("2 3a", "extern")
        self.assertEqual(
            modell.fremde_vermerke(self.projekt, RANGIERVORLAGEN),
            ["n.b.", "extern"],
        )

    def test_ohne_vermerke_ist_nichts_zu_melden(self):
        self.assertEqual(modell.fremde_vermerke(self.projekt, RANGIERVORLAGEN), [])


class TestRangierungenSetzen(unittest.TestCase):
    """Die Spalte wird als Ganzes gesetzt, nicht Zeile fuer Zeile."""

    def setUp(self):
        self.v = Verteiler.aus_geometrie(1, 4, 10)
        self.a = Aderadresse.parse("1 1a")

    def test_setzen_legt_an_und_spiegelt(self):
        self.v.rangierungen_setzen(self.a, adressen_lesen("3 2a"))
        self.assertEqual(self.v.ziele_von(self.a), [Aderadresse.parse("3 2a")])
        self.assertEqual(self.v.ziele_von(Aderadresse.parse("3 2a")), [self.a])

    def test_kuerzen_entfernt_auch_die_gegenstelle(self):
        self.v.rangierungen_setzen(self.a, adressen_lesen("3 2a   4 5b"))
        self.v.rangierungen_setzen(self.a, adressen_lesen("3 2a"))
        self.assertEqual(self.v.ziele_von(Aderadresse.parse("4 5b")), [])

    def test_leeren_raeumt_das_feld(self):
        self.v.rangierungen_setzen(self.a, adressen_lesen("3 2a"))
        self.v.rangierungen_setzen(self.a, [])
        self.assertEqual(self.v.ziele_von(self.a), [])
        self.assertEqual(self.v.ziele_von(Aderadresse.parse("3 2a")), [])

    def test_hoechstens_zwei_je_feld(self):
        with self.assertRaises(ModellFehler):
            self.v.rangierungen_setzen(self.a, adressen_lesen("2 1a   3 1a   4 1a"))

    def test_die_folge_bleibt_wie_angegeben(self):
        """Wer das erste Feld ändert, findet es hinterher im ersten."""
        erst, dann = adressen_lesen("3 2a   4 5b")
        self.v.rangierungen_setzen(self.a, [erst, dann])
        self.assertEqual(self.v.ziele_von(self.a), [erst, dann])

        neu = adressen_lesen("2 1a")[0]
        self.v.rangierungen_setzen(self.a, [neu, dann])
        self.assertEqual(self.v.ziele_von(self.a), [neu, dann])

        self.v.rangierungen_setzen(self.a, [dann, neu])
        self.assertEqual(self.v.ziele_von(self.a), [dann, neu])

    def test_nichts_wird_halb_uebernommen(self):
        """Scheitert eine Angabe, bleibt der alte Stand vollstaendig stehen."""
        self.v.rangierungen_setzen(self.a, adressen_lesen("3 2a"))
        with self.assertRaises(ModellFehler):
            self.v.rangierungen_setzen(self.a, [Aderadresse.parse("2 1a"), self.a])
        self.assertEqual(self.v.ziele_von(self.a), [Aderadresse.parse("3 2a")])


class TestFeldauswahl(unittest.TestCase):
    """Felder abwählen, ohne sie zu löschen."""

    def setUp(self):
        from verteilerly.modell import Projekt

        self.projekt = Projekt(
            briefkopf={"firma": "Musterfirma", "kunde": "Kunde AG"},
            eigene_felder={"Standort": "Keller"},
        )

    def test_zunaechst_ist_alles_sichtbar(self):
        self.assertTrue(self.projekt.sichtbar("firma"))
        self.assertTrue(self.projekt.sichtbar("Standort"))
        self.assertEqual(self.projekt.ausgeblendet, set())

    def test_abwaehlen_behaelt_den_wert(self):
        self.projekt.sichtbarkeit_setzen("firma", False)
        self.assertFalse(self.projekt.sichtbar("firma"))
        self.assertEqual(self.projekt.feld("firma"), "Musterfirma")
        self.assertEqual(self.projekt.anzeigewert("firma"), "")

    def test_wieder_anwaehlen(self):
        self.projekt.sichtbarkeit_setzen("firma", False)
        self.projekt.sichtbarkeit_setzen("firma", True)
        self.assertEqual(self.projekt.anzeigewert("firma"), "Musterfirma")

    def test_eigene_felder_werden_gefiltert(self):
        self.assertEqual(self.projekt.sichtbare_eigene_felder(), {"Standort": "Keller"})
        self.projekt.sichtbarkeit_setzen("Standort", False)
        self.assertEqual(self.projekt.sichtbare_eigene_felder(), {})
        self.assertEqual(self.projekt.eigene_felder, {"Standort": "Keller"})


class TestEigeneFelderJeBlattart(unittest.TestCase):
    """Welche eigenen Felder ein Blatt zeigt, sagt die Blattvorlage."""

    def setUp(self):
        import dataclasses

        from verteilerly.blattvorlagen import STANDARD
        from verteilerly.modell import Projekt

        self.projekt = Projekt(eigene_felder={"Standort": "Keller"})
        self.vorlage = dataclasses.replace(STANDARD, eigene_felder=("Standort",))

    def _ersetzen(self, **felder):
        import dataclasses

        return dataclasses.replace(self.vorlage, **felder)

    def test_auf_jeder_blattart_der_vorlage(self):
        from verteilerly.modell import BLATTARTEN

        for art in BLATTARTEN:
            with self.subTest(art=art):
                self.assertEqual(
                    self.projekt.eigene_felder_hier(art, self.vorlage),
                    [("Standort", "Keller")],
                )

    def test_eine_abgewaehlte_blattart_bleibt_leer(self):
        vorlage = self._ersetzen(eigene_felder_auf=("belegung",))
        self.assertEqual(
            self.projekt.eigene_felder_hier("belegung", vorlage),
            [("Standort", "Keller")],
        )
        self.assertEqual(self.projekt.eigene_felder_hier("deckblatt", vorlage), [])
        self.assertEqual(self.projekt.eigene_felder_hier("leisten", vorlage), [])

    def test_ein_feld_haelt_es_fuer_sich(self):
        """Das eine nur aufs Deckblatt, das andere wie die Vorgabe."""
        self.projekt.eigene_felder["Leiter"] = "Lindner"
        vorlage = self._ersetzen(
            eigene_felder=("Standort", "Leiter"),
            eigenes_feld_auf=(("Leiter", ("deckblatt",)),),
        )
        self.assertEqual(
            self.projekt.eigene_felder_hier("deckblatt", vorlage),
            [("Standort", "Keller"), ("Leiter", "Lindner")],
        )
        self.assertEqual(
            self.projekt.eigene_felder_hier("leisten", vorlage),
            [("Standort", "Keller")],
        )

    def test_was_die_vorlage_nicht_kennt_steht_nicht_auf_dem_blatt(self):
        """Der Inhalt bleibt trotzdem erhalten - eine andere Vorlage zeigt ihn."""
        vorlage = self._ersetzen(eigene_felder=())
        self.assertEqual(self.projekt.eigene_felder_hier("leisten", vorlage), [])
        self.assertEqual(self.projekt.eigene_felder, {"Standort": "Keller"})

    def test_ein_feld_ohne_inhalt_steht_als_leere_zeile_da(self):
        """Ein Schriftfeld darf zum Ausfüllen von Hand danebenstehen."""
        vorlage = self._ersetzen(eigene_felder=("Standort", "Monteur"))
        self.assertEqual(
            self.projekt.eigene_felder_hier("leisten", vorlage),
            [("Standort", "Keller"), ("Monteur", "")],
        )

    def test_die_reihenfolge_ist_die_der_vorlage(self):
        vorlage = self._ersetzen(eigene_felder=("Monteur", "Standort"))
        self.assertEqual(
            [name for name, _ in self.projekt.eigene_felder_hier("leisten", vorlage)],
            ["Monteur", "Standort"],
        )

    def test_abgewaehltes_feld_kommt_auch_hier_nicht(self):
        self.projekt.sichtbarkeit_setzen("Standort", False)
        self.assertEqual(self.projekt.eigene_felder_hier("belegung", self.vorlage), [])

    def test_ohne_vorlage_steht_was_das_projekt_hat(self):
        """Eine Datenliste zeichnet kein Blatt - sie nimmt den Bestand."""
        self.assertEqual(
            self.projekt.eigene_felder_hier("leisten"), [("Standort", "Keller")]
        )


class TestBeschriftungen(unittest.TestCase):
    """Eigene Wörter für die Zeilen des Schriftfeldes."""

    def setUp(self):
        from verteilerly.modell import Projekt

        self.projekt = Projekt()

    def test_ohne_eigenes_wort_gilt_die_vorgabe(self):
        self.assertEqual(self.projekt.beschriftung("kunde"), "Kunde")
        self.assertEqual(self.projekt.beschriftung("verteilernummer"), "Verteiler-Nr.")

    def test_eigenes_wort_geht_vor(self):
        self.projekt.beschriftungen["kunde"] = "Auftraggeber"
        self.assertEqual(self.projekt.beschriftung("kunde"), "Auftraggeber")

    def test_leeres_wort_faellt_auf_die_vorgabe_zurueck(self):
        self.projekt.beschriftungen["kunde"] = "   "
        self.assertEqual(self.projekt.beschriftung("kunde"), "Kunde")

    def test_unbekannte_marke_heisst_wie_sie_heisst(self):
        self.assertEqual(self.projekt.beschriftung("standort"), "standort")

    def test_gemerkt_wird_nur_die_abweichung(self):
        self.projekt.beschriftungen = {
            "kunde": "Auftraggeber", "firma": "Firma", "leiste": "  "
        }
        self.assertEqual(
            self.projekt.eigene_beschriftungen(), {"kunde": "Auftraggeber"}
        )


class TestMehrzahl(unittest.TestCase):
    """Ein Verteiler mit einer Bucht hat nicht "1 Buchten"."""

    def test_eins_bleibt_einzahl(self):
        from verteilerly.modell import mehrzahl

        self.assertEqual(mehrzahl(1, "Bucht", "Buchten"), "1 Bucht")
        self.assertEqual(mehrzahl(1, "Leiste", "Leisten"), "1 Leiste")

    def test_alles_andere_ist_mehrzahl(self):
        from verteilerly.modell import mehrzahl

        self.assertEqual(mehrzahl(0, "Bucht", "Buchten"), "0 Buchten")
        self.assertEqual(mehrzahl(2, "Bucht", "Buchten"), "2 Buchten")
        self.assertEqual(mehrzahl(12, "Leiste", "Leisten"), "12 Leisten")


class TestTextstil(unittest.TestCase):
    """Wie der Text einer Zelle gesetzt ist."""

    def setUp(self):
        from verteilerly.modell import Ader

        self.ader = Ader("a")

    def test_ohne_angabe_ist_der_stil_leer(self):
        from verteilerly.modell import Textstil

        self.assertEqual(self.ader.stil("bezeichnung"), Textstil())
        self.assertTrue(self.ader.stil("bezeichnung").leer)

    def test_setzen_und_lesen(self):
        from verteilerly.modell import Textstil

        self.ader.stil_setzen("bezeichnung", Textstil("mitte", fett=True))
        stil = self.ader.stil("bezeichnung")
        self.assertEqual(stil.ausrichtung, "mitte")
        self.assertTrue(stil.fett)
        self.assertFalse(stil.kursiv)
        # Andere Spalten bleiben unberührt.
        self.assertTrue(self.ader.stil("bemerkung").leer)

    def test_ein_leerer_stil_wird_nicht_aufgehoben(self):
        """Die Projektdatei soll nur tragen, was jemand eingestellt hat."""
        from verteilerly.modell import Textstil

        self.ader.stil_setzen("bezeichnung", Textstil("mitte"))
        self.ader.stil_setzen("bezeichnung", Textstil())
        self.assertEqual(self.ader.stile, {})

    def test_unbekanntes_feld_wird_abgelehnt(self):
        from verteilerly.modell import ModellFehler, Textstil

        with self.assertRaises(ModellFehler):
            self.ader.stil_setzen("stift", Textstil(fett=True))

    def test_unbekannte_ausrichtung_wird_abgelehnt(self):
        from verteilerly.modell import ModellFehler, Textstil

        with self.assertRaises(ModellFehler):
            Textstil("schraeg")

    def test_hin_und_zurueck_als_dict(self):
        from verteilerly.modell import Textstil

        stil = Textstil("rechts", kursiv=True)
        self.assertEqual(stil.als_dict(), {"ausrichtung": "rechts", "kursiv": True})
        self.assertEqual(Textstil.aus_dict(stil.als_dict()), stil)
        self.assertEqual(Textstil.aus_dict({}), Textstil())
        self.assertEqual(Textstil().als_dict(), {})


class TestZellenteilung(unittest.TestCase):
    """Eine Zelle als zwei Beschriftungsfelder."""

    def setUp(self):
        from verteilerly.modell import Ader

        self.ader = Ader("a")

    def test_zunaechst_ungeteilt(self):
        self.assertFalse(self.ader.teilung("bezeichnung").geteilt)
        self.assertEqual(self.ader.teilungen, {})

    def test_teilen_und_beschriften(self):
        from verteilerly.modell import Zellenteilung

        self.ader.teilung_setzen("bezeichnung", Zellenteilung(30, "Nst. 42"))
        teilung = self.ader.teilung("bezeichnung")
        self.assertTrue(teilung.geteilt)
        self.assertEqual(teilung.anteil, 30)
        self.assertEqual(teilung.text, "Nst. 42")
        self.assertFalse(self.ader.teilung("bemerkung").geteilt)

    def test_aufheben_behaelt_den_text(self):
        """Abwählen ist kein Löschen - wie bei den Feldern."""
        from dataclasses import replace
        from verteilerly.modell import Zellenteilung

        self.ader.teilung_setzen("bezeichnung", Zellenteilung(30, "Nst. 42"))
        alt = self.ader.teilung("bezeichnung")
        self.ader.teilung_setzen("bezeichnung", replace(alt, geteilt=False))
        self.assertFalse(self.ader.teilung("bezeichnung").geteilt)
        self.assertEqual(self.ader.teilung("bezeichnung").text, "Nst. 42")

    def test_ohne_text_und_ohne_teilung_bleibt_nichts_stehen(self):
        from verteilerly.modell import Zellenteilung

        self.ader.teilung_setzen("bezeichnung", Zellenteilung(30))
        self.ader.teilung_setzen("bezeichnung", Zellenteilung(geteilt=False))
        self.assertEqual(self.ader.teilungen, {})

    def test_nicht_teilbare_spalte(self):
        from verteilerly.modell import ModellFehler, Zellenteilung

        with self.assertRaises(ModellFehler):
            self.ader.teilung_setzen("farbe", Zellenteilung())

    def test_der_anteil_hat_grenzen(self):
        from verteilerly.modell import ANTEIL_MAX, ANTEIL_MIN, ModellFehler, Zellenteilung

        with self.assertRaises(ModellFehler):
            Zellenteilung(ANTEIL_MIN - 1)
        with self.assertRaises(ModellFehler):
            Zellenteilung(ANTEIL_MAX + 1)
        self.assertEqual(Zellenteilung(ANTEIL_MIN).anteil, ANTEIL_MIN)

    def test_eine_datei_mit_unsinnigem_anteil_wird_gerade_gezogen(self):
        from verteilerly.modell import ANTEIL_MAX, Zellenteilung

        self.assertEqual(Zellenteilung.aus_dict({"anteil": 300}).anteil, ANTEIL_MAX)


class TestKabelGroesseAendern(unittest.TestCase):
    """Ein aufgelegtes Kabel wächst und schrumpft am Ende."""

    def setUp(self):
        from verteilerly.modell import Verteiler

        self.v = Verteiler.aus_geometrie(1, 2, 10)
        self.kabel = self.v.kabel_anlegen("Probe", 1, 3, 4, da_gesamt=4)

    def _lage(self):
        return [(a.leiste, a.start_da, a.anzahl_da) for a in self.kabel.abschnitte]

    def test_waechst_am_ende(self):
        self.v.kabel_auflegen_aendern(self.kabel, 6)
        self.assertEqual(self._lage(), [(1, 3, 6)])
        self.assertEqual(self.kabel.da_gesamt, 6)

    def test_schrumpft_am_ende(self):
        self.v.kabel_auflegen_aendern(self.kabel, 2)
        self.assertEqual(self._lage(), [(1, 3, 2)])
        # Die Nennweite bleibt - das Kabel ist dann eben gekürzt.
        self.assertEqual(self.kabel.da_gesamt, 4)
        self.assertTrue(self.kabel.gekuerzt)

    def test_die_freien_doppeladern_sind_wieder_frei(self):
        self.v.kabel_auflegen_aendern(self.kabel, 2)
        self.assertIsNone(self.v.kabel_an(1, 5))
        self.assertIs(self.v.kabel_an(1, 4), self.kabel)

    def test_gleich_gross_aendert_nichts(self):
        self.v.kabel_auflegen_aendern(self.kabel, 4)
        self.assertEqual(self._lage(), [(1, 3, 4)])

    def test_unter_eine_doppelader_geht_nicht(self):
        from verteilerly.modell import ModellFehler

        with self.assertRaises(ModellFehler):
            self.v.kabel_auflegen_aendern(self.kabel, 0)

    def test_ueber_das_leistenende_hinaus_meldet_ueberlauf(self):
        from verteilerly.modell import UeberlaufFehler

        with self.assertRaises(UeberlaufFehler) as gefangen:
            self.v.kabel_auflegen_aendern(self.kabel, 12)
        # Ab DA 3 passen acht auf die Leiste, vier bleiben übrig.
        self.assertEqual((gefangen.exception.passend, gefangen.exception.rest), (8, 4))
        self.assertEqual(self._lage(), [(1, 3, 4)], "nichts halb geändert")

    def test_ein_fremdes_kabel_im_weg_wird_gemeldet(self):
        from verteilerly.modell import ModellFehler

        self.v.kabel_anlegen("Nachbar", 1, 8, 2)
        with self.assertRaises(ModellFehler):
            self.v.kabel_auflegen_aendern(self.kabel, 8)

    def test_verlaengern_haengt_einen_abschnitt_an(self):
        self.v.kabel_auflegen_aendern(self.kabel, 8)      # bis ans Leistenende
        self.v.kabel_verlaengern(self.kabel, 2, 1, 4)
        self.assertEqual(self._lage(), [(1, 3, 8), (2, 1, 4)])
        self.assertEqual(self.kabel.da_aufgelegt, 12)
        self.assertEqual(self.kabel.da_gesamt, 12)

    def test_die_farbfolge_laeuft_ueber_den_neuen_abschnitt_weiter(self):
        self.v.kabel_auflegen_aendern(self.kabel, 8)
        self.v.kabel_verlaengern(self.kabel, 2, 1, 2)
        stellen = self.kabel.positionen()
        self.assertEqual(stellen[0][0], 1)
        self.assertEqual(stellen[-1], (10, 2, 2))

    def test_ein_belegter_platz_nimmt_keinen_abschnitt(self):
        from verteilerly.modell import ModellFehler

        self.v.kabel_anlegen("Nachbar", 2, 1, 3)
        with self.assertRaises(ModellFehler):
            self.v.kabel_verlaengern(self.kabel, 2, 1, 2)


class TestUngleicheBuchten(unittest.TestCase):
    """Nicht jeder Verteiler ist gleichmäßig gewachsen."""

    def test_jede_bucht_ihre_eigene_groesse(self):
        from verteilerly.modell import Verteiler

        v = Verteiler.aus_buchten([(4, 10), (2, 20), (6, 8)], name="Bunt")
        self.assertEqual([len(b.leisten) for b in v.buchten], [4, 2, 6])
        self.assertEqual(
            [{l.da_anzahl for l in b.leisten} for b in v.buchten],
            [{10}, {20}, {8}],
        )
        self.assertEqual(v.da_gesamt, 4 * 10 + 2 * 20 + 6 * 8)

    def test_die_leisten_zaehlen_durch(self):
        """Über alle Buchten hinweg, auch bei ungleichen."""
        from verteilerly.modell import Verteiler

        v = Verteiler.aus_buchten([(2, 10), (3, 20)])
        self.assertEqual([l.nummer for l in v.alle_leisten], [1, 2, 3, 4, 5])
        self.assertEqual(v.leiste(3).da_anzahl, 20)

    def test_gleichmaessig_bleibt_gleichmaessig(self):
        from verteilerly.modell import Verteiler

        aus_zahlen = Verteiler.aus_geometrie(2, 3, 10)
        aus_plan = Verteiler.aus_buchten([(3, 10), (3, 10)])
        self.assertEqual(
            [(l.nummer, l.da_anzahl) for l in aus_zahlen.alle_leisten],
            [(l.nummer, l.da_anzahl) for l in aus_plan.alle_leisten],
        )

    def test_ohne_bucht_geht_es_nicht(self):
        from verteilerly.modell import ModellFehler, Verteiler

        with self.assertRaises(ModellFehler):
            Verteiler.aus_buchten([])

    def test_null_leisten_oder_null_da_werden_abgelehnt(self):
        from verteilerly.modell import ModellFehler, Verteiler

        with self.assertRaises(ModellFehler):
            Verteiler.aus_buchten([(4, 10), (0, 10)])
        with self.assertRaises(ModellFehler):
            Verteiler.aus_buchten([(4, 0)])


class TestKabelUmlegen(unittest.TestCase):
    """Ein aufgelegtes Kabel woandershin - verschieben oder kopieren."""

    def setUp(self):
        self.v = Verteiler.aus_geometrie(1, 3, 10)
        self.kabel = self.v.kabel_anlegen("Leitung", 1, 1, 4, kabeltyp="jystyv")
        ader = self.v.leiste(1).stift(2).ader("a")
        ader.bezeichnung = "Melder"
        ader.farbe = "rt"
        ader.bemerkung = "geprüft"

    def _ader(self, leiste, da, seite="a"):
        return self.v.leiste(leiste).stift(da).ader(seite)

    def test_das_kabel_liegt_danach_woanders(self):
        self.v.kabel_verschieben(self.kabel, 2, 5)
        self.assertEqual(
            [(a.leiste, a.start_da, a.anzahl_da) for a in self.kabel.abschnitte],
            [(2, 5, 4)],
        )
        self.assertIs(self.v.kabel_an(2, 5), self.kabel)
        self.assertIsNone(self.v.kabel_an(1, 1))

    def test_die_adern_ziehen_mit_um(self):
        """Was an der Ader steht, gehört dem Kabel - nicht dem Platz."""
        self.v.kabel_verschieben(self.kabel, 2, 5)
        gewandert = self._ader(2, 6)
        self.assertEqual(gewandert.bezeichnung, "Melder")
        self.assertEqual(gewandert.farbe, "rt")
        self.assertEqual(gewandert.bemerkung, "geprüft")
        # Und der alte Platz ist leer wie vor dem Auflegen.
        self.assertEqual(self._ader(1, 2).bezeichnung, "")
        self.assertEqual(self._ader(1, 2).farbe, "")

    def test_die_rangierungen_folgen_der_ader(self):
        self.v.rangierung_anlegen(Aderadresse(1, 2, "a"), Aderadresse(3, 9, "b"))
        self.v.kabel_verschieben(self.kabel, 2, 5)
        self.assertEqual(
            [(str(r.von), str(r.nach)) for r in self.v.rangierungen],
            [("2 6a", "3 9b")],
        )

    def test_auf_derselben_leiste_verrutschen(self):
        """Alter und neuer Platz überschneiden sich - nichts darf verlorengehen."""
        self.v.kabel_verschieben(self.kabel, 1, 3)
        self.assertEqual(self._ader(1, 4).bezeichnung, "Melder")
        self.assertIsNone(self.v.kabel_an(1, 1))
        self.assertIs(self.v.kabel_an(1, 6), self.kabel)

    def test_ein_mehrteiliges_kabel_wird_wieder_eines(self):
        from verteilerly.modell import Kabelabschnitt

        geteilt = self.v.kabel_anlegen_mehrteilig(
            "Zweiteilig",
            [Kabelabschnitt(1, 9, 2), Kabelabschnitt(2, 1, 2)],
        )
        self.v.kabel_verschieben(geteilt, 3, 1)
        self.assertEqual(len(geteilt.abschnitte), 1)
        self.assertEqual(geteilt.da_aufgelegt, 4)

    def test_wo_kein_platz_ist_bleibt_es_liegen(self):
        self.v.kabel_anlegen("Nachbar", 2, 5, 2)
        for leiste, start in ((2, 4), (2, 9), (3, 0)):
            with self.subTest(ziel=(leiste, start)):
                with self.assertRaises(ModellFehler):
                    self.v.kabel_verschieben(self.kabel, leiste, start)
        # Unverändert an seinem Platz.
        self.assertIs(self.v.kabel_an(1, 1), self.kabel)
        self.assertEqual(self._ader(1, 2).bezeichnung, "Melder")

    def test_kopieren_legt_ein_zweites_daneben(self):
        zwilling = self.v.kabel_kopieren(self.kabel, 3, 1, "Leitung (Kopie)")
        self.assertEqual(len(self.v.kabel), 2)
        self.assertEqual(zwilling.kabeltyp, self.kabel.kabeltyp)
        self.assertEqual(zwilling.da_gesamt, self.kabel.da_gesamt)
        # Die Adern kommen mit, die Quelle bleibt.
        self.assertEqual(self._ader(3, 2).bezeichnung, "Melder")
        self.assertEqual(self._ader(1, 2).bezeichnung, "Melder")

    def test_eine_rangierung_wird_nicht_mitkopiert(self):
        """Eine Verbindung gibt es einmal - zwei Enden, nicht vier."""
        self.v.rangierung_anlegen(Aderadresse(1, 2, "a"), Aderadresse(3, 9, "b"))
        self.v.kabel_kopieren(self.kabel, 2, 1)
        self.assertEqual(len(self.v.rangierungen), 1)

    def test_kopieren_braucht_freien_platz(self):
        with self.assertRaises(ModellFehler):
            self.v.kabel_kopieren(self.kabel, 1, 3)
        self.assertEqual(len(self.v.kabel), 1)

    def test_kopieren_verteilt_auf_mehrere_leisten(self):
        """Passt die Kopie nicht auf eine Leiste, geht sie in Stuecken."""
        from verteilerly.modell import Kabelabschnitt

        zwilling = self.v.kabel_kopieren(
            self.kabel, 2, 9, abschnitte=[
                Kabelabschnitt(2, 9, 2), Kabelabschnitt(3, 1, 2),
            ],
        )
        self.assertEqual(zwilling.da_aufgelegt, 4)
        self.assertEqual(len(zwilling.abschnitte), 2)
        self.assertFalse(zwilling.gekuerzt)
        # Die zweite Ader des Originals liegt in der Kopie auf 2 10.
        self.assertEqual(self._ader(2, 10).bezeichnung, "Melder")

    def test_kopie_mit_verfallenem_rest_ist_gekuerzt(self):
        from verteilerly.modell import Kabelabschnitt

        zwilling = self.v.kabel_kopieren(
            self.kabel, 2, 8, abschnitte=[Kabelabschnitt(2, 8, 3)],
        )
        self.assertEqual(zwilling.da_aufgelegt, 3)
        self.assertEqual(zwilling.da_gesamt, 4)
        self.assertTrue(zwilling.gekuerzt)

    def test_verschieben_mit_verfallenem_rest(self):
        """Was verfaellt, ist danach leer - samt seiner Rangierung."""
        from verteilerly.modell import Kabelabschnitt

        self.v.rangierung_anlegen(Aderadresse(1, 4, "a"), Aderadresse(3, 9, "b"))
        self.v.rangierung_anlegen(Aderadresse(1, 2, "a"), Aderadresse(3, 8, "b"))
        self.v.kabel_verschieben(
            self.kabel, 2, 8, abschnitte=[Kabelabschnitt(2, 8, 3)],
        )
        self.assertEqual(self.kabel.da_aufgelegt, 3)
        self.assertEqual(self.kabel.da_gesamt, 4)
        self.assertEqual(self._ader(2, 9).bezeichnung, "Melder")
        self.assertIsNone(self.v.kabel_an(1, 1))
        self.assertEqual(
            [(str(r.von), str(r.nach)) for r in self.v.rangierungen],
            [("2 9a", "3 8b")],
        )

    def test_verteilte_abschnitte_duerfen_sich_nicht_ueberlappen(self):
        from verteilerly.modell import Kabelabschnitt

        with self.assertRaises(ModellFehler):
            self.v.kabel_kopieren(
                self.kabel, 2, 1, abschnitte=[
                    Kabelabschnitt(2, 1, 2), Kabelabschnitt(2, 2, 2),
                ],
            )
        with self.assertRaises(ModellFehler):
            self.v.kabel_kopieren(
                self.kabel, 2, 1, abschnitte=[Kabelabschnitt(2, 1, 5)],
            )
        self.assertEqual(len(self.v.kabel), 1)


if __name__ == "__main__":
    unittest.main()


class TestRestleitungen(unittest.TestCase):
    """Was von gekuerzten Leitungen uebrig ist, auf die freien DA legen."""

    def setUp(self):
        self.v = Verteiler.aus_geometrie(1, 2, 10)

    def _plan(self):
        return modell.restleitungen_planen(self.v)

    def test_ohne_gekuerzte_leitung_ist_nichts_zu_tun(self):
        self.v.kabel_anlegen("voll", 1, 1, 4, da_gesamt=4)
        self.assertEqual(self._plan(), [])

    def test_eine_leitung_ohne_groessenangabe_gilt_nicht_als_gekuerzt(self):
        # Ohne da_gesamt ist unbekannt, wie gross das Kabel ist - dann
        # gibt es auch keinen Rest.
        self.v.kabel_anlegen("ohne Angabe", 1, 1, 4)
        self.assertEqual(self._plan(), [])

    def test_der_rest_ist_die_luecke_zwischen_groesse_und_aufgelegtem(self):
        self.v.kabel_anlegen("K12", 1, 1, 4, da_gesamt=6)
        (platz,) = self._plan()
        self.assertEqual(platz.rest, 2)
        self.assertTrue(platz.passt)

    def test_der_platz_hinter_der_leitung_geht_vor(self):
        kabel = self.v.kabel_anlegen("K12", 1, 1, 4, da_gesamt=6)
        (platz,) = self._plan()
        self.assertEqual((platz.leiste, platz.start_da), (1, 5))
        self.assertTrue(platz.fortsetzung)
        self.assertIs(platz.kabel, kabel)

    def test_sonst_das_erste_freie_stueck_das_den_rest_ganz_traegt(self):
        # Hinter K12 ist belegt, auf Leiste 1 bleibt nur eine einzelne DA
        # frei - der Rest von zwei DA muss also auf Leiste 2.
        self.v.kabel_anlegen("K12", 1, 1, 4, da_gesamt=6)
        self.v.kabel_anlegen("Nachbar", 1, 6, 5)
        (platz,) = self._plan()
        self.assertEqual((platz.leiste, platz.start_da), (2, 1))
        self.assertFalse(platz.fortsetzung)

    def test_jede_leitung_behaelt_ihre_eigene_fortsetzung(self):
        """Die vordere Leitung nimmt der hinteren nicht ihren Anschluss.

        Darum wird in zwei Durchgaengen geplant: erst die Fortsetzungen,
        dann alles Weitere.
        """
        self.v.kabel_anlegen("vorn", 1, 1, 4, da_gesamt=6)      # Rest 2
        self.v.kabel_anlegen_mehrteilig(
            "hinten",
            [Kabelabschnitt(1, 5, 6), Kabelabschnitt(2, 1, 2)],
            da_gesamt=10,
        )                                                        # Rest 2
        vorn, hinten = self._plan()
        self.assertEqual(hinten.kabel.beschriftung, "hinten")
        self.assertEqual((hinten.leiste, hinten.start_da), (2, 3))
        self.assertTrue(hinten.fortsetzung)
        # "vorn" kommt dahinter, nicht auf denselben Platz.
        self.assertEqual((vorn.leiste, vorn.start_da), (2, 5))

    def test_zwei_reste_kommen_nicht_auf_dieselben_doppeladern(self):
        self.v.kabel_anlegen("a", 1, 1, 10, da_gesamt=12)         # Rest 2
        self.v.kabel_anlegen("b", 2, 1, 2, da_gesamt=4)           # Rest 2
        plaetze = {(p.leiste, p.start_da, p.rest) for p in self._plan()}
        belegt = [
            (leiste, start + i)
            for leiste, start, rest in plaetze
            for i in range(rest)
        ]
        self.assertEqual(len(belegt), len(set(belegt)))

    def test_ohne_platz_bleibt_die_zeile_stehen(self):
        """Gemeldet wird auch, was nicht unterkommt - nicht verschwiegen."""
        eng = Verteiler.aus_geometrie(1, 1, 4)
        eng.kabel_anlegen("K7", 1, 1, 4, da_gesamt=8)
        (platz,) = modell.restleitungen_planen(eng)
        self.assertEqual(platz.rest, 4)
        self.assertFalse(platz.passt)
        self.assertIsNone(platz.leiste)
        self.assertFalse(platz.fortsetzung)

    def test_ein_rest_wird_nicht_zerteilt(self):
        """Lieber kein Platz als ein Strang ueber drei Leisten verstreut."""
        # Je Leiste bleiben nur zwei DA frei, der Rest braucht drei.
        self.v.kabel_anlegen("a", 1, 1, 8, da_gesamt=11)
        self.v.kabel_anlegen("b", 2, 1, 8)
        (platz,) = self._plan()
        self.assertEqual(platz.rest, 3)
        self.assertFalse(platz.passt)

    def test_das_planen_aendert_nichts(self):
        kabel = self.v.kabel_anlegen("K12", 1, 1, 4, da_gesamt=6)
        self._plan()
        self.assertEqual(kabel.da_aufgelegt, 4)
        self.assertTrue(kabel.gekuerzt)

    def test_die_fortsetzung_waechst_im_abschnitt_statt_daneben(self):
        """Zwei aneinanderliegende Abschnitte waeren zwei Bloecke."""
        kabel = self.v.kabel_anlegen("K12", 1, 1, 4, da_gesamt=6)
        plan = self._plan()
        modell.restplaetze_auflegen(self.v, plan)
        self.assertEqual(len(kabel.abschnitte), 1)
        self.assertEqual(kabel.da_aufgelegt, 6)
        self.assertFalse(kabel.gekuerzt)

    def test_ein_rest_woanders_wird_ein_zweiter_abschnitt(self):
        kabel = self.v.kabel_anlegen("K12", 1, 1, 4, da_gesamt=6)
        self.v.kabel_anlegen("Nachbar", 1, 6, 5)
        modell.restplaetze_auflegen(self.v, self._plan())
        self.assertEqual(
            [(a.leiste, a.start_da, a.anzahl_da) for a in kabel.abschnitte],
            [(1, 1, 4), (2, 1, 2)],
        )
        self.assertFalse(kabel.gekuerzt)

    def test_aufgelegt_wird_nur_was_platz_hat(self):
        eng = Verteiler.aus_geometrie(1, 1, 6)
        klein = eng.kabel_anlegen("passt", 1, 1, 2, da_gesamt=4)
        gross = eng.kabel_anlegen("passt nicht", 1, 5, 2, da_gesamt=9)
        plan = modell.restleitungen_planen(eng)
        aufgelegt = modell.restplaetze_auflegen(eng, plan)
        self.assertEqual([p.kabel for p in aufgelegt], [klein])
        self.assertFalse(klein.gekuerzt)
        self.assertTrue(gross.gekuerzt)

    def test_der_rueckgabewert_sagt_was_aufgelegt_wurde(self):
        self.v.kabel_anlegen("K12", 1, 1, 4, da_gesamt=6)
        plan = self._plan()
        self.assertEqual(len(modell.restplaetze_auflegen(self.v, plan)), 1)
        # Zweimal dasselbe legt nichts mehr auf: nichts ist mehr gekuerzt.
        self.assertEqual(len(modell.restplaetze_auflegen(self.v, plan)), 0)

    def test_die_adern_des_rests_bleiben_leer_bis_die_farben_kommen(self):
        """Das Modell legt auf; die Farben zieht die Oberflaeche nach."""
        self.v.kabel_anlegen("K12", 1, 1, 4, da_gesamt=6, kabeltyp="jystyv")
        modell.restplaetze_auflegen(self.v, self._plan())
        self.assertEqual(self.v.leiste(1).stift(5).a.farbe, "")

    def test_die_reihenfolge_ist_die_des_verteilers(self):
        self.v.kabel_anlegen("spaeter", 2, 1, 2, da_gesamt=3)
        self.v.kabel_anlegen("zuerst", 1, 1, 2, da_gesamt=3)
        self.assertEqual(
            [p.kabel.beschriftung for p in self._plan()], ["zuerst", "spaeter"]
        )


def _lagen(kabel):
    """Wo die Abschnitte liegen - ohne ihre Stelle im Kabel."""
    return [(a.leiste, a.start_da, a.anzahl_da) for a in kabel.abschnitte]


class TestAbschnittEntfernen(unittest.TestCase):
    """Von einer geteilt aufgelegten Leitung ein Stück abnehmen."""

    def setUp(self):
        self.v = Verteiler.aus_geometrie(1, 2, 10)
        self.k = self.v.kabel_anlegen_mehrteilig(
            "Überlauf",
            [Kabelabschnitt(1, 9, 2), Kabelabschnitt(2, 1, 3)],
            kabeltyp="jystyv",
        )

    def test_das_stueck_an_dieser_doppelader_ist_zu_finden(self):
        self.assertEqual(self.v.kabel_abschnitt_an(self.k, 1, 10), 0)
        self.assertEqual(self.v.kabel_abschnitt_an(self.k, 2, 3), 1)

    def test_woanders_liegt_kein_stueck_dieser_leitung(self):
        self.assertIsNone(self.v.kabel_abschnitt_an(self.k, 2, 4))

    def test_das_stueck_kommt_herunter_die_leitung_bleibt(self):
        self.v.kabel_abschnitt_entfernen(self.k, 1)
        self.assertIn(self.k, self.v.kabel)
        self.assertEqual(_lagen(self.k), [(1, 9, 2)])

    def test_zurueck_kommt_das_abgenommene_stueck(self):
        weg = self.v.kabel_abschnitt_entfernen(self.k, 0)
        self.assertEqual((weg.leiste, weg.start_da, weg.anzahl_da), (1, 9, 2))

    def test_die_doppeladern_sind_danach_frei(self):
        self.v.kabel_abschnitt_entfernen(self.k, 1)
        self.assertIsNone(self.v.kabel_an(2, 1))
        self.assertIsNone(self.v.kabel_an(2, 3))

    def test_die_leitung_ist_danach_gekuerzt(self):
        """Das Abgenommene ist ihr Rest - nicht verschwunden."""
        self.v.kabel_abschnitt_entfernen(self.k, 1)
        self.assertTrue(self.k.gekuerzt)
        self.assertEqual(self.k.da_gesamt, 5)
        self.assertEqual(self.k.da_aufgelegt, 2)

    def test_eine_offene_nenngroesse_wird_festgehalten(self):
        """Sonst wäre der Rest nach dem Abnehmen nicht mehr zu sehen."""
        self.k.da_gesamt = None
        self.v.kabel_abschnitt_entfernen(self.k, 1)
        self.assertEqual(self.k.da_gesamt, 5)
        self.assertTrue(self.k.gekuerzt)

    def test_der_rest_laesst_sich_wieder_auflegen(self):
        self.v.kabel_abschnitt_entfernen(self.k, 1)
        plan = modell.restleitungen_planen(self.v)
        self.assertEqual([(p.kabel, p.rest) for p in plan], [(self.k, 3)])
        self.assertTrue(plan[0].passt)

    def test_das_letzte_stueck_bleibt_liegen(self):
        """Eine Leitung ohne Doppelader wäre keine - dann entfernt man sie ganz."""
        self.v.kabel_abschnitt_entfernen(self.k, 1)
        with self.assertRaises(ModellFehler):
            self.v.kabel_abschnitt_entfernen(self.k, 0)
        self.assertIn(self.k, self.v.kabel)

    def test_eine_nummer_die_es_nicht_gibt_wird_gemeldet(self):
        with self.assertRaises(ModellFehler):
            self.v.kabel_abschnitt_entfernen(self.k, 2)
        with self.assertRaises(ModellFehler):
            self.v.kabel_abschnitt_entfernen(self.k, -1)

    def test_die_uebrigen_stuecke_bleiben_wie_sie_lagen(self):
        self.v.kabel_abschnitt_entfernen(self.k, 0)
        self.assertEqual(self.v.kabel_an(2, 2), self.k)
        self.assertEqual(_lagen(self.k), [(2, 1, 3)])

    def test_das_uebrige_stueck_behaelt_seine_stelle_im_kabel(self):
        """Sonst rutschten seine Farben nach vorn - in der Leiste stehen
        aber noch die alten."""
        self.v.kabel_abschnitt_entfernen(self.k, 0)
        self.assertEqual(self.k.abschnitte[0].ab_kabel_da, 3)
        self.assertEqual(sorted(self.k.belegte_kabel_da()), [3, 4, 5])
        self.assertFalse(self.k.lueckenlos)

    def test_der_rest_kommt_in_die_luecke_nicht_hinten_dran(self):
        """Die Lücke sind die Kabel-DA, die das abgenommene Stück hatte."""
        self.v.kabel_abschnitt_entfernen(self.k, 0)
        self.v.kabel_verlaengern(self.k, 2, 5, 2)
        self.assertEqual(self.k.abschnitte[-1].ab_kabel_da, 1)
        self.assertEqual(sorted(self.k.belegte_kabel_da()), [1, 2, 3, 4, 5])
        self.assertTrue(self.k.lueckenlos)

    def test_mit_luecke_waechst_kein_abschnitt_weiter(self):
        """Angestückelt wird: nur ein eigener Abschnitt hat eine eigene Stelle."""
        self.v.kabel_abschnitt_entfernen(self.k, 0)
        self.v.kabel_auflegen_aendern(self.k, 5)
        self.assertEqual(_lagen(self.k), [(2, 1, 3), (2, 4, 2)])
        self.assertEqual(self.k.abschnitte[-1].ab_kabel_da, 1)
        self.assertTrue(self.k.lueckenlos)


class TestTeilnummern(unittest.TestCase):
    """Liegt eine Leitung in Stücken, trägt jedes seine Nummer."""

    def setUp(self):
        self.v = Verteiler.aus_geometrie(1, 3, 10)

    def test_eine_leitung_in_einem_stueck_hat_keine_nummer(self):
        """Dann ist das Stück die Leitung - eine Nummer wäre Beiwerk."""
        kabel = self.v.kabel_anlegen("ganz", 1, 1, 4)
        self.assertIsNone(kabel.abschnittsnummer(kabel.abschnitte[0]))
        self.assertEqual(modell.kabelteil(kabel, kabel.abschnitte[0]), "")

    def test_zwei_stuecke_werden_in_der_folge_des_kabels_gezaehlt(self):
        kabel = self.v.kabel_anlegen_mehrteilig(
            "geteilt", [Kabelabschnitt(1, 9, 2), Kabelabschnitt(2, 1, 4)]
        )
        self.assertEqual(
            [kabel.abschnittsnummer(a) for a in kabel.abschnitte], [1, 2]
        )
        self.assertEqual(
            [modell.kabelteil(kabel, a) for a in kabel.abschnitte],
            [" (1)", " (2)"],
        )

    def test_gezaehlt_wird_im_kabel_nicht_in_der_reihenfolge(self):
        """Stück 1 trägt die erste Doppelader - gleich wann es aufgelegt wurde."""
        kabel = self.v.kabel_anlegen_mehrteilig(
            "geteilt",
            [Kabelabschnitt(1, 1, 4), Kabelabschnitt(2, 1, 2)],
            da_gesamt=6,
        )
        self.v.kabel_abschnitt_entfernen(kabel, 0)
        self.v.kabel_verlaengern(kabel, 3, 1, 4)
        # In der Liste steht das liegengebliebene Stück vorn, im Kabel
        # ist es das zweite.
        self.assertEqual(
            [(a.leiste, kabel.abschnittsnummer(a)) for a in kabel.abschnitte],
            [(2, 2), (3, 1)],
        )

    def test_drei_stuecke_zaehlen_weiter(self):
        kabel = self.v.kabel_anlegen_mehrteilig(
            "dreiteilig",
            [Kabelabschnitt(1, 9, 2), Kabelabschnitt(2, 1, 2), Kabelabschnitt(3, 5, 2)],
        )
        self.assertEqual(
            [kabel.abschnittsnummer(a) for a in kabel.abschnitte], [1, 2, 3]
        )

    def test_die_stellen_sagen_wo_jedes_stueck_im_kabel_anfaengt(self):
        kabel = self.v.kabel_anlegen_mehrteilig(
            "geteilt", [Kabelabschnitt(1, 9, 2), Kabelabschnitt(2, 1, 4)]
        )
        self.assertEqual(kabel.abschnittsstellen(), [1, 3])

    def test_nach_dem_abnehmen_bleibt_die_nummer_des_uebrigen_stuecks(self):
        """Es trägt noch die Farben seiner Stelle - und deren Nummer."""
        kabel = self.v.kabel_anlegen_mehrteilig(
            "geteilt",
            [Kabelabschnitt(1, 1, 4), Kabelabschnitt(2, 1, 2)],
            da_gesamt=6,
        )
        self.v.kabel_abschnitt_entfernen(kabel, 0)
        # Allein übrig ist es wieder die ganze Leitung - ohne Nummer.
        self.assertIsNone(kabel.abschnittsnummer(kabel.abschnitte[0]))
        self.assertEqual(kabel.abschnittsstellen(), [5])


class TestLueckeZaehlen(unittest.TestCase):
    """Nach einem abgenommenen Stück zählt die Leitung mit Lücke weiter."""

    def setUp(self):
        self.v = Verteiler.aus_geometrie(1, 3, 10)
        # 6 DA als 2+3 aufgelegt, eine DA fehlt von Anfang an.
        self.k = self.v.kabel_anlegen_mehrteilig(
            "Halle Ost",
            [Kabelabschnitt(1, 9, 2), Kabelabschnitt(2, 1, 3)],
            kabeltyp="jystyv",
            da_gesamt=6,
        )

    def test_ohne_luecke_ist_der_freie_lauf_der_ganze_rest(self):
        self.assertEqual(self.k.freier_lauf(), 1)
        self.assertEqual(self.k.auflegbarer_rest(), 1)

    def test_mit_luecke_zaehlt_nur_der_laengste_lauf(self):
        """Stellen 1 und 2 sind frei, Stelle 6 auch - aber nicht in Folge."""
        self.v.kabel_abschnitt_entfernen(self.k, 0)
        self.assertEqual(sorted(self.k.belegte_kabel_da()), [3, 4, 5])
        self.assertEqual((self.k.da_gesamt or 0) - self.k.da_aufgelegt, 3)
        self.assertEqual(self.k.freier_lauf(), 2)
        self.assertEqual(self.k.auflegbarer_rest(), 2)

    def test_der_plan_bietet_nur_an_was_in_einem_stueck_geht(self):
        """Zerteilt wird ein Rest nicht - der Überrest kommt beim nächsten Mal."""
        self.v.kabel_abschnitt_entfernen(self.k, 0)
        plan = modell.restleitungen_planen(self.v)
        self.assertEqual([p.rest for p in plan], [2])

    def test_zwei_durchgaenge_fuellen_die_leitung_genau_einmal(self):
        self.v.kabel_abschnitt_entfernen(self.k, 0)
        for _runde in (1, 2):
            modell.restplaetze_auflegen(
                self.v, modell.restleitungen_planen(self.v)
            )
        self.assertEqual(sorted(self.k.belegte_kabel_da()), [1, 2, 3, 4, 5, 6])
        self.assertFalse(self.k.gekuerzt)
        self.assertEqual(self.k.da_gesamt, 6)

    def test_der_letzte_abschnitt_waechst_nur_am_ende_des_kabels(self):
        """Sonst liefen seine neuen Doppeladern in ein anderes Stück."""
        self.v.kabel_abschnitt_entfernen(self.k, 0)
        self.v.kabel_verlaengern(self.k, 2, 4, 2)
        # Der letzte Abschnitt zählt jetzt die Stellen 1 und 2, die
        # Stelle 3 liegt im ersten - er darf nicht weiterwachsen.
        self.assertFalse(self.k.waechst_am_ende(1))
        self.assertTrue(self.k.lueckenlos)

    def test_eine_fortsetzung_ist_es_nur_wenn_hinten_platz_ist(self):
        self.v.kabel_abschnitt_entfernen(self.k, 0)
        self.v.kabel_verlaengern(self.k, 2, 4, 2)
        platz = modell.Restplatz(self.k, 1, 2, 6)
        self.assertTrue(platz.passt)
        self.assertFalse(platz.fortsetzung)

    def test_angestueckelt_bekommt_das_stueck_die_freie_stelle(self):
        self.v.kabel_abschnitt_entfernen(self.k, 0)
        self.v.kabel_verlaengern(self.k, 2, 4, 2)
        self.v.kabel_verlaengern(self.k, 2, 6, 1)
        self.assertEqual(self.k.abschnitte[-1].ab_kabel_da, 6)
        self.assertEqual(sorted(self.k.belegte_kabel_da()), [1, 2, 3, 4, 5, 6])

    def test_mehr_als_in_folge_frei_ist_wird_gemeldet(self):
        """Das Modell erfindet keine Stelle außerhalb des Kabels."""
        self.v.kabel_abschnitt_entfernen(self.k, 0)
        with self.assertRaises(ModellFehler):
            self.v.kabel_verlaengern(self.k, 3, 1, 3)
        self.assertEqual(sorted(self.k.belegte_kabel_da()), [3, 4, 5])

    def test_die_farben_folgen_den_stellen_auch_mit_luecke(self):
        from verteilerly.farbcodes import Kabeltypen, farben_eintragen

        typen = Kabeltypen.laden(pathlib.Path("daten/kabeltypen"))
        self.v.kabel_abschnitt_entfernen(self.k, 0)
        for _runde in (1, 2):
            modell.restplaetze_auflegen(
                self.v, modell.restleitungen_planen(self.v)
            )
        farben_eintragen(self.v, self.k, typen)
        leiste = self.v.leiste(2)
        # Stelle 1 liegt auf DA 4 - dort gehoert die erste Farbe hin.
        self.assertEqual(
            (leiste.stift(4).a.farbe, leiste.stift(4).b.farbe), ("rt", "bl")
        )
