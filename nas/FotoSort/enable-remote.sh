#!/bin/sh
# HTTPS-Zugang von Gezeiten auf FotoSort umstellen. Andere Dienste im Website-Proxy bleiben unverändert.
. "$(cd "$(dirname "$0")" && pwd)/env.sh"
[ -f "$MAIN" ] && [ -x "$HTTPD" ] || { echo "FEHLER: HTTPS-Proxy der Website nicht gefunden ($P)";exit 1; }
value() { sed -n "s/^[[:space:]]*$1[[:space:]]*\"\{0,1\}\([^\"]*\)\"\{0,1\}.*/\1/p" "$MAIN" | head -n 1; }
CERT=$(value SSLCertificateFile)
KEY=$(value SSLCertificateKeyFile)
HOST=$(value ServerName); HOST=${HOST%%:*}
[ -n "$CERT" ] && [ -n "$KEY" ] && [ -n "$HOST" ] || { echo "FEHLER: Adresse oder Zertifikat fehlt in $MAIN";exit 1; }
if ! grep -q "fotosort.conf" "$MAIN" && ! grep -q "gezeiten.conf" "$MAIN" && listening $RPORT;then
 echo "FEHLER: Port $RPORT wird von einem anderen Programm benutzt";exit 1
fi
cat > "$INC.neu" <<CONF
# Butchies FotoSort, angelegt von enable-remote.sh
Listen $RPORT
<VirtualHost *:$RPORT>
    ServerName $HOST
    SSLEngine on
    SSLCertificateFile "$CERT"
    SSLCertificateKeyFile "$KEY"
    SSLProtocol all -SSLv3 -TLSv1 -TLSv1.1
    ProxyRequests Off
    ProxyAddHeaders On
    LimitRequestBody 1073741824
    ProxyPass /fotosort/ http://127.0.0.1:$PORT/ timeout=240
    ProxyPassReverse /fotosort/ http://127.0.0.1:$PORT/
    Header always set Strict-Transport-Security "max-age=31536000"
    ErrorLog "$P/logs/fotosort-error.log"
</VirtualHost>
CONF
if cmp -s "$INC" "$INC.neu" && grep -q "^Include $INC" "$MAIN" && ! grep -q "gezeiten.conf" "$MAIN";then
 rm -f "$INC.neu"
else
 cp -f "$MAIN" "$MAIN.vor-fotosort"
 [ ! -f "$INC" ] || cp -f "$INC" "$INC.vorher"
 mv -f "$INC.neu" "$INC"
 { grep -v -e "gezeiten\.conf" -e "^Include $INC" "$MAIN.vor-fotosort";echo "Include $INC"; } > "$MAIN"
 if ! "$HTTPD" -t -f "$MAIN" > "$P/fotosort-test.txt" 2>&1;then
  cat "$P/fotosort-test.txt"
  cp -f "$MAIN.vor-fotosort" "$MAIN"
  if [ -f "$INC.vorher" ];then mv -f "$INC.vorher" "$INC";else rm -f "$INC";fi
  echo "FEHLER: Einstellung abgelehnt, alles zurückgesetzt";exit 1
 fi
 rm -f "$INC.vorher" "$P/fotosort-test.txt"
 # alte Einstellung nur umbenennen
 [ ! -f "$OLD" ] || mv -f "$OLD" "$OLD.alt"
 "$HTTPD" -f "$MAIN" -k graceful || sh "$P/start-https.sh"
fi
# Eine App-Installation im WD-Dashboard kann den Proxy beenden: dann wieder starten
n=0
while [ $n -lt 3 ];do
 sleep "${WAIT:-20}"
 listening $RPORT || { echo "HTTPS-Proxy läuft nicht, wird gestartet";sh "$P/start-https.sh"; }
 n=$((n+1))
done
sleep "${WAIT:-20}"
if listening $RPORT;then echo "FERTIG. Adresse für die App: $HOST (HTTPS, Port $RPORT)"
else echo "FEHLER: Port $RPORT ist nicht offen";exit 1;fi
