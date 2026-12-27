#!/usr/bin/env python3
"""
Pool du Championnat mondial junior de hockey (IIHF WJC)
=======================================================

Pipeline complet, en un seul fichier :

    Excel MS Forms ──► sélections des participants
    EliteProspects ──► buts / passes de tous les joueurs        ┐
    Wikipedia      ──► résultats de tous les matchs (W/OTW/…)   ├─► calcul ─► site/data/pool.json
    Fichiers manuels / cache ──► secours si une source tombe    ┘

Utilisation :
    python pool_wjc.py                  # mise à jour complète (réseau + calcul + JSON)
    python pool_wjc.py --hors-ligne     # aucun appel réseau : cache + fichiers manuels
    python pool_wjc.py --diagnostic     # teste les sources et affiche ce qui est reçu
    python pool_wjc.py --veille         # IDEE-024 : attend le score des matchs « Résultat en attente »
    python pool_wjc.py --config config/config.demo.json --hors-ligne   # démo

Tout ce qui est propre à une année (URL, fichiers, barème) est dans config/config.json.
"""
from __future__ import annotations

import argparse
import csv
import difflib
import json
import logging
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

RACINE = Path(__file__).resolve().parent
log = logging.getLogger("pool_wjc")


# ════════════════════════════════════════════════════════════════════════════
# 1. RÉFÉRENTIEL DES PAYS ET NORMALISATION DES NOMS
# ════════════════════════════════════════════════════════════════════════════

# Code IIHF -> (nom affiché en français, variantes connues en anglais/français)
PAYS: dict[str, tuple[str, list[str]]] = {
    "CAN": ("Canada", ["canada"]),
    "USA": ("États-Unis", ["usa", "united states", "etats unis", "team usa", "u s a"]),
    "SWE": ("Suède", ["sweden", "suede", "sverige"]),
    "FIN": ("Finlande", ["finland", "finlande", "suomi"]),
    "CZE": ("Tchéquie", ["czechia", "czech republic", "tchequie", "republique tcheque", "czech"]),
    "SVK": ("Slovaquie", ["slovakia", "slovaquie"]),
    "SUI": ("Suisse", ["switzerland", "suisse"]),
    "GER": ("Allemagne", ["germany", "allemagne", "deutschland"]),
    "LAT": ("Lettonie", ["latvia", "lettonie"]),
    "NOR": ("Norvège", ["norway", "norvege"]),
    "DEN": ("Danemark", ["denmark", "danemark"]),
    "KAZ": ("Kazakhstan", ["kazakhstan"]),
    "AUT": ("Autriche", ["austria", "autriche"]),
    "SLO": ("Slovénie", ["slovenia", "slovenie"]),
    "FRA": ("France", ["france"]),
    "HUN": ("Hongrie", ["hungary", "hongrie"]),
    "POL": ("Pologne", ["poland", "pologne"]),
    "RUS": ("Russie", ["russia", "russie"]),
    "BLR": ("Bélarus", ["belarus", "belarus"]),
    "UKR": ("Ukraine", ["ukraine"]),
    "ITA": ("Italie", ["italy", "italie"]),
    "JPN": ("Japon", ["japan", "japon"]),
}
# Codes alternatifs (ISO, CIO…) que l'on peut rencontrer dans une source ou un formulaire
ALIAS_CODES = {"SWI": "SUI", "CHE": "SUI", "DEU": "GER", "LVA": "LAT", "DNK": "DEN",
               "SVN": "SLO", "CZR": "CZE", "US": "USA", "CDN": "CAN"}

# Lettres que la décomposition Unicode ne simplifie pas
_SPECIAUX = str.maketrans({"ø": "o", "Ø": "O", "æ": "ae", "Æ": "AE", "ß": "ss", "ł": "l",
                           "Ł": "L", "đ": "d", "Đ": "D", "œ": "oe", "Œ": "OE", "ı": "i"})


def normaliser(texte: object) -> str:
    """'Juraj Slafkovský-Šimek' -> 'juraj slafkovsky simek'.
    Supprime accents, casse, tirets, apostrophes et ponctuation ; compacte les espaces."""
    t = unicodedata.normalize("NFKD", str(texte or "")).translate(_SPECIAUX)
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return " ".join(t.split())


def normaliser_code(code: str | None) -> str | None:
    """'cze' -> 'CZE', 'SWI' -> 'SUI'. None si le code est inconnu."""
    if not code:
        return None
    c = code.strip().upper()
    c = ALIAS_CODES.get(c, c)
    return c if c in PAYS else None


def code_pays(texte: object) -> str | None:
    """Trouve le code pays dans un texte libre : 'Canada (CAN)', 'CZE',
    'Montréal Canadiens Canada U20' (EliteProspects), 'Tchéquie'…"""
    if texte is None or (isinstance(texte, float) and pd.isna(texte)):
        return None
    brut = str(texte).strip()
    m = re.search(r"\(\s*([A-Za-z]{2,3})\s*\)", brut)
    if m and normaliser_code(m.group(1)):
        return normaliser_code(m.group(1))
    if re.fullmatch(r"[A-Za-z]{2,3}", brut) and normaliser_code(brut):
        return normaliser_code(brut)
    # Recherche par nom de pays ; on garde l'occurrence la plus à droite
    # (EliteProspects écrit « club LNH + pays U20 »).
    n = f" {normaliser(brut)} "
    meilleur, position = None, -1
    for code, (nom, variantes) in PAYS.items():
        for v in {normaliser(nom), *variantes}:
            for occ in re.finditer(rf" {re.escape(v)} ", n):
                if occ.start() > position:
                    meilleur, position = code, occ.start()
    if meilleur:
        return meilleur
    for jeton in re.findall(r"\b[A-Z]{3}\b", brut):
        if normaliser_code(jeton):
            return normaliser_code(jeton)
    return None


def nom_pays(code: str | None) -> str:
    return PAYS[code][0] if code in PAYS else (code or "?")


MOTIF_JOUEUR = re.compile(r"^\s*(?P<nom>.+?)\s*\(\s*(?P<pays>[A-Za-z]{2,3})\s*\)\s*$")


def parser_joueur(valeur: object) -> tuple[str, str | None] | None:
    """'Connor Bedard (CAN)' -> ('Connor Bedard', 'CAN'). None si cellule vide."""
    if valeur is None or (isinstance(valeur, float) and pd.isna(valeur)):
        return None
    texte = " ".join(str(valeur).split())
    if not texte:
        return None
    m = MOTIF_JOUEUR.match(texte)
    if not m:
        return texte, None
    return m.group("nom").strip(), normaliser_code(m.group("pays"))


def cle_joueur(nom: str, pays: str | None) -> str:
    return f"{normaliser(nom)}|{pays or '???'}"


# ════════════════════════════════════════════════════════════════════════════
# 2. CONFIGURATION
# ════════════════════════════════════════════════════════════════════════════

def charger_config(chemin: Path) -> dict:
    with open(chemin, encoding="utf-8") as f:
        cfg = json.load(f)
    cfg["_racine"] = chemin.resolve().parent.parent  # config/ est un sous-dossier du projet
    return cfg


def chemin_projet(cfg: dict, relatif: str) -> Path:
    p = Path(relatif)
    return p if p.is_absolute() else cfg["_racine"] / p


def maintenant(cfg: dict) -> datetime:
    return datetime.now(ZoneInfo(cfg["tournoi"]["fuseau"]))


# ════════════════════════════════════════════════════════════════════════════
# 3. LECTURE DES SÉLECTIONS (EXCEL MICROSOFT FORMS)
# ════════════════════════════════════════════════════════════════════════════

@dataclass
class Participant:
    nom: str
    choix: list[tuple[str, str | None]]          # [(nom joueur, code pays)] dans l'ordre des rondes
    equipe: str | None                           # code pays de l'équipe choisie
    choix_bruts: list[str] = field(default_factory=list)


def _part_valeurs(serie: pd.Series, test) -> float:
    valeurs = [v for v in serie.dropna().astype(str) if v.strip()]
    return sum(1 for v in valeurs if test(v)) / len(valeurs) if valeurs else 0.0


def _est_equipe(v: str) -> bool:
    """Une valeur 'équipe' est un pays seul : 'CAN', 'Canada', 'Canada (CAN)'."""
    p = parser_joueur(v)
    if p and p[1] and code_pays(p[0]) == p[1]:
        return True
    return re.fullmatch(r"\s*[A-Za-z]{2,3}\s*", v) is not None and normaliser_code(v) is not None \
        or (code_pays(v) is not None and len(normaliser(v).split()) <= 3 and "(" not in v)


def _est_joueur(v: str) -> bool:
    p = parser_joueur(v)
    return bool(p and p[1]) and not _est_equipe(v)


def lire_selections(cfg: dict, avertissements: list[str]) -> list[Participant]:
    fichier = chemin_projet(cfg, cfg["fichier_selections"])
    # IDEE-019 : les choix n'entrent dans le dépôt qu'à la mise en jeu du premier match. Avant, pas d'Excel :
    # le site montre le compte à rebours.
    if not fichier.exists():
        log.info("Pas encore de sélections (%s) : affichage avant le premier match", fichier.name)
        return []
    df = pd.read_excel(fichier, sheet_name=cfg.get("feuille_selections") or 0, dtype=object)
    df.columns = [str(c).strip() for c in df.columns]

    # Colonne du participant : la première trouvée parmi les candidates
    col_nom = next((c for c in cfg["colonnes_participant"] if c in df.columns), None)
    if not col_nom:
        raise SystemExit(f"Aucune colonne participant trouvée parmi {cfg['colonnes_participant']}. "
                         f"Colonnes du fichier : {list(df.columns)}")

    # Colonnes des rondes et de l'équipe : explicites dans la config, sinon détection par le contenu
    cols_rondes = cfg.get("colonnes_rondes") or [
        c for c in df.columns if c != col_nom and _part_valeurs(df[c], _est_joueur) >= 0.6]
    col_equipe = cfg.get("colonne_equipe") or next(
        (c for c in df.columns if c not in cols_rondes and c != col_nom
         and _part_valeurs(df[c], _est_equipe) >= 0.6), None)
    log.info("Excel : participant=%r, %d rondes, équipe=%r", col_nom, len(cols_rondes), col_equipe)
    cfg["_titres_rondes"] = list(cols_rondes)   # IDEE-049 : relie chaque case à sa ronde du Forms
    if not cols_rondes:
        raise SystemExit("Aucune colonne de ronde détectée : renseignez 'colonnes_rondes' dans la config.")

    participants: dict[str, Participant] = {}
    for _, ligne in df.iterrows():
        nom = str(ligne[col_nom]).strip() if pd.notna(ligne[col_nom]) else ""
        if not nom:
            continue
        choix, bruts = [], []
        for c in cols_rondes:
            p = parser_joueur(ligne[c])
            if p is None:
                continue
            if p[1] is None:
                avertissements.append(f"{nom} : format invalide « {ligne[c]} » (attendu « Prénom Nom (PAYS) »)")
            choix.append(p)
            bruts.append(str(ligne[c]).strip())
        equipe = code_pays(ligne[col_equipe]) if col_equipe else None
        if col_equipe and equipe is None and pd.notna(ligne[col_equipe]):
            avertissements.append(f"{nom} : équipe non reconnue « {ligne[col_equipe]} »")
        if nom in participants:  # soumission en double : la dernière ligne l'emporte
            avertissements.append(f"{nom} : plusieurs soumissions, la dernière est conservée")
        participants[nom] = Participant(nom, choix, equipe, bruts)
    log.info("%d participants lus", len(participants))
    return list(participants.values())


