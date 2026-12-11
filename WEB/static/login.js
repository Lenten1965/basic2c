// Foutmelding op de aanmeldpagina (?fout=1 of ?fout=blok).
(function () {
  var fout = new URLSearchParams(location.search).get("fout");
  if (!fout) return;
  var p = document.getElementById("fout");
  p.textContent = fout === "blok"
    ? "TE VEEL FOUTE POGINGEN - PROBEER OVER 5 MINUTEN OPNIEUW"
    : "NAAM OF WACHTWOORD FOUT";
  p.hidden = false;
})();
