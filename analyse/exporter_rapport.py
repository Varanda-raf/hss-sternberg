"""Exporter un rapport reproductible à partir des résultats agrégés de Sternberg."""

import argparse
import ast
import base64
import inspect
import json
from pathlib import Path

import figures
from analyser import RACINE, ecrire_atomiquement


TITRE = "Mémoire à court terme · Expérience de Sternberg"
ARTICLE = "https://doi.org/10.1126/science.153.3736.652"
DEPOT = "https://github.com/Varanda-raf/hss-sternberg"
OBJECTIF = (
    "Dans une tâche de reconnaissance, le temps de décision augmente-t-il avec "
    "le nombre de chiffres mémorisés ? Nous examinons aussi si cette augmentation "
    "diffère entre les essais où la cible est présente et ceux où elle est absente."
)
METHODE = (
    "Chaque session du protocole 5 comprend deux essais d’entraînement et 36 essais de "
    "test. Chaque chiffre de la série est présenté pendant 1,2 s. Après un délai de "
    "2 s et un signal de 250 ms, la personne dispose de 4 s pour indiquer si la "
    "cible appartient à la série.",
    "Les temps de réaction sont mesurés à partir de l’apparition de la cible. Nous "
    "retenons les réponses correctes entre 150 et 4 000 ms. "
    "Le contraste principal soustrait, pour chaque personne, la médiane à deux "
    "chiffres de la médiane à six chiffres. Il faut trois temps valides au minimum "
    "à chacune de ces deux longueurs.",
    "Pour chaque essai, le navigateur enregistre une perte de focus (« focus_lost ») si la page "
    "est masquée ou hors focus au début de l’essai, ou si elle devient masquée ou perd le focus "
    "avant la réponse. Une omission (« response=timeout ») correspond à l’absence de réponse « Oui » "
    "ou « Non » dans les quatre secondes suivant l’apparition de la cible.",
    "Les essais marqués comme perte de focus ou omission sont écartés des analyses de vitesse "
    "et d’exactitude. Un essai portant les deux marques est compté comme perte de focus dans le contrôle "
    "de la qualité. L’exactitude est la proportion de réponses correctes parmi les réponses admissibles. "
    "L’exclusion des omissions pour l’exactitude a été adoptée le 8 décembre 2026 après le contrôle de la collecte.",
    "Pour une même adresse e-mail, nous retenons la première session admissible "
    "de la collecte régulière. La session pilote intégrée suit les mêmes critères.",
    "L’analyse exploratoire ajuste des droites aux moyennes de chaque personne sur "
    "les longueurs 1 à 6, séparément par condition de cible. Elle utilise les "
    "personnes ayant au moins un temps valide par longueur et par condition. "
    "La pente combinée pondère les deux conditions à parts égales. Les intervalles "
    "de confiance à 95 % utilisent la distribution t de Student entre personnes.",
)
COMPARAISON_HISTORIQUE = (
    "Dans l’expérience 1 de Sternberg (1966), la pente combinée était de 37,9 ms "
    "par chiffre. Ce repère est descriptif. Le matériel, les étapes de l’essai "
    "et le nombre d’essais diffèrent entre les deux protocoles."
)
PERIMETRE = (
    "Ce rapport porte sur les sessions chiffres retenues pour l’analyse principale. "
    "L’objectif de recrutement est de dix personnes admissibles."
)
NOTE_FIGURES = (
    "Les estimations sont affichées lorsqu’au moins trois personnes contribuent. "
    "Chaque personne a le même poids dans la moyenne de sa condition. "
    "Les intervalles des analyses exploratoires sont présentés sans correction pour comparaisons multiples."
)


