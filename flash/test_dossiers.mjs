// Tests des dossiers de la voie rapide (perps-flash) : on charge le vrai worker.js, on y ajoute un export, on rejoue des scénarios.
// Lancer : node flash/test_dossiers.mjs   (ou : node flash/test_dossiers.mjs chemin/vers/un/autre/worker.js)
import fs from "node:fs";
import path from "node:path";
import os from "node:os";
const SRC = process.argv[2] || new URL("./worker.js", import.meta.url).pathname;
const TMP = path.join(os.tmpdir(), "wtest"); fs.mkdirSync(TMP, { recursive: true });
const f = path.join(TMP, "worker_test.mjs");
fs.writeFileSync(f, fs.readFileSync(SRC, "utf8") + "\nexport {dosApply,dosTidy,dosCat};\n");
const { dosApply, dosTidy, dosCat } = await import(f + "?v=" + Date.now());

let ok = 0, ko = 0;
const T = (nom, cond, info) => { if (cond) { ok++; console.log("PASS", nom); } else { ko++; console.log("FAIL", nom, info === undefined ? "" : JSON.stringify(info)); } };
const H = 3600e3, J = 864e5;
const NOW = Date.UTC(2026, 11, 7, 23, 0, 0);
const mk = (s, src, head, o = {}) => ({ id: o.id || ("t-" + Math.random().toString(36).slice(2)), s, also: o.also || [], coin: "xyz:" + s, src, t: o.t ?? NOW, head, url: o.url || "https://exemple.test/" + Math.random().toString(36).slice(2), lvl: 2, dc: dosCat(head), off: !!o.off, press: !!o.press });
const closedTsla = (t = NOW - 2 * H) => ({ id: "TSLA-merger-2026-11-13", k: "merger", ss: ["TSLA"], title: "Tesla et SpaceX", st: "closed", conf: true, open: NOW - 30 * J, last: t, closed: t, ev: [{ t, head: "8-K", src: "SEC", url: "https://sec.test/8k", lvl: 3, off: true }], srcs: ["SEC"] });
const dos = (...d) => ({ items: [], dos: d, seen: [], cand: {} });

// 0) les titres choisis tombent bien dans la catégorie « merger »
const hEnd = "Tesla terminates SpaceX merger talks, special committee dissolved";
const hAft1 = "Tesla shares slide as SpaceX merger hopes fade";
const hAft2 = "What the failed SpaceX merger means for Tesla investors";
T("catégorie fin merger", dosCat(hEnd)?.k === "merger" && dosCat(hEnd)?.end === true, dosCat(hEnd));
T("catégorie commentaire merger (non-fin)", dosCat(hAft1)?.k === "merger" && !dosCat(hAft1)?.end, dosCat(hAft1));
T("catégorie commentaire 2 merger (non-fin)", dosCat(hAft2)?.k === "merger" && !dosCat(hAft2)?.end, dosCat(hAft2));

// S1) une fin de plus après la clôture : rangée dans le dossier clos, aucun doublon
{ const O = dos(closedTsla());
  dosApply(O, mk("TSLA", "StockTwits", hEnd), NOW);
  dosApply(O, mk("TSLA", "Yahoo Finance", hEnd + " (2)"), NOW);
  const sec = { ...mk("TSLA", "SEC", "8-K : fin d'un accord", { off: true }), dc: { k: "*", end: true, only: true } };
  dosApply(O, sec, NOW);
  T("S1 un seul dossier", O.dos.length === 1, O.dos.map(d => d.id));
  T("S1 reste clos", O.dos[0].st === "closed");
  T("S1 événements ajoutés", O.dos[0].ev.length === 4, O.dos[0].ev.length); }

// S2) commentaires non officiels dans les 3 jours : pas de nouveau dossier, même avec 2 sources
{ const O = dos(closedTsla());
  dosApply(O, mk("TSLA", "StockTwits", hAft1), NOW);
  dosApply(O, mk("TSLA", "Yahoo Finance", hAft2), NOW + H);
  T("S2 pas de doublon", O.dos.length === 1, O.dos.map(d => d.id));
  T("S2 aucun candidat en attente", Object.keys(O.cand || {}).length === 0, O.cand);
  T("S2 toujours clos", O.dos[0].st === "closed"); }

// S2b) même chose avec une source de confiance (Reuters) non officielle
{ const O = dos(closedTsla());
  dosApply(O, mk("TSLA", "Reuters", hAft2, { press: true }), NOW);
  T("S2b Reuters rangé dans le dossier clos", O.dos.length === 1 && O.dos[0].ev.length === 2, O.dos.map(d => d.id)); }

