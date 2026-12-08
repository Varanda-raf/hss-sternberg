import argparse
import base64
import csv
import io
import json
import math
import re
import tempfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from html import escape
from pathlib import Path
from statistics import linear_regression, mean, median, stdev
from zoneinfo import ZoneInfo

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from scipy.stats import t


RACINE = Path(__file__).resolve().parents[1]
LONGUEURS = tuple(range(1, 7))
MODES = {"distance": "À distance", "presentiel": "En présentiel"}
STIMULI = {"digits": "Chiffres", "symbols": "Symboles abstraits"}
MOTIFS_EXCLUSION_TEMPS = {
    "focus_lost": "perte de focus",
    "timeout": "omission comptée comme erreur",
    "omission_interruption": "omission écartée pour interruption présumée",
    "invalid_rt": "temps manquant ou invalide",
    "out_of_range": "temps hors de l’intervalle admis",
    "too_fast": "réponse en moins de 150 ms",
}


@dataclass(frozen=True)
class TempsEssai:
    numero: str
    longueur: int
    cible: str
    reponse: str
    exacte: bool
    perte_focus: bool
    temps_origine_ms: str
    temps_retenu_ms: float | None
    statut: str
    position_cible: int | None
    mode_saisie: str


@dataclass
class Session:
    courriel: str
    ordre: tuple
    phase: str
    mode: str
    stimulus: str
    temps: dict
    exactitude: dict
    essais: list[TempsEssai]

    @property
    def contraste(self):
        return self.temps[6] - self.temps[2]


@dataclass(frozen=True)
class ProfilCible:
    present: tuple
    absent: tuple
    ajustement_presente: tuple
    ajustement_absente: tuple
    ajustement_combine: tuple


def lire_tableau(chemin, separateur):
    with chemin.open(encoding="utf-8-sig", newline="") as flux:
        return list(csv.DictReader(flux, delimiter=separateur))


def lire_identites(chemin):
    if not chemin.exists():
        return {}
    identites = {}
    for ligne in lire_tableau(chemin, "\t"):
        instant = ligne.get("recebido_em_utc")
        # Le registre préfixe les valeurs que le tableur pourrait lire comme des formules.
        courriel = re.sub(r"^'(?=[=+\-@])", "", ligne["email"]).strip().casefold()
        if courriel and instant:
            try:
                reception = datetime.fromisoformat(instant)
            except ValueError:
                continue
            if reception.tzinfo is not None:
                identites[ligne["session_id"]] = (courriel, reception)
    return identites


def temps_reaction(ligne):
    if ligne["focus_lost"] == "true":
        return "focus_lost", None
    if ligne["response"] == "timeout":
        return "timeout", None
    try:
        valeur = float(ligne.get("rt_ms", "").replace(",", "."))
    except (AttributeError, ValueError):
        return "invalid_rt", None
    if not math.isfinite(valeur) or valeur < 0 or valeur > 4000:
        return "out_of_range", None
    if valeur < 150:
        return "too_fast", None
    if ligne["correct"] != "true":
        return "incorrect", None
    return "included", valeur