# ════════════════════════════════════════════════════════════════════════════
# 4. RÉCUPÉRATION DES STATISTIQUES
# ════════════════════════════════════════════════════════════════════════════

@dataclass
class StatJoueur:
    nom: str
    pays: str
    mj: int = 0
    buts: int = 0
    passes: int = 0

    @property
    def points(self) -> int:
        return self.buts + self.passes


@dataclass
class Match:
    ronde: str            # preliminaire | quart | demi | bronze | finale | classement | relegation | autre
    equipe1: str
    equipe2: str
    buts1: int | None = None
    buts2: int | None = None
    decision: str = "REG"  # REG (temps réglementaire) | OT (prolongation) | SO (tirs de barrage)
    debut: str | None = None  # date et heure locales du début du match (AAAA-MM-JJTHH:MM), si connues
    numero: int = 1           # rang du match dans une série entre les mêmes équipes (ex. série de classement)

    @property
    def joue(self) -> bool:
        return self.buts1 is not None and self.buts2 is not None and self.buts1 != self.buts2

    @property
    def gagnant(self) -> str | None:
        return None if not self.joue else (self.equipe1 if self.buts1 > self.buts2 else self.equipe2)

    @property
    def perdant(self) -> str | None:
        return None if not self.joue else (self.equipe2 if self.buts1 > self.buts2 else self.equipe1)

    def cle_serie(self) -> str:
        return f"{self.ronde}|{'-'.join(sorted((self.equipe1, self.equipe2)))}"

    def cle(self) -> str:
        # Deux matchs de la même ronde entre les mêmes équipes (série) : le 2e, le 3e… ont leur propre clé
        return self.cle_serie() + (f"|{self.numero}" if self.numero > 1 else "")


def numeroter_series(matchs: list[Match]) -> list[Match]:
    """Numérote, par ordre de début, les matchs d'une même ronde entre les mêmes équipes (1, 2, 3…),
    pour qu'aucun n'en écrase un autre (série de classement de la Division I, par exemple)."""
    series: dict[str, list[Match]] = {}
    for m in matchs:
        series.setdefault(m.cle_serie(), []).append(m)
    for groupe in series.values():
        for i, m in enumerate(sorted(groupe, key=lambda x: x.debut or "9999"), start=1):
            m.numero = i
    return matchs


def placer_dans_serie(m: Match, connus: list[Match]) -> Match:
    """Résultat saisi à la main (feuille Google, resultats.csv) : la colonne facultative « date »
    (AAAA-MM-JJ) désigne le match de la série ; sans date, c'est le premier. Garde l'heure connue."""
    serie = [c for c in connus if c.cle_serie() == m.cle_serie()]
    jour = (m.debut or "")[:10]
    cible = next((c for c in serie if jour and (c.debut or "").startswith(jour)), None)
    if cible is None and not jour:
        cible = next((c for c in serie if c.numero == 1), None)
    if cible is not None:
        m.numero, m.debut = cible.numero, cible.debut
    return m


class SourceIndisponible(Exception):
    """Levée quand une source ne répond pas ou renvoie des données invalides."""


UA_NAVIGATEUR = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                 "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")


def creer_session(cfg: dict) -> requests.Session:
    """Session HTTP avec reprises automatiques (backoff exponentiel) sur 429/5xx."""
    s = requests.Session()
    reprises = Retry(total=cfg["sources"]["tentatives"], backoff_factor=2,
                     status_forcelist=(429, 500, 502, 503, 504), allowed_methods=("GET",),
                     respect_retry_after_header=True)
    s.mount("https://", HTTPAdapter(max_retries=reprises))
    s.headers.update({"Accept-Language": "en-US,en;q=0.9,fr;q=0.8"})
    return s


def telecharger(session: requests.Session, url: str, cfg: dict, **kwargs) -> requests.Response:
    try:
        r = session.get(url, timeout=cfg["sources"]["delai_secondes"], **kwargs)
        r.raise_for_status()
        return r
    except requests.RequestException as e:
        raise SourceIndisponible(f"{url} : {e}") from e


# ── 4a. Joueurs : tableaux HTML de statistiques (EliteProspects ou équivalent) ──

ENTETES = {
    "joueur": {"player", "joueur", "name", "nom"},
    "equipe": {"team", "equipe", "nat", "country", "pays", "nation"},
    "mj": {"gp", "mj", "pj", "games"},
    "buts": {"g", "b", "goals", "buts"},
    "passes": {"a", "assists", "passes"},
}


def _entier(texte: str) -> int:
    m = re.search(r"-?\d+", texte or "")
    return int(m.group()) if m else 0


def extraire_tableau_stats(html: str) -> list[StatJoueur]:
    """Lit tout tableau HTML dont les en-têtes contiennent Player / Team / G / A.
    La correspondance se fait par le NOM des colonnes, pas leur position : un
    ajout de colonne sur le site ne casse pas l'extraction."""
    soup = BeautifulSoup(html, "html.parser")
    resultat: list[StatJoueur] = []
    for table in soup.find_all("table"):
        ligne_entete = table.find("thead") or table.find("tr")
        if not ligne_entete:
            continue
        entetes = [normaliser(th.get_text(" ", strip=True)) for th in ligne_entete.find_all(["th", "td"])]
        idx = {}
        for champ, variantes in ENTETES.items():
            for i, e in enumerate(entetes):
                if e in variantes and champ not in idx:
                    idx[champ] = i
        if not {"joueur", "buts", "passes"} <= idx.keys():
            continue
        corps = table.find("tbody") or table
        for tr in corps.find_all("tr"):
            cellules = tr.find_all(["td", "th"])
            if len(cellules) != len(entetes):  # lignes séparatrices, publicités…
                continue
            txt = [c.get_text(" ", strip=True) for c in cellules]
            nom = re.sub(r"\s*\([^)]*\)\s*$", "", txt[idx["joueur"]]).strip()  # retire « (C) », « (LW/RW) »
            if not nom or normaliser(nom) in ENTETES["joueur"]:
                continue
            pays = code_pays(txt[idx["equipe"]]) if "equipe" in idx else None
            if not pays:
                continue
            resultat.append(StatJoueur(nom=nom, pays=pays,
                                       mj=_entier(txt[idx["mj"]]) if "mj" in idx else 0,
                                       buts=_entier(txt[idx["buts"]]),
                                       passes=_entier(txt[idx["passes"]])))
    return resultat


def recuperer_joueurs_eliteprospects(session: requests.Session, cfg: dict) -> list[StatJoueur]:
    """Parcourt les pages de statistiques (100 joueurs/page) jusqu'à ne plus rien trouver de neuf."""
    url = cfg["sources"]["joueurs_eliteprospects"]
    vus: dict[str, StatJoueur] = {}
    for page in range(1, 16):
        r = telecharger(session, url, cfg, params={"page": page} if page > 1 else None,
                        headers={"User-Agent": UA_NAVIGATEUR,
                                 "Accept": "text/html,application/xhtml+xml"})
        nouveaux = 0
        for s in extraire_tableau_stats(r.text):
            k = cle_joueur(s.nom, s.pays)
            if k not in vus:
                vus[k] = s
                nouveaux += 1
        log.info("EliteProspects page %d : %d nouveaux joueurs", page, nouveaux)
        if nouveaux == 0:
            break
    return list(vus.values())


# ── 4b. Matchs : wikitext de la page Wikipédia du tournoi (API MediaWiki) ──

def _extraire_modeles(wikitext: str, motif: re.Pattern) -> list[tuple[int, str]]:
    """Retourne (position, contenu) de chaque modèle {{…}} dont le nom correspond au motif,
    en respectant les accolades imbriquées."""
    trouves = []
    for m in motif.finditer(wikitext):
        prof, i = 0, m.start()
        while i < len(wikitext) - 1:
            duo = wikitext[i:i + 2]
            if duo == "{{":
                prof += 1
                i += 2
                continue
            if duo == "}}":
                prof -= 1
                i += 2
                if prof == 0:
                    break
                continue
            i += 1
        trouves.append((m.start(), wikitext[m.start() + 2:i - 2]))
    return trouves


def _parametres(modele: str) -> dict[str, str]:
    """Découpe 'Ice hockey box | team1 = … | score = …' sur les | de premier niveau."""
    morceaux, courant, prof = [], [], 0
    i = 0
    while i < len(modele):
        duo = modele[i:i + 2]
        if duo in ("{{", "[["):
            prof += 1; courant.append(duo); i += 2; continue
        if duo in ("}}", "]]"):
            prof -= 1; courant.append(duo); i += 2; continue
        if modele[i] == "|" and prof == 0:
            morceaux.append("".join(courant)); courant = []; i += 1; continue
        courant.append(modele[i]); i += 1
    morceaux.append("".join(courant))
    params = {}
    for m in morceaux[1:]:
        if "=" in m:
            k, v = m.split("=", 1)
            params[k.strip().lower()] = v.strip()
    return params


def _ronde_depuis_titres(titres: list[str]) -> str:
    """Déduit la ronde à partir des intertitres courants (du plus précis au plus général)."""
    for t in reversed(titres):
        t = normaliser(t)
        if "bronze" in t or "third" in t:
            return "bronze"
        if "quarter" in t:
            return "quart"
        if "semi" in t:
            return "demi"
        if "relegation" in t:
            return "relegation"
        if "placement" in t or "classification" in t:
            return "classement"
        if "final" in t or "gold" in t:
            return "finale"
        if "preliminary" in t or "group" in t or "round robin" in t:
            return "preliminaire"
    return "autre"


def _code_equipe_wiki(valeur: str) -> str | None:
    for m in re.finditer(r"\{\{[^{}|]*\|\s*([A-Za-z]{3})\s*[|}]", valeur + "}"):
        if normaliser_code(m.group(1)):
            return normaliser_code(m.group(1))
    return code_pays(re.sub(r"[\[\]{}'|]", " ", valeur))


MOIS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                     "september", "october", "november", "december"], start=1)}


