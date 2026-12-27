"""Tests unitaires : python -m pytest -q"""
import json
import sys
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pool_wjc as P  # noqa: E402

RACINE_DEPOT = P.RACINE


# ── Normalisation et parsing ────────────────────────────────────────────────

def test_normaliser_accents_tirets_casse():
    assert P.normaliser("Juraj SLAFKOVSKÝ-Šimek") == "juraj slafkovsky simek"
    assert P.normaliser("Mathis Lévesque-Côté") == P.normaliser("mathis levesque cote")
    assert P.normaliser("Lasse Bjørnstad") == "lasse bjornstad"
    assert P.normaliser("Ryan O'Reilly") == "ryan o reilly"


def test_parser_joueur():
    assert P.parser_joueur("Connor Bedard (CAN)") == ("Connor Bedard", "CAN")
    assert P.parser_joueur("  Ivar  Stenberg ( swe ) ") == ("Ivar Stenberg", "SWE")
    assert P.parser_joueur("Lian Bichsel (SWI)") == ("Lian Bichsel", "SUI")   # code alternatif
    assert P.parser_joueur(float("nan")) is None


@pytest.mark.parametrize("texte,code", [
    ("Montréal Canadiens Canada U20", "CAN"), ("Czechia U20", "CZE"), ("Los Angeles Kings Czechia U20", "CZE"),
    ("USA U20", "USA"), ("Tchéquie", "CZE"), ("Canada (CAN)", "CAN"), ("ger", "GER"), ("Suisse", "SUI"),
])
def test_code_pays(texte, code):
    assert P.code_pays(texte) == code


# ── Tableau de statistiques (structure EliteProspects / IIHF) ──────────────

HTML_STATS = """
<table><thead><tr><th>#</th><th>Player</th><th>Team</th><th>GP</th><th>G</th><th>A</th><th>TP</th><th>PIM</th></tr></thead>
<tbody>
<tr><td>1.</td><td><a href="/player/1">Michael Hage</a> (C)</td><td>Montréal Canadiens Canada U20</td><td>7</td><td>2</td><td>13</td><td>15</td><td>0</td></tr>
<tr><td colspan="8">publicité</td></tr>
<tr><td>2.</td><td>Viggo Björck (C)</td><td>Sweden U20</td><td>7</td><td>3</td><td>6</td><td>9</td><td>2</td></tr>
<tr><td>3.</td><td>Vojtech CIHAR</td><td>CZE</td><td>7</td><td>4</td><td>8</td><td>12</td><td>2</td></tr>
</tbody></table>"""


def test_extraire_tableau_stats():
    stats = P.extraire_tableau_stats(HTML_STATS)
    assert [(s.nom, s.pays, s.buts, s.passes) for s in stats] == [
        ("Michael Hage", "CAN", 2, 13), ("Viggo Björck", "SWE", 3, 6), ("Vojtech CIHAR", "CZE", 4, 8)]


def test_correspondance():
    stats = P.extraire_tableau_stats(HTML_STATS)
    corr = P.Correspondance({P.cle_joueur(s.nom, s.pays): s for s in stats}, {"Mike Hage (CAN)": "Michael Hage (CAN)"})
    assert corr.trouver("Viggo Bjorck", "SWE")[0].buts == 3          # accent manquant
    assert corr.trouver("CIHAR Vojtech", "CZE")[1] == "ordre des mots"
    assert corr.trouver("Vojtěch Cihář", "CZE")[0] is not None
    assert corr.trouver("Mike Hage", "CAN")[0].passes == 13          # alias
    assert corr.trouver("Michael Hage", "USA")[0] is None             # mauvais pays : jamais de faux positif


# ── Wikitext Wikipédia ──────────────────────────────────────────────────────

WIKITEXT = """
==Preliminary round==
===Group A===
{{Ice hockey box
|date = {{Start date|2026|12|26}}
|team1 = {{ih-rt|SWE}}
|team2 = '''{{ih|FIN}}'''
|score = 2–3
|periods = (1–0, 0–1, 1–1, 0–1)
|reference = https://example.org
}}
{{Ice hockey box
|team1 = '''{{ih-rt|USA}}'''
|team2 = {{ih|GER}}
|score = 3–2
|periods = (1–0, 1–1, 0–1, 0–0)
|soshots1 = 2/3
|soshots2 = 0/3
}}
{{Ice hockey box
|team1 = {{ih-rt|SVK}}
|team2 = {{ih|SWE}}
|score = <!-- à venir -->
|periods =
}}
==Playoff round==
===Quarterfinals===
{{Ice hockey box|team1 = {{ih-rt|CAN}}|team2 = {{ih|LAT}}|score = 6–1|periods = (2–0, 2–1, 2–0)}}
{{Ice hockey box|team1 = A1|team2 = B4|score = |periods = }}
===Semifinals===
{{Ice hockey box|team1 = {{ih-rt|CAN}}|team2 = {{ih|USA}}|score = 4–3 (OT)|periods = }}
===Bronze medal game===
{{Ice hockey box|team1 = {{ih-rt|USA}}|team2 = {{ih|FIN}}|score = |periods = }}
===Final===
{{Ice hockey box|team1 = {{ih-rt|CAN}}|team2 = {{ih|SWE}}|score = 5–2|periods = (1–0, 2–1, 2–1)}}
"""


