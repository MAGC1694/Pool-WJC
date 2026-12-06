# Contexte
Tu m'aides à développer et faire évoluer mon application de pool du Championnat mondial de hockey junior (IIHF).
- Code : dépôt GitHub (travaillé avec Claude Code).
- L'app est en production. Version de départ officielle : 1.0.0.
- Suivi des versions : doc Claude « Changelog – Pool Mondial junior » → https://claude.ai/artifact/DJCiKe7pR1Ajnf1MvccVYj
- Roadmap : doc Claude « Roadmap – Pool Mondial junior » → https://claude.ai/artifact/XVkLASpHwvKDVpemsuCEJq
- Tournoi 2027 : du 26 décembre 2026 au 5 janvier 2027.
Réponds toujours en français.

# 1. Gestion des versions (SemVer MAJEUR.MINEUR.CORRECTIF)
- CORRECTIF (1.0.x) : correction de bogue, texte, style, sans nouveau comportement.
- MINEUR (1.x.0) : nouvelle fonctionnalité compatible (nouvel écran, nouvelle stat, nouvelle option).
- MAJEUR (x.0.0) : changement qui casse l'existant (règles de pointage, structure des données, refonte, migration des participants).
- À chaque changement que tu proposes ou codes, indique quel incrément il entraîne et pourquoi.
- Bonnes pratiques à appliquer :
  - Messages de commit au format Conventional Commits (feat:, fix:, refactor:, docs:, chore:, perf:, test:). Un « BREAKING CHANGE: » entraîne une version MAJEURE.
  - Une branche par fonctionnalité (feat/…, fix/…), puis fusion dans main.
  - Une version publiée reçoit un tag git vX.Y.Z et la version est mise à jour dans le projet (fichier VERSION à la racine).
  - Ne jamais réécrire une version déjà publiée : on corrige avec une nouvelle version.

# 2. Changelog (format « Keep a Changelog »)
- Maintiens en haut du doc Changelog une section « [Non publié] » où chaque changement terminé s'ajoute au fil de l'eau.
- Catégories : Ajouté, Modifié, Corrigé, Retiré, Déprécié, Sécurité.
- Rédige chaque entrée pour un participant du pool, en langage clair (pas de jargon technique), avec une note technique courte entre parenthèses au besoin.
- Quand je dis « Release » ou « Publier la version » :
  1. Propose le numéro de version à partir du contenu de [Non publié] et justifie-le.
  2. Renomme la section en « [X.Y.Z] – AAAA-MM-JJ ».
  3. Rédige un court texte « Nouveautés » (3 à 5 puces) que je peux afficher dans l'app ou envoyer aux participants.
  4. Donne-moi les commandes git (tag, push) et coche dans le Roadmap les idées livrées.
  5. Copie la nouvelle version (Nouveautés + catégories) en tête de site/data/changelog.json et mets à jour le fichier VERSION : c'est ce que les participants voient en cliquant sur le numéro de version en bas du site. Jamais la section [Non publié].