def _debut_wiki(prm: dict) -> str | None:
    """Date et heure locales du match, à partir de |date= ({{Start date|2026|12|06}} ou « 6 December 2026 »)
    et de |time= (« 12:30 », « 7:30 pm »)."""
    d = prm.get("date", "")
    m = re.search(r"(\d{4})\s*\|\s*(\d{1,2})\s*\|\s*(\d{1,2})", d)
    if m:
        a, mo, j = int(m.group(1)), int(m.group(2)), int(m.group(3))
    else:
        t = normaliser(d)
        m1 = re.search(r"(\d{1,2}) ([a-z]+) (\d{4})", t) or None
        m2 = re.search(r"([a-z]+) (\d{1,2}) (\d{4})", t) or None
        if m1 and m1.group(2) in MOIS:
            a, mo, j = int(m1.group(3)), MOIS[m1.group(2)], int(m1.group(1))
        elif m2 and m2.group(1) in MOIS:
            a, mo, j = int(m2.group(3)), MOIS[m2.group(1)], int(m2.group(2))
        else:
            return None
    h, mi = 0, 0
    mt = re.search(r"(\d{1,2})[:.h](\d{2})\s*([ap]\.?m)?", prm.get("time", ""), re.I)
    if mt:
        h, mi = int(mt.group(1)), int(mt.group(2))
        if mt.group(3) and mt.group(3).lower().startswith("p") and h < 12:
            h += 12
        if mt.group(3) and mt.group(3).lower().startswith("a") and h == 12:
            h = 0
    try:
        return datetime(a, mo, j, h, mi).isoformat(timespec="minutes")
    except ValueError:
        return None


def parser_wikitext_matchs(wikitext: str) -> list[Match]:
    wikitext = re.sub(r"<!--.*?-->", "", wikitext, flags=re.S)       # commentaires
    wikitext = re.sub(r"<ref[^>]*/>|<ref.*?</ref>", "", wikitext, flags=re.S)  # références
    titres_pos = [(m.start(), len(m.group(1)), m.group(2))
                  for m in re.finditer(r"^(={2,6})\s*(.*?)\s*\1\s*$", wikitext, flags=re.M)]
    motif = re.compile(r"\{\{\s*(?:ice\s*hockey\s*box|icehockeybox)\b", re.I)
    matchs = []
    for pos, modele in _extraire_modeles(wikitext, motif):
        pile: list[tuple[int, str]] = []  # (niveau, titre) des intertitres englobants
        for p, niveau, titre in titres_pos:
            if p > pos:
                break
            pile = [x for x in pile if x[0] < niveau] + [(niveau, titre)]
        prm = _parametres(modele)
        e1, e2 = _code_equipe_wiki(prm.get("team1", "")), _code_equipe_wiki(prm.get("team2", ""))
        if not e1 or not e2:
            continue  # affiche pas encore connue (ex. « A1 vs B4 »)
        m = Match(_ronde_depuis_titres([t for _, t in pile]), e1, e2, debut=_debut_wiki(prm))
        score = re.sub(r"'''?", "", prm.get("score", ""))
        sm = re.search(r"(\d+)\s*[–—−-]\s*(\d+)", score)
        if sm:
            m.buts1, m.buts2 = int(sm.group(1)), int(sm.group(2))
            periodes = re.findall(r"\d+\s*[–—−-]\s*\d+", prm.get("periods", ""))
            texte_score = score.upper()
            if any(prm.get(k) for k in ("soshots1", "soshots2", "sonote", "so", "shootout")) \
                    or re.search(r"\b(SO|GWS|SHOOTOUT)\b", texte_score):
                m.decision = "SO"
            elif len(periodes) > 3 or any(prm.get(k) for k in ("ot", "overtime")) \
                    or re.search(r"\bOT\b", texte_score):
                m.decision = "OT"
        matchs.append(m)
    return matchs


def recuperer_matchs_wikipedia(session: requests.Session, cfg: dict) -> list[Match]:
    params = {"action": "parse", "page": cfg["sources"]["matchs_wikipedia_page"], "prop": "wikitext",
              "format": "json", "formatversion": 2, "redirects": 1}
    ua = f"PoolWJC/1.0 (pool amical; {cfg['sources'].get('contact', 'contact non fourni')})"
    r = telecharger(session, "https://en.wikipedia.org/w/api.php", cfg, params=params,
                    headers={"User-Agent": ua})
    donnees = r.json()
    if "error" in donnees:
        raise SourceIndisponible(f"Wikipedia : {donnees['error'].get('info')}")
    matchs = parser_wikitext_matchs(donnees["parse"]["wikitext"])
    if not matchs:
        raise SourceIndisponible("Wikipedia : aucun match trouvé (format de page modifié ?)")
    return matchs


# ── 4c. Fichiers manuels, cache et orchestration avec repli ──

def _lignes_csv(texte: str) -> list[dict]:
    """Lit un CSV (virgule ou point-virgule) ; les en-têtes sont normalisés (« Buts » -> « buts »)."""
    texte = texte.lstrip("\ufeff")
    if not texte.strip():
        return []
    sep = ";" if texte.splitlines()[0].count(";") > texte.splitlines()[0].count(",") else ","
    lecteur = csv.DictReader(texte.splitlines(), delimiter=sep)
    return [{normaliser(k).replace(" ", "_"): (v or "").strip() for k, v in l.items() if k} for l in lecteur]


def stats_depuis_csv(texte: str) -> list[StatJoueur]:
    """Colonnes : joueur,buts,passes,mj — « joueur » au format « Prénom Nom (PAYS) ».
    Une ligne dont buts ET passes sont vides est ignorée (joueur pas encore saisi)."""
    res = []
    for l in _lignes_csv(texte):
        p = parser_joueur(l.get("joueur"))
        if not (p and p[1]) or (l.get("buts", "") == "" and l.get("passes", "") == ""):
            continue
        res.append(StatJoueur(p[0], p[1], _entier(l.get("mj", "0")), _entier(l.get("buts", "0")),
                              _entier(l.get("passes", "0"))))
    return res


def lire_stats_manuelles(cfg: dict) -> list[StatJoueur]:
    """data/manuel/stats_joueurs.csv — remplace la valeur de toute autre source."""
    f = chemin_projet(cfg, cfg["dossier_manuel"]) / "stats_joueurs.csv"
    return stats_depuis_csv(f.read_text(encoding="utf-8-sig")) if f.exists() else []


def lire_resultats_manuels(cfg: dict) -> list[Match]:
    """data/manuel/resultats.csv : ronde,equipe1,equipe2,buts1,buts2,decision (REG/OT/SO)."""
    f = chemin_projet(cfg, cfg["dossier_manuel"]) / "resultats.csv"
    return resultats_depuis_csv(f.read_text(encoding="utf-8-sig")) if f.exists() else []


def resultats_depuis_csv(texte: str) -> list[Match]:
    """Colonnes : ronde,equipe1,equipe2,buts1,buts2,decision (REG/OT/SO)[,date].
    Ronde : preliminaire, quart, demi, bronze, finale ou classement.
    date (facultative, AAAA-MM-JJ) : désigne le match d'une série entre les mêmes équipes."""
    res = []
    for l in _lignes_csv(texte):
        e1, e2 = code_pays(l.get("equipe1")), code_pays(l.get("equipe2"))
        if not e1 or not e2:
            continue
        b1 = _entier(l["buts1"]) if l.get("buts1") else None
        b2 = _entier(l["buts2"]) if l.get("buts2") else None
        ronde = normaliser(l.get("ronde") or "preliminaire").replace(" ", "_") or "preliminaire"
        res.append(Match(ronde, e1, e2, b1, b2, (l.get("decision") or "REG").strip().upper() or "REG",
                         debut=(l.get("date") or "").strip()[:10] or None))
    return res


def lire_feuille_google(cfg: dict, session, hors_ligne: bool, cle: str, avert: list) -> str:
    """Télécharge une feuille Google Sheets publiée en CSV (Fichier › Partager › Publier sur le Web › CSV).
    En cas d'échec, reprend la dernière copie téléchargée. Retourne '' si aucune feuille n'est configurée."""
    url = (cfg["sources"].get(cle) or "").strip()
    if not url:
        return ""
    copie = chemin_projet(cfg, cfg["dossier_cache"]) / f"{cle}.csv"
    if not hors_ligne and session is not None:
        try:
            r = telecharger(session, url, cfg, headers={"User-Agent": "PoolWJC/1.0"})
            r.encoding = "utf-8"
            if "<html" in r.text[:500].lower():
                raise SourceIndisponible("la feuille n'est pas publiée en CSV (page HTML reçue)")
            copie.parent.mkdir(parents=True, exist_ok=True)
            copie.write_text(r.text, encoding="utf-8")
            return r.text
        except SourceIndisponible as e:
            log.warning("Feuille Google %s indisponible (%s)", cle, e)
            avert.append(f"Feuille Google ({cle}) indisponible, dernière copie utilisée : {e}")
    return copie.read_text(encoding="utf-8") if copie.exists() else ""


def _cache(cfg: dict, nom: str) -> Path:
    return chemin_projet(cfg, cfg["dossier_cache"]) / f"{nom}.json"


def ecrire_cache(cfg: dict, nom: str, elements: list, source: str) -> None:
    f = _cache(cfg, nom)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"source": source, "recupere_le": maintenant(cfg).isoformat(),
                             "elements": [e.__dict__ for e in elements]},
                            ensure_ascii=False, indent=1), encoding="utf-8")


def lire_cache(cfg: dict, nom: str, classe) -> tuple[list, dict]:
    f = _cache(cfg, nom)
    if not f.exists():
        return [], {}
    d = json.loads(f.read_text(encoding="utf-8"))
    return [classe(**e) for e in d["elements"]], {"source": d["source"], "recupere_le": d["recupere_le"]}


def tournoi_commence(cfg: dict) -> bool:
    return maintenant(cfg).date() > date.fromisoformat(cfg["tournoi"]["date_debut"])


def obtenir_joueurs(cfg: dict, session, hors_ligne: bool, etat: dict, avert: list) -> dict[str, StatJoueur]:
    joueurs, succes = [], False
    en_cache, meta = lire_cache(cfg, "joueurs", StatJoueur)
    if not hors_ligne and cfg["sources"].get("joueurs_eliteprospects"):
        try:
            joueurs = recuperer_joueurs_eliteprospects(session, cfg)
            # Contrôles de vraisemblance avant d'accepter les données
            if tournoi_commence(cfg) and len(joueurs) < cfg["sources"]["min_joueurs_valides"]:
                raise SourceIndisponible(f"seulement {len(joueurs)} joueurs reçus")
            if en_cache and len(joueurs) < 0.5 * len(en_cache):
                raise SourceIndisponible(f"{len(joueurs)} joueurs reçus contre {len(en_cache)} en cache")
            ecrire_cache(cfg, "joueurs", joueurs, "EliteProspects")
            etat["joueurs"] = {"statut": "ok", "source": "EliteProspects", "donnees_du": maintenant(cfg).isoformat()}
            succes = True
        except SourceIndisponible as e:
            log.warning("Joueurs : source indisponible (%s) — repli sur le cache", e)
            avert.append(f"Statistiques des joueurs : source indisponible, données du cache utilisées ({e})")
    if not succes:
        joueurs = en_cache
        etat["joueurs"] = {"statut": "cache" if joueurs else "aucune", "source": meta.get("source", "—"),
                           "donnees_du": meta.get("recupere_le")}
    index = {cle_joueur(j.nom, j.pays): j for j in joueurs}
    feuille = stats_depuis_csv(lire_feuille_google(cfg, session, hors_ligne, "feuille_stats_csv", avert))
    for j in feuille:
        index[cle_joueur(j.nom, j.pays)] = j
    if feuille:
        etat["joueurs"]["feuille_google"] = len(feuille)
        if etat["joueurs"]["statut"] in ("aucune", "cache"):
            etat["joueurs"].update(statut="manuel", source="Feuille Google", donnees_du=maintenant(cfg).isoformat())
    manuels = lire_stats_manuelles(cfg)
    for j in manuels:  # les corrections manuelles ont toujours le dernier mot
        index[cle_joueur(j.nom, j.pays)] = j
    if manuels:
        etat["joueurs"]["corrections_manuelles"] = len(manuels)
        if etat["joueurs"]["statut"] == "aucune":
            etat["joueurs"].update(statut="manuel", source="Fichier manuel")
    return index


