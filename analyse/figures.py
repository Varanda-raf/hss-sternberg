"""Tracer les analyses complémentaires à partir du résumé agrégé."""

from io import BytesIO

from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter


VERT = "#176858"
OCRE = "#97491e"
BLEU = "#405c80"
GRIS = "#526073"
STIMULI = (("digits", "Chiffres", VERT, "o"), ("symbols", "Symboles abstraits", OCRE, "s"))

FIGURES = (
    ("positions", "Position de la cible dans la série",
     "Temps de réaction pour les réponses correctes lorsque la cible est présente. "
     "Chaque point représente une moyenne des médianes individuelles et son IC à 95 %. "
     "La position dans la série détermine aussi le temps écoulé depuis la présentation de l’élément."),
    ("debut_fin", "Première et dernière positions",
     "Pour chaque longueur, on compare les temps médians de la même personne aux deux positions. "
     "Une différence positive signifie que la réponse était plus lente à la dernière position. "
     "Les barres représentent les IC à 95 % des différences moyennes."),
    ("stimuli", "Chiffres et symboles abstraits",
     "Les courbes montrent la moyenne des temps médians individuels et la moyenne des taux individuels "
     "de réponses correctes. La seconde ligne est limitée aux personnes ayant utilisé la souris pour "
     "toutes leurs réponses correctes dont le temps est valide. La comparaison est descriptive, "
     "car les participants ont choisi leur version du test."),
    ("exactitude", "Exactitude, erreurs et omissions",
     "Pour les chiffres, les taux sont calculés par personne et par longueur. "
     "Les cibles manquées et les fausses alarmes sont des réponses explicites erronées, rapportées "
     "aux essais avec cible présente et absente, respectivement. Les omissions admissibles entrent dans "
     "le taux d’erreur et sont rapportées à l’ensemble des essais admissibles dans le panneau de droite."),
    ("contraste", "Contraste principal entre six et deux chiffres",
     "Chaque personne contribue par la différence entre ses deux temps médians. "
     "Le point représente la moyenne de ces différences et la barre son IC à 95 %. "
     "Une valeur positive correspond à un temps plus long pour six chiffres."),
    ("pentes", "Pentes selon la présence de la cible",
     "Les pentes sont estimées par personne puis moyennées. Le panneau de droite présente la différence "
     "appariée entre les deux pentes. Les deux intervalles de longueurs montrent l’influence des listes "
     "d’un seul chiffre. Les barres représentent les IC à 95 %."),
    ("qualite", "Qualité des essais par type de stimulus",
     "Les barres montrent la proportion de chaque statut parmi les essais de test des sessions retenues. "
     "Le tableau donne les effectifs par motif. Les essais d’entraînement sont exclus du décompte."),
)


def style_axe(axe, direction="y"):
    axe.spines[["top", "right"]].set_visible(False)
    axe.set_axisbelow(True)
    axe.grid(axis=direction, color="#e1e7e5")
    format_nombre = FuncFormatter(lambda valeur, _: f"{valeur:g}".replace(".", ","))
    if direction == "x":
        axe.xaxis.set_major_formatter(format_nombre)
    else:
        axe.yaxis.set_major_formatter(format_nombre)


def ajouter_courbe(axe, points, libelle, couleur, marqueur="o", avec_ic=False):
    abscisses = [point["x"] for point in points]
    ordonnees = [
        point["estimation"]["value"] if point["estimation"] else float("nan")
        for point in points
    ]
    axe.plot(abscisses, ordonnees, label=libelle, color=couleur, marker=marqueur, linewidth=1.6)
    if avec_ic:
        for point in points:
            if point["estimation"]:
                minimum, maximum = point["estimation"]["ci"]
                axe.vlines(point["x"], minimum, maximum, color=couleur, linewidth=1.2)


def ajouter_intervalle(axe, ordonnee, estimation, couleur, marqueur="o"):
    if estimation is None:
        return
    valeur = estimation["value"]
    minimum, maximum = estimation["ci"]
    axe.errorbar(
        valeur, ordonnee, xerr=[[valeur - minimum], [maximum - valeur]],
        fmt=marqueur, color=couleur, linewidth=1.7, capsize=3, markersize=6,
    )


def libelle_effectifs(libelle, points):
    effectifs = [point["n"] for point in points if point["estimation"]]
    if not effectifs:
        return libelle
    bas, haut = min(effectifs), max(effectifs)
    effectif = str(bas) if bas == haut else f"{bas} à {haut}"
    return f"{libelle} (n={effectif})"


