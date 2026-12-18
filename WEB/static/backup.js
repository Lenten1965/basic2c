// Pagina BACKUP: instellingen van de USB-backup (WEB/pi/usbbackup.py) en de toestand.
(function () {
  "use strict";
  var DAGEN = ["MA", "DI", "WO", "DO", "VR", "ZA", "ZO"];
  var VOLLEDIG = ["maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag"];
  var $ = function (id) { return document.getElementById(id); };
  var bezigMetBewerken = false;

  DAGEN.forEach(function (d, i) {
    var l = document.createElement("label");
    var c = document.createElement("input");
    c.type = "checkbox"; c.value = i; c.name = "dag";
    l.appendChild(c); l.appendChild(document.createTextNode(" " + d));
    $("dagen").appendChild(l);
  });
  $("vorm").addEventListener("input", function () { bezigMetBewerken = true; });

  function datum(iso) {
    if (!iso) return "-";
    var d = new Date(iso);
    if (isNaN(d)) return iso;
    return VOLLEDIG[(d.getDay() + 6) % 7] + " " + d.toLocaleDateString("nl-BE") + " " +
      d.toLocaleTimeString("nl-BE", { hour: "2-digit", minute: "2-digit" });
  }
  function grootte(b) {
    return b ? (b / 1073741824).toFixed(1) + " GB" : "?";
  }
  function tekst(el, t, klasse) { el.textContent = t; el.className = klasse || ""; }

  function toon(g) {
    var c = g.instellingen, s = g.status || {};
    if (!bezigMetBewerken) {
      ["aan", "wachten_op_terminals", "server2012", "pdf", "wielen", "tailscale"].forEach(function (k) { $(k).checked = !!c[k]; });
      $("uur").value = c.uur; $("uiterlijk").value = c.uiterlijk; $("historiek").value = c.historiek;
      document.querySelectorAll("input[name=dag]").forEach(function (x) { x.checked = c.dagen.indexOf(+x.value) >= 0; });
    }
    $("label").textContent = g.label;
    var st = g.sticks.filter(function (x) { return x.label === g.label; });
    if (st.length) {
      tekst($("t-stick"), "AANWEZIG: " + st[0].pad + " " + (st[0].model || "") + ", " + grootte(st[0].grootte) +
        (s.stick_vrij ? " (" + grootte(s.stick_vrij) + " vrij na de laatste backup)" : ""), "goed");
    } else if (g.sticks.length) {
      tekst($("t-stick"), "Wel een stick, maar nog niet voorbereid (" + g.sticks.map(function (x) {
        return x.pad + " " + (x.fstype || "-") + " " + grootte(x.grootte); }).join(", ") +
        "). Op de Pi: sudo basic2c-usbbackup --voorbereiden", "slecht");
    } else {
      tekst($("t-stick"), "GEEN STICK in de Pi", "slecht");
    }
    tekst($("t-gelukt"), datum(s.laatste_gelukt), s.laatste_gelukt ? "goed" : "slecht");
    if (s.bezig) tekst($("t-poging"), "BEZIG sinds " + datum(s.start) + " (" + (s.reden || "") + ")", "wacht");
    else if (s.einde) tekst($("t-poging"), datum(s.einde) + ": " + (s.melding || s.resultaat), s.resultaat === "gelukt" ? "goed" : "slecht");
    else tekst($("t-poging"), "nog geen");
    var v = g.volgend ? datum(g.volgend) : "geen (automatische backup staat uit)";
    if (!g.timer) v += " - LET OP: de backup is op de Pi nog niet ingeschakeld (usbbackup_activeren.sh)";
    tekst($("t-volgend"), v, g.timer ? "" : "slecht");
    if (c.nu && (!s.nu_behandeld || c.nu > s.nu_behandeld)) tekst($("t-volgend"), "NU: start binnen 5 minuten", "wacht");
    tekst($("t-terminals"), String(g.terminals_open));
    $("logboek").textContent = g.logboek || "(nog leeg)";
    $("logboek").scrollTop = $("logboek").scrollHeight;
  }

  function haal() {
    fetch("backup/gegevens", { credentials: "same-origin" }).then(function (r) {
      if (r.status === 401) { location.href = "login"; return null; }
      if (r.status === 403) { document.querySelector("main").textContent = "Enkel voor beheerders."; return null; }
      return r.json();
    }).then(function (g) { if (g) toon(g); });
  }

  function bewaar(nu) {
    var dagen = [];
    document.querySelectorAll("input[name=dag]:checked").forEach(function (x) { dagen.push(+x.value); });
    var c = { dagen: dagen, uur: $("uur").value, uiterlijk: $("uiterlijk").value,
              historiek: +$("historiek").value, nu_backup: !!nu };
    ["aan", "wachten_op_terminals", "server2012", "pdf", "wielen", "tailscale"].forEach(function (k) { c[k] = $(k).checked; });
    if (c.aan && !dagen.length) { tekst($("bericht"), "Kies minstens een dag.", "slecht"); return; }
    fetch("backup/bewaren", { method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json" }, body: JSON.stringify(c) })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (g) {
        bezigMetBewerken = false; toon(g);
        tekst($("bericht"), nu ? "Bewaard. De backup start binnen 5 minuten." : "Bewaard.", "goed");
      })
      .catch(function (e) { tekst($("bericht"), "NIET BEWAARD (" + e.message + ")", "slecht"); });
  }

  $("vorm").addEventListener("submit", function (e) { e.preventDefault(); bewaar(false); });
  $("nu").addEventListener("click", function () { bewaar(true); });
  haal();
  setInterval(haal, 15000);
})();
