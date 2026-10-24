#!/usr/bin/env bash
# Meldet geaenderte Seiten per IndexNow an Bing (und Yandex, Seznam, Naver).
#
# Warum: Bing ist die Suche hinter ChatGPT und Copilot. Ohne Meldung merkt
# Bing neue Termine erst beim naechsten Besuch, und der kann Tage dauern.
# Google nimmt an IndexNow nicht teil; dort reicht die Sitemap.
#
# Der Schluessel liegt als static/<schluessel>.txt im Repo und wird mit
# veroeffentlicht. Er ist kein Geheimnis: Er belegt nur, dass die Meldung
# vom Inhaber der Domain kommt, weil nur der die Datei ablegen kann.
#
#   ./indexnow.sh https://divites-quartett.com/termine.html [...]
#   ./indexnow.sh --alle      alle Adressen aus der Sitemap
set -euo pipefail

HIER="$(cd "$(dirname "$0")" && pwd)"
HOST="divites-quartett.com"
KEYDATEI="$(ls "$HIER"/static/ | grep -E '^[0-9a-f]{32}\.txt$' | head -1)"
if [ -z "$KEYDATEI" ]; then
  echo "IndexNow: kein Schluessel in static/ gefunden." >&2
  exit 1
fi
KEY="${KEYDATEI%.txt}"

if [ "${1:-}" = "--alle" ]; then
  set -- $(grep -o '<loc>[^<]*' "$HIER/build/sitemap.xml" | sed 's/<loc>//')
fi
[ "$#" -gt 0 ] || { echo "IndexNow: keine Adressen uebergeben." >&2; exit 1; }

liste="$(printf '"%s",' "$@")"
json="{\"host\":\"$HOST\",\"key\":\"$KEY\",\"keyLocation\":\"https://$HOST/$KEYDATEI\",\"urlList\":[${liste%,}]}"

code="$(curl -s -o /dev/null -w '%{http_code}' -X POST https://api.indexnow.org/indexnow \
  -H 'Content-Type: application/json; charset=utf-8' -d "$json" || echo 000)"
case "$code" in
  200|202) echo "   IndexNow: $# Adresse(n) gemeldet (HTTP $code)." ;;
  *)       echo "   IndexNow: Meldung abgelehnt oder nicht erreichbar (HTTP $code). Seite ist trotzdem online." >&2 ;;
esac