def evaluer_session(chemin, phase, identites, essais_ecartes, *, sessions_omissions_ecartees=()):
    correspondance = re.fullmatch(r"sternberg-(pilot|study)-(distance|presentiel)-(digits|symbols)-([0-9a-f-]+)\.csv", chemin.name)
    if not correspondance:
        return None, "Inconnu", "nom de fichier invalide"
    phase_fichier, mode, stimulus, identifiant_session = correspondance.groups()
    lignes = lire_tableau(chemin, ";")
    if not lignes:
        return None, mode, "CSV vide"
    identifiants = {"session_id": identifiant_session, "session_type": phase, "mode": mode, "stimulus_type": stimulus}
    if phase_fichier != phase or any(any(ligne.get(key) != valeur for key, valeur in identifiants.items()) for ligne in lignes):
        return None, mode, "métadonnées incohérentes"
    essais = [ligne for ligne in lignes if ligne.get("trial_phase") == "test"]
    if any(ligne.get("protocol_version") != "5" for ligne in lignes):
        return None, mode, "version du protocole différente"
    if len(essais) != 36 or any(ligne.get("session_status") != "complete" for ligne in lignes):
        return None, mode, "session incomplète"
    longueurs = Counter(ligne.get("set_size") for ligne in essais)
    if longueurs != Counter({str(longueur): 6 for longueur in LONGUEURS}):
        return None, mode, "répartition des essais invalide"
    if any(ligne.get("correct") not in {"true", "false"} or ligne.get("focus_lost") not in {"true", "false"} or
           ligne.get("response") not in {"oui", "non", "timeout"} for ligne in essais):
        return None, mode, "champs de réponse incohérents"
    identite = identites.get(identifiant_session)
    if not identite:
        return None, mode, "identification ou date manquante"

    reponses = defaultdict(list)
    temps_corrects = defaultdict(list)
    essais_traites = []
    for ligne in essais:
        longueur = int(ligne["set_size"])
        statut, temps_ms = temps_reaction(ligne)
        if statut == "timeout" and identifiant_session in sessions_omissions_ecartees:
            statut = "omission_interruption"
        exacte = ligne["correct"] == "true"
        if statut in MOTIFS_EXCLUSION_TEMPS:
            essais_ecartes[(mode, MOTIFS_EXCLUSION_TEMPS[statut])] += 1
        if statut in {"included", "incorrect", "timeout"}:
            reponses[longueur].append(statut == "included")
        if temps_ms is not None:
            temps_corrects[longueur].append(temps_ms)
        cible = ligne.get("target_present", "")
        sequence = (ligne.get("sequence") or "").split()
        symbole = ligne.get("probe")
        position = None
        if cible == "true" and len(sequence) == longueur and sequence.count(symbole) == 1:
            position = sequence.index(symbole) + 1
        essais_traites.append(TempsEssai(
            ligne.get("trial", ""), longueur, cible, ligne["response"],
            exacte, ligne["focus_lost"] == "true", ligne.get("rt_ms") or "", temps_ms, statut,
            position, ligne.get("response_input") or "",
        ))

    if any(len(temps_corrects[longueur]) < 3 for longueur in (2, 6)):
        return None, mode, "moins de trois réponses correctes et valides à deux ou à six chiffres"
    courriel, reception = identite
    temps = {longueur: median(valeurs) for longueur, valeurs in temps_corrects.items() if valeurs}
    taux = {longueur: mean(valeurs) for longueur, valeurs in reponses.items() if valeurs}
    return Session(courriel, (reception, identifiant_session), phase, mode, stimulus, temps, taux, essais_traites), mode, None


def selectionner_sessions(
    donnees, identifiant_pilote, *, integrer_pilote=False, sessions_omissions_ecartees=(),
):
    identites = lire_identites(donnees / "identificacao" / "participantes.tsv")
    sessions_ecartees = Counter()
    essais_ecartes = Counter()
    sessions_admissibles = []
    fichiers = sorted((donnees / "coleta").glob("sternberg-*.csv"))
    for chemin in fichiers:
        session, mode, motif = evaluer_session(
            chemin, "study", identites, essais_ecartes,
            sessions_omissions_ecartees=sessions_omissions_ecartees,
        )
        if session:
            sessions_admissibles.append(session)
        else:
            sessions_ecartees[(mode, motif)] += 1

    principales = {}
    for session in sorted(sessions_admissibles, key=lambda session: session.ordre):
        if session.courriel in principales:
            sessions_ecartees[(session.mode, "participation en double")] += 1
        else:
            principales[session.courriel] = session
    pilote_sensibilite = []
    note_pilote = "Aucune session pilote sélectionnée pour l’analyse de sensibilité."
    if identifiant_pilote:
        fichiers_pilotes = list((donnees / "piloto").glob(f"sternberg-pilot-*-{identifiant_pilote}.csv"))
        if len(fichiers_pilotes) == 1:
            essais_pilotes_ecartes = Counter()
            pilote, _, motif = evaluer_session(
                fichiers_pilotes[0], "pilot", identites, essais_pilotes_ecartes,
                sessions_omissions_ecartees=sessions_omissions_ecartees,
            )
            if not pilote:
                note_pilote = f"Session pilote écartée pour le motif suivant. {motif.capitalize()}."
            elif pilote.courriel in principales:
                note_pilote = "La personne a aussi participé à la collecte régulière. Sa session de collecte régulière a été retenue."
            elif pilote.stimulus != "digits":
                note_pilote = "La session pilote sélectionnée porte sur les symboles abstraits."
            elif integrer_pilote:
                principales[pilote.courriel] = pilote
                essais_ecartes.update(essais_pilotes_ecartes)
                note_pilote = (
                    "Une session pilote sur les chiffres a été intégrée à l’analyse principale "
                    "avec l’accord de la participante. Le CSV d’origine porte la mention « pilot »."
                )
            else:
                pilote_sensibilite.append(pilote)
                note_pilote = "L’analyse de sensibilité inclut une session pilote sur les chiffres d’une personne distincte."
        elif not fichiers_pilotes:
            note_pilote = "Le CSV de la session pilote sélectionnée est introuvable."
        else:
            note_pilote = "Plusieurs fichiers correspondent à la session pilote sélectionnée."
    chiffres = [item for item in principales.values() if item.stimulus == "digits"]
    return fichiers, list(principales.values()), chiffres, pilote_sensibilite, note_pilote, sessions_ecartees, essais_ecartes