def construire_resultats_html(resume):
    from datetime import date
    from html import escape

    def formater_nombre(valeur):
        return f"{valeur:.1f}".replace(".", ",")

    def ligne(libelle, effectif, estimation, unite):
        valeur = f"{formater_nombre(estimation['value'])} {unite}"
        borne_basse, borne_haute = map(formater_nombre, estimation["ci"])
        return (
            f"<tr><th scope='row'>{libelle}</th><td>{effectif}</td>"
            f"<td>{valeur}</td><td>[{borne_basse} ; {borne_haute}]</td></tr>"
        )

    date_actualisation = date.fromisoformat(resume["date"]).strftime("%d/%m/%Y")
    participants = resume["participants"]
    effectif = resume["fit_participants"]
    lignes = []
    introduction = (
        f"<p>Données consolidées le <strong>{escape(date_actualisation)}</strong>. "
        f"<strong>{participants}</strong> personnes admissibles pour l’analyse principale. "
        f"{resume['study_sessions']} sessions reçues dans la collecte régulière et "
        f"{resume['excluded_sessions']} écartées, tous stimuli confondus.</p>"
    )
    suivi = resume.get("suivi_effectifs")
    if suivi:
        date_suivi = date.fromisoformat(suivi["date"]).strftime("%d/%m/%Y")
        introduction = (
            f"<p id='suivi-collecte'><strong>Effectifs au {escape(date_suivi)}</strong>. "
            f"{suivi['total']} personnes admissibles, dont <strong>{suivi['chiffres']} avec des chiffres</strong> "
            f"et {suivi['symboles']} avec des symboles abstraits.</p>"
            "<p>Les estimations et graphiques ci-dessous décrivent la cohorte de la dernière analyse publiée.</p>"
            + introduction
        )
    population = resume.get("population")
    if population:
        introduction += (
            f"<p>La collecte a retenu <strong>{population['effectif_total']}</strong> personnes au total, "
            f"dont {population['symboles_abstraits']} ont choisi les symboles abstraits.</p>"
        )
    if resume.get("promoted_pilots"):
        introduction += (
            "<p>L’analyse principale inclut une session pilote sur les chiffres, "
            "admissible selon les mêmes critères et intégrée avec l’accord de la participante.</p>"
        )
    contraste = resume["contrast"]
    if contraste:
        lignes.append(ligne("Six chiffres moins deux", participants, contraste, "ms"))
    pentes = resume["slopes"]
    if pentes:
        for cle, libelle in (
            ("combined", "Pente combinée"),
            ("present", "Pente, cible présente"),
            ("absent", "Pente, cible absente"),
            ("difference", "Différence de pentes, absente moins présente"),
        ):
            lignes.append(ligne(libelle, effectif, pentes[cle], "ms/chiffre"))
    if not lignes:
        return introduction + "<p>Les estimations seront affichées lorsque l’effectif le permettra.</p>"
    tableau = (
        "<div class='table'><table><thead><tr>"
        "<th scope='col'>Mesure</th><th scope='col'>Personnes</th>"
        "<th scope='col'>Estimation</th><th scope='col'>IC à 95 %</th>"
        "</tr></thead><tbody>" + "".join(lignes) + "</tbody></table></div>"
    )
    qualite = resume["quality"]
    note_qualite = (
        f"<p>Sur {qualite['trials']} essais de test, {qualite['valid_correct']} temps "
        f"corrects ont été retenus, avec {qualite['incorrect']} réponses incorrectes, "
        f"{qualite['timeouts']} omissions écartées et {qualite['other_exclusions']} essais écartés pour d’autres motifs.</p>"
    ) if qualite else ""
    return introduction + tableau + note_qualite


def construire_courbe_png(resume):
    if not resume["curve"]:
        return None

    from io import BytesIO

    from matplotlib.figure import Figure

    courbe = resume["curve"]
    pentes = resume["slopes"]
    longueurs = [point["size"] for point in courbe]
    figure = Figure(figsize=(7.1, 4.1), layout="constrained", facecolor="white")
    axes = figure.subplots()
    axes.plot(longueurs, [point["present"] for point in courbe], "o-", color="#176858",
              linewidth=2, label="Cible présente")
    axes.plot(longueurs, [point["absent"] for point in courbe], "s-", color="#97491e",
              linewidth=2, label="Cible absente")
    axes.plot(longueurs, [pentes["combined_intercept"] + pentes["combined"]["value"] * size for size in longueurs],
              "--", color="#3d4859", linewidth=1.6, label="Ajustement combiné")
    axes.set(xlabel="Nombre de chiffres mémorisés", ylabel="Temps de réaction (ms)", xticks=longueurs)
    axes.grid(axis="y", alpha=0.25)
    axes.spines[["top", "right"]].set_visible(False)
    axes.legend(frameon=False, loc="best")
    tampon = BytesIO()
    figure.savefig(tampon, format="png", dpi=125)
    return tampon.getvalue()