def test_parser_wikitext():
    m = P.parser_wikitext_matchs(WIKITEXT)
    resume = [(x.ronde, x.equipe1, x.equipe2, x.buts1, x.buts2, x.decision) for x in m]
    assert resume == [
        ("preliminaire", "SWE", "FIN", 2, 3, "OT"),
        ("preliminaire", "USA", "GER", 3, 2, "SO"),
        ("preliminaire", "SVK", "SWE", None, None, "REG"),
        ("quart", "CAN", "LAT", 6, 1, "REG"),          # « A1 vs B4 » ignoré
        ("demi", "CAN", "USA", 4, 3, "OT"),
        ("bronze", "USA", "FIN", None, None, "REG"),
        ("finale", "CAN", "SWE", 5, 2, "REG"),
    ]


# ── Fiches, statuts, calcul ────────────────────────────────────────────────

CFG_BASE = {"points": {"but": 1, "passe": 1, "W": 3, "OTW": 2, "OTL": 1, "L": 0},
            "tournoi": {"nb_matchs_preliminaires": 1, "date_debut": "2026-12-26", "date_fin": "2027-01-05",
                        "fuseau": "America/Edmonton", "nom": "test"},
            "statut_equipes_force": {}}


def test_fiches_bareme_iihf():
    matchs = [P.Match("preliminaire", "SWE", "FIN", 2, 3, "OT"), P.Match("preliminaire", "SWE", "USA", 4, 1, "REG")]
    f = P.fiches_equipes(matchs, CFG_BASE)
    assert (f["FIN"]["OTW"], f["FIN"]["points"]) == (1, 2)
    assert (f["SWE"]["OTL"], f["SWE"]["W"], f["SWE"]["points"]) == (1, 1, 4)
    assert f["USA"]["points"] == 0


def test_statuts():
    matchs = P.parser_wikitext_matchs(WIKITEXT)
    st = P.statuts_equipes(matchs, CFG_BASE)
    assert st["LAT"] == "elimine"       # perdant de quart
    assert st["USA"] == "actif"         # perdant de demi : joue encore le bronze
    assert st["CAN"] == "or" and st["SWE"] == "argent"


def _projet(tmp_path, lignes, remplacements=None, stats=None, resultats=None):
    (tmp_path / "config").mkdir()
    (tmp_path / "data" / "manuel").mkdir(parents=True)
    pd.DataFrame(lignes).to_excel(tmp_path / "data" / "sel.xlsx", index=False)
    (tmp_path / "config" / "remp.json").write_text(json.dumps({"remplacements": remplacements or []}))
    (tmp_path / "data" / "manuel" / "stats_joueurs.csv").write_text(
        "joueur,buts,passes,mj\n" + "\n".join(stats or []), encoding="utf-8")
    (tmp_path / "data" / "manuel" / "resultats.csv").write_text(
        "ronde,equipe1,equipe2,buts1,buts2,decision\n" + "\n".join(resultats or []), encoding="utf-8")
    cfg = {**CFG_BASE, "fichier_selections": "data/sel.xlsx", "feuille_selections": None,
           "colonnes_participant": ["Nom"], "fichier_remplacements": "config/remp.json",
           "dossier_manuel": "data/manuel", "dossier_cache": "data/cache", "dossier_historique": "data/hist",
           "sortie": "site/pool.json", "sources": {"min_joueurs_valides": 1}, "alias_joueurs": {}}
    (tmp_path / "config" / "c.json").write_text(json.dumps(cfg))
    return tmp_path / "config" / "c.json"


def test_bris_egalite_et_remplacement(tmp_path):
    lignes = [
        {"Nom": "Alice", "Ronde 1": "Ann Un (CAN)", "Ronde 2": "Bob Deux (SWE)", "Équipe": "Canada"},
        {"Nom": "Bruno", "Ronde 1": "Cal Trois (CAN)", "Ronde 2": "Bob Deux (SWE)", "Équipe": "Suède"},
        {"Nom": "Carl", "Ronde 1": "Ann Un (CAN)", "Ronde 2": "Bob Deux (SWE)", "Équipe": "CAN"},
    ]
    stats = ["Ann Un (CAN),3,0,2", "Cal Trois (CAN),1,2,2", "Bob Deux (SWE),0,0,2", "Dan Quatre (SWE),2,2,2"]
    resultats = ["preliminaire,CAN,SWE,3,2,REG"]
    remp = [{"participant": "Carl", "sortant": "Bob Deux (SWE)", "entrant": "Dan Quatre (SWE)", "date": "2026-12-29",
             "stats_sortant_gelees": {"buts": 0, "passes": 0}, "stats_entrant_au_depart": {"buts": 1, "passes": 0}}]
    cfg_path = _projet(tmp_path, lignes, remp, stats, resultats)
    assert P.main(["--config", str(cfg_path), "--hors-ligne"]) == 0
    d = json.loads((tmp_path / "site" / "pool.json").read_text())
    c = {x["participant"]: x for x in d["classement"]}
    # Carl : Ann 3 + Dan (4 − base 1 = 3) + CAN 3 = 9
    assert c["Carl"]["points"] == 9 and c["Carl"]["rang"] == 1
    assert c["Carl"]["choix"][1]["historique"][0]["joueur"] == "Bob Deux"
    # Alice : 3 + 0 + 3 = 6 ; Bruno : 3 + 0 + 0 = 3
    assert (c["Alice"]["points"], c["Bruno"]["points"]) == (6, 3)


