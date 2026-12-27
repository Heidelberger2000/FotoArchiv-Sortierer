# FotoArchiv Sortierer – V1.1.1

**Release:** 27.12.2026 · © 2026 Heidelberger2000 (Entwicklername in der Web-Oberfläche einstellbar)

Eigenständiges, lokal betriebenes Schwesterprojekt des FotoArchiv Wächters. Es verändert keine bestehende Wächter-Installation und benötigt keine Cloud-Konten. Die Anwendung erstellt eine nachvollziehbare Vorschau der Sortierung und kopiert oder verschiebt Fotos anhand frei kombinierbarer Kriterien. Sie ist kein Backup-Programm und löscht keine Duplikate automatisch.

## Installieren

Die Installation über Synology DSM Container Manager ist in `README.md` beschrieben. Diese Ausgabe nutzt den lokalen NAS-Port 8091, das automatisch erstellte persistente Docker-Volume `sorter-data` (keine manuelle UID/GID-Angabe) und standardmäßig den abgesonderten Testfotoordner `storage/photos`. Den tatsächlichen NAS-Freigabeordner einmalig in der Compose-Datei zuordnen. Benutzer, Modus, Scanpfade und Sortierregeln anschließend ausschließlich in der Web-Oberfläche verwalten.

### Erstanmeldung

- Benutzername: `admin`
- Initialpasswort: `admin`
- Zwingende Passwortänderung auf mindestens 12 Zeichen bei der ersten Anmeldung. Das Initialpasswort wird nicht erneut erzeugt, solange die bestehende Datenbank vorhanden ist.
- Entwicklername unter **System** prüfen oder ändern. Der Standard ist der GitHub-Name Heidelberger2000.

## Bedienungsablauf

1. Unter **Sortierregeln** die vorhandenen relativen Scanordner (mehrere möglich) auswählen und den getrennten Zielordner angeben. Keine absoluten Pfade, keine überlappenden Quellen/Ziele, keine symbolischen Links. Beispiel: `familie/unsortiert` und `familie/archiv`.
2. Sortierkriterien hinzufügen und ihre Reihenfolge festlegen, z. B. Jahr → Monat → Kamera → Dateiformat. Kopieren oder Verschieben bestimmen (Vorgabe **Kopieren**).
3. **Vorschau erstellen**. Die App scannt rekursiv und speichert Quell-/Zielpfade, Metadaten, Dateigröße, Prüfsummen und Dateisignaturen. Es werden keine Fotoordner oder Fotos verändert.
4. In **Sortieraufträge** die Vorschau prüfen. Falls Regeln oder Fotos geändert wurden, eine neue Vorschau erstellen. Jede Vorschau speichert ihre Regeln unveränderlich; eine spätere Regeländerung ändert ältere Vorschauen nicht.
5. Admin: auf **Lesemodus** klicken, Warnung bestätigen und eigenes Passwort eingeben. Im Schreibmodus die gewünschte Vorschau öffnen und die Dateioperation samt Passwort und Warnung ausdrücklich bestätigen.
6. Ergebnisse prüfen. Ein Auftrag wird nur einmal ausgeführt. Fehlerhafte Einträge oder Warnungen müssen separat untersucht werden. In den Lesemodus zurückkehren (Passwort erneut erforderlich).

### Sortierkriterien

| Kriterium | Beispiele / Verhalten |
|---|---|
| Jahr, Monat, Tag | `2024/03/15`; EXIF-Aufnahmedatum bevorzugt; optionaler Fallback auf Dateiänderungszeit, sonst `Unbekannt`-Ordner |
| Kamera | `Canon EOS R5`; EXIF-Hersteller und Modell |
| Dateiformat | `JPG`, `PNG`, `CR3`, `NEF` etc., anhand Dateiendung |
| Auflösung | `6000x4000`, anhand der lesbaren Bilddimensionen |
| Schärfe | `Scharf`, `Möglicherweise-unscharf`, `Nicht-bewertet`; heuristische Kantenvarianz eines verkleinerten Graustufenbildes (einstellbarer Schwellwert, keine KI) |
| GPS | `Lat_+51.4_Lon_+7.7`; offline auf 0,1° gerundete EXIF-Koordinaten, sonst `Ohne-GPS`. Keine Geocodierung oder Ortsnamen. |
| Duplikatstatus | `Erstes-Exemplar`, `Duplikat`; exakte SHA-256-Gleichheit innerhalb des aktuellen Scans. Das erste nach Scanreihenfolge ist Referenz, keine automatische Bevorzugung der besten Kopie. |

