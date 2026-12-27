# Prüfbericht – 27.12.2026 – Version 1.1.1

Lokale Regressionstests:

```text
$ python3 -m unittest discover -s tests -v
Ran 20 tests in 4.296s

OK
```

Alle bisherigen 16 Tests bestanden. Vier zusätzliche Prüfungen decken frische
SQLite-Datenbank, Erhaltung vorhandener Benutzerdaten/Einstellungen bei Neustart,
Zugriffsfehler mit Diagnose, SQLite-Verbindungsfehler ohne Datenverlust und
Ablehnung eines Datenbank-Symlinks ab. Ein Deprecation-Hinweis des FastAPI-TestClients
ist vorhanden, verursacht aber keinen Testfehler.

JavaScript-Syntax: `node --check app/static/app.js` erfolgreich.

Docker- und Compose-Abnahme in GitHub Actions: Original-Compose-Datei mit
lokal gebautem Testimage, automatisch angelegtem benannten Volume,
keiner expliziten Benutzerangabe, Non-Root-Status, HTTP-Healthcheck,
persistenten SQLite-Einstellungen nach Container-Neuerstellung und
Negativtest mit Read-only-Datenbank-Mount.
Die Publikation von `latest` für AMD64/ARM64 erfolgt nach erfolgreichen Tests.
Den konkreten Workflow-Status auf GitHub prüfen.

Eigenprüfung: Startpfad, Volume-Persistenz, Fehlermeldung, Fortbestand der
Non-Root-Härtung, unveränderte Fotomounts, Port 8091, keine .env und latest.
Docker-Daemon und echtes Synology-Zielsystem fehlen lokal. Keine Prüfung der
tatsächlichen NAS-Foto-ACLs, kein abgeschlossener CVE-Scan und kein bestätigtes
unabhängiges GPT-6.3-Astra-Review. Vor produktivem Betrieb Testfotos,
Sicherung und Wiederherstellung prüfen.