def tracer_positions(courbes):
    figure = Figure(figsize=(9.2, 5.2), layout="constrained")
    axes = figure.subplots(2, 3, sharey=True).ravel()
    for axe, courbe in zip(axes, courbes):
        points = courbe["positions"]
        style_axe(axe)
        ajouter_courbe(axe, points, "Cible présente", VERT, avec_ic=True)
        axe.set_title(f"{courbe['longueur']} chiffres", fontsize=11, loc="left")
        axe.set_xticks(
            [point["x"] for point in points],
            [f"{point['x']}\n(n={point['n']})" for point in points],
            fontsize=8,
        )
    for axe in axes[len(courbes):]:
        axe.set_visible(False)
    figure.supxlabel("Position de la cible et nombre de personnes", fontsize=10)
    figure.supylabel("Temps de réaction (ms)", fontsize=10)
    return figure


def tracer_debut_fin(points):
    figure = Figure(figsize=(7.1, 3.6), layout="constrained")
    axe = figure.subplots()
    style_axe(axe, "x")
    axe.axvline(0, color=GRIS, linewidth=1.1, linestyle="--")
    for indice, point in enumerate(points):
        ajouter_intervalle(axe, indice, point["estimation"], VERT)
    axe.set_yticks(range(len(points)), [f"{point['x']} chiffres (n={point['n']})" for point in points])
    axe.invert_yaxis()
    axe.set_xlabel("Dernière position moins première position (ms)")
    return figure


def tracer_stimuli(donnees):
    figure = Figure(figsize=(9.2, 6.1), layout="constrained")
    axes = figure.subplots(2, 2, sharex=True, sharey="col")
    for ligne, (modalite, libelle) in enumerate((("toutes", "Tous les modes de saisie"), ("souris", "Souris"))):
        for colonne, (mesure, unite) in enumerate((("temps", "Temps de réaction (ms)"), ("exactitude", "Exactitude (%)"))):
            axe = axes[ligne, colonne]
            style_axe(axe)
            for stimulus, nom, couleur, marqueur in STIMULI:
                points = donnees[modalite][stimulus][mesure]
                ajouter_courbe(axe, points, libelle_effectifs(nom, points), couleur, marqueur)
            axe.set_title(libelle, loc="left", fontsize=11)
            axe.set_ylabel(unite)
            axe.set_xticks(range(1, 7))
            if mesure == "exactitude":
                axe.set_ylim(0, 105)
            axe.legend(loc="best", frameon=False, fontsize=8)
    figure.supxlabel("Longueur de la série", fontsize=10)
    return figure


def tracer_exactitude(donnees):
    figure = Figure(figsize=(9.2, 3.8), layout="constrained")
    gauche, droite = figure.subplots(1, 2, sharex=True)
    for axe in (gauche, droite):
        style_axe(axe)
        axe.set_xticks(range(1, 7))
        axe.set_xlabel("Nombre de chiffres")
    gauche.set_ylabel("Réponses correctes (%)")
    gauche.set_ylim(0, 105)
    droite.set_ylabel("Erreurs et omissions (%)")
    for axe, mesure, nom, couleur, marqueur in (
        (gauche, "correctes_present", "Cible présente", VERT, "o"),
        (gauche, "correctes_absent", "Cible absente", OCRE, "s"),
        (droite, "faux_negatifs", "Cibles manquées", VERT, "o"),
        (droite, "faux_positifs", "Fausses alarmes", OCRE, "s"),
        (droite, "omissions", "Omissions", BLEU, "^"),
    ):
        points = donnees[mesure]
        ajouter_courbe(axe, points, libelle_effectifs(nom, points), couleur, marqueur)
    droite.set_ylim(bottom=0)
    for axe in (gauche, droite):
        axe.legend(frameon=False, fontsize=8)
    return figure


def tracer_contraste(donnees):
    figure = Figure(figsize=(7.1, 2.4), layout="constrained")
    axe = figure.subplots()
    style_axe(axe, "x")
    axe.axvline(0, color=GRIS, linewidth=1.1, linestyle="--")
    ajouter_intervalle(axe, 0, donnees["estimation"], VERT)
    axe.set_yticks([0], [f"Contraste apparié (n={donnees['n']})"])
    axe.set_ylim(-0.65, 0.65)
    axe.set_xlabel("Six chiffres moins deux (ms)")
    return figure


