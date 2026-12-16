#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
generate_webseite.py — baut die Webseite des Divites Quartetts.

Quelle der Termine ist eine Markdown-Tabelle im Obsidian-Vault. Der Vault ist
lokal und hat kein Remote; ein Terminwechsel landet deshalb nicht von selbst
online, sondern erst beim naechsten Lauf dieses Skripts.

    python3 generate_webseite.py
    python3 generate_webseite.py --termine PFAD
    python3 generate_webseite.py --ausgabe PFAD

Laeuft mit Python 3.9. Einzige Abhaengigkeit ist Pillow, und auch die nur,
wenn Bilder vorhanden sind.
"""

import argparse
import datetime
import html
import io
import os
import shutil
import re
import sys

# ---------------------------------------------------------------------------
# Schalter
# ---------------------------------------------------------------------------

# Solange False: jede Seite bekommt noindex, robots.txt bekommt Disallow.
# Die Seite ist dann ueber die Domain erreichbar, aber fuer Suchmaschinen
# unsichtbar. Am 08.10.2026 auf Victors Wort umgelegt.
VEROEFFENTLICHEN = True

DOMAIN = "https://divites-quartett.com"
ENSEMBLE = "Divites Quartett"

# Vorschaubild fuer geteilte Links (Open Graph). Ohne das erscheint jeder
# Link, den jemand per WhatsApp oder Mail weitergibt, als grauer Kasten
# ohne Bild und ohne Titel -- und die Seite verbreitet sich nun einmal
# durch Weitergeben, nicht durch Ranking.
#
# Quelle ist ein Querformat: 1.91:1 laesst sich daraus beschneiden, ohne
# dass Koepfe fehlen. Aus dem hochformatigen Auftaktfoto wuerde derselbe
# Schnitt einen Streifen machen.
OG_QUELLE = "quartett_kurhaus_profil.jpg"
OG_DATEI = "vorschau.jpg"
OG_BREITE, OG_HOEHE = 1200, 630
# Wo der Schnitt sitzt, senkrecht: 0.5 waere die Bildmitte. Etwas tiefer,
# weil die vier auf dem Foto in der unteren Haelfte stehen.
OG_SCHNITT = 0.58
OG_ALT = ("Das Divites Quartett mit Violine, Bratsche und Violoncello auf der "
          "Bühne des Friedrich-von-Thiersch-Saals im Kurhaus Wiesbaden")

HIER = os.path.dirname(os.path.abspath(__file__))
VAULT = os.path.expanduser("~/Desktop/Second_Brain/Musik_Brain")
TERMINE_STANDARD = os.path.join(VAULT, "03_projekte/divites/termine.md")
BILDER_QUELLE = os.path.join(VAULT, "03_projekte/divites/bilder")

# Die Beschreibung landet im Google-Snippet und in der Social-Vorschau.
# Sie wird also gelesen, und zwar bevor jemand die Seite gesehen hat.
# Deshalb hier echte Umlaute: "2020 gegruendet" im Suchergebnis sieht aus
# wie ein Tippfehler, den niemand korrigiert hat.
#
# Der Suchtitel ist nicht der Seitentitel. Wer "Divites Quartett" sucht,
# kennt den Namen schon; gefunden werden muss das Ensemble von Leuten,
# die "Streichquartett Frankfurt" eingeben. Steht der Zusatz leer, wird
# der Seitentitel genommen.
SEITEN = [
    # (Dateiname, Navigationstitel, Seitentitel, Beschreibung, Suchtitel)
    ("start",       "Start",      ENSEMBLE,
     "Streichquartett aus Frankfurt, 2020 gegründet. Klassik, Filmmusik und "
     "Rock in eigenen Arrangements, ohne Verstärker.",
     "%s – Streichquartett Frankfurt" % ENSEMBLE),
    ("termine",     "Termine",    "Termine",
     "Kommende Candlelight-Konzerte des Divites Quartetts in "
     "Frankfurt, Wiesbaden und weiteren Städten. Mit Datum, Programm und "
     "Ticketlink, nach Ort filterbar.",
     "Konzerttermine"),
    ("ensemble",    "Ensemble",   "Das Ensemble",
     "Die Musikerinnen und Musiker des Divites Quartetts aus Frankfurt: "
     "Violine, Viola und Violoncello, mit Porträts und Biografien.",
     "Das Ensemble"),
    ("musik",       "Musik",      "Musik",
     "Videomitschnitte des Divites Quartetts: Vivaldi, Queen, AC/DC und "
     "Coldplay in eigenen Arrangements für Streichquartett.",
     "Videos und Repertoire"),
    ("album",       "Album",      "Best of",
     "Best of, das erste Album des Divites Quartetts: 17 Arrangements aus "
     "dem Konzertprogramm, von Coldplay bis Metallica. Als USB-Karte und "
     "digital.",
     "Album Best of"),
    ("kontakt",     "Kontakt",    "Kontakt",
     "Ein Streichquartett für Konzerte und Veranstaltungen buchen. "
     "Anfragen an das Divites Quartett.",
     "Streichquartett buchen"),
    ("impressum",   "Impressum",  "Impressum",
     "Impressum und Anbieterkennzeichnung.", ""),
    ("datenschutz", "Datenschutz","Datenschutz",
     "Datenschutzerklärung.", ""),
]

# Das Album, an einer Stelle. Titelliste und strukturierte Daten werden
# beide hieraus gebaut; zwei Abschriften derselben Liste laufen sonst
# auseinander wie die Besetzung im JSON-LD bis zum 29.09.2026.
#
# Titel ohne Interpreten, auf Victors Wunsch (11.11.2026), wie auf Martas
# Seite. Der Albumtitel lautet "Divites Quartett - Best of"; der Zusatz
# "(Acoustic)" von Martas Seite entfaellt.
#
# Bandcamp und Streaming bleiben leer, bis die Adressen feststehen. Solange
# erscheint dafuer nichts auf der Seite.
ALBUM = {
    "titel": "Best of",
    "erschienen": "2026-11-26",      # Bandcamp, digital (Marta, 21.11.2026)
    "usb_ab": "2026-12-11",          # USB-Karte wird ausgeliefert
    "streaming_ab": "2027-01-30",
    "bestellen": "https://marta.danilkovich.com/cd",
    "bandcamp": "https://martadanilkovich.bandcamp.com/album/best-of",
    "streaming": [],                 # [("Spotify", "https://..."), ...] ab Januar
    "cover": "bilder/album_best_of_cover.jpg",
    "titelliste": [
        ("Sky Full of Stars", "3:34"),
        ("Dancing on My Own", "2:54"),
        ("Mamma Mia", "3:34"),
        ("Discombobulate", "2:21"),
        ("Time", "4:59"),
        ("He’s a Pirate", "2:47"),
        ("Livin’ on a Prayer", "4:12"),
        ("In the Air Tonight", "4:52"),
        ("Something Just Like This", "4:27"),
        ("Fix You", "5:03"),
        ("Bad Guy", "3:17"),
        ("Shivers", "3:33"),
        ("Bad Habits", "3:44"),
        ("Skyfall", "4:42"),
        ("Bohemian Rhapsody", "6:03"),
        ("Nothing Else Matters", "5:57"),
        ("Smoke on the Water", "3:34"),
    ],
}

# Englische Fassung (seit 11.11.2026). Je deutscher Seite der englische
# Ausgabename und die Texte fuer Menue, Titel und Suchergebnis. Die Quelle
# liegt unter src/seiten/en/ mit dem deutschen Dateinamen; ausgegeben wird
# nach build/en/ unter dem englischen. Englische Namen, weil die Adresse im
# Suchergebnis und in jedem geteilten Link steht -- /en/musik.html saehe nach
# halber Uebersetzung aus.
SEITEN_EN = {
    # Quellname: (Ausgabename, Menuetitel, Seitentitel, Beschreibung, Suchtitel)
    "start":       ("index",        "Home",         ENSEMBLE,
                    "String quartet from Frankfurt, founded in 2020. Classical, "
                    "film music and rock in our own arrangements, without amplification.",
                    "%s – String Quartet Frankfurt" % ENSEMBLE),
    "termine":     ("concerts",     "Concerts",     "Concerts",
                    "Upcoming Candlelight concerts by the Divites Quartett in "
                    "Frankfurt, Wiesbaden and other cities, with date, programme "
                    "and ticket link.",
                    "Concert dates"),
    "ensemble":    ("ensemble",     "Ensemble",     "The Ensemble",
                    "The musicians of the Divites Quartett from Frankfurt: violin, "
                    "viola and cello, with portraits and short biographies.",
                    "The Ensemble"),
    "musik":       ("music",        "Music",        "Music",
                    "Videos of the Divites Quartett: Vivaldi, Queen, AC/DC and "
                    "Coldplay arranged for string quartet.",
                    "Videos and repertoire"),
    "album":       ("album",        "Album",        "Best of",
                    "Best of, the first album by the Divites Quartett: 17 "
                    "arrangements from the concert programme, from Coldplay to "
                    "Metallica. On USB card and digital.",
                    "Album Best of"),
    "kontakt":     ("contact",      "Contact",      "Contact",
                    "Book a string quartet for concerts and events. Enquiries to "
                    "the Divites Quartett.",
                    "Book a string quartet"),
    "impressum":   ("legal-notice", "Legal notice", "Legal notice",
                    "Legal notice and provider identification.", ""),
    "datenschutz": ("privacy",      "Privacy",      "Privacy policy",
                    "Privacy policy.", ""),
}
SPRACHEN = ("de", "en")

# Feste Texte der Vorlage und des Umschalters, je Sprache.
TEXTE = {
    "de": {
        "sprung": "Zum Inhalt springen",
        "bio": "Biografie Marta Danilkovich",
        "bio_url": "https://drive.google.com/file/d/1jjNA6OIDN4h7lkSAZuf8Jxp_3PZL6wZJ/view",
        "nav_label": "Hauptnavigation",
        "umschalter": ("EN", "en", "EN – English version"),
        "locale": "de_DE",
        "og_alt": OG_ALT,
        "stadt": "Stadt:",
        "alle": "Alle",
        "abgesagt": "Abgesagt",
        "vergangen": "Vergangene Konzerte",
        "keine": "Zurzeit sind keine Termine angekündigt.",
        "ohne_ort": "Ohne Ortsangabe",
        "titel": "Titel",
    },
    "en": {
        "sprung": "Skip to content",
        # Englische Fassung seit dem 11.11.2026, von Victor nachgereicht.
        "bio": "Biography Marta Danilkovich",
        "bio_url": "https://drive.google.com/file/d/1i0Qz3I9QSaUmDa2ySsgHBnZid240e8fk/view",
        "nav_label": "Main navigation",
        "umschalter": ("DE", "de", "DE – Deutsche Fassung"),
        "locale": "en_GB",
        "og_alt": ("The Divites Quartett with violin, viola and cello on the "
                   "stage of the Friedrich-von-Thiersch-Saal at the Kurhaus Wiesbaden"),
        "stadt": "City:",
        "alle": "All",
        "abgesagt": "Cancelled",
        "vergangen": "Past concerts",
        "keine": "No concerts announced at the moment.",
        "ohne_ort": "No location given",
        "titel": "tracks",
    },
}


def seiten_daten(sprache):
    """Liste (Quellname, Ausgabename, Menuetitel, Seitentitel, Beschreibung, Suchtitel)."""
    aus = []
    for name, nav, titel, beschr, such in SEITEN:
        if sprache == "de":
            aus.append((name, "index" if name == "start" else name, nav, titel, beschr, such))
        else:
            if name not in SEITEN_EN:
                raise Abbruch("Keine englische Zuordnung fuer Seite %r in SEITEN_EN." % name)
            e = SEITEN_EN[name]
            aus.append((name,) + e)
    return aus


def ausgabename(name, sprache):
    if sprache == "de":
        return "index" if name == "start" else name
    return SEITEN_EN[name][0]


def seiten_url(name, sprache):
    """Absolute Adresse; Startseiten ohne index.html."""
    a = ausgabename(name, sprache)
    pfad = "" if a == "index" else "%s.html" % a
    return "%s/%s%s" % (DOMAIN, "en/" if sprache == "en" else "", pfad)


def verweis(name, von, nach):
    """Relativer Verweis von einer Seite der Sprache `von` auf `name` in `nach`."""
    datei = "%s.html" % ausgabename(name, nach)
    if von == nach:
        return datei
    return ("en/" + datei) if nach == "en" else ("../" + datei)


def pfade_unterordner(seite):
    """
    Setzt relative Verweise einer Seite unter /en/ eine Ebene hoeher.

    Ein <base href> ginge einfacher, ist aber durch die CSP gesperrt
    (base-uri 'none'), und das mit Absicht. Also wird umgeschrieben: alles
    Relative bekommt ../ vorangestellt -- Bilder, Stylesheet, Icons, Skripte,
    die Videovorschauen im style-Attribut. Ausgenommen sind absolute Adressen,
    Sprungmarken, was schon mit ../ beginnt, und die englischen Seiten selbst,
    die neben dieser Seite liegen.
    """
    eigene = {"%s.html" % e[0] for e in SEITEN_EN.values()}

    def _neu(wert):
        if re.match(r"^(?:[a-z][a-z0-9+.-]*:|#|/|\.\./)", wert) or not wert:
            return wert
        datei = re.split(r"[?#]", wert, 1)[0]
        if datei in eigene:
            return wert
        return "../" + wert

    seite = re.sub(r'\b(src|href)="([^"]*)"',
                   lambda m: '%s="%s"' % (m.group(1), _neu(m.group(2))), seite)
    seite = re.sub(r"url\(([^)'\"]+)\)",
                   lambda m: "url(%s)" % _neu(m.group(1)), seite)
    return seite


MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni",
          "Juli", "August", "September", "Oktober", "November", "Dezember"]
WOCHENTAGE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag",
              "Freitag", "Samstag", "Sonntag"]
MONATE_EN = ["January", "February", "March", "April", "May", "June",
             "July", "August", "September", "October", "November", "December"]
WOCHENTAGE_EN = ["Monday", "Tuesday", "Wednesday", "Thursday",
                 "Friday", "Saturday", "Sunday"]


def monate(sprache):
    return MONATE_EN if sprache == "en" else MONATE


class Abbruch(Exception):
    """Ein Zustand, bei dem nicht halb gebaut, sondern gar nicht gebaut wird."""


# ---------------------------------------------------------------------------
# Termine
# ---------------------------------------------------------------------------

ZEILE = re.compile(
    r"^\|\s*(\d{4}-\d{2}-\d{2})\s*\|\s*(\d{2}:\d{2})\s*\|([^|]*)\|([^|]*)\|([^|]*)\|([^|]*)\|([^|]*)\|\s*$"
)
STATUS_ERLAUBT = ("geplant", "bestaetigt", "bestätigt", "abgesagt")


def termine_lesen(pfad):
    """Liest die Termintabelle. Bricht ab statt eine leere Seite zu bauen."""
    if not os.path.isfile(pfad):
        raise Abbruch("Termindatei nicht gefunden: %s" % pfad)

    roh = io.open(pfad, encoding="utf-8").read()
    if not roh.strip():
        raise Abbruch("Termindatei ist leer: %s" % pfad)

    termine = []
    # Zeilen, die wie ein Termin aussehen, aber das Muster verfehlen, sind
    # Tippfehler und keine Kommentare. Sie werden gemeldet, nicht verschluckt.
    verdaechtig = []
    for nr, zeile in enumerate(roh.splitlines(), 1):
        if not zeile.startswith("| 20"):
            continue
        treffer = ZEILE.match(zeile)
        if not treffer:
            verdaechtig.append((nr, zeile.strip()))
            continue
        datum, uhrzeit, ort, adresse, programm, ticket, status = treffer.groups()
        status = status.strip().lower()
        if status not in STATUS_ERLAUBT:
            raise Abbruch(
                "Zeile %d: unbekannter Status %r. Erlaubt: geplant, bestaetigt, abgesagt"
                % (nr, status))
        try:
            tag = datetime.date(*[int(x) for x in datum.split("-")])
        except ValueError:
            raise Abbruch("Zeile %d: %s ist kein gueltiges Datum" % (nr, datum))
        termine.append({
            "datum": tag,
            "uhrzeit": uhrzeit.strip(),
            "ort": ort.strip(),
            "adresse": adresse.strip(),
            "programm": programm.strip(),
            "ticket": ticket.strip(),
            "abgesagt": status == "abgesagt",
        })

    if verdaechtig:
        for nr, text in verdaechtig:
            sys.stderr.write("  Zeile %d sieht aus wie ein Termin, passt aber nicht "
                             "ins Format:\n    %s\n" % (nr, text))
        raise Abbruch("%d Zeile(n) im falschen Format. Nichts gebaut."
                      % len(verdaechtig))

    if not termine:
        raise Abbruch("Keine einzige gueltige Terminzeile in %s" % pfad)

    termine.sort(key=lambda t: (t["datum"], t["uhrzeit"]))
    return termine


def datum_lang(tag, sprache="de"):
    """'Mittwoch, 11. November 2026' bzw. britisch 'Wednesday, 11 November 2026'."""
    if sprache == "en":
        return "%s, %d %s %d" % (WOCHENTAGE_EN[tag.weekday()], tag.day,
                                 MONATE_EN[tag.month - 1], tag.year)
    return "%s, %d. %s %d" % (WOCHENTAGE[tag.weekday()], tag.day,
                              MONATE[tag.month - 1], tag.year)


def letzter_sonntag(jahr, monat):
    """Letzter Sonntag eines Monats — Angelpunkt der EU-Sommerzeitregel."""
    if monat == 12:
        tag = datetime.date(jahr + 1, 1, 1) - datetime.timedelta(days=1)
    else:
        tag = datetime.date(jahr, monat + 1, 1) - datetime.timedelta(days=1)
    return tag - datetime.timedelta(days=(tag.weekday() + 1) % 7)


def zeitzone(tag, uhrzeit):
    """
    Liefert '+02:00' oder '+01:00' fuer Europe/Berlin.

    Selbst gerechnet statt ueber zoneinfo, damit der Generator keine
    System-Zeitzonendaten braucht. Die Regel: Sommerzeit vom letzten
    Sonntag im Maerz, 01:00 UTC, bis zum letzten Sonntag im Oktober,
    01:00 UTC.

    Fest verdrahtetes '+02:00' waere der naheliegende Fehler: ab dem
    25.10.2026 waere dann jeder Termin eine Stunde falsch, und das
    faellt in strukturierten Daten niemandem auf.
    """
    beginn = letzter_sonntag(tag.year, 3)
    ende = letzter_sonntag(tag.year, 10)
    stunde = int(uhrzeit.split(":")[0])
    if tag < beginn or tag > ende:
        return "+01:00"
    if tag == beginn:
        return "+02:00" if stunde >= 3 else "+01:00"
    if tag == ende:
        return "+01:00" if stunde >= 3 else "+02:00"
    return "+02:00"


def stadt_aus_adresse(adresse, sprache="de"):
    """
    Zieht die Stadt aus der Adresse: alles nach der Postleitzahl.

    Gefiltert wird nach Stadt, nicht nach Spielstaette. Vier Spielstaetten
    ergaeben vier Knoepfe, die Staedte nur zwei — und die Frage des
    Besuchers lautet "spielt ihr in meiner Stadt", nicht "in welchem Haus".
    Die Spielstaette steht ohnehin in jeder Zeile.
    """
    import re as _re
    m = _re.search(r"\b\d{5}\s+(.+)$", adresse.strip())
    if not m:
        return adresse.strip() or TEXTE[sprache]["ohne_ort"]
    stadt = m.group(1).strip()
    # "Frankfurt am Main" bleibt so — Abkuerzen waere eine Behauptung
    # ueber den Sprachgebrauch, die niemand verlangt hat.
    return stadt


def adresse_zerlegen(adresse):
    """
    Trennt "Kurhausplatz 1, 65189 Wiesbaden" in Strasse, Postleitzahl und Ort.

    Bis zum 29.09.2026 stand die vollstaendige Adresse als ein einziges
    streetAddress im Markup. Google liest sie dann als Strassenangabe und hat
    zu Ort und Postleitzahl nichts -- genau die beiden Felder, auf die eine
    Suche nach "Streichquartett Wiesbaden" trifft.

    Passt das Muster nicht, bleibt alles im streetAddress. Lieber eine
    unaufgeteilte Adresse als eine falsch aufgeteilte.
    """
    import re as _re
    m = _re.match(r"^(.*?),\s*(\d{5})\s+(.+)$", adresse.strip())
    if not m:
        return {"streetAddress": adresse.strip()}
    return {"streetAddress": m.group(1).strip(),
            "postalCode": m.group(2),
            "addressLocality": m.group(3).strip(),
            "addressCountry": "DE"}


def termin_html(t, folge=False, sprache="de"):
    """Eine Terminzeile. folge=True bei mehreren Konzerten am selben Tag."""
    klassen = "termin"
    if t["abgesagt"]:
        klassen += " termin--abgesagt"
    if folge:
        klassen += " termin--folge"
    a = []
    # data-datum traegt Datum und Anfangszeit in den Browser. Dort
    # entscheidet termine.js, was kommend und was vergangen ist -- sonst
    # friert die Trennung auf dem Stand des letzten Exports ein.
    #
    # Mit Uhrzeit, nicht nur mit Datum: Drei Konzerte an einem Abend sind
    # um 22 Uhr alle drei vorbei, standen mit reiner Tagesgenauigkeit aber
    # bis Mitternacht unter "die naechsten Konzerte".
    a.append('  <li class="%s" data-ort="%s" data-datum="%sT%s">'
             % (klassen, html.escape(stadt_aus_adresse(t["adresse"], sprache), True),
                t["datum"].isoformat(), t["uhrzeit"]))
    a.append('    <div class="termin__marke">')
    a.append('      <span class="termin__tag">%02d</span>' % t["datum"].day)
    a.append('      <span class="termin__monat">%s</span>' % monate(sprache)[t["datum"].month - 1][:3])
    a.append('      <span class="termin__jahr">%d</span>' % t["datum"].year)
    a.append('    </div>')
    a.append('    <div class="termin__inhalt">')
    a.append('      <h3 class="termin__programm">%s</h3>' % html.escape(t["programm"]))
    # Britisch ohne "Uhr": 24-Stunden-Zeit ist dort ueblich und eindeutig.
    a.append('      <p class="termin__wann"><time datetime="%sT%s">%s, %s%s</time></p>'
             % (t["datum"].isoformat(), t["uhrzeit"], datum_lang(t["datum"], sprache),
                t["uhrzeit"], "" if sprache == "en" else " Uhr"))
    if t["ticket"]:
        ort = ('<a class="termin__ort" href="%s" rel="noopener">%s</a>'
               % (html.escape(t["ticket"], True), html.escape(t["ort"])))
    else:
        ort = '<span class="termin__ort">%s</span>' % html.escape(t["ort"])
    a.append('      <p class="termin__wo">%s<span class="termin__adresse">%s</span></p>'
             % (ort, html.escape(t["adresse"])))
    if t["abgesagt"]:
        a.append('      <p class="termin__hinweis">%s</p>' % TEXTE[sprache]["abgesagt"])
    a.append('    </div>')
    a.append('  </li>')
    return "\n".join(a)


def programme_html(termine):
    """
    Die Programmliste der Musikseite, gebaut aus denselben Terminen wie die
    Terminliste. Sie von Hand zu pflegen hiesse, sie zweimal zu pflegen -- und
    nach dem zweiten vergessenen Nachtrag stuende dort ein Repertoire, das es
    nicht mehr gibt. Sortiert nach Haeufigkeit: was oft gespielt wird, steht
    oben, weil es das Programm ist, nach dem gefragt wird.
    """
    zaehler = {}
    for t in termine:
        name = (t.get("programm") or "").strip()
        if name:
            zaehler[name] = zaehler.get(name, 0) + 1
    if not zaehler:
        return ""
    sortiert = sorted(zaehler.items(), key=lambda kv: (-kv[1], kv[0]))
    zeilen = ['<ul class="programme">']
    for name, _ in sortiert:
        zeilen.append("<li>%s</li>" % html.escape(name))
    zeilen.append("</ul>")
    return "\n".join(zeilen)


def album_sekunden(dauer):
    """'3:34' -> 214. Bricht bei allem anderen ab."""
    m = re.match(r"^(\d+):(\d{2})$", dauer)
    if not m or int(m.group(2)) > 59:
        raise Abbruch("Albumtitel: unlesbare Dauer %r" % dauer)
    return int(m.group(1)) * 60 + int(m.group(2))


def bandcamp_html(sprache="de"):
    """
    Zweiter Kaufknopf: digital bei Bandcamp. Nur ein Link, kein Player --
    ein eingebetteter Player laedt von fremden Servern und machte das
    Cookie-Banner faellig. Bis zum Erscheinungstag steht das Datum darunter;
    das Zeitfenster nimmt es danach von selbst weg. Ohne Link: nichts.
    """
    if not ALBUM["bandcamp"]:
        return ""
    tag = datetime.date(*[int(x) for x in ALBUM["erschienen"].split("-")])
    if sprache == "en":
        knopf, hinweis = "Digital on Bandcamp", "Out on %d %s %d" % (tag.day, MONATE_EN[tag.month - 1], tag.year)
    else:
        knopf, hinweis = "Digital bei Bandcamp", "Erscheint am %d. %s %d" % (tag.day, MONATE[tag.month - 1], tag.year)
    return ('<p class="album__kauf"><a class="album__knopf" href="%s" rel="noopener">%s</a>'
            '<span class="album__hinweis" data-bis="%s">%s</span></p>'
            % (html.escape(ALBUM["bandcamp"], True), knopf, ALBUM["erschienen"], hinweis))


def titelliste_html(sprache="de"):
    """
    Die Titelliste der Albumseite. Die Summe wird aus den Dauern gerechnet,
    nicht abgeschrieben: Kommt ein Titel dazu oder faellt einer weg, stimmt
    sie trotzdem.
    """
    zeilen = ['<ol class="titelliste">']
    summe = 0
    for titel, dauer in ALBUM["titelliste"]:
        if not titel.strip() or "<" in titel:
            raise Abbruch("Albumtitel: leerer oder ungueltiger Titel %r" % titel)
        summe += album_sekunden(dauer)
        zeilen.append('<li><span class="titelliste__titel">%s</span> '
                      '<span class="titelliste__dauer">%s</span></li>'
                      % (html.escape(titel), html.escape(dauer)))
    zeilen.append("</ol>")
    # Abgeschnitten, nicht gerundet: 69:33 ist "1 h 9 min", so steht es
    # auch auf Martas Seite und auf jedem Player.
    minuten = summe // 60
    stunden, minuten = divmod(minuten, 60)
    laenge = ("%d h %d min" % (stunden, minuten)) if stunden else ("%d min" % minuten)
    zeilen.append('<p class="titelliste__summe">%d %s · %s</p>'
                  % (len(ALBUM["titelliste"]), TEXTE[sprache]["titel"], laenge))
    return "\n".join(zeilen)


ZEITFENSTER_TAG = re.compile(r'<[a-z][a-z0-9]*\s[^<>]*\bdata-(?:ab|bis)="[^"]*"[^<>]*>')


def zeitfenster(inhalt, heute):
    """
    Setzt hidden an Elemente mit data-ab oder data-bis, die am Stichtag
    nicht gelten. Im Browser rechnet zeitfenster.js dasselbe noch einmal
    mit dem echten Tag nach; das hier ist der Stand ohne JavaScript.

    data-ab:  sichtbar ab diesem Tag
    data-bis: unsichtbar ab diesem Tag
    """
    def _datum(tag, name):
        m = re.search(r'\bdata-%s="([^"]*)"' % name, tag)
        if not m:
            return None
        try:
            return datetime.date(*[int(x) for x in m.group(1).split("-")])
        except (ValueError, TypeError):
            raise Abbruch("Unlesbares Datum in data-%s: %s" % (name, tag))

    def _ersetzen(m):
        tag = m.group(0)
        ab = _datum(tag, "ab")
        bis = _datum(tag, "bis")
        zeigen = (ab is None or heute >= ab) and (bis is None or heute < bis)
        tag = re.sub(r"\s+hidden(?=[\s>])", "", tag)
        if not zeigen:
            tag = tag[:-1] + " hidden>"
        return tag

    return ZEITFENSTER_TAG.sub(_ersetzen, inhalt)


def termine_html(termine, heute, nur_naechste=None, sprache="de"):
    """Baut die Terminliste. Orte werden nur verlinkt, wenn ein Link da ist."""
    kommend = [t for t in termine if t["datum"] >= heute]
    vergangen = [t for t in termine if t["datum"] < heute]
    if nur_naechste:
        kommend, vergangen = kommend[:nur_naechste], []

    orte = []
    for t in kommend:
        st = stadt_aus_adresse(t["adresse"], sprache)
        if st not in orte:
            orte.append(st)
    orte.sort()

    teile = []

    # Filter nur anbieten, wenn es ueberhaupt etwas zu filtern gibt.
    if not nur_naechste and len(orte) > 1:
        teile.append('<div class="filter" data-filter hidden>')
        teile.append('  <span class="filter__titel" id="filter-titel">%s</span>' % TEXTE[sprache]["stadt"])
        teile.append('  <div class="filter__knoepfe" role="group" aria-labelledby="filter-titel">')
        teile.append('    <button type="button" class="filter__knopf" '
                     'data-ort="*" aria-pressed="true">%s</button>' % TEXTE[sprache]["alle"])
        for ort in orte:
            teile.append('    <button type="button" class="filter__knopf" data-ort="%s" '
                         'aria-pressed="false">%s</button>'
                         % (html.escape(ort, True), html.escape(ort)))
        teile.append('  </div>')
        teile.append('</div>')

    def liste(eintraege, titel=None, nach_monaten=False):
        """
        Baut die Terminliste. Mit nach_monaten=True wird nach Monaten
        gegliedert: vierzig gleichfoermige Zeilen sind sonst nicht zu
        ueberblicken.

        Mehrere Konzerte am selben Tag bekommen ab dem zweiten die Klasse
        termin--folge. Die Datumsmarke wird dort zurueckgenommen, damit
        derselbe Tag nicht dreimal gleich laut dasteht.
        """
        if nach_monaten:
            aus = []
            monat_jetzt = None
            offen = False
            letzter_tag = None
            for t in eintraege:
                mk = (t["datum"].year, t["datum"].month)
                if mk != monat_jetzt:
                    if offen:
                        aus.append('</ul>')
                        aus.append('</section>')
                    kennung = "m-%04d-%02d" % mk
                    aus.append('<section class="monat" data-monat aria-labelledby="%s">' % kennung)
                    aus.append('<h2 class="monat__titel" id="%s">%s <span class="monat__jahr">%d</span></h2>'
                               % (kennung, monate(sprache)[mk[1] - 1], mk[0]))
                    aus.append('<ul class="termine" data-termine>')
                    monat_jetzt, offen, letzter_tag = mk, True, None
                folge = (letzter_tag == t["datum"])
                aus.append(termin_html(t, folge, sprache))
                letzter_tag = t["datum"]
            if offen:
                aus.append('</ul>')
                aus.append('</section>')
            return "\n".join(aus)

        aus = []
        if titel:
            aus.append('<h2 class="termine__trenner">%s</h2>' % html.escape(titel))
        # Auf der Startseite steht die Zahl der gewuenschten Termine am
        # Element; welche drei es sind, entscheidet sich im Browser.
        aus.append('<ul class="termine" data-termine%s>'
                   % (' data-naechste="3"' if nur_naechste else ''))
        for t in eintraege:
            # termin_html statt einer zweiten, fast gleichen Fassung an
            # dieser Stelle. Die Dopplung hatte data-datum nicht bekommen
            # und haette die Vergangenen stumm vom Abgleich ausgenommen.
            aus.append(termin_html(t, sprache=sprache))
        aus.append('</ul>')
        return "\n".join(aus)

    if kommend:
        teile.append(liste(kommend, nach_monaten=not nur_naechste))
    else:
        teile.append('<p class="leer">%s</p>' % TEXTE[sprache]["keine"])

    # Der Bereich fuer Vergangenes wird immer angelegt, auch wenn er heute
    # leer ist: termine.js braucht ein Ziel, in das es Termine schieben
    # kann, die seit dem letzten Export verstrichen sind.
    if not nur_naechste:
        teile.append('<div data-vergangen%s>' % ('' if vergangen else ' hidden'))
        teile.append('<h2 class="termine__trenner">%s</h2>' % TEXTE[sprache]["vergangen"])
        teile.append('<ul class="termine" data-termine data-vergangen-liste>')
        for t in reversed(vergangen):
            teile.append(termin_html(t, sprache=sprache))
        teile.append('</ul>')
        teile.append('</div>')

    return "\n".join(teile), len(kommend), len(vergangen)


# ---------------------------------------------------------------------------
# Markdown, nur so viel wie gebraucht wird
# ---------------------------------------------------------------------------

def markdown_zu_html(text, quelle):
    """
    Bewusst winziger Konverter: Ueberschriften, Absaetze, Listen, Zitate,
    fett, kursiv, Links, Platzhaltermarken.

    Er bricht bei unbekannter Syntax ab, statt sie stillschweigend als Text
    auszugeben. Ein halb gerenderter Seitentext faellt online kaum auf und
    ist genau deshalb gefaehrlich.
    """
    nicht_unterstuetzt = [
        (re.compile(r"^```"), "Codebloecke"),
        (re.compile(r"^\s{0,3}\|"), "Tabellen"),
        (re.compile(r"^\s*\d+\.\s"), "nummerierte Listen"),
        # Markdown-Bildsyntax wird nicht unterstuetzt. Echtes <img> in
        # einem HTML-Block schon - deshalb nur auf "![" ausserhalb von
        # HTML-Zeilen pruefen.
        (re.compile(r"(?<!\S)!\["), "Markdown-Bildsyntax"),
    ]
    # Callout-Marken ausserhalb einer Zitatzeile wuerden woertlich im HTML
    # landen. Genau das ist beim ersten Lauf passiert.
    for nr, zeile in enumerate(text.splitlines(), 1):
        if "[!" in zeile and not zeile.lstrip().startswith("> [!"):
            raise Abbruch(
                "%s, Zeile %d: Callout-Marke ausserhalb einer Zitatzeile.\n"
                "    %s\n"
                "    Callouts muessen als '> [!MARKE] Text' geschrieben werden."
                % (quelle, nr, zeile.strip()))
    for nr, zeile in enumerate(text.splitlines(), 1):
        for muster, name in nicht_unterstuetzt:
            if muster.search(zeile):
                raise Abbruch(
                    "%s, Zeile %d: %s werden vom Konverter nicht unterstuetzt.\n"
                    "    %s\n"
                    "    Entweder die Stelle umschreiben oder den Konverter erweitern."
                    % (quelle, nr, name, zeile.strip()))

    def inline(s):
        s = html.escape(s)
        s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)",
                   lambda m: '<a href="%s">%s</a>' % (m.group(2), m.group(1)), s)
        s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
        s = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", s)
        # Platzhalter sichtbar auszeichnen, damit sie im Generat auffallen
        s = re.sub(r"\[([A-ZÄÖÜ][A-ZÄÖÜ  ]*(?:FOLGT|OFFEN)?)\]",
                   r'<mark class="platzhalter">[\1]</mark>', s)
        return s

    aus, absatz, liste_offen = [], [], False

    def absatz_schliessen():
        if absatz:
            aus.append("<p>%s</p>" % inline(" ".join(absatz)))
            del absatz[:]

    def liste_schliessen():
        nonlocal_liste[0] = False
        aus.append("</ul>")

    nonlocal_liste = [False]

    for zeile in text.splitlines():
        s = zeile.rstrip()
        if not s.strip():
            absatz_schliessen()
            if nonlocal_liste[0]:
                liste_schliessen()
            continue
        # Rohe HTML-Bloecke unveraendert durchreichen. Noetig fuer Auftakt,
        # Stimmen und Raster, die sich in Markdown nicht ausdruecken lassen.
        # Erkannt an einer Zeile, die mit '<' beginnt.
        if s.lstrip().startswith("<"):
            absatz_schliessen()
            if nonlocal_liste[0]:
                liste_schliessen()
            aus.append(s)
            continue
        if s.startswith("#"):
            absatz_schliessen()
            if nonlocal_liste[0]:
                liste_schliessen()
            stufe = len(s) - len(s.lstrip("#"))
            aus.append("<h%d>%s</h%d>" % (stufe, inline(s[stufe:].strip()), stufe))
        elif s.startswith("> "):
            absatz_schliessen()
            if nonlocal_liste[0]:
                liste_schliessen()
            rest = s[2:]
            # Obsidian-Callouts: "> [!WARNUNG] Text". Ohne Sonderbehandlung
            # landet die Marke woertlich auf der Seite — genau das ist beim
            # ersten Lauf am 27.09.2026 passiert.
            callout = re.match(r"^\[!([A-ZÄÖÜa-zäöü]+)\]\s*(.*)$", rest)
            if callout:
                aus.append('<aside class="hinweis"><strong class="hinweis__marke">%s</strong> '
                           '<span>%s</span></aside>'
                           % (inline(callout.group(1).capitalize()), inline(callout.group(2))))
            else:
                aus.append("<blockquote><p>%s</p></blockquote>" % inline(rest))
        elif s.startswith("- "):
            absatz_schliessen()
            if not nonlocal_liste[0]:
                aus.append("<ul>")
                nonlocal_liste[0] = True
            aus.append("<li>%s</li>" % inline(s[2:]))
        else:
            absatz.append(s.strip())

    absatz_schliessen()
    if nonlocal_liste[0]:
        liste_schliessen()
    return "\n".join(aus)


# ---------------------------------------------------------------------------
# Seitenbau
# ---------------------------------------------------------------------------

def json_ensemble(sprache="de"):
    """
    JSON-LD fuer das Ensemble. Nur belegte Angaben.

    Die Mitgliederliste war bis zum 29.09.2026 bei fuenf Namen stehengeblieben,
    waehrend die Ensembleseite sieben zeigte -- Karolina Rybka und Larissa
    Nagel fehlten. Zwei Quellen fuer dieselbe Besetzung sind eine zu viel;
    deshalb steht sie jetzt an einer Stelle und wird von hier ausgegeben.

    Die `sameAs` je Person nur dort, wo eine eigene Seite belegt ist. Eine
    geratene URL waere schlimmer als keine: Sie verknuepft die Person mit einer
    fremden Entitaet, und das laesst sich nachtraeglich schwer aufloesen.
    """
    besetzung = [
        ("Marta Danilkovich", "https://marta.danilkovich.com/"),
        ("Namhyun Kim", None),
        ("Anna Rothe", None),
        ("Irina Borissova", None),
        ("Eunseon Oh", None),
        ("Karolina Rybka", None),
        ("Victor aus Butzbach", None),
        ("Attila Hündöl", None),
        ("Larissa Nagel", "https://larissanagel.com/"),
    ]
    zeilen = []
    for name, seite in besetzung:
        if seite:
            zeilen.append('    {"@type": "Person", "name": %s, "sameAs": %s}'
                          % (json_text(name), json_text(seite)))
        else:
            zeilen.append('    {"@type": "Person", "name": %s}' % json_text(name))
    mitglieder = ",\n".join(zeilen)
    return (
        '<script type="application/ld+json">\n'
        '{\n'
        '  "@context": "https://schema.org",\n'
        '  "@type": "MusicGroup",\n'
        '  "name": %s,\n'
        '  "description": %s,\n'
        '  "foundingDate": "2020",\n'
        '  "genre": ["Klassik", "Filmmusik", "Rock", "Pop"],\n'
        '  "url": %s,\n'
        '  "image": %s,\n'
        '  "logo": "https://divites-quartett.com/logo-512.png",\n'
        # Ort ohne Strasse: Die volle Anschrift steht im Impressum, wo das
        # Gesetz sie verlangt. Im Markup braucht es nur die Stadt -- auf sie
        # trifft eine Suche nach "Streichquartett Frankfurt".
        '  "address": {"@type": "PostalAddress", '
        '"addressLocality": "Frankfurt am Main", "addressCountry": "DE"},\n'
        '  "areaServed": {"@type": "Country", "name": "Deutschland"},\n'
        '  "sameAs": [\n'
        '    "https://www.instagram.com/divites.quartett/",\n'
        '    "https://www.facebook.com/966775389852634/",\n'
        # Martas Ensembleseite ist die aeltere Quelle zum Quartett und steht
        # bei der Suche nach "Divites Quartett" vor dieser Seite. sameAs sagt
        # Google, dass beide dieselbe Gruppe meinen (25.10.2026).
        '    "https://marta.danilkovich.com/divites-quartett"\n'
        '  ],\n'
        '  "member": [\n%s\n  ]\n'
        '}\n'
        '</script>' % (
            json_text(ENSEMBLE),
            json_text("String quartet from Frankfurt am Main, founded in 2020 by "
                      "Marta Danilkovich. Classical, film music, rock and pop in "
                      "original arrangements, played without amplification."
                      if sprache == "en" else
                      "Streichquartett aus Frankfurt am Main, gegründet 2020 von "
                      "Marta Danilkovich. Klassik, Filmmusik, Rock und Pop in "
                      "eigenen Arrangements, gespielt ohne Verstärker."),
            json_text(DOMAIN + ("/en/" if sprache == "en" else "")),
            json_text("%s/bilder/%s" % (DOMAIN, OG_DATEI)),
            mitglieder))


def json_album(sprache="de"):
    """
    JSON-LD fuer das Album, aus ALBUM gebaut.

    Bewusst ohne "offers": Verkauft wird bei Marta, ein Preis steht nicht auf
    der Seite, und eine Verfuegbarkeit (PreOrder/InStock) wuerde beim Export
    einfrieren -- ab dem 11.12. stuende dann eine falsche Angabe im Markup,
    die niemand sieht.
    """
    spuren = []
    for nr, (titel, dauer) in enumerate(ALBUM["titelliste"], 1):
        sek = album_sekunden(dauer)
        spuren.append(
            '      {"@type": "ListItem", "position": %d, "item": '
            '{"@type": "MusicRecording", "name": %s, "duration": "PT%dM%dS"}}'
            % (nr, json_text(titel), sek // 60, sek % 60))
    return (
        '<script type="application/ld+json">\n'
        '{\n'
        '  "@context": "https://schema.org",\n'
        '  "@type": "MusicAlbum",\n'
        '  "name": %s,\n'
        '  "byArtist": {"@type": "MusicGroup", "name": %s, "url": %s},\n'
        '  "datePublished": %s,\n'
        '  "image": %s,\n'
        '  "url": %s,\n'
        '  "numTracks": %d,\n'
        '  "track": {\n'
        '    "@type": "ItemList",\n'
        '    "numberOfItems": %d,\n'
        '    "itemListElement": [\n%s\n    ]\n'
        '  }\n'
        '}\n'
        '</script>' % (
            json_text(ALBUM["titel"]),
            json_text(ENSEMBLE), json_text(DOMAIN + "/"),
            json_text(ALBUM["erschienen"]),
            json_text("%s/%s" % (DOMAIN, ALBUM["cover"])),
            json_text(seiten_url("album", sprache)),
            len(ALBUM["titelliste"]), len(ALBUM["titelliste"]),
            ",\n".join(spuren)))


def json_text(s):
    """Minimaler JSON-String-Encoder, damit kein Modul noetig ist."""
    aus = s.replace("\\", "\\\\").replace('"', '\\"')
    aus = aus.replace("\n", "\\n").replace("\r", "").replace("\t", "\\t")
    return '"%s"' % aus


# Dauer eines Candlelight-Konzerts laut Fever-Konzertseiten.
CANDLELIGHT_MINUTEN = 60


def json_termine(termine, heute):
    """
    Ein Event je Termin, aus derselben Quelle wie die sichtbare Liste.
    Doppelte Pflege waere der sichere Weg zu Widerspruechen zwischen dem,
    was Besucher sehen, und dem, was Google liest.
    """
    kommend = [t for t in termine if t["datum"] >= heute]
    if not kommend:
        return ""
    bloecke = []
    for t in kommend:
        felder = [
            '    "@context": "https://schema.org"',
            # MusicEvent statt Event: Nur der spezielle Typ kommt in Googles
            # Veranstaltungssuche. Der generische wird gelesen und ignoriert.
            '    "@type": "MusicEvent"',
            '    "name": %s' % json_text("%s – %s" % (ENSEMBLE, t["programm"])),
            '    "startDate": "%sT%s:00%s"' % (t["datum"].isoformat(), t["uhrzeit"],
                                               zeitzone(t["datum"], t["uhrzeit"])),
            '    "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode"',
            '    "eventStatus": "https://schema.org/%s"'
            % ("EventCancelled" if t["abgesagt"] else "EventScheduled"),
            '    "performer": {"@type": "MusicGroup", "name": %s, "url": %s}'
            % (json_text(ENSEMBLE), json_text(DOMAIN)),
            '    "image": %s' % json_text("%s/bilder/%s" % (DOMAIN, OG_DATEI)),
            '    "description": %s'
            % json_text("%s spielt %s. Streichquartett in eigenen Arrangements."
                        % (ENSEMBLE, t["programm"])),
            '    "location": {"@type": "Place", "name": %s, "address": '
            '{"@type": "PostalAddress", %s}}'
            % (json_text(t["ort"]),
               ", ".join('%s: %s' % (json_text(k), json_text(v))
                         for k, v in adresse_zerlegen(t["adresse"]).items())),
        ]
        # Veranstalter und Dauer haengen am Format. Candlelight-Konzerte
        # verkauft Fever; erkannt am Fever-Link oder -- solange der Link
        # noch fehlt -- daran, dass gar kein Ticketlink da ist. Fever nennt
        # auf seinen Konzertseiten 60 Minuten ohne Pause; das ist die
        # Grundlage fuer endDate (Google meldete das Feld am 25.10.2026 als
        # fehlend). Fremde Veranstalter wie Mühlhausen bekommen weder
        # organizer noch endDate: Beides waere geraten.
        fever = (not t["ticket"]) or ("feverup.com" in t["ticket"])
        if fever:
            felder.append('    "organizer": {"@type": "Organization", "name": "Fever", '
                          '"url": "https://feverup.com"}')
            h, m = (int(x) for x in t["uhrzeit"].split(":"))
            ende = datetime.datetime.combine(t["datum"], datetime.time(h, m)) \
                + datetime.timedelta(minutes=CANDLELIGHT_MINUTEN)
            felder.append('    "endDate": "%sT%s:00%s"'
                          % (ende.date().isoformat(), ende.strftime("%H:%M"),
                             zeitzone(ende.date(), ende.strftime("%H:%M"))))
        if t["ticket"]:
            # Bei einem abgesagten Konzert waere "InStock" eine falsche
            # Auskunft an Google -- und Google zeigt sie dem Publikum an.
            verf = "SoldOut" if t["abgesagt"] else "InStock"
            felder.append('    "offers": {"@type": "Offer", "url": %s, '
                          '"availability": "https://schema.org/%s"}'
                          % (json_text(t["ticket"]), verf))
        bloecke.append('<script type="application/ld+json">\n{\n%s\n}\n</script>'
                       % ",\n".join(felder))
    return "\n".join(bloecke)


def sitemap(heute):
    zeilen = ['<?xml version="1.0" encoding="UTF-8"?>',
              '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for sprache in SPRACHEN:
        # Ohne lastmod (16.12.2026). Bis dahin trug jede Seite das Datum
        # des letzten Exports, auch wenn sich an ihr nichts geaendert hatte.
        # Google wertet lastmod nur, wenn es stimmt, und ignoriert es sonst
        # fuer die ganze Sitemap. Kein Datum ist ehrlicher als ein falsches.
        for name, _, _, _, _ in SEITEN:
            zeilen.append("  <url><loc>%s</loc></url>" % seiten_url(name, sprache))
    zeilen.append("</urlset>")
    return "\n".join(zeilen) + "\n"


# Crawler, die ausschliesslich Trainingsmaterial sammeln. Sie bringen keine
# Sichtbarkeit -- kein Nutzer sieht je eine Antwort, in der diese Seite wegen
# ihnen auftaucht. Gesperrt werden sie wegen der Fotos: Nach dem Urteil des
# OLG Hamburg vom 10.12.2025 ist ein Nutzungsvorbehalt in natuerlicher Sprache
# nicht "maschinenlesbar" im Sinne des § 44b Abs. 3 UrhG. Ein Satz im
# Impressum genuegt also nicht; die robots.txt ist der einzige derzeit
# belastbare Ort dafuer.
NUR_TRAINING = [
    "GPTBot",            # OpenAI, Modelltraining
    "ClaudeBot",         # Anthropic, Modelltraining
    "anthropic-ai",      # aeltere Anthropic-Kennung
    "Applebot-Extended",  # Apple Intelligence, reines Trainings-Opt-out
    "CCBot",             # Common Crawl, speist zahlreiche Trainingskorpora
    "Bytespider",        # ByteDance
    "Meta-ExternalAgent",
    "FacebookBot",
    "cohere-ai",
    "Diffbot",
    "ImagesiftBot",
    "omgilibot",
    "PanguBot",
    "Timpibot",
]

# Diese holen Seiten, um sie in Antworten zu zeigen und zu verlinken. Sie sind
# der Grund, ueberhaupt auffindbar sein zu wollen, und bleiben deshalb offen.
# Sie stehen hier nur als Kommentar -- "User-agent: *" erlaubt sie bereits,
# und eine ueberfluessige Allow-Zeile ist eine Zeile, die irgendwann veraltet:
#   Googlebot, bingbot, Applebot, DuckDuckBot   (klassische Suche)
#   OAI-SearchBot, ChatGPT-User                 (OpenAI, Suche und Nutzeraufruf)
#   PerplexityBot, Perplexity-User              (Perplexity)
#   Claude-SearchBot, Claude-User               (Anthropic)
#
# Google-Extended steht bewusst NICHT in NUR_TRAINING. Es steuert laut Googles
# Dokumentation das Training von Gemini *und* das Grounding -- wer es sperrt,
# verschwindet aus Gemini-Antworten. Auf Google Search hat es keine Wirkung:
# "Google-Extended does not impact a site's inclusion in Google Search nor is
# it used as a ranking signal in Google Search." Hier gewinnt die Sichtbarkeit.
# Soll das umgekehrt entschieden werden, gehoert der Name in die Liste oben.


def robots():
    if VEROEFFENTLICHEN:
        zeilen = ["# Suchmaschinen und Antwortdienste sind willkommen.",
                  "User-agent: *", "Allow: /", ""]
        zeilen.append("# Reine Trainings-Crawler: siehe NUR_TRAINING in "
                      "generate_webseite.py")
        for bot in NUR_TRAINING:
            zeilen += ["User-agent: %s" % bot, "Disallow: /", ""]
        zeilen.append("Sitemap: %s/sitemap.xml" % DOMAIN)
        return "\n".join(zeilen) + "\n"
    # Disallow UND noindex im Kopf jeder Seite. Disallow allein verhindert nur
    # das Crawlen; die URL kann trotzdem im Index auftauchen.
    return ("# Die Seite ist im Aufbau und soll nicht in Suchmaschinen erscheinen.\n"
            "# Zusaetzlich traegt jede Seite ein noindex im Kopf.\n"
            "User-agent: *\nDisallow: /\n")


def fingerabdruck(pfad):
    """
    Kurzer Hash des Dateiinhalts, wird als ?v=... an Verweise gehaengt.

    Ohne das haelt der Browser eine geaenderte Datei unter gleichem Namen
    fuer dieselbe und zeigt weiter die alte. Genau das ist am 27.09.2026
    passiert: das Portraetfoto wurde dreimal ersetzt, im Browser blieb die
    erste Fassung stehen, und es sah nach einem Fehler in der Seite aus.
    """
    import hashlib
    if not os.path.isfile(pfad):
        return ""
    with open(pfad, "rb") as f:
        return hashlib.sha1(f.read()).hexdigest()[:8]


def navigation(aktuell, sprache="de"):
    teile = ['<nav class="nav" aria-label="%s"><ul>' % TEXTE[sprache]["nav_label"]]
    for name, _, titel, _, _, _ in seiten_daten(sprache):
        if name in ("impressum", "datenschutz"):
            continue
        ziel = verweis(name, sprache, sprache)
        if name == aktuell:
            teile.append('<li><a href="%s" aria-current="page">%s</a></li>' % (ziel, titel))
        else:
            teile.append('<li><a href="%s">%s</a></li>' % (ziel, titel))
    teile.append("</ul></nav>")
    return "\n".join(teile)


def sicherheits_kopf():
    """
    Die zwei Sicherheitsregeln, die sich ohne Server setzen lassen.

    GitHub Pages liefert keine eigenen Kopfzeilen aus. Damit fallen
    Strict-Transport-Security und X-Frame-Options weg: die gibt es nur als
    echten HTTP-Header, nicht als Meta-Element. Was bleibt, ist die CSP und
    die Referrer-Regel -- beide wirken als Meta genauso, mit Ausnahme
    einzelner Direktiven (siehe frame-ancestors unten).

    script-src 'self' ist scharf: Die Seite laedt nur eigene Dateien, und
    Blockbausteine vom Typ application/ld+json zaehlen nicht als Skript.
    style-src braucht 'unsafe-inline', weil die Videovorschauen ihr Bild
    ueber ein style-Attribut setzen. frame-src laesst YouTube zu, aber erst
    nach dem Klick entsteht dort ueberhaupt ein Rahmen.
    """
    regeln = [
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data:",
        "font-src 'self'",
        "frame-src https://www.youtube.com",
        # Seit dem 29.09.2026 hat die Seite kein Formular mehr. 'none' statt
        # 'self' heisst: Auch ein eingeschleustes Formular findet kein Ziel.
        "form-action 'none'",
        "base-uri 'none'",
        "object-src 'none'",
        # frame-ancestors steht bewusst NICHT hier: Der Browser ignoriert die
        # Direktive in einem Meta-Element und schreibt eine Warnung in die
        # Konsole. Eine Regel, die nichts tut, aber nach Schutz aussieht, ist
        # schlimmer als ihr Fehlen. Gegen Einbettung in fremde Rahmen hilft
        # nur X-Frame-Options oder frame-ancestors als echter HTTP-Header,
        # und Kopfzeilen kann GitHub Pages nicht setzen.
        "upgrade-insecure-requests",
    ]
    return ('<meta http-equiv="Content-Security-Policy" content="%s">\n'
            '<meta name="referrer" content="strict-origin-when-cross-origin">'
            % "; ".join(regeln))


def social_kopf(titel, beschreibung, url, sprache="de"):
    """
    Open Graph und Twitter Cards. Beides zusammen, weil die Dienste sich
    nicht einig sind: WhatsApp, Facebook, LinkedIn und Signal lesen og:*,
    X liest twitter:*. Wer nur eines setzt, hat in der Haelfte der Faelle
    wieder den grauen Kasten.
    """
    bild = "%s/bilder/%s" % (DOMAIN, OG_DATEI)
    m = [
        ('meta', 'property', 'og:type', 'website'),
        ('meta', 'property', 'og:site_name', ENSEMBLE),
        ('meta', 'property', 'og:locale', TEXTE[sprache]["locale"]),
        ('meta', 'property', 'og:locale:alternate',
         TEXTE["en" if sprache == "de" else "de"]["locale"]),
        ('meta', 'property', 'og:title', titel),
        ('meta', 'property', 'og:description', beschreibung),
        ('meta', 'property', 'og:url', url),
        ('meta', 'property', 'og:image', bild),
        ('meta', 'property', 'og:image:width', str(OG_BREITE)),
        ('meta', 'property', 'og:image:height', str(OG_HOEHE)),
        ('meta', 'property', 'og:image:alt', TEXTE[sprache]["og_alt"]),
        ('meta', 'name', 'twitter:card', 'summary_large_image'),
        ('meta', 'name', 'twitter:title', titel),
        ('meta', 'name', 'twitter:description', beschreibung),
        ('meta', 'name', 'twitter:image', bild),
        ('meta', 'name', 'twitter:image:alt', TEXTE[sprache]["og_alt"]),
    ]
    return "\n".join('<%s %s="%s" content="%s">' % (t, a, k, html.escape(v, quote=True))
                     for t, a, k, v in m)


def og_bild_bauen(bilderordner):
    """
    Schneidet das Vorschaubild auf 1.91:1, das Format, das die Dienste
    erwarten. Wird es nicht geliefert, schneiden sie selbst -- und zwar
    mittig, was bei diesem Foto die Fuesse behaelt und die Koepfe verliert.
    """
    quelle = os.path.join(bilderordner, OG_QUELLE)
    if not os.path.isfile(quelle):
        raise Abbruch("Vorschaubild fehlt: %s. Erwartet wird %s im Bilderordner."
                      % (quelle, OG_QUELLE))
    from PIL import Image, ImageFilter
    bild = Image.open(quelle)
    ziel_verh = OG_BREITE / float(OG_HOEHE)
    if bild.width / float(bild.height) > ziel_verh:
        # zu breit: seitlich beschneiden, mittig
        neu_b = int(round(bild.height * ziel_verh))
        links = (bild.width - neu_b) // 2
        bild = bild.crop((links, 0, links + neu_b, bild.height))
    else:
        # zu hoch: oben und unten beschneiden, Schnittmitte nach OG_SCHNITT
        neu_h = int(round(bild.width / ziel_verh))
        mitte = bild.height * OG_SCHNITT
        oben = int(round(mitte - neu_h / 2.0))
        oben = max(0, min(oben, bild.height - neu_h))
        bild = bild.crop((0, oben, bild.width, oben + neu_h))
    bild = bild.resize((OG_BREITE, OG_HOEHE), Image.LANCZOS)
    bild = bild.filter(ImageFilter.UnsharpMask(radius=1.2, percent=100, threshold=3))
    bild.save(os.path.join(bilderordner, OG_DATEI), quality=84, optimize=True)


def seite_bauen(vorlage, name, titel, beschreibung, inhalt, braucht_filter,
                jsonld="", suchtitel="", sprache="de"):
    kopf = ""
    if not VEROEFFENTLICHEN:
        kopf = '<meta name="robots" content="noindex, nofollow">'
    skripte = []
    # termine.js vor filter.js: Es haengt verstrichene Termine um, der
    # Ortsfilter soll schon die nachgefuehrte Liste sehen. Beide tragen
    # defer und laufen deshalb in dieser Reihenfolge.
    if name in ("termine", "start"):
        skripte.append('<script src="termine.js?v=%s" defer></script>'
                       % fingerabdruck(os.path.join(HIER, "src", "termine.js")))
    if braucht_filter:
        skripte.append('<script src="filter.js?v=%s" defer></script>'
                       % fingerabdruck(os.path.join(HIER, "src", "filter.js")))
    if name == "musik":
        skripte.append('<script src="video.js?v=%s" defer></script>'
                       % fingerabdruck(os.path.join(HIER, "src", "video.js")))
    if name == "start":
        skripte.append('<script src="stimmen.js?v=%s" defer></script>'
                       % fingerabdruck(os.path.join(HIER, "src", "stimmen.js")))
    if name == "ensemble":
        skripte.append('<script src="karte.js?v=%s" defer></script>'
                       % fingerabdruck(os.path.join(HIER, "src", "karte.js")))
    # Nach Inhalt, nicht nach Seitenname: Wo ein Datumsfenster steht, muss
    # das Skript mit, sonst friert der Stand des Exports ein.
    if "data-ab=" in inhalt or "data-bis=" in inhalt:
        skripte.append('<script src="zeitfenster.js?v=%s" defer></script>'
                       % fingerabdruck(os.path.join(HIER, "src", "zeitfenster.js")))
    skript = "\n".join(skripte)
    # Im Suchergebnis steht der Suchtitel, auf der Seite die Ueberschrift.
    # "Kontakt" sagt einem Veranstalter, der googelt, nichts; "Streichquartett
    # buchen" schon. Ist kein Suchtitel gesetzt, bleibt es beim Seitentitel.
    basis = suchtitel or titel
    voller_titel = basis if name == "start" else "%s – %s" % (basis, ENSEMBLE)
    css_v = fingerabdruck(os.path.join(HIER, "src", "stil.css"))
    url = seiten_url(name, sprache)
    social = social_kopf(voller_titel, beschreibung, url, sprache)
    sicherheit = sicherheits_kopf()
    # Beide Fassungen verweisen aufeinander; x-default ist die deutsche.
    alternate = "\n".join(
        '<link rel="alternate" hreflang="%s" href="%s">' % (h, seiten_url(name, s))
        for h, s in (("de", "de"), ("en", "en"), ("x-default", "de")))
    text, ziel_lang, label = TEXTE[sprache]["umschalter"]
    andere = "en" if sprache == "de" else "de"
    umschalter = ('<a class="sprache" href="%s" hreflang="%s" lang="%s" aria-label="%s">%s</a>'
                  % (verweis(name, sprache, andere), ziel_lang, ziel_lang,
                     html.escape(label), text))
    menue = {n: nav for n, _, nav, _, _, _ in seiten_daten(sprache)}
    fuss = "\n".join([
        '      <li><a href="%s" rel="noopener">%s</a></li>'
        % (TEXTE[sprache]["bio_url"], TEXTE[sprache]["bio"]),
        '      <li><a href="%s">%s</a></li>' % (verweis("impressum", sprache, sprache), menue["impressum"]),
        '      <li><a href="%s">%s</a></li>' % (verweis("datenschutz", sprache, sprache), menue["datenschutz"]),
    ])
    seite = vorlage \
        .replace("stil.css\"", "stil.css?v=%s\"" % css_v) \
        .replace("{{TITEL}}", html.escape(voller_titel)) \
        .replace("{{BESCHREIBUNG}}", html.escape(beschreibung)) \
        .replace("{{ROBOTS}}", kopf) \
        .replace("{{LANG}}", sprache) \
        .replace("{{SPRUNG}}", TEXTE[sprache]["sprung"]) \
        .replace("{{ALTERNATE}}", alternate) \
        .replace("{{UMSCHALTER}}", umschalter) \
        .replace("{{FUSS}}", fuss) \
        .replace("{{CANONICAL}}", url) \
        .replace("{{SOCIAL}}", social) \
        .replace("{{SICHERHEIT}}", sicherheit) \
        .replace("{{SEITE}}", "seite--%s" % name) \
        .replace("{{NAV}}", navigation(name, sprache)) \
        .replace("{{INHALT}}", inhalt) \
        .replace("{{JAHR}}", str(datetime.date.today().year)) \
        .replace("{{SKRIPT}}", skript) \
        .replace("{{JSONLD}}", jsonld)
    if sprache == "en":
        seite = pfade_unterordner(seite)
    return seite


def bilder_kopieren(quelle, ziel, maxbreite=2000):
    # 2000 statt vormals 1600: Der Bildband auf der Ensembleseite wird ueber
    # die volle Seitenspalte von 1088 px dargestellt. Auf einem Schirm mit
    # doppelter Punktdichte braucht das 2176 px; mit 1600 war das Bild dort
    # sichtbar weich. 2000 ist der Kompromiss aus Schaerfe und Ladezeit.
    if not os.path.isdir(quelle):
        return 0
    dateien = [f for f in sorted(os.listdir(quelle))
               if f.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))]
    if not dateien:
        return 0
    try:
        from PIL import Image
    except ImportError:
        raise Abbruch("Es liegen %d Bilder in %s, aber Pillow ist nicht installiert."
                      % (len(dateien), quelle))
    from PIL import ImageOps, ImageFilter
    os.makedirs(ziel, exist_ok=True)
    # Zuerst aufraeumen: Was im Quellordner nicht mehr liegt, muss auch aus
    # dem Generat verschwinden. Der Generator ergaenzte bisher nur, und
    # export.sh spiegelt build/ eins zu eins nach gh-pages -- ein geloeschtes
    # Bild waere also online liegengeblieben. Bei neun ausgetauschten
    # Videovorschauen ist das Unordnung; bei einem Bild, das aus Rechtegruenden
    # weg muss, ist es der eigentliche Schaden.
    # Das Vorschaubild wird erzeugt und liegt deshalb nicht in der Quelle.
    # Ohne diese Ausnahme wuerde es hier jedes Mal geloescht.
    bekannt = set(dateien) | {OG_DATEI}
    staemme = {os.path.splitext(d)[0] for d in dateien}
    for f in os.listdir(ziel):
        if f in bekannt or not os.path.isfile(os.path.join(ziel, f)):
            continue
        # WebP-Fassungen aus srcset_setzen() gehoeren zu ihrer Quelle.
        stamm = re.sub(r"-\d+$", "", os.path.splitext(f)[0])
        if f.endswith(".webp") and stamm in staemme:
            continue
        os.remove(os.path.join(ziel, f))
    for f in dateien:
        bild = Image.open(os.path.join(quelle, f))
        # EXIF-Drehung anwenden. Viele Kameras speichern Hochformat als
        # Querformat mit einem Drehvermerk; wer den ignoriert, legt das
        # Bild auf die Seite.
        bild = ImageOps.exif_transpose(bild)
        if bild.mode != "RGB":
            bild = bild.convert("RGB")
        if bild.width > maxbreite:
            hoehe = int(bild.height * maxbreite / float(bild.width))
            bild = bild.resize((maxbreite, hoehe), Image.LANCZOS)
        # Portraets entfaerben. Die sieben Fotos kommen aus sieben Quellen,
        # mit verschiedenen Hintergruenden und verschiedenem Licht. In Farbe
        # nebeneinander wirkt das zusammengewuerfelt; entfaerbt wird daraus
        # eine Reihe. Erkannt am Dateinamen, damit das Gruppenfoto in Farbe
        # bleibt.
        if f.startswith("portraet_"):
            bild = ImageOps.grayscale(bild).convert("RGB")
        # Unschaerfemaske zum Schluss. Jedes Verkleinern kostet Kanten, und
        # die Quellen sind Handyfotos, die schon vor dem Verkleinern weich
        # sind. Radius klein und Schwelle 3, damit das Bildrauschen in
        # Waenden und Himmel nicht mitgeschaerft wird -- ohne Schwelle sieht
        # eine glatte Flaeche danach griesig aus.
        #
        # Das Schaerfen steht hier und nicht in den Vault-Dateien: zweimal
        # geschaerft gibt Saeume an Kontrastkanten, und welche Datei schon
        # durch war, sieht man ihr nicht an.
        roh = bild
        bild = bild.filter(ImageFilter.UnsharpMask(radius=1.2, percent=100, threshold=3))
        bild.save(os.path.join(ziel, f), quality=84, optimize=True, progressive=True)
        # Kleinere Fassungen fuer srcset (16.12.2026). Das Startbild wog
        # 600 KB und wird auf dem Handy mit hoechstens 26rem gezeigt; dort
        # reicht ein Bruchteil. Welche Fassung geladen wird, entscheidet der
        # Browser anhand von sizes, siehe srcset_setzen(). Varianten, die
        # niemand braucht, kosten nur Platz im Generat.
        # Als WebP: beim Startbild, einem dunklen, koernigen Saalfoto, halb
        # so gross wie JPEG in gleicher Guete. Ungeschaerft, weil Schaerfen
        # das Korn betont und die Datei wieder aufblaest. Das src bleibt
        # JPEG; nur wer WebP kann, waehlt aus dem srcset.
        stamm = os.path.splitext(f)[0]
        if roh.width > VARIANTEN_BREITEN[0]:
            roh.save(os.path.join(ziel, "%s.webp" % stamm), quality=75, method=6)
            for b in VARIANTEN_BREITEN:
                if b >= roh.width:
                    continue
                klein = roh.resize((b, int(roh.height * b / float(roh.width))), Image.LANCZOS)
                klein.save(os.path.join(ziel, "%s-%d.webp" % (stamm, b)), quality=75, method=6)
    return len(dateien)


# Breiten der verkleinerten Fassungen. 640 fuers Handy, 960 fuer Handys
# mit hoher Punktdichte und schmale Tablets, 1280 dazwischen bis zum
# Original.
VARIANTEN_BREITEN = (640, 960, 1280)


def srcset_setzen(inhalt, ausgabe):
    """
    Ergaenzt srcset an jedem <img>, das ein sizes-Attribut traegt.

    Opt-in ueber sizes, weil nur die Seite weiss, wie breit ein Bild
    erscheint. Ohne sizes nimmt der Browser 100vw an und laedt auf dem
    Desktop wieder das groesste Bild -- dann lieber gar kein srcset.
    """
    def _img(m):
        tag = m.group(0)
        if "srcset=" in tag or "sizes=" not in tag:
            return tag
        src = re.search(r'src="(bilder/([^"?]+))(\?v=[0-9a-f]+)?"', tag)
        if not src:
            return tag
        datei = src.group(2)
        stamm = os.path.splitext(datei)[0]
        voll = os.path.join(ausgabe, "bilder", "%s.webp" % stamm)
        if not os.path.isfile(voll):
            return tag
        teile = []
        for b in VARIANTEN_BREITEN:
            pfad = os.path.join(ausgabe, "bilder", "%s-%d.webp" % (stamm, b))
            if os.path.isfile(pfad):
                teile.append("bilder/%s-%d.webp?v=%s %dw" % (stamm, b, fingerabdruck(pfad), b))
        from PIL import Image
        with Image.open(voll) as v:
            breite = v.width
        teile.append("bilder/%s.webp?v=%s %dw" % (stamm, fingerabdruck(voll), breite))
        return tag.replace(src.group(0), '%s srcset="%s"' % (src.group(0), ", ".join(teile)), 1)
    return re.sub(r"<img\b[^>]*>", _img, inhalt)


def main():
    p = argparse.ArgumentParser(description="Baut die Webseite des Divites Quartetts.")
    p.add_argument("--termine", default=TERMINE_STANDARD)
    p.add_argument("--ausgabe", default=os.path.join(HIER, "build"))
    p.add_argument("--heute", default=None, help="Stichtag ueberschreiben, Format YYYY-MM-DD")
    args = p.parse_args()

    heute = datetime.date.today()
    if args.heute:
        heute = datetime.date(*[int(x) for x in args.heute.split("-")])

    try:
        termine = termine_lesen(args.termine)
        # Abgesagte Termine erscheinen nicht auf der Seite (Victor, 01.12.2026).
        # Bis dahin standen sie durchgestrichen da. In termine.md bleiben sie
        # mit Status "abgesagt" stehen, damit die Absage nachvollziehbar ist.
        abgesagt = len([t for t in termine if t["abgesagt"]])
        termine = [t for t in termine if not t["abgesagt"]]

        vorlage_pfad = os.path.join(HIER, "src", "vorlage.html")
        if not os.path.isfile(vorlage_pfad):
            raise Abbruch("Vorlage fehlt: %s" % vorlage_pfad)
        vorlage = io.open(vorlage_pfad, encoding="utf-8").read()

        os.makedirs(args.ausgabe, exist_ok=True)

        liste_voll, anz_kommend, anz_vergangen = termine_html(termine, heute)
        listen = {"de": (liste_voll,)}
        # Alle kommenden ins HTML, nicht nur drei: Welche drei die
        # Startseite zeigt, entscheidet termine.js im Browser. Jede feste
        # Obergrenze ist eine Wette darauf, wie viele Termine zwischen zwei
        # Exporten verstreichen. Mit zwoelf getestet und prompt verloren --
        # ein Build vom 1. September hatte am 27. nur noch zwei uebrig,
        # weil zehn der zwoelf vorbei waren.
        #
        # Ohne JavaScript stehen dann alle Termine auf der Startseite. Das
        # ist lang, aber richtig; drei veraltete waeren kurz und falsch.
        liste_kurz, _, _ = termine_html(termine, heute, nur_naechste=len(termine) or 1)
        listen["de"] = (liste_voll, liste_kurz)
        listen["en"] = (termine_html(termine, heute, sprache="en")[0],
                        termine_html(termine, heute, nur_naechste=len(termine) or 1,
                                     sprache="en")[0])

        # Bilder zuerst, damit beim Seitenbau ihr Fingerabdruck vorliegt.
        bilder_ziel = os.path.join(args.ausgabe, "bilder")
        anz_bilder = bilder_kopieren(BILDER_QUELLE, bilder_ziel)
        og_bild_bauen(bilder_ziel)

        # Was am Ende im Ausgabeordner liegen darf. Alles andere fliegt raus,
        # siehe die Aufraeumschleife weiter unten.
        erwartet = {"bilder", "sitemap.xml", "robots.txt"}

        gebaut = 0
        erwartet_en = set()
        os.makedirs(os.path.join(args.ausgabe, "en"), exist_ok=True)
        erwartet.add("en")
        for sprache in SPRACHEN:
          for name, ausgabe, _, titel, beschreibung, suchtitel in seiten_daten(sprache):
            quelle = os.path.join(HIER, "src", "seiten", *(["en"] if sprache == "en" else []),
                                  "%s.md" % name)
            if not os.path.isfile(quelle):
                raise Abbruch("Seiteninhalt fehlt: %s" % quelle)
            roh = io.open(quelle, encoding="utf-8").read()
            inhalt = markdown_zu_html(roh, ("en/%s.md" if sprache == "en" else "%s.md") % name)
            # Bildverweise mit Fingerabdruck versehen, damit ein ersetztes
            # Bild im Browser auch wirklich neu geladen wird.
            def _bild_v(m):
                datei = m.group(1)
                v = fingerabdruck(os.path.join(args.ausgabe, "bilder", os.path.basename(datei)))
                return 'src="%s?v=%s"' % (datei, v) if v else m.group(0)
            inhalt = re.sub(r'src="(bilder/[^"?]+)"', _bild_v, inhalt)
            inhalt = srcset_setzen(inhalt, args.ausgabe)
            inhalt = inhalt.replace("<p>{{TERMINE}}</p>", listen[sprache][0])
            inhalt = inhalt.replace("<p>{{TERMINE_KURZ}}</p>", listen[sprache][1])
            inhalt = inhalt.replace("<p>{{PROGRAMME}}</p>", programme_html(termine))
            inhalt = inhalt.replace("<p>{{TITELLISTE}}</p>", titelliste_html(sprache))
            inhalt = inhalt.replace("<p>{{BANDCAMP}}</p>", bandcamp_html(sprache))
            inhalt = zeitfenster(inhalt, heute)
            ziel = "%s.html" % ausgabe
            if sprache == "en":
                erwartet_en.add(ziel)
                ziel = os.path.join("en", ziel)
            else:
                erwartet.add(ziel)
            if name == "start":
                jsonld = json_ensemble(sprache)
            elif name == "termine" and sprache == "de":
                # Konzerte nur auf der deutschen Termineseite (11.11.2026):
                # sonst stuende jedes Konzert zweimal in Googles
                # Veranstaltungsergebnissen.
                jsonld = json_termine(termine, heute)
            elif name == "album":
                jsonld = json_album(sprache)
            else:
                jsonld = ""
            io.open(os.path.join(args.ausgabe, ziel), "w", encoding="utf-8").write(
                seite_bauen(vorlage, name, titel, beschreibung, inhalt,
                            braucht_filter=("{{TERMINE}}" in roh), jsonld=jsonld,
                            suchtitel=suchtitel, sprache=sprache))
            gebaut += 1

        # Fehlerseite (16.12.2026). GitHub Pages liefert bei unbekannten
        # Adressen 404.html aus, sonst seine eigene Seite ohne Weg zurueck.
        # Sie erscheint unter jeder beliebigen Adresse, auch /en/a/b/c --
        # deshalb alle Verweise absolut. Kein canonical, kein hreflang,
        # kein Vorschaubild, noindex: Eine Fehlerseite gehoert in keinen
        # Index.
        fehler = ('<h1>Seite nicht gefunden</h1>\n'
                  '<p>Diese Adresse gibt es nicht oder nicht mehr. Weiter zur '
                  '<a href="index.html">Startseite</a> oder zu den '
                  '<a href="termine.html">Konzertterminen</a>.</p>\n'
                  '<p lang="en">Page not found. Go to the '
                  '<a href="en/">English home page</a> or the '
                  '<a href="en/concerts.html">concert dates</a>.</p>')
        seite = seite_bauen(vorlage, "impressum", "Seite nicht gefunden",
                            "Seite nicht gefunden.", fehler, False, sprache="de")
        seite = re.sub(r'<link rel="(?:canonical|alternate)"[^>]*>\s*', "", seite)
        seite = re.sub(r'<meta (?:property="og:|name="twitter:)[^>]*>\s*', "", seite)
        seite = seite.replace(' aria-current="page"', "")
        # Der Sprachumschalter zeigte sonst auf das englische Impressum.
        seite = seite.replace('href="../en/legal-notice.html"', 'href="en/"') \
                     .replace('href="en/legal-notice.html"', 'href="en/"')
        seite = re.sub(r'(<meta charset="[^"]*">)', r'\1\n<meta name="robots" content="noindex">', seite, count=1)
        seite = re.sub(r'(href|src)="(?!https?:|/|#|mailto:|tel:|data:)([^"]+)"', r'\1="/\2"', seite)
        io.open(os.path.join(args.ausgabe, "404.html"), "w", encoding="utf-8").write(seite)
        erwartet.add("404.html")

        # statische Dateien unveraendert uebernehmen
        statisch = os.path.join(HIER, "static")
        kopiert = 0
        if os.path.isdir(statisch):
            for f in sorted(os.listdir(statisch)):
                q = os.path.join(statisch, f)
                if os.path.isfile(q):
                    # .nojekyll verhindert, dass GitHub das fertige HTML noch
                    # durch Jekyll schickt. Ohne die Datei schlaegt der Build
                    # fehl oder verschluckt Dateien mit Unterstrich.
                    # Binaer kopieren: seit dem 08.10.2026 liegen hier auch
                    # die Icons. Die alte Textkopie haette sie zerstoert.
                    shutil.copyfile(q, os.path.join(args.ausgabe, f))
                    erwartet.add(f)
                    kopiert += 1

        for name in ("stil.css", "termine.js", "filter.js", "video.js",
                     "stimmen.js", "karte.js", "zeitfenster.js"):
            q = os.path.join(HIER, "src", name)
            if os.path.isfile(q):
                io.open(os.path.join(args.ausgabe, name), "w", encoding="utf-8").write(
                    io.open(q, encoding="utf-8").read())
                erwartet.add(name)

        # Sitemap und robots.txt entstehen auch im noindex-Zustand. Sie schaden
        # nicht, und so ist beim Umlegen des Schalters nichts nachzuziehen.
        io.open(os.path.join(args.ausgabe, "sitemap.xml"), "w",
                encoding="utf-8").write(sitemap(heute))
        io.open(os.path.join(args.ausgabe, "robots.txt"), "w",
                encoding="utf-8").write(robots())

        # Aufraeumen. Der Generator ergaenzte bisher nur, und export.sh spiegelt
        # build/ eins zu eins nach gh-pages -- eine geloeschte Seite oder ein
        # abgehaengtes Skript blieb damit online. Fuer Bilder wird das seit dem
        # 28.09.2026 abgefangen, fuer alles andere nicht: Beim Entfernen des
        # Anfrageformulars am 29.09. waere formular.js liegengeblieben, samt
        # der Formularlogik, die es auf keiner Seite mehr gibt.
        entfernt = 0
        for f in sorted(os.listdir(args.ausgabe)):
            if f in erwartet or f.startswith("."):
                continue
            pfad = os.path.join(args.ausgabe, f)
            if os.path.isfile(pfad):
                os.remove(pfad)
                entfernt += 1

        # Dasselbe im englischen Unterordner.
        en_ordner = os.path.join(args.ausgabe, "en")
        for f in sorted(os.listdir(en_ordner)):
            pfad = os.path.join(en_ordner, f)
            if f not in erwartet_en and not f.startswith(".") and os.path.isfile(pfad):
                os.remove(pfad)
                entfernt += 1


    except Abbruch as fehler:
        sys.stderr.write("\nABBRUCH: %s\n\n" % fehler)
        return 1

    print("Termine gelesen:   %d" % len(termine))
    print("  davon kommend:   %d" % anz_kommend)
    print("  davon vergangen: %d" % anz_vergangen)
    print("  abgesagt, nicht angezeigt: %d" % abgesagt)
    print("Seiten gebaut:     %d" % gebaut)
    print("Statische Dateien: %d" % kopiert)
    if entfernt:
        print("Verwaiste entfernt: %d" % entfernt)
    print("Bilder:            %d" % anz_bilder)
    print("Sichtbarkeit:      %s" % ("oeffentlich, indexierbar" if VEROEFFENTLICHEN
                                     else "noindex (nicht in Suchmaschinen)"))
    print("Ausgabe:           %s" % args.ausgabe)
    return 0


if __name__ == "__main__":
    sys.exit(main())