def moyenne_et_ic(valeurs):
    if not valeurs:
        return None, None
    moyenne = mean(valeurs)
    if len(valeurs) == 1:
        return moyenne, None
    motif = t.ppf(0.975, len(valeurs) - 1) * stdev(valeurs) / math.sqrt(len(valeurs))
    return moyenne, (moyenne - motif, moyenne + motif)


def statistique_contraste(sessions):
    return moyenne_et_ic([ligne.contraste for ligne in sessions])


def ajuster_par_cible(sessions, longueurs, resumer=mean):
    modeles = []
    for session in sessions:
        cellules = defaultdict(list)
        for essai in session.essais:
            if essai.temps_retenu_ms is not None:
                cellules[essai.longueur, essai.cible].append(essai.temps_retenu_ms)
        if any(not cellules[longueur, cible] for longueur in longueurs for cible in ("true", "false")):
            continue
        temps_presents = tuple(resumer(cellules[longueur, "true"]) for longueur in longueurs)
        temps_absents = tuple(resumer(cellules[longueur, "false"]) for longueur in longueurs)
        temps_combines = tuple((positive + negative) / 2 for positive, negative in zip(temps_presents, temps_absents))
        modeles.append(ProfilCible(temps_presents, temps_absents, *(linear_regression(longueurs, valeurs) for valeurs in (temps_presents, temps_absents, temps_combines))))
    return modeles


def lignes_pentes(modeles, plage):
    def ligne(libelle, valeurs, ordonnees_origine=()):
        pente, ic = moyenne_et_ic(valeurs)
        return (plage, libelle, len(valeurs), formater_nombre(pente), formater_intervalle(ic, "ms/chiffre"),
                formater_nombre(mean(ordonnees_origine)) if ordonnees_origine else "—")

    return [
        ligne(libelle, [ajustement.slope for ajustement in ajustements], [ajustement.intercept for ajustement in ajustements])
        for libelle, ajustements in (
            ("Conditions combinées", [profil.ajustement_combine for profil in modeles]),
            ("Cible présente", [profil.ajustement_presente for profil in modeles]),
            ("Cible absente", [profil.ajustement_absente for profil in modeles]),
        )
    ] + [ligne("Différence, cible absente moins cible présente",
             [profil.ajustement_absente.slope - profil.ajustement_presente.slope for profil in modeles])]


def exporter_temps_reaction(dossier_sortie, retenues, pilote_sensibilite):
    tampon = io.StringIO(newline="")
    ecrivain = csv.writer(tampon, delimiter=";")
    ecrivain.writerow(("session_id", "session_type", "mode", "stimulus_type", "trial", "set_size",
                     "target_present", "response", "correct", "focus_lost", "rt_ms_original",
                     "rt_ms_analysis", "rt_status", "analysis_group"))
    total = utilises = 0
    for groupe_analyse, sessions in (("main", retenues), ("sensitivity", pilote_sensibilite)):
        for session in sessions:
            for essai in session.essais:
                retenu = essai.temps_retenu_ms
                ecrivain.writerow((session.ordre[1], session.phase, session.mode, session.stimulus,
                                 essai.numero, essai.longueur, essai.cible, essai.reponse,
                                 str(essai.exacte).lower(), str(essai.perte_focus).lower(), essai.temps_origine_ms,
                                 str(retenu).replace(".", ",") if retenu is not None else "",
                                 essai.statut, groupe_analyse))
                total += 1
                utilises += retenu is not None
    ecrire_atomiquement(dossier_sortie / "tempos-de-reacao.csv", tampon.getvalue().encode("utf-8-sig"))
    return total, utilises


def par_longueur(sessions):
    return [
        (
            longueur,
            [ligne.temps[longueur] for ligne in sessions if longueur in ligne.temps],
            [ligne.exactitude[longueur] for ligne in sessions if longueur in ligne.exactitude],
        )
        for longueur in LONGUEURS
    ]


def formater_nombre(valeur, chiffres=1):
    if valeur is None:
        return "—"
    return f"{valeur:.{chiffres}f}".replace(".", ",")


def formater_intervalle(intervalle, unite="ms"):
    return "—" if intervalle is None else f"{formater_nombre(intervalle[0])} à {formater_nombre(intervalle[1])} {unite}"


