"""Tests ohne Internet: geprüft wird die Logik, nicht die Webseiten."""

from datetime import date

from ideen_agent import ausgabe, ki, quellen
from ideen_agent.quellen import Kurs, Meldung


def test_berechne_kurs():
    daten = {"chart": {"result": [{"indicators": {"quote": [{"close": [100.0, None, 110.0, 99.0]}]}}]}}
    kurs = quellen.berechne_kurs("^GDAXI", "DAX", daten)
    assert kurs.schluss == 99.0
    assert kurs.veraenderung_prozent == -10.0


def test_reddit_ueberspringt_angepinnte_beitraege():
    daten = {"data": {"children": [
        {"data": {"title": "Daily Thread", "stickied": True, "permalink": "/a"}},
        {"data": {"title": "NVDA to the moon", "ups": 5000, "num_comments": 900, "permalink": "/b"}},
    ]}}
    meldungen = quellen.parse_reddit_json("wallstreetbets", daten)
    assert [m.titel for m in meldungen] == ["NVDA to the moon"]
    assert meldungen[0].link == "https://www.reddit.com/b"


def test_thema_aus_mehreren_quellen_gewinnt():
    meldungen = [
        Meldung("Nvidia Aktie bricht nach Quartalszahlen ein", "l1", "n-tv"),
        Meldung("Nvidia shares plunge after quarterly numbers, Aktie fällt", "l2", "CNBC"),
        Meldung("Nvidia Aktie Quartalszahlen enttäuschen", "l3", "tagesschau"),
        Meldung("Bäckerei eröffnet neue Filiale", "l4", "n-tv"),
    ]
    sortiert = quellen.bewerte(meldungen)
    assert sortiert[-1].titel.startswith("Bäckerei")
    assert sortiert[0].punkte > 0


def test_issue_ohne_ki_hat_kaestchen_und_erklaervideo():
    nachrichten = [Meldung("Fed senkt Zinsen", "https://x/1", "CNBC", punkte=2)]
    reddit = [Meldung("GME squeeze?", "https://reddit/2", "r/wallstreetbets", upvotes=100, kommentare=50, punkte=3)]
    plan = ausgabe.ersatz_plan(nachrichten, reddit, "Was ist ein ETF?", anzahl=3)
    kurse = [Kurs("^GDAXI", "DAX", 20000.0, 1.2), Kurs("TSLA", "Tesla", 300.0, -6.5)]
    text = ausgabe.issue_text(plan, kurse, schwelle=3.0)

    assert text.count("- [ ]") == 3
    assert "Was ist ein ETF?" in text
    assert "**Tesla** ⚡" in text  # krasse Bewegung markiert
    assert "20.000,00" in text and "+1,20 %" in text
    assert "<!-- ideen-json" in text


def test_titel_und_rohdaten():
    tag = date(2026, 12, 14)
    assert ausgabe.titel(tag) == "💡 Video-Ideen für Montag, 14.12.2026"
    roh = ki.rohdaten_text(tag, [], [Meldung("A", "l", "q")], [], "Was ist ein ETF?")
    assert '"wochentag": "Montag"' in roh


def test_ki_nutzt_strukturierte_antwort(monkeypatch):
    plan = ki.Tagesplan(marktlage="Ruhiger Tag.", ideen=[])
    aufrufe = {}

    class FakeAntwort:
        stop_reason = "end_turn"
        parsed_output = plan

    class FakeClient:
        class beta:  # noqa: N801
            class messages:  # noqa: N801
                @staticmethod
                def parse(**kwargs):
                    aufrufe.update(kwargs)
                    return FakeAntwort()

    monkeypatch.setattr(ki.anthropic, "Anthropic", lambda: FakeClient())
    assert ki.erstelle_ideen("{}", "claude-opus-5-5", 5) is plan
    assert aufrufe["output_format"] is ki.Tagesplan
    assert aufrufe["model"] == "claude-opus-5-5"