def construire_conclusion_html(resume):
    contraste = resume["contrast"]
    if contraste is None:
        return "<p>L’effectif actuel est insuffisant pour interpréter le contraste principal.</p>"

    borne_basse, borne_haute = contraste["ci"]
    if borne_basse > 0:
        texte = "<p>Le contraste principal indique un temps de réaction plus long à six chiffres qu’à deux.</p>"
    elif borne_haute < 0:
        texte = "<p>Le contraste principal indique un temps de réaction plus court à six chiffres qu’à deux.</p>"
    else:
        texte = (
            "<p>L’intervalle de confiance du contraste principal couvre zéro. La précision de l’estimation "
            "reste insuffisante pour établir une différence de temps de réaction entre deux et six chiffres.</p>"
        )

    pentes = resume["slopes"]
    if pentes and pentes["combined"]["ci"][0] > 0:
        texte += (
            "<p>Sur les six longueurs, l’ajustement exploratoire indique que le temps de réaction "
            "augmente avec le nombre de chiffres. Le protocole web permet de comparer cette tendance "
            "à celle de Sternberg sur le plan descriptif.</p>"
        )
    if pentes and pentes["difference"]["ci"][0] <= 0 <= pentes["difference"]["ci"][1]:
        texte += "<p>L’estimation de l’écart de pente entre cible absente et cible présente reste imprécise.</p>"

    population = resume.get("population", {})
    if population.get("uniquement_a_distance"):
        texte += "<p>Les résultats portent sur des passations à distance.</p>"
    if population.get("symboles_abstraits"):
        texte += "<p>Les participants choisissaient leurs stimuli, ce qui limite la comparaison entre chiffres et symboles.</p>"
    return texte


def carnet(resume, tableau, graphique, conclusion, graphiques, titre):
    def cellule_markdown(identifiant, source):
        return {"cell_type": "markdown", "id": identifiant, "metadata": {}, "source": source.splitlines(keepends=True)}

    def cellule_code(identifiant, source, numero, contenu=None):
        sorties = [{"output_type": "execute_result", "execution_count": numero,
                    "metadata": {}, "data": contenu}] if contenu else []
        return {"cell_type": "code", "id": identifiant, "metadata": {},
                "source": source.splitlines(keepends=True), "execution_count": numero, "outputs": sorties}

    resume_integre = repr(json.dumps(resume, ensure_ascii=False, allow_nan=False, indent=2))
    chargement = f"""import json
from pathlib import Path

resume_publie = json.loads({resume_integre})
chemin = Path("data/analise/resume-rapport.json")
chemin_local = next((p for p in (chemin, Path("..") / chemin) if p.is_file()), None)
candidat = json.loads(chemin_local.read_text(encoding="utf-8")) if chemin_local else None
resume = candidat if candidat and candidat.get("omissions_exclues") else resume_publie
"""
    cellules = [
        cellule_markdown("objectif", f"# {titre}\n\n## Objectif\n\n{OBJECTIF}"),
        cellule_markdown("methode", "## Méthode\n\n" + "\n\n".join(METHODE) + "\n\n" + PERIMETRE),
        cellule_markdown("source", "## Données agrégées\n\n"
                 "La cellule charge le dernier résumé local produit avec les mêmes règles d’exclusion s’il est disponible. "
                 "Le résumé inclus dans le notebook permet de reproduire les résultats affichés."),
        cellule_code("charger", chargement, 1),
        cellule_markdown("resultats", "## Résultats"),
        cellule_code("tableau", "from IPython.display import HTML\n\n" + inspect.getsource(construire_resultats_html)
             + "\nHTML(construire_resultats_html(resume))\n", 2, {"text/html": tableau}),
        cellule_code("courbe", "from IPython.display import Image\n\n" + inspect.getsource(construire_courbe_png)
             + "\ngraphique = construire_courbe_png(resume)\nImage(data=graphique) if graphique else None\n",
             3, {"image/png": base64.b64encode(graphique).decode("ascii")} if graphique else None),
    ]
    numero = 4
    if graphiques:
        cellules.append(cellule_markdown("analyses-complementaires", f"## Analyses complémentaires\n\n{NOTE_FIGURES}"))
        definitions = cellule_code(
            "traces-complementaires",
            inspect.getsource(figures) + "\ngraphiques = construire_figures_complementaires(resume)\n",
            numero,
        )
        definitions["metadata"] = {"jupyter": {"source_hidden": True}}
        cellules.append(definitions)
        numero += 1
        for identifiant, titre, legende in figures.FIGURES:
            cellules.append(cellule_markdown(f"titre-{identifiant}", f"### {titre}\n\n{legende}"))
            cellules.append(cellule_code(
                f"figure-{identifiant}",
                f"image = graphiques.get({identifiant!r})\nImage(data=image) if image else None\n",
                numero,
                {"image/png": base64.b64encode(graphiques[identifiant]).decode("ascii")},
            ))
            numero += 1
    cellules += [
        cellule_markdown("reference", f"## Comparaison historique\n\n{COMPARAISON_HISTORIQUE} "
                 f"[Sternberg, 1966, figure 1]({ARTICLE})"),
        cellule_markdown("conclusion", "## Conclusion"),
        cellule_code("interpretation", "from IPython.display import HTML\n\n"
             + inspect.getsource(construire_conclusion_html)
             + "\nHTML(construire_conclusion_html(resume))\n", numero, {"text/html": conclusion}),
        cellule_markdown("reproductibilite", "## Reproductibilité\n\n"
                 "Les données individuelles restent dans l’espace de travail privé. "
                 "[Plan d’analyse](plan.md) · [Rapport GitHub Pages]"
                 "(https://varanda-raf.github.io/hss-sternberg/rapport.html)"),
    ]
    return {
        "cells": cellules,
        "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                     "language_info": {"name": "python", "file_extension": ".py", "mimetype": "text/x-python"}},
        "nbformat": 4,
        "nbformat_minor": 5,
    }