def test_egalite_partagee_pendant_le_tournoi(tmp_path):
    lignes = [{"Nom": "A", "R1": "Ann Un (CAN)", "Éq": "LAT"}, {"Nom": "B", "R1": "Cal Trois (CAN)", "Éq": "LAT"}]
    cfg_path = _projet(tmp_path, lignes, stats=["Ann Un (CAN),3,0,1", "Cal Trois (CAN),1,2,1"])
    P.main(["--config", str(cfg_path), "--hors-ligne"])
    d = json.loads((tmp_path / "site" / "pool.json").read_text())
    assert [x["rang"] for x in d["classement"]] == [1, 1]          # pas de bris pendant le tournoi
    assert all(x["egalite"] and x["departage"] is None for x in d["classement"])


def test_egalite_brisee_par_l_equipe_apres_la_finale(tmp_path):
    lignes = [{"Nom": "A", "R1": "Ann Un (CAN)", "Éq": "SWE"}, {"Nom": "B", "R1": "Cal Trois (CAN)", "Éq": "CAN"},
              {"Nom": "C", "R1": "Cal Trois (CAN)", "Éq": "CAN"}]
    # A : 7 + SWE 0 = 7 ; B et C : 4 + CAN 3 = 7 ; CAN gagne la finale
    cfg_path = _projet(tmp_path, lignes, stats=["Ann Un (CAN),5,2,1", "Cal Trois (CAN),2,2,1"],
                       resultats=["finale,CAN,SWE,3,2,REG"])
    P.main(["--config", str(cfg_path), "--hors-ligne"])
    d = json.loads((tmp_path / "site" / "pool.json").read_text())
    c = {x["participant"]: x for x in d["classement"]}
    assert {n: c[n]["points"] for n in c} == {"A": 7, "B": 7, "C": 7}
    assert (c["B"]["rang"], c["C"]["rang"], c["A"]["rang"]) == (1, 1, 3)   # même équipe : position partagée
    assert c["A"]["departage"] == "classement final de l'équipe" and not c["A"]["egalite"]


def test_historique_instantanes(tmp_path):
    h = P.Historique({"dossier_historique": str(tmp_path), "_racine": tmp_path,
                      "tournoi": {"fuseau": "America/Edmonton"}})
    (tmp_path / "2026-12-27.json").write_text(json.dumps({"a|CAN": [1, 1]}))
    (tmp_path / "2026-12-29.json").write_text(json.dumps({"a|CAN": [3, 2]}))
    assert h.a_la_fin_du(date(2026, 12, 28)) == {"a|CAN": [1, 1]}
    assert h.a_la_fin_du(date(2026, 12, 30)) == {"a|CAN": [3, 2]}
    assert h.a_la_fin_du(date(2026, 12, 26)) is None


# ── Ajouts : feuille Google (CSV), délai des scores, demi-finales comme premier tour ──

def test_stats_depuis_csv_point_virgule_et_lignes_vides():
    texte = "Joueur;Buts;Passes;MJ\nNils Holm (DEN);2;1;3\nOskar Lie (DEN);;;\n"
    stats = P.stats_depuis_csv(texte)
    assert [(s.nom, s.pays, s.buts, s.passes) for s in stats] == [("Nils Holm", "DEN", 2, 1)]


def test_debut_wiki():
    assert P._debut_wiki({"date": "{{Start date|2026|12|06|df=y}}", "time": "12:30"}) == "2026-12-06T12:30"
    assert P._debut_wiki({"date": "December 26, 2026", "time": "7:30 pm"}) == "2026-12-26T19:30"
    assert P._debut_wiki({"date": "", "time": ""}) is None


def test_statuts_sans_quarts():
    cfg = {**CFG_BASE, "tournoi": {**CFG_BASE["tournoi"], "nb_matchs_preliminaires": 1, "nb_equipes_qualifiees": 4}}
    matchs = [P.Match("preliminaire", "DEN", "UKR", 3, 1),
              P.Match("demi", "DEN", "AUT", 2, 1), P.Match("demi", "HUN", "SLO", 1, 4),
              P.Match("classement", "KAZ", "UKR", 3, 2)]
    st = P.statuts_equipes(matchs, cfg)
    assert st["KAZ"] == "elimine" and st["UKR"] == "elimine"    # hors des demies
    assert st["AUT"] == "actif" and st["HUN"] == "actif"        # jouent encore le bronze


def test_statuts_releg_encore_a_jouer():
    """IDEE-026 : hors course aux médailles avec un match à venir → pas « elimine » avant son dernier match."""
    cfg = {**CFG_BASE, "tournoi": {**CFG_BASE["tournoi"], "nb_matchs_preliminaires": 1, "nb_equipes_qualifiees": 4}}
    demis = [P.Match("preliminaire", "DEN", "UKR", 3, 1),
             P.Match("demi", "DEN", "KAZ"), P.Match("demi", "HUN", "UKR")]
    serie = [P.Match("classement", "SLO", "AUT", 2, 1), P.Match("classement", "AUT", "SLO")]
    st = P.statuts_equipes(demis + serie, cfg)
    assert st["AUT"] == "hors_course" and st["SLO"] == "hors_course"
    assert st["DEN"] == "actif"
    serie[1] = P.Match("classement", "AUT", "SLO", 3, 2)
    st = P.statuts_equipes(demis + serie, cfg)
    assert st["AUT"] == "elimine" and st["SLO"] == "elimine"


