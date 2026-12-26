# FotoArchiv Sortierer

**Version 1.1.0 · 26.12.2026 · © 2026 Heidelberger2000**  
Grundversion für GitHub / GitHub Container Registry (GHCR). Ein eigenständiges Schwesterprojekt des FotoArchiv Wächters.

Die lokale Webanwendung organisiert Fotos nach kombinierbaren Regeln. Keine Cloud-Übertragung, keine EXIF-Standortübermittlung, keine automatische Löschung von Duplikaten. Für Docker und Synology Container Manager. Die Anwendung wird als fertiges Container-Image mit dem Tag **`latest`** bereitgestellt; keine `.env`-Datei erforderlich.

## Funktionen

- Mehrere Scanordner; Sortierung nach Aufnahmedatum, Kameramodell, Dateiendung, Auflösung, heuristischer Schärfe, EXIF-GPS-Raster sowie exakten SHA-256-Duplikaten.
- Reihenfolge der Kriterien frei definierbar, Vorschau, Aufträge, Fortschritt, Ergebnis-, Audit- und Containerprotokolle.
- Kopiermodus (Standard) und Verschiebemodus, keine Überschreibung; Zielinhalt wird vor Entfernen des Originals verifiziert.
- Rollen (Admin/Operator), erzwungener Initialpasswortwechsel, passwortgeschützter Wechsel zwischen Lese-/Schreibmodus, explizite Warnung und Passwort vor Schreibauftrag.
- Ausschluss von NAS-internen Ordnern (`@eaDir`, `#recycle`, Snapshots, versteckte Dateien), Symlinks und überlappenden Quell-/Zielpfaden.
- Benutzer und Anwendungsregeln werden im Browser verwaltet und lokal in SQLite gespeichert.

Die Schärfebewertung ist heuristisch, nicht KI-gestützt. GPS ist ein Offline-Koordinatenraster, keine Ortsnamensuche. RAW/HEIC-Metadaten hängen vom Decoder ab; keine Umwandlung. Videos und Sidecars werden nicht sortiert. **Backup und Testlauf sind zwingend empfohlen**; die Schutzmaßnahmen können Datenverlustrisiken nicht vollständig ausschließen.

## Installation: Synology Container Manager

### Voraussetzungen

DSM mit Container Manager, freier NAS-Port 8091, ein NAS mit unterstützter 64-Bit-Architektur (AMD64 oder ARM64; kompatibles Gerät vorausgesetzt). Für Download des Images Internetzugang zu `ghcr.io`. Ein eigenes eingeschränktes DSM-Dienstkonto mit gezielten Rechten auf Foto- und Datenordner. Auf dem NAS wird nichts kompiliert.

### 1. Projektordner vorbereiten

Lege in File Station einen Ordner an, z. B. `/volume1/docker/fotoarchiv-sortierer`. Speichere darin die mitgelieferte `docker-compose.yml` und erstelle folgende Unterordner (im Repository sind sie mit Platzhaltertext erhalten):

```text
fotoarchiv-sortierer/
├── docker-compose.yml
└── storage/
    ├── data/
    └── photos/
        ├── inbox/
        └── sorted/
```

Die Standardkonfiguration verwendet diese Testordner und greift nicht auf deine bestehende Fotofreigabe zu. Zum Test einige **Kopien** von Fotos unter `storage/photos/inbox/` ablegen. Die SQLite-Datenbank entsteht in `storage/data` und muss über Updates erhalten bleiben.

### 2. NAS-Freigabe und Rechte (einmalig)

Bei Nutzung eines anderen freigegebenen Ordners den ersten Bind-Mount in `docker-compose.yml` anpassen, beispielsweise:

```yaml
    volumes:
      - /volume1/FotosArchiv:/photos
      - ./storage/data:/data
```

`FotosArchiv` ist ein Beispiel, nicht dein tatsächlicher Freigabename. Beide Hostverzeichnisse müssen vorhanden sein. **Nie** die komplette Volume-Wurzel `/volume1` oder DSM-Systempfade einbinden. In der Web-UI werden später relative Pfade unter `/photos` gewählt. Quellen und Ziel müssen getrennte Unterordner sein.

