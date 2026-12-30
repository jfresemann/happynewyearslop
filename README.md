# happynewyearslop

Absichtlich schlechte Silvester-Homepage mit Einladung, Countdown, Songs, Bierautomat und Böllerbude.

## Auf dem Server starten

Direkt auf dem Server ausführen. Fehlt Docker, installiert das Skript es selbst:

```bash
./deploy.sh
```

Die Seite läuft dann auf Port 3000 (anderer Port: `PORT=8080 ./deploy.sh`).
Update: `git pull`, dann nochmal `./deploy.sh`. Stoppen: `docker compose down`.

## Songs neu erzeugen

`python3 tools/make_songs.py` (braucht espeak-ng, ffmpeg, numpy, scipy, pyworld)
