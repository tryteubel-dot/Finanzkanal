# Finanzkanal

Ein gesichtsloser, deutschsprachiger YouTube-Kanal mit täglichen Börsen-Updates.
An ruhigen Tagen gibt es Erklärvideos zu Grundlagen (ETF, KGV, Dividende …).

Die Arbeit machen mehrere KI-Agenten nacheinander:

1. **Ideen-Agent** (fertig, siehe unten): sucht jeden Morgen die spannendsten Themen.
2. Skript-Agent (kommt später): schreibt aus einer freigegebenen Idee das Video-Skript.
3. Sprache, Video und Upload (kommt später).

---

## 💡 Der Ideen-Agent

Jeden Morgen um **7:00 Uhr** (im Sommer 8:00 Uhr) läuft der Agent automatisch auf GitHub. Er:

1. holt die Kurse von DAX, S&P 500, Nasdaq, Bitcoin, Gold, Öl und beliebten Aktien,
2. liest die Schlagzeilen von tagesschau, n-tv, finanzen.net, CNBC, MarketWatch und Yahoo Finance,
3. schaut, worüber auf Reddit am meisten geredet wird (r/wallstreetbets, r/stocks, r/investing, r/Finanzen, r/mauerstrassenwetten),
4. bewertet alles nach **Resonanz** (viele Upvotes und Kommentare, viele Quellen zum selben Thema, große Kursbewegungen),
5. lässt Claude daraus **5 Video-Ideen auf Deutsch** schreiben: Titel, Hook (die ersten Sätze), warum es wichtig ist, und Quellen-Links. Ist nichts Großes los, kommt ein Erklärvideo dazu.

### ✅ Ideen freigeben

Das Ergebnis landet jeden Morgen als **Issue** in diesem Repo (oben auf den Reiter **Issues** klicken).
Ein Issue ist einfach eine Art Aufgabenzettel. Darin steht für jede Idee ein Kästchen:

- [ ] **1. Beispiel-Idee**

**Hake die Ideen an, die gemacht werden sollen.** Das geht auch in der GitHub-App auf dem Handy.
Der spätere Skript-Agent nimmt nur die angehakten Ideen. Wenn du mit dem Tag fertig bist, kannst du das Issue schließen.

Bei neuen Issues bekommst du automatisch eine Mail bzw. Handy-Benachrichtigung, wenn du das Repo beobachtest (oben rechts **Watch**).

### 🔑 Einmalig einrichten: Claude-Schlüssel

Ohne Schlüssel läuft der Agent auch, er listet dann aber nur die Original-Schlagzeilen auf.
Für richtige Ideen auf Deutsch braucht er einen Schlüssel für Claude:

1. Auf <https://console.anthropic.com> anmelden (eigenes Konto, nicht dasselbe wie claude.ai) und unter **Billing** etwas Guthaben aufladen.
2. Links auf **API Keys** → **Create Key** → Namen „finanzkanal“ eingeben → den Schlüssel kopieren (beginnt mit `sk-ant-`).
3. Hier im Repo: **Settings** → links **Secrets and variables** → **Actions** → **New repository secret**.
4. Bei *Name* `ANTHROPIC_API_KEY` eintragen, bei *Secret* den kopierten Schlüssel einfügen → **Add secret**.

Kosten: grob geschätzt **10–15 Cent pro Tag** (also ein paar Euro im Monat).

### ▶️ Von Hand starten

Reiter **Actions** → links **Ideen-Agent** → rechts **Run workflow** → grüner Knopf. Nach ca. 1–2 Minuten ist das neue Issue da.

### ⚙️ Anpassen

Alles, was man ändern möchte (beobachtete Aktien, Nachrichtenseiten, Subreddits, Erklärthemen, Anzahl Ideen, ab wie viel Prozent eine Bewegung „krass“ ist), steht in [`einstellungen.toml`](einstellungen.toml). Die Datei kann man direkt auf GitHub mit dem Stift-Symbol bearbeiten.

### Optional: Reddit-Zugang

Reddit blockiert manchmal Abrufe von GitHub-Servern. Der Agent versucht es dann über einen zweiten Weg (RSS).
Falls Reddit trotzdem dauerhaft fehlt, kann man einen Reddit-Zugang als Secrets `REDDIT_CLIENT_ID` und `REDDIT_CLIENT_SECRET` hinterlegen (gleicher Weg wie beim Claude-Schlüssel).

---

## Für Entwickler

```bash
pip install -r requirements.txt pytest
python -m pytest -q                    # Tests (ohne Internet)
python -m ideen_agent --nur-anzeigen   # Ergebnis nur anzeigen, kein Issue anlegen
```

Das Issue enthält am Ende einen unsichtbaren Block `<!-- ideen-json … -->` mit allen Ideen als JSON. Den liest der spätere Skript-Agent zusammen mit den angehakten Kästchen aus.
