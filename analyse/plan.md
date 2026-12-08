# Plan d'analyse

## Mesures et comparaisons

1. Pour chaque participant, type de symbole et taille de série, calculer le taux de décisions correctes et le temps de décision médian sur les essais corrects et valides. Présenter les résultats des six longueurs.
2. Pour les chiffres, la comparaison principale est **6 − 2**. Calculer la différence de médianes par participant, puis sa moyenne et son intervalle de confiance à 95 %. Recruter au moins dix personnes distinctes dont la session chiffres permet de calculer les deux médianes.
3. Calculer le même contraste pour les symboles abstraits et comparer les deux groupes de façon descriptive si chacun choisit son test. Le choix du test, la similarité visuelle et la facilité à nommer les éléments peuvent influer sur la comparaison.
4. Pour la comparaison exploratoire présentiel-distance, comparer le contraste **6 − 2** des chiffres entre les groupes et montrer les observations individuelles si les deux modalités sont représentées. Les résultats portent sur les conditions observées, qui peuvent différer par le matériel, l'environnement et le recrutement.

Pour rapprocher le résultat de celui de Sternberg, tracer aussi le temps de réaction en fonction des six longueurs et estimer la pente en millisecondes par élément, en commençant par les chiffres. Les 37,9 ms par chiffre de l'expérience 1 fournissent un repère historique. Le matériel, les étapes de l'essai et le nombre d’essais diffèrent entre les deux protocoles. [Sternberg, 1966, fig. 1](https://doi.org/10.1126/science.153.3736.652)

## Règles d’inclusion arrêtées le 30 novembre 2026

1. Retenir les sessions `study` du protocole 5 avec le statut `complete` et 36 essais `test`. Les deux essais d’entraînement vérifient les consignes. L’unité d’analyse est la personne.
2. Écarter les essais avec perte de focus et les réponses enregistrées en moins de **150 ms**. Le seuil de 150 ms est un choix méthodologique du projet. La règle initiale comptait les omissions parmi les erreurs pour l’exactitude. Pour les médianes, utiliser les réponses correctes dont le temps est compris entre 150 et 4 000 ms.
3. Pour le contraste **6 − 2**, exiger au moins **trois réponses correctes et valides** à chacune de ces deux longueurs. Rapporter le nombre de personnes et d’essais exclus, par motif et par modalité.
4. Quand un e-mail normalisé correspond à plusieurs sessions admissibles, conserver la première session `study` selon `recebido_em_utc` dans le registre privé. En cas d’égalité, utiliser `session_id` dans l’ordre lexicographique. Une participation pilote laisse la personne admissible à l’étude principale. En cas de retour manuel, rapprocher le `session_id` du participant dans le registre privé avant de compter la session.

## Révision des règles d’exclusion le 8 décembre 2026

Pour toutes les sessions, écarter des analyses de vitesse et d’exactitude les essais avec perte de focus ou omission. Le champ `focus_lost` signale une page masquée ou hors focus au début de l’essai, ou un passage à cet état pendant l’essai. La valeur `timeout` du champ `response` indique l’absence de réponse « Oui » ou « Non » pendant les quatre secondes suivant l’apparition de la cible. Lorsque les deux marques sont présentes, compter une seule exclusion au titre de la perte de focus.

Calculer l’exactitude à partir des réponses explicites dont le temps est admissible. Conserver les omissions et pertes de focus comme catégories distinctes pour le contrôle de la qualité. Cette révision a été décidée après examen de la collecte.

## Analyse de sensibilité ajoutée le 1er décembre 2026

Calculer en parallèle le contraste chiffres **6 − 2** en ajoutant la session pilote désignée, si elle respecte les mêmes critères techniques et correspond à une personne distincte des participants retenus dans les données `study`. Conserver son étiquette `pilot` dans le CSV original. Présenter l’effectif et le résultat des deux analyses. L’objectif de dix personnes s’applique à l’analyse principale.

Le 7 décembre 2026, une session pilote sur les chiffres a été intégrée à l’analyse principale après accord de la participante et application des mêmes critères d’admissibilité. Cette décision a été prise après le début de la collecte. Le fichier privé `data/.analysis-local.json` désigne cette session avec la clé `promoted_pilot_session`. Si une session `study` admissible existe pour la même personne, elle est utilisée. Le tableau de bord compare l’analyse principale au résultat obtenu sur les seules sessions de la collecte régulière.

Le rapport privé est généré par [analyser.py](analyser.py). Pour chaque longueur, il affiche la moyenne des médianes de temps individuelles et la moyenne des taux d’exactitude individuels. L’intervalle à 95 % du contraste est calculé par la distribution t de Student sur les différences individuelles.

## Comparaison exploratoire avec Sternberg ajoutée le 2 décembre 2026

Pour les sessions chiffres retenues dans la collecte principale, calculer par personne et par longueur la moyenne des temps de réponse corrects pour chaque condition de présence de la cible. La condition combinée moyenne à poids égaux les conditions cible présente et cible absente. Exiger au moins un temps valide par cellule pour que les ajustements soient comparables sur les mêmes personnes et les mêmes longueurs. Ajuster des droites par moindres carrés sur les longueurs 1 à 6, puis répéter sur 2 à 6 comme dans la comparaison historique qui écarte les listes d’un seul élément. [Sternberg, 1966, figure 1 et note 6](https://doi.org/10.1126/science.153.3736.652)

Rapporter les pentes et les intercepts moyens, ainsi que l’intervalle de confiance à 95 % de la pente moyenne et de la différence appariée de pentes (cible absente moins cible présente). Comme vérifications de sensibilité, utiliser les médianes à la place des moyennes par cellule et recalculer la pente en retirant successivement chaque personne.

## Figures complémentaires

Pour la position sérielle, retrouver le rang de la cible dans la série présentée, parmi les essais corrects avec cible présente. Calculer par personne le temps médian à chaque position, puis présenter la moyenne de ces médianes pour chaque longueur. Le contraste entre dernière et première positions est calculé pour les personnes ayant au moins un temps valide aux deux positions de la même longueur. La position influence aussi le délai depuis la présentation de l’élément. [Sternberg, 1969, fig. 5](https://web.stanford.edu/class/psych205/papers/Sternberg-1969.pdf#page=9)

Décrire le temps médian et l’exactitude des deux groupes de stimuli par longueur. Refaire la comparaison parmi les personnes qui ont utilisé exclusivement la souris lors des essais corrects dont le temps est valide. Pour les chiffres, calculer les taux de cibles manquées et de fausses alarmes sur les réponses admissibles de leurs conditions respectives.

Afficher les intervalles de confiance à 95 % du contraste apparié **6 − 2** et des pentes par condition. Compter séparément les réponses correctes avec un temps valide, les erreurs, les omissions et les motifs d’exclusion du temps. Les figures publiques agrègent les estimations dès que trois personnes contribuent.

Le fichier privé `data/analise/tempos-de-reacao.csv` conserve les essais de test des sessions sélectionnées, le temps brut, le temps retenu et le statut du nettoyage. La colonne `session_type` indique l’origine de la session. La colonne `analysis_group` indique si la session est retenue pour le groupe principal (`main`) ou uniquement pour l’analyse de sensibilité (`sensitivity`).

## CSV des sessions

Une ligne correspond à un essai. Les valeurs de `mode` sont `presentiel` et `distance`. Chaque CSV contient un seul type de stimulus.

Le fichier commence par les colonnes utiles à la lecture des essais, dont `set_size`, `correct` et `rt_ms`. Les nouveaux exports utilisent `;` comme séparateur, `,` pour les décimales et UTF-8 avec BOM. Dans Excel, si l’ouverture affiche une seule colonne, importer avec **Données → À partir d’un fichier texte/CSV** et choisir `;`. Pour les anciens fichiers dont l’en-tête commence par `session_id,`, utiliser `,` comme séparateur de colonnes et `.` pour les décimales.

| Colonne | Valeur |
| --- | --- |
| `session_id`, `session_type`, `protocol_version`, `mode` | Identifiant aléatoire, session `pilot` ou `study`, version et modalité |
| `stimulus_type` | `digits` ou `symbols` |
| `session_status`, `session_duration_ms` | État `complete` ou `time_limit` et durée chronométrée jusqu’à la fin ou la limite |
| `trial_phase`, `block` | `practice` (bloc 0) ou `test` (blocs 1 à 3) |
| `trial`, `set_size`, `sequence`, `probe` | Numéro d'essai, longueur, suite présentée et symbole de test |
| `target_present`, `response`, `correct` | Présence de la cible, réponse « oui » ou « non » et exactitude |
| `rt_ms`, `focus_lost` | Temps de décision et perte de focus avant ou au moment de la décision |
| `response_input` | Type d'entrée rapporté lors de l'activation du bouton |
| `viewport_width`, `viewport_height`, `browser` | Taille de la fenêtre et description du navigateur |

Une décision absente est codée `timeout`, avec un temps de réponse vide. Une session terminée comporte 38 lignes d’essai. Le CSV d’une session arrêtée à la limite contient les essais déjà terminés. Les identifiants `s01` à `s10` renvoient aux tracés de [trials.js](../docs/trials.js). Les CSV des prototypes précédents peuvent avoir d'autres colonnes. Les résultats publiés seront agrégés. Garder les fichiers individuels dans `data/`.
