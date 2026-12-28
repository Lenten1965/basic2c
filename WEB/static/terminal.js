// BASIC2C webterminal: tekent het 80x24 Wang-scherm dat de server stuurt en geeft de toetsen door.
// Kleuren en kaders zoals PYTHON/wang/scherm.py (WangScherm.paintEvent).
(function () {
  "use strict";
  var HELDER = 1, OMGEKEERD = 2, GROENT = 8, CYAANT = 16, OLIJFT = 32, GEELT = 64, MAGENTAT = 128,
      ROODA = 256, GEELA = 512;
  var KLEUR = {
    grijs: "rgb(205,205,205)", wit: "rgb(250,250,250)", groen: "rgb(96,176,64)", cyaan: "rgb(40,170,160)",
    olijf: "rgb(128,128,0)", geel: "rgb(190,190,40)", magenta: "rgb(200,60,200)", rood: "rgb(170,20,20)",
    lijn: "rgb(215,215,215)", zwart: "rgb(0,0,0)", geelblok: "rgb(250,250,0)"
  };

  var canvas = document.getElementById("scherm");
  var ctx = canvas.getContext("2d");
  var vak = document.getElementById("vak");
  var invoer = document.getElementById("toetsen");
  var status = document.getElementById("status");
  var melding = document.getElementById("melding");
  var beeld = null, knipper = true, ws = null, gesloten = false, pogingen = 0;
  // Alain 24-12: ?t=2 = de 2de terminal van dezelfde gebruiker (knop 2DE TERMINAL)
  var NR = new URLSearchParams(location.search).get("t") === "2" ? 2 : 1;
  var sel = null, slepen = null;   // geselecteerde tekst op het scherm (kopiëren): {a: {r, k}, b: {r, k}}
  var maat = { cw: 10, ch: 20, x0: 0, y0: 0, fs: 16, asc: 14 };

  function zetStatus(tekst, fout) {
    status.textContent = tekst;
    status.className = "status" + (fout ? " fout" : "");
  }

  // ------------------------------------------------------------------ tekenen
  function schaal() {
    var w = vak.clientWidth, h = vak.clientHeight, dpr = window.devicePixelRatio || 1;
    var rijen = beeld ? beeld.afm[0] : 24, kol = beeld ? beeld.afm[1] : 80;
    canvas.width = Math.floor(w * dpr);
    canvas.height = Math.floor(h * dpr);
    canvas.style.width = w + "px";
    canvas.style.height = h + "px";
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    var fs = 8;
    for (var i = 0; i < 80; i++) {
      ctx.font = (fs + 0.5) + "px 'Courier New', Courier, monospace";
      if (ctx.measureText("M").width * kol > w * 0.97 || (fs + 0.5) * 1.18 * rijen > h * 0.97) break;
      fs += 0.5;
    }
    ctx.font = fs + "px 'Courier New', Courier, monospace";
    maat.fs = fs;
    maat.cw = ctx.measureText("M").width;
    maat.ch = fs * 1.18;
    maat.x0 = (w - maat.cw * kol) / 2;
    maat.y0 = (h - maat.ch * rijen) / 2;
    maat.asc = fs * 0.8 + (maat.ch - fs) / 2;
    teken();
  }

  function teken() {
    var w = canvas.width, h = canvas.height;
    ctx.save();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.fillStyle = KLEUR.zwart;
    ctx.fillRect(0, 0, w, h);
    ctx.restore();
    if (!beeld) return;
    var cw = maat.cw, ch = maat.ch, x0 = maat.x0, y0 = maat.y0;
    ctx.font = maat.fs + "px 'Courier New', Courier, monospace";
    ctx.textBaseline = "alphabetic";
    beeld.rijen.forEach(function (rij, r) {
      var tekst = rij[0], k = 0;
      rij[1].forEach(function (reeks) {
        var a = reeks[0], n = reeks[1];
        var achter = null, voor = KLEUR.grijs;
        if (a & OMGEKEERD) { achter = KLEUR.grijs; voor = KLEUR.zwart; }
        else if (a & OLIJFT) { achter = KLEUR.olijf; voor = KLEUR.wit; }
        else if (a & ROODA) { achter = KLEUR.rood; voor = KLEUR.wit; }
        else if (a & GEELA) { achter = KLEUR.geelblok; voor = KLEUR.zwart; }
        else if (a & HELDER) voor = KLEUR.wit;
        else if (a & GROENT) voor = KLEUR.groen;
        else if (a & CYAANT) voor = KLEUR.cyaan;
        else if (a & GEELT) voor = KLEUR.geel;
        else if (a & MAGENTAT) voor = KLEUR.magenta;
        var y = y0 + r * ch;
        if (achter) {
          ctx.fillStyle = achter;
          ctx.fillRect(x0 + k * cw, y, n * cw + 0.5, ch + 0.5);
        }
        ctx.fillStyle = voor;
        for (var i = 0; i < n; i++) {
          var c = tekst.charAt(k + i);
          if (c !== " ") ctx.fillText(c, x0 + (k + i) * cw, y + maat.asc);
        }
        k += n;
      });
    });
    ctx.strokeStyle = KLEUR.lijn;
    ctx.lineWidth = Math.max(1, ch / 14);
    beeld.dozen.forEach(function (d) {
      var r = d[0], k = d[1], hh = d[2], b = d[3];
      if (hh <= 0 || b <= 0) return;
      ctx.strokeRect(x0 + k * cw + cw * 0.35, y0 + r * ch + ch * 0.06, b * cw - cw * 0.2, hh * ch - ch * 0.12);
    });
    if (sel) {
      var g = grenzen(sel);
      ctx.fillStyle = "rgba(96,176,64,0.40)";
      ctx.fillRect(x0 + g.k0 * cw, y0 + g.r0 * ch, (g.k1 - g.k0 + 1) * cw, (g.r1 - g.r0 + 1) * ch);
    }
    var c = beeld.cursor;
    if (c && knipper && c[1] < beeld.afm[1]) {
      ctx.fillStyle = KLEUR.wit;
      ctx.fillRect(x0 + c[1] * cw, y0 + c[0] * ch + ch * 0.80, cw, ch * 0.12);
    }
  }

  // ------------------------------------------------------------------ verbinding
  function stuur(bericht) {
    if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(bericht));
  }

  function toonMelding(inhoud) {
    melding.textContent = "";
    inhoud.forEach(function (x) { melding.appendChild(x); });
    melding.hidden = false;
  }

  function knop(tekst, actie) {
    var b = document.createElement("button");
    b.textContent = tekst;
    b.addEventListener("click", actie);
    return b;
  }

  var meldingTimer = null;

  function bestandKlaar(m) {
    // Alain 17-12: elk gemaakt bestand (PDF, CSV, TXT) meteen downloaden; een PDF ook meteen openen in een nieuw
    // tabblad. CSV/TXT openen vanuit de downloads van de browser.
    var sluit = knop("X", function () { melding.hidden = true; focus(); });
    var s = document.createElement("span");
    var pdf = /\.pdf$/i.test(m.naam);
    var openUrl = m.url + (m.url.indexOf("?") < 0 ? "?" : "&") + "open=1";
    var delen = [s];
    if (pdf) {
      var w = window.open(openUrl, "_blank");
      if (w) {
        s.textContent = "GEDOWNLOAD EN GEOPEND: " + m.naam;
      } else {
        // pop-ups geblokkeerd: knop om zelf te openen (of pop-ups toestaan voor deze site)
        s.textContent = "GEDOWNLOAD: " + m.naam + " (pop-ups geblokkeerd)";
        var a = document.createElement("a");
        a.href = openUrl;
        a.target = "_blank";
        a.rel = "noopener";
        a.textContent = "OPENEN";
        a.className = "kassaknop";
        delen.push(a);
      }
    } else {
      s.textContent = "GEDOWNLOAD: " + m.naam + " (zie Downloads van de browser)";
    }
    delen.push(sluit);
    toonMelding(delen);
    var d = document.createElement("a");
    d.href = m.url;
    d.download = m.naam;
    document.body.appendChild(d);
    d.click();
    d.remove();
    // Alain 16-12: de melding verdwijnt na 30 seconden vanzelf
    if (meldingTimer) clearTimeout(meldingTimer);
    var deze = melding.firstChild;
    meldingTimer = setTimeout(function () {
      meldingTimer = null;
      if (melding.firstChild === deze) melding.hidden = true;
    }, 30000);
  }

  // QR-betaling: BancontactKassa.exe op DEZE pc starten via de link bckassa: (QR-Betaling\installeer.bat).
  // Een browser start een ander programma enkel na een klik: daarom de knop KASSA STARTEN.
  function kassaStarten(m) {
    var a = document.createElement("a");
    a.href = "bckassa:" + encodeURIComponent(m.bedrag) + "/" + encodeURIComponent(m.referentie);
    a.textContent = "KASSA STARTEN";
    a.className = "kassaknop";
    a.addEventListener("click", function () { setTimeout(function () { melding.hidden = true; focus(); }, 500); });
    var s = document.createElement("span");
    s.textContent = "QR-BETALING " + m.bedrag + " EUR (" + m.referentie + "):";
    toonMelding([s, a, knop("X", function () { melding.hidden = true; focus(); })]);
    a.focus();
  }

  // ------------------------------------------------------------------ lokale printers (Alain 28-12)
  // Vinkje LOKALE PRINTERS, per pc bewaard: afdrukken voor een printer gaan naar het printprogramma op deze pc
  // (BASIC2C_LOKAAL_AFDRUKKEN.bat) via de link basic2cprint:<sleutel>. Zie WEB/lokaaldruk.py.
  var vinkLokaal = document.getElementById("lokaal"), drukTimer = null;
  var geheugen = {
    lees: function (k) { try { return localStorage.getItem(k); } catch (x) { return null; } },
    zet: function (k, v) { try { localStorage.setItem(k, v); } catch (x) { /* privé venster */ } }
  };

  function lokalePrinters() {
    try { return JSON.parse(geheugen.lees("basic2c_printers")) || []; } catch (x) { return []; }
  }

  function meldLokaal() {
    if (vinkLokaal.checked) stuur({ soort: "lokaal", actie: "aan", printers: lokalePrinters() });
  }

  function zetLokaal(aan) {
    vinkLokaal.checked = aan;
    geheugen.zet("basic2c_lokaal", aan ? "1" : "0");
    if (aan) meldLokaal(); else stuur({ soort: "lokaal", actie: "uit" });
  }

  function drukMelding(tekst, knoppen, sec) {
    var s = document.createElement("span");
    s.textContent = tekst;
    toonMelding([s].concat(knoppen || [], [knop("X", function () { melding.hidden = true; focus(); })]));
    if (sec) setTimeout(function () { if (melding.firstChild === s) melding.hidden = true; }, sec * 1000);
  }

  function wachtOpDruk(sec, anders) {
    if (drukTimer) clearTimeout(drukTimer);
    drukTimer = sec ? setTimeout(function () { drukTimer = null; anders(); }, sec * 1000) : null;
  }

  function drukStarten(m) {
    var test = !m.naam;
    drukMelding(test ? "PRINTERS VAN DEZE PC OPZOEKEN..." : "NAAR DE PRINTER: " + m.naam);
    wachtOpDruk(m.wacht, function () {
      var opnieuw = knop("OPNIEUW", function () { stuur({ soort: "lokaal", actie: "opnieuw" }); focus(); });
      drukMelding("HET PRINTPROGRAMMA OP DEZE PC ANTWOORDT NIET (eenmalig BASIC2C_LOKAAL_AFDRUKKEN.bat uitvoeren)",
        test ? [opnieuw] : [opnieuw, knop("ALS PDF", function () {
          melding.hidden = true; stuur({ soort: "lokaal", actie: "pdf" }); focus();
        })]);
      if (test) zetLokaal(false);
    });
    var a = document.createElement("a");
    a.href = "basic2cprint:" + m.sleutel;
    document.body.appendChild(a);
    a.click();
    a.remove();
  }

  function drukBezig(m) {
    if (!m.naam) return;
    drukMelding("AFDRUKKEN: " + m.naam);
    wachtOpDruk(m.wacht, function () { drukMelding("GEEN ANTWOORD VAN DE PRINTER VOOR " + m.naam + " - KIJK DE PRINTER NA"); });
  }

  function gedrukt(m) {
    wachtOpDruk(0);
    if (m.printers.length) geheugen.zet("basic2c_printers", JSON.stringify(m.printers));
    if (m.test) {
      zetLokaal(m.ok && m.printers.length > 0);
      drukMelding(m.ok && m.printers.length ? m.printers.length + " PRINTERS GEVONDEN OP DEZE PC" : "GEEN LOKALE PRINTERS: " + m.melding, [], m.ok ? 10 : 0);
    } else {
      if (m.printers.length) meldLokaal();
      drukMelding(m.ok ? "AFGEDRUKT: " + m.naam + " - " + m.melding : "NIET AFGEDRUKT: " + m.naam + " - " + m.melding, [], m.ok ? 10 : 0);
    }
  }

  if (/Win/.test(navigator.platform)) {
    document.getElementById("lokaalvak").hidden = false;
    vinkLokaal.checked = geheugen.lees("basic2c_lokaal") === "1";
    vinkLokaal.addEventListener("change", function () {
      if (vinkLokaal.checked) stuur({ soort: "lokaal", actie: "test" }); else zetLokaal(false);
      focus();
    });
  }

  var versie = null;

  // Alain 24-12: enkel de F-toetsen (en PG-toetsen) tonen die het lopende programma gebruikt
  var vorigeF = null;
  function toonFtoetsen(lijst) {
    var sleutel = lijst.join(",");
    if (sleutel === vorigeF) return;
    vorigeF = sleutel;
    document.querySelectorAll("#ftoetsen button[data-naam]").forEach(function (b) {
      if (/^(F\d+|PGUP|PGDN)$/.test(b.dataset.naam)) b.hidden = lijst.indexOf(b.dataset.naam) < 0;
    });
    schaal();
  }

  function verbind() {
    gesloten = false;
    // relatief adres: werkt ook onder een subpad achter nginx (bv. http://pi:8000/BASIC2C/)
    var url = new URL(NR === 2 ? "ws?t=2" : "ws", location.href);
    url.protocol = location.protocol === "https:" ? "wss:" : "ws:";
    ws = new WebSocket(url.href);
    zetStatus("VERBINDEN...");
    ws.onopen = function () { pogingen = 0; zetStatus("VERBONDEN"); meldLokaal(); };
    ws.onmessage = function (e) {
      var m = JSON.parse(e.data);
      if (m.soort === "scherm") {
        var nieuweAfm = !beeld || beeld.afm[0] !== m.afm[0] || beeld.afm[1] !== m.afm[1];
        beeld = m;
        if (m.ftoetsen) toonFtoetsen(m.ftoetsen);
        if (nieuweAfm) schaal(); else teken();
      } else if (m.soort === "open") {
        bestandKlaar(m);
      } else if (m.soort === "versie") {
        // nieuwe versie op de server (bijwerken.sh): pagina herladen, anders blijft de oude terminal.js draaien
        if (versie !== null && versie !== m.v) { location.reload(); return; }
        versie = m.v;
      } else if (m.soort === "kassa") {
        kassaStarten(m);
      } else if (m.soort === "druk") {
        drukStarten(m);
      } else if (m.soort === "drukbezig") {
        drukBezig(m);
      } else if (m.soort === "gedrukt") {
        gedrukt(m);
      } else if (m.soort === "einde") {
        gesloten = true;
        zetStatus("TERMINAL AFGESLOTEN (JOB 0)");
        var s = document.createElement("span");
        s.textContent = "DE TERMINAL IS AFGESLOTEN.";
        toonMelding([s, knop("NIEUWE TERMINAL", function () { melding.hidden = true; verbind(); focus(); })]);
      }
    };
    ws.onclose = function () {
      if (gesloten) return;
      // opnieuw proberen; is de sessie verlopen, dan naar het aanmeldscherm
      fetch("wie", { credentials: "same-origin" }).then(function (r) {
        if (r.status === 401) { location.href = "login"; return; }
        pogingen++;
        zetStatus("VERBINDING VERBROKEN - OPNIEUW PROBEREN...", true);
        setTimeout(verbind, Math.min(10000, 1000 * pogingen));
      }).catch(function () {
        pogingen++;
        zetStatus("SERVER NIET BEREIKBAAR - OPNIEUW PROBEREN...", true);
        setTimeout(verbind, Math.min(10000, 1000 * pogingen));
      });
    };
  }

  // ------------------------------------------------------------------ toetsenbord
  var NAMEN = { Enter: "ENTER", Backspace: "BACK", Escape: "ESC", Delete: "WIS", PageUp: "PGUP", PageDown: "PGDN",
               End: "END", ArrowUp: "OP", ArrowDown: "NEER" };

  invoer.addEventListener("keydown", function (e) {
    var naam = NAMEN[e.key];
    if (!naam && /^F([1-9]|1[0-2])$/.test(e.key)) naam = e.key;
    if (naam) {
      e.preventDefault();
      stuur({ soort: "toets", naam: naam });
    }
  });
  // gewone tekens (ook plakken en mobiele toetsenborden) komen via het input-veld
  invoer.addEventListener("input", function () {
    if (invoer.value) stuur({ soort: "toets", tekst: invoer.value });
    invoer.value = "";
  });

  function focus() { invoer.focus({ preventScroll: true }); }

  // ------------------------------------------------------------------ kopiëren (Alain 24-12)
  // Slepen met de muis selecteert een blok tekst, dubbelklikken een woord (bv. een klantnummer);
  // de tekst gaat meteen naar het klembord. Plakken: Ctrl+V (gaat als getypte tekst naar de terminal).
  function grenzen(s) {
    return { r0: Math.min(s.a.r, s.b.r), r1: Math.max(s.a.r, s.b.r), k0: Math.min(s.a.k, s.b.k), k1: Math.max(s.a.k, s.b.k) };
  }
  function celOp(e) {
    var rect = canvas.getBoundingClientRect(), rijen = beeld ? beeld.afm[0] : 24, kol = beeld ? beeld.afm[1] : 80;
    var r = Math.floor((e.clientY - rect.top - maat.y0) / maat.ch), k = Math.floor((e.clientX - rect.left - maat.x0) / maat.cw);
    return { r: Math.max(0, Math.min(rijen - 1, r)), k: Math.max(0, Math.min(kol - 1, k)) };
  }
  function tekstVan(s) {
    var g = grenzen(s), regels = [];
    for (var r = g.r0; r <= g.r1; r++) regels.push(beeld.rijen[r][0].substring(g.k0, g.k1 + 1).replace(/\s+$/, ""));
    return regels.join("\n").replace(/^\s+|\s+$/g, "");
  }
  function naarKlembord(t) {
    if (!t) return;
    var gelukt = false;
    var ta = document.createElement("textarea");   // werkt ook zonder https (navigator.clipboard niet)
    ta.value = t;
    ta.style.position = "fixed"; ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    try { gelukt = document.execCommand("copy"); } catch (x) { gelukt = false; }
    ta.remove();
    if (!gelukt && navigator.clipboard && window.isSecureContext) { navigator.clipboard.writeText(t); gelukt = true; }
    var oud = status.textContent, oudKlasse = status.className;
    zetStatus(gelukt ? "GEKOPIEERD: " + (t.length > 30 ? t.substring(0, 30) + "..." : t) : "KOPIËREN NIET GELUKT", !gelukt);
    setTimeout(function () { if (status.textContent.indexOf("KOPI") === 0 || status.textContent.indexOf("GEKOPIEERD") === 0) { status.textContent = oud; status.className = oudKlasse; } }, 2500);
    focus();
  }
  function wisSelectie() { if (sel) { sel = null; teken(); } }
  canvas.addEventListener("mousedown", function (e) {
    e.preventDefault();
    focus();
    if (e.button !== 0 || !beeld) return;
    wisSelectie();
    slepen = celOp(e);
  });
  canvas.addEventListener("mousemove", function (e) {
    if (!slepen) return;
    var c = celOp(e);
    if (sel || c.r !== slepen.r || c.k !== slepen.k) { sel = { a: slepen, b: c }; teken(); }
  });
  window.addEventListener("mouseup", function () {
    if (!slepen) return;
    slepen = null;
    if (sel) naarKlembord(tekstVan(sel));
  });
  canvas.addEventListener("dblclick", function (e) {
    if (!beeld) return;
    var c = celOp(e), rij = beeld.rijen[c.r][0];
    if (rij.charAt(c.k) === " ") return;
    var a = c.k, b = c.k;
    while (a > 0 && rij.charAt(a - 1) !== " ") a--;
    while (b < rij.length - 1 && rij.charAt(b + 1) !== " ") b++;
    sel = { a: { r: c.r, k: a }, b: { r: c.r, k: b } };
    teken();
    naarKlembord(tekstVan(sel));
  });
  invoer.addEventListener("keydown", wisSelectie, true);

  // ------------------------------------------------------------------ 2de terminal (Alain 24-12)
  var vink = document.getElementById("tweedescherm"), knop2 = document.getElementById("tweedeterminal");
  if (NR === 2) {
    document.getElementById("tweedeschermvak").hidden = true;
    knop2.hidden = true;
  } else {
    try { vink.checked = localStorage.getItem("basic2c_tweedescherm") === "1"; } catch (x) { /* privé venster */ }
    vink.addEventListener("change", function () {
      try { localStorage.setItem("basic2c_tweedescherm", vink.checked ? "1" : "0"); } catch (x) { /* */ }
      focus();
    });
    knop2.addEventListener("click", function () {
      var url = new URL("./?t=2", location.href).href;
      // apart venster: dat sleep je naar het tweede beeldscherm; anders een nieuw tabblad
      var w = vink.checked
        ? window.open(url, "basic2c_t2", "popup=yes,width=" + Math.round(screen.availWidth * 0.6) + ",height=" + Math.round(screen.availHeight * 0.7))
        : window.open(url, "basic2c_t2");
      if (w) w.focus();
    });
  }
  canvas.addEventListener("touchend", function () { focus(); });
  document.addEventListener("keydown", function (e) {
    // toetsen buiten het invoerveld (bv. na een klik op de kop) toch naar de terminal
    if (document.activeElement !== invoer && !e.ctrlKey && !e.metaKey && !e.altKey &&
        document.activeElement.tagName !== "BUTTON" && document.activeElement.tagName !== "A") focus();
  }, true);
  document.querySelectorAll("#ftoetsen button").forEach(function (b) {
    b.addEventListener("mousedown", function (e) { e.preventDefault(); });
    b.addEventListener("click", function () {
      stuur(b.dataset.tekst ? { soort: "toets", tekst: b.dataset.tekst } : { soort: "toets", naam: b.dataset.naam });
      // cijfertoetsen (iPad): geen focus op het invoerveld, anders schuift het schermtoetsenbord open
      if (!b.dataset.tekst) focus();
    });
  });

  window.addEventListener("resize", schaal);
  setInterval(function () { knipper = !knipper; teken(); }, 480);

  fetch("wie", { credentials: "same-origin" }).then(function (r) {
    if (r.status === 401) { location.href = "login"; return null; }
    return r.json();
  }).then(function (w) {
    if (!w) return;
    document.getElementById("wie").textContent = "WANG BASIC-2C · " + w.naam + " · " + w.station + (NR === 2 ? " · TERMINAL 2" : "");
    if (w.bestanden) { document.getElementById("bestandenlink").hidden = false; }
    if (w.beheerder) {
      document.getElementById("backuplink").hidden = false;
      document.getElementById("gebruikerslink").hidden = false;
    }
    document.title = "BASIC2C - " + w.naam + (NR === 2 ? " (2)" : "");
    schaal();
    verbind();
    focus();
  });
})();
