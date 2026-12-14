"""Holt die Rohdaten: Kurse, Nachrichten und Reddit-Beiträge.

Jede Quelle darf ausfallen, ohne dass der ganze Lauf abbricht. Fehler werden
nur ins Protokoll geschrieben.
"""

from __future__ import annotations

import logging
import math
import os
from dataclasses import dataclass, field
from urllib.parse import quote

import feedparser
import requests

log = logging.getLogger(__name__)

USER_AGENT = "finanzkanal-ideen-agent/1.0 (+https://github.com/tryteubel-dot/finanzkanal)"
TIMEOUT = 20


@dataclass
class Kurs:
    kuerzel: str
    name: str
    schluss: float
    veraenderung_prozent: float


@dataclass
class Meldung:
    """Eine Nachricht oder ein Reddit-Beitrag."""

    titel: str
    link: str
    quelle: str
    upvotes: int = 0
    kommentare: int = 0
    punkte: float = 0.0
    extra: dict = field(default_factory=dict)


def _get(url: str, **kwargs) -> requests.Response:
    headers = {"User-Agent": USER_AGENT, **kwargs.pop("headers", {})}
    antwort = requests.get(url, headers=headers, timeout=TIMEOUT, **kwargs)
    antwort.raise_for_status()
    return antwort


# --------------------------------------------------------------------------
# Kurse (Yahoo Finance, kostenlos, ohne Schlüssel)
# --------------------------------------------------------------------------

def hole_kurse(werte: dict[str, str]) -> list[Kurs]:
    kurse = []
    for kuerzel, name in werte.items():
        url = (
            "https://query1.finance.yahoo.com/v8/finance/chart/"
            f"{quote(kuerzel)}?range=5d&interval=1d"
        )
        try:
            daten = _get(url).json()
            kurs = berechne_kurs(kuerzel, name, daten)
        except Exception as fehler:  # noqa: BLE001 - eine Quelle darf ausfallen
            log.warning("Kurs %s nicht abrufbar: %s", kuerzel, fehler)
            continue
        if kurs:
            kurse.append(kurs)
    return kurse


def berechne_kurs(kuerzel: str, name: str, daten: dict) -> Kurs | None:
    """Tagesveränderung aus den letzten zwei Schlusskursen."""
    ergebnis = daten["chart"]["result"][0]
    schluss = [s for s in ergebnis["indicators"]["quote"][0]["close"] if s is not None]
    if len(schluss) < 2:
        return None
    heute, gestern = schluss[-1], schluss[-2]
    return Kurs(kuerzel, name, round(heute, 2), round((heute / gestern - 1) * 100, 2))


# --------------------------------------------------------------------------
# Nachrichten (RSS)
# --------------------------------------------------------------------------

def hole_nachrichten(feeds: list[str], max_pro_feed: int) -> list[Meldung]:
    meldungen = []
    for url in feeds:
        try:
            feed = feedparser.parse(_get(url).content)
        except Exception as fehler:  # noqa: BLE001
            log.warning("Feed %s nicht abrufbar: %s", url, fehler)
            continue
        quelle = feed.feed.get("title") or url
        for eintrag in feed.entries[:max_pro_feed]:
            titel = (eintrag.get("title") or "").strip()
            if titel:
                meldungen.append(Meldung(titel, eintrag.get("link", ""), quelle))
    return meldungen


# --------------------------------------------------------------------------
# Reddit
# --------------------------------------------------------------------------

def _reddit_token() -> str | None:
    """Optional: Reddit-Zugang, falls REDDIT_CLIENT_ID/SECRET gesetzt sind."""
    client_id = os.environ.get("REDDIT_CLIENT_ID")
    secret = os.environ.get("REDDIT_CLIENT_SECRET")
    if not (client_id and secret):
        return None
    try:
        antwort = requests.post(
            "https://www.reddit.com/api/v1/access_token",
            auth=(client_id, secret),
            data={"grant_type": "client_credentials"},
            headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT,
        )
        antwort.raise_for_status()
        return antwort.json()["access_token"]
    except Exception as fehler:  # noqa: BLE001
        log.warning("Reddit-Anmeldung fehlgeschlagen: %s", fehler)
        return None