def tracer_contraste(principale, sensibilite, libelle_sensibilite):
    figure, axe = plt.subplots(figsize=(8, 3.6), layout="constrained")
    for echantillon, libelle, couleur, marqueur in (
        (principale, "Analyse principale", "#285f4d", "o"),
        (sensibilite, libelle_sensibilite, "#98581b", "s"),
    ):
        points = [(longueur, mean(temps)) for longueur, temps, _ in par_longueur(echantillon) if temps]
        if points:
            xs, ys = zip(*points)
            axe.plot(xs, ys, color=couleur, marker=marqueur, label=libelle, linewidth=1.8)
    axe.set(xlabel="Nombre de chiffres dans la série", ylabel="Temps de réponse (ms)", xticks=LONGUEURS)
    axe.spines[["top", "right"]].set_visible(False)
    axe.grid(axis="y", alpha=0.25)
    if principale or sensibilite:
        axe.legend(frameon=False)
    else:
        axe.text(0.5, 0.5, "En attente de sessions admissibles", ha="center", transform=axe.transAxes)
    return png(figure)


def tracer_cibles(modeles):
    figure, axe = plt.subplots(figsize=(8, 3.6), layout="constrained")
    if modeles:
        for series, libelle, couleur, remplissage in (
            ([profil.present for profil in modeles], "Cible présente", "#285f4d", "#285f4d"),
            ([profil.absent for profil in modeles], "Cible absente", "#98581b", "none"),
        ):
            moyennes = [mean(valeurs) for valeurs in zip(*series)]
            axe.plot(LONGUEURS, moyennes, color=couleur, marker="o", markerfacecolor=remplissage, markersize=7,
                      linestyle="none", label=libelle)
        pente = mean(profil.ajustement_combine.slope for profil in modeles)
        ordonnee_origine = mean(profil.ajustement_combine.intercept for profil in modeles)
        axe.plot(LONGUEURS, [ordonnee_origine + pente * longueur for longueur in LONGUEURS], color="#445852", linewidth=1.6,
                  label="Ajustement des conditions combinées")
        axe.legend(frameon=False)
    else:
        axe.text(0.5, 0.5, "En attente de données dans les deux conditions", ha="center", transform=axe.transAxes)
    axe.set(xlabel="Nombre de chiffres dans la série", ylabel="Temps de réaction moyen (ms)", xticks=LONGUEURS)
    axe.spines[["top", "right"]].set_visible(False)
    axe.grid(axis="y", alpha=0.25)
    return png(figure)


def png(figure):
    with io.BytesIO() as tampon:
        figure.savefig(tampon, format="png", dpi=150)
        plt.close(figure)
        return tampon.getvalue()


def tableau(entetes, lignes):
    entete = "".join(f"<th scope='col'>{escape(str(valeur))}</th>" for valeur in entetes)
    corps = "".join("<tr>" + "".join(f"<td>{escape(str(valeur))}</td>" for valeur in ligne) + "</tr>" for ligne in lignes)
    return f"<div class='table'><table><thead><tr>{entete}</tr></thead><tbody>{corps}</tbody></table></div>"


def ecrire_atomiquement(chemin, donnees):
    with tempfile.NamedTemporaryFile(dir=chemin.parent, delete=False) as flux:
        flux.write(donnees)
        temporaire = Path(flux.name)
    try:
        temporaire.replace(chemin)
    finally:
        temporaire.unlink(missing_ok=True)


def estimer(valeurs):
    if len(valeurs) < 3:
        return None
    moyenne, intervalle = moyenne_et_ic(valeurs)
    return {"value": round(moyenne, 1), "ci": [round(borne, 1) for borne in intervalle]}


def point_courbe(abscisse, valeurs, *, pourcentage=False):
    if pourcentage:
        estimation = {"value": round(100 * mean(valeurs), 1)} if len(valeurs) >= 3 else None
    else:
        estimation = estimer(valeurs)
    return {"x": abscisse, "n": len(valeurs), "estimation": estimation}


def resumer_positions(chiffres):
    positions = defaultdict(list)
    differences = defaultdict(list)
    for session in chiffres:
        cellules = defaultdict(list)
        for essai in session.essais:
            if essai.longueur >= 2 and essai.position_cible is not None and essai.temps_retenu_ms is not None:
                cellules[essai.longueur, essai.position_cible].append(essai.temps_retenu_ms)
        for cellule, temps in cellules.items():
            positions[cellule].append(median(temps))
        for longueur in LONGUEURS[1:]:
            debut = cellules.get((longueur, 1))
            fin = cellules.get((longueur, longueur))
            if debut and fin:
                differences[longueur].append(median(fin) - median(debut))
    courbes = [
        {"longueur": longueur, "positions": [
            point_courbe(position, positions[longueur, position])
            for position in range(1, longueur + 1)
        ]}
        for longueur in LONGUEURS[1:]
    ]
    return courbes, [point_courbe(longueur, differences[longueur]) for longueur in LONGUEURS[1:]]


