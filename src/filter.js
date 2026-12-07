/* Ortsfilter fuer die Terminliste.
 *
 * Progressive Enhancement, und das ist hier keine Stilfrage:
 * Die vollstaendige Terminliste steht im HTML. Dieses Skript blendet nur aus.
 * Faellt es aus — blockiert, Fehler, altes Geraet — fehlt der Filter, aber
 * alle Termine sind da. Eine Terminliste, die ohne JavaScript leer bleibt,
 * waere ein Totalausfall.
 *
 * Deshalb ist die Filterleiste im HTML mit "hidden" ausgezeichnet und wird
 * erst hier sichtbar gemacht: ohne Skript keine Knoepfe, die nichts tun.
 *
 * Kein Framework, kein CDN, kein Cookie, kein Tracking. Damit bleibt die
 * Datenschutzerklaerung so kurz, wie sie ist.
 */
(function () {
  "use strict";

  var leiste = document.querySelector("[data-filter]");
  // querySelectorAll, nicht querySelector: seit der Monatsgliederung gibt
  // es eine Liste je Monat. Mit querySelector wuerde nur der erste Monat
  // gefiltert, die uebrigen blieben stehen.
  var listen = Array.prototype.slice.call(
    document.querySelectorAll("[data-termine]"));
  if (!leiste || !listen.length) return;

  var knoepfe = Array.prototype.slice.call(
    leiste.querySelectorAll(".filter__knopf"));
  var eintraege = [];
  listen.forEach(function (l) {
    eintraege = eintraege.concat(
      Array.prototype.slice.call(l.querySelectorAll(".termin")));
  });
  if (!knoepfe.length || !eintraege.length) return;

  leiste.hidden = false;

  // Sichtbare Rueckmeldung fuer Screenreader, wenn gefiltert wurde.
  var meldung = document.createElement("p");
  meldung.className = "filter__meldung";
  meldung.setAttribute("role", "status");
  meldung.setAttribute("aria-live", "polite");
  meldung.style.cssText = "position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap";
  leiste.appendChild(meldung);

  /* "Zweiter Termin am selben Tag" (termin--folge) setzt der Generator
     fuer die ungefilterte Liste. Blendet der Filter den ersten Termin
     eines Tages aus, stuende der zweite ohne Datum da und saehe aus wie
     ein weiterer Termin des Vortags -- am 07.12.2026 hing so der
     13. Dezember unter dem 12. Deshalb nach jedem Filtern neu rechnen,
     nur ueber die sichtbaren Eintraege. Die Vergangen-Liste bleibt
     aussen vor: Dort steht jedes Datum ausgeschrieben (termine.js). */
  function folgeNeuSetzen() {
    listen.forEach(function (l) {
      if (l.hasAttribute("data-vergangen-liste")) return;
      var letzterTag = null;
      Array.prototype.forEach.call(l.querySelectorAll(".termin"), function (li) {
        if (li.hidden) return;
        var tag = (li.getAttribute("data-datum") || "").slice(0, 10);
        li.classList.toggle("termin--folge", tag !== "" && tag === letzterTag);
        letzterTag = tag;
      });
    });
  }

  /* Monate und der Vergangen-Block, in denen nach dem Filtern nichts
     mehr sichtbar ist, verschwinden mitsamt Ueberschrift. Sonst stuende
     beim Filter "Heidelberg" ein leeres "Januar 2027" da (07.12.2026).
     Dieselbe Regel deckt ab, was termine.js schon ausgeblendet hat:
     Ein Monat ohne einen einzigen Termin bleibt auch bei "Alle" weg. */
  function abschnitteNeuSetzen() {
    Array.prototype.forEach.call(
      document.querySelectorAll("[data-monat], [data-vergangen]"), function (a) {
        a.hidden = !a.querySelector(".termin:not([hidden])");
      });
  }

  function filtern(ort) {
    var sichtbar = 0;
    eintraege.forEach(function (eintrag) {
      var treffer = (ort === "*") || (eintrag.getAttribute("data-ort") === ort);
      eintrag.hidden = !treffer;
      if (treffer) sichtbar++;
    });
    folgeNeuSetzen();
    abschnitteNeuSetzen();
    knoepfe.forEach(function (knopf) {
      knopf.setAttribute("aria-pressed",
        knopf.getAttribute("data-ort") === ort ? "true" : "false");
    });
    // Englisch seit dem 11.11.2026, Sprache aus dem lang-Attribut.
    var en = document.documentElement.lang === "en";
    meldung.textContent = sichtbar === 1
      ? (en ? "1 concert shown" : "1 Termin angezeigt")
      : sichtbar + (en ? " concerts shown" : " Termine angezeigt");
  }

  knoepfe.forEach(function (knopf) {
    knopf.addEventListener("click", function () {
      filtern(knopf.getAttribute("data-ort"));
    });
  });
})();
