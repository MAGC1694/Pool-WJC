#!/usr/bin/env python3
"""Génère un jeu de données de DÉMONSTRATION (joueurs fictifs) pour tester le pool
sans attendre le tournoi :  python outils/generer_demo.py  puis
python pool_wjc.py --config config/config.demo.json --hors-ligne

Produit data/demo/ : selections_demo.xlsx (format Microsoft Forms), manuel/stats_joueurs.csv,
manuel/resultats.csv, remplacements_demo.json. Tous les noms de joueurs sont inventés."""
import csv
import itertools
import json
import random
from pathlib import Path

import pandas as pd

RACINE = Path(__file__).resolve().parent.parent
DEMO = RACINE / "data" / "demo"
rng = random.Random(2027)

PRENOMS = ["Liam", "Noah", "Elias", "Oskar", "Matej", "Jonas", "Felix", "Hugo", "Leo", "Nils", "Aleksi",
           "Tomas", "Lukas", "Emil", "Jakob", "Oliver", "Mathis", "Ryder", "Cole", "Kaspars"]
NOMS = {
    "CAN": ["Tremblay", "Lévesque-Côté", "Gagnon", "Mackenzie", "Bouchard", "O'Reilly", "Pelletier", "Fraser"],
    "USA": ["Walker", "Hayes", "Sullivan", "Brennan", "Kowalski", "Doyle", "Mercer", "Lund"],
    "SWE": ["Lindqvist", "Öberg", "Sjöström", "Ekholm", "Åkesson", "Nyberg", "Holm", "Dahlén"],
    "FIN": ["Mäkinen", "Virtanen", "Kärkkäinen", "Heiskanen", "Laine", "Ahola", "Niemi", "Peltola"],
    "CZE": ["Novák", "Dvořák", "Černý", "Procházka", "Kučera", "Horák", "Veselý", "Šťastný"],
    "SVK": ["Kováč", "Baláž", "Hudák", "Mikuš", "Šimko", "Tomáš", "Rusnák", "Ďurica"],
    "SUI": ["Meier", "Brunner", "Schläpfer", "Rochat", "Gerber", "Keller", "Moser", "Bühler"],
    "GER": ["Müller", "Schröder", "Weiß", "Hoffmann", "Krämer", "Becker", "Lang", "Seidel"],
    "LAT": ["Bērziņš", "Ozols", "Kalniņš", "Liepiņš", "Krūmiņš", "Balcers", "Daugavins", "Sprukts"],
    "NOR": ["Olsen", "Hansen", "Bjørnstad", "Johansen", "Strøm", "Haugen", "Lie", "Søreng"],
}

# ── Joueurs fictifs et leurs statistiques ──
joueurs = []
for pays, noms in NOMS.items():
    force = {"CAN": 4, "USA": 4, "SWE": 3, "FIN": 3, "CZE": 3, "SVK": 2, "SUI": 2, "GER": 1, "LAT": 1, "NOR": 1}[pays]
    for nom in noms:
        prenom = rng.choice(PRENOMS)
        b, a = rng.randint(0, force + 2), rng.randint(0, force + 4)
        joueurs.append({"nom": f"{prenom} {nom}", "pays": pays, "buts": b, "passes": a, "mj": 6})
joueurs.sort(key=lambda j: -(j["buts"] + j["passes"]))

# ── Résultats : ronde préliminaire complète, quarts et demis joués, médailles à venir ──
resultats = []
for groupe in (["FIN", "GER", "SVK", "SWE", "USA"], ["CAN", "CZE", "LAT", "NOR", "SUI"]):
    for e1, e2 in itertools.combinations(groupe, 2):
        b1, b2 = rng.randint(0, 6), rng.randint(0, 6)
        dec = "REG"
        if b1 == b2:
            dec = rng.choice(["OT", "SO"])
            b1 += 1 if rng.random() < .5 else 0
            b2 += 0 if b1 > b2 else 1
        resultats.append(["preliminaire", e1, e2, b1, b2, dec])