def feuilles_manquantes(cfg: dict, matchs: list[Match]) -> list[str]:
    """IDEE-016 : matchs terminés dont la feuille de match n'est pas encore dans feuilles_traitees.csv.
    La colonne « match » est libre (« Match 1 UKR-AUT ») : on y cherche la paire de codes, dans un ordre ou l'autre.
    Une même paire peut se jouer deux fois (préliminaire puis élimination) : on compte les feuilles par paire."""
    if "dossier_manuel" not in cfg:
        return []
    f = chemin_projet(cfg, cfg["dossier_manuel"]) / "feuilles_traitees.csv"
    traitees: dict[frozenset, int] = {}
    if f.exists():
        for l in _lignes_csv(f.read_text(encoding="utf-8-sig")):
            codes = re.search(r"\b([A-Za-z]{3})\s*[-–]\s*([A-Za-z]{3})\b", l.get("match") or "")
            if codes:
                paire = frozenset(normaliser_code(c) or c.upper() for c in codes.groups())
                traitees[paire] = traitees.get(paire, 0) + 1
    manquants, vus = [], {}
    for m in sorted((m for m in matchs if m.joue), key=lambda m: m.debut or ""):
        paire = frozenset((m.equipe1, m.equipe2))
        vus[paire] = vus.get(paire, 0) + 1
        if vus[paire] > traitees.get(paire, 0):
            manquants.append(f"{m.equipe1}-{m.equipe2}")
    return manquants


def buts_du_match(sommaires: dict, m: Match) -> list[dict] | None:
    """Buts de buts.csv pour un match (IDEE-012, IDEE-036) : par date, sinon lignes sans date pour le 1er de la série."""
    buts = sommaires.get((m.cle_serie(), (m.debut or "")[:10]))
    if buts is None and m.numero == 1:
        buts = sommaires.get((m.cle_serie(), ""))
    return buts


def controler_stats(cfg: dict, matchs: list[Match]) -> list[str]:
    """IDEE-041 : contrôle croisé des données saisies depuis les feuilles de match.
    1) Chaque match joué dont la feuille est traitée a dans buts.csv autant de buts que son score, pour chaque équipe.
    2) Les buts et passes de chaque joueur dans stats_joueurs.csv égalent ceux de buts.csv.
    Renvoie un avertissement par écart (affiché en mode ?admin). Les matchs joués (mj) ne se contrôlent pas ainsi."""
    if "dossier_manuel" not in cfg:
        return []
    sommaires = lire_buts(cfg)
    if not sommaires:
        return []
    manquants = set(feuilles_manquantes(cfg, matchs))
    avert = []
    totaux: dict[str, list] = {}
    for m in sorted((m for m in matchs if m.joue), key=lambda m: m.debut or ""):
        buts = buts_du_match(sommaires, m)
        nom = f"{m.equipe1}-{m.equipe2}" + (f" ({m.debut[:10]})" if m.debut else "")
        if buts is None:
            if f"{m.equipe1}-{m.equipe2}" not in manquants:
                avert.append(f"Contrôle des stats : {nom} a sa feuille de match traitée mais aucun but dans buts.csv")
            continue
        n1 = sum(1 for b in buts if b["equipe"] == m.equipe1)
        n2 = sum(1 for b in buts if b["equipe"] == m.equipe2)
        attendus = [m.buts1, m.buts2]
        if m.decision == "SO":   # tirs de barrage : le but gagnant compte au score, pas au sommaire des buts
            attendus[0 if m.buts1 > m.buts2 else 1] -= 1
        if (n1, n2) != tuple(attendus):
            avert.append(f"Contrôle des stats : {nom} — score {m.buts1}-{m.buts2}" + (" (tirs de barrage)" if m.decision == "SO" else "")
                         + f", mais buts.csv en compte {n1}-{n2}")
        for b in buts:
            for j, i in [(b["buteur"], 0)] + [(a, 1) for a in b["passes"]]:
                if j:
                    k = cle_joueur(j["nom"], j["pays"])
                    t = totaux.setdefault(k, [f"{j['nom']} ({j['pays']})", 0, 0])
                    t[1 + i] += 1
    stats = {cle_joueur(j.nom, j.pays): j for j in lire_stats_manuelles(cfg)}
    for k in sorted(set(totaux) | set(stats)):
        nom, b, a = totaux.get(k, [None, 0, 0])
        s = stats.get(k)
        sb, sa = (s.buts, s.passes) if s else (0, 0)
        if (sb, sa) != (b, a):
            nom = nom or f"{s.nom} ({s.pays})"
            avert.append(f"Contrôle des stats : {nom} — stats_joueurs.csv {sb} B {sa} A, sommaire des buts {b} B {a} A")
    return avert


def obtenir_matchs(cfg: dict, session, hors_ligne: bool, etat: dict, avert: list) -> list[Match]:
    matchs = []
    if not hors_ligne:
        try:
            matchs = recuperer_matchs_wikipedia(session, cfg)
            ecrire_cache(cfg, "matchs", matchs, "Wikipedia")
            etat["matchs"] = {"statut": "ok", "source": "Wikipedia", "donnees_du": maintenant(cfg).isoformat()}
        except (SourceIndisponible, KeyError, ValueError) as e:
            log.warning("Matchs : source indisponible (%s) — repli sur le cache", e)
            avert.append(f"Résultats des matchs : source indisponible, données du cache utilisées ({e})")
            matchs = []
    if not matchs:
        matchs, meta = lire_cache(cfg, "matchs", Match)
        etat["matchs"] = {"statut": "cache" if matchs else "aucune", "source": meta.get("source", "—"),
                          "donnees_du": meta.get("recupere_le")}
    # Ne garder que les équipes du tournoi (une page Wikipédia peut couvrir plusieurs groupes)
    equipes = set(cfg["tournoi"].get("equipes") or [])
    if equipes:
        matchs = [m for m in matchs if m.equipe1 in equipes and m.equipe2 in equipes]
    # Un score n'est compté que N heures après le début du match (évite les scores partiels saisis en direct)
    delai = timedelta(hours=cfg["sources"].get("delai_resultat_heures", 3))
    fuseau = ZoneInfo(cfg["tournoi"]["fuseau"])
    for m in matchs:
        if m.joue and m.debut and maintenant(cfg) < datetime.fromisoformat(m.debut).replace(tzinfo=fuseau) + delai:
            log.info("Match %s-%s commencé à %s : score %s-%s pas encore compté", m.equipe1, m.equipe2, m.debut, m.buts1, m.buts2)
            m.buts1 = m.buts2 = None
    numeroter_series(matchs)
    par_cle = {m.cle(): m for m in matchs}
    feuille = resultats_depuis_csv(lire_feuille_google(cfg, session, hors_ligne, "feuille_resultats_csv", avert))
    for m in feuille:
        m = placer_dans_serie(m, matchs)
        par_cle[m.cle()] = m
    if feuille:
        etat["matchs"]["feuille_google"] = len(feuille)
    manuels = lire_resultats_manuels(cfg)
    for m in manuels:
        m = placer_dans_serie(m, matchs)
        par_cle[m.cle()] = m
    if manuels:
        etat["matchs"]["corrections_manuelles"] = len(manuels)
        if etat["matchs"]["statut"] == "aucune":
            etat["matchs"].update(statut="manuel", source="Fichier manuel")
    return list(par_cle.values())


# ════════════════════════════════════════════════════════════════════════════
# 5. CORRESPONDANCE DES NOMS (Excel ↔ statistiques officielles)
# ════════════════════════════════════════════════════════════════════════════

class Correspondance:
    """Associe 'Prénom Nom (PAYS)' saisi dans le formulaire à une ligne de statistiques.
    Ordre des essais (toujours limité au même pays) :
      1. alias déclaré dans la config      2. nom normalisé identique
      3. mêmes mots dans un autre ordre     4. même nom de famille + même initiale (si unique)
      5. similarité ≥ 0,85 (si sans ambiguïté)"""

    def __init__(self, index: dict[str, StatJoueur], alias: dict[str, str]):
        self.index = index
        self.par_pays: dict[str, list[tuple[str, StatJoueur]]] = {}
        for k, s in index.items():
            self.par_pays.setdefault(s.pays, []).append((k.split("|")[0], s))
        self.alias = {}
        for source, cible in (alias or {}).items():
            ps, pc = parser_joueur(source), parser_joueur(cible)
            if ps and pc:
                self.alias[cle_joueur(*ps)] = pc

    def trouver(self, nom: str, pays: str | None) -> tuple[StatJoueur | None, str]:
        if not pays:
            return None, "pays manquant"
        if cle_joueur(nom, pays) in self.alias:
            nom, pays = self.alias[cle_joueur(nom, pays)]
        n = normaliser(nom)
        if f"{n}|{pays}" in self.index:
            return self.index[f"{n}|{pays}"], "exact"
        candidats = self.par_pays.get(pays, [])
        jetons = sorted(n.split())
        meme_mots = [s for cn, s in candidats if sorted(cn.split()) == jetons]
        if len(meme_mots) == 1:
            return meme_mots[0], "ordre des mots"
        mots = n.split()
        if len(mots) >= 2:
            prenom, famille = mots[0], " ".join(mots[1:])
            proches = [s for cn, s in candidats
                       if cn.endswith(" " + famille) and cn[:1] == prenom[:1]]
            if len(proches) == 1:
                return proches[0], "nom de famille + initiale"
        scores = sorted(((difflib.SequenceMatcher(None, n, cn).ratio(), s) for cn, s in candidats),
                        key=lambda x: -x[0])
        if scores and scores[0][0] >= 0.85 and (len(scores) == 1 or scores[1][0] < scores[0][0] - 0.05):
            return scores[0][1], f"similarité {scores[0][0]:.2f}"
        return None, "introuvable"


# ════════════════════════════════════════════════════════════════════════════
# 6. HISTORIQUE QUOTIDIEN (pour des remplacements qui ne réécrivent pas le passé)
# ════════════════════════════════════════════════════════════════════════════

