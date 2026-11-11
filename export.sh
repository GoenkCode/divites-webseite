#!/usr/bin/env bash
# Baut die Seite aus dem Vault und veroeffentlicht sie.
#
# Warum kein GitHub-Actions-Workflow: Der Build braucht die Termindatei aus
# dem lokalen Obsidian-Vault. Den gibt es auf GitHub nicht. Ein Workflow
# muesste aus einer mitgepushten Kopie bauen — doppelte Datenhaltung fuer
# nichts, und er verlangt einen workflow-Scope, den die CLI-Anmeldung nicht
# hat. Also wird lokal gebaut und nur das Ergebnis ausgeliefert.
#
# Der Branch gh-pages wird ueber ein separates git-worktree befuellt.
# Die naheliegende Variante — im Arbeitsverzeichnis den Branch wechseln und
# aufraeumen — haette rm -rf auf den Quellbaum losgelassen. Bricht das mitten
# drin ab, steht man vor einem halb geloeschten Repo. Ein worktree fasst das
# Arbeitsverzeichnis nicht an.
#
#   ./export.sh            baut und veroeffentlicht
#   ./export.sh --nur-bau  baut nur, veroeffentlicht nicht
set -euo pipefail

HIER="$(cd "$(dirname "$0")" && pwd)"
cd "$HIER"

echo "== Bauen =="
python3 generate_webseite.py

# Ein Deploy mit leerer Terminliste waere schlimmer als ein veralteter Stand.
# '<li class="termin' statt 'class="termin"': seit der Monatsgliederung
# tragen Folgetermine am selben Tag die Klasse "termin termin--folge".
# Die alte Zaehlung traf die nicht und meldete 24 statt 40 - eine
# Sicherung, die zu niedrig zaehlt, schlaegt irgendwann falsch an.
anzahl="$(grep -c '<li class="termin' build/termine.html || true)"
if [ "${anzahl:-0}" -lt 1 ]; then
  echo "ABBRUCH: keine Termine im Generat." >&2
  exit 1
fi

# Ohne CNAME verwirft GitHub die eigene Domain bei jedem Deploy.
if [ ! -f build/CNAME ]; then
  echo "ABBRUCH: CNAME fehlt im Generat." >&2
  exit 1
fi

echo "   $anzahl Termine, CNAME vorhanden."

if [ "${1:-}" = "--nur-bau" ]; then
  echo "Nur gebaut, nichts veroeffentlicht."
  exit 0
fi

echo "== Veroeffentlichen =="

WT="$(mktemp -d)"
aufraeumen() {
  git worktree remove --force "$WT" >/dev/null 2>&1 || true
  rm -rf "$WT"
}
trap aufraeumen EXIT

if git show-ref --verify --quiet refs/heads/gh-pages; then
  git worktree add -q "$WT" gh-pages
else
  git worktree add -q --detach "$WT"
  git -C "$WT" checkout -q --orphan gh-pages
  git -C "$WT" rm -rq --cached . >/dev/null 2>&1 || true
fi

# Nur innerhalb des worktree loeschen, nie im Quellbaum.
find "$WT" -mindepth 1 -maxdepth 1 ! -name .git -exec rm -rf {} +
cp -R build/. "$WT"/

git -C "$WT" add -A
if git -C "$WT" diff --cached --quiet; then
  echo "   Generat unveraendert gegenueber dem letzten Commit."
else
  git -C "$WT" commit -q -m "Stand $(date '+%Y-%m-%d %H:%M')"
fi

# Verglichen wird mit origin, nicht mit dem letzten lokalen Commit.
# Scheitert ein Push -- etwa weil das falsche GitHub-Konto angemeldet ist --,
# bleibt der Commit lokal stehen. Der naechste Lauf faende dann "keine
# Aenderung", meldete Erfolg und pushte nie. Genau das ist am 28.09.2026
# passiert: auf gh-pages lag das neue Generat, online stand der Vortag, und
# das Skript sagte zweimal, es sei alles in Ordnung. Eine Sicherung, die
# Erfolg meldet, ohne ihn zu pruefen, ist schlimmer als keine.
git -C "$WT" fetch -q origin gh-pages 2>/dev/null || true
fern="$(git -C "$WT" rev-parse origin/gh-pages 2>/dev/null || echo keiner)"
if [ "$(git -C "$WT" rev-parse HEAD)" = "$fern" ]; then
  echo "   Steht bereits veroeffentlicht online, nichts zu tun."
  exit 0
fi

# Welche Seiten haben sich geaendert? Vor dem Push bestimmen, solange
# origin/gh-pages noch auf den alten Stand zeigt.
neu="$(git -C "$WT" rev-parse HEAD)"
if [ "$fern" = "keiner" ]; then
  geaendert="$(git -C "$WT" ls-files '*.html')"
else
  geaendert="$(git -C "$WT" diff --name-only "$fern" "$neu" -- '*.html')"
fi

git -C "$WT" push -q --force origin gh-pages
echo "   Veroeffentlicht. GitHub Pages baut jetzt."

# IndexNow erst melden, wenn die Seite wirklich online ist. Meldet man
# vorher, holt Bing sofort ab und bekommt den alten Stand -- und kommt so
# bald nicht wieder. Gewartet wird auf den Pages-Build zu genau diesem
# Commit, nicht auf irgendeinen: am 22.10.2026 hing einer fast sechs
# Minuten in der Warteschlange. Abgefragt wird ueber gh statt ueber die
# Seite selbst, weil die Firewall im A+W-Netz die Domain sperrt.
[ -n "$geaendert" ] || { echo "   Keine HTML-Seite geaendert, nichts an IndexNow zu melden."; exit 0; }
echo "== Warten auf GitHub Pages =="
status=""
for _ in $(seq 1 40); do
  status="$(gh run list -R GoenkCode/divites-webseite -b gh-pages -L 5 \
    --json headSha,status,conclusion \
    --jq ".[] | select(.headSha==\"$neu\") | .status + \"/\" + (.conclusion // \"\")" 2>/dev/null | head -1 || true)"
  case "$status" in
    completed/success) break ;;
    completed/*)       echo "   Pages-Build gescheitert ($status). IndexNow nicht gemeldet." >&2; exit 1 ;;
  esac
  sleep 15
done
if [ "$status" != "completed/success" ]; then
  echo "   Pages-Build nach zehn Minuten nicht fertig. IndexNow spaeter von Hand: ./indexnow.sh --alle" >&2
  exit 0
fi
echo "   Online."

urls=()
while IFS= read -r f; do
  [ -n "$f" ] || continue
  # Startseiten ohne index.html, wie in canonical und Sitemap. Seit der
  # englischen Fassung (11.11.2026) gibt es zwei davon.
  case "$f" in
    index.html)    urls+=("https://divites-quartett.com/") ;;
    en/index.html) urls+=("https://divites-quartett.com/en/") ;;
    *)             urls+=("https://divites-quartett.com/$f") ;;
  esac
done <<< "$geaendert"
"$HIER/indexnow.sh" "${urls[@]}"
