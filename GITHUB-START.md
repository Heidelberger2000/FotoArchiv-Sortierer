# Erstveröffentlichung auf GitHub

Ziel-Repository: `Heidelberger2000/FotoArchiv-Sortierer` (öffentlich). Erstelle das neue, leere Repository unter https://github.com/new, ohne automatisch generierte README, Lizenz oder .gitignore; diese Dateien liegen bereits im Paket. Wähle keine bestehende fremde oder andere Projekt-Repository-Adresse. Verbinde ggf. das neue Repository mit der GitHub-Integration. Die Anleitung gilt nur für ein leeres Repo; keine unbekannten Änderungen überschreiben.

Alternativ auf einem Rechner, auf dem GitHub CLI eingerichtet ist, im entpackten Projektordner:

```sh
gh auth login
git init -b main
git add .
git status --short  # keine Fotos, Datenbankdateien oder Zugangsdaten enthalten!
git commit -m "Grundversion FotoArchiv Sortierer 1.1.0"
gh repo create Heidelberger2000/FotoArchiv-Sortierer --public --source=. --remote=origin --push
```

Wenn das leere Repository bereits im Browser erstellt wurde, statt `gh repo create`:

```sh
git remote add origin https://github.com/Heidelberger2000/FotoArchiv-Sortierer.git
git push -u origin main
```

Im Anschluss siehe README: erfolgreiches Actions-Ergebnis prüfen, das Container-Paket ggf. auf Public stellen und den anonymen Pull mit `latest` testen. Github Actions erzeugt das Image; ein ZIP allein ist kein Container-Image.
