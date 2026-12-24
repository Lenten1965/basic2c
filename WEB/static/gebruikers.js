// Pagina GEBRUIKERS: toevoegen, wijzigen, actief/nonactief, verwijderen (WEB/gebruikers.py).
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var gegevens = null, bewerkt = null;   // bewerkt = naam die gewijzigd wordt, null = toevoegen

  function tekst(el, t, klasse) { el.textContent = t; el.className = klasse || ""; }
  function cel(tr, t, klasse) { var td = document.createElement("td"); td.textContent = t; if (klasse) td.className = klasse; tr.appendChild(td); return td; }
  function knop(td, t, f) {
    var b = document.createElement("button"); b.type = "button"; b.textContent = t;
    b.addEventListener("click", function () { f(b); }); td.appendChild(b); return b;
  }
  function printerNaam(nr) {
    if (nr === null || nr === undefined) return "-";
    var p = (gegevens.printers || []).filter(function (x) { return x.nr === nr; })[0];
    return nr + (p ? " " + p.omschrijving : "");
  }

  function toon(g) {
    gegevens = g;
    var sel = $("printer"), keuze = sel.value;
    while (sel.options.length > 1) sel.remove(1);
    (g.printers || []).forEach(function (p) {
      var o = document.createElement("option"); o.value = p.nr; o.textContent = p.nr + " " + p.omschrijving; sel.appendChild(o);
    });
    sel.value = keuze;
    $("pwuitleg").textContent = "minstens " + g.min_wachtwoord + " tekens";
    var body = $("rijen"); body.textContent = "";
    if (!g.gebruikers.length) { var tr0 = document.createElement("tr"); cel(tr0, "(nog geen gebruikers)").colSpan = 8; body.appendChild(tr0); }
    g.gebruikers.forEach(function (u) {
      var tr = document.createElement("tr");
      if (!u.actief) tr.className = "nonactief";
      cel(tr, u.naam + (u.naam === g.ik ? " (jij)" : ""));
      cel(tr, u.station);
      var menu = u.terminal !== null && g.terminals ? g.terminals[String(u.terminal)] : "";
      cel(tr, u.terminal === null ? "-" : u.terminal + (menu ? " " + menu : ""));
      cel(tr, printerNaam(u.printer));
      cel(tr, u.mail || "-");
      cel(tr, u.beheerder ? "JA" : "");
      cel(tr, (u.actief ? "ACTIEF" : "NONACTIEF") + (u.terminal_open ? " · terminal open" : ""), u.actief ? "goed" : "slecht");
      var td = cel(tr, ""); td.className = "acties";
      knop(td, "WIJZIGEN", function () { open(u); });
      if (u.naam !== g.ik) {
        knop(td, u.actief ? "NONACTIEF" : "ACTIEF", function () {
          bewaar({ actie: "wijzigen", naam: u.naam, actief: !u.actief },
                 u.naam + (u.actief ? " is nonactief" : " is weer actief") + ".");
        });
        knop(td, "VERWIJDEREN", function (b) {
          if (b.dataset.zeker) {
            bewaar({ actie: "verwijderen", naam: u.naam }, u.naam + " verwijderd.");
          } else {
            b.dataset.zeker = "1"; b.textContent = "ZEKER? KLIK NOG EENS"; b.className = "gevaar";
            setTimeout(function () { delete b.dataset.zeker; b.textContent = "VERWIJDEREN"; b.className = ""; }, 4000);
          }
        });
      }
      body.appendChild(tr);
    });
  }

  function haal() {
    fetch("gebruikers/lijst", { credentials: "same-origin" }).then(function (r) {
      if (r.status === 401) { location.href = "login"; return null; }
      if (r.status === 403) { document.querySelector("main").textContent = "Enkel voor beheerders."; return null; }
      return r.json();
    }).then(function (g) { if (g) toon(g); });
  }

  function bewaar(m, gelukt) {
    return fetch("gebruikers/bewaren", { method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json" }, body: JSON.stringify(m) })
      .then(function (r) {
        if (r.status === 401) { location.href = "login"; throw new Error("afgemeld"); }
        return r.json().then(function (j) { if (!r.ok) throw new Error(j.fout || r.status); return j; },
                             function () { throw new Error(String(r.status)); });
      })
      .then(function (g) { toon(g); tekst($("bericht"), gelukt, "goed"); return true; })
      .catch(function (e) { tekst($("bericht"), "NIET BEWAARD: " + e.message, "slecht"); return false; });
  }

  function open(u) {
    bewerkt = u ? u.naam : null;
    $("vormtitel").textContent = u ? "GEBRUIKER " + u.naam + " WIJZIGEN" : "GEBRUIKER TOEVOEGEN";
    $("naam").value = u ? u.naam : ""; $("naam").disabled = !!u;
    $("wachtwoord").value = ""; $("wachtwoord2").value = "";
    $("wachtwoord").placeholder = u ? "leeg = ongewijzigd" : "";
    $("terminal").value = u && u.terminal !== null ? u.terminal : (u ? "" : "1");
    var prn = u ? (u.printer !== null ? String(u.printer) : "") : "6";   // nieuw: 6 = WINDOWS (Preview), zoals gebruikers.py
    if (prn && !$("printer").querySelector('option[value="' + prn + '"]')) {
      var o = document.createElement("option"); o.value = prn; o.textContent = prn; $("printer").appendChild(o);
    }
    $("printer").value = prn;
    $("mail").value = u ? (u.mail || "") : "";
    $("beheerder").checked = !!(u && u.beheerder);
    $("actief").checked = !u || u.actief;
    var ik = u && u.naam === gegevens.ik;
    $("beheerder").disabled = ik; $("actief").disabled = ik || !u;
    $("vorm").hidden = false; tekst($("bericht"), "");
    (u ? $("wachtwoord") : $("naam")).focus();
  }

  $("nieuw").addEventListener("click", function () { open(null); });
  $("annuleren").addEventListener("click", function () { $("vorm").hidden = true; });
  $("vorm").addEventListener("submit", function (e) {
    e.preventDefault();
    var w = $("wachtwoord").value;
    if (w !== $("wachtwoord2").value) { tekst($("bericht"), "De twee wachtwoorden zijn niet gelijk.", "slecht"); return; }
    if ((w || !bewerkt) && w.length < gegevens.min_wachtwoord) {
      tekst($("bericht"), "Wachtwoord: minstens " + gegevens.min_wachtwoord + " tekens.", "slecht"); return;
    }
    var m = { actie: bewerkt ? "wijzigen" : "toevoegen", naam: bewerkt || $("naam").value.trim().toUpperCase(),
              wachtwoord: w, terminal: $("terminal").value, printer: $("printer").value,
              beheerder: $("beheerder").checked, mail: $("mail").value.trim() };
    if (bewerkt && m.naam !== gegevens.ik) m.actief = $("actief").checked;
    if (bewerkt && m.naam === gegevens.ik) delete m.beheerder;
    bewaar(m, m.naam + (bewerkt ? " bewaard." : " toegevoegd.")).then(function (ok) { if (ok) $("vorm").hidden = true; });
  });
  haal();
  setInterval(function () { if ($("vorm").hidden) haal(); }, 15000);
})();
