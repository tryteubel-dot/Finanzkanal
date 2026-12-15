"""Baut den Text für das tägliche GitHub-Issue und legt es an."""

from __future__ import annotations

import json
import logging
import os

import requests

from .ki import Idee, Tagesplan
from .quellen import Kurs, Meldung

log = logging.getLogger(__name__)

LABEL = "video-ideen"
WOCHENTAGE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]


def titel(tag) -> str:
    return f"💡 Video-Ideen für {WOCHENTAGE[tag.weekday()]}, {tag:%d.%m.%Y}"


def ersatz_plan(nachrichten: list[Meldung], reddit: list[Meldung], erklaerthema: str, anzahl: int) -> Tagesplan:
    """Ohne KI: die Meldungen mit der meisten Resonanz direkt als Ideen."""
    beste = sorted(nachrichten[:anzahl] + reddit[:anzahl], key=lambda m: m.punkte, reverse=True)
    ideen = [
        Idee(
            titel=m.titel,
            hook="",
            warum_wichtig=f"{m.quelle} · Resonanz-Punkte: {m.punkte}"
            + (f" · {m.upvotes} Upvotes, {m.kommentare} Kommentare" if m.upvotes else ""),
            art="news",
            resonanz=0,
            quellen=[m.link] if m.link else [],
        )
        for m in beste[: max(anzahl - 1, 1)]
    ]
    ideen.append(
        Idee(titel=erklaerthema, hook="", warum_wichtig="Erklärvideo für ruhige Tage.",
             art="erklaervideo", resonanz=0, quellen=[])
    )
    return Tagesplan(
        marktlage="(Ohne KI erstellt: Es ist kein ANTHROPIC_API_KEY hinterlegt, "
        "deshalb stehen hier die Original-Schlagzeilen.)",
        ideen=ideen,
    )


def _zahl(wert: float, format_: str = ",.2f") -> str:
    """Deutsche Schreibweise: 20.000,50 statt 20,000.50"""
    return format(wert, format_).replace(",", "_").replace(".", ",").replace("_", ".")


def _prozent(wert: float) -> str:
    zeichen = "🟢" if wert > 0 else "🔴" if wert < 0 else "⚪"
    return f"{zeichen} {_zahl(wert, '+.2f')} %"


def issue_text(plan: Tagesplan, kurse: list[Kurs], schwelle: float) -> str:
    zeilen = [
        "## So funktioniert's",
        "Setz ein Häkchen ✅ bei jeder Idee, die wir umsetzen sollen. "
        "Du kannst die Kästchen einfach anklicken (auch in der GitHub-App). "
        "Später holt sich der Skript-Agent nur die angehakten Ideen.",
        "",
        "## 📈 Marktlage",
        plan.marktlage,
        "",
    ]

    krasse = [k for k in kurse if abs(k.veraenderung_prozent) >= schwelle]
    if kurse:
        zeilen += ["| Wert | Schluss | Tag |", "|---|---:|---:|"]
        for k in kurse:
            name = f"**{k.name}** ⚡" if k in krasse else k.name
            zeilen.append(f"| {name} | {_zahl(k.schluss)} | {_prozent(k.veraenderung_prozent)} |")
        zeilen.append("")

    zeilen.append("## 🎬 Ideen (stärkste zuerst)")
    for nr, idee in enumerate(plan.ideen, 1):
        art = "📚 Erklärvideo" if idee.art == "erklaervideo" else "📰 News"
        resonanz = f" · Resonanz {idee.resonanz}/10" if idee.resonanz else ""
        zeilen.append(f"- [ ] **{nr}. {idee.titel}**  ")
        zeilen.append(f"  {art}{resonanz}  ")
        if idee.hook:
            zeilen.append(f"  > 🎣 {idee.hook}")
            zeilen.append("")
        zeilen.append(f"  {idee.warum_wichtig}  ")
        if idee.quellen:
            links = " · ".join(f"[Quelle {i}]({url})" for i, url in enumerate(idee.quellen, 1))
            zeilen.append(f"  {links}")
        zeilen.append("")

    # Maschinenlesbare Kopie für den späteren Skript-Agenten (unsichtbar im Issue).
    daten = json.dumps(plan.model_dump(), ensure_ascii=False)
    zeilen.append(f"<!-- ideen-json\n{daten}\n-->")
    return "\n".join(zeilen)


def erstelle_issue(titel_text: str, text: str) -> str | None:
    """Legt das Issue an. Gibt den Link zurück (oder None)."""
    token = os.environ.get("GITHUB_TOKEN")
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not (token and repo):
        log.error("GITHUB_TOKEN oder GITHUB_REPOSITORY fehlt, Issue wird nicht angelegt.")
        return None

    api = f"https://api.github.com/repos/{repo}"
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}

    # Gibt es das Issue für heute schon (z. B. weil der Lauf wiederholt wurde)?
    offen = requests.get(f"{api}/issues", headers=headers, timeout=20,
                         params={"labels": LABEL, "state": "all", "per_page": 20})
    if offen.ok:
        for issue in offen.json():
            if issue["title"] == titel_text:
                # Noch nichts angehakt? Dann mit den neuen Ideen überschreiben
                # (z. B. nachdem der Claude-Schlüssel hinterlegt wurde).
                if "- [x]" not in (issue.get("body") or "").lower():
                    requests.patch(f"{api}/issues/{issue['number']}", headers=headers, timeout=20,
                                   json={"body": text, "state": "open"}).raise_for_status()
                    log.info("Issue für heute aktualisiert: %s", issue["html_url"])
                else:
                    log.info("Issue für heute ist schon angehakt, bleibt unverändert: %s", issue["html_url"])
                return issue["html_url"]

    # Label anlegen, falls es noch fehlt (422 = gibt es schon).
    requests.post(f"{api}/labels", headers=headers, timeout=20,
                  json={"name": LABEL, "color": "f9d65c", "description": "Tägliche Vorschläge vom Ideen-Agenten"})

    antwort = requests.post(f"{api}/issues", headers=headers, timeout=20,
                            json={"title": titel_text, "body": text, "labels": [LABEL]})
    antwort.raise_for_status()
    return antwort.json()["html_url"]
