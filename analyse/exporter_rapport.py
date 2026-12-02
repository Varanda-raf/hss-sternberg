"""Publish a reproducible snapshot of the aggregate Sternberg results."""

import base64
import inspect
import json
from pathlib import Path

from analyser import ROOT, write_atomic


TITLE = "Mémoire à court terme · Expérience de Sternberg"
ARTICLE = "https://doi.org/10.1126/science.153.3736.652"
REPOSITORY = "https://github.com/Varanda-raf/hss-sternberg"
OBJECTIVE = (
    "Dans une tâche de reconnaissance, le temps de décision augmente-t-il avec "
    "le nombre de chiffres mémorisés ? Nous examinons aussi si cette augmentation "
    "diffère entre les essais où la cible est présente et ceux où elle est absente."
)
METHOD = (
    "Chaque session du protocole 5 comprend deux essais d’entraînement et 36 essais de "
    "test. Chaque chiffre de la série est présenté pendant 1,2 s. Après un délai de "
    "2 s et un signal de 250 ms, la personne dispose de 4 s pour indiquer si la "
    "cible appartient à la série.",
    "Les temps de réaction sont mesurés à partir de l’apparition de la cible. Nous "
    "retenons les réponses correctes entre 150 et 4 000 ms, sans perte de focus. "
    "Le contraste principal soustrait, pour chaque personne, la médiane à deux "
    "chiffres de la médiane à six chiffres. Il faut trois temps valides au minimum "
    "à chacune de ces deux longueurs.",
    "L’analyse exploratoire ajuste des droites aux moyennes de chaque personne sur "
    "les longueurs 1 à 6, séparément par condition de cible. Elle utilise les "
    "personnes ayant au moins un temps valide par longueur et par condition. "
    "La pente combinée pondère les deux conditions à parts égales. Les intervalles "
    "de confiance à 95 % utilisent la distribution t de Student entre personnes.",
)
HISTORY = (
    "Dans l’expérience 1 de Sternberg (1966), la pente combinée était de 37,9 ms "
    "par chiffre. Ce repère est descriptif. Le matériel, les étapes de l’essai "
    "et le nombre d’essais diffèrent entre les deux protocoles."
)
SCOPE = (
    "Ce rapport porte sur les sessions chiffres de la collecte principale. "
    "Les estimations sont affichées à partir de trois personnes par analyse. "
    "L’objectif de recrutement est de dix personnes admissibles."
)


def results_html(snapshot):
    from datetime import date
    from html import escape

    def number(value):
        return f"{value:.1f}".replace(".", ",")

    def row(label, sample, estimate, unit):
        value = f"{number(estimate['value'])} {unit}"
        low, high = map(number, estimate["ci"])
        return (
            f"<tr><th scope='row'>{label}</th><td>{sample}</td>"
            f"<td>{value}</td><td>[{low} ; {high}]</td></tr>"
        )

    updated = date.fromisoformat(snapshot["date"]).strftime("%d/%m/%Y")
    participants = snapshot["participants"]
    sample = snapshot["fit_participants"]
    rows = []
    summary = (
        f"<p>Données consolidées le <strong>{escape(updated)}</strong>. "
        f"<strong>{participants}</strong> personnes admissibles pour l’analyse principale. "
        f"{snapshot['study_sessions']} sessions reçues et {snapshot['excluded_sessions']} "
        "écartées, tous stimuli confondus.</p>"
    )
    contrast = snapshot["contrast"]
    if contrast:
        rows.append(row("Six chiffres moins deux", participants, contrast, "ms"))
    slopes = snapshot["slopes"]
    if slopes:
        for key, label in (
            ("combined", "Pente combinée"),
            ("present", "Pente, cible présente"),
            ("absent", "Pente, cible absente"),
            ("difference", "Différence de pentes, absente moins présente"),
        ):
            rows.append(row(label, sample, slopes[key], "ms/chiffre"))
    if not rows:
        return summary + "<p>Les estimations seront affichées lorsque l’effectif le permettra.</p>"
    table = (
        "<div class='table'><table><thead><tr>"
        "<th scope='col'>Mesure</th><th scope='col'>Personnes</th>"
        "<th scope='col'>Estimation</th><th scope='col'>IC à 95 %</th>"
        "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>"
    )
    quality = snapshot["quality"]
    quality_note = (
        f"<p>Sur {quality['trials']} essais de test, {quality['valid_correct']} temps "
        f"corrects ont été retenus, avec {quality['incorrect']} réponses incorrectes, "
        f"{quality['timeouts']} omissions et {quality['other_exclusions']} autres exclusions.</p>"
    ) if quality else ""
    uncertainty = ""
    if contrast and contrast["ci"][0] <= 0 <= contrast["ci"][1]:
        uncertainty = "<p>L’intervalle du contraste principal inclut zéro.</p>"
    return summary + table + quality_note + uncertainty


