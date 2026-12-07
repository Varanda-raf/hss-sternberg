import { construireBlocs, TRACES_SYMBOLES } from "./trials.js?v=5.5";

const DUREES = { fixation: 500, element: 1200, attente: 2000, signalAvertissement: 250, limite: 4000 };
const DUREE_RETOUR_ENTRAINEMENT = 1200;
const DUREE_TRANSITION_ENTRAINEMENT = 3000;
const LIMITE_SESSION = 10 * 60 * 1000;
const VERSION_PROTOCOLE = 5;
const ADRESSE_COLLECTEUR = "https://collecte-sternberg-hss.notablesloth16.chatgpt.site/api/results";
const LIBELLES = { digits: "Symboles familiers (chiffres)", symbols: "Symboles abstraits" };
const SVG = "http://www.w3.org/2000/svg";
const SEPARATEUR_CSV = ";";
const COLONNES = [
  "trial", "trial_phase", "set_size", "sequence", "probe", "target_present",
  "response", "correct", "rt_ms", "focus_lost", "response_input", "block",
  "stimulus_type", "session_id", "session_type", "protocol_version", "mode",
  "session_status", "session_duration_ms", "viewport_width", "viewport_height", "browser",
];

const intro = document.querySelector("#intro");
const formulaireTest = document.querySelector("#test-form");
const choixTest = [...formulaireTest.querySelectorAll("button")];
const champsParticipant = document.querySelector("#participant-fields");
const nomParticipant = document.querySelector("#participant-name");
const courrielParticipant = document.querySelector("#participant-email");
const tache = document.querySelector("#task");
const compteurEssais = document.querySelector("#trial-counter");
const progression = document.querySelector("#progress");
const phase = document.querySelector("#phase");
const stimulus = document.querySelector("#stimulus");
const boutonsReponse = document.querySelector("#response-buttons");
const choixReponse = [...boutonsReponse.querySelectorAll("button")];
const resultat = document.querySelector("#result");
const titreResultat = document.querySelector("#result-title");
const resumeResultat = document.querySelector("#result-summary");
const consignesTelechargement = document.querySelector("#download-instructions");
const telecharger = document.querySelector("#download");
const recommencer = document.querySelector("#restart");
const etatEnvoi = document.querySelector("#save-status");
const reessayerEnvoi = document.querySelector("#retry-save");

const hotesLocaux = ["localhost", "127.0.0.1", "[::1]"];
const mode = hotesLocaux.includes(window.location.hostname) ? "presentiel" : "distance";
const typeSession = new URLSearchParams(window.location.search).get("pilot") === "1" ? "pilot" : "study";
const cleInvitation = new URLSearchParams(window.location.hash.slice(1)).get("collecte") ?? "";
const collecteAutomatique = /^[A-Za-z0-9_-]{43}$/.test(cleInvitation);
let session = null;
let perteFocus = false;

document.querySelector("#pilot-note").hidden = typeSession !== "pilot";
document.querySelector("#study-note").hidden = !collecteAutomatique || typeSession !== "study";
document.querySelector("#collection-note").hidden = !collecteAutomatique;
champsParticipant.hidden = champsParticipant.disabled = !collecteAutomatique;
if (collecteAutomatique) consignesTelechargement.textContent = "Vous pouvez télécharger une copie du CSV.";

function afficher(libelle, element) {
  phase.textContent = libelle;
  const dessin = TRACES_SYMBOLES[element];
  if (!dessin) {
    stimulus.removeAttribute("aria-label");
    stimulus.textContent = element;
    return;
  }

  stimulus.setAttribute("aria-label", "Symbole abstrait " + Number(element.slice(1)));
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "0 0 32 32");
  svg.setAttribute("aria-hidden", "true");
  const trace = document.createElementNS(SVG, "path");
  trace.setAttribute("d", dessin);
  trace.setAttribute("fill", "none");
  trace.setAttribute("stroke", "currentColor");
  trace.setAttribute("stroke-width", "2.4");
  trace.setAttribute("stroke-linecap", "round");
  trace.setAttribute("stroke-linejoin", "round");
  svg.append(trace);
  stimulus.replaceChildren(svg);
}

function tempsEcoule() {
  return Math.max(performance.now() - session.debutChronometre, Date.now() - session.debutHorloge);
}

function verifierLimite() {
  if (session?.statut === "running" && tempsEcoule() >= LIMITE_SESSION) session.controleur.abort();
}

async function attendre(programmer, annuler, signal) {
  verifierLimite();
  signal.throwIfAborted();
  await new Promise((resoudre, rejeter) => {
    const identifiantMinuterie = programmer(() => {
      signal.removeEventListener("abort", interrompre);
      resoudre();
    });
    function interrompre() {
      annuler(identifiantMinuterie);
      rejeter(signal.reason);
    }
    signal.addEventListener("abort", interrompre, { once: true });
  });
  verifierLimite();
  signal.throwIfAborted();
}