def resumer_stimuli(retenues):
    toutes = {stimulus: [session for session in retenues if session.stimulus == stimulus] for stimulus in STIMULI}
    souris = {
        stimulus: [
            session for session in sessions
            if {essai.mode_saisie for essai in session.essais if essai.temps_retenu_ms is not None} == {"mouse"}
        ]
        for stimulus, sessions in toutes.items()
    }
    return {
        modalite: {
            stimulus: {
                "n": len(sessions),
                "temps": [point_courbe(longueur, temps) for longueur, temps, _ in par_longueur(sessions)],
                "exactitude": [
                    point_courbe(longueur, taux, pourcentage=True) for longueur, _, taux in par_longueur(sessions)
                ],
            }
            for stimulus, sessions in groupes.items()
        }
        for modalite, groupes in (("toutes", toutes), ("souris", souris))
    }


def resumer_reponses(chiffres):
    taux = defaultdict(list)
    for session in chiffres:
        cellules = defaultdict(Counter)
        for essai in session.essais:
            if essai.statut in {"included", "incorrect", "timeout"} and essai.cible in {"true", "false"}:
                cellules[essai.longueur, essai.cible][essai.statut] += 1
        for longueur in LONGUEURS:
            presents = cellules[longueur, "true"]
            absents = cellules[longueur, "false"]
            n_presents = sum(presents.values())
            n_absents = sum(absents.values())
            if n_presents:
                taux["correctes_present", longueur].append(presents["included"] / n_presents)
                taux["faux_negatifs", longueur].append(presents["incorrect"] / n_presents)
            if n_absents:
                taux["correctes_absent", longueur].append(absents["included"] / n_absents)
                taux["faux_positifs", longueur].append(absents["incorrect"] / n_absents)
            if n_presents + n_absents:
                taux["omissions", longueur].append((presents["timeout"] + absents["timeout"]) / (n_presents + n_absents))
    return {
        mesure: [point_courbe(longueur, taux[mesure, longueur], pourcentage=True) for longueur in LONGUEURS]
        for mesure in ("correctes_present", "correctes_absent", "faux_negatifs", "faux_positifs", "omissions")
    }


def resumer_pentes(modeles, sans_un_chiffre):
    return [
        {
            "plage": plage,
            "n": len(profils),
            "presente": estimer([profil.ajustement_presente.slope for profil in profils]),
            "absente": estimer([profil.ajustement_absente.slope for profil in profils]),
            "difference": estimer([
                profil.ajustement_absente.slope - profil.ajustement_presente.slope for profil in profils
            ]),
        }
        for plage, profils in (("1 à 6", modeles), ("2 à 6", sans_un_chiffre))
    ]


def resumer_qualite(retenues):
    groupes = {}
    for stimulus in STIMULI:
        sessions = [session for session in retenues if session.stimulus == stimulus]
        if len(sessions) < 3:
            continue
        statuts = Counter(essai.statut for session in sessions for essai in session.essais)
        groupes[stimulus] = {
            "n": len(sessions),
            "total": sum(statuts.values()),
            "corrects": statuts["included"],
            "erreurs": statuts["incorrect"],
            "omissions": statuts["timeout"],
            "omissions_ecartees": statuts["omission_interruption"],
            "perte_focus": statuts["focus_lost"],
            "temps_invalide": sum(statuts[motif] for motif in ("invalid_rt", "out_of_range", "too_fast")),
        }
    return groupes


def resumer_figures(retenues, chiffres, modeles, sans_un_chiffre, contraste):
    positions, debut_fin = resumer_positions(chiffres)
    return {
        "positions": positions,
        "debut_fin": debut_fin,
        "stimuli": resumer_stimuli(retenues),
        "exactitude": resumer_reponses(chiffres),
        "contraste": {"n": len(chiffres), "estimation": contraste},
        "pentes": resumer_pentes(modeles, sans_un_chiffre),
        "qualite": resumer_qualite(retenues),
    }