def test_blesse(tmp_path):
    """IDEE-008 : un joueur listé dans « blesses » est marqué blessé, même écrit sans accent."""
    lignes = [{"Nom": "A", "R1": "Ann Ün (CAN)", "R2": "Cal Trois (CAN)", "Éq": "CAN"}]
    cfg_path = _projet(tmp_path, lignes, stats=["Ann Ün (CAN),1,0,1", "Cal Trois (CAN),0,1,1"])
    (tmp_path / "config" / "remp.json").write_text(json.dumps({"remplacements": [], "blesses": ["Ann Un (CAN)"]}))
    P.main(["--config", str(cfg_path), "--hors-ligne"])
    d = json.loads((tmp_path / "site" / "pool.json").read_text())
    assert [c["blesse"] for c in d["classement"][0]["choix"]] == [True, False]


def test_horaire_en_utc():
    """IDEE-007 : 12 h 30 à Budapest (UTC+1) = 11 h 30 UTC ; le score n'apparaît que pour un match joué."""
    cfg = {"tournoi": {"fuseau": "Europe/Budapest"}}
    h = P.horaire(cfg, [P.Match("preliminaire", "UKR", "AUT", debut="2026-12-06T12:30"),
                        P.Match("demi", "DEN", "KAZ", 3, 2, "OT", debut="2026-12-11T16:00")])
    assert h[0]["debut"] == "2026-12-06T11:30+00:00" and h[0]["joue"] is False and h[0]["decision"] is None
    assert h[1]["ronde_nom"] == "Demi-finale" and h[1]["decision"] == "OT" and h[1]["nom1"] == "Danemark"


def test_sommaire_match(tmp_path):
    """IDEE-012 : les buts de buts.csv sont rattachés au bon match, triés par temps, repêchés marqués."""
    (tmp_path / "manuel").mkdir()
    (tmp_path / "manuel" / "buts.csv").write_text(
        "ronde,equipe1,equipe2,temps,equipe,type,buteur,passe1,passe2\n"
        "preliminaire,AUT,UKR,51:39,UKR,EQ,Arsenii Vorotieliak (UKR),Mykola Kosarev (UKR),\n"
        "preliminaire,UKR,AUT,09:36,AUT,EQ,Paul Sintschnig (AUT),Leon Kolarik (AUT),\n", encoding="utf-8")
    cfg = {"tournoi": {"fuseau": "Europe/Budapest"}, "dossier_manuel": "manuel", "_racine": tmp_path}
    h = P.horaire(cfg, [P.Match("preliminaire", "UKR", "AUT", 2, 1, debut="2026-12-06T12:30"),
                        P.Match("preliminaire", "HUN", "DEN", 1, 4, debut="2026-12-06T16:00")],
                  repeches={"kolarik leon|AUT"})
    s = h[0]["sommaire"]
    assert [b["temps"] for b in s] == ["09:36", "51:39"]
    assert s[0]["passes"][0]["repeche"] is True and s[0]["buteur"]["repeche"] is False
    assert h[1]["sommaire"] is None   # feuille pas encore traitée → « Sommaire à venir »


def test_feuilles_manquantes(tmp_path):
    """IDEE-016 : un match terminé sans feuille traitée est « en attente »."""
    cfg = {"dossier_manuel": "manuel", "_racine": tmp_path}
    matchs = [P.Match("preliminaire", "UKR", "AUT", 2, 1, debut="2026-12-06T12:00"),
              P.Match("preliminaire", "HUN", "DEN", 1, 4, debut="2026-12-06T15:30"),
              P.Match("preliminaire", "KAZ", "SLO", debut="2026-12-07T12:00"),           # pas encore joué
              P.Match("relegation", "DEN", "HUN", 3, 2, debut="2026-12-11T12:00")]       # même paire, 2e match
    assert P.feuilles_manquantes(cfg, matchs) == ["UKR-AUT", "HUN-DEN", "DEN-HUN"]      # aucun fichier
    (tmp_path / "manuel").mkdir()
    (tmp_path / "manuel" / "feuilles_traitees.csv").write_text(
        "match,date,score,fichier,traite_le\n"
        "Match 1 UKR-AUT,2026-12-06,2-1 (REG),a.pdf,2026-12-06\n"
        "Match 2 DEN-HUN,2026-12-06,1-4 (REG),b.pdf,2026-12-06\n", encoding="utf-8")
    assert P.feuilles_manquantes(cfg, matchs) == ["DEN-HUN"]                            # ordre inversé accepté
    assert P.feuilles_manquantes(cfg, matchs[:3]) == []


def test_point_du_jour_format():
    """IDEE-029 : chaque point du jour publié a une date, un titre et des sections lisibles par app.js."""
    import json, re
    from pathlib import Path
    racine = Path(__file__).resolve().parent.parent
    for f in [racine / "site/data/point_du_jour.json", racine / "data/test/rapports/point_du_jour.json"]:
        if not f.exists():
            continue
        jours = json.loads(f.read_text(encoding="utf-8"))["jours"]
        dates = [j["date"] for j in jours]
        assert len(dates) == len(set(dates)), f"{f.name} : date en double"
        for j in jours:
            assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", j["date"]) and j["titre"]
            for s in j.get("sections", []):
                assert s["titre"] and isinstance(s["texte"], list)
            for sc in j.get("scores", []):
                assert len(sc) == 4


