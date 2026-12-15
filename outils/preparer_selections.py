"""Prépare l'export Microsoft Forms des sélections avant sa publication (IDEE-019).

Le dépôt est public : on ne publie que le nom du participant, ses six choix et son équipe nationale.
Les adresses courriel, les heures de soumission et toute autre colonne qui contient un « @ » sont retirées.
Le script vérifie ensuite le fichier comme le site le lira, et affiche un rapport.

    python outils/preparer_selections.py export_forms.xlsx                 # vérifie seulement (rien n'est écrit)
    python outils/preparer_selections.py export_forms.xlsx --ecrire        # écrit data/selections.xlsx

À publier seulement APRÈS la mise en jeu du premier match (26 déc., 13 h, heure de Toronto).
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from collections import Counter
from pathlib import Path

import pandas as pd

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))
import pool_wjc as P  # noqa: E402

COLONNES_RETIREES = ("messagerie", "courriel", "e-mail", "email", "heure de début", "heure de fin",
                     "heure de la dernière modification", "start time", "completion time", "last modified")


def nettoyer(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    retirees = []
    for c in list(df.columns):
        nom = str(c).strip().lower()
        contient_arobase = df[c].astype(str).str.contains("@", regex=False).any()
        if any(m in nom for m in COLONNES_RETIREES) or contient_arobase:
            retirees.append(str(c))
            df = df.drop(columns=c)
    return df, retirees


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("export", help="fichier Excel exporté de Microsoft Forms")
    ap.add_argument("--ecrire", action="store_true", help="écrire data/selections.xlsx (sinon : vérification seulement)")
    args = ap.parse_args()

    cfg = P.charger_config(RACINE / "config" / "config.json")
    df = pd.read_excel(args.export, sheet_name=0, dtype=object)
    df.columns = [str(c).strip() for c in df.columns]
    df, retirees = nettoyer(df)
    print(f"Colonnes retirées (vie privée) : {', '.join(retirees) or 'aucune'}")
    print(f"Colonnes gardées : {', '.join(df.columns)}")

    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "selections.xlsx"
        df.to_excel(f, index=False)
        avert: list[str] = []
        participants = P.lire_selections({**cfg, "fichier_selections": str(f), "_racine": Path(tmp)}, avert)

    print(f"\n{len(participants)} participants")
    compte = Counter(c for p in participants for c in p.choix_bruts)
    for p in participants:
        print(f"  {p.nom} : {len(p.choix)} choix, équipe {p.equipe or '—'}")
        if len(p.choix) != len(participants[0].choix):
            avert.append(f"{p.nom} : {len(p.choix)} choix au lieu de {len(participants[0].choix)}")
        if len(set(p.choix_bruts)) != len(p.choix_bruts):
            avert.append(f"{p.nom} : le même joueur choisi deux fois")
        if not p.equipe:
            avert.append(f"{p.nom} : aucune équipe nationale")
    print("\nJoueurs les plus choisis : " + ", ".join(f"{j} ({n})" for j, n in compte.most_common(5)))
    print("\nÀ vérifier :" if avert else "\nAucun problème détecté.")
    for a in dict.fromkeys(avert):
        print(f"  - {a}")

    if args.ecrire:
        sortie = RACINE / cfg["fichier_selections"]
        df.to_excel(sortie, index=False)
        print(f"\nÉcrit : {sortie.relative_to(RACINE)} (à publier seulement après la mise en jeu du premier match)")
    return 1 if avert else 0


if __name__ == "__main__":
    sys.exit(main())
