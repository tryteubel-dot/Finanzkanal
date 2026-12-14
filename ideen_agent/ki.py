"""Lässt Claude aus den Rohdaten fertige Video-Ideen auf Deutsch machen."""

from __future__ import annotations

import json
import logging
from datetime import date

import anthropic
from pydantic import BaseModel, Field

from .quellen import Kurs, Meldung

log = logging.getLogger(__name__)


class Idee(BaseModel):
    titel: str = Field(description="Klickstarker, aber ehrlicher YouTube-Titel auf Deutsch")
    hook: str = Field(description="Die ersten 1-2 Sätze des Videos, die Zuschauer festhalten")
    warum_wichtig: str = Field(description="2-3 Sätze: Was ist passiert und warum betrifft es Anleger?")
    art: str = Field(description="'news' für aktuelle Ereignisse oder 'erklaervideo' für Grundlagen")
    resonanz: int = Field(description="Geschätztes Zuschauerinteresse von 1 (gering) bis 10 (riesig)")
    quellen: list[str] = Field(description="Links aus den Rohdaten, auf denen die Idee beruht")


class Tagesplan(BaseModel):
    marktlage: str = Field(description="2-3 Sätze Zusammenfassung des Börsentags auf Deutsch")
    ideen: list[Idee]


SYSTEM = """Du bist der Creative Director eines deutschsprachigen, gesichtslosen \
YouTube-Kanals über Börse und Aktien. Jeden Morgen bekommst du Kursdaten, \
Schlagzeilen und die meistdiskutierten Reddit-Beiträge. Daraus wählst du die \
Themen, die heute die meisten Leute interessieren und für Anleger wirklich \
relevant sind.

Regeln:
- Schreibe alles auf Deutsch, locker und verständlich, für Privatanleger.
- Erfinde keine Fakten. Nutze nur, was in den Rohdaten steht, und gib die Links \
als Quellen an.
- Keine Anlageberatung, keine Kaufempfehlungen.
- Gleiche Themen aus mehreren Quellen fasst du zu einer Idee zusammen.
- Sortiere die Ideen nach Resonanz, die stärkste zuerst.
- Wenn heute nichts Großes passiert ist (oder Wochenende ist), schlage \
mindestens ein Erklärvideo zu einem Grundlagen-Thema vor (art = "erklaervideo"). \
Ein Erklärvideo darf sich gerne an einer aktuellen Meldung aufhängen."""


def rohdaten_text(
    tag: date,
    kurse: list[Kurs],
    nachrichten: list[Meldung],
    reddit: list[Meldung],
    erklaerthema: str,
) -> str:
    def meldung(m: Meldung) -> dict:
        d = {"titel": m.titel, "quelle": m.quelle, "link": m.link, "punkte": m.punkte}
        if m.upvotes or m.kommentare:
            d |= {"upvotes": m.upvotes, "kommentare": m.kommentare}
        return d

    daten = {
        "datum": tag.isoformat(),
        "wochentag": ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"][tag.weekday()],
        "kurse_tagesveraenderung": [
            {"name": k.name, "schluss": k.schluss, "veraenderung_prozent": k.veraenderung_prozent} for k in kurse
        ],
        "nachrichten": [meldung(m) for m in nachrichten],
        "reddit": [meldung(m) for m in reddit],
        "vorschlag_erklaervideo": erklaerthema,
    }
    return json.dumps(daten, ensure_ascii=False, indent=1)


def erstelle_ideen(rohdaten: str, modell: str, anzahl: int) -> Tagesplan | None:
    """Fragt Claude. Gibt None zurück, wenn es nicht klappt."""
    client = anthropic.Anthropic()
    try:
        antwort = client.beta.messages.parse(
            model=modell,
            max_tokens=16000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": "medium"},
            system=SYSTEM,
            messages=[
                {
                    "role": "user",
                    "content": f"Hier sind die Rohdaten von heute:\n\n{rohdaten}\n\n"
                    f"Schlage genau {anzahl} Video-Ideen vor.",
                }
            ],
            output_format=Tagesplan,
        )
    except anthropic.AuthenticationError:
        log.error("ANTHROPIC_API_KEY ist ungültig.")
        return None
    except anthropic.APIError as fehler:
        log.error("Claude-Anfrage fehlgeschlagen: %s", fehler)
        return None

    if antwort.stop_reason != "end_turn" or antwort.parsed_output is None:
        log.error("Claude hat keine verwertbare Antwort geliefert (stop_reason=%s)", antwort.stop_reason)
        return None
    return antwort.parsed_output