def resume_rapport(fichiers, retenues, chiffres, modeles, sans_un_chiffre, exclusions, date):

    resume = {
        "date": date,
        "study_sessions": len(fichiers),
        "excluded_sessions": sum(exclusions.values()),
        "participants": len(chiffres),
        "promoted_pilots": sum(session.phase == "pilot" for session in chiffres),
        "population": {
            "effectif_total": len(retenues),
            "symboles_abstraits": len(retenues) - len(chiffres),
            "uniquement_a_distance": bool(retenues) and all(session.mode == "distance" for session in retenues),
        },
        "fit_participants": len(modeles),
        "contrast": estimer([session.contraste for session in chiffres]),
        "quality": None,
        "slopes": None,
        "curve": [],
    }
    sessions_ajustees = [
        session for session in retenues if any(essai.statut == "omission_interruption" for essai in session.essais)
    ]
    if sessions_ajustees:
        statuts = Counter(essai.statut for session in sessions_ajustees for essai in session.essais)
        exclusions_interruption = statuts["focus_lost"] + statuts["omission_interruption"]
        resume["ajustement_interruptions"] = {
            "sessions": len(sessions_ajustees),
            "pertes_focus": statuts["focus_lost"],
            "omissions_supplementaires": statuts["omission_interruption"],
            "essais_restants": sum(statuts.values()) - exclusions_interruption,
        }
    resume["figures_complementaires"] = resumer_figures(
        retenues, chiffres, modeles, sans_un_chiffre, resume["contrast"],
    )
    if len(chiffres) >= 3:
        effectifs = Counter(essai.statut for session in chiffres for essai in session.essais)
        resume["quality"] = {
            "trials": sum(effectifs.values()),
            "valid_correct": effectifs["included"],
            "incorrect": effectifs["incorrect"],
            "timeouts": effectifs["timeout"],
            "other_exclusions": sum(effectifs.values()) - effectifs["included"] - effectifs["incorrect"] - effectifs["timeout"],
        }
    if len(modeles) >= 3:
        resume["slopes"] = {
            "combined": estimer([model.ajustement_combine.slope for model in modeles]),
            "present": estimer([model.ajustement_presente.slope for model in modeles]),
            "absent": estimer([model.ajustement_absente.slope for model in modeles]),
            "difference": estimer([model.ajustement_absente.slope - model.ajustement_presente.slope for model in modeles]),
            "combined_intercept": round(mean(model.ajustement_combine.intercept for model in modeles), 1),
        }
        resume["curve"] = [
            {
                "size": longueur,
                "present": round(mean(model.present[indice] for model in modeles), 1),
                "absent": round(mean(model.absent[indice] for model in modeles), 1),
            }
            for indice, longueur in enumerate(LONGUEURS)
        ]
    return resume