resultats += [
    ["quart", "USA", "LAT", 5, 1, "REG"], ["quart", "SWE", "CZE", 3, 2, "OT"],
    ["quart", "CAN", "SVK", 6, 2, "REG"], ["quart", "FIN", "SUI", 2, 1, "SO"],
    ["demi", "CAN", "SWE", 4, 3, "OT"], ["demi", "USA", "FIN", 3, 1, "REG"],
    ["bronze", "SWE", "FIN", "", "", ""], ["finale", "CAN", "USA", "", "", ""],
]

# ── Sélections : 6 rondes (on choisit dans des paliers de joueurs) + 1 équipe ──
paliers = [joueurs[i * 8:(i + 1) * 8] for i in range(6)]
participants = ["Marc-André Gagnon", "Julie Tremblay", "Sophie Bergeron", "Étienne Roy", "Nadia Ouellet",
                "Patrick Lavoie", "Isabelle Côté", "Kevin Nguyen", "Chloé Fortin", "Maxime Pelletier"]


def ecrire_formulaire(j):
    """Simule la saisie d'un humain : accents parfois retirés, tirets remplacés par des espaces."""
    nom = j["nom"]
    if rng.random() < 0.3:
        import unicodedata
        nom = "".join(c for c in unicodedata.normalize("NFKD", nom) if not unicodedata.combining(c))
    if rng.random() < 0.3:
        nom = nom.replace("-", " ")
    return f"{nom} ({j['pays']})"


lignes = []
for i, p in enumerate(participants, start=1):
    ligne = {"ID": i, "Heure de début": f"2026-12-2{i % 5} 19:0{i % 9}", "Heure de fin": f"2026-12-2{i % 5} 19:1{i % 9}",
             "Adresse de messagerie": f"participant{i}@example.com", "Nom": p}
    for r, palier in enumerate(paliers, start=1):
        ligne[f"Ronde {r} — choisissez un joueur"] = ecrire_formulaire(rng.choice(palier))
    ligne["Équipe nationale"] = rng.choice(["Canada (CAN)", "États-Unis (USA)", "Suède (SWE)", "Finlande (FIN)",
                                            "Tchéquie (CZE)", "Slovaquie (SVK)", "Suisse (SUI)"])
    lignes.append(ligne)
# Deux participants à égalité parfaite sur les sélections pour montrer les bris d'égalité
lignes[-1].update({k: v for k, v in lignes[0].items() if k.startswith("Ronde")})
lignes[-1]["Équipe nationale"] = lignes[0]["Équipe nationale"]

# ── Écriture ──
(DEMO / "manuel").mkdir(parents=True, exist_ok=True)
pd.DataFrame(lignes).to_excel(DEMO / "selections_demo.xlsx", index=False)
with open(DEMO / "manuel" / "stats_joueurs.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["joueur", "buts", "passes", "mj"])
    for j in joueurs:
        w.writerow([f"{j['nom']} ({j['pays']})", j["buts"], j["passes"], j["mj"]])
with open(DEMO / "manuel" / "resultats.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["ronde", "equipe1", "equipe2", "buts1", "buts2", "decision"])
    w.writerows(resultats)
# Un remplacement : le premier choix de ronde 2 du participant 3 se blesse
sortant = lignes[2]["Ronde 2 — choisissez un joueur"]
entrant = next(j for j in paliers[1] if f"({j['pays']})" in sortant and j["nom"] not in sortant)
(DEMO / "remplacements_demo.json").write_text(json.dumps({"remplacements": [{
    "participant": lignes[2]["Nom"], "sortant": sortant, "entrant": f"{entrant['nom']} ({entrant['pays']})",
    "date": "2026-12-30", "note": "Blessure (démo)",
    "stats_sortant_gelees": {"buts": 1, "passes": 1}, "stats_entrant_au_depart": {"buts": 0, "passes": 1}}]},
    ensure_ascii=False, indent=2), encoding="utf-8")
print("Démo générée dans", DEMO)
