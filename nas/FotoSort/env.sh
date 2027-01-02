PATH="$PATH:/usr/bin:/bin:/sbin:/usr/sbin:/usr/local/bin:/mnt/HD/HD_a2/Nas_Prog/docker/docker"
export PATH
NAME=butchies-fotosort
DATA=${DATA:-/mnt/HD/HD_a2}
# Ports von Gezeiten übernommen
PORT=8098            # nur am NAS selbst
RPORT=8931           # HTTPS von außen
P=${PROXY_DIR:-/mnt/HD/HD_a2/butchies-raucherstube/https-proxy}
MAIN=$P/httpd-https.conf
INC=$P/fotosort.conf
OLD=$P/gezeiten.conf
HTTPD=${HTTPD:-/usr/local/apache2/bin/httpd}
[ -x "$HTTPD" ] || HTTPD=$(command -v httpd || :)
listening() { netstat -tln 2>/dev/null | grep -q ":$1 "; }