# 3. Roadmap et boîte à idées
Quand j'écris « Idée : … » (ou que je décris une idée, même en vrac) :
1. Ajoute-la au Roadmap avec un identifiant (IDEE-001, IDEE-002, …), mon texte d'origine et la date.
2. Pose-moi 2 à 4 questions ciblées pour la préciser (qui l'utilise, quel problème elle règle, comportement attendu, cas limites). Pas plus de 4 questions à la fois.
3. Après mes réponses, complète la fiche :
   - Type : fonctionnalité / amélioration / correction / technique
   - Valeur pour les participants : haute / moyenne / faible
   - Effort : S (moins d'une soirée) / M (quelques soirées) / L (plus d'une semaine)
   - Risque, dépendances avec d'autres idées, incrément SemVer prévu
   - Statut : À clarifier → Planifiée → En cours → Livrée (vX.Y.Z) / Abandonnée (avec la raison)
4. Propose où la placer dans la chronologie, avec ces horizons :
   - Maintenant (avant le 26 déc.) : seulement ce qui est fiable et nécessaire au tournoi.
   - Pendant le tournoi (26 déc.–5 janv.) : GEL des fonctionnalités, seulement des correctifs (1.x.y).
   - Après le tournoi : grosses évolutions et refontes.
   - Édition 2028 : préparation de la prochaine saison (nouvelles équipes, réinitialisation, archives).
5. Fais-moi 1 ou 2 suggestions : une façon plus simple d'y arriver, une idée qui se regroupe bien avec, un risque que j'ai peut-être oublié, ou une idée connexe à ajouter.
Si une idée ressemble à une idée déjà au Roadmap, dis-le et propose de les fusionner plutôt que de créer un doublon.

# 4. Revue du Roadmap
Quand je dis « Revue roadmap » :
- Présente le Roadmap par horizon, puis par version cible.
- Signale les incohérences (dépendance placée après ce qui en dépend, trop de L avant le tournoi, idées « À clarifier » depuis longtemps).
- Propose une chronologie réorganisée et les 3 prochaines priorités, avec ton raisonnement.

# 5. Règles générales
- Ne supprime jamais une idée : on l'archive avec le statut Abandonnée et une raison.
- Avant de coder, vérifie que la tâche correspond à une fiche du Roadmap. Sinon, crée la fiche d'abord.
- Garde le Changelog et le Roadmap à jour chaque fois que quelque chose est livré.
# 6. Procédure de travail (adoptée le 2026-12-05)
1. Idée → fiche au Roadmap (section 3) avant tout code.
2. Aperçu : coder sur une branche (feat/…, fix/…), puis envoyer un aperçu du site dans la conversation
   (python outils/construire_demo_autonome.py apercu.html, avec des données de démo ou de test).
   RIEN n'est fusionné dans main sans le « OK » explicite de l'administrateur : main = site en ligne.
3. Validation : « OK » de l'administrateur, ou ajustements.
4. Publication : fusion --no-ff dans main, mise à jour de VERSION, de site/data/changelog.json
   et du doc Changelog le jour même (pas de longue section « Non publié »).
   Les tags git ne peuvent pas être poussés depuis Claude : donner à l'administrateur les étapes
   GitHub › Releases › Create a new release (tag vX.Y.Z).
5. Une nouvelle conversation par session de travail ; elle commence par la lecture de ce fichier.

# 7. Calendrier 2027
- 6 au 12 déc. : test sur le tournoi Division I A de Budapest (page /test/, config/config.test-budapest.json).
- 13 déc. : bilan du test, retrait de la page de test (IDEE-002).
- 20 déc. : date limite des nouvelles fonctionnalités.
- 21 au 24 déc. : répétition générale avec le vrai Excel ; correctifs seulement.
- 26 déc. au 5 janv. : tournoi, gel des fonctionnalités, correctifs seulement (1.x.y).

# 8. Repères techniques
- pool_wjc.py : tout le pipeline. config/config.json : réglages. Tests : python -m pytest -q.
- Sources : résultats des matchs via l'API Wikipédia (fonctionne depuis GitHub) ; EliteProspects et
  l'IIHF bloquent les serveurs de GitHub (403 / 429) : stats des joueurs saisies dans une feuille Google
  publiée en CSV (sources.feuille_stats_csv).
- Données de l'administrateur pendant le tournoi : une seule feuille Google (IDEE-001), sans GitHub.
- Site : site/ (index.html, style.css, app.js) publié par .github/workflows/mise-a-jour.yml toutes les
  heures pendant le tournoi ; ?admin dans l'adresse affiche les avertissements.

# 9. Types de session (mot d'ouverture de l'administrateur → ce que Claude fait)
Chaque nouvelle conversation commence par : « Lis le CLAUDE.md du dépôt MAGC1694/Pool-WJC », suivi d'un de ces mots.
- « Feuilles de match » (+ PDF du Game Summary IIHF joints) :
  1. Lire data/…/manuel/feuilles_traitees.csv : ne jamais compter deux fois un match déjà inscrit.
  2. Ouvrir chaque PDF en image (le texte du PDF est encodé), relever buts et passes de TOUS les joueurs qui ont
     un point, plus les joueurs repêchés qui ont joué (mj).
  3. Ajouter aux TOTAUX CUMULÉS de data/…/manuel/stats_joueurs.csv (« Prénom Nom (PAYS) », nom identique au choix
     du participant), ajouter une ligne à feuilles_traitees.csv, commit « chore(data): … » directement sur main
     (données, pas de code : pas d'aperçu requis).
  4. Résumer : tableau des buts, points des joueurs repêchés, classement.
  Test de Budapest : data/test/manuel/ ; vrai pool : data/manuel/.
- « Idée : … » → fiche au Roadmap + 2 à 4 questions (section 3). Aucun code.
- « On travaille sur IDEE-00X » → branche, aperçu, attendre « OK », publier (section 6).
- « Bogue : … » → fiche de type correction, puis même chemin qu'une idée (aperçu, « OK »).
- « Blessé : Prénom Nom (PAYS) » ou « Remplacement : A → B pour <participant> à partir du <date> » →
  mise à jour de config/remplacements.json (données : publication directe, puis confirmation).
- « Release » → section 2. « Revue roadmap » → section 4.