def construire_page(tableau, graphique, conclusion, graphiques, titre, chemin_carnet):
    figure = (
        "<figure><img alt='Temps de réaction par nombre de chiffres et présence de la cible' "
        f"src='data:image/png;base64,{base64.b64encode(graphique).decode('ascii')}'>"
        "<figcaption>Moyenne des temps par condition et ajustement linéaire combiné.</figcaption></figure>"
    ) if graphique else ""
    complement = ""
    if graphiques:
        contenu = "\n".join(
            f"<figure id='figure-{identifiant}'><h3>{titre}</h3>"
            f"<img alt='{titre}' loading='lazy' src='data:image/png;base64,"
            f"{base64.b64encode(graphiques[identifiant]).decode('ascii')}'>"
            f"<figcaption>{legende}</figcaption></figure>"
            for identifiant, titre, legende in figures.FIGURES
        )
        complement = f"<h2>Analyses complémentaires</h2>\n<p>{NOTE_FIGURES}</p>\n{contenu}"
    methode = "\n".join(f"<p>{paragraph}</p>" for paragraph in METHODE)
    return f"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{titre}</title>
<style>
body {{ margin: 0; color: #172a26; background: #f5f8f6; font: 1rem/1.6 system-ui, sans-serif; }}
main {{ max-width: 760px; margin: auto; padding: 2rem 1rem 3rem; }}
h1 {{ font: 600 clamp(2rem, 5vw, 3rem)/1.14 Georgia, serif; margin: .4rem 0 1rem; }}
h2 {{ font-size: 1.35rem; margin: 1.8rem 0 .4rem; }}
a {{ color: #145d4e; text-underline-offset: .15em; }}
p {{ margin: .5rem 0 1rem; }}
.table {{ overflow-x: auto; }}
table {{ border-collapse: collapse; width: 100%; background: white; }}
th, td {{ border-bottom: 1px solid #d5e0dc; padding: .55rem .75rem; text-align: left; }}
thead {{ background: #e0ece7; }}
tbody th {{ font-weight: 500; }}
td {{ white-space: nowrap; }}
figure {{ margin: 1.3rem 0; }}
img {{ display: block; width: 100%; height: auto; }}
figcaption {{ margin-top: .35rem; color: #415a51; }}
</style>
</head>
<body>
<main>
<h1>{titre}</h1>
<p>{OBJECTIF}</p>
<h2>Résultats</h2>
{tableau}
{figure}
<p>{PERIMETRE}</p>
<h2 id="methode">Méthode</h2>
{methode}
{complement}
<h2>Comparaison historique</h2>
<p>{COMPARAISON_HISTORIQUE} <a href="{ARTICLE}">Sternberg, 1966, figure 1</a></p>
<h2>Conclusion</h2>
{conclusion}
<h2>Reproductibilité</h2>
<p>Le notebook contient le résumé agrégé utilisé pour ces résultats. Les données individuelles restent dans l’espace de travail privé.</p>
<p><a href="{chemin_carnet}">Notebook Jupyter</a> ·
<a href="{DEPOT}/blob/main/analyse/plan.md">Plan d’analyse</a></p>
</main>
</body>
</html>
"""


def lire_resume_publie(chemin_carnet):
    document = json.loads(chemin_carnet.read_text(encoding="utf-8"))
    chargement = next(cellule for cellule in document["cells"] if cellule["id"] == "charger")
    for instruction in ast.parse("".join(chargement["source"])).body:
        if isinstance(instruction, ast.Assign) and isinstance(instruction.targets[0], ast.Name):
            if instruction.targets[0].id == "resume_publie":
                return json.loads(ast.literal_eval(instruction.value.args[0]))
    raise ValueError("Le résumé publié est introuvable dans le notebook.")


def ecrire_rapport(resume, destination_carnet, destination_page, titre, lien_carnet):
    if not resume.get("omissions_exclues"):
        raise SystemExit("Régénérez le résumé avec les règles d’exclusion actuelles.")
    tableau = construire_resultats_html(resume)
    graphique = construire_courbe_png(resume)
    conclusion = construire_conclusion_html(resume)
    graphiques = figures.construire_figures_complementaires(resume)
    document = json.dumps(
        carnet(resume, tableau, graphique, conclusion, graphiques, titre),
        indent=1, ensure_ascii=False, allow_nan=False,
    )
    ecrire_atomiquement(destination_carnet, (document + "\n").encode("utf-8"))
    ecrire_atomiquement(
        destination_page,
        construire_page(tableau, graphique, conclusion, graphiques, titre, lien_carnet).encode("utf-8"),
    )


def exporter_rapport():
    analyseur = argparse.ArgumentParser(description="Exporter le rapport de Sternberg.")
    modes = analyseur.add_mutually_exclusive_group()
    modes.add_argument("--prive", action="store_true", help="Enregistrer la version complète dans le dossier privé.")
    modes.add_argument("--effectifs-seuls", action="store_true", help="Actualiser les effectifs du rapport public.")
    options = analyseur.parse_args()
    source = RACINE / "data" / "analise" / "resume-rapport.json"
    if not source.is_file():
        raise SystemExit("Exécutez analyse/analyser.py avant d’exporter le rapport.")
    resume = json.loads(source.read_text(encoding="utf-8"))
    destination_carnet = RACINE / "analyse" / "rapport.ipynb"
    destination_page = RACINE / "docs" / "rapport.html"
    titre = TITRE
    lien_carnet = f"{DEPOT}/blob/main/analyse/rapport.ipynb"
    if options.prive:
        destination_carnet = source.parent / "rapport-prive.ipynb"
        destination_page = source.parent / "rapport-prive.html"
        titre = f"{TITRE} · Rapport privé"
        lien_carnet = destination_carnet.name
    elif options.effectifs_seuls:
        population = resume["population"]
        suivi = {
            "date": resume["date"],
            "total": population["effectif_total"],
            "chiffres": resume["participants"],
            "symboles": population["symboles_abstraits"],
        }
        resume = lire_resume_publie(destination_carnet)
        resume["suivi_effectifs"] = suivi
    ecrire_rapport(resume, destination_carnet, destination_page, titre, lien_carnet)


if __name__ == "__main__":
    exporter_rapport()