# ── IDEE-006 : Hall of Fame ─────────────────────────────────────────────────

def test_hof_editions_passees():
    cfg = P.charger_config(P.RACINE / "config" / "config.json")
    hof = P.palmares(cfg, [], [], {}, [])
    par_annee = {e["annee"]: e for e in hof["editions"]}
    assert set(par_annee) == {2024, 2025, 2026}
    podium = lambda a: [(l["nom"], l["medaille"]) for l in par_annee[a]["classement"] if l["medaille"]]
    assert podium(2026) == [("William Roy", "or"), ("Louis B.", "argent"), ("Alex Gagnon", "bronze")]
    assert podium(2024)[0] == ("Anthony Jennis", "or")           # surnom « Anthony Jenis » régularisé
    trash25 = {l["nom"] for l in par_annee[2025]["classement"] if l["trash_bowl"]}
    assert trash25 == {"Cazounet", "Charles-Oli D."}         # Trash Bowl 2025 partagé (49 pts)
    cazes = next(t for t in hof["medailles"] if t["nom"] == "Cazounet")
    assert (cazes["participations"], cazes["bronze"], cazes["trash_bowl"]) == (3, 1, 1)
    assert cazes["recompenses"] == [{"annee": 2024, "type": "bronze"}, {"annee": 2025, "type": "trash"}]
    assert [t["nom"] for t in hof["medailles"][:1]] == ["Anthony Jennis"]


def test_hof_bris_egalite_equipe_puis_partage():
    lignes = [{"nom": "A", "points": 50, "rang_equipe": 5}, {"nom": "B", "points": 50, "rang_equipe": 1},
              {"nom": "C", "points": 40, "rang_equipe": 2}, {"nom": "D", "points": 40, "rang_equipe": 2},
              {"nom": "E", "points": 10}, {"nom": "F", "points": 10}]
    cl = {l["nom"]: l for l in P.classer_edition(lignes, {})}
    assert cl["B"]["medaille"] == "or" and cl["A"]["medaille"] == "argent"   # meilleure équipe devant
    assert cl["C"]["medaille"] == cl["D"]["medaille"] == "bronze"           # même rang d'équipe : partagé
    assert cl["E"]["trash_bowl"] and cl["F"]["trash_bowl"]


def test_hof_edition_en_cours_ajoutee_apres_la_finale(tmp_path):
    f = tmp_path / "hof.json"
    f.write_text(json.dumps({"noms": {"Marc": "Marc-Antoine"}, "editions": []}), encoding="utf-8")
    cfg = {"fichier_hof": str(f), "tournoi": {"date_fin": "2027-01-05", "lieu": "Edmonton"}}
    classement = [{"participant": "Marc", "points": 90, "equipe": {"code": "SWE"}},
                  {"participant": "Julie", "points": 90, "equipe": {"code": "CAN"}},
                  {"participant": "Léo", "points": 70, "equipe": {"code": "USA"}}]
    sans_finale = [P.Match("demi", "CAN", "USA", 3, 2)]
    assert P.palmares(cfg, classement, sans_finale, {}, [])["editions"] == []
    matchs = sans_finale + [P.Match("finale", "CAN", "SWE", 4, 1), P.Match("bronze", "USA", "FIN", 2, 1)]
    statuts = {"CAN": "or", "SWE": "argent", "USA": "bronze", "FIN": "elimine"}
    hof = P.palmares(cfg, classement, matchs, statuts, [])
    ed = hof["editions"][0]
    assert ed["annee"] == 2027
    assert [(l["nom"], l["medaille"]) for l in ed["classement"]] == [("Julie", "or"), ("Marc-Antoine", "argent"), ("Léo", "bronze")]
    assert json.loads(f.read_text(encoding="utf-8"))["editions"][0]["auto"] is True   # enregistrée pour la suite


def test_hof_page_de_test_sans_ajout(tmp_path):
    f = tmp_path / "hof.json"
    f.write_text(json.dumps({"noms": {}, "editions": []}), encoding="utf-8")
    cfg = {"fichier_hof": str(f), "hof_ajout_auto": False, "tournoi": {"date_fin": "2026-12-12"}}
    matchs = [P.Match("finale", "KAZ", "SLO", 3, 2)]
    hof = P.palmares(cfg, [{"participant": "Test", "points": 5, "equipe": {"code": "KAZ"}}], matchs, {"KAZ": "or"}, [])
    assert hof["editions"] == [] and json.loads(f.read_text(encoding="utf-8"))["editions"] == []


# ── IDEE-024 : veille des résultats ──

def _cfg_veille(tmp_path, horaire):
    from datetime import datetime as _dt  # noqa: F401
    sortie = tmp_path / "pool.json"
    sortie.write_text(json.dumps({"horaire": horaire}), encoding="utf-8")
    return {"_racine": tmp_path, "sortie": str(sortie),
            "sources": {"delai_resultat_heures": 2.75, "veille_minutes": 10, "veille_heures": 4,
                        "matchs_wikipedia_page": "Page test"}}


def _m(debut, joue=False, e1="DEN", e2="UKR"):
    return {"ronde": "demi", "equipe1": e1, "equipe2": e2, "debut": debut, "joue": joue}