Der Container läuft ohne Root-Rechte. Die Compose-Vorgabe `user: "1000:1000"` ist numerisch die Image-Identität, nicht zwingend dein DSM-Dienstkonto. Bestimme UID und GID des tatsächlichen eingeschränkten Kontos (optional per SSH `id NAME_DES_DIENSTKONTOS`) und ersetze bei Bedarf ausschließlich die `user`-Zeile. Gib dem Konto über DSM explizite Lese-/Schreibrechte auf Datenbank, Quelle und Ziel entsprechend dem gewünschten Betrieb. Nur Leserrechte an Quellen für Kopieren; Verschieben benötigt zusätzlich Rechte zum Entfernen der Quelldateien. Keine Freigabe mit `chmod 777`, kein Docker-Socket, kein Betrieb als root.

Erstanlage von Benutzer, Scanordnern und Sortierregeln erfolgt ausschließlich in der Web-UI; das Mounting von Hostpfaden und die Host-UID/GID bleiben aus technischen Gründen einmalige Docker-Einstellungen.

### 3. Projekt erstellen

1. Container Manager → **Projekt → Erstellen**.
2. Projektname `fotoarchiv-sortierer`, vorbereiteten Projektordner auswählen und `docker-compose.yml` einlesen.
3. Falls DSM einen YAML-Editor anzeigt, Einstellungen aus Schritt 2 prüfen. Web Station/Webportal ist nicht nötig.
4. Projekt starten und prüfen, dass der Container läuft und der Status `healthy` erscheint.
5. Browser öffnen: `http://NAS-IP:8091` (NAS-IP ersetzen). Gesundheitsprüfung: `http://NAS-IP:8091/health`.

Erstanmeldung: `admin` / `admin` – das Passwort muss sofort geändert werden (mindestens 12 Zeichen). Das Initialpasswort ist öffentlich bekannt und darf nur in einem geschützten Netz genutzt werden. Die App startet stets im Lesemodus. Der Administrator kann zunächst nur lesend Fotos scannen und die Vorschau prüfen.

Die direkte Portbindung erlaubt Verbindungen an den Host-Interfaces. Port 8091 **nicht über den Router veröffentlichen**; Zugriff nur aus dem vertrauenswürdigen LAN. HTTP ist unverschlüsselt, HTTPS am Reverse Proxy mit `SECURE_COOKIE: "1"` ist für regelmäßige Nutzung vorzuziehen. Firewall-Zugriff aus nicht erlaubten Netzen prüfen. Ein Container läuft mit einem Worker; keine zweite Instanz auf dieselbe Datenbank starten.

## Installation: Docker Compose (CLI)

Im Ordner mit `docker-compose.yml` und den vorbereiteten persistenten Verzeichnissen:

```sh
docker compose config --quiet
docker compose pull
docker compose up -d
docker compose ps
```

`docker compose pull` kann erst erfolgreich sein, wenn das zugehörige GHCR-Paket gebaut und öffentlich sichtbar ist. Die Image-Adresse lautet:

```text
ghcr.io/heidelberger2000/fotoarchiv-sortierer:latest
```

## Updates – immer `latest`

Keine Versionsnummer in Compose und keine `.env`-Datei. Die interne Versionsnummer im Web-UI/Healthcheck bleibt zur Diagnose erhalten. `pull_policy: always` fordert beim Deploy den aktuellen Image-Tag an. **Ein laufender Container wird dadurch nicht automatisch ersetzt.** Vor einem Update laufende Aufträge beenden, Lesemodus einschalten, Container stoppen und `storage/data` plus Fotos unabhängig sichern; dann:

```sh
docker compose pull
docker compose up -d
```