class Historique:
    """Chaque exécution enregistre data/historique/AAAA-MM-JJ.json (cumul en fin de journée,
    heure locale du tournoi). On peut ainsi connaître les stats d'un joueur à une date donnée."""

    def __init__(self, cfg: dict):
        self.dossier = chemin_projet(cfg, cfg["dossier_historique"])
        self.cfg = cfg

    def enregistrer(self, index: dict[str, StatJoueur]) -> None:
        self.dossier.mkdir(parents=True, exist_ok=True)
        jour = maintenant(self.cfg).date().isoformat()
        donnees = {k: [s.buts, s.passes] for k, s in index.items()}
        (self.dossier / f"{jour}.json").write_text(json.dumps(donnees, ensure_ascii=False), encoding="utf-8")

    def a_la_fin_du(self, jour: date) -> dict[str, list[int]] | None:
        """Cumul à la fin de 'jour' (dernier instantané ≤ jour). None si aucun instantané."""
        fichiers = sorted(f for f in self.dossier.glob("*.json") if f.stem <= jour.isoformat())
        if not fichiers:
            return None
        return json.loads(fichiers[-1].read_text(encoding="utf-8"))


# ════════════════════════════════════════════════════════════════════════════
# 7. REMPLACEMENTS (blessure / retranchement)
# ════════════════════════════════════════════════════════════════════════════

def lire_blesses(cfg: dict) -> list[tuple[str, str | None]]:
    """Joueurs blessés : clé « blesses » de config/remplacements.json, au format « Prénom Nom (PAYS) ».
    Ils reçoivent l'étiquette « Blessé » sur le site (IDEE-008)."""
    f = chemin_projet(cfg, cfg["fichier_remplacements"])
    if not f.exists():
        return []
    noms = json.loads(f.read_text(encoding="utf-8")).get("blesses", [])
    return [p for p in (parser_joueur(n) for n in noms) if p]


def lire_remplacements(cfg: dict, avert: list) -> list[dict]:
    """Sources : config/remplacements.json ET, si présent, l'onglet « Remplacements » de l'Excel
    (colonnes : Participant, Sortant, Entrant, Date, Note). Participant « * » = tous."""
    liste = []
    f = chemin_projet(cfg, cfg["fichier_remplacements"])
    if f.exists():
        liste += json.loads(f.read_text(encoding="utf-8")).get("remplacements", [])
    try:
        df = pd.read_excel(chemin_projet(cfg, cfg["fichier_selections"]), sheet_name="Remplacements", dtype=object)
        for _, l in df.iterrows():
            if pd.notna(l.get("Sortant")) and pd.notna(l.get("Entrant")):
                d = l.get("Date")
                liste.append({"participant": str(l.get("Participant") or "*").strip() or "*",
                              "sortant": str(l["Sortant"]).strip(), "entrant": str(l["Entrant"]).strip(),
                              "date": pd.Timestamp(d).date().isoformat() if pd.notna(d) else None,
                              "note": "" if pd.isna(l.get("Note")) else str(l.get("Note"))})
    except (ValueError, KeyError, FileNotFoundError):
        pass  # pas d'onglet Remplacements : normal
    for r in liste:
        if not r.get("date"):
            avert.append(f"Remplacement {r.get('sortant')} → {r.get('entrant')} sans date : ignoré")
    return sorted((r for r in liste if r.get("date")), key=lambda r: r["date"])


@dataclass
class Segment:
    """Période pendant laquelle un joueur occupe une case de l'alignement."""
    nom: str
    pays: str | None
    debut: str | None = None   # date (incluse) à partir de laquelle ses points comptent
    fin: str | None = None     # date (exclue) à partir de laquelle ils ne comptent plus
    note: str = ""
    base_forcee: dict | None = None   # stats de départ imposées (si aucun historique)
    gel_force: dict | None = None     # stats finales imposées pour le sortant


# ════════════════════════════════════════════════════════════════════════════
# 8. FICHES ET STATUTS DES ÉQUIPES
# ════════════════════════════════════════════════════════════════════════════

def fiches_equipes(matchs: list[Match], cfg: dict) -> dict[str, dict]:
    bareme = cfg["points"]
    fiches: dict[str, dict] = {}

    def fiche(code):
        return fiches.setdefault(code, {"code": code, "nom": nom_pays(code), "mj": 0, "W": 0, "OTW": 0,
                                        "OTL": 0, "L": 0, "bp": 0, "bc": 0, "points": 0})
    for m in matchs:
        fiche(m.equipe1), fiche(m.equipe2)
        if not m.joue:
            continue
        g, p = fiche(m.gagnant), fiche(m.perdant)
        g["mj"] += 1; p["mj"] += 1
        bg, bp = max(m.buts1, m.buts2), min(m.buts1, m.buts2)
        g["bp"] += bg; g["bc"] += bp; p["bp"] += bp; p["bc"] += bg
        if m.decision == "REG":
            g["W"] += 1; p["L"] += 1
        else:
            g["OTW"] += 1; p["OTL"] += 1
    for f in fiches.values():
        f["points"] = sum(f[k] * bareme[k] for k in ("W", "OTW", "OTL", "L"))
    return fiches


def statuts_equipes(matchs: list[Match], cfg: dict) -> dict[str, str]:
    """actif | hors_course | elimine | or | argent | bronze — déduit du parcours, puis forçages de la config."""
    equipes = {e for m in matchs for e in (m.equipe1, m.equipe2)} | set(cfg["tournoi"].get("equipes", []))
    statut = {e: "actif" for e in equipes}
    prelim = [m for m in matchs if m.ronde == "preliminaire"]
    # Premier tour éliminatoire : les quarts s'il y en a (Mondial junior), sinon les demies (Division I)
    premier_tour = [m for m in matchs if m.ronde == "quart"] or [m for m in matchs if m.ronde == "demi"]
    prelim_fini = sum(m.joue for m in prelim) >= cfg["tournoi"]["nb_matchs_preliminaires"]
    qualifies = {e for m in premier_tour for e in (m.equipe1, m.equipe2)}
    if prelim_fini and len(qualifies) >= cfg["tournoi"].get("nb_equipes_qualifiees", 8):
        for e in equipes - qualifies:
            statut[e] = "elimine"
    for m in matchs:
        if not m.joue:
            continue
        if m.ronde in ("quart", "relegation"):
            statut[m.perdant] = "elimine"
        elif m.ronde == "bronze":
            statut[m.gagnant], statut[m.perdant] = "bronze", "elimine"
        elif m.ronde == "finale":
            statut[m.gagnant], statut[m.perdant] = "or", "argent"
        # perdant d'une demi-finale : reste « actif » (il joue encore le match de bronze)
    # IDEE-026 : hors de la course aux médailles mais encore un match à l'horaire (relégation, classement) :
    # pas de badge ni de noms grisés (ses joueurs accumulent encore des points) ; « elimine » après son dernier match
    a_jouer = {e for m in matchs if not m.joue for e in (m.equipe1, m.equipe2)}
    for e, s in statut.items():
        if s == "elimine" and e in a_jouer:
            statut[e] = "hors_course"
    statut.update({normaliser_code(k) or k: v for k, v in cfg.get("statut_equipes_force", {}).items()})
    return statut


# ════════════════════════════════════════════════════════════════════════════
# 9. MOTEUR DE CALCUL DU POOL
# ════════════════════════════════════════════════════════════════════════════