def test_matchs_a_veiller_fenetre(tmp_path):
    from datetime import datetime, timezone
    cfg = _cfg_veille(tmp_path, [_m("2026-12-11T15:00+00:00"), _m("2026-12-11T12:00+00:00", joue=True, e1="KAZ", e2="HUN"),
                                 _m(None, e1="AUT", e2="SLO")])
    t = lambda h, mi=0: datetime(2026, 12, 11, h, mi, tzinfo=timezone.utc)
    assert P.matchs_a_veiller(cfg, t(17, 44)) == []            # avant la fin prévue (15:00 + 2 h 45)
    assert [m["equipe1"] for m in P.matchs_a_veiller(cfg, t(17, 45))] == ["DEN"]
    assert [m["equipe1"] for m in P.matchs_a_veiller(cfg, t(21, 44))] == ["DEN"]
    assert P.matchs_a_veiller(cfg, t(21, 45)) == []            # 4 h après la fin prévue : on abandonne


class _Horloge:
    def __init__(self, depart):
        self.t = depart

    def __call__(self):
        return self.t

    def dormir(self, secondes):
        from datetime import timedelta
        self.t += timedelta(seconds=secondes)


def test_veiller_relance_des_que_le_score_arrive(tmp_path, monkeypatch):
    from datetime import datetime, timezone
    cfg = _cfg_veille(tmp_path, [_m("2026-12-11T15:00+00:00")])
    h = _Horloge(datetime(2026, 12, 11, 18, 0, tzinfo=timezone.utc))
    appels = []

    def wiki(session, c):
        appels.append(h())
        score = (4, 2) if len(appels) >= 3 else (None, None)
        return [P.Match("demi", "UKR", "DEN", *score)]
    monkeypatch.setattr(P, "recuperer_matchs_wikipedia", wiki)
    assert P.veiller([cfg], session=object(), dormir=h.dormir, horloge=h) == ["DEN-UKR 4-2"]
    assert [a.strftime("%H:%M") for a in appels] == ["18:10", "18:20", "18:30"]   # aux 10 minutes


def test_veiller_abandonne_apres_4_heures_et_survit_a_une_panne(tmp_path, monkeypatch):
    from datetime import datetime, timezone
    cfg = _cfg_veille(tmp_path, [_m("2026-12-11T15:00+00:00")])
    h = _Horloge(datetime(2026, 12, 11, 21, 0, tzinfo=timezone.utc))   # fin de la veille à 21:45
    appels = []

    def wiki(session, c):
        appels.append(h())
        if len(appels) == 1:
            raise P.SourceIndisponible("panne")
        return [P.Match("demi", "DEN", "UKR")]
    monkeypatch.setattr(P, "recuperer_matchs_wikipedia", wiki)
    assert P.veiller([cfg], session=object(), dormir=h.dormir, horloge=h) == []
    assert [a.strftime("%H:%M") for a in appels] == ["21:10", "21:20", "21:30", "21:40", "21:45"]


def test_veiller_rien_a_faire_sans_attendre(tmp_path, monkeypatch):
    from datetime import datetime, timezone
    cfg = _cfg_veille(tmp_path, [_m("2026-12-11T15:00+00:00", joue=True)])
    monkeypatch.setattr(P, "recuperer_matchs_wikipedia", lambda s, c: pytest.fail("aucun appel attendu"))
    dodo = []
    assert P.veiller([cfg], session=object(), dormir=dodo.append,
                     horloge=lambda: datetime(2026, 12, 11, 18, 0, tzinfo=timezone.utc)) == []
    assert dodo == []


# ── IDEE-036 : séries entre les mêmes équipes (ex. série de classement de la Division I) ──

def _serie_budapest():
    return [P.Match("classement", "SLO", "AUT", 3, 4, debut="2026-12-11T12:30"),
            P.Match("classement", "AUT", "SLO", 6, 0, debut="2026-12-12T12:30")]


def test_series_aucun_match_ecrase(tmp_path):
    """Les deux matchs de la série SLO–AUT restent à l'horaire et comptent tous les deux."""
    (tmp_path / "cache").mkdir()
    (tmp_path / "cache" / "matchs.json").write_text(json.dumps({"source": "Wikipedia", "recupere_le": "x",
        "elements": [m.__dict__ for m in reversed(_serie_budapest())]}), encoding="utf-8")
    cfg = {**CFG_BASE, "tournoi": {**CFG_BASE["tournoi"], "fuseau": "Europe/Budapest", "equipes": ["AUT", "SLO"]},
           "sources": {"delai_resultat_heures": 0}, "dossier_cache": "cache", "dossier_manuel": "manuel",
           "_racine": tmp_path}
    matchs = P.obtenir_matchs(cfg, None, True, {}, [])
    assert sorted((m.debut, m.numero, m.buts1, m.buts2) for m in matchs) == [
        ("2026-12-11T12:30", 1, 3, 4), ("2026-12-12T12:30", 2, 6, 0)]
    assert P.fiches_equipes(matchs, cfg)["AUT"]["W"] == 2


