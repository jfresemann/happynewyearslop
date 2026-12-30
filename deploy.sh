#!/usr/bin/env bash
# Direkt auf dem Server ausführen: baut und startet die Silvester-Seite als Docker-Container.
# Fehlt Docker, wird es vorher mit dem offiziellen Skript von get.docker.com installiert.
#   ./deploy.sh              Port 3000
#   PORT=8080 ./deploy.sh    anderer Port
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
PORT="${PORT:-3000}"

fehler() { echo "FEHLER: $*" >&2; exit 1; }
root() {
  if [[ $EUID -eq 0 ]]; then "$@"
  elif command -v sudo >/dev/null; then sudo "$@"
  else fehler "Dafür braucht es root-Rechte, und sudo fehlt. Bitte als root ausführen."; fi
}

if ! command -v docker >/dev/null; then
  [[ "$(uname -s)" == Linux ]] || fehler "Docker fehlt. Automatisch installieren geht nur unter Linux."
  echo "==> Docker fehlt, wird installiert (offizielles Skript von get.docker.com)"
  TMP="$(mktemp)"; trap 'rm -f "$TMP"' EXIT
  if command -v curl >/dev/null; then curl -fsSL https://get.docker.com -o "$TMP"
  elif command -v wget >/dev/null; then wget -qO "$TMP" https://get.docker.com
  else fehler "Weder curl noch wget gefunden. Bitte eines davon installieren."; fi
  root sh "$TMP"
  hash -r
  command -v docker >/dev/null || fehler "Docker ließ sich nicht installieren (Meldungen siehe oben)."
fi

# Docker starten, falls es nicht läuft
if ! docker info >/dev/null 2>&1 && ! root docker info >/dev/null 2>&1; then
  echo "==> Starte Docker"
  if command -v systemctl >/dev/null; then root systemctl enable --now docker || true
  else root service docker start || true; fi
  for _ in 1 2 3 4 5 6 7 8 9 10; do root docker info >/dev/null 2>&1 && break; sleep 1; done
  root docker info >/dev/null 2>&1 || fehler "Docker startet nicht. Läuft der Server als LXC-Container, muss dort 'Nesting' an sein."
fi

# Ohne Mitgliedschaft in der Gruppe "docker" läuft alles über sudo
DOCKER=(env "PORT=$PORT" docker)
docker info >/dev/null 2>&1 || DOCKER=(root "${DOCKER[@]}")

"${DOCKER[@]}" compose version >/dev/null 2>&1 \
  || fehler "'docker compose' fehlt. Unter Debian/Ubuntu: apt install docker-compose-plugin (oder docker-compose-v2)"

echo "==> Baue und starte die Seite"
"${DOCKER[@]}" compose up -d --build
for _ in 1 2 3 4 5 6 7 8 9 10; do
  if "${DOCKER[@]}" compose exec -T web wget -qO- http://127.0.0.1/ 2>/dev/null | grep -q einladung.exe; then
    echo "FERTIG! Die Seite läuft auf Port $PORT."; exit 0
  fi
  sleep 1
done
"${DOCKER[@]}" compose logs --tail 20
fehler "Der Container liefert die Seite nicht aus (Log siehe oben)."
