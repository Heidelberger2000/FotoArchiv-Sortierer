# Changelog

## 1.1.1 – 2026-12-27

- Synology-Kompatibilität: nicht unterstützte `cpus`-Angabe aus der Standard-Compose-Datei entfernt.
- Keine UID/GID- oder `user:`-Konfiguration in Compose mehr; das Image läuft weiterhin ohne Root-Rechte.
- Automatisch initialisiertes persistentes Docker-Volume `sorter-data` statt Host-Bind-Mount für SQLite.
- Verständliche Startdiagnose bei unbeschreibbarem Datenbankpfad; vorhandene Daten werden nicht gelöscht.
- Regressionstests für Erststart, Datenpersistenz, Zugriffsfehler und Container-Neuerstellung; aktualisierte Installations- und Backup-Anleitung.

## 1.1.0 – 2026-12-26
- GitHub-Grundversion auf Basis der Synology Edition; kein Funktionsrückbau.
- GitHub Actions: Tests, Docker-Build/Healthcheck, GHCR-Publikation `latest` für AMD64/ARM64.
- Synology Compose lädt ein vorgefertigtes Registry-Image. Keine .env-Datei und kein NAS-Build.
- Entwicklerbezeichnung Heidelberger2000, Containerereignisse im Protokoll und Update-Anleitung.
- GPL-3.0-only.
