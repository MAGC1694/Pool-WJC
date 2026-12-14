# Pool du Championnat mondial junior (WJC)

Site statique qui affiche le classement de votre pool, mis à jour automatiquement toutes les heures pendant le tournoi (26 décembre 2026 au 5 janvier 2027, Edmonton et Red Deer), ronde préliminaire et rondes éliminatoires comprises.

```
pool-wjc/
├── pool_wjc.py                  ← tout le pipeline (lecture Excel, stats, calcul, JSON)
├── requirements.txt
├── config/
│   ├── config.json              ← réglages de l'année (URL, barème, colonnes, alias)
│   ├── config.demo.json         ← même chose, pointée sur les données de démo
│   └── remplacements.json       ← blessures et retranchements (Joueur A -> Joueur B)
├── data/
│   ├── selections.xlsx          ← VOTRE export Microsoft Forms (à ajouter)
│   ├── manuel/
│   │   ├── stats_joueurs.csv    ← corrections manuelles des stats (prioritaires)
│   │   └── resultats.csv        ← résultats saisis à la main (prioritaires)
│   ├── cache/                   ← dernières données valides (repli si une source tombe)
│   ├── historique/              ← un instantané par jour (sert aux remplacements)
│   └── demo/                    ← jeu d'essai avec des joueurs fictifs
├── site/                        ← ce qui est publié sur GitHub Pages
│   ├── index.html
│   ├── style.css
│   ├── app.js
│   └── data/pool.json           ← produit par pool_wjc.py
├── outils/
│   ├── generer_demo.py          ← recrée le jeu de démo
│   └── construire_demo_autonome.py ← aperçu en un seul fichier HTML
├── tests/test_pool_wjc.py
└── .github/workflows/mise-a-jour.yml
```

## Comment ça marche

| Étape | Source | Repli si elle échoue |
|---|---|---|
| Sélections | `data/selections.xlsx` (Microsoft Forms) | — |
| Buts et passes de tous les joueurs | Tableau de stats du tournoi sur EliteProspects (toutes les pages) | cache du dernier passage valide, puis `data/manuel/stats_joueurs.csv` |
| Résultats de tous les matchs (W, OTW, OTL, L) | Page Wikipédia du tournoi, lue par l'API MediaWiki | cache, puis `data/manuel/resultats.csv` |

Pourquoi ces sources : depuis sa refonte, le site de l'IIHF n'affiche plus que les meneurs, pas la liste complète des joueurs. EliteProspects publie tous les joueurs du tournoi avec leurs noms accentués et un tableau stable. L'API de Wikipédia est faite pour être lue par des programmes, et ses pages de tournoi indiquent si chaque match s'est terminé en prolongation ou en tirs de barrage.

Robustesse :
- reprises automatiques (4 essais, délai croissant) sur les erreurs 429 et 5xx ;
- colonnes repérées par leur nom (Player, Team, G, A), pas leur position ;
- contrôle de vraisemblance : moins de 60 joueurs reçus, ou moins de la moitié du dernier passage, et les données sont rejetées ; on garde alors le cache ;
- le site affiche « en cache » ou « saisie manuelle » à côté de chaque source, avec l'âge des données ;
- les fichiers `data/manuel/*.csv` ont toujours le dernier mot : ils permettent de corriger une stat ou d'entrer un résultat à la main si une source reste en panne.

**Correspondance des noms** : `Connor Bedard (CAN)` est comparé aux stats officielles après suppression des accents, de la casse, des tirets et des apostrophes, toujours dans le même pays. Sont aussi acceptés : les mots dans un autre ordre (`BEDARD Connor`), le même nom de famille avec la même initiale, et une faute de frappe légère. Un nom introuvable donne 0 point et apparaît dans les avertissements du site. Ajoutez alors un alias dans `config.json` :

```json
"alias_joueurs": { "Matt Schaefer (CAN)": "Matthew Schaefer (CAN)" }
```

