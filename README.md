# seo-ping

Meldet neue und geänderte Seiten von **martin-schaepe.de** und **materialnest.de** einmal täglich automatisch an Suchmaschinen. Außerdem pflegt das Tool die Linkseite **martin-schaepe.de/de/materialien-und-profile** mit allen Profilen und den neuesten Inhalten.

## Was passiert bei jedem Lauf?

1. **Sitemaps scannen.** Jede Seite beider Domains wird abgerufen und per Inhalts-Hash mit dem letzten Lauf verglichen. Skripte, Build-IDs und Nonces zählen dabei nicht, ein Deploy ohne inhaltliche Änderung löst also keine Meldung aus. Das `lastmod` deiner Sitemaps taugt dafür nicht, weil Next.js es bei jedem Abruf auf „jetzt“ setzt.
2. **IndexNow.** Nur neue, geänderte oder gelöschte Seiten gehen in einem Sammel-Request je Domain an `api.indexnow.org`. Von dort erreichen sie Bing (und damit auch ChatGPT-Suche und Copilot), Yandex, Seznam, Naver und weitere. Schlägt eine Meldung fehl, wird sie beim nächsten Lauf nachgeholt.
3. **Ping-O-Matic.** Ein klassischer XML-RPC-Ping geht nur raus, wenn sich auf einer Domain wirklich etwas geändert hat.
4. **Neue Inhalte einsammeln:**
   - **Materialnest:** die neuesten Produktseiten, direkt aus dem Scan
   - **eduki:** alle Material-Links, die auf deinen Materialnest-Seiten stehen. eduki selbst wird dafür nicht abgefragt.
   - **YouTube:** der offizielle RSS-Feed von @materialnest
   - **Veröffentlichungen:** über die ORCID-API (sobald `orcid_id` eingetragen ist), sonst aus der manuellen Liste in `config.yaml`
   - **Instagram/Pinterest:** nur der Profil-Link. Automatisch auslesen ginge nur mit Login und verstößt gegen deren Nutzungsbedingungen.
5. **Feed aktualisieren.** Das Tool schreibt `feed/profile-feed.json`. Die Linkseite auf der Website liest diesen Feed stündlich, neue Inhalte erscheinen dort also ohne Deploy. Ändert sich die Linkseite, meldet der nächste Lauf sie automatisch per IndexNow.
6. **Link-Check.** Profile und Inhalte werden auf tote Links geprüft. Die rund 270 eduki-Links laufen rotierend, 25 pro Tag, damit eduki nicht unnötig belastet wird. ResearchGate, Instagram und Pinterest sperren Bots grundsätzlich. Das gilt als „nicht prüfbar“, nicht als Fehler.

Die Zusammenfassung steht nach jedem Lauf unter **Actions → seo-ping → letzter Lauf**. Schlägt etwas fehl (z. B. ein toter Link oder eine abgelehnte IndexNow-Meldung), schickt dir GitHub eine E-Mail.

## Einrichtung (einmalig)

### 1. Website deployen
Die Änderungen an der Website liegen im Branch `feat/seo-linkseite` (Worktree `~/Developer/martin-schaepe-linkseite`):

- `public/c9d6e6105b7a224b7136bf548b631f52.txt`: IndexNow-Schlüssel, gilt für beide Domains
- `src/app/(public)/[locale]/materialien-und-profile/`: die Linkseite
- `src/lib/infra/profileFeed.ts`: lädt den Feed (Fallback: feste Profile)
- Footer-Link „Alle Profile & Materialien“, Eintrag in `sitemap.ts`, YouTube und Materialnest im `sameAs` der Startseite

Nach dem Merge in `main` und einem Push zieht der Server die Änderung innerhalb von 5 Minuten. Prüfen:

```bash
curl https://martin-schaepe.de/c9d6e6105b7a224b7136bf548b631f52.txt
```

```bash
curl https://materialnest.de/c9d6e6105b7a224b7136bf548b631f52.txt
```

### 2. Dieses Repo auf GitHub anlegen (öffentlich)
Die Website liest den Feed über `raw.githubusercontent.com`. Dafür muss das Repo **öffentlich** sein. Es enthält nur öffentliche Links und Hashes, keine Geheimnisse, und Secrets brauchst du keine.

```bash
gh repo create masmol1996-blip/seo-ping --public --source . --push
```

Bei einem anderen Repo-Namen muss in der Website die Umgebungsvariable `SEO_PING_FEED_URL` gesetzt werden (Standard siehe `src/lib/infra/profileFeed.ts`).

### 3. Ersten Lauf starten
Unter **Actions → seo-ping → Run workflow**. Beim ersten Lauf werden alle rund 310 Seiten einmal gemeldet, danach nur noch Änderungen.

### 4. Empfohlen: Webmaster-Tools
- **Bing Webmaster Tools:** beide Domains hinzufügen (Import aus der Search Console geht mit einem Klick). Unter „IndexNow“ siehst du dort, welche Meldungen angekommen sind.
- **Google Search Console:** Sitemaps einreichen. Google unterstützt weder IndexNow noch Pings, crawlt aber die Sitemap und die Linkseite.

## Lokal ausführen

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
```

```bash
.venv/bin/python -m seo_ping.main --dry-run
```

`--dry-run` liest alles, sendet aber nichts und schreibt das Ergebnis nach `.dry-run/`. Weitere Optionen:

- `--force`: alle Seiten neu melden (nur nach großen Umbauten)
- `--no-health`: ohne Link-Check
- `--gen-key`: neuen IndexNow-Schlüssel erzeugen

Tests laufen mit `.venv/bin/python -m pytest`.

## Anpassen
Alles steht in `config.yaml`: Domains, Profile, Quellen, ORCID-iD, manuelle Einträge, Ping-O-Matic an oder aus und Grenzen für den Link-Check. Nach einem Push mit geänderter `config.yaml` läuft der Workflow sofort.