def calculer(cfg: dict, participants: list[Participant], index: dict[str, StatJoueur],
             matchs: list[Match], historique: Historique, avert: list) -> dict:
    bareme = cfg["points"]
    corr = Correspondance(index, cfg.get("alias_joueurs", {}))
    fiches = fiches_equipes(matchs, cfg)
    statuts = statuts_equipes(matchs, cfg)
    remplacements = lire_remplacements(cfg, avert)
    blesses = lire_blesses(cfg)
    debut_tournoi = date.fromisoformat(cfg["tournoi"]["date_debut"])
    introuvables: set[str] = set()

    def stats_courantes(nom, pays) -> tuple[StatJoueur | None, list[int]]:
        s, methode = corr.trouver(nom, pays)
        if s is None:
            # Alerte seulement si l'équipe du joueur a déjà joué (sinon, 0 point est normal) — répétition du 22 déc.
            if tournoi_commence(cfg) and fiches.get(pays, {}).get("mj", 0) > 0:
                introuvables.add(f"{nom} ({pays or '?'})")
            return None, [0, 0]
        return s, [s.buts, s.passes]

    def stats_au(nom, pays, jour_exclu: str) -> list[int] | None:
        """Cumul juste avant 'jour_exclu' (= fin de la veille)."""
        veille = date.fromisoformat(jour_exclu) - timedelta(days=1)
        if veille < debut_tournoi:
            return [0, 0]
        instantane = historique.a_la_fin_du(veille)
        if instantane is None:
            return None
        s, _ = corr.trouver(nom, pays)
        return instantane.get(cle_joueur(s.nom, s.pays), [0, 0]) if s else [0, 0]

    def meme_joueur(a: tuple, b: tuple) -> bool:
        """Même personne si les noms normalisés concordent, ou s'ils renvoient à la même ligne de stats."""
        if cle_joueur(*a) == cle_joueur(*b):
            return True
        sa, sb = corr.trouver(*a)[0], corr.trouver(*b)[0]
        return sa is not None and sa is sb

    def est_blesse(nom, pays) -> bool:
        return any(meme_joueur((nom, pays), b) for b in blesses)

    repeches: dict[str, dict] = {}   # joueur -> fiche + nombre de participants qui l'ont choisi

    def noter_repeche(nom, pays, participant):
        stat, _ = corr.trouver(nom, pays)
        k = cle_joueur(stat.nom, stat.pays) if stat else cle_joueur(nom, pays)
        f = repeches.setdefault(k, {"joueur": stat.nom if stat else nom, "pays": pays, "trouve": stat is not None,
                                    "mj": stat.mj if stat else 0, "buts": stat.buts if stat else 0,
                                    "passes": stat.passes if stat else 0,
                                    "points": (stat.buts * bareme["but"] + stat.passes * bareme["passe"]) if stat else 0,
                                    "statut": statuts.get(pays, "inconnu"), "blesse": est_blesse(nom, pays),
                                    "choisi_par": []})
        if participant not in f["choisi_par"]:
            f["choisi_par"].append(participant)

    classement = []
    for p in participants:
        # Construction des segments de chaque case, en appliquant les remplacements dans l'ordre chronologique
        cases = [[Segment(nom, pays)] for nom, pays in p.choix]
        for r in remplacements:
            if r.get("participant", "*") not in ("*", p.nom):
                continue
            sortant, entrant = parser_joueur(r["sortant"]), parser_joueur(r["entrant"])
            for case in cases:
                actuel = case[-1]
                if meme_joueur((actuel.nom, actuel.pays), sortant):
                    actuel.fin = r["date"]
                    actuel.gel_force = r.get("stats_sortant_gelees")
                    case.append(Segment(entrant[0], entrant[1], debut=r["date"], note=r.get("note", ""),
                                        base_forcee=r.get("stats_entrant_au_depart")))
        lignes, buts_total, passes_total, meilleur = [], 0, 0, None
        for ronde, case in enumerate(cases, start=1):
            details = []
            for seg in case:
                noter_repeche(seg.nom, seg.pays, p.nom)
                stat, courant = stats_courantes(seg.nom, seg.pays)
                fin = courant
                if seg.fin:
                    fin = [seg.gel_force["buts"], seg.gel_force["passes"]] if seg.gel_force else stats_au(seg.nom, seg.pays, seg.fin)
                    if fin is None:
                        avert.append(f"{p.nom} : aucun historique avant le {seg.fin} pour {seg.nom} — "
                                     f"ses points actuels sont conservés (préciser 'stats_sortant_gelees' au besoin)")
                        fin = courant
                base = [0, 0]
                if seg.debut:
                    base = [seg.base_forcee["buts"], seg.base_forcee["passes"]] if seg.base_forcee else stats_au(seg.nom, seg.pays, seg.debut)
                    if base is None:
                        avert.append(f"{p.nom} : aucun historique avant le {seg.debut} pour {seg.nom} — "
                                     f"tous ses points comptent (préciser 'stats_entrant_au_depart' au besoin)")
                        base = [0, 0]
                b, a = max(fin[0] - base[0], 0), max(fin[1] - base[1], 0)
                pts = b * bareme["but"] + a * bareme["passe"]
                details.append({"joueur": stat.nom if stat else seg.nom, "pays": seg.pays, "debut": seg.debut,
                                "fin": seg.fin, "buts": b, "passes": a, "points": pts,
                                "mj": stat.mj if stat else 0, "trouve": stat is not None,
                                "statut": statuts.get(seg.pays, "inconnu"), "blesse": est_blesse(seg.nom, seg.pays),
                                "note": seg.note})
                buts_total += b
                passes_total += a
                if meilleur is None or pts > meilleur["points"]:
                    meilleur = {"joueur": details[-1]["joueur"], "pays": seg.pays, "points": pts}
            actif = details[-1]
            lignes.append({"ronde": ronde, **actif,
                           "buts": sum(d["buts"] for d in details), "passes": sum(d["passes"] for d in details),
                           "points": sum(d["points"] for d in details),
                           "historique": details[:-1]})   # segments précédents (joueurs remplacés)
        fiche = fiches.get(p.equipe) or {"code": p.equipe, "nom": nom_pays(p.equipe), "mj": 0, "W": 0,
                                         "OTW": 0, "OTL": 0, "L": 0, "points": 0}
        equipe = {**{k: fiche[k] for k in ("code", "nom", "mj", "W", "OTW", "OTL", "L", "points")},
                  "statut": statuts.get(p.equipe, "inconnu")} if p.equipe else None
        pts_joueurs = buts_total * bareme["but"] + passes_total * bareme["passe"]
        pts_equipe = equipe["points"] if equipe else 0
        classement.append({
            "participant": p.nom, "points": pts_joueurs + pts_equipe, "pts_joueurs": pts_joueurs,
            "buts": buts_total, "passes": passes_total, "pts_equipe": pts_equipe,
            "meilleur": meilleur or {"joueur": "—", "pays": None, "points": 0},
            "actifs": sum(1 for l in lignes if l["statut"] == "actif") + (1 if equipe and equipe["statut"] == "actif" else 0),
            "choix": lignes, "equipe": equipe,
        })

    # Bris d'égalité (décision de l'administrateur, 10 déc. 2026) : aucun pendant le tournoi, les participants
    # à égalité de points partagent le même rang. Une fois la finale jouée : meilleur classement final de
    # l'équipe nationale choisie ; si l'égalité persiste, la position reste partagée.
    finale_jouee = any(m.joue and m.ronde == "finale" for m in matchs)
    rangs_eq = rang_final_equipes(matchs, statuts) if finale_jouee else {}

    def cle_tri(c):
        rang_eq = rangs_eq.get((c["equipe"] or {}).get("code")) or 99
        return (c["points"], -rang_eq) if finale_jouee else (c["points"],)
    classement.sort(key=lambda c: (tuple(-x for x in cle_tri(c)), normaliser(c["participant"])))
    for i, c in enumerate(classement):
        if i and cle_tri(c) == cle_tri(classement[i - 1]):
            c["rang"] = classement[i - 1]["rang"]
            c["egalite"] = classement[i - 1]["egalite"] = True
        else:
            c["rang"], c["egalite"] = i + 1, False
        # Indique quel critère a départagé ce participant du précédent (affiché dans l'interface)
        c["departage"] = None
        if i and c["points"] == classement[i - 1]["points"] and not c["egalite"]:
            c["departage"] = "classement final de l'équipe"

    for nom in sorted(introuvables):
        avert.append(f"Joueur sans statistiques (0 pt pour l'instant ; vérifier l'orthographe ou ajouter un alias) : {nom}")

    equipes = sorted(({**f, "statut": statuts.get(f["code"], "inconnu")} for f in fiches.values()),
                     key=lambda f: (-f["points"], -(f["bp"] - f["bc"]), f["nom"]))
    joueurs_repeches = sorted(repeches.values(), key=lambda j: (-j["points"], -j["buts"], j["joueur"]))
    return {"classement": classement, "equipes": equipes, "joueurs_repeches": joueurs_repeches,
            "matchs_joues": sum(m.joue for m in matchs), "matchs_total": len(matchs)}


# ════════════════════════════════════════════════════════════════════════════
# 10. PROGRAMME PRINCIPAL
# ════════════════════════════════════════════════════════════════════════════

NOMS_RONDES = {"preliminaire": "Ronde préliminaire", "quart": "Quart de finale", "demi": "Demi-finale",
               "bronze": "Match de la médaille de bronze", "finale": "Finale", "classement": "Série de classement",
               "relegation": "Relégation", "autre": "Match"}


def lire_buts(cfg: dict) -> dict[tuple[str, str], list[dict]]:
    """IDEE-012 : buts relevés sur les feuilles de match (data/…/manuel/buts.csv), regroupés par match.
    Colonnes : ronde,equipe1,equipe2,temps (horloge du match, ex. 33:31),equipe,type (EQ, PP1, SH1, EN…),
    buteur,passe1,passe2 — joueurs au format « Prénom Nom (PAYS) » ; date (facultative, AAAA-MM-JJ) :
    obligatoire seulement pour distinguer les matchs d'une série entre les mêmes équipes.
    Clé : (ronde|équipes, date ou "")."""
    if "dossier_manuel" not in cfg:
        return {}
    f = chemin_projet(cfg, cfg["dossier_manuel"]) / "buts.csv"
    if not f.exists():
        return {}
    par_match: dict[tuple[str, str], list[dict]] = {}
    for l in _lignes_csv(f.read_text(encoding="utf-8-sig")):
        e1, e2 = code_pays(l.get("equipe1")), code_pays(l.get("equipe2"))
        if not e1 or not e2 or not l.get("buteur"):
            continue
        ronde = normaliser(l.get("ronde") or "preliminaire").replace(" ", "_") or "preliminaire"
        cle = (Match(ronde, e1, e2).cle_serie(), (l.get("date") or "").strip()[:10])
        joueurs = []
        for champ in ("buteur", "passe1", "passe2"):
            p = parser_joueur(l.get(champ))
            joueurs.append({"nom": p[0], "pays": p[1]} if p else None)
        par_match.setdefault(cle, []).append({
            "temps": l.get("temps", ""), "equipe": code_pays(l.get("equipe")), "type": (l.get("type") or "").upper(),
            "buteur": joueurs[0], "passes": [j for j in joueurs[1:] if j]})
    for buts in par_match.values():
        buts.sort(key=lambda b: tuple(int(x) for x in re.findall(r"\d+", b["temps"])[:2]) or (999,))
    return par_match


def horaire(cfg: dict, matchs: list[Match], repeches: set[str] | None = None) -> list[dict]:
    """Liste des matchs pour l'onglet Horaire (IDEE-007), triée par heure de début.
    L'heure est convertie en UTC : le navigateur l'affiche dans le fuseau du visiteur et
    en déduit l'indicateur « En direct »."""
    fuseau = ZoneInfo(cfg["tournoi"]["fuseau"])
    sommaires = lire_buts(cfg)
    repeches = repeches or set()

    def marquer(j):  # joueur repêché par au moins un participant → mis en évidence
        if j:
            j["repeche"] = " ".join(sorted(normaliser(j["nom"]).split())) + f"|{j['pays']}" in repeches
        return j
    res = []
    for m in matchs:
        buts = sommaires.get((m.cle_serie(), (m.debut or "")[:10]))
        if buts is None and m.numero == 1:   # lignes sans date : premier match de la série
            buts = sommaires.get((m.cle_serie(), ""))
        for b in buts or []:
            marquer(b["buteur"])
            for p in b["passes"]:
                marquer(p)
        debut = (datetime.fromisoformat(m.debut).replace(tzinfo=fuseau).astimezone(timezone.utc)
                 .isoformat(timespec="minutes")) if m.debut else None
        res.append({"ronde": m.ronde, "ronde_nom": NOMS_RONDES.get(m.ronde, "Match"), "debut": debut,
                    "equipe1": m.equipe1, "equipe2": m.equipe2, "nom1": nom_pays(m.equipe1), "nom2": nom_pays(m.equipe2),
                    "buts1": m.buts1, "buts2": m.buts2, "decision": m.decision if m.joue else None, "joue": m.joue,
                    "numero": m.numero,
                    "sommaire": buts})
    return sorted(res, key=lambda x: (x["debut"] or "9999", x["equipe1"]))


# ════════════════════════════════════════════════════════════════════════════
# 10b. BILAN DU TOURNOI (IDEE-038) — chiffres du Tournament report, calculés après la finale
# ════════════════════════════════════════════════════════════════════════════

def _cle_nom(nom: str, pays: str | None) -> str:
    return " ".join(sorted(normaliser(nom).split())) + f"|{pays}"


