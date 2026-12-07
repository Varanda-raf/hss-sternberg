# Recherche en mémoire à court terme

Projet HSS « Approches expérimentales de la cognition », inspiré de la tâche de Sternberg. Nous étudions le temps de reconnaissance selon la longueur de la série. Deux tests séparés permettent d'examiner les performances avec des chiffres et avec des symboles abstraits.

Le rapport présente la méthode, les résultats et leur interprétation. Le notebook permet de reproduire les tableaux et la figure à partir du résumé agrégé. [Rapport GitHub Pages](https://varanda-raf.github.io/hss-sternberg/rapport.html) · [Notebook Jupyter](analyse/rapport.ipynb)

## Lancer ou partager le test

- [Démonstration avec export manuel](https://varanda-raf.github.io/hss-sternberg/) sur téléphone ou ordinateur.
- [Démonstration pilote avec export manuel](https://varanda-raf.github.io/hss-sternberg/?pilot=1), qui marque le CSV `pilot`.

Chaque personne choisit une seule version, chiffres familiers ou symboles abstraits. Elle réalise 2 essais d’entraînement et 36 essais de test, avec des séries de 1 à 6 éléments. Le parcours chronométré dure environ 7 minutes si chaque délai de réponse est utilisé en entier. Il s’arrête dans tous les cas à la limite de 10 minutes après le démarrage.

Avec un lien d’invitation de collecte, le résultat est envoyé automatiquement à la fin du test et l’écran confirme sa réception. Le téléchargement d’une copie reste possible. Le lien pilote ci-dessus permet de vérifier le parcours et de télécharger le CSV pour un retour manuel. Si la limite est atteinte, le CSV reprend les essais déjà terminés et signale la session incomplète.

Le lien d’invitation demande le nom et l’e-mail avant le démarrage du test. Le collecteur enregistre les réponses et l’identification séparément, avec un identifiant de session aléatoire commun. Sur le poste du responsable, exécuter `./collecte/recuperar-csvs.ps1` dans PowerShell 7 pour rapatrier les CSV dans `data/piloto/` ou `data/coleta/` et les identifications dans `data/identificacao/participantes.tsv`. Le registre indique l’heure de réception et signale les adresses répétées au sein d’une même phase, indépendamment des majuscules. La commande utilise la configuration privée locale `data/.collector-local.json`.

Pour lancer la même version localement, exécuter depuis la racine du dépôt, avec Python 3 :

```sh
python -m http.server --bind 127.0.0.1 --directory docs 8000
```

Ouvrir ensuite [la page locale](http://127.0.0.1:8000/) pour une session en présentiel, ou [la page pilote locale](http://127.0.0.1:8000/?pilot=1) pour une vérification. Les sessions locales portent le code `presentiel` et les sessions sur le lien public, `distance`. La tâche ne requiert aucune bibliothèque JavaScript externe.

## Plan du pilote et de la collecte

1. Utiliser le lien d’invitation pilote pour les vérifications sur les appareils et les conditions exploratoires.
2. Envoyer le lien d’invitation `study` par message privé. Pour obtenir ce lien sur le poste du responsable, exécuter les commandes suivantes à la racine du dépôt dans PowerShell 7.

```powershell
$collecteur = Get-Content -Raw -LiteralPath 'data/.collector-local.json' | ConvertFrom-Json
"https://varanda-raf.github.io/hss-sternberg/?study=1#collecte=$($collecteur.study)"
```

3. Suivre le nombre de sessions chiffres admissibles avec les règles du [plan d’analyse](analyse/plan.md). Conserver les CSV dans `data/`, ignoré par Git. Si un paramètre expérimental change, incrémenter `protocol_version`.

Exemple d’invitation après le pilote

> Bonjour ! Je vous invite à faire un court test de mémoire pour un projet de cours. Pour participer à la comparaison principale, choisissez les chiffres. Prévoyez jusqu’à 10 minutes pour le test. Votre résultat sera envoyé automatiquement à la fin. Merci !

Joindre le lien d’invitation `study` à ce message.

## Gestion des données et rapport

Répondre aux demandes de retrait reçues dans la conversation privée d’invitation. Après vérification du participant, la commande `./collecte/effacer-session.ps1 -SessionId <identifiant>` efface une session du collecteur et les copies rapatriées dans le projet. Le responsable efface les fichiers individuels et les identifiants au plus tard 30 jours après la remise du rapport. À la clôture, vérifier aussi les copies de travail.

Pour mettre à jour l’analyse sur le poste du responsable, installer les dépendances avec `python -m pip install -r analyse/requirements.txt` (Python 3.11 ou ultérieur), puis lancer `./analyse/atualizar.ps1` dans PowerShell 7. Le tableau de bord en français et le résumé agrégé sont générés dans `data/analise/`. Le [plan d’analyse](analyse/plan.md) décrit le traitement de la session pilote.

Les scripts et leurs messages sont en français. Les chemins des données locales, les colonnes CSV et les clés du collecteur conservent leurs noms pour la compatibilité avec les données et les invitations existantes.

Le notebook utilise le résumé local le plus récent lorsque ses cellules sont exécutées depuis le dépôt ou le dossier `analyse/`. Il inclut aussi le résumé de la version publiée, utilisable sur un autre poste avec Jupyter et Matplotlib. Pour préparer une publication, lancer `python analyse/exporter_rapport.py`, relire le notebook et la page, puis publier les deux fichiers générés par Git. Vérifier ce qu’un lecteur pourrait déduire en comparant deux versions publiques successives.

La commande `python analyse/exporter_rapport.py --prive` génère le rapport complet dans `data/analise/`. Pour une mise à jour des effectifs publics entre deux analyses publiées, utiliser `python analyse/exporter_rapport.py --effectifs-seuls`. Cette option lit la cohorte publiée dans le notebook du dépôt et affiche les effectifs actuels à côté des derniers résultats chiffrés.

## Organisation

- [Protocole](protocole.md) — déroulement des essais, modalités de passation et pilote.
- [Plan d'analyse](analyse/plan.md) — mesures, comparaison des modalités et format des données.
- [Code de la tâche](docs/experiment.js) — chronométrage, décision et export.
- [Génération des essais](docs/trials.js) — stimuli et équilibre des essais.

GitHub Pages publie la version web depuis `docs/`. Les données individuelles de collecte sont conservées hors publication.
