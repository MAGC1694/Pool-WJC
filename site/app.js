/* Pool WJC — interface. Lit data/pool.json (produit par pool_wjc.py) et se rafraîchit toutes les 5 min. */
(() => {
  "use strict";

  const URL_DONNEES = "data/pool.json";
  // Le changelog est toujours lu à la racine du site, même depuis la page /test/
  const URL_CHANGELOG = document.currentScript && document.currentScript.src
    ? new URL("data/changelog.json", document.currentScript.src).href : "data/changelog.json";
  // IDEE-029 : relatif à la page, comme pool.json (la page /test/ a son propre point du jour)
  const URL_POINT = "data/point_du_jour.json";
  // IDEE-038 : le Tournament report final (écrit par Claude, approuvé), relatif à la page comme le Daily report
  const URL_TR = "data/tournament_report.json";
  const RAFRAICHIR_MS = 5 * 60 * 1000;
  // IDEE-008 : pas de badge tant qu'une équipe est en lice ; seulement Éliminé, médailles et Blessé.
  // IDEE-026 : « hors_course » (encore un match de relégation ou de classement) n'a pas de badge non plus
  const STATUTS = { elimine: "Éliminé", or: "Or", argent: "Argent", bronze: "Bronze" };

  const etat = { point: null, jourPoint: null, tr: null, voirDaily: false, donnees: null, tri: { cle: "rang", sens: 1 }, ouverts: new Set(), filtre: "", sommaires: new Set() };
  const $ = (s, el = document) => el.querySelector(s);

  // Échappement HTML : les noms viennent d'un formulaire, on ne leur fait pas confiance
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const norm = (s) => String(s ?? "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  // Aligné sur delai_resultat_heures (2 h 45) : « En direct » jusqu'à ce que le score puisse être compté
  const DUREE_DIRECT_MIN = 165;
  const badge = (s, blesse = false, direct = false) =>
    (direct ? '<span class="badge badge--direct">En direct</span> ' : "") +
    (blesse ? '<span class="badge badge--blesse">Blessé</span> ' : "") +
    (STATUTS[s] ? `<span class="badge badge--${esc(s)}">${STATUTS[s]}</span>` : "");
  const badges = (s, blesse, direct) => `<span class="badges">${badge(s, blesse, direct)}</span>`;

  // IDEE-007 : un match est « en direct » de son heure de début jusqu'à son score final (au plus 2 h 45)
  function statutMatch(m, maintenant = Date.now()) {
    if (m.joue) return "termine";
    if (!m.debut) return "a_venir";
    const debut = new Date(m.debut).getTime();
    if (maintenant < debut) return "a_venir";
    return maintenant < debut + DUREE_DIRECT_MIN * 60000 ? "direct" : "attente";
  }
  const enDirect = () => new Set((etat.donnees?.horaire || []).filter((m) => statutMatch(m) === "direct")
    .flatMap((m) => [m.equipe1, m.equipe2]));
  // IDEE-017 : petit drapeau devant le code du pays (images dans img/drapeaux/, nommées par code IIHF).
  // Pays absent de la liste : le code seul s'affiche. L'aperçu autonome fournit window.POOL_DRAPEAUX (data URI).
  const DRAPEAUX = new Set(("AUT BLR CAN CHN CZE DEN EST FIN FRA GBR GER HUN ITA JPN KAZ KOR LAT LTU NED NOR " +
    "POL ROU RUS SLO SUI SVK SWE UKR USA").split(" "));
  // Chemin relatif à app.js (marche aussi depuis /test/). Adresse inutilisable (aperçu about:srcdoc) : chemin simple.
  const BASE_SITE = (() => {
    try { return new URL("./", document.currentScript?.src || location.href).href; }
    catch { return ""; }
  })();
  const BASE_DRAPEAUX = (() => {
    try { return new URL("img/drapeaux/", document.currentScript?.src || location.href).href; }
    catch { return "img/drapeaux/"; }
  })();
  const drapeau = (c) => {
    const src = window.POOL_DRAPEAUX?.[c] || (DRAPEAUX.has(c) ? `${BASE_DRAPEAUX}${c}.svg` : "");
    return src ? `<img class="drapeau" src="${src}" alt="" width="18" height="13" loading="lazy" onerror="this.remove()">` : "";
  };
  // IDEE-017 : point rouge clignotant au bout d'un nom ; remplace l'étiquette « En direct » sur téléphone.
  const rond = (actif) => (actif ? '<span class="rond-direct" title="En direct" aria-label="En direct"></span>' : "");
  const code = (c) => (c ? `<span class="code">${drapeau(c)}<span class="code__txt">${esc(c)}</span></span>` : "");
  const dateCourte = (iso) => new Date(iso + "T12:00:00").toLocaleDateString("fr-CA", { day: "numeric", month: "short" });

  function tempsEcoule(iso) {
    const min = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
    if (min < 1) return "à l'instant";
    if (min < 60) return `il y a ${min} min`;
    const h = Math.round(min / 60);
    return h < 48 ? `il y a ${h} h` : `il y a ${Math.round(h / 24)} j`;
  }

  // ─── Chargement ───
  async function charger() {
    try {
      const donnees = window.POOL_DATA || (await (await fetch(`${URL_DONNEES}?t=${Date.now()}`, { cache: "no-store" })).json());
      etat.donnees = donnees;
      rendreTout();
      chargerPoint();
      chargerTR();
    } catch (e) {
      console.error(e);
      if (!etat.donnees) $("#table-classement tbody").innerHTML = `<tr><td colspan="8" class="vide">Données indisponibles pour le moment. Réessayez dans quelques minutes.</td></tr>`;
    }
  }

  // ─── IDEE-029 : le Daily report (fichier point_du_jour.json) ───
  // Textes écrits par Claude et approuvés par l'administrateur ; échappés quand même, **gras** seulement.
  const enrichir = (t) => esc(t).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
  const dateLongue = (iso) => new Date(`${iso}T12:00:00`).toLocaleDateString("fr-CA", { weekday: "long", day: "numeric", month: "long" });
  async function chargerPoint() {
    try {
      const p = window.POOL_POINT || (await (await fetch(`${URL_POINT}?t=${Date.now()}`, { cache: "no-store" })).json());
      const avant = JSON.stringify(etat.point);
      etat.point = (p.jours || []).slice().sort((a, b) => b.date.localeCompare(a.date));
      if (JSON.stringify(etat.point) !== avant) { etat.jourPoint = null; rendrePoint(); }
    } catch (e) { /* pas encore de point du jour : la boîte reste cachée */ }
  }
  // Parties communes au Daily report et au Tournament report : scores, sections, classement, prédictions
  function corpsRapport(j, chiffres = "") {
    const scores = (j.scores || []).map(([e1, b1, e2, b2]) => {
      const g1 = b1 > b2;
      return `<span class="pdj__score">${g1 ? "<b>" : ""}${esc(e1)} ${esc(b1)}${g1 ? "</b>" : ""} – ${g1 ? "" : "<b>"}${esc(b2)} ${esc(e2)}${g1 ? "" : "</b>"}</span>`;
    }).join("");
    // IDEE-038 : une section { "chiffres": true } marque l'endroit où s'insèrent les chiffres du tournoi
    let place = false;
    const sections = (j.sections || []).map((s) => {
      if (s.chiffres) { place = true; return chiffres; }
      return `
      <h3><span class="pdj__ic" aria-hidden="true">${esc(s.icone || "•")}</span>${esc(s.titre)}</h3>
      <div class="${s.encadre ? "pdj__encadre" : ""}">${(s.texte || []).map((t) => `<p>${enrichir(t)}</p>`).join("")}</div>`;
    }).join("") + (place ? "" : chiffres);
    const cl = j.classement?.length ? `
      <h3><span class="pdj__ic" aria-hidden="true">≡</span>Le classement${j.date ? ` au soir du ${esc(dateLongue(j.date))}` : ""}</h3>
      <table class="pdj__classement">${j.classement.map((c, i) => `<tr><td>${esc(c.rang ?? i + 1)}. ${esc(c.participant)}</td>
        <td class="num">${esc(c.points)} ${c.gain != null ? `<span class="pdj__gain">${c.gain >= 0 ? "+" : ""}${esc(c.gain)}</span>` : ""}</td></tr>`).join("")}</table>
      ${j.classement_note ? `<p>${enrichir(j.classement_note)}</p>` : ""}` : "";
    const pr = j.predictions;
    const predictions = pr ? `
      <h3><span class="pdj__ic" aria-hidden="true">◎</span>Mes prédictions</h3>
      <div class="pdj__predictions">
        ${[["or", "Or"], ["argent", "Argent"], ["bronze", "Bronze"]].map(([k, nom]) => pr[k] ? `<div class="pdj__podium pdj__podium--${k}"><span>${nom}</span><b>${esc(pr[k])}</b></div>` : "").join("")}
        ${pr.bas_fonds?.length ? `<div class="pdj__podium pdj__podium--fond"><span>Bas-fonds</span><b>${pr.bas_fonds.map(esc).join(", ")}</b></div>` : ""}
      </div>
      ${(pr.texte || []).map((t) => `<p>${enrichir(t)}</p>`).join("")}` : "";
    return `${scores ? `<div class="pdj__scores">${scores}</div>` : ""}${sections}${cl}${predictions}`;
  }
  function rendrePoint() {
    const boite = $("#point-du-jour");
    const jours = etat.point || [];
    // IDEE-038 : une fois le Tournament report publié, il remplace le Daily report (relisible sur demande)
    if (!jours.length || (etat.tr && !etat.voirDaily)) { boite.hidden = true; return; }
    const j = jours.find((x) => x.date === etat.jourPoint) || jours[0];
    const archives = jours.length > 1 ? `<p class="pdj__archives">Jours précédents : ${jours.filter((x) => x !== j)
      .map((x) => `<button type="button" data-jour-point="${esc(x.date)}">${esc(dateLongue(x.date))}</button>`).join("")}</p>` : "";
    boite.innerHTML = `
      <summary>
        <span class="pdj__surtitre">Daily report <small>${esc(dateLongue(j.date))}</small></span>
        <span class="pdj__titre">${esc(j.titre)}</span>
        ${j.chapeau ? `<span class="pdj__chapeau">${enrichir(j.chapeau)}</span>` : ""}
        <span class="pdj__lire">Lire le Daily report</span>
      </summary>
      <div class="pdj__corps">
        ${corpsRapport(j)}${archives}
      </div>`;
    boite.hidden = false;
  }

  // ─── IDEE-038 : Tournament report (tournament_report.json) + chiffres calculés (pool.json → bilan) ───
  async function chargerTR() {
    try {
      const t = window.POOL_TR !== undefined ? window.POOL_TR
        : await (await fetch(`${URL_TR}?t=${Date.now()}`, { cache: "no-store" })).json();
      const avant = JSON.stringify(etat.tr);
      etat.tr = t && t.titre ? t : null;
      if (JSON.stringify(etat.tr) !== avant) { rendreTR(); rendrePoint(); }
    } catch (e) { /* pas de Tournament report : rien à afficher */ }
  }
  const qui = (liste, f) => liste.map(f).join(" · ");
  function courbeRangs(b, classement) {
    const jours = b.jours;
    const noms = classement.map((c) => c.participant);   // ordre du classement final
    const n = noms.length, nj = jours.length;
    if (nj < 2 || !n) return "";
    const H = 26, G = 34, D = 150, L = Math.max(320, 70 * (nj - 1) + G + D), haut = 24 + H * (n - 1) + 30;
    const x = (i) => G + (i * (L - G - D)) / (nj - 1);
    const y = (r) => 20 + H * (r - 1);
    const finaux = Object.fromEntries(classement.map((c) => [c.participant, c.rang]));
    const rangMax = Math.max(...classement.map((c) => c.rang));
    const teinte = (nom) => {
      const r = finaux[nom];
      return r === 1 ? "or" : r === 2 ? "argent" : r === 3 ? "bronze" : (n > 3 && r === rangMax) ? "trash" : "autre";
    };
    const lignes = noms.slice().reverse().map((nom) => {
      const pts = jours.map((j, i) => `${x(i).toFixed(1)},${y(j.rang[nom]).toFixed(1)}`).join(" ");
      const t = teinte(nom);
      const dernier = jours[nj - 1];
      return `<g class="courbe courbe--${t}"><polyline points="${pts}"/>
        ${jours.map((j, i) => `<circle cx="${x(i).toFixed(1)}" cy="${y(j.rang[nom]).toFixed(1)}" r="3.5"><title>${esc(nom)} · ${esc(dateCourte(j.date))} : ${j.rang[nom]}e (${j.cumul[nom]} pts)</title></circle>`).join("")}
        <text x="${(x(nj - 1) + 10).toFixed(1)}" y="${(y(dernier.rang[nom]) + 4).toFixed(1)}">${esc(dernier.rang[nom])}. ${esc(nom)}</text></g>`;
    }).join("");
    const axeX = jours.map((j, i) => `<text class="courbe__axe" x="${x(i).toFixed(1)}" y="${haut - 6}" text-anchor="middle">${esc(dateCourte(j.date))}</text>`).join("");
    const axeY = Array.from({ length: n }, (_, k) => `<text class="courbe__axe" x="${G - 12}" y="${y(k + 1) + 4}" text-anchor="end">${k + 1}</text>`).join("");
    return `<div class="courbe-cadre"><svg class="courbe-rangs" viewBox="0 0 ${L} ${haut}" width="${L}" height="${haut}" role="img"
      aria-label="Rang de chaque participant à la fin de chaque journée">${axeY}${axeX}${lignes}</svg></div>`;
  }
  function chiffresTournoi(d) {
    const b = d.bilan;
    if (!b) return "";
    const pts = (n) => `${n} pt${Math.abs(n) > 1 ? "s" : ""}`;
    const tuile = (titre, corps, cl = "") => `<div class="tr__tuile ${cl}"><span>${titre}</span>${corps}</div>`;
    const tuiles = [
      tuile("Meilleure journée", `<b>${pts(b.meilleures_journees[0]?.points ?? 0)}</b><small>${qui(b.meilleures_journees, (m) => `${esc(m.participant)}, ${esc(dateCourte(m.date))}`)}</small>`),
      tuile("Pire journée", `<b>${pts(b.pires_journees[0]?.points ?? 0)}</b><small>${qui(b.pires_journees, (m) => `${esc(m.participant)}, ${esc(dateCourte(m.date))}`)}</small>`, "tr__tuile--pire"),
      tuile("Joueur le plus payant", `<b>${qui(b.meilleurs_joueurs, (j) => `${esc(j.joueur)} ${drapeau(j.pays)}`)}</b><small>${b.meilleurs_joueurs[0] ? `${pts(b.meilleurs_joueurs[0].points)} · choisi par ${esc(b.meilleurs_joueurs[0].choisi_par.join(", "))}` : ""}</small>`),
      tuile("Meilleure équipe", `<b>${qui(b.meilleures_equipes, (e) => `${drapeau(e.code)} ${esc(e.nom)}`)}</b><small>${b.meilleures_equipes[0] ? `${pts(b.meilleures_equipes[0].points)} · ${esc(b.meilleures_equipes.map((e) => e.participant).join(", "))}` : ""}</small>`),
    ].join("");
    const enTete = Object.entries(b.jours_en_tete).filter(([, n]) => n > 0).sort((a, c) => c[1] - a[1])
      .map(([nom, n]) => `${esc(nom)} <b>${n}</b>`).join(" · ");
    const rondes = b.rondes.map((r) => `<tr><td class="num">R${r.ronde}</td>
      <td>${qui(r.meilleur, (c) => `<b>${esc(c.joueur)}</b> ${drapeau(c.pays)} <small>${esc(c.participant)}</small>`)}<span class="tr__pts">${pts(r.meilleur[0]?.points ?? 0)}</span></td>
      <td>${qui(r.pire, (c) => `<b>${esc(c.joueur)}</b> ${drapeau(c.pays)} <small>${esc(c.participant)}</small>`)}<span class="tr__pts">${pts(r.pire[0]?.points ?? 0)}</span></td></tr>`).join("");
    return `
      <h3><span class="pdj__ic" aria-hidden="true">#</span>Les chiffres du tournoi</h3>
      <div class="tr__tuiles">${tuiles}</div>
      <h4 class="tr__sous">Le rang de chacun, journée par journée</h4>
      ${courbeRangs(b, d.classement)}
      ${enTete ? `<p class="tr__entete">Journées en tête : ${enTete}</p>` : ""}
      <h4 class="tr__sous">Le meilleur et le pire choix de chaque ronde</h4>
      <div class="table-cadre"><table class="tr__rondes"><thead><tr><th class="num">Ronde</th><th>Meilleur choix</th><th>Pire choix</th></tr></thead>
        <tbody>${rondes}</tbody></table></div>
      ${b.incomplet ? '<p class="tr__note">Certains buts manquent dans les sommaires : les points par journée sont approximatifs.</p>' : ""}`;
  }
  function rendreTR() {
    const boite = $("#tournament-report");
    if (!boite) return;
    const t = etat.tr, d = etat.donnees;
    if (!t || !d) { boite.hidden = true; return; }
    const daily = (etat.point || []).length ? `<p class="pdj__archives"><button type="button" id="relire-daily">${etat.voirDaily ? "Cacher les Daily reports" : "Relire les Daily reports du tournoi"}</button></p>` : "";
    boite.innerHTML = `
      <summary>
        <span class="pdj__surtitre">Tournament report <small>${esc(t.date ? dateLongue(t.date) : "")}</small></span>
        <span class="pdj__titre">${esc(t.titre)}</span>
        ${t.chapeau ? `<span class="pdj__chapeau">${enrichir(t.chapeau)}</span>` : ""}
        <span class="pdj__lire">Lire le Tournament report</span>
      </summary>
      <div class="pdj__corps">${corpsRapport(t, chiffresTournoi(d))}${daily}</div>`;
    boite.hidden = false;
    // Sur téléphone, la courbe défile : on la montre d'abord par la fin (le rang final et les noms)
    const cadre = boite.querySelector(".courbe-cadre");
    if (cadre) cadre.scrollLeft = cadre.scrollWidth;
  }
  document.addEventListener("click", (ev) => {
    if (!ev.target.closest?.("#relire-daily")) return;
    etat.voirDaily = !etat.voirDaily;
    rendreTR();
    rendrePoint();
    if (etat.voirDaily) { $("#point-du-jour").open = true; $("#point-du-jour").scrollIntoView({ behavior: "smooth", block: "start" }); }
  });

  // ─── IDEE-037 : podium final, en haut du Classement, une fois la finale jouée ───
  function rendrePodium(d) {
    const boite = $("#podium-final");
    if (!boite) return;
    const finale = (d.horaire || []).some((m) => m.ronde === "finale" && m.joue);
    if (!finale || !d.classement.length) { boite.hidden = true; return; }
    const parRang = (r) => d.classement.filter((c) => c.rang === r);
    const rangMax = Math.max(...d.classement.map((c) => c.rang));
    const fiche = (c) => {
      const e = c.equipe;
      const res = e && STATUTS[e.statut] && e.statut !== "elimine" ? ` <span class="badge badge--${esc(e.statut)}">${STATUTS[e.statut]}</span>` : "";
      return `<div class="pf__qui">
        <span class="pf__nom">${esc(c.participant)}</span>
        <span class="pf__pts">${c.points}<small> pts</small></span>
        ${e ? `<span class="pf__detail">${drapeau(e.code)} <span>${esc(e.nom)}</span>${res}</span>` : ""}
        ${c.meilleur.points > 0 ? `<span class="pf__detail">★ ${esc(c.meilleur.joueur)} ${drapeau(c.meilleur.pays)} <span>· ${c.meilleur.points} pts</span></span>` : ""}
        ${c.departage ? `<span class="pf__dep">départagé au bris d'égalité</span>` : ""}
      </div>`;
    };
    const marche = (rang, k) => {
      const qui = parRang(rang);
      if (!qui.length) return `<div class="pf__marche pf__marche--${k} pf__marche--vide"></div>`;
      return `<div class="pf__marche pf__marche--${k}">
        ${icone(k, "ic-hof--podium")}
        ${qui.length > 1 ? '<span class="pf__partage">Partagée</span>' : ""}
        ${qui.map(fiche).join("")}
        <span class="pf__socle">${rang}</span>
      </div>`;
    };
    const derniers = d.classement.length > 3 && rangMax > 3 ? parRang(rangMax) : [];
    const trash = derniers.length ? `
      <aside class="pf__trash">
        ${icone("trash", "ic-hof--podium")}
        <span class="pf__etiquette">Trash Bowl${derniers.length > 1 ? " · partagé" : ""}</span>
        ${derniers.map(fiche).join("")}
      </aside>` : "";
    const champion = parRang(1).map((c) => esc(c.participant)).join(" et ");
    boite.innerHTML = `
      <header class="pf__entete">
        <span class="pf__surtitre">Classement final</span>
        <span class="pf__titre">${parRang(1).length > 1 ? "Champions" : "Champion"} du pool : ${champion}</span>
      </header>
      <div class="pf__scene">
        <div class="pf__podium">${marche(2, "argent")}${marche(1, "or")}${marche(3, "bronze")}</div>
        ${trash}
      </div>
      <p class="pf__suite">Le reste du classement suit ci-dessous.</p>`;
    boite.hidden = false;
  }
  document.addEventListener("click", (ev) => {
    const b = ev.target.closest?.("[data-jour-point]");
    if (!b) return;
    etat.jourPoint = b.dataset.jourPoint;
    rendrePoint();
    $("#point-du-jour").open = true;
    $("#point-du-jour").scrollIntoView({ behavior: "smooth", block: "start" });
  });

  function rendreTout() {
    const d = etat.donnees;
    // IDEE-035 : la bannière est écrite dans la page ; le nom complet ne sert qu'au titre de l'onglet.
    document.title = `Pool — ${d.tournoi.nom}`;
    rendreEtat(d);
    rendreTuiles(d);
    rendreTicker(d);
    rendreAvertissements(d);
    rendreAvantMatch(d);
    rendrePodium(d);
    rendreTR();
    rendreClassement();
    rendreEquipes(d);
    rendreJoueurs(d);
    rendreHoraire(d);
    rendreHof(d);
    rendrePied(d);
  }

  function rendreEtat(d) {
    const maj = $("#maj");
    maj.textContent = `Mis à jour ${tempsEcoule(d.mis_a_jour)}`;
    maj.title = new Date(d.mis_a_jour).toLocaleString("fr-CA", { dateStyle: "full", timeStyle: "short" });
    maj.classList.toggle("vieille", Date.now() - new Date(d.mis_a_jour) > 3 * 3600 * 1000);
    const libelle = { ok: "à jour", cache: "en cache", manuel: "saisie manuelle", aucune: "aucune donnée" };
    // IDEE-023 : « Résultats » en attente tant qu'un match terminé (plus de 2 h 45 après le début) n'a pas de score
    const enAttente = (d.horaire || []).filter((m) => statutMatch(m) === "attente");
    const sources = { ...(d.sources || {}) };
    if (sources.matchs) {
      sources.matchs = enAttente.length
        ? { ...sources.matchs, statut: "attente", matchs_attente: enAttente.map((m) => `${m.equipe1}–${m.equipe2}`) }
        : { ...sources.matchs, statut: sources.matchs.statut === "manuel" ? "ok" : sources.matchs.statut };
    }
    // Un match terminé sans score n'a forcément pas encore sa feuille de match : les stats ne sont pas à jour
    if (sources.joueurs && enAttente.length) {
      const manquants = [...(sources.joueurs.matchs_manquants || []), ...enAttente.map((m) => `${m.equipe1}–${m.equipe2}`)];
      sources.joueurs = { ...sources.joueurs, statut: "attente",
        manquantes: (sources.joueurs.statut === "attente" ? sources.joueurs.manquantes || 0 : 0) + enAttente.length,
        matchs_manquants: manquants };
    }
    // Ordre : Résultats, puis Stats joueurs
    const ordre = Object.entries(sources).sort(([a], [b]) => (a === "matchs" ? -1 : b === "matchs" ? 1 : 0));
    $("#sources").innerHTML = ordre.map(([nom, s]) => {
      const quand = s.donnees_du ? ` — données ${tempsEcoule(s.donnees_du)}` : "";
      // IDEE-016 : jaune « en attente » tant qu'une feuille de match d'un match terminé n'est pas entrée
      const n = s.manquantes || 0;
      let texte = libelle[s.statut] || esc(s.statut);
      if (s.statut === "attente" && nom === "matchs") {
        texte = `en attente (${s.matchs_attente.map(esc).join(", ")})`;
      } else if (s.statut === "attente") {
        texte = `en attente (${n} feuille${n > 1 ? "s" : ""} de match)`;
        if (VUE_ADMIN && s.matchs_manquants?.length) texte += ` · manque : ${s.matchs_manquants.map(esc).join(", ")}`;
      }
      const nomCourt = nom === "joueurs" ? "Stats" : "Résultats";
      const nomLong = nom === "joueurs" ? "Stats joueurs" : "Résultats";
      // IDEE-022 : version courte sur téléphone (pastille + nom), détail en touchant la zone
      return `<span class="puce-source ${esc(s.statut)}" title="${esc(s.source)}${esc(quand)}"><span class="court">${nomCourt}</span><span class="long">${nomLong} : ${texte}</span></span>`;
    }).join(" ");
  }

  function rendreTuiles(d) {
    const c = d.classement;
    const meneur = c.length && c[0].points > 0 ? c[0] : null;   // IDEE-019 : pas de meneur à 0 point
    const coMeneurs = c.filter((x) => x.rang === 1).length;
    const enLice = d.equipes.filter((e) => e.statut === "actif").length;
    // IDEE-013 : pas de « meilleur » tant qu'aucun joueur n'a de point
    const top = (d.joueurs_repeches || []).find((j) => j.points > 0);
    $("#tuiles").innerHTML = [
      ["tuile--meneur", "Meneur", meneur ? esc(meneur.participant) : "—",
        meneur ? `${meneur.points} pts${coMeneurs > 1 ? ` · égalité à ${coMeneurs}` : ""}` : "aucun point encore"],
      ["", "Participants", c.length || "—", `${d.matchs_joues} matchs joués sur ${d.matchs_total || "—"}`],
      ["", "Équipes en lice", `${enLice}<small style="font-size:18px;color:var(--doux);font-weight:600"> / ${d.equipes.length || 10}</small>`, "pour une médaille"],
      ["", "Meilleur repêché", top ? esc(top.joueur) : "—", top ? `${top.points} pts · ${esc(top.pays)} · choisi ${top.choisi_par.length}×` : ""],
    ].map(([cl, lib, val, sous]) => `
      <div class="tuile ${cl}"><div class="tuile__libelle">${lib}</div>
      <div class="tuile__valeur">${val}</div><div class="tuile__sous">${sous}</div></div>`).join("");
  }

  // IDEE-009 : les avertissements ne s'affichent qu'en vue administrateur (adresse terminée par ?admin)
  const VUE_ADMIN = new URLSearchParams(location.search).has("admin");

  // IDEE-014 : bandeau des scores du jour (style télé), cliquable vers l'onglet Horaire
  function rendreTicker(d) {
    const matchs = d.horaire || [];
    const jourLocal = (iso) => new Date(iso).toLocaleDateString("fr-CA");
    const aujourdhui = new Date().toLocaleDateString("fr-CA");
    let choix = matchs.filter((m) => m.debut && jourLocal(m.debut) === aujourdhui);
    if (!choix.length) {
      const finis = matchs.filter((m) => m.joue).slice(-2);
      const avenir = matchs.filter((m) => !m.joue && statutMatch(m) === "a_venir").slice(0, 3);
      choix = [...finis, ...avenir];
    }
    $("#ticker").innerHTML = choix.map((m) => {
      const st = statutMatch(m);
      const etiquette = st === "direct" ? '<em class="tk__direct">En direct</em>'
        : st === "termine" ? `<em>Final${m.decision === "OT" ? " · prol." : m.decision === "SO" ? " · t.b." : ""}</em>`
        : st === "attente" ? '<em class="tk__attente">Résultat en attente</em>'
        : `<em>${m.debut ? new Date(m.debut).toLocaleString("fr-CA", { weekday: "short", hour: "2-digit", minute: "2-digit" }) : "À venir"}</em>`;
      const score = (b) => (st === "termine" ? b : "");
      const gagne = (b1, b2) => (st === "termine" && b1 > b2 ? " tk__gagne" : "");
      return `<button type="button" class="tk tk--${st}" data-onglet="horaire" title="${esc(m.nom1)} contre ${esc(m.nom2)}">
        ${etiquette}
        <span class="tk__eq${gagne(m.buts1, m.buts2)}">${drapeau(m.equipe1)}${esc(m.equipe1)}</span><span class="tk__sc${gagne(m.buts1, m.buts2)}">${score(m.buts1)}</span>
        <span class="tk__eq${gagne(m.buts2, m.buts1)}">${drapeau(m.equipe2)}${esc(m.equipe2)}</span><span class="tk__sc${gagne(m.buts2, m.buts1)}">${score(m.buts2)}</span>
      </button>`;
    }).join("");
    $("#ticker").hidden = !choix.length;
  }

  function rendreAvertissements(d) {
    const el = $("#avertissements");
    const liste = d.avertissements || [];
    el.hidden = !VUE_ADMIN || liste.length === 0;
    $("summary", el).textContent = `${liste.length} avertissement${liste.length > 1 ? "s" : ""} pour l'administrateur (visible seulement avec ?admin)`;
    $("ul", el).innerHTML = liste.map((a) => `<li>${esc(a)}</li>`).join("");
  }

  // ─── Classement ───
  function valeurTri(p, cle) {
    if (cle === "participant") return norm(p.participant);
    if (cle === "meilleur") return p.meilleur.points;
    return p[cle];
  }

  // ─── IDEE-019 : avant le premier match (ni participants ni choix publiés) et avant le premier point ───
  function phaseAvant(d) {
    const debuts = (d.horaire || []).map((m) => m.debut && new Date(m.debut)).filter(Boolean).sort((a, b) => a - b);
    const premier = debuts[0] || null;
    const sansChoix = !d.classement.length;
    const sansPoint = sansChoix || d.classement.every((c) => c.points === 0);
    return { premier, sansChoix, sansPoint, actif: sansPoint && !(d.horaire || []).some((m) => m.ronde === "finale" && m.joue) };
  }
  function rebours(cible) {
    // Secondes restantes, arrondies vers le haut : 0 s seulement à la mise en jeu.
    let s = Math.max(0, Math.ceil((cible - Date.now()) / 1000));
    const j = Math.floor(s / 86400); s -= j * 86400;
    const h = Math.floor(s / 3600); s -= h * 3600;
    const mn = Math.floor(s / 60); s -= mn * 60;
    const deux = (v) => String(v).padStart(2, "0");
    const bloc = (v, u) => `<span class="rebours__bloc"><b>${v}</b><small>${u}</small></span>`;
    return (j ? bloc(j, j > 1 ? "jours" : "jour") : "") + bloc(h, "h") + bloc(deux(mn), "min") + bloc(deux(s), "s");
  }
  function rendreAvantMatch(d) {
    const boite = $("#avant-match");
    if (!boite) return;
    const ph = phaseAvant(d);
    $("#panneau-classement .barre-outils").hidden = ph.sansChoix;
    $("#table-classement").closest(".table-cadre").hidden = ph.sansChoix;
    if (!ph.actif) { boite.hidden = true; return; }
    const m0 = (d.horaire || []).find((m) => m.debut && new Date(m.debut).getTime() === ph.premier?.getTime());
    const quand = ph.premier ? ph.premier.toLocaleString("fr-CA", { weekday: "long", day: "numeric", month: "long", hour: "numeric", minute: "2-digit" }) : "";
    const avant = ph.premier && Date.now() < ph.premier.getTime();
    let titre, corps;
    if (avant) {
      titre = "Premier match dans";
      corps = `<div class="rebours" data-cible="${ph.premier.getTime()}">${rebours(ph.premier)}</div>
        ${m0 ? `<p class="avant-match__match">${drapeau(m0.equipe1)} ${esc(m0.nom1)} – ${esc(m0.nom2)} ${drapeau(m0.equipe2)}<br><small>${esc(quand)}</small></p>` : ""}`;
    } else if (ph.sansChoix) {
      titre = "Le tournoi est commencé";
      corps = `<p class="avant-match__match">Les choix des participants arrivent à la prochaine mise à jour.</p>`;
    } else {
      titre = "En attente du premier point";
      corps = `<p class="avant-match__match">Le classement prendra forme au premier but ou à la première victoire d'une équipe choisie.</p>`;
    }
    const liste = ph.sansChoix ? `
      <p class="avant-match__note">Les participants et leurs choix seront dévoilés à la mise en jeu du premier match.</p>` : "";
    boite.innerHTML = `<span class="avant-match__surtitre">${esc(titre)}</span>${corps}${liste}`;
    boite.hidden = false;
  }

  function rendreClassement() {
    const d = etat.donnees;
    const { cle, sens } = etat.tri;
    const sansPoint = phaseAvant(d).sansPoint;   // IDEE-019 : sans point, pas de rang (ordre alphabétique)
    const f = norm(etat.filtre);
    let lignes = d.classement.filter((p) => !f || norm(p.participant).includes(f)
      || p.choix.some((c) => norm(c.joueur).includes(f) || c.historique.some((h) => norm(h.joueur).includes(f))));
    lignes = [...lignes].sort((a, b) => {
      const va = valeurTri(a, cle), vb = valeurTri(b, cle);
      // Par défaut, les colonnes numériques se lisent du plus grand au plus petit
      const s = (cle === "rang" || cle === "participant") ? sens : -sens;
      if (sansPoint && cle === "rang") return a.participant.localeCompare(b.participant, "fr") * sens;
      return (va < vb ? -1 : va > vb ? 1 : 0) * s || a.rang - b.rang;
    });

    document.querySelectorAll("#table-classement th[data-tri]").forEach((th) => {
      th.classList.remove("trie-asc", "trie-desc");
      if (th.dataset.tri === cle) th.classList.add(sens === 1 ? "trie-asc" : "trie-desc");
    });

    const direct = enDirect();
    $("#table-classement tbody").innerHTML = lignes.length ? lignes.map((p) => {
      const ouvert = etat.ouverts.has(p.participant);
      const dep = p.departage ? `<span class="departage">départagé au bris d'égalité (${esc(p.departage)})</span>` : "";
      const podium = p.rang <= 3 && !sansPoint ? ` podium-${p.rang}` : "";
      const nbDirect = p.choix.filter((c) => direct.has(c.pays)).length + (p.equipe && direct.has(p.equipe.code) ? 1 : 0);
      const pastille = nbDirect ? ` <span class="pastille-direct" title="${nbDirect} choix en train de jouer">En direct · ${nbDirect}</span>` : "";
      const equipe = p.equipe ? `${esc(p.equipe.nom)} <span class="pts-equipe">· ${p.pts_equipe} pts</span>` : "—";
      // Sous-ligne affichée sur téléphone : choix en direct, sinon meilleur pointeur, sinon équipe
      const sousLigne = nbDirect ? `<i class="point-direct point-direct--anime"></i>${nbDirect} choix en direct`
        : p.meilleur.points > 0 ? `${esc(p.meilleur.joueur)} · ${p.meilleur.points} pt${p.meilleur.points > 1 ? "s" : ""}`
        : p.equipe ? `${esc(p.equipe.nom)} · ${p.pts_equipe} pt${p.pts_equipe > 1 ? "s" : ""}` : "";
      return `
      <tr class="ligne-participant${podium}${ouvert ? " ouverte" : ""}" data-p="${esc(p.participant)}" tabindex="0" aria-expanded="${ouvert}">
        <td class="rang ${sansPoint ? "rang--aucun" : `rang--${p.rang}`}">${sansPoint ? '<span class="vide-tiret">—</span>' : `<span class="rang-pastille">${p.rang}</span>${p.egalite ? '<span class="egal" title="Égalité">É</span>' : ""}`}</td>
        <td><span class="nom">${esc(p.participant)}</span>${pastille}${dep}<span class="sous-ligne">${sousLigne}</span></td>
        <td class="num points">${p.points}</td>
        <td class="num chiffre opt">${p.buts}</td>
        <td class="num chiffre opt">${p.passes}</td>
        <td class="equipe opt">${equipe}</td>
        <td class="meilleur">${p.meilleur.points > 0 ? `${esc(p.meilleur.joueur)} <small>${p.meilleur.points} pts</small>` : '<span class="vide-tiret">—</span>'}</td>
        <td><span class="chevron">›</span></td>
      </tr>
      ${ouvert ? `<tr class="ligne-detail"><td colspan="8">${detail(p)}</td></tr>` : ""}`;
    }).join("") : `<tr><td colspan="8" class="vide">Aucun résultat pour « ${esc(etat.filtre)} ».</td></tr>`;
  }

  function detail(p) {
    const direct = enDirect();
    const lignesJoueurs = p.choix.map((c) => {
      const hist = c.historique.map((h) =>
        `<span class="choix__hist">↳ remplace ${esc(h.joueur)}${h.blesse ? " (blessé)" : ""} : ${h.points} pt${h.points > 1 ? "s" : ""} conservé${h.points > 1 ? "s" : ""} (avant le ${dateCourte(h.fin)})${c.note ? ` · ${esc(c.note)}` : ""}</span>`).join("");
      const absent = c.trouve ? "" : `<span class="introuvable" title="Aucune statistique trouvée pour ce nom">sans stats</span>`;
      return `
        <div class="choix${attrComparer([c.ronde], c, p.participant)}>
          <span class="choix__ronde">R${c.ronde}</span>
          <span class="choix__nom ${c.statut === "elimine" ? "elimine-texte" : ""}"><strong>${esc(c.joueur)}</strong>${rond(direct.has(c.pays))}${code(c.pays)}${absent}<span class="choix__mini">${c.buts} B · ${c.passes} A · ${c.mj} MJ</span>${hist}</span>
          <span class="choix__stat choix__stat--mj">${c.mj} <small>MJ</small></span>
          <span class="choix__stat choix__stat--b"><b>${c.buts}</b> B</span>
          <span class="choix__stat choix__stat--a"><b>${c.passes}</b> A</span>
          <span class="choix__pts">${c.points}</span>
          ${badges(c.statut, c.blesse, direct.has(c.pays))}
        </div>`;
    }).join("");
    const e = p.equipe;
    const ligneEquipe = e ? `
        <div class="choix choix--equipe">
          <span class="choix__ronde">ÉQ</span>
          <span class="choix__nom"><strong>${esc(e.nom)}</strong>${rond(direct.has(e.code))}${code(e.code)}<span class="choix__mini">${e.W} W · ${e.OTW} OTW · ${e.OTL} OTL · ${e.L} L</span></span>
          <span class="choix__stat choix__stat--mj">${e.mj} <small>MJ</small></span>
          <span class="choix__stat choix__stat--b" title="Victoires en temps réglementaire / en prolongation ou tirs de barrage"><b>${e.W}</b> W · <b>${e.OTW}</b> OTW</span>
          <span class="choix__stat choix__stat--a" title="Défaites en prolongation ou tirs de barrage / en temps réglementaire"><b>${e.OTL}</b> OTL · <b>${e.L}</b> L</span>
          <span class="choix__pts">${e.points}</span>
          ${badges(e.statut, false, direct.has(e.code))}
        </div>` : "";
    return `<div class="detail">${lignesJoueurs}${ligneEquipe}</div>`;
  }

  // ─── IDEE-049 : toucher un joueur ouvre les autres choix de sa ronde ───
  const memeJoueur = (a, b) => a.joueur === b.joueur && a.pays === b.pays;
  const rondesDe = (x) => (etat.donnees?.rondes || [])
    .filter((r) => r.joueurs.some((j) => memeJoueur(j, x) && j.choisi_par.length)).map((r) => r.ronde);
  // Termine l'attribut class et ajoute le reste ; sans données de ronde, la ligne reste non cliquable
  function attrComparer(rondes, x, participant = "") {
    const connues = rondes.filter((n) => (etat.donnees?.rondes || []).some((r) => r.ronde === n));
    if (!connues.length) return '"';
    return ` comparable" data-comparer="${esc(JSON.stringify({ rondes: connues, joueur: x.joueur, pays: x.pays, participant }))}" tabindex="0" role="button" aria-haspopup="dialog" title="Voir les autres choix de la ronde"`;
  }
  function ouvrirComparaison(brut) {
    const cible = JSON.parse(brut);
    const rondes = etat.donnees.rondes.filter((r) => cible.rondes.includes(r.ronde));
    const joues = new Map((etat.donnees.equipes || []).map((e) => [e.code, e.mj]));
    const fenetre = $("#comparaison");
    $("#titre-comparaison").textContent = rondes.map((r) => r.titre).join(" · ");
    $(".nouveautes__corps", fenetre).innerHTML = rondes.map((r) => `
      ${rondes.length > 1 ? `<h3>${esc(r.titre)}</h3>` : ""}
      <ul class="comparaison__liste">${r.joueurs.map((j) => {
        const vise = memeJoueur(j, cible);
        const note = joues.get(j.pays) ? "" : '<span class="comparaison__note">pas encore joué</span>';
        const qui = j.choisi_par.map((n) => n === cible.participant ? `<b>${esc(n)}</b>` : esc(n)).join(", ");
        return `<li class="comparaison__joueur${vise ? " comparaison__joueur--vise" : ""}"${vise ? ' aria-current="true"' : ""}>
          <span class="comparaison__nom"><strong>${esc(j.joueur)}</strong>${code(j.pays)}${j.autre ? '<span class="comparaison__note">réponse « Autre »</span>' : ""}${note}</span>
          <span class="comparaison__pts">${j.points}<small> pt${j.points > 1 ? "s" : ""}</small></span>
          <span class="comparaison__qui">${qui ? `Choisi par ${qui}` : "Choisi par personne"}</span>
        </li>`;
      }).join("")}</ul>`).join("");
    fenetre.showModal();
    $(".nouveautes__corps", fenetre).scrollTop = 0;
  }
  document.addEventListener("click", (ev) => {
    if (ev.target.closest("#fermer-comparaison") || ev.target.id === "comparaison") return $("#comparaison").close();
    const el = ev.target.closest("[data-comparer]");
    if (el) ouvrirComparaison(el.dataset.comparer);
  });
  document.addEventListener("keydown", (ev) => {
    const el = ev.target.closest?.("[data-comparer]");
    if (el && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); ouvrirComparaison(el.dataset.comparer); }
  });

  // ─── Équipes et joueurs ───
  function rendreEquipes(d) {
    const direct = enDirect();
    $("#table-equipes tbody").innerHTML = d.equipes.length ? d.equipes.map((e) => `
      <tr>
        <td><span class="eq-nom">${drapeau(e.code)}<strong>${esc(e.nom)}</strong>${rond(direct.has(e.code))}</span><span class="code"><span class="code__txt">${esc(e.code)}</span></span></td>
        <td class="num chiffre opt">${e.mj}</td><td class="num chiffre">${e.W}</td><td class="num chiffre">${e.OTW}</td>
        <td class="num chiffre">${e.OTL}</td><td class="num chiffre">${e.L}</td>
        <td class="num chiffre opt">${e.bp}</td><td class="num chiffre opt">${e.bc}</td>
        <td class="num chiffre pts-total">${e.points}</td><td class="statut">${badge(e.statut, false, direct.has(e.code))}</td>
      </tr>`).join("") : `<tr><td colspan="10" class="vide">Le tournoi n'a pas encore commencé.</td></tr>`;
  }

  function rendreJoueurs(d) {
    const direct = enDirect();
    const j = d.joueurs_repeches || [];
    $("#table-joueurs tbody").innerHTML = j.length ? j.map((x) => `
      <tr class="${attrComparer(rondesDe(x), x)}>
        <td class="${x.statut === "elimine" ? "elimine-texte" : ""}"><strong>${esc(x.joueur)}</strong>${x.trouve ? "" : ' <span class="introuvable" style="color:var(--ambre);font-size:12px">sans stats</span>'}</td>
        <td>${code(x.pays)}</td>
        <td class="num chiffre opt">${x.mj}</td><td class="num chiffre">${x.buts}</td><td class="num chiffre">${x.passes}</td>
        <td class="num chiffre pts-total">${x.points}</td>
        <td class="num chiffre opt" title="${esc(x.choisi_par.join(", "))}">${x.choisi_par.length}</td>
        <td class="statut">${badge(x.statut, x.blesse, direct.has(x.pays))}</td>
      </tr>`).join("") : `<tr><td colspan="8" class="vide">Aucun joueur.</td></tr>`;
  }

  function rendreHoraire(d) {
    const matchs = d.horaire || [];
    const jour = (m) => m.debut ? new Date(m.debut).toLocaleDateString("fr-CA", { weekday: "long", day: "numeric", month: "long" }) : "Date à confirmer";
    const groupes = [];
    matchs.forEach((m) => {
      const j = jour(m);
      if (!groupes.length || groupes[groupes.length - 1].jour !== j) groupes.push({ jour: j, matchs: [] });
      groupes[groupes.length - 1].matchs.push(m);
    });
    const ligne = (m) => {
      const st = statutMatch(m);
      const heure = m.debut ? new Date(m.debut).toLocaleTimeString("fr-CA", { hour: "2-digit", minute: "2-digit" }) : "—";
      const suffixe = m.decision === "OT" ? " (prol.)" : m.decision === "SO" ? " (t.b.)" : "";
      const centre = st === "termine" ? `<span class="score">${m.buts1} – ${m.buts2}</span><span class="score__suffixe">${suffixe}</span>`
        : st === "direct" ? '<span class="badge badge--direct">En direct</span>'
        : st === "attente" ? '<span class="horaire__attente">Résultat en attente</span>' : '<span class="horaire__vs">contre</span>';
      const gagnant = (code) => st === "termine" && ((m.buts1 > m.buts2) === (code === m.equipe1)) ? " gagnant" : "";
      const cle = `${m.ronde}|${m.equipe1}|${m.equipe2}`;
      const ouvert = st === "termine" && etat.sommaires.has(cle);
      const attributs = st === "termine"
        ? ` data-sommaire="${esc(cle)}" tabindex="0" role="button" aria-expanded="${ouvert}" title="Voir le sommaire du match"` : "";
      return `<div class="match match--${st}${st === "termine" ? " match--cliquable" : ""}${ouvert ? " ouvert" : ""}"${attributs}>
        <span class="match__heure">${heure}</span>
        <span class="match__ronde">${esc(m.ronde_nom)}</span>
        <span class="match__equipe match__equipe--1${gagnant(m.equipe1)}">${esc(m.nom1)}${code(m.equipe1)}</span>
        <span class="match__centre">${centre}</span>
        <span class="match__equipe match__equipe--2${gagnant(m.equipe2)}">${code(m.equipe2)}${esc(m.nom2)}</span>
      </div>${ouvert ? sommaire(m) : ""}`;
    };
    $("#horaire").innerHTML = groupes.length ? groupes.map((g) => `
      <h3 class="horaire__jour">${esc(g.jour)}</h3>
      <div class="horaire__groupe">${g.matchs.map(ligne).join("")}</div>`).join("")
      : '<p class="vide">L\'horaire n\'est pas encore disponible.</p>';
  }

  // IDEE-012 : sommaire d'un match (buts relevés sur la feuille de match officielle)
  const TYPES_BUT = { PP1: "avantage num.", PP2: "avantage num. (5 c. 3)", SH1: "inf. num.", SH2: "inf. num.",
    EN: "filet désert", PS: "tir de pénalité", GWS: "but gagnant (t.b.)" };
  function periode(temps) {
    const [mn, sec] = (temps || "").split(":").map(Number);
    if (Number.isNaN(mn)) return { libelle: "", horloge: temps || "" };
    const p = Math.min(Math.floor(mn / 20) + 1, 4);
    const reste = mn - (p - 1) * 20;
    const libelle = p === 4 ? "Prol." : `${p}${p === 1 ? "re" : "e"}`;
    return { libelle, horloge: `${reste}:${String(sec || 0).padStart(2, "0")}` };
  }
  function sommaire(m) {
    if (!m.sommaire || !m.sommaire.length) {
      return '<div class="sommaire"><p class="sommaire__vide">Sommaire à venir : la feuille de match n\'a pas encore été traitée.</p></div>';
    }
    const joueur = (j) => j ? `<span class="${j.repeche ? "repeche" : ""}">${esc(j.nom)}</span>` : "";
    const lignes = m.sommaire.map((b) => {
      const t = periode(b.temps);
      const passes = b.passes.length ? `<span class="but__passes">Passes : ${b.passes.map(joueur).join(", ")}</span>` : '<span class="but__passes">Sans passe</span>';
      const type = TYPES_BUT[b.type] ? `<span class="but__type">${TYPES_BUT[b.type]}</span>` : "";
      return `<li class="but">
        <span class="but__temps"><b>${t.libelle}</b> ${esc(t.horloge)}</span>
        ${code(b.equipe)}
        <span class="but__detail"><span class="but__buteur">${joueur(b.buteur)}</span>${type}${passes}</span>
      </li>`;
    }).join("");
    return `<div class="sommaire"><ol class="sommaire__liste">${lignes}</ol>
      <p class="sommaire__legende"><span class="repeche">En rouge</span> : joueurs repêchés dans le pool.</p></div>`;
  }

  // ─── IDEE-006 : Hall of Fame ───
  // Podium et Trash Bowl de chaque édition (la plus récente en premier), puis le tableau des médailles.
  // Chaque carte prend le logo et les couleurs de son édition ; icônes : sprite #ic-… dans index.html.
  const nombre = (n) => Number(n).toLocaleString("fr-CA");
  const NOMS_MEDAILLES = { or: "Médaille d'or", argent: "Médaille d'argent", bronze: "Médaille de bronze", trash: "Trash Bowl" };
  const icone = (k, cl = "") => `<svg class="ic-hof ${cl}" viewBox="0 0 32 32" role="img" aria-label="${NOMS_MEDAILLES[k]}"><title>${NOMS_MEDAILLES[k]}</title><use href="#ic-${k}"/></svg>`;
  // Chemin relatif à app.js : les logos se trouvent aussi depuis la page /test/
  const image = (chemin) => {
    if (window.POOL_IMAGES?.[chemin]) return window.POOL_IMAGES[chemin];
    try { return new URL(chemin, BASE_SITE).href; } catch { return chemin; }
  };
  const couleur = (c) => (/^#[0-9a-f]{3,8}$/i.test(c || "") ? c : "");
  function rendreHof(d) {
    const hof = d.hof;
    document.querySelectorAll('[data-onglet="hof"]').forEach((b) => (b.hidden = !hof));
    if (!hof) return;
    const editions = hof.editions.map((e) => {
      const podium = e.classement.filter((l) => l.medaille).map((l) => `
        <li class="hof__ligne hof__ligne--${l.medaille}">
          ${icone(l.medaille, "ic-hof--grand")}
          <span class="hof__nom">${esc(l.nom)}</span>
          <span class="hof__pts">${nombre(l.points)}<small> pts</small></span>
        </li>`).join("");
      const derniers = e.classement.filter((l) => l.trash_bowl);
      const trash = derniers.length ? `
        <li class="hof__ligne hof__ligne--trash">
          ${icone("trash", "ic-hof--grand")}
          <span class="hof__qui"><span class="hof__etiquette">Trash Bowl${derniers.length > 1 ? " · partagé" : ""}</span>
            <span class="hof__nom">${derniers.map((l) => esc(l.nom)).join('<span class="hof__et">et</span>')}</span></span>
          <span class="hof__pts">${nombre(derniers[0].points)}<small> pts</small></span>
        </li>` : "";
      const complet = e.classement.map((l) => `<tr${l.medaille ? ` class="hof__cl--${l.medaille}"` : ""}>
        <td class="num">${l.rang}</td><td>${esc(l.nom)}</td><td class="num">${nombre(l.points)}</td></tr>`).join("");
      const c = e.couleurs || {};
      const style = [["--ed-fond1", c.fond1], ["--ed-fond2", c.fond2], ["--ed-accent", c.accent]]
        .filter(([, v]) => couleur(v)).map(([k, v]) => `${k}:${v}`).join(";");
      return `
      <article class="hof__edition" style="${style}">
        <header class="hof__entete hof__entete--banniere">
          ${e.embleme || e.logo ? `<img class="hof__logo${e.embleme ? " hof__logo--embleme" : ""}" src="${esc(image(e.embleme || e.logo))}" alt="Emblème du Mondial junior ${esc(e.annee)}" loading="lazy">` : ""}
          <span class="hof__titre-ed">
            <span class="hof__annee">${esc(e.annee)}</span>
            <span class="hof__surtitre">Pool du</span>
            <span class="hof__nom-tournoi">Championnat mondial junior</span>
            ${e.pays ? `<span class="hof__pays">${esc(e.pays)}</span>` : ""}
            <span class="hof__villes">${esc(e.villes || e.lieu)}</span>
            <small class="hof__participants">${e.participants} participants</small>
          </span>
        </header>
        <ol class="hof__podium">${podium}${trash}</ol>
        <details class="hof__complet"><summary>Classement complet</summary>
          <table class="hof__table-complet">${complet}</table>
          ${e.source ? `<p class="hof__source">Source : ${esc(e.source)}</p>` : ""}
        </details>
      </article>`;
    }).join("");
    const cellule = (n, k) => `<td class="num hof__compte">${n ? `<span class="hof__pastille">${icone(k)}${n > 1 ? `<b>×${n}</b>` : ""}</span>` : '<span class="hof__zero">·</span>'}</td>`;
    const tableau = hof.medailles.map((t) => `
      <tr${t.or + t.argent + t.bronze ? "" : ' class="hof__sans"'}>
        <td class="num">${t.rang ?? ""}</td>
        <td><span class="hof__nom">${esc(t.nom)}</span>${(t.recompenses || []).length ? `<span class="hof__annees">${t.recompenses
          .map((r) => `<span class="hof__annee-rec">${icone(r.type, "ic-hof--mini")}${esc(r.annee)}</span>`).join("")}</span>` : ""}</td>
        ${cellule(t.or, "or")}${cellule(t.argent, "argent")}${cellule(t.bronze, "bronze")}${cellule(t.trash_bowl, "trash")}
      </tr>`).join("");
    $("#hof").innerHTML = `
      <h2 class="hof__titre">Hall of Fame</h2>
      <p class="hof__intro">Les podiums et le Trash Bowl (dernière place) de chaque édition du pool. L'édition en cours s'y ajoute après la finale, une fois le podium validé par l'administrateur.</p>
      <div class="hof__editions">${editions}</div>
      <h2 class="hof__titre">Tableau des médailles</h2>
      <p class="hof__intro">Classé par or, puis argent, puis bronze. Chaque participant apparaît sous son nom actuel, peu importe le surnom utilisé cette année-là.</p>
      <div class="table-cadre">
        <table class="table hof__tableau">
          <thead><tr><th class="num">#</th><th>Participant</th>
            <th class="num">${icone("or", "ic-hof--entete")}</th><th class="num">${icone("argent", "ic-hof--entete")}</th>
            <th class="num">${icone("bronze", "ic-hof--entete")}</th><th class="num">${icone("trash", "ic-hof--entete")}</th></tr></thead>
          <tbody>${tableau}</tbody>
        </table>
      </div>`;
  }

  function rendrePied(d) {
    const b = d.bareme;
    $("#pied").innerHTML = `
      <strong>Barème</strong> — But ${b.but} pt · Passe ${b.passe} pt · Équipe : victoire ${b.W} pts, victoire en prol./TB ${b.OTW} pts,
      défaite en prol./TB ${b.OTL} pt, défaite ${b.L} pt (ronde préliminaire et éliminatoire).<br>
      <strong>Égalités</strong> — Pendant le tournoi, les participants à égalité de points partagent le même rang. À la fin du tournoi, le bris d'égalité est le meilleur classement final de l'équipe nationale choisie ; si l'égalité persiste, la position est partagée.<br>
      <span class="mention">Pool amical, non affilié à l'IIHF. Logo © IIHF.</span>
      ${d.version ? ` · <button type="button" class="lien-version" id="ouvrir-nouveautes" title="Voir les nouveautés">v${esc(d.version)}</button>` : ""}
      ${installee() ? "" : ` · <button type="button" class="lien-version" id="ouvrir-installer">Installer l'application</button>`}`;
  }

  // ─── Interactions ───
  document.addEventListener("click", (ev) => {
    const th = ev.target.closest("#table-classement th[data-tri]");
    if (th) {
      const cle = th.dataset.tri;
      etat.tri = { cle, sens: etat.tri.cle === cle ? -etat.tri.sens : 1 };
      return rendreClassement();
    }
    const tr = ev.target.closest(".ligne-participant");
    if (tr) basculer(tr.dataset.p);
    const match = ev.target.closest("[data-sommaire]");
    if (match) basculerSommaire(match.dataset.sommaire);
    const onglet = ev.target.closest("[data-onglet]");
    if (onglet) {
      ouvrirOnglet(onglet.dataset.onglet);
    }
  });
  document.addEventListener("keydown", (ev) => {
    const tr = ev.target.closest?.(".ligne-participant");
    if (tr && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); basculer(tr.dataset.p); }
    const match = ev.target.closest?.("[data-sommaire]");
    if (match && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); basculerSommaire(match.dataset.sommaire); }
  });
  // IDEE-014 : onglets du haut (ordinateur) et barre du bas (téléphone) restent synchronisés
  function ouvrirOnglet(nom) {
    document.querySelectorAll(".onglets [data-onglet], .nav-bas [data-onglet]").forEach((b) => b.setAttribute("aria-selected", b.dataset.onglet === nom));
    document.querySelectorAll(".panneau").forEach((p) => (p.hidden = p.id !== `panneau-${nom}`));
    if (window.matchMedia("(max-width: 760px)").matches) window.scrollTo({ top: 0, behavior: "smooth" });
  }
  function basculerSommaire(cle) {
    etat.sommaires.has(cle) ? etat.sommaires.delete(cle) : etat.sommaires.add(cle);
    rendreHoraire(etat.donnees);
  }
  function basculer(nom) {
    etat.ouverts.has(nom) ? etat.ouverts.delete(nom) : etat.ouverts.add(nom);
    rendreClassement();
  }
  // IDEE-022 : sur téléphone, toucher les voyants affiche leur détail
  $("#sources").addEventListener("click", () => $("#sources").classList.toggle("deplie"));
  $("#recherche").addEventListener("input", (ev) => { etat.filtre = ev.target.value; rendreClassement(); });
  $("#tout-deplier").addEventListener("click", (ev) => {
    const tous = etat.donnees.classement.map((p) => p.participant);
    const toutOuvert = tous.every((n) => etat.ouverts.has(n));
    etat.ouverts = toutOuvert ? new Set() : new Set(tous);
    ev.target.textContent = toutOuvert ? "Tout déplier" : "Tout replier";
    rendreClassement();
  });

  // ─── Nouveautés (changelog public) ───
  async function ouvrirNouveautes() {
    const fenetre = $("#nouveautes");
    try {
      const { versions } = window.POOL_CHANGELOG || await (await fetch(`${URL_CHANGELOG}?t=${Date.now()}`, { cache: "no-store" })).json();
      const [derniere, ...anciennes] = versions;
      const sections = (v) => Object.entries(v.sections || {}).map(([cat, items]) =>
        `<h4>${esc(cat)}</h4><ul>${items.map((i) => `<li>${esc(i)}</li>`).join("")}</ul>`).join("");
      $(".nouveautes__corps", fenetre).innerHTML = derniere ? `
        <p class="nouveautes__version">Version ${esc(derniere.version)} · ${dateCourte(derniere.date)} ${derniere.date.slice(0, 4)}</p>
        <ul class="nouveautes__liste">${derniere.nouveautes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul>
        <details><summary>Détail de la version ${esc(derniere.version)}</summary>${sections(derniere)}</details>
        ${anciennes.length ? `<h3>Versions précédentes</h3>` : ""}
        ${anciennes.map((v) => `<details><summary>Version ${esc(v.version)} · ${dateCourte(v.date)} ${v.date.slice(0, 4)}</summary>
          <ul class="nouveautes__liste">${v.nouveautes.map((n) => `<li>${esc(n)}</li>`).join("")}</ul>${sections(v)}</details>`).join("")}`
        : "<p>Aucune version publiée.</p>";
    } catch (e) {
      $(".nouveautes__corps", fenetre).innerHTML = "<p>Les nouveautés sont indisponibles pour le moment.</p>";
    }
    fenetre.showModal();
  }
  document.addEventListener("click", (ev) => {
    if (ev.target.closest("#ouvrir-nouveautes")) ouvrirNouveautes();
    if (ev.target.closest("#fermer-nouveautes") || ev.target.id === "nouveautes") $("#nouveautes").close();
  });

  // ─── IDEE-032 : application installable ───
  // Bandeau proposé une seule fois (mémorisé dans le navigateur), refermable ; le lien
  // « Installer l'application » du bas de page le rouvre au besoin.
  const estIOS = /iphone|ipad|ipod/i.test(navigator.userAgent) ||
    (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  // Événement beforeinstallprompt (Chrome, Edge, Samsung Internet) ; capté tôt dans <head>
  // (window.__invite) au cas où il arrive avant le chargement de ce script.
  let invite = window.__invite || null;
  const estMobile = /android|mobi/i.test(navigator.userAgent) || estIOS;
  // IDEE-034 : navigateur intégré de Messenger, Facebook ou Instagram (installation impossible)
  const estIntegre = /FBAN|FBAV|FB_IAB|FBIOS|Messenger|Instagram/i.test(navigator.userAgent);
  // page de test : son propre guide (/test/installer/). Aperçu (about:srcdoc) : adresse inutilisable, chemin simple.
  const guide = (() => { try { return new URL("installer/", location.href).href; } catch { return "installer/"; } })();
  const lienGuide = ` <a class="installer__guide" href="${guide}">Guide illustré</a>`;
  function versChrome() {
    return "intent://" + location.host + location.pathname + location.search +
      "#Intent;scheme=https;package=com.android.chrome;S.browser_fallback_url=" + encodeURIComponent(location.href) + ";end";
  }
  function installee() {
    return window.matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
  }
  function montrerInstaller() {
    const b = $("#installer");
    if (!b || installee()) return;
    const aide = $("#installer-aide"), go = $("#installer-go");
    go.textContent = "Installer";
    go.dataset.action = "installer";
    if (estIntegre && !estIOS) {
      aide.innerHTML = "Messenger bloque l'installation : ouvrez d'abord le pool dans Chrome." + lienGuide;
      go.textContent = "Ouvrir dans Chrome";
      go.dataset.action = "chrome";
      go.hidden = false;
    } else if (estIntegre) {
      aide.innerHTML = "Messenger bloque l'installation. Touchez <b>•••</b> en haut à droite, puis <b>« Ouvrir dans Safari »</b>." + lienGuide;
      go.hidden = true;
    } else if (invite) {
      aide.textContent = "Le pool en un geste, depuis votre écran d'accueil.";
      go.hidden = false;
    } else if (estIOS) {
      aide.innerHTML = "Touchez <b>Partager</b> <svg class=\"installer__ios\" viewBox=\"0 0 24 24\" aria-hidden=\"true\"><path d=\"M12 3v12M7.5 7.5L12 3l4.5 4.5M7 11H5v10h14V11h-2\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\" stroke-linecap=\"round\" stroke-linejoin=\"round\"/></svg> puis <b>« Sur l'écran d'accueil »</b>." + lienGuide;
      go.hidden = true;
    } else if (/android/i.test(navigator.userAgent)) {
      aide.innerHTML = "Touchez le menu <b>⋮</b> du navigateur, puis <b>« Installer l'application »</b> ou <b>« Ajouter à l'écran d'accueil »</b>." + lienGuide;
      go.hidden = true;
    } else {
      aide.innerHTML = "Dans le menu du navigateur, choisissez <b>« Installer l'application »</b> ou <b>« Ajouter à l'écran d'accueil »</b>.";
      go.hidden = true;
    }
    b.classList.toggle("installer--large", go.dataset.action === "chrome"); // bouton long : sous le texte
    b.hidden = false;
  }
  // IDEE-042 : « × » cache la carte pour cette visite seulement ; elle revient tant que l'app n'est pas installée
  function fermerInstaller() { const b = $("#installer"); if (b) b.hidden = true; }
  window.addEventListener("beforeinstallprompt", (ev) => {
    ev.preventDefault();
    invite = ev;
    const b = $("#installer");
    if (b && (!b.hidden || !estMobile)) montrerInstaller(); // carte ouverte : passer au bouton « Installer »
  });
  window.addEventListener("appinstalled", () => { fermerInstaller(); etat.donnees && rendreTout(); });
  // IDEE-042 : sur téléphone, la carte s'affiche à chaque visite tant que l'app n'est pas installée, même si le
  // navigateur n'a pas (encore) signalé l'installation : mode d'emploi, puis bouton « Installer » dès que possible.
  // Sur ordinateur : seulement quand le navigateur propose l'installation.
  if (estMobile || estIntegre) montrerInstaller();
  else if (invite) montrerInstaller();
  document.addEventListener("click", async (ev) => {
    if (ev.target.closest("#ouvrir-installer")) {
      ouvrirOnglet("classement");
      montrerInstaller();
      $("#installer")?.scrollIntoView({ behavior: "smooth", block: "center" });
    }
    if (ev.target.closest("#installer-x")) fermerInstaller();
    if (ev.target.closest("#installer-go") && ev.target.closest("#installer-go").dataset.action === "chrome") {
      location.href = versChrome();
      return;
    }
    if (ev.target.closest("#installer-go") && invite) {
      invite.prompt();
      const choix = await invite.userChoice.catch(() => null);
      invite = null;
      if (choix && choix.outcome === "accepted") fermerInstaller();
      else montrerInstaller();   // refusé : la carte reste, avec le mode d'emploi
    }
  });
  // Service worker : nécessaire à l'installation ; « réseau d'abord » (voir sw.js).
  // Un seul service worker, à la racine du site (à côté d'app.js) : il couvre aussi /test/.
  const scriptApp = document.querySelector('script[src*="app.js"]');
  if ("serviceWorker" in navigator && scriptApp && location.protocol === "https:") {
    navigator.serviceWorker.register(new URL("sw.js", scriptApp.src)).catch(() => {});
  }

  charger();
  setInterval(charger, RAFRAICHIR_MS);
  // Chaque minute : âge de la mise à jour et indicateurs « En direct » (calculés d'après l'heure)
  setInterval(() => etat.donnees && rendreTout(), 60 * 1000);
  // Compte à rebours : les secondes défilent ; à la mise en jeu, la carte se met à jour.
  setInterval(() => {
    const r = document.querySelector(".rebours[data-cible]");
    if (!r || r.closest("[hidden]")) return;
    const cible = Number(r.dataset.cible);
    if (Date.now() >= cible) { etat.donnees && rendreTout(); return; }
    r.innerHTML = rebours(cible);
  }, 1000);
})();