def bilan_tournoi(cfg: dict, classement: list[dict], matchs: list[Match], joueurs_repeches: list[dict],
                  avert: list) -> dict | None:
    """Points de chaque participant jour par jour, rangs, meilleure et pire journée, meilleur et pire choix
    de chaque ronde. Reconstruit à partir des matchs (points d'équipe) et de buts.csv (buts et passes),
    puis vérifié contre le total du classement : un écart est signalé et marque le bilan « incomplet »."""
    if not any(m.joue and m.ronde == "finale" for m in matchs):
        return None
    bareme = cfg["points"]
    sommaires = lire_buts(cfg)
    joueur_jour: dict[tuple[str, str], int] = {}   # (clé joueur, jour) -> points
    equipe_jour: dict[tuple[str, str], int] = {}   # (code équipe, jour) -> points
    jours: set[str] = set()
    for m in matchs:
        if not m.joue or not m.debut:
            continue
        jour = m.debut[:10]
        jours.add(jour)
        prol = m.decision != "REG"
        for code, k in ((m.gagnant, "OTW" if prol else "W"), (m.perdant, "OTL" if prol else "L")):
            equipe_jour[(code, jour)] = equipe_jour.get((code, jour), 0) + bareme[k]
        buts = sommaires.get((m.cle_serie(), m.debut[:10]))
        if buts is None and m.numero == 1:
            buts = sommaires.get((m.cle_serie(), ""))
        for b in buts or []:
            for j, pts in [(b["buteur"], bareme["but"])] + [(a, bareme["passe"]) for a in b["passes"]]:
                if j:
                    k = (_cle_nom(j["nom"], j["pays"]), jour)
                    joueur_jour[k] = joueur_jour.get(k, 0) + pts
    jours_tries = sorted(jours)

    def compte(seg: dict, jour: str) -> bool:
        return (not seg.get("debut") or jour >= seg["debut"]) and (not seg.get("fin") or jour < seg["fin"])

    par_participant: dict[str, list[int]] = {}
    choix_points: dict[str, list[dict]] = {}
    incomplet = []
    for c in classement:
        quotidien = []
        for jour in jours_tries:
            pts = equipe_jour.get(((c["equipe"] or {}).get("code"), jour), 0)
            for l in c["choix"]:
                for seg in l["historique"] + [l]:
                    if compte(seg, jour):
                        pts += joueur_jour.get((_cle_nom(seg["joueur"], seg["pays"]), jour), 0)
            quotidien.append(pts)
        par_participant[c["participant"]] = quotidien
        if sum(quotidien) != c["points"]:
            incomplet.append(f"{c['participant']} ({sum(quotidien)} contre {c['points']})")
        choix_points[c["participant"]] = c["choix"]
    if incomplet:
        avert.append("Bilan du tournoi : les buts de buts.csv ne donnent pas les totaux du classement pour "
                     + ", ".join(incomplet) + " — vérifier buts.csv avant le Tournament report")

    def rangs(points: dict[str, int]) -> dict[str, int]:
        ordre = sorted(points.items(), key=lambda kv: -kv[1])
        res, prec = {}, None
        for i, (nom, pts) in enumerate(ordre):
            res[nom] = res[prec] if prec is not None and points[prec] == pts else i + 1
            prec = nom
        return res

    serie, cumul = [], {n: 0 for n in par_participant}
    for i, jour in enumerate(jours_tries):
        for n, q in par_participant.items():
            cumul[n] += q[i]
        r = rangs(cumul)
        if i == len(jours_tries) - 1:   # dernier jour : rang final, bris d'égalité compris
            r = {c["participant"]: c["rang"] for c in classement}
        serie.append({"date": jour, "points": {n: q[i] for n, q in par_participant.items()},
                      "cumul": dict(cumul), "rang": r})

    def extremes(items: list[dict], cle: str) -> tuple[list[dict], list[dict]]:
        if not items:
            return [], []
        hi, lo = max(x[cle] for x in items), min(x[cle] for x in items)
        return [x for x in items if x[cle] == hi], [x for x in items if x[cle] == lo]

    journees = [{"participant": n, "date": jour, "points": par_participant[n][i]}
                for i, jour in enumerate(jours_tries) for n in par_participant]
    meilleures, pires = extremes(journees, "points")
    rondes = []
    nb_rondes = max((len(c["choix"]) for c in classement), default=0)
    for r in range(nb_rondes):
        items = [{"participant": n, "joueur": ch[r]["joueur"], "pays": ch[r]["pays"], "points": ch[r]["points"]}
                 for n, ch in choix_points.items() if len(ch) > r]
        hi, lo = extremes(items, "points")
        rondes.append({"ronde": r + 1, "meilleur": hi, "pire": lo})
    equipes = [{"participant": c["participant"], "code": c["equipe"]["code"], "nom": c["equipe"]["nom"],
                "points": c["pts_equipe"], "statut": c["equipe"]["statut"]} for c in classement if c["equipe"]]
    meilleure_eq, pire_eq = extremes(equipes, "points")
    top = joueurs_repeches[0]["points"] if joueurs_repeches else 0
    en_tete = {n: sum(1 for j in serie if j["rang"][n] == 1) for n in par_participant}
    return {
        "jours": serie,
        "meilleures_journees": meilleures, "pires_journees": pires,
        "rondes": rondes,
        "meilleurs_joueurs": [{k: j[k] for k in ("joueur", "pays", "buts", "passes", "points", "choisi_par")}
                              for j in joueurs_repeches if j["points"] == top and top > 0],
        "meilleures_equipes": meilleure_eq, "pires_equipes": pire_eq,
        "jours_en_tete": en_tete,
        "incomplet": bool(incomplet),
    }


# ════════════════════════════════════════════════════════════════════════════
# 11. HALL OF FAME (IDEE-006)
# ════════════════════════════════════════════════════════════════════════════

MEDAILLES = {1: "or", 2: "argent", 3: "bronze"}


def lire_options_rondes(cfg: dict) -> dict[int, dict]:
    """IDEE-049 : joueurs offerts dans chaque ronde du Forms, {numéro du Forms: {"titre", "options"}}.
    Fichier : « # Ronde N — Titre », puis un « Prénom Nom (PAYS) » par ligne."""
    f = chemin_projet(cfg, cfg["fichier_options"]) if cfg.get("fichier_options") else None
    if not f or not f.exists():
        return {}
    rondes: dict[int, dict] = {}
    courante = None
    for ligne in f.read_text(encoding="utf-8").splitlines():
        ligne = ligne.strip()
        m = re.match(r"#\s*Ronde\s+(\d+)\s*[—–-]\s*(.+)$", ligne)
        if m:
            courante = rondes.setdefault(int(m.group(1)), {"titre": m.group(2).strip(), "options": []})
        elif ligne and not ligne.startswith("#") and courante is not None:
            joueur = parser_joueur(ligne)
            if joueur and joueur[1]:
                courante["options"].append(joueur)
    return rondes


def comparer_rondes(cfg: dict, resultat: dict, index: dict[str, StatJoueur], avert: list) -> list[dict]:
    """IDEE-049 : pour chaque ronde du site, tous les joueurs offerts (plus les réponses « Autre »), leurs points
    et qui les a choisis. Affichage seulement : ne change jamais le pointage."""
    offertes = lire_options_rondes(cfg)
    if not offertes or not resultat["classement"]:
        return []
    corr = Correspondance(index, cfg.get("alias_joueurs", {}))
    bareme = cfg["points"]
    fiches = {_cle_nom(j["joueur"], j["pays"]): j for j in resultat["joueurs_repeches"]}
    rondes = []
    for i, titre in enumerate(cfg.get("_titres_rondes", []), start=1):
        m = re.match(r"\s*Ronde\s+(\d+)\b", titre)   # l'ordre des colonnes n'est pas celui des numéros du Forms
        offerte = offertes.get(int(m.group(1))) if m else None
        if not offerte:
            continue
        joueurs: dict[str, dict] = {}
        for nom, pays in offerte["options"]:
            stat, methode = corr.trouver(nom, pays)
            if stat and methode.startswith("similarité") and _cle_nom(stat.nom, pays) not in fiches:
                # Joueur jamais choisi : un simple air de famille ne suffit pas à lui donner les points d'un autre
                avert.append(f"Comparaison des rondes : « {nom} ({pays}) » ressemble à « {stat.nom} » ({methode}) ; "
                             f"ses points ne sont pas affichés")
                stat = None
            joueurs[_cle_nom(stat.nom if stat else nom, pays)] = {
                "joueur": stat.nom if stat else nom, "pays": pays, "autre": False, "choisi_par": [],
                "points": stat.buts * bareme["but"] + stat.passes * bareme["passe"] if stat else 0}
        for p in resultat["classement"]:
            case = next((c for c in p["choix"] if c["ronde"] == i), None)
            if not case:
                continue
            choix = (case["historique"] or [case])[0]   # choix d'origine
            k = _cle_nom(choix["joueur"], choix["pays"])
            j = joueurs.setdefault(k, {"joueur": choix["joueur"], "pays": choix["pays"], "autre": True,
                                       "choisi_par": [], "points": fiches[k]["points"] if k in fiches else 0})
            j["choisi_par"].append(p["participant"])
        rondes.append({"ronde": i, "titre": offerte["titre"],
                       "joueurs": sorted(joueurs.values(), key=lambda j: (-j["points"], -len(j["choisi_par"]),
                                                                          normaliser(j["joueur"])))})
    return rondes


def rang_final_equipes(matchs: list[Match], statuts: dict[str, str]) -> dict[str, int]:
    """Rang final approximatif de chaque équipe, pour le bris d'égalité du HOF :
    or 1, argent 2, bronze 3, perdant du match de bronze 4, perdant d'un quart 5, les autres 9."""
    rangs = {e: 9 for e in statuts}
    for m in matchs:
        if m.joue and m.ronde == "quart":
            rangs[m.perdant] = 5
        if m.joue and m.ronde == "bronze":
            rangs[m.perdant] = 4
    for e, s in statuts.items():
        if s in ("or", "argent", "bronze"):
            rangs[e] = {"or": 1, "argent": 2, "bronze": 3}[s]
    return rangs


def classer_edition(lignes: list[dict], noms: dict[str, str]) -> list[dict]:
    """Classe une édition : points, puis meilleur rang final de l'équipe choisie (si connu).
    Égalité parfaite = même rang (médaille partagée). Trash Bowl = tous les participants au plus bas total."""
    def cle(l):
        return (-l["points"], l.get("rang_equipe") or 99)
    tri = sorted(lignes, key=lambda l: (cle(l), normaliser(l["nom"])))
    bas = min((l["points"] for l in tri), default=None)
    res = []
    for i, l in enumerate(tri):
        rang = res[-1]["rang"] if i and cle(l) == cle(tri[i - 1]) else i + 1
        res.append({"rang": rang, "nom": noms.get(l["nom"], l["nom"]), "inscrit": l["nom"], "points": l["points"],
                    "medaille": MEDAILLES.get(rang), "trash_bowl": len(tri) > 1 and l["points"] == bas})
    return res


