#!/bin/bash
# Schreibt die Webserver-Konfiguration (Caddy) und lädt sie nur bei Änderungen neu.
# Läuft bei der Einrichtung (install.sh) und bei jeder Aktualisierung (update.sh).
#
# 1. Hauptadresse <IP mit Bindestrichen>.sslip.io: App (Zugangscode) und Auswahllisten unter /liste/.
# 2. Eigene Listen-Adresse aus deploy/LISTEN_HOST (z. B. liste.myluo.io): NUR die statischen
#    Auswahllisten, keine App. Sie wird erst aktiv, wenn der DNS-Eintrag (A-Record) auf diesen Server
#    zeigt; vorher bleibt alles wie bisher. Die App erzeugt Links dann mit dieser Adresse
#    (ADRESSE_LISTEN.txt); alte sslip.io-Links funktionieren weiter.
set -euo pipefail
BASE=/opt/myluo
APP=$BASE/app

IP=$(curl -fsS --max-time 5 http://169.254.169.254/hetzner/v1/metadata/public-ipv4 || hostname -I | awk '{print $1}')
HOST="${IP//./-}.sslip.io"
echo "https://$HOST" > $BASE/ADRESSE.txt

LIST_HOST=$(tr -d ' \t\r\n' < $APP/deploy/LISTEN_HOST 2>/dev/null || true)
LIST_OK=""
if [ -n "$LIST_HOST" ] && [[ "$LIST_HOST" =~ ^[a-z0-9.-]+$ ]]; then
  RESOLVED=$(getent ahostsv4 "$LIST_HOST" | awk '{print $1; exit}' || true)
  if [ "$RESOLVED" = "$IP" ]; then LIST_OK=1; fi
fi

LIST_HANDLER="handle_path /liste/* {
		root * $BASE/listen
		header Cache-Control \"no-store\"
		header X-Robots-Tag \"noindex, nofollow\"
		header X-Content-Type-Options \"nosniff\"
		header Referrer-Policy \"no-referrer\"
		header Strict-Transport-Security \"max-age=31536000\"
		file_server
	}"

NEW=$(mktemp)
cat > "$NEW" <<CADDY
$HOST {
	encode gzip
	$LIST_HANDLER
	handle {
		reverse_proxy 127.0.0.1:8501
	}
}
CADDY
if [ -n "$LIST_OK" ]; then
  cat >> "$NEW" <<CADDY

$LIST_HOST {
	encode gzip
	$LIST_HANDLER
	handle {
		header X-Robots-Tag "noindex, nofollow"
		respond "Diese Adresse liefert nur persönliche Literatur-Auswahllisten für Referenten von medupdate-Fortbildungen." 404
	}
}
CADDY
  echo "https://$LIST_HOST" > $BASE/ADRESSE_LISTEN.txt
else
  rm -f $BASE/ADRESSE_LISTEN.txt
fi
chmod 644 $BASE/ADRESSE.txt $BASE/ADRESSE_LISTEN.txt 2>/dev/null || true

if ! cmp -s "$NEW" /etc/caddy/Caddyfile; then
  install -m 644 "$NEW" /etc/caddy/Caddyfile
  systemctl reload-or-restart caddy || echo "WARNUNG: Caddy hat die neue Konfiguration nicht übernommen (alte bleibt aktiv)"
  echo "Webserver-Konfiguration aktualisiert (Listen-Adresse: $([ -n "$LIST_OK" ] && echo "$LIST_HOST" || echo "nur sslip.io"))"
fi
rm -f "$NEW"