In Synology Container Manager: neues Image herunterladen bzw. aktualisieren, anschließend Projekt mit derselben Compose-Datei neu bereitstellen, sodass der Container wirklich neu erzeugt wird. Ein bloßer Container-Neustart genügt nicht. Falls eine ältere DSM-Compose-Version `pull_policy` nicht akzeptiert, nur diese Zeile entfernen; weiterhin ausdrücklich `latest` herunterladen und neu bereitstellen. Daten-/Foto-Mounts beibehalten, nicht löschen. Bei einem Fehler vorheriges Image per gesichertem Digest und konsistentes Backup wiederherstellen. Kein automatischer unkontrollierter Containerwechsel während laufender Dateioperationen. Kein Docker-Socket für Web-UI-Updates.

## Für Entwickler / GitHub-Publikation

Der Workflow `.github/workflows/docker-image.yml` prüft Python-Tests, JavaScript und Compose, baut und startet das Image für den Healthcheck, und publiziert nach erfolgreichem Test auf `main` eine Multi-Architektur-Version (linux/amd64, linux/arm64). Pull Requests testen, publizieren aber keine Images. Pushes auf `main` und manuelles Auslösen auf `main` können `latest` aktualisieren. Es wird das GitHub-eigene `GITHUB_TOKEN` mit `packages: write` benutzt; kein zusätzlicher Secret- oder `.env`-Eintrag ist notwendig. Die GitHub-Actions-Ausführungsberechtigungen müssen im Repository erlaubt sein.

**Erstveröffentlichung** (nur Eigentümer des Repositorys):

1. Quellcode in `Heidelberger2000/FotoArchiv-Sortierer` auf Branch `main` veröffentlichen. Keine echten Fotos, SQLite-Daten oder privaten Dateien committen! Das Projekt enthält nur Testordner-Hinweise und eine Docker-Build-Allowlist.
2. GitHub → **Actions → Test and publish latest image**: erfolgreichen Test-, Build- und Publish-Job abwarten. Bei fehlendem automatischen Lauf manuell auf `main` starten.
3. GitHub → Profil → **Packages → fotoarchiv-sortierer → Package settings → Change visibility → Public**. GHCR-Pakete können beim ersten Push privat sein, auch wenn der Quellcode öffentlich ist. Öffentliches GHCR-Image ist ohne Login pullbar.
4. Unangemeldeten Pull und Manifest prüfen:

```sh
docker pull ghcr.io/heidelberger2000/fotoarchiv-sortierer:latest
docker buildx imagetools inspect ghcr.io/heidelberger2000/fotoarchiv-sortierer:latest
```

Erfolg: der Pull funktioniert ohne Registry-Anmeldung und die Liste enthält `linux/amd64` und `linux/arm64`. Das Paket muss wirklich publiziert sein; eine bloß vorhandene Workflow-Datei beweist keinen erfolgreichen Image-Upload.

Lokaler Entwicklertest (Python 3.12):

```sh
python -m pip install -r requirements.txt -r requirements-test.txt
python -m unittest discover -s tests -v
node --check app/static/app.js
```

Lokaler Build (optional, für Entwicklung; Installation verwendet das GHCR-Image):

```sh
docker build -t fotoarchiv-sortierer:local .
```

## Sicherheit / Archivbetrieb

Der Lesemodus ist eine Anwendungssperre; für strikt schreibgeschützte Tests den Foto-Bind-Mount zusätzlich `:ro` setzen. Das Ziel muss Hardlinks und Verzeichnissynchronisierung unterstützen. Kein sicheres Verschieben auf ungetesteten Netzwerkdateisystemen voraussetzen. Bei unterbrochenen Aufträgen keine automatische Fortsetzung; Dateisystem und Meldungen prüfen. Vor Produktiveinsatz unabhängiges Backup und Wiederherstellung testen. Weitere Details: `HANDBUCH.md`.

## Lizenz und Referenzen

GPL-3.0-only (siehe `LICENSE`). Copyright 2026 Heidelberger2000.  
- GitHub Actions / Docker-Images: https://docs.github.com/en/actions/tutorials/publish-packages/publish-docker-images
- GitHub Container Registry: https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry
- Synology-Projektverwaltung: https://kb.synology.com/en-global/DSM/help/ContainerManager/docker_project