def curve_png(snapshot):
    if not snapshot["curve"]:
        return None

    from io import BytesIO

    from matplotlib.figure import Figure

    curve = snapshot["curve"]
    slopes = snapshot["slopes"]
    sizes = [item["size"] for item in curve]
    figure = Figure(figsize=(7.1, 4.1), layout="constrained", facecolor="white")
    axes = figure.subplots()
    axes.plot(sizes, [item["present"] for item in curve], "o-", color="#176858",
              linewidth=2, label="Cible présente")
    axes.plot(sizes, [item["absent"] for item in curve], "s-", color="#97491e",
              linewidth=2, label="Cible absente")
    axes.plot(sizes, [slopes["combined_intercept"] + slopes["combined"]["value"] * size for size in sizes],
              "--", color="#3d4859", linewidth=1.6, label="Ajustement combiné")
    axes.set(xlabel="Nombre de chiffres mémorisés", ylabel="Temps de réaction (ms)", xticks=sizes)
    axes.grid(axis="y", alpha=0.25)
    axes.spines[["top", "right"]].set_visible(False)
    axes.legend(frameon=False, loc="best")
    buffer = BytesIO()
    figure.savefig(buffer, format="png", dpi=125)
    return buffer.getvalue()


def notebook(snapshot, table, chart):
    def markdown(identifier, source):
        return {"cell_type": "markdown", "id": identifier, "metadata": {}, "source": source.splitlines(keepends=True)}

    def code(identifier, source, count, data=None):
        outputs = [{"output_type": "execute_result", "execution_count": count,
                    "metadata": {}, "data": data}] if data else []
        return {"cell_type": "code", "id": identifier, "metadata": {},
                "source": source.splitlines(keepends=True), "execution_count": count, "outputs": outputs}

    saved = repr(json.dumps(snapshot, ensure_ascii=False, allow_nan=False, indent=2))
    load = f"""import json
from pathlib import Path

snapshot_publie = json.loads({saved})
chemin = Path("data/analise/resume-rapport.json")
chemin_local = next((p for p in (chemin, Path("..") / chemin) if p.is_file()), None)
snapshot = json.loads(chemin_local.read_text(encoding="utf-8")) if chemin_local else snapshot_publie
"""
    cells = [
        markdown("objectif", f"# {TITLE}\n\n## Objectif\n\n{OBJECTIVE}"),
        markdown("methode", "## Méthode\n\n" + "\n\n".join(METHOD) + "\n\n" + SCOPE),
        markdown("source", "## Données agrégées\n\n"
                 "La cellule charge le dernier résumé local produit par l’analyse s’il est disponible. "
                 "Le résumé inclus dans le notebook permet de reproduire la version publiée."),
        code("charger", load, 1),
        markdown("resultats", "## Résultats"),
        code("tableau", "from IPython.display import HTML\n\n" + inspect.getsource(results_html)
             + "\nHTML(results_html(snapshot))\n", 2, {"text/html": table}),
        code("courbe", "from IPython.display import Image\n\n" + inspect.getsource(curve_png)
             + "\nfigure = curve_png(snapshot)\nImage(data=figure) if figure else None\n",
             3, {"image/png": base64.b64encode(chart).decode("ascii")} if chart else None),
        markdown("reference", f"## Comparaison historique\n\n{HISTORY} "
                 f"[Sternberg, 1966, figure 1]({ARTICLE})\n\n"
                 "Les données individuelles restent dans l’espace de travail privé. "
                 "[Plan d’analyse](plan.md) · [Rapport GitHub Pages]"
                 "(https://varanda-raf.github.io/hss-sternberg/rapport.html)"),
    ]
    return {
        "cells": cells,
        "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                     "language_info": {"name": "python", "file_extension": ".py", "mimetype": "text/x-python"}},
        "nbformat": 4,
        "nbformat_minor": 5,
    }


def page(table, chart):
    figure = (
        "<figure><img alt='Temps de réaction par nombre de chiffres et présence de la cible' "
        f"src='data:image/png;base64,{base64.b64encode(chart).decode('ascii')}'>"
        "<figcaption>Moyenne des temps par condition et ajustement linéaire combiné.</figcaption></figure>"
    ) if chart else ""
    method = "\n".join(f"<p>{paragraph}</p>" for paragraph in METHOD)
    return f"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{TITLE}</title>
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
<h1>{TITLE}</h1>
<p>{OBJECTIVE}</p>
<h2>Résultats</h2>
{table}
{figure}
<p>{SCOPE}</p>
<h2>Méthode</h2>
{method}
<h2>Comparaison historique</h2>
<p>{HISTORY} <a href="{ARTICLE}">Sternberg, 1966, figure 1</a></p>
<h2>Reproductibilité</h2>
<p>Le notebook contient le résumé agrégé utilisé pour ces résultats. Les données individuelles restent dans l’espace de travail privé.</p>
<p><a href="{REPOSITORY}/blob/main/analyse/rapport.ipynb">Notebook Jupyter</a> ·
<a href="{REPOSITORY}/blob/main/analyse/plan.md">Plan d’analyse</a></p>
</main>
</body>
</html>
"""


def main():
    source = ROOT / "data" / "analise" / "resume-rapport.json"
    if not source.is_file():
        raise SystemExit("Exécutez analyse/analyser.py avant d’exporter le rapport.")
    snapshot = json.loads(source.read_text(encoding="utf-8"))
    table = results_html(snapshot)
    chart = curve_png(snapshot)
    document = json.dumps(notebook(snapshot, table, chart), indent=1, ensure_ascii=False, allow_nan=False)
    write_atomic(ROOT / "analyse" / "rapport.ipynb", (document + "\n").encode("utf-8"))
    write_atomic(ROOT / "docs" / "rapport.html", page(table, chart).encode("utf-8"))


if __name__ == "__main__":
    main()