JPEG, PNG, WebP, TIFF, BMP, GIF, AVIF, HEIC/HEIF und verbreitete RAW-Endungen sind im Scanfilter enthalten. Die tatsächliche Metadatenunterstützung hängt vom Pillow-Decoder ab. Insbesondere RAW/HEIC können nur nach enthaltenen/verfügbaren Informationen bzw. Dateiendung und Dateiänderungszeit sortiert werden. RAW wird nicht entwickelt oder konvertiert. Videos und XMP-Sidecars werden nicht verschoben; zusammengehörige Dateien bei Bedarf separat sichern bzw. verarbeiten. Bei Mehrbildformaten wird für die Schärfe nur das erste Bild bewertet.

## Sicherheits- und Datenkonzept

- Rollen: Administrator verwaltet Regeln, Modus, Benutzer und Audit-Log. Operator darf Vorschauen erstellen und in vom Admin freigegebenem Schreibmodus Aufträge mit eigenem Passwort ausführen. Alle angemeldeten Nutzer sind Teil eines vertrauenswürdigen Archivteams und sehen dieselben Aufträge. Keine Mandantenfähigkeit.
- Passwort-Hashes: PBKDF2-HMAC-SHA256 mit individuellem Salt und 600.000 Iterationen. Zeitlich begrenzte serverseitige Sitzungen, HttpOnly-/SameSite-Cookies, CSRF-Token, Drosselung fehlgeschlagener Passwortversuche. Keine Standard-Geheimnisse außer dem verpflichtend zu wechselnden Bootstrap-Passwort.
- Lesemodus ist eine Anwendungssperre, **kein** Read-only-Mount des Betriebssystems. Für eine strikt schreibgeschützte Testphase kann der Foto-Bind-Mount zusätzlich `read_only: true` erhalten; Schreibvorgänge funktionieren dann nicht.
- Der Scan folgt keinen Dateisymlinks und schließt Verzeichnis-Symlinks aus. NAS-interne Verzeichnisse wie `@eaDir`, `#recycle`, `#snapshot` und versteckte Pfade sind ausgeschlossen, selbst bei direkter Eingabe. Quell- und Zielpfade liegen unter `/photos`; keine Systemordner einbinden. Verwende dedizierte Mounts.
- Vorhandene Zieldateien werden niemals absichtlich überschrieben. Bei Vorschau entsteht bei Kollision ein Namenssuffix `__2`, `__3` usw.; später entstandene Kollisionen führen zu einem Fehler statt einer Überschreibung.
- Verschieben erfolgt als Kopie mit SHA-256-Abgleich, synchronisiertem Schreiben und atomarer Veröffentlichung ohne Überschreiben (Hardlink innerhalb des Zielverzeichnisses). Erst danach wird die Originaldatei entfernt. Das Dateisystem muss reguläre Hardlinks und Verzeichnissynchronisierung unterstützen! Bei nicht unterstützenden NAS-/Dateisystemen scheitert die Operation sicher, statt unsicher auf einen anderen Mechanismus zu wechseln. Abhängig vom Dateisystem kann ein Verschieben vorübergehend den Platz für beide Kopien benötigen. Dateiinhalte und eingebettete Metadaten bleiben bitidentisch, mtime wird übernommen; Besitzer, ACLs, xattrs, ursprüngliche Berechtigungen und Sidecars werden nicht übernommen. Zieldateien erhalten Modus 0640.
- Änderungen an der Quelle zwischen Vorschau und Ausführung werden erkannt. Während eines Sortierlaufs dürfen andere Anwendungen nicht dieselben Quell-/Zielverzeichnisse ändern. Die Pfadprüfung schützt nicht gegen einen böswilligen lokalen Schreibberechtigten, der Verzeichnisse exakt während der Verarbeitung austauscht.
- Bei einem Absturz während der Verarbeitung bleiben Einträge als „unterbrochen“/„Prüfung nötig“ markiert; keine automatische Fortsetzung oder Löschung. Prüfe Quelle und Ziel anhand der Inhalte. Temporäre `.foto-sort-*.tmp` können nach einem harten Abbruch verbleiben; nur nach manueller Prüfung entfernen. Es gibt keine automatische Rückgängig-Funktion.
- Bildsicherheit: 150-Megapixel-Grenze für Bilderkennung, maximal 20 MP tatsächliche Dekodierung für Schärfe (JPEG kann vorab heruntergerechnet werden). 108-MP-Header werden ohne alte Standardwarnung gelesen; überdimensionierte oder nicht lesbare Bilder fallen auf Dateimetadaten zurück. Keine globale Abschaltung des Schutzes.
- Docker: Nicht-root, schreibgeschütztes Root-Dateisystem, alle Linux-Capabilities entfernt, `no-new-privileges`, RAM-/PID-Limits; kein festes CPU-Limit in der Standard-Compose-Datei (Synology-Kompatibilität). Keine Docker-Socket-Einbindung, keine privilegierten Container. Paket-/Image-CVE-Scan ist auf dem Zielhost vor produktivem Betrieb nachzuholen.
- Privatsphäre: keine Uploads, keine externen Geocoding- oder KI-Dienste. Dateipfade, GPS-Raster und Metadaten werden lokal in SQLite gespeichert; Datenbank entsprechend schützen. Audit-Log enthält Benutzer-/Vorgangsdetails; die Auftragsübersicht zeigt die letzten 50, Systemprotokoll die letzten 200 Ereignisse. Es gibt keine automatische Löschung der Datenbankhistorie.