def hole_reddit(subreddits: list[str], max_pro_sub: int) -> list[Meldung]:
    token = _reddit_token()
    meldungen = []
    for sub in subreddits:
        try:
            meldungen += _reddit_json(sub, max_pro_sub, token)
        except Exception as fehler:  # noqa: BLE001
            log.info("Reddit-JSON für r/%s ging nicht (%s), versuche RSS", sub, fehler)
            try:
                meldungen += _reddit_rss(sub, max_pro_sub)
            except Exception as fehler2:  # noqa: BLE001
                log.warning("r/%s nicht abrufbar: %s", sub, fehler2)
    return meldungen


def _reddit_json(sub: str, limit: int, token: str | None) -> list[Meldung]:
    if token:
        url = f"https://oauth.reddit.com/r/{sub}/top?t=day&limit={limit}"
        daten = _get(url, headers={"Authorization": f"bearer {token}"}).json()
    else:
        daten = _get(f"https://www.reddit.com/r/{sub}/top.json?t=day&limit={limit}").json()
    return parse_reddit_json(sub, daten)


def parse_reddit_json(sub: str, daten: dict) -> list[Meldung]:
    meldungen = []
    for kind in daten["data"]["children"]:
        post = kind["data"]
        if post.get("stickied"):
            continue
        meldungen.append(
            Meldung(
                titel=post["title"],
                link="https://www.reddit.com" + post.get("permalink", ""),
                quelle=f"r/{sub}",
                upvotes=int(post.get("ups", 0)),
                kommentare=int(post.get("num_comments", 0)),
                extra={"flair": post.get("link_flair_text") or ""},
            )
        )
    return meldungen


def _reddit_rss(sub: str, limit: int) -> list[Meldung]:
    feed = feedparser.parse(_get(f"https://www.reddit.com/r/{sub}/top/.rss?t=day").content)
    # RSS hat keine Upvotes: die Reihenfolge (Top des Tages) dient als Ersatz.
    return [
        Meldung(e.get("title", ""), e.get("link", ""), f"r/{sub}", upvotes=max(limit - i, 1) * 100)
        for i, e in enumerate(feed.entries[:limit])
    ]


# --------------------------------------------------------------------------
# Bewertung ("Resonanz")
# --------------------------------------------------------------------------

_STOPPWOERTER = set(
    "der die das und oder mit für von auf ist im in zu den dem des ein eine einer "
    "the a an of to in on for and or with is are as at by from after its it this that "
    "new how why what will über nach bei wie was wird sind hat".split()
)


def _woerter(text: str) -> set[str]:
    rein = "".join(z.lower() if z.isalnum() else " " for z in text)
    return {w for w in rein.split() if len(w) > 2 and w not in _STOPPWOERTER}


def bewerte(meldungen: list[Meldung]) -> list[Meldung]:
    """Gibt jeder Meldung Punkte und sortiert absteigend.

    - Reddit: viele Upvotes und vor allem viele Kommentare = viel Resonanz.
    - Nachrichten: je mehr *andere* Quellen über dasselbe berichten, desto größer
      ist das Thema.
    """
    wortsaetze = [_woerter(m.titel) for m in meldungen]
    for i, m in enumerate(meldungen):
        andere_quellen = {
            meldungen[j].quelle
            for j in range(len(meldungen))
            if j != i and meldungen[j].quelle != m.quelle and len(wortsaetze[i] & wortsaetze[j]) >= 2
        }
        m.punkte = round(
            math.log10(1 + m.upvotes) + 1.5 * math.log10(1 + m.kommentare) + 1.0 * len(andere_quellen),
            2,
        )
    return sorted(meldungen, key=lambda m: m.punkte, reverse=True)