def palmares(cfg: dict, classement: list[dict], matchs: list[Match], statuts: dict[str, str],
             avert: list) -> dict | None:
    """Podiums, Trash Bowl et tableau des médailles. L'édition en cours s'ajoute toute seule (et est
    enregistrée dans le fichier du HOF) dès que la finale du tournoi est jouée."""
    if not cfg.get("fichier_hof"):
        return None
    f = chemin_projet(cfg, cfg["fichier_hof"])
    if not f.exists():
        avert.append(f"Hall of Fame : fichier introuvable ({cfg['fichier_hof']}).")
        return None
    donnees = json.loads(f.read_text(encoding="utf-8"))
    noms = donnees.get("noms", {})
    annee = int(cfg["tournoi"]["date_fin"][:4])
    finale_jouee = any(m.joue and m.ronde == "finale" for m in matchs)
    # « hof_ajout_auto »: false (IDEE-039, vrai pool 2027 ; aussi le test de Budapest) : le HOF n'ajoute pas le
    # tournoi en cours. Après la finale, Claude montre l'entrée à l'administrateur et ne passe à true qu'après son « go ».
    if finale_jouee and classement and cfg.get("hof_ajout_auto", True):
        rangs = rang_final_equipes(matchs, statuts)
        auto = {"annee": annee, "lieu": cfg["tournoi"].get("lieu", ""), "auto": True,
                "logo": cfg["tournoi"].get("logo", ""), "couleurs": cfg["tournoi"].get("couleurs", {}),
                "embleme": cfg["tournoi"].get("embleme", ""), "pays": cfg["tournoi"].get("pays", ""),
                "villes": cfg["tournoi"].get("villes", ""),
                "source": "Classement final du pool (ajouté automatiquement)",
                "classement": [{"nom": c["participant"], "points": c["points"],
                                "rang_equipe": rangs.get((c.get("equipe") or {}).get("code"))} for c in classement]}
        anciennes = [e for e in donnees["editions"] if e["annee"] != annee]
        if any(e["annee"] == annee and not e.get("auto") for e in donnees["editions"]):
            auto = None   # édition saisie à la main : on ne l'écrase pas
        if auto:
            donnees["editions"] = sorted(anciennes + [auto], key=lambda e: -e["annee"])
            texte = json.dumps(donnees, ensure_ascii=False, indent=2) + "\n"
            if texte != f.read_text(encoding="utf-8"):
                f.write_text(texte, encoding="utf-8")
    editions, tableau = [], {}
    for e in sorted(donnees["editions"], key=lambda e: -e["annee"]):
        cl = classer_edition(e["classement"], noms)
        editions.append({"annee": e["annee"], "lieu": e.get("lieu", ""), "source": e.get("source", ""),
                         "logo": e.get("logo", ""), "couleurs": e.get("couleurs", {}),
                         "embleme": e.get("embleme", ""), "pays": e.get("pays", ""), "villes": e.get("villes", ""),
                         "participants": len(cl), "classement": cl})
        for l in cl:
            t = tableau.setdefault(l["nom"], {"nom": l["nom"], "participations": 0, "or": 0, "argent": 0,
                                              "bronze": 0, "trash_bowl": 0, "annees": [], "recompenses": []})
            t["participations"] += 1
            t["annees"].append(e["annee"])
            if l["medaille"]:
                t[l["medaille"]] += 1
                t["recompenses"].append({"annee": e["annee"], "type": l["medaille"]})
            if l["trash_bowl"]:
                t["trash_bowl"] += 1
                t["recompenses"].append({"annee": e["annee"], "type": "trash"})
    medailles = sorted(tableau.values(), key=lambda t: (-t["or"], -t["argent"], -t["bronze"],
                                                        -t["participations"], t["trash_bowl"], normaliser(t["nom"])))
    for i, t in enumerate(medailles):
        t["recompenses"].sort(key=lambda r: r["annee"])
        cle = (t["or"], t["argent"], t["bronze"])
        prec = medailles[i - 1] if i else None
        if not any(cle):
            t["rang"] = None   # sans médaille : pas de rang au tableau
        else:
            t["rang"] = prec["rang"] if prec and (prec["or"], prec["argent"], prec["bronze"]) == cle else i + 1
    return {"editions": editions, "medailles": medailles}


def diagnostic(cfg: dict) -> None:
    """Affiche ce que chaque source renvoie, sans rien écrire."""
    session = creer_session(cfg)
    for nom, fn in (("Joueurs (EliteProspects)", recuperer_joueurs_eliteprospects),
                    ("Matchs (Wikipedia)", recuperer_matchs_wikipedia)):
        print(f"\n=== {nom} ===")
        if fn is recuperer_joueurs_eliteprospects and not cfg["sources"].get("joueurs_eliteprospects"):
            print("  Désactivée : stats tirées des feuilles de match (data/…/manuel/stats_joueurs.csv).")
            continue
        try:
            res = fn(session, cfg)
            print(f"{len(res)} éléments reçus. Exemples :")
            for e in res[:8]:
                print("  ", e)
        except SourceIndisponible as e:
            print("  ÉCHEC :", e)


# ════════════════════════════════════════════════════════════════════════════
# 12. VEILLE DES RÉSULTATS (IDEE-024)
# ════════════════════════════════════════════════════════════════════════════
# Wikipédia publie parfois le score bien après la fin du match, et GitHub ne lance la mise à jour
# qu'environ une fois l'heure. La veille (workflow veille-resultats.yml, séparé de la mise à jour pour
# ne jamais la bloquer) revérifie Wikipédia à intervalle fixe pour les matchs « Résultat en attente » ;
# dès qu'un score arrive, elle relance la mise à jour normale, puis s'arrête.

def matchs_a_veiller(cfg: dict, quand: datetime | None = None) -> list[dict]:
    """Matchs du site publié (pool.json) en « Résultat en attente » encore dans la fenêtre de veille :
    sans score, entre la fin prévue (début + delai_resultat_heures) et la fin prévue + veille_heures."""
    f = chemin_projet(cfg, cfg["sortie"])
    if not f.exists():
        return []
    quand = quand or datetime.now(timezone.utc)
    src = cfg["sources"]
    fin_prevue = timedelta(hours=src.get("delai_resultat_heures", 3))
    fenetre = timedelta(hours=src.get("veille_heures", 4))
    res = []
    for m in json.loads(f.read_text(encoding="utf-8")).get("horaire", []):
        if m.get("joue") or not m.get("debut"):
            continue
        fin = datetime.fromisoformat(m["debut"]) + fin_prevue
        if fin <= quand < fin + fenetre:
            res.append({**m, "veille_jusqu_a": fin + fenetre})
    return res


def _cle_horaire(m: dict) -> str:
    n = m.get("numero") or 1
    return f"{m['ronde']}|{'-'.join(sorted((m['equipe1'], m['equipe2'])))}" + (f"|{n}" if n > 1 else "")


def veiller(cfgs: list[dict], session=None, dormir=None, horloge=None) -> list[str]:
    """Boucle de veille. Renvoie les matchs dont le score vient d'arriver sur Wikipédia (liste vide :
    plus rien à veiller, ou fenêtre de veille écoulée sans score)."""
    import time
    dormir = dormir or time.sleep
    horloge = horloge or (lambda: datetime.now(timezone.utc))
    session = session or creer_session(cfgs[0])
    intervalle = min(c["sources"].get("veille_minutes", 10) for c in cfgs)
    while True:
        quand = horloge()
        a_veiller = [(c, m) for c in cfgs for m in matchs_a_veiller(c, quand)]
        if not a_veiller:
            log.info("Veille : aucun match en attente de résultat")
            return []
        log.info("Veille : %s", ", ".join(f"{m['equipe1']}-{m['equipe2']}" for _, m in a_veiller))
        # On attend AVANT de vérifier : la mise à jour qui vient de lancer la veille a déjà lu Wikipédia.
        # (Évite aussi une boucle rapide mise à jour ↔ veille si la mise à jour n'arrivait pas à lire Wikipédia.)
        fin = max(m["veille_jusqu_a"] for _, m in a_veiller)
        attente = min(timedelta(minutes=intervalle), fin - quand)
        dormir(max(attente.total_seconds(), 0))
        arrives, pages = [], {}
        for c, m in a_veiller:
            page = c["sources"]["matchs_wikipedia_page"]
            if page not in pages:
                try:
                    pages[page] = {w.cle(): w for w in numeroter_series(recuperer_matchs_wikipedia(session, c))}
                except (SourceIndisponible, KeyError, ValueError) as e:
                    log.warning("Veille : Wikipédia indisponible (%s), nouvel essai au prochain tour", e)
                    pages[page] = {}
            w = pages[page].get(_cle_horaire(m))
            if w and w.joue:
                arrives.append(f"{m['equipe1']}-{m['equipe2']} {w.buts1}-{w.buts2}")
        if arrives:
            log.info("Veille : score arrivé (%s), mise à jour à lancer", ", ".join(arrives))
            return arrives


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Mise à jour du pool WJC")
    ap.add_argument("--config", default=str(RACINE / "config" / "config.json"))
    ap.add_argument("--hors-ligne", action="store_true", help="n'interroge aucun site (cache + manuel)")
    ap.add_argument("--diagnostic", action="store_true", help="teste les sources et quitte")
    ap.add_argument("--veille", action="store_true",
                    help="IDEE-024 : attend le score des matchs « Résultat en attente » (toutes les --config)")
    ap.add_argument("--config-veille", action="append", default=[],
                    help="autre config à veiller en même temps (ex. la page de test)")
    ap.add_argument("-v", "--verbeux", action="store_true")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbeux else logging.INFO,
                        format="%(asctime)s %(levelname)-7s %(message)s", datefmt="%H:%M:%S")

    cfg = charger_config(Path(args.config))
    if args.veille:
        cfgs = [cfg] + [charger_config(Path(c)) for c in args.config_veille]
        arrives = veiller(cfgs)
        print("resultat_arrive=" + ("oui" if arrives else "non"))
        return 0
    if args.diagnostic:
        diagnostic(cfg)
        return 0

    avert: list[str] = []
    etat: dict = {}
    session = None if args.hors_ligne else creer_session(cfg)
    participants = lire_selections(cfg, avert)
    index = obtenir_joueurs(cfg, session, args.hors_ligne, etat, avert)
    matchs = obtenir_matchs(cfg, session, args.hors_ligne, etat, avert)
    # IDEE-016 (plan A) : sans source automatique, le voyant suit les feuilles de match entrées
    if etat.get("joueurs", {}).get("statut") != "ok":
        manquants = feuilles_manquantes(cfg, matchs)
        etat["joueurs"].update(statut="attente" if manquants else "ok", source="Feuilles de match",
                               manquantes=len(manquants), matchs_manquants=manquants)

    avert += controler_stats(cfg, matchs)   # IDEE-041

    historique = Historique(cfg)
    if index and maintenant(cfg).date() >= date.fromisoformat(cfg["tournoi"]["date_debut"]):
        historique.enregistrer(index)

    resultat = calculer(cfg, participants, index, matchs, historique, avert)
    repeches = {" ".join(sorted(normaliser(j["joueur"]).split())) + f"|{j['pays']}" for j in resultat["joueurs_repeches"]}
    resultat["horaire"] = horaire(cfg, matchs, repeches)
    rondes = comparer_rondes(cfg, resultat, index, avert)
    if rondes:
        resultat["rondes"] = rondes
    bilan = bilan_tournoi(cfg, resultat["classement"], matchs, resultat["joueurs_repeches"], avert)
    if bilan:
        resultat["bilan"] = bilan
    hof = palmares(cfg, resultat["classement"], matchs, statuts_equipes(matchs, cfg), avert)
    if hof:
        resultat["hof"] = hof
    sortie = {
        "version": (RACINE / "VERSION").read_text(encoding="utf-8").strip() if (RACINE / "VERSION").exists() else "",
        "tournoi": {k: cfg["tournoi"][k] for k in ("nom", "date_debut", "date_fin")},
        "mis_a_jour": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sources": etat,
        "bareme": cfg["points"],
        **resultat,
        "avertissements": list(dict.fromkeys(avert)),   # dédoublonnés, ordre conservé
    }
    f = chemin_projet(cfg, cfg["sortie"])
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(sortie, ensure_ascii=False, indent=1), encoding="utf-8")
    log.info("Écrit %s : %d participants, %d avertissements", f, len(resultat["classement"]), len(sortie["avertissements"]))
    for a in sortie["avertissements"]:
        log.warning(a)
    # Code de sortie 0 même en mode dégradé : le site reste publié avec les dernières données valides.
    return 0


if __name__ == "__main__":
    sys.exit(main())