async function afficherPendant(libelle, element, duree, signal) {
  await attendre(requestAnimationFrame, cancelAnimationFrame, signal);
  afficher(libelle, element);
  await attendre(rappel => setTimeout(rappel, duree), clearTimeout, signal);
}

async function attendreReponse(cible, signal) {
  await attendre(requestAnimationFrame, cancelAnimationFrame, signal);
  afficher("Faisait-il partie de la série ?", cible);
  const debut = performance.now();

  return new Promise((resoudre, rejeter) => {
    const ecouteurs = new AbortController();
    const minuterieReponse = setTimeout(() => terminer("timeout"), DUREES.limite);
    let typePointeur = "";

    function nettoyer() {
      clearTimeout(minuterieReponse);
      signal.removeEventListener("abort", interrompre);
      ecouteurs.abort();
      choixReponse.forEach(bouton => { bouton.disabled = true; });
    }

    function interrompre() {
      nettoyer();
      rejeter(signal.reason);
    }

    function terminer(reponse, tempsMs = "", entree = "") {
      verifierLimite();
      if (signal.aborted) return;
      nettoyer();
      resoudre({ reponse, tempsMs, entree });
    }

    signal.addEventListener("abort", interrompre, { once: true });
    boutonsReponse.addEventListener("pointerdown", evenement => {
      typePointeur = evenement.pointerType;
    }, { signal: ecouteurs.signal });
    boutonsReponse.addEventListener("click", evenement => {
      const bouton = evenement.target.closest("button");
      if (!bouton || bouton.disabled) return;
      const tempsMs = performance.now() - debut;
      if (tempsMs >= DUREES.limite) {
        terminer("timeout");
        return;
      }
      const entree = evenement.detail === 0 ? "keyboard" : evenement.pointerType || typePointeur || "unknown";
      terminer(bouton.value, Number(tempsMs.toFixed(1)), entree);
    }, { signal: ecouteurs.signal });
    choixReponse.forEach(bouton => { bouton.disabled = false; });
  });
}

function marquerPerteFocus() {
  if (session && !tache.hidden) perteFocus = true;
}

window.addEventListener("blur", marquerPerteFocus);
document.addEventListener("visibilitychange", () => {
  if (document.hidden) marquerPerteFocus();
  verifierLimite();
});
window.addEventListener("pageshow", verifierLimite);

async function executerEssai(essai, bloc, signal) {
  perteFocus = document.hidden || !document.hasFocus();
  await afficherPendant("Fixez la croix", "+", DUREES.fixation, signal);
  for (const element of essai.sequence) await afficherPendant("Mémorisez", element, DUREES.element, signal);
  await afficherPendant("", "", DUREES.attente, signal);
  await afficherPendant("", "●", DUREES.signalAvertissement, signal);
  const { reponse, tempsMs, entree } = await attendreReponse(essai.probe, signal);
  return {
    trial_phase: bloc.phase,
    block: bloc.number,
    trial: session.lignes.length + 1,
    set_size: essai.sequence.length,
    sequence: essai.sequence.join(" "),
    probe: essai.probe,
    target_present: essai.targetPresent,
    response: reponse,
    correct: reponse === (essai.targetPresent ? "oui" : "non"),
    rt_ms: tempsMs,
    response_input: entree,
    focus_lost: perteFocus,
    viewport_width: window.innerWidth,
    viewport_height: window.innerHeight,
    browser: navigator.userAgent,
  };
}

async function executerBlocs(blocs, signal) {
  let termines = 0;
  for (const bloc of blocs) {
    for (const [indice, essai] of bloc.trials.entries()) {
      const entrainement = bloc.phase === "practice";
      compteurEssais.textContent = entrainement
        ? `Entraînement ${indice + 1} / ${bloc.trials.length}`
        : `Test ${termines + 1} / ${progression.max}`;
      const ligne = await executerEssai(essai, bloc, signal);
      session.lignes.push(ligne);
      if (entrainement) {
        let retour = ligne.correct ? "Bonne réponse." : "Réponse incorrecte.";
        if (ligne.response === "timeout") retour = "Temps de réponse écoulé.";
        const bonneReponse = ligne.target_present ? "Il fallait répondre « Oui »." : "Il fallait répondre « Non ».";
        await afficherPendant(`${retour} ${bonneReponse}`, "", DUREE_RETOUR_ENTRAINEMENT, signal);
      } else {
        termines += 1;
        progression.value = termines;
      }
    }
    if (bloc.phase === "practice") {
      await afficherPendant("L’entraînement est terminé. Le test va commencer.", "", DUREE_TRANSITION_ENTRAINEMENT, signal);
    }
  }
}