// S3) au-delà de 3 jours : deux sources différentes rouvrent un dossier, identifiant unique
{ const O = dos(closedTsla(NOW - 4 * J));
  const n = NOW;
  dosApply(O, mk("TSLA", "StockTwits", hAft1), n);
  T("S3 une seule source : en attente", O.dos.length === 1 && Object.keys(O.cand).length === 1);
  dosApply(O, mk("TSLA", "Yahoo Finance", hAft2), n + H);
  T("S3 deux sources : nouveau dossier ouvert", O.dos.length === 2 && O.dos[0].st === "open" && O.dos[0].conf === false, O.dos.map(d => d.id + ":" + d.st));
  T("S3 identifiants uniques", new Set(O.dos.map(d => d.id)).size === O.dos.length, O.dos.map(d => d.id)); }

// S4) un document officiel qui n'est pas une fin, juste après la clôture : ouvre un nouveau dossier (comportement inchangé)
{ const O = dos(closedTsla());
  dosApply(O, mk("TSLA", "SEC", "425 : prospectus de fusion", { off: true }), NOW);
  T("S4 document officiel = nouveau dossier ouvert", O.dos.length === 2 && O.dos[0].st === "open" && O.dos[0].conf === true, O.dos.map(d => d.id + ":" + d.st)); }

// S5) sans dossier : deux sources annoncent une fin → dossier clos (et non ouvert)
{ const O = dos();
  const h = "Salesforce terminates merger agreement with Informatica";
  dosApply(O, mk("AMD", "Yahoo Finance", h), NOW);
  T("S5 une source : rien", O.dos.length === 0);
  dosApply(O, mk("AMD", "Seeking Alpha", h + " - update"), NOW + H);
  T("S5 deux sources : dossier clos non confirmé", O.dos.length === 1 && O.dos[0].st === "closed" && O.dos[0].conf === false && !!O.dos[0].closed, O.dos); }

// S6) régression : dossier ouvert qui reçoit des nouvelles, se ferme sur document officiel, se réveille quand il dort
{ const ouvert = { id: "NVDA-export-2026-11-16", k: "export", ss: ["NVDA"], title: "export", st: "open", conf: true, open: NOW - 20 * J, last: NOW - 20 * J, ev: [], srcs: ["Reuters"] };
  const O = dos(ouvert);
  dosApply(O, mk("NVDA", "Reuters", "Nvidia faces new export curbs on China chips"), NOW);
  T("S6 nouvelle ajoutée au dossier ouvert", O.dos.length === 1 && O.dos[0].ev.length === 1, O.dos.length);
  dosApply(O, { ...mk("NVDA", "Reuters", "US lifts export curbs on Nvidia chips"), }, NOW + H);
  T("S6 fin par source de confiance : clos", O.dos[0].st === "closed", O.dos[0].st);
  const dorm = { ...ouvert, id: "AMD-export-2026-11-19", ss: ["AMD"], st: "dormant", last: NOW - 70 * J };
  const O2 = dos(dorm);
  dosApply(O2, mk("AMD", "Reuters", "AMD export licence delayed again"), NOW);
  T("S6 dossier en sommeil réveillé", O2.dos.length === 1 && O2.dos[0].st === "open", O2.dos[0].st); }

// S7) identifiants : deux ouvertures le même jour pour le même couple (actif, catégorie) ne se télescopent pas
{ const O = dos();
  const a = mk("COIN", "SEC", "SC 13D : activiste", { off: true, t: NOW }); a.dc = { k: "activist", end: false };
  dosApply(O, a, NOW);
  O.dos[0].st = "closed"; O.dos[0].closed = NOW - 20 * J; // ancien, hors fenêtre
  const b = mk("COIN", "SEC", "SC 13D : activiste (2)", { off: true, t: NOW }); b.dc = { k: "activist", end: false };
  dosApply(O, b, NOW);
  T("S7 deux dossiers, identifiants distincts", O.dos.length === 2 && O.dos[0].id !== O.dos[1].id, O.dos.map(d => d.id)); }

// S8) dosTidy : un dossier clos disparaît après 14 jours, un dossier ouvert inactif passe en sommeil après 60 jours
{ const o = { id: "A", k: "merger", ss: ["AAPL"], st: "open", last: NOW - 61 * J, ev: [], srcs: [] };
  const c = { id: "B", k: "merger", ss: ["MSFT"], st: "closed", last: NOW - 15 * J, closed: NOW - 15 * J, ev: [], srcs: [] };
  const O = dos(o, c); dosTidy(O, NOW);
  T("S8 sommeil et purge", O.dos.length === 1 && O.dos[0].st === "dormant", O.dos.map(d => d.id + ":" + d.st)); }

console.log(`\n${ok} réussis, ${ko} échecs`);
process.exit(ko ? 1 : 0);