**Achtung:** Vor dem ersten Schreibversuch unabhängiges, wiederherstellbares Backup erstellen und mit Testfotos arbeiten. Große Archive benötigen ausreichend Platz für SQLite, Dateikopien und SHA-256-Lesevorgänge. Die Schutzmechanismen ersetzen kein Backup.

## Backup, Aktualisierung, Wiederherstellung

Die Web-UI zeigt die Release-Version und den Aktualisierungsweg an. Vollautomatische Updates über den Browser sind bewusst nicht umgesetzt: kein Docker-Socket, keine Ausführung beliebiger hochgeladener Release-Dateien. Neue Releases werden am Docker-Host installiert. Eine sichere UI-Update-Automatisierung benötigt künftig einen separaten, vertrauenswürdigen Release-/Host-Updater.

Vor Updates laufende Aufträge beenden und Lesemodus aktivieren. Dann `docker compose stop` und **Volume `sorter-data` einschließlich SQLite-WAL/SHM-Dateien** sowie Foto-Mount separat auf ein unabhängiges Medium sichern. Bei einem neuen Release Compose-Einstellungen, das Volume `sorter-data` und das gemountete Fotoarchiv behalten; danach `docker compose pull` und `docker compose up -d`. Erfolgskriterium: `/health` antwortet mit `{"status":"ok","version":"..."}`, Anmeldung und vorhandene Regeln funktionieren. Bei Problemen Container stoppen, vorherige Anwendungsversion und konsistentes Backup gemeinsam wiederherstellen.

Im Proxmox-LXC-Betrieb (falls verwendet) können externe Bind-Mount-Inhalte von CT-Backups ausgeschlossen sein; separate Foto-/Datenbanksicherung und Restore-Test sind dann besonders wichtig. Für Docker in produktiven Umgebungen ist eine VM die bevorzugte Isolation. Es wird keine Änderung am Proxmox-Host vorgenommen.

## Prüfungen

Lokale Tests (Python 3.12; `httpx` zusätzlich für FastAPI-TestClient):

```bash
python -m pip install -r requirements.txt httpx
python -m unittest discover -s tests -v
python -m compileall -q app
node --check app/static/app.js
```

Docker-Abnahme nach Installation: im Container Manager den Projektstatus/Health-Status prüfen; im Browser `http://NAS-IP:8091/health` aufrufen. Optional per SSH: `docker compose config --quiet`, `docker compose ps`. Der Service soll `healthy` werden und die Antwort `{"status":"ok","version":"1.1.1"}` liefern. Ein Testscan mit mehreren Beispieldateien muss im Lesemodus keine Änderungen bewirken; Kopieren und Verschieben zunächst ausschließlich mit entbehrlichen Testfotos prüfen.
