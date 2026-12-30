# happynewyearslop

Absichtlich schlechte Silvester-Homepage mit Einladung, Countdown, Songs, Bierautomat und Böllerbude.

## Auf einen Server bringen

Nötig ist Docker mit `docker compose` auf dem Server. Davor hängt ein Nginx Proxy Manager (NPM).

```bash
NETZ=npm_default ./deploy.sh user@server
```

`NETZ` ist das Docker-Netz des NPM (`docker network ls`). Im NPM: Scheme `http`, Host `silvester`, Port `80`.

Läuft der NPM auf einer anderen Maschine, `NETZ` weglassen. Dann lauscht die Seite auf Port 8027 (änderbar mit `PORT=`).

Update: gleicher Befehl nochmal. Entfernen: `./deploy.sh user@server --weg`

## Songs neu erzeugen

`python3 tools/make_songs.py` (braucht espeak-ng, ffmpeg, numpy, scipy, pyworld)
