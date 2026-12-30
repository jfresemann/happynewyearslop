#!/usr/bin/env bash
# Bringt die Silvester-Seite auf einen Server, hinter einen Nginx Proxy Manager (NPM).
#
#   ./deploy.sh user@server             hochladen und starten (auch für Updates)
#   ./deploy.sh user@server --weg       Container stoppen und entfernen (Dateien bleiben)
#
# Einstellungen (optional, als Umgebungsvariablen):
#   NETZ=npm_default   Docker-Netz des NPM. Dann wird kein Port nach außen geöffnet.
#   PORT=8027          Port auf dem Server, wenn NETZ nicht gesetzt ist
#   BIND=0.0.0.0       Adresse, auf der dieser Port lauscht
#   SSH_PORT=22        SSH-Port
#   ORDNER=silvester   Zielordner im Home-Verzeichnis auf dem Server
#
# Auf dem Server nötig: Docker mit "docker compose", und der Benutzer darf docker ausführen.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

fehler() { echo "FEHLER: $*" >&2; exit 1; }

ZIEL="${1:-}"; AKTION="${2:-}"
[[ -n "$ZIEL" ]] || { sed -n '2,15s/^# \{0,1\}//p' "$0"; exit 1; }
[[ "$ZIEL" != -* ]] || fehler "Zuerst der Server, z. B. ./deploy.sh user@server"
[[ -z "$AKTION" || "$AKTION" == "--weg" ]] || fehler "Unbekannte Option: $AKTION"

NETZ="${NETZ:-}"; PORT="${PORT:-8027}"; BIND="${BIND:-0.0.0.0}"
SSH_PORT="${SSH_PORT:-}"; ORDNER="${ORDNER:-silvester}"
[[ "$PORT" =~ ^[0-9]{1,5}$ ]]                     || fehler "PORT ist keine Portnummer: $PORT"
[[ "$BIND" =~ ^[0-9.]+$ ]]                        || fehler "BIND ist keine IPv4-Adresse: $BIND"
[[ "$NETZ" =~ ^[A-Za-z0-9_.-]*$ ]]                || fehler "NETZ enthält ungültige Zeichen: $NETZ"
[[ "$ORDNER" =~ ^[A-Za-z0-9_][A-Za-z0-9_.-]*$ ]]  || fehler "ORDNER darf nur ein einfacher Name sein: $ORDNER"
[[ "$SSH_PORT" =~ ^[0-9]*$ ]]                     || fehler "SSH_PORT ist keine Portnummer: $SSH_PORT"

# Eine gemeinsame Verbindung, damit ein Passwort nur einmal abgefragt wird
TMP="$(mktemp -d)"
SSH=(ssh -o ControlMaster=auto -o "ControlPath=$TMP/s" -o ControlPersist=60)
[[ -z "$SSH_PORT" ]] || SSH+=(-p "$SSH_PORT")
trap '"${SSH[@]}" -O exit "$ZIEL" 2>/dev/null || true; rm -rf "$TMP"' EXIT

echo "==> Prüfe Server $ZIEL"
"${SSH[@]}" "$ZIEL" 'docker compose version >/dev/null 2>&1' \
  || fehler "Keine SSH-Verbindung, oder 'docker compose' fehlt auf dem Server."
"${SSH[@]}" "$ZIEL" 'docker info >/dev/null 2>&1' \
  || fehler "Der Benutzer darf Docker nicht benutzen (Gruppe 'docker'?), oder Docker läuft nicht."

if [[ "$AKTION" == "--weg" ]]; then
  "${SSH[@]}" "$ZIEL" "cd '$ORDNER' && docker compose down"
  echo "==> Gestoppt. Die Dateien liegen noch in ~/$ORDNER auf dem Server."
  exit 0
fi

if [[ -n "$NETZ" ]]; then
  "${SSH[@]}" "$ZIEL" "docker network inspect '$NETZ' >/dev/null 2>&1" \
    || fehler "Docker-Netz '$NETZ' gibt es nicht. Vorhandene zeigt: docker network ls"
fi

echo "==> Packe Dateien"
P="$TMP/paket"; mkdir -p "$P/www" "$P/conf"
SEITE=(index.html)
while IFS= read -r f; do SEITE+=("$f"); done < <(grep -oE 'src="[^"]+\.(mp3|webp)"' index.html | cut -d'"' -f2 | sort -u)
for f in "${SEITE[@]}"; do [[ -f "$f" ]] || fehler "Datei fehlt: $f"; done
cp "${SEITE[@]}" "$P/www/"
[[ -d fonts ]] || fehler "Ordner fehlt: fonts"
cp -R fonts "$P/www/"
chmod -R u=rwX,go=rX "$P"

cat > "$P/conf/default.conf" <<'NGINX'
server {
    listen 80;
    root /usr/share/nginx/html;
    index index.html;
    charset utf-8;
    gzip on;
    server_tokens off;
    # private Einladung: nicht in Suchmaschinen aufnehmen
    add_header X-Robots-Tag "noindex, nofollow" always;
    # Browser fragen bei jedem Aufruf nach, ob es eine neue Version gibt
    add_header Cache-Control "no-cache" always;
    location / { try_files $uri $uri/ =404; }
}
NGINX

{
  cat <<'YAML'
name: silvester
services:
  web:
    image: nginx:alpine
    container_name: silvester
    restart: unless-stopped
    volumes:
      - ./www:/usr/share/nginx/html:ro
      - ./conf:/etc/nginx/conf.d:ro
YAML
  if [[ -n "$NETZ" ]]; then
    printf '    networks: [npm]\nnetworks:\n  npm:\n    external: true\n    name: "%s"\n' "$NETZ"
  else
    printf '    ports:\n      - "%s:%s:80"\n' "$BIND" "$PORT"
  fi
} > "$P/docker-compose.yml"

echo "==> Lade hoch nach ~/$ORDNER"
tar -C "$P" -czf - www conf docker-compose.yml \
  | "${SSH[@]}" "$ZIEL" "mkdir -p '$ORDNER' && tar -xzf - --no-same-owner -C '$ORDNER'"

echo "==> Starte Container"
"${SSH[@]}" "$ZIEL" "cd '$ORDNER' && docker compose up -d"

echo "==> Teste"
"${SSH[@]}" "$ZIEL" "cd '$ORDNER' && for i in 1 2 3 4 5 6 7 8 9 10; do
    docker compose exec -T web sh -c 'nginx -t -q && nginx -s reload && wget -qO- http://127.0.0.1/' 2>/dev/null | grep -q einladung.exe && exit 0
    sleep 1
  done; docker compose logs --tail 20; exit 1" || fehler "Der Container liefert die Seite nicht aus (Log siehe oben)."

echo
echo "FERTIG! Jetzt im Nginx Proxy Manager einen Proxy Host anlegen:"
echo "  Domain Names:           deine Domain"
echo "  Scheme:                 http"
if [[ -n "$NETZ" ]]; then
  echo "  Forward Hostname / IP:  silvester"
  echo "  Forward Port:           80"
else
  echo "  Forward Hostname / IP:  IP des Servers (nicht localhost, falls der NPM in Docker läuft)"
  echo "  Forward Port:           $PORT"
fi
echo "  SSL:                    Zertifikat anfordern und 'Force SSL' anschalten"
echo "Bei Updates reicht dieses Skript, am Proxy Host ändert sich nichts."
