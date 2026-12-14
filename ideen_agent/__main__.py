"""Startpunkt: python -m ideen_agent  (mit --nur-anzeigen wird kein Issue angelegt)."""

from __future__ import annotations

import argparse
import logging
import os
import sys
import tomllib
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from . import ausgabe, ki, quellen

EINSTELLUNGEN = Path(__file__).resolve().parent.parent / "einstellungen.toml"


def main() -> int:
    parser = argparse.ArgumentParser(description="Ideen-Agent für den Finanzkanal")
    parser.add_argument("--nur-anzeigen", action="store_true", help="Ergebnis nur ausgeben, kein Issue anlegen")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    log = logging.getLogger("ideen_agent")

    cfg = tomllib.loads(EINSTELLUNGEN.read_text(encoding="utf-8"))
    tag = datetime.now(ZoneInfo("Europe/Berlin")).date()

    log.info("Hole Kurse …")
    kurse = quellen.hole_kurse(cfg["markt"]["werte"])
    log.info("Hole Nachrichten …")
    nachrichten = quellen.bewerte(quellen.hole_nachrichten(cfg["nachrichten"]["feeds"], cfg["nachrichten"]["max_pro_feed"]))
    log.info("Hole Reddit …")
    reddit = quellen.bewerte(quellen.hole_reddit(cfg["reddit"]["subreddits"], cfg["reddit"]["max_pro_subreddit"]))
    log.info("Gefunden: %d Kurse, %d Nachrichten, %d Reddit-Beiträge", len(kurse), len(nachrichten), len(reddit))

    if not (kurse or nachrichten or reddit):
        log.error("Keine einzige Quelle hat geantwortet. Abbruch.")
        return 1

    themen = cfg["erklaervideos"]["themen"]
    erklaerthema = themen[tag.toordinal() % len(themen)]
    anzahl = cfg["ki"]["anzahl_ideen"]

    plan = None
    if os.environ.get("ANTHROPIC_API_KEY"):
        log.info("Frage Claude nach Ideen …")
        rohdaten = ki.rohdaten_text(tag, kurse, nachrichten[:60], reddit[:60], erklaerthema)
        plan = ki.erstelle_ideen(rohdaten, cfg["ki"]["modell"], anzahl)
    else:
        log.warning("Kein ANTHROPIC_API_KEY: Ideen werden ohne KI zusammengestellt.")
    if plan is None:
        plan = ausgabe.ersatz_plan(nachrichten, reddit, erklaerthema, anzahl)

    titel = ausgabe.titel(tag)
    text = ausgabe.issue_text(plan, kurse, cfg["markt"]["schwelle_prozent"])

    # In GitHub Actions zusätzlich als Zusammenfassung des Laufs anzeigen.
    if zusammenfassung := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(zusammenfassung, "a", encoding="utf-8") as f:
            f.write(f"# {titel}\n\n{text}\n")

    if args.nur_anzeigen:
        print(f"# {titel}\n\n{text}")
        return 0

    link = ausgabe.erstelle_issue(titel, text)
    if not link:
        return 1
    log.info("Fertig: %s", link)
    return 0


if __name__ == "__main__":
    sys.exit(main())