def test_series_correction_manuelle_par_date():
    matchs = P.numeroter_series(_serie_budapest())
    m = P.placer_dans_serie(P.resultats_depuis_csv(
        "ronde,equipe1,equipe2,buts1,buts2,decision,date\nclassement,AUT,SLO,5,0,REG,2026-12-12\n")[0], matchs)
    assert (m.numero, m.debut) == (2, "2026-12-12T12:30")
    sans_date = P.placer_dans_serie(P.Match("classement", "AUT", "SLO", 4, 3), matchs)
    assert (sans_date.numero, sans_date.debut) == (1, "2026-12-11T12:30")   # comme avant : 1er match


def test_series_sommaires_par_date(tmp_path):
    (tmp_path / "manuel").mkdir()
    (tmp_path / "manuel" / "buts.csv").write_text(
        "ronde,equipe1,equipe2,temps,equipe,type,buteur,passe1,passe2,date\n"
        "classement,SLO,AUT,05:00,SLO,EQ,Svit Habjanič (SLO),,,\n"
        "classement,AUT,SLO,09:35,AUT,EQ,David Niederleitner (AUT),,,2026-12-12\n", encoding="utf-8")
    cfg = {"tournoi": {"fuseau": "Europe/Budapest"}, "dossier_manuel": "manuel", "_racine": tmp_path}
    h = P.horaire(cfg, P.numeroter_series(_serie_budapest()))
    assert [(x["numero"], [b["buteur"]["nom"] for b in x["sommaire"]]) for x in h] == [
        (1, ["Svit Habjanič"]), (2, ["David Niederleitner"])]
    assert P._cle_horaire(h[1]) == P.numeroter_series(_serie_budapest())[1].cle()