**Statut actif ou éliminé** : déduit des matchs. Une équipe est éliminée si elle n'est pas en quart de finale une fois la ronde préliminaire terminée, ou si elle perd un quart. Le perdant d'une demi-finale reste en lice jusqu'au match de bronze. Les médaillés sont affichés Or, Argent et Bronze. On peut forcer un statut avec `"statut_equipes_force": {"NOR": "elimine"}`.

## Étapes de mise en place

### 1. Préparer le formulaire Microsoft Forms
- Une question **Nom** (texte).
- Une question à choix par ronde. Chaque choix est écrit exactement `Prénom Nom (PAYS)`, par exemple `Connor Bedard (CAN)`.
- Une question **Équipe nationale** avec des choix comme `Canada (CAN)`.
- Le script repère seul les colonnes des rondes (valeurs `Nom (PAYS)`) et celle de l'équipe (valeurs qui sont un pays). Pour imposer les colonnes, remplissez `colonnes_rondes` et `colonne_equipe` dans `config.json`.
- Si un participant soumet deux fois, sa dernière réponse est gardée.

### 2. Tester en local avec la démo
```bash
python -m venv .venv && source .venv/bin/activate      # Windows : .venv\Scripts\activate
pip install -r requirements.txt
python -m pytest -q                                       # 18 tests
python outils/generer_demo.py
python pool_wjc.py --config config/config.demo.json --hors-ligne
python -m http.server -d site 8000                        # ouvrir http://localhost:8000
```

### 3. Vérifier les sources avant le 26 décembre
Depuis la v1.10.5, la source EliteProspects est désactivée (`"joueurs_eliteprospects": ""`) : elle refuse les serveurs de GitHub (403). Les stats des joueurs viennent des feuilles de match (`data/…/manuel/stats_joueurs.csv`). Pour la réactiver un jour depuis un ordinateur à la maison, remettez l'adresse de la page de stats.

Les pages de 2027 n'auront de stats qu'au premier match. Pour valider le script dès maintenant, pointez temporairement `config.json` sur l'édition 2026 :
```json
"joueurs_eliteprospects": "https://www.eliteprospects.com/league/wjc-20/stats/2025-2026",
"matchs_wikipedia_page": "2026_World_Junior_Ice_Hockey_Championships"
```
puis lancez `python pool_wjc.py --diagnostic`. Vous devriez voir environ 220 joueurs et 29 matchs. Remettez ensuite les valeurs 2026-2027 et 2027. Refaites un `--diagnostic` le 26 décembre au soir.

Remplacez aussi `"contact"` par votre adresse : Wikipédia demande un contact dans l'en-tête des robots.

### 4. Créer le dépôt GitHub
1. Créez un dépôt (par exemple `pool-wjc`) et poussez-y ce dossier.
2. Ajoutez votre export : `data/selections.xlsx`.
   > **Confidentialité** : le site ne publie jamais les courriels, mais dans un dépôt public le fichier Excel lui-même est visible. Supprimez les colonnes de courriel avant de le pousser. Autre option : un dépôt privé, mais Pages sur un dépôt privé demande un forfait GitHub payant.
3. **Settings › Pages › Build and deployment › Source : GitHub Actions**.
4. **Settings › Actions › General › Workflow permissions : Read and write permissions**.
5. Onglet **Actions › Mise à jour du pool WJC › Run workflow** pour un premier passage. L'adresse du site s'affiche dans le résumé du job (`https://<vous>.github.io/pool-wjc/`).

