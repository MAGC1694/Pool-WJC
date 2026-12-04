"""Diagnostic ponctuel : ce que GitHub reçoit du site de l'IIHF (accès, nombre de joueurs lus)."""
import re, sys, requests
sys.path.insert(0, ".")
import pool_wjc as P

URLS = [
    "https://www.iihf.com/en/events/2026/wm20/skaters/scoringleaders",
    "https://www.iihf.com/en/events/2026/wm20ia/skaters/scoringleaders",
    "https://www.iihf.com/en/events/2027/wm20ia/skaters/scoringleaders",
    "https://www.iihf.com/en/events/2027/wm20/skaters/scoringleaders",
    "https://www.iihf.com/tournaments/2027/2027-iihf-wm20-ia",
    "https://www.iihf.com/tournaments/2027/2027-iihf-wm20-ia/games/1-ukr-aut",
]
for url in URLS:
    print("\n===", url)
    try:
        r = requests.get(url, timeout=30, headers={"User-Agent": P.UA_NAVIGATEUR, "Accept-Language": "en"})
        html = r.text
        print("HTTP", r.status_code, "| taille", len(html), "| <tr>:", html.count("<tr"), "| liens /player/:", len(set(re.findall(r"/player/\d+", html))))
        stats = P.extraire_tableau_stats(html)
        print("joueurs lus par le script :", len(stats))
        for s in stats[:3] + stats[-3:]:
            print("   ", s)
        for motif in ("__NEXT_DATA__", "api/", "json"):
            print(f"   contient « {motif} » :", motif in html)
    except Exception as e:
        print("ERREUR", e)