def test_bilan_tournoi_budapest_concorde_avec_le_classement():
    """IDEE-038 : sur les données finales de Budapest, la somme des points par journée (matchs + buts.csv)
    redonne exactement le total de chaque participant, et le dernier jour reprend le rang final."""
    import subprocess, tempfile, shutil
    with tempfile.TemporaryDirectory() as tmp:
        copie = Path(tmp) / "depot"
        shutil.copytree(RACINE_DEPOT, copie, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        subprocess.run([sys.executable, "pool_wjc.py", "--config", "config/config.test-budapest.json", "--hors-ligne"],
                       cwd=copie, check=True, capture_output=True)
        d = json.loads((copie / "data/test/sortie/pool.json").read_text(encoding="utf-8"))
    b = d["bilan"]
    assert not b["incomplet"]
    for c in d["classement"]:
        assert sum(j["points"][c["participant"]] for j in b["jours"]) == c["points"]
        assert b["jours"][-1]["rang"][c["participant"]] == c["rang"]
    assert {m["participant"] for m in b["meilleures_journees"]} == {"Testeur Alpha"}
    assert b["rondes"][2]["pire"][0]["joueur"] == "Kamill Drexler"


def test_tournament_report_format():
    """IDEE-038 : le Tournament report de la page de test a les champs attendus par l'interface."""
    f = RACINE_DEPOT / "data/test/rapports/tournament_report.json"
    t = json.loads(f.read_text(encoding="utf-8"))
    assert t["titre"] and t["date"]
    assert sum(1 for s in t["sections"] if s.get("chiffres")) == 1
    for s in t["sections"]:
        if not s.get("chiffres"):
            assert s["titre"] and s["texte"]
            for p in s["texte"]:
                assert "<" not in p and "](" not in p   # **gras** seulement


def test_controle_stats(tmp_path):
    """IDEE-041 : buts du sommaire = score ; stats_joueurs.csv = sommaire ; feuille traitée sans buts signalée."""
    m = tmp_path / "manuel"
    m.mkdir()
    (m / "buts.csv").write_text(
        "ronde,equipe1,equipe2,temps,equipe,type,buteur,passe1,passe2\n"
        "preliminaire,UKR,AUT,09:36,AUT,EQ,Paul Sintschnig (AUT),Leon Kolarik (AUT),\n"
        "preliminaire,UKR,AUT,33:31,UKR,PP1,Arsenii Voroteliak (UKR),,\n", encoding="utf-8")
    (m / "stats_joueurs.csv").write_text(
        "joueur,buts,passes,mj\nPaul Sintschnig (AUT),1,0,1\nLeon Kolarik (AUT),0,2,1\n"
        "Arsenii Voroteliak (UKR),1,0,1\n", encoding="utf-8")
    (m / "feuilles_traitees.csv").write_text(
        "match,date,score,fichier,traite_le\nMatch 1 UKR-AUT,x,x,x,x\nMatch 2 HUN-DEN,x,x,x,x\n", encoding="utf-8")
    cfg = {"dossier_manuel": "manuel", "_racine": tmp_path}
    matchs = [P.Match("preliminaire", "UKR", "AUT", 2, 1, debut="2026-12-06T12:30"),
              P.Match("preliminaire", "HUN", "DEN", 1, 4, debut="2026-12-06T16:00"),
              P.Match("preliminaire", "SLO", "KAZ", 5, 7, debut="2026-12-06T19:30")]   # feuille pas traitée : rien
    av = P.controler_stats(cfg, matchs)
    assert len(av) == 3, av
    assert "UKR-AUT (2026-12-06) — score 2-1, mais buts.csv en compte 1-1" in av[0]
    assert "HUN-DEN" in av[1] and "aucun but" in av[1]
    assert "Leon Kolarik (AUT) — stats_joueurs.csv 0 B 2 A, sommaire des buts 0 B 1 A" in av[2]


def test_avant_premier_match_sans_selections(tmp_path):
    """IDEE-019 : sans Excel (avant la mise en jeu), aucun participant et aucune erreur."""
    cfg = {"_racine": tmp_path, "fichier_selections": "absent.xlsx"}
    assert P.lire_selections(cfg, []) == []


def test_selections_publiees_sans_courriels():
    """IDEE-019 : l'Excel publié dans le dépôt (public) ne contient aucune adresse courriel."""
    import pandas as pd
    f = RACINE_DEPOT / "data" / "selections.xlsx"
    if not f.exists():
        return
    df = pd.read_excel(f, dtype=str)
    assert not df.apply(lambda col: col.str.contains("@", regex=False, na=False)).any().any()
    assert not any("messagerie" in c.lower() or "courriel" in c.lower() for c in df.columns)


def test_controle_stats_tirs_de_barrage(tmp_path):
    """Répétition du 22 déc. : en tirs de barrage, le but gagnant compte au score mais pas au sommaire des buts."""
    m = tmp_path / "manuel"
    m.mkdir()
    (m / "buts.csv").write_text(
        "ronde,equipe1,equipe2,temps,equipe,type,buteur,passe1,passe2\n"
        "preliminaire,SUI,NOR,10:00,SUI,EQ,Lars Steiner (SUI),,\n"
        "preliminaire,SUI,NOR,20:00,NOR,EQ,Niklas Aaram-Olsen (NOR),,\n", encoding="utf-8")
    (m / "stats_joueurs.csv").write_text(
        "joueur,buts,passes,mj\nLars Steiner (SUI),1,0,1\nNiklas Aaram-Olsen (NOR),1,0,1\n", encoding="utf-8")
    (m / "feuilles_traitees.csv").write_text("match,date,score,fichier,traite_le\nMatch 7 SUI-NOR,x,x,x,x\n", encoding="utf-8")
    cfg = {"dossier_manuel": "manuel", "_racine": tmp_path}
    so = P.Match("preliminaire", "SUI", "NOR", 2, 1, debut="2026-12-27T16:00", decision="SO")
    assert P.controler_stats(cfg, [so]) == []
    reg = P.Match("preliminaire", "SUI", "NOR", 2, 1, debut="2026-12-27T16:00", decision="REG")
    assert len(P.controler_stats(cfg, [reg])) == 1


# ── IDEE-049 : autres choix de la ronde ─────────────────────────────────────

def test_comparer_rondes(tmp_path):
    (tmp_path / "options.txt").write_text(
        "# Aide\n# Ronde 1 — MVP\nAnna Un (CAN)\nBéa Deux (CAN)\n# Ronde 2 — Suomi\nJan Matouš Trois (FIN)\nEmil Karlsson (FIN)\n",
        encoding="utf-8")
    cfg = {"_racine": tmp_path, "fichier_options": "options.txt", "points": {"but": 1, "passe": 1},
           "_titres_rondes": ["Ronde 2 - Suomi", "Ronde 1 - MVP"]}   # colonnes dans un autre ordre que le Forms
    index = {P.cle_joueur(s.nom, s.pays): s for s in (
        P.StatJoueur("Matouš Jan Trois", "FIN", 1, 2, 1), P.StatJoueur("Emil Karlssen", "FIN", 1, 4, 0),
        P.StatJoueur("Béa Deux", "CAN", 1, 0, 1))}
    def choix(r, nom, pays):
        return {"ronde": r, "joueur": nom, "pays": pays, "historique": []}
    resultat = {
        "classement": [{"participant": "X", "choix": [choix(1, "Matouš Jan Trois", "FIN"), choix(2, "Zoé Autre", "USA")]}],
        "joueurs_repeches": [{"joueur": "Matouš Jan Trois", "pays": "FIN", "points": 3},
                             {"joueur": "Zoé Autre", "pays": "USA", "points": 5}]}
    avert = []
    suomi, mvp = P.comparer_rondes(cfg, resultat, index, avert)
    assert (suomi["ronde"], suomi["titre"]) == (1, "Suomi")
    assert [(j["joueur"], j["points"], j["choisi_par"], j["autre"]) for j in suomi["joueurs"]] == [
        ("Matouš Jan Trois", 3, ["X"], False), ("Emil Karlsson", 0, [], False)]   # pas les points de Karlssen
    assert len(avert) == 1
    assert [(j["joueur"], j["points"], j["autre"]) for j in mvp["joueurs"]] == [
        ("Zoé Autre", 5, True), ("Béa Deux", 1, False), ("Anna Un", 0, False)]
    cfg["fichier_options"] = "absent.txt"
    assert P.comparer_rondes(cfg, resultat, index, avert) == []


def test_options_2027_concordent_avec_les_choix(tmp_path):
    """Hors wildcards et réponses « Autre », chaque joueur choisi est offert dans sa ronde."""
    cfg = P.charger_config(RACINE_DEPOT / "config" / "config.json")
    participants = P.lire_selections(cfg, [])
    offertes = P.lire_options_rondes(cfg)
    assert len(offertes) == 14
    for i, titre in enumerate(cfg["_titres_rondes"]):
        n = int(titre.split()[1])
        if n <= 12:   # « Autre » seulement dans les rondes 13 et 14
            offerts = {P._cle_nom(*o) for o in offertes[n]["options"]}
            assert {P._cle_nom(*p.choix[i]) for p in participants} <= offerts, titre