### 5. Automatisation
Le workflow `.github/workflows/mise-a-jour.yml` :
- s'exécute toutes les heures du 26 décembre au 6 janvier, et chaque fois que vous poussez un changement aux sélections, à la config ou au site ;
- lance les tests, récupère les stats, recalcule et enregistre `data/cache` et `data/historique` dans le dépôt (ce sont eux qui protègent l'historique) ;
- publie `site/` sur GitHub Pages.

Pour une fréquence plus élevée pendant les matchs, ajoutez par exemple `- cron: "37 17-23,0-6 26-31 12 *"` (aux 30 minutes, de 10 h à 23 h, heure d'Edmonton). GitHub peut retarder un cron de 5 à 30 minutes quand ses serveurs sont chargés : c'est normal.

## Pendant le tournoi

**Remplacement (blessure ou retranchement)** : ajoutez une entrée dans `config/remplacements.json` puis poussez :
```json
{
  "remplacements": [
    { "participant": "Julie Tremblay", "sortant": "Joueur A (CAN)", "entrant": "Joueur B (CAN)",
      "date": "2026-12-30", "note": "Blessure" }
  ]
}
```
- `participant` : `"*"` applique le remplacement à tous ceux qui ont choisi le joueur sortant.
- `date` : premier jour (heure d'Edmonton) où l'entrant compte. Le sortant garde ses points cumulés jusqu'à la veille, et l'entrant ne marque qu'à partir de cette date. Le calcul s'appuie sur les instantanés quotidiens de `data/historique/`.
- Si le remplacement porte sur une date antérieure au premier instantané, précisez les valeurs : `"stats_sortant_gelees": {"buts": 1, "passes": 2}` et `"stats_entrant_au_depart": {"buts": 0, "passes": 1}`.
- Vous pouvez aussi utiliser un onglet **Remplacements** dans l'Excel (colonnes Participant, Sortant, Entrant, Date, Note).

**Une source est en panne** : le site continue avec les dernières données valides. Pour corriger à la main :
- `data/manuel/stats_joueurs.csv` : `joueur,buts,passes,mj`, par exemple `Connor Bedard (CAN),3,4,4` ;
- `data/manuel/resultats.csv` : `ronde,equipe1,equipe2,buts1,buts2,decision`, par exemple `quart,CAN,SWE,3,2,OT`. Les rondes possibles sont `preliminaire`, `quart`, `demi`, `bronze` et `finale` ; les décisions `REG`, `OT` et `SO`.

**Feuille Google Sheets (stats saisies à la main, sans toucher à GitHub)** : créez une feuille avec les colonnes `joueur | buts | passes | mj` (et, au besoin, une deuxième feuille `ronde | equipe1 | equipe2 | buts1 | buts2 | decision`). Dans Google Sheets : **Fichier › Partager › Publier sur le Web**, choisissez l'onglet, puis le format **Valeurs séparées par des virgules (.csv)**, et copiez le lien dans `config.json` (`feuille_stats_csv` ou `feuille_resultats_csv`). Le site relit la feuille toutes les heures. Ordre de priorité : source automatique < feuille Google < fichiers `data/manuel`.

**Scores partiels** : un score lu sur Wikipédia n'est compté que 3 heures après le début du match (`delai_resultat_heures`), pour éviter de compter un score saisi en direct.

**Si EliteProspects bloque les robots** (une erreur 403 dans le journal de l'Action) : le site affiche « en cache ». Lancez le script depuis votre ordinateur, où une adresse résidentielle passe en général, puis poussez `data/cache` ; ou saisissez les stats de vos joueurs repêchés dans `stats_joueurs.csv`. Une requête par page et par heure reste une charge très légère, mais respectez les conditions d'utilisation du site.

## Barème et bris d'égalité
- Joueurs : but = 1 pt, passe = 1 pt.
- Équipe : victoire en temps réglementaire 3 pts, victoire en prolongation ou tirs de barrage 2 pts, défaite en prolongation ou tirs de barrage 1 pt, défaite en temps réglementaire 0 pt, sur tous les matchs y compris les rondes éliminatoires.
- Égalité : aucun bris pendant le tournoi ; les participants à égalité de points partagent le même rang (marqué « É »). Une fois la finale jouée : meilleur classement final de l'équipe nationale choisie (or, argent, bronze, 4e, perdants des quarts, autres) ; si l'égalité persiste, la position reste partagée. Même règle pour le podium du Hall of Fame.

Tout se règle dans `config.json` (`points`).
