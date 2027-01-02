#!/bin/sh
set -eu
APP=${1:?}
. "$APP/env.sh"
exec >>"$DATA/fotosort.log" 2>&1
ROOT="$DATA/Alte Erinnerungen"
if [ -s "$DATA/fotosort-root.txt" ];then ROOT=$(head -n 1 "$DATA/fotosort-root.txt");fi
ROOT=$(cd "$ROOT" && pwd -P)
[ -f "$ROOT/.butchies-fotosort-id" ] || { echo "NAS-Hauptfotothek fehlt";exit 1; }
n=0
until docker info >/dev/null 2>&1;do n=$((n+1));[ "$n" -le 60 ] || exit 1;sleep 5;done
IMG=$NAME:$(sed -n 's/^Version: //p' "$APP/apkg.rc")
docker image inspect "$IMG" >/dev/null 2>&1 || docker build -t "$IMG" "$APP"
if docker inspect "$NAME" >/dev/null 2>&1;then docker rm -f "$NAME";fi
if [ "$(docker inspect -f '{{.State.Running}}' gezeiten-server 2>/dev/null)" = true ];then
 echo "FEHLER: Gezeiten läuft noch. Bitte im WD-Dashboard entfernen, dann FotoSort neu starten.";exit 1
fi
if listening $PORT;then echo "FEHLER: Port $PORT wird von einem anderen Programm benutzt";exit 1;fi
AUTH="$DATA/.fotosort-accounts"
BACKUP="$DATA/FotoSort-Handy-Backup"
STATUS="$ROOT/.fotosort-status"
INBOX="$ROOT/Handy-Eingang"
case "$BACKUP/" in "$ROOT/"*) echo 'Backup muss außerhalb der Galerie liegen';exit 1;; esac
for dir in "$STATUS" "$AUTH" "$BACKUP" "$INBOX"; do
 [ ! -L "$dir" ] || exit 1
 if [ ! -d "$dir" ]; then
  mkdir -m 700 "$dir"
  chown 65534:65534 "$dir"
  if [ "$dir" = "$INBOX" ] || [ "$dir" = "$STATUS" ]; then chmod 755 "$dir";fi
 fi
done
docker run -d --name "$NAME" --restart unless-stopped --network host --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges -v "$ROOT:/library:ro" -v "$STATUS:/status" -v "$AUTH:/accounts" -v "$BACKUP:/backup" -v "$INBOX:/inbox" "$IMG"
n=0
until [ "$(curl -fsS -m 5 http://127.0.0.1:$PORT/health)" = FotoSort-1 ];do n=$((n+1));[ "$n" -le 45 ] || { docker logs --tail 20 "$NAME";exit 1; };sleep 2;done
echo "FotoSort-Server läuft."
sh "$APP/enable-remote.sh"