def actualiser_analyse(
    donnees, identifiant_pilote, *, integrer_pilote=False, sessions_omissions_ecartees=(),
):
    fichiers, retenues, chiffres, pilote_sensibilite, note_pilote, exclusions, essais = selectionner_sessions(
        donnees, identifiant_pilote, integrer_pilote=integrer_pilote,
        sessions_omissions_ecartees=sessions_omissions_ecartees,
    )
    chiffres_collecte_reguliere = [session for session in chiffres if session.phase == "study"]
    pilotes_integres = len(chiffres) - len(chiffres_collecte_reguliere)
    variants = [("Analyse principale", chiffres)]
    sensibilite, libelle_sensibilite = [], ""
    if pilotes_integres:
        sensibilite, libelle_sensibilite = chiffres_collecte_reguliere, "Collecte régulière"
    elif pilote_sensibilite:
        sensibilite, libelle_sensibilite = chiffres + pilote_sensibilite, "Analyse de sensibilité avec le pilote"
    if libelle_sensibilite:
        variants.append((libelle_sensibilite, sensibilite))
    comparaison = []
    for libelle, sessions in variants:
        delta, ic = statistique_contraste(sessions)
        pentes = [linear_regression(tuple(sorted(ligne.temps)), tuple(ligne.temps[longueur] for longueur in sorted(ligne.temps))).slope for ligne in sessions]
        comparaison.append((libelle, len(sessions), formater_nombre(delta), formater_intervalle(ic), formater_nombre(mean(pentes)) if pentes else "—"))
    tableau_exclusions = tableau(
        ["Modalité", "Motif", "Sessions"],
        [(MODES.get(mode, mode), raison, effectif) for (mode, raison), effectif in sorted(exclusions.items())],
    ) if exclusions else "<p>Toutes les sessions de la collecte régulière ont été retenues.</p>"
    tableau_essais = tableau(
        ["Modalité", "Motif relevé dans les essais", "Total"],
        [(MODES.get(mode, mode), raison, effectif) for (mode, raison), effectif in sorted(essais.items())],
    ) if essais else ""
    groupes = []
    for stimulus, libelle in STIMULI.items():
        for mode, name in MODES.items():
            group = [ligne for ligne in retenues if ligne.stimulus == stimulus and ligne.mode == mode]
            if group:
                groupes.append((libelle, name, len(group), formater_nombre(mean(item.contraste for item in group))))
    tableau_groupes = tableau(["Stimulus", "Modalité", "Personnes", "Différence moyenne 6 − 2 (ms)"], groupes)
    tableau_details = tableau(
        ["Chiffres", "Personnes avec un temps valide", "Exactitude moyenne", "Moyenne des temps médians (ms)"],
        [(longueur, len(temps), formater_nombre(mean(taux) * 100) + "%" if taux else "—", formater_nombre(mean(temps)) if temps else "—")
         for longueur, temps, taux in par_longueur(chiffres)],
    )
    contrast = tableau(["Analyse des chiffres", "Personnes", "Différence moyenne 6 − 2 (ms)", "IC à 95 %",
                      "Pente des médianes (ms/chiffre)"], comparaison)
    modeles = ajuster_par_cible(chiffres, LONGUEURS)
    sans_un_chiffre = ajuster_par_cible(chiffres, LONGUEURS[1:])
    modeles_medians = ajuster_par_cible(chiffres, LONGUEURS, resumer=median)
    pentes_combinees = [profil.ajustement_combine.slope for profil in modeles]
    pente_combinee, ic_combine = moyenne_et_ic(pentes_combinees)
    differences_absente_presente = [profil.ajustement_absente.slope - profil.ajustement_presente.slope for profil in modeles]
    difference, ic_difference = moyenne_et_ic(differences_absente_presente)
    difference_deux_a_six, ic_difference_deux_a_six = moyenne_et_ic(
        [profil.ajustement_absente.slope - profil.ajustement_presente.slope for profil in sans_un_chiffre],
    )
    pente_mediane = mean(profil.ajustement_combine.slope for profil in modeles_medians) if modeles_medians else None
    retrait_un_par_un = [(sum(pentes_combinees) - valeur) / (len(pentes_combinees) - 1) for valeur in pentes_combinees] if len(pentes_combinees) > 1 else []
    texte_sensibilite = (
        f"Avec les médianes par condition, la pente combinée est de {formater_nombre(pente_mediane)} ms/chiffre. "
        f"En retirant une personne à la fois, elle varie de {formater_nombre(min(retrait_un_par_un))} "
        f"à {formater_nombre(max(retrait_un_par_un))} ms/chiffre."
    ) if retrait_un_par_un else ""
    tableau_sternberg = tableau(
        ["Longueurs", "Condition", "Personnes", "Pente (ms/chiffre)", "IC à 95 %", "Ordonnée à l’origine (ms)"],
        lignes_pentes(modeles, "1 à 6") + lignes_pentes(sans_un_chiffre, "2 à 6"),
    )
    dossier_sortie = donnees / "analise"
    dossier_sortie.mkdir(parents=True, exist_ok=True)
    total_essais, temps_retenus = exporter_temps_reaction(dossier_sortie, retenues, pilote_sensibilite)
    graphique = tracer_contraste(chiffres, sensibilite, libelle_sensibilite)
    ecrire_atomiquement(dossier_sortie / "tempos-por-tamanho.png", graphique)
    image_contraste = base64.b64encode(graphique).decode("ascii")
    graphique_cibles = tracer_cibles(modeles)
    ecrire_atomiquement(dossier_sortie / "curva-sternberg.png", graphique_cibles)
    image_cibles = base64.b64encode(graphique_cibles).decode("ascii")
    maintenant = datetime.now(ZoneInfo("Europe/Paris"))
    resume = resume_rapport(fichiers, retenues, chiffres, modeles, sans_un_chiffre, exclusions, maintenant.date().isoformat())
    ecrire_atomiquement(dossier_sortie / "resume-rapport.json", json.dumps(resume, indent=2, allow_nan=False).encode("utf-8"))
    actualisation = maintenant.strftime("%d/%m/%Y à %H:%M")
    html = f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="180">
