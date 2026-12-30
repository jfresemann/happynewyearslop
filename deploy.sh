#!/usr/bin/env bash
# Direkt auf dem Server ausführen: baut und startet die Silvester-Seite als Docker-Container.
#   ./deploy.sh              Port 3000
#   PORT=8080 ./deploy.sh    anderer Port
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
export PORT="${PORT:-3000}"
docker compose up -d --build
for _ in 1 2 3 4 5 6 7 8 9 10; do
  if docker compose exec -T web wget -qO- http://127.0.0.1/ 2>/dev/null | grep -q einladung.exe; then
    echo "FERTIG! Die Seite läuft auf Port $PORT."; exit 0
  fi
  sleep 1
done
docker compose logs --tail 20
echo "FEHLER: Der Container liefert die Seite nicht aus (Log siehe oben)." >&2; exit 1
