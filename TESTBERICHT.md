# Prüfbericht – 26.12.2026 – Grundversion 1.1.0

Ausgeführt in der Entwicklungsumgebung mit Python 3.12.16, FastAPI 0.141.1, Uvicorn 0.52.1, Pillow 13.0.0, httpx 0.28.1:

```text
$ python3 -m unittest discover -s tests -v
Ran 16 tests in 3.369s

OK
```

Die Tests prüfen Authentifizierung, erzwungenen Passwortwechsel, Rollen, CSRF, Moduswechsel, verifiziertes Kopieren/Verschieben, Kollisionen, nachträglich veränderte Dateien, Duplikate, Symlinks und Pfadüberlappung, Bildgrößenlimit für 108-MP-Header, NAS-Systemverzeichnisse und API/Healthcheck. Die FastAPI-TestClient-Bibliothek meldet einen Deprecation-Hinweis für httpx; es trat kein Testfehler auf.

Python-Kompilation, JavaScript-Syntax (`node --check app/static/app.js`) und statisches YAML-Parsing erfolgreich. Originalauszug:

```text
Compose/Workflow YAML statisch geprüft: latest, pull_policy, non-root, persistente Mounts, Publish nach Tests – OK
HTTP /health: 200 {"status":"ok","version":"1.1.0"}
INFO:     FotoArchiv Sortierer 1.1.0 gestartet; Lesemodus aktiv.
```

Der Uvicorn-Prozess wurde lokal gestartet und über echte HTTP-Anfragen angesprochen. Eigenprüfung bezüglich Dateikollisionen, Pfadvalidierung, Persistenz, Netzwerkport, Build-Kontext, CI-Publish-Bedingung und Berechtigungen vorgenommen.

Das öffentliche Repository wurde angelegt. Bei Erstellung dieses Berichts sind der tatsächliche Actions-Lauf, die GHCR-Paket-Sichtbarkeit und der anonyme Pull noch nicht bestätigt. Docker-CLI, Daemon, Ziel-NAS und visuelles UI-Testsystem fehlen; Image-Build, effektive Compose-Validierung und Multiarch-Push sind in GitHub Actions als Prüfungen vorgesehen. Kein abgeschlossener CVE-Scan oder unabhängiges GPT-6.3-Astra-Review. Vor produktivem Betrieb NAS-Berechtigungen, unterstütztes Dateisystem und Restore testen.