function afficherResultat() {
  const termines = session.lignes.filter(ligne => ligne.trial_phase === "test").length;
  titreResultat.textContent = session.statut === "complete" ? "Test terminé" : "Limite de 10 minutes atteinte";
  resumeResultat.textContent = `${LIBELLES[session.type]} · ${termines} / ${progression.max} essais de test effectués.`;
  telecharger.hidden = consignesTelechargement.hidden = session.lignes.length === 0;
  etatEnvoi.hidden = reessayerEnvoi.hidden = true;
  tache.hidden = true;
  resultat.hidden = false;
  titreResultat.focus();
  if (collecteAutomatique && session.fichier) enregistrerResultat();
}

formulaireTest.addEventListener("submit", async evenement => {
  evenement.preventDefault();
  if (session || !evenement.submitter) return;

  const type = evenement.submitter.value;
  const blocs = construireBlocs(type);
  const controleur = new AbortController();
  session = {
    id: crypto.randomUUID(), type, lignes: [], statut: "running", controleur,
    identite: collecteAutomatique ? { name: nomParticipant.value.trim().replace(/\s+/g, " "), email: courrielParticipant.value.trim() } : null,
    debutChronometre: performance.now(), debutHorloge: Date.now(),
  };
  const minuterieLimite = setTimeout(() => controleur.abort(), LIMITE_SESSION);
  intro.hidden = true;
  progression.max = blocs.slice(1).reduce((total, bloc) => total + bloc.trials.length, 0);
  progression.value = 0;
  tache.hidden = false;
  tache.focus();

  try {
    await executerBlocs(blocs, controleur.signal);
    session.statut = "complete";
  } catch (erreur) {
    if (erreur !== controleur.signal.reason) throw erreur;
    session.statut = "time_limit";
  } finally {
    clearTimeout(minuterieLimite);
  }
  session.duree = Math.round(Math.min(tempsEcoule(), LIMITE_SESSION));
  session.fichier = session.lignes.length ? creerFichierSession() : null;
  afficherResultat();
});

function celluleCsv(valeur) {
  if (typeof valeur === "number") return String(valeur).replace(".", ",");
  const texte = String(valeur);
  return /[;"\r\n]/.test(texte) ? '"' + texte.replaceAll('"', '""') + '"' : texte;
}

function creerFichierSession() {
  const metadonnees = {
    session_id: session.id,
    session_type: typeSession,
    protocol_version: VERSION_PROTOCOLE,
    mode,
    stimulus_type: session.type,
    session_status: session.statut,
    session_duration_ms: session.duree,
  };
  const lignes = session.lignes.map(essai => {
    const ligne = { ...metadonnees, ...essai };
    return COLONNES.map(colonne => celluleCsv(ligne[colonne])).join(SEPARATEUR_CSV);
  });
  const csv = "\uFEFF" + [COLONNES.join(SEPARATEUR_CSV), ...lignes].join("\r\n") + "\r\n";
  const nom = ["sternberg", typeSession, mode, session.type, session.id].join("-") + ".csv";
  return { csv, nom };
}

async function enregistrerResultat() {
  reessayerEnvoi.hidden = true;
  recommencer.disabled = true;
  etatEnvoi.hidden = false;
  etatEnvoi.textContent = "Enregistrement des résultats…";
  try {
    const reponse = await fetch(ADRESSE_COLLECTEUR, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Collector-Key": cleInvitation },
      body: JSON.stringify({ sessionId: session.id, csv: session.fichier.csv, identity: session.identite }),
      keepalive: true,
      signal: AbortSignal.timeout(12000),
    });
    if (!reponse.ok || (await reponse.json()).saved !== true) throw new Error("Le collecteur n’a pas confirmé l’enregistrement.");
    etatEnvoi.textContent = "Vos résultats ont été enregistrés.";
  } catch {
    etatEnvoi.textContent = "L’envoi a échoué. Réessayez ou téléchargez le CSV pour le remettre à la personne qui vous a invité.";
    reessayerEnvoi.hidden = false;
  } finally {
    recommencer.disabled = false;
  }
}

reessayerEnvoi.addEventListener("click", enregistrerResultat);
window.addEventListener("online", () => {
  if (!resultat.hidden && !reessayerEnvoi.hidden) enregistrerResultat();
});

telecharger.addEventListener("click", () => {
  const { csv, nom } = session.fichier;
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  const lien = document.createElement("a");
  lien.href = url;
  lien.download = nom;
  document.body.append(lien);
  lien.click();
  lien.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

recommencer.addEventListener("click", () => {
  session = null;
  formulaireTest.reset();
  resultat.hidden = true;
  intro.hidden = false;
  choixTest[0].focus();
});

choixTest.forEach(bouton => { bouton.disabled = false; });