def tracer_pentes(plages):
    figure = Figure(figsize=(9.2, 3.6), layout="constrained")
    gauche, droite = figure.subplots(1, 2, sharey=True)
    for axe in (gauche, droite):
        style_axe(axe, "x")
        axe.axvline(0, color=GRIS, linewidth=1.1, linestyle="--")
    for indice, plage in enumerate(plages):
        ajouter_intervalle(gauche, indice - 0.12, plage["presente"], VERT)
        ajouter_intervalle(gauche, indice + 0.12, plage["absente"], OCRE, "s")
        ajouter_intervalle(droite, indice, plage["difference"], BLEU)
    gauche.set_yticks(range(len(plages)), [f"{plage['plage']} chiffres (n={plage['n']})" for plage in plages])
    gauche.set_ylim(len(plages) - 0.5, -0.5)
    gauche.set_xlabel("Pente (ms/chiffre)")
    droite.set_xlabel("Pente cible absente moins cible présente (ms/chiffre)")
    gauche.plot([], [], "o", color=VERT, label="Cible présente")
    gauche.plot([], [], "s", color=OCRE, label="Cible absente")
    gauche.legend(frameon=False, fontsize=8, loc="lower right")
    return figure


def tracer_qualite(groupes):
    figure = Figure(figsize=(8, 4), layout="constrained")
    axe, axe_tableau = figure.subplots(2, 1, height_ratios=(1, 1.1))
    motifs = (
        ("corrects", "Temps valides, réponses correctes", VERT),
        ("erreurs", "Réponses incorrectes", OCRE),
        ("omissions", "Omissions", BLEU),
        ("perte_focus", "Perte de focus", "#9d6385"),
        ("temps_invalide", "Temps invalide ou trop bref", "#805e17"),
    )
    if any(groupe.get("omissions_ecartees") for groupe in groupes.values()):
        motifs = (*motifs, ("omissions_ecartees", "Omissions écartées", "#526073"))
    groupes_affiches = [(nom, groupes[cle]) for cle, nom, _, _ in STIMULI if cle in groupes]
    style_axe(axe, "x")
    axe_tableau.set_axis_off()
    axe.set(xlim=(0, 100), xlabel="Part des essais de test (%)")
    axe.set_yticks(
        range(len(groupes_affiches)),
        [f"{nom}\n{groupe['n']} pers. · {groupe['total']} essais" for nom, groupe in groupes_affiches],
    )
    axe.invert_yaxis()
    for indice, (_, groupe) in enumerate(groupes_affiches):
        debut = 0
        for cle, _, couleur in motifs:
            largeur = 100 * groupe.get(cle, 0) / groupe["total"]
            axe.barh(indice, largeur, left=debut, height=0.56, color=couleur)
            debut += largeur
    if groupes_affiches:
        largeurs_colonnes = [0.52, 0.19, 0.29] if len(groupes_affiches) == 2 else [0.68, 0.32]
        tableau = axe_tableau.table(
            cellText=[[libelle, *[groupe.get(cle, 0) for _, groupe in groupes_affiches]] for cle, libelle, _ in motifs],
            colLabels=["Statut", *[nom for nom, _ in groupes_affiches]],
            colWidths=largeurs_colonnes,
            loc="center", cellLoc="left", colLoc="left", bbox=(0, 0, 1, 1),
        )
        tableau.auto_set_font_size(False)
        tableau.set_fontsize(9)
        for (ligne, colonne), cellule in tableau.get_celld().items():
            cellule.set_edgecolor("#e1e7e5")
            if ligne == 0:
                cellule.set_facecolor("#e5eeea")
            elif colonne == 0:
                cellule.set_facecolor("#f6f8f7")
                cellule.get_text().set_color(motifs[ligne - 1][2])
    else:
        axe.text(50, 0.5, "Effectif insuffisant", ha="center")
    return figure


def construire_figures_complementaires(resume):
    donnees = resume.get("figures_complementaires")
    if not donnees:
        return {}
    traceurs = {
        "positions": tracer_positions,
        "debut_fin": tracer_debut_fin,
        "stimuli": tracer_stimuli,
        "exactitude": tracer_exactitude,
        "contraste": tracer_contraste,
        "pentes": tracer_pentes,
        "qualite": tracer_qualite,
    }
    graphiques = {}
    for identifiant, _, _ in FIGURES:
        with BytesIO() as tampon:
            traceurs[identifiant](donnees[identifiant]).savefig(tampon, format="png", dpi=116)
            graphiques[identifiant] = tampon.getvalue()
    return graphiques