<title>Analyse préliminaire · Sternberg</title>
<style>
body {{ font: 16px/1.55 system-ui, sans-serif; color: #172a22; background: #f3f6f3; margin: 0; }}
main {{ max-width: 860px; padding: 2rem 1rem 3rem; margin: auto; }}
h1 {{ font: 400 clamp(2rem, 5vw, 3rem) Georgia, serif; margin-bottom: .35rem; }}
h2 {{ font-size: 1.3rem; margin: 1.6rem 0 .45rem; }}
p {{ margin: .45rem 0 .9rem; }}
.meta {{ color: #40594e; }}
a {{ color: #285f4d; }}
.table {{ overflow-x: auto; margin: .7rem 0 1rem; }}
table {{ border-collapse: collapse; width: 100%; background: #fff; }}
th, td {{ border-bottom: 1px solid #d5e0d9; padding: .5rem .65rem; text-align: left; }}
th {{ background: #e3ebe5; }}
figure {{ margin: .7rem 0 1rem; }}
img {{ width: 100%; height: auto; }}
</style></head>
<body><main>
<h1>Analyse préliminaire de Sternberg</h1>
<p class="meta">Mis à jour le {actualisation}, heure de Paris.</p>
<p><strong>{len(chiffres)} sur 10</strong> personnes admissibles pour l’analyse principale des chiffres.
La collecte régulière a reçu {len(fichiers)} fichiers CSV.</p>
<h2>Six chiffres moins deux</h2>
{contrast}
<p>{escape(note_pilote)}</p>
<p>Le contraste est calculé pour chaque personne. Les intervalles utilisent la distribution t de Student.</p>
<h2>Temps de réaction par longueur</h2>
<figure><img alt="Moyenne des temps médians des réponses correctes selon la longueur de la série" src="data:image/png;base64,{image_contraste}"></figure>
{tableau_details}
<h2>Comparaison avec Sternberg</h2>
<p>Nous calculons par personne le temps moyen des réponses correctes pour chaque longueur et condition.
Nous ajustons des droites par moindres carrés, puis calculons la moyenne des pentes individuelles.
Le modèle combiné pondère à parts égales les conditions cible présente et cible absente.</p>
<figure><img alt="Temps moyens avec cible présente et absente, et droite ajustée aux conditions combinées" src="data:image/png;base64,{image_cibles}"></figure>
{tableau_sternberg}
<p>Chaque ajustement exige au moins un temps valide pour chaque combinaison de longueur et de condition.
L’ajustement de deux à six chiffres mesure l’influence des séries d’un seul chiffre.</p>
<p>L’ordonnée à l’origine est le temps prédit pour une série de longueur nulle. Cette extrapolation regroupe les composantes constantes du modèle.</p>
<p>{escape(texte_sensibilite)}</p>
<p>Dans son expérience de 1966, Sternberg a estimé une pente de 37,9 ms par chiffre.
Cette comparaison est descriptive compte tenu des différences de procédure et de l’effectif actuel.
<a href="https://doi.org/10.1126/science.153.3736.652">Article original</a></p>
<h2>Conditions de collecte</h2>
{tableau_groupes}
<h2>Contrôle de la qualité</h2>
<p>Sur {total_essais} essais des sessions sélectionnées, {temps_retenus} ont un temps de réaction admissible.
Le fichier conserve le temps d’origine, le temps retenu et le motif d’exclusion.
<a href="tempos-de-reacao.csv">CSV des temps de réaction</a></p>
{tableau_exclusions}
{tableau_essais}
</main></body></html>"""
    ecrire_atomiquement(dossier_sortie / "painel.html", html.encode("utf-8"))
    delta, ic = statistique_contraste(chiffres)
    echantillon_comparaison = sensibilite if libelle_sensibilite else chiffres
    contraste_comparaison, ic_comparaison = statistique_contraste(echantillon_comparaison)
    print(json.dumps({
        "study_files": len(fichiers), "primary_n": len(chiffres), "primary_delta_ms": delta, "primary_ci_ms": ic,
        "pilot_included": bool(pilote_sensibilite or pilotes_integres), "promoted_pilots": pilotes_integres,
        "pilot_status": note_pilote, "sensitivity_n": len(echantillon_comparaison),
        "sensitivity_delta_ms": contraste_comparaison, "sensitivity_ci_ms": ic_comparaison,
        "rt_rows": total_essais, "rt_used": temps_retenus, "sternberg_n": len(modeles),
        "sternberg_pooled_slope": pente_combinee, "sternberg_pooled_ci": ic_combine,
        "sternberg_present_slope": mean(profil.ajustement_presente.slope for profil in modeles) if modeles else None,
        "sternberg_absent_slope": mean(profil.ajustement_absente.slope for profil in modeles) if modeles else None,
        "sternberg_absent_minus_present": difference, "sternberg_difference_ci": ic_difference,
        "sternberg_2_6_n": len(sans_un_chiffre), "sternberg_difference_2_6": difference_deux_a_six,
        "sternberg_difference_2_6_ci": ic_difference_deux_a_six,
        "sternberg_median_slope": pente_mediane,
        "sternberg_leave_one_out": [min(retrait_un_par_un), max(retrait_un_par_un)] if retrait_un_par_un else None,
        "session_exclusions": sum(exclusions.values()), "panel": str((dossier_sortie / "painel.html").resolve()),
    }))


if __name__ == "__main__":
    analyseur = argparse.ArgumentParser(description="Met à jour le rapport privé de la collecte Sternberg.")
    analyseur.add_argument("--dossier-donnees", "--data-dir", type=Path, default=RACINE / "data")
    options = analyseur.parse_args()
    configuration = options.dossier_donnees / ".analysis-local.json"
    parametres = json.loads(configuration.read_text(encoding="utf-8-sig")) if configuration.exists() else {}
    identifiant_pilote_integre = parametres.get("promoted_pilot_session")
    actualiser_analyse(
        options.dossier_donnees,
        identifiant_pilote_integre or parametres.get("pilot_session"),
        integrer_pilote=bool(identifiant_pilote_integre),
        sessions_omissions_ecartees=frozenset(parametres.get("sessions_omissions_ecartees", [])),
    )
