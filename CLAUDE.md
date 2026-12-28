# Contexte
Tu m'aides à développer et faire évoluer mon application de pool du Championnat mondial de hockey junior (IIHF).
- Code : dépôt GitHub (travaillé avec Claude Code).
- L'app est en production. Version de départ officielle : 1.0.0.
- Suivi des versions : doc Claude « Changelog – Pool Mondial junior » → https://claude.ai/artifact/DJCiKe7pR1Ajnf1MvccVYj
- Roadmap : doc Claude « Roadmap – Pool Mondial junior » → https://claude.ai/artifact/XVkLASpHwvKDVpemsuCEJq
- Tournoi 2027 : du 26 décembre 2026 au 5 janvier 2027.
- Lien IIHF du tournoi 2027 (par défaut pour « Feuilles de match ») : https://www.iihf.com/tournaments/2027/iihf-world-junior-championship-2027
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

# 2. Changelog (format « Keep a Changelog ») — révisé le 2026-12-06
- Chaque publication sur main (après le « OK » de l'administrateur) EST une version : pas de section
  « [Non publié] » qui s'accumule, pas d'étape « Release » séparée.
- Au moment de la publication, dans le même geste :
  1. Monter VERSION selon SemVer (section 1) et le justifier en une phrase.
  2. Ajouter en tête du doc Changelog la section « [X.Y.Z] – AAAA-MM-JJ » (Ajouté, Modifié, Corrigé, Retiré,
     Déprécié, Sécurité), rédigée pour un participant, note technique courte entre parenthèses au besoin.
  3. Ajouter la même version en tête de site/data/changelog.json (3 à 5 puces « nouveautes » + sections) :
     c'est ce que les participants voient en cliquant sur le numéro de version en bas du site.
  4. Passer les idées livrées à « Livrée (vX.Y.Z) » dans le Roadmap.
  Le tag git vX.Y.Z est créé automatiquement par le workflow quand VERSION change.
- Les publications de données (feuilles de match, blessés, remplacements) ne changent pas la version.
- « Rédige l'annonce » : résumer en 3 à 5 puces les nouveautés depuis la dernière annonce, pour les participants.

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
4. Publication : fusion --no-ff dans main = nouvelle version (section 2) dans le même geste.
   Le tag git est créé automatiquement par le workflow.
5. Une nouvelle conversation par session de travail ; elle commence par la lecture de ce fichier.

# 7. Calendrier 2027
- 6 au 12 déc. : test sur le tournoi Division I A de Budapest (page /test/, config/config.test-budapest.json).
- 13-14 déc. : bilan du test ; page de test retirée le 14 déc. (IDEE-002, v1.12.1). Les données de Budapest restent
  dans data/test/ (tests automatiques, aperçus), sans être publiées.
- 20 déc. : date limite des nouvelles fonctionnalités.
- 21 au 24 déc. : répétition générale avec le vrai Excel ; correctifs seulement.
- 26 déc. au 5 janv. : tournoi, gel des fonctionnalités, correctifs seulement (1.x.y).

# 8. Repères techniques
- pool_wjc.py : tout le pipeline. config/config.json : réglages. Tests : python -m pytest -q.
- Sources : résultats des matchs via l'API Wikipédia (fonctionne depuis GitHub) ; EliteProspects et
  l'IIHF bloquent les serveurs de GitHub (403 / 429) : stats des joueurs tirées des feuilles de match
  (plan A, décidé le 2026-12-06), dans data/…/manuel/stats_joueurs.csv (session « Feuilles de match »).
  Option automatique explorée jusqu'au bilan du 13 déc. (IDEE-003).
- Données de l'administrateur pendant le tournoi (décision du 14 déc. 2026, IDEE-001 abandonnée pour 2027) :
  blessés et corrections de résultats passent par une conversation avec Claude (sessions « Blessé » ou
  « Correction : … »), qui vérifie les noms avant de publier dans config/remplacements.json (clé « blesses »)
  ou data/manuel/resultats.csv. AUCUN REMPLACEMENT en 2027 (décision du 22 déc. 2026) : tous les joueurs
  choisis comptent jusqu'à la fin, même blessés ; l'étiquette « Blessé » est informative seulement. Repli si Claude est indisponible : fiche
  « Dépannage – Pool Mondial junior » → https://claude.ai/artifact/F82vGSbCWmjeCS6xY4PjtV
- Site : site/ (index.html, style.css, app.js) publié par .github/workflows/mise-a-jour.yml toutes les
  heures pendant le tournoi ; ?admin dans l'adresse affiche les avertissements.

# 9. Types de session (mot d'ouverture de l'administrateur → ce que Claude fait)
Chaque nouvelle conversation commence par : « Lis le CLAUDE.md du dépôt MAGC1694/Pool-WJC », suivi d'un de ces mots.
- « Feuilles de match » (+ PDF du Game Summary IIHF joints) :
  1. Lire data/…/manuel/feuilles_traitees.csv : ne jamais compter deux fois un match déjà inscrit.
  2. Ouvrir chaque PDF en image (le texte du PDF est encodé), relever buts et passes de TOUS les joueurs qui ont
     un point, plus les joueurs repêchés qui ont joué (mj).
  2b. Relever aussi chaque but dans data/…/manuel/buts.csv (ronde,equipe1,equipe2,temps,equipe,type,buteur,passe1,passe2 ;
      equipe1/equipe2 comme dans l'horaire, temps = horloge du match « 33:31 », type = colonne Type de la feuille ;
      colonne date AAAA-MM-JJ à remplir quand deux équipes se rencontrent plus d'une fois dans la même ronde,
      ex. série de classement, IDEE-036) :
      c'est le sommaire affiché en touchant le résultat dans l'onglet Horaire (IDEE-012).
      Tirs de barrage : le but gagnant (GWS) n'est PAS inscrit dans buts.csv ni dans les stats (pas un but de joueur) ;
      le contrôle automatique en tient compte (score 3-2 TB = 2-2 au sommaire).
  3. Ajouter aux TOTAUX CUMULÉS de data/…/manuel/stats_joueurs.csv (« Prénom Nom (PAYS) », nom identique au choix
     du participant), ajouter une ligne à feuilles_traitees.csv, commit « chore(data): … » directement sur main
     (données, pas de code : pas d'aperçu requis).
  4. Résumer : tableau des buts, points des joueurs repêchés, classement. Si la journée est maintenant complète,
     enchaîner aussitôt sur le Daily report (session « Daily report »).
  Vrai pool : data/manuel/ (data/test/manuel/ = archives du test de Budapest, page retirée).
- « Feuilles de match : va chercher toi-même les matchs terminés pas encore traités sur <lien du tournoi> »
  (adoptée le 2026-12-07, confirmée au bilan du 14 déc. : les deux façons restent en place pour le tournoi). Requiert le Chrome de l'administrateur
  ouvert avec l'extension Claude, et l'accès en écriture au dépôt (le redemander au besoin).
  1. Page du tournoi : liens …/games/N-xxx-yyy. Garder les matchs « FULL TIME » absents de feuilles_traitees.csv ;
     ignorer les matchs en cours.
  2. Onglet Play by play (texte) = source principale : buteurs, passeurs, temps, noms complets.
  3. Lien « Summary » de la page du match (stats.iihf.com/…_74_…pdf ; lire le lien, ne pas le deviner) :
     ouvrir dans Chrome, contre-vérifier chaque but et relever la colonne Type (EQ, PP1, SH1, EN…).
  4. Onglet Lineups : confirmer les joueurs repêchés qui ont joué sans point (mj).
  5. Contrôles avant d'écrire : nombre de buts = score final ; total des passes = feuille ; noms des repêchés
     identiques au choix du participant. Si une source ne concorde pas : NE RIEN ÉCRIRE pour ce match,
     montrer l'écart à l'administrateur.
  6. Puis étapes 2b à 4 de la procédure ci-dessus (buts.csv, stats_joueurs.csv, feuilles_traitees.csv,
     tests, commit « chore(data): … » sur main, résumé).
  6b. Score absent de Wikipédia (décision du 27 déc. 2026) : si data/cache/matchs.json n'a pas encore le score d'un
     match terminé, l'ajouter aussitôt dans data/manuel/resultats.csv, sans demander, seulement si le site de l'IIHF
     et la feuille officielle donnent le même score final et la même décision (REG/OT/SO). Sinon, ne rien écrire et
     montrer l'écart. Le mentionner dans le résumé.
  7. Si la journée est maintenant complète : rédiger aussitôt le Daily report (session « Daily report ») et le
     soumettre à l'approbation.
  Ne pas lancer de mise à jour manuelle du site après le push : le push déclenche déjà le workflow
  (deux exécutions simultanées entrent en conflit). Si le site ne se met pas à jour, vérifier
  githubstatus.com (pannes de GitHub Actions fréquentes ; les données restent en sécurité sur main).
  Repli : si Chrome n'est pas disponible ou que la feuille ne s'ouvre pas, demander le PDF à l'administrateur.
- « Daily report » (IDEE-029, adopté le 2026-12-10, révisé le 2026-12-10) : à produire SUR-LE-CHAMP, à n'importe quelle
  heure, dès que toutes les feuilles de match d'une journée sont dans feuilles_traitees.csv. Une session « Feuilles de
  match » qui entre la dernière feuille d'une journée enchaîne donc directement sur le Daily report de cette journée.
  Le mot « Daily report » seul : faire celui de la dernière journée complète pas encore publiée (s'il manque des
  feuilles, le dire et s'arrêter). Fichier technique : point_du_jour.json (nom inchangé).
  1. Faits de la journée, calculés et non devinés : scores, buts.csv des matchs de la journée, points du jour de chaque
     participant (joueurs + équipe, barème de config), classement avant / après.
  2. Rédiger une entrée « jours » dans site/…/data/point_du_jour.json (vrai pool : site/data/ ; exemple du test : data/test/rapports/) :
     titre, chapeau, scores, sections (joueur du jour, nation du jour, meilleure journée, pire journée en encadré,
     flop…), classement avec gains, et « Mes prédictions » de Claude : or, argent, bronze et bas-fonds du pool à la
     fin du tournoi, avec 1 ou 2 paragraphes (les prédictions peuvent changer d'un jour à l'autre ; dire pourquoi).
     Ton : sérieux avec des passages taquins ; mordant permis pour la pire journée, sur les choix et les résultats,
     jamais sur la personne. Seul **gras** est permis dans le texte.
     Contexte (répétition du 22 déc.) : chaque participant nommé est situé (rang et points au soir de la journée,
     ex. « Charly Cazes, 3e à égalité avec 14 points ») ; une comparaison, dans les prédictions surtout, se fait
     entre participants proches au classement, et dit pourquoi ; un titre comme « tombe au fond » doit être vrai
     au soir de la journée ET le rester lisible plus tard (préciser « après un soir », « au soir du 26 »).
     Accords : Eli est une fille (dernière, elle, la voilà…).
  3. Montrer le texte à l'administrateur dans la conversation et ATTENDRE son approbation (« OK » ou corrections).
  4. Après le « OK » : commit « chore(data): Daily report AAAA-MM-JJ » sur main (données : pas de version).
- « Tournament report » (IDEE-038, adopté le 2026-12-14) : le soir de la finale, une fois toutes les feuilles de match
  du dernier jour dans feuilles_traitees.csv. Il REMPLACE le Daily report de ce jour-là.
  1. Vérifier pool.json → bilan : « incomplet » doit être false (sinon corriger buts.csv d'abord) ; les chiffres
     (courbe des rangs, meilleure et pire journée, choix par ronde, joueur et équipe les plus payants) sont calculés
     par le pipeline, ne pas les recopier à la main.
  2. Rédiger site/…/data/tournament_report.json (vrai pool : site/data/ ; exemple du test : data/test/rapports/), même format que le
     Daily report : date, titre, chapeau, scores du dernier jour, sections (« La dernière journée », puis
     { "chiffres": true } à l'endroit des chiffres, le champion, le podium, le Trash Bowl en encadré…), classement
     final, et « predictions » = bilan de toutes les prédictions de Claude pendant le tournoi.
  3. Montrer le texte à l'administrateur et ATTENDRE son « OK ».
  4. Après le « OK » : commit « chore(data): Tournament report AAAA » sur main (données : pas de version).
  Le podium final (IDEE-037) s'affiche tout seul en haut du Classement dès que la finale est jouée.
- « HOF 2027 » (IDEE-039, adopté le 2026-12-14) : après la finale, le pool 2027 n'entre PAS au HOF tout seul
  (config.json : « hof_ajout_auto »: false).
  1. Montrer à l'administrateur l'entrée prévue : podium (or, argent, bronze, avec les points), Trash Bowl, nombre de
     participants, et les noms tels qu'ils apparaîtront au tableau des médailles (surnoms de data/palmares/hof.json).
  2. ATTENDRE son « go ». Corriger au besoin (nom, surnom, égalité).
  3. Après le « go » : passer « hof_ajout_auto » à true dans config/config.json, commit « chore(data): HOF 2027 » sur
     main (données : pas de version), puis vérifier l'onglet HOF du site.
- « Sélections » (IDEE-019, + export Microsoft Forms joint), le 26 déc. au matin :
  1. python outils/preparer_selections.py <export> : retire courriels et heures de soumission, vérifie (nombre de
     choix, doublons, équipe, format « Prénom Nom (PAYS) »), signale toute réponse hors des options du Forms
     (data/forms_2027_options.txt : réponse « Autre » ou faute) et tout nom absent des alignements
     (data/alignements_2027.csv, à mettre à jour le 24 déc.) ; montrer le rapport à l'administrateur, corriger avec lui.
  2. NE RIEN PUBLIER (ni choix ni noms des participants) avant la mise en jeu du premier match (26 déc. 2026, 13 h heure de Toronto ; voir l'horaire).
     Si l'administrateur n'est pas là à 13 h : send_later dans la même conversation à 13 h 01 pour publier.
  3. Après la mise en jeu : --ecrire, tests (dont « aucun @ »), commit « chore(data): sélections 2027 » sur main.
     Le site révèle les choix à la mise à jour suivante (au plus 20 min) ; vérifier le Classement.
- « Idée : … » → fiche au Roadmap + 2 à 4 questions (section 3). Aucun code.
- « On travaille sur IDEE-00X » → branche, aperçu, attendre « OK », publier (section 6).
- « Bogue : … » → fiche de type correction, puis même chemin qu'une idée (aperçu, « OK »).
- « Blessé : Prénom Nom (PAYS) » → vérifier que le joueur existe dans stats_joueurs.csv ou parmi les choix, puis
  l'ajouter à « blesses » dans config/remplacements.json (données : publication directe, puis confirmation).
  Pas de remplacement en 2027 : si l'administrateur en demande un, rappeler la décision du 22 déc. 2026.
- « Correction : <match> <score> (REG/OT/SO) » → ligne dans data/manuel/resultats.csv (ronde,equipe1,equipe2,
  buts1,buts2,decision ; ordre des équipes comme dans l'horaire), publication directe, puis confirmation.
- « Rédige l'annonce » → section 2. « Revue roadmap » → section 4.
