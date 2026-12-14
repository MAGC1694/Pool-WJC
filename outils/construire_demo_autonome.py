#!/usr/bin/env python3
"""Assemble site/ en UN seul fichier HTML (CSS, JS et données intégrés) pour un aperçu hors ligne.
Usage : python outils/construire_demo_autonome.py [sortie.html]"""
import json, sys
from pathlib import Path
site = Path(__file__).resolve().parent.parent / "site"
html = (site / "index.html").read_text(encoding="utf-8")
css = (site / "style.css").read_text(encoding="utf-8")
js = (site / "app.js").read_text(encoding="utf-8")
data = (site / "data" / "pool.json").read_text(encoding="utf-8")
import re, base64
# IDEE-029 : point du jour intégré s'il existe (sinon la boîte reste cachée)
_pdj = site / "data" / "point_du_jour.json"
point = _pdj.read_text(encoding="utf-8") if _pdj.exists() else "null"
# IDEE-038 : Tournament report intégré s'il existe
_tr = site / "data" / "tournament_report.json"
tr = _tr.read_text(encoding="utf-8") if _tr.exists() else "null"
# IDEE-017 : drapeaux intégrés en data URI (l'aperçu est un seul fichier).
drapeaux = {f.stem: "data:image/svg+xml;base64," + base64.b64encode(f.read_bytes()).decode()
            for f in sorted((site / "img" / "drapeaux").glob("*.svg"))}
# IDEE-006 : logos des éditions du HOF (insérés par app.js) intégrés en data URI
images = {f"img/hof/{f.name}": "data:image/png;base64," + base64.b64encode(f.read_bytes()).decode()
          for f in sorted((site / "img" / "hof").glob("*.png"))}
html = re.sub(r'<link rel="stylesheet" href="style.css[^"]*">', lambda m: f"<style>\n{css}\n</style>", html)
html = re.sub(r'<script src="app.js[^"]*"></script>', lambda m: 
                    f"<script>window.POOL_DATA = {json.dumps(json.loads(data), ensure_ascii=False)};\nwindow.POOL_CHANGELOG = {(site / 'data' / 'changelog.json').read_text(encoding='utf-8')};\nwindow.POOL_DRAPEAUX = {json.dumps(drapeaux)};\nwindow.POOL_POINT = {point};\nwindow.POOL_TR = {tr};\nwindow.POOL_IMAGES = {json.dumps(images)};</script>\n<script>\n{js}\n</script>", html)
import base64
# Images de la page, sous-dossiers compris (ex. img/app/icone-192.png de la carte « Installer l'application »)
for img in sorted((site / "img").rglob("*.png")) if (site / "img").exists() else []:
    rel = img.relative_to(site).as_posix()
    b64 = base64.b64encode(img.read_bytes()).decode()
    html = html.replace(f'src="{rel}"', f'src="data:image/png;base64,{b64}"')
    html = html.replace(f'href="{rel}"', f'href="data:image/png;base64,{b64}"')
sortie = Path(sys.argv[1] if len(sys.argv) > 1 else "apercu_pool.html")
sortie.write_text(html, encoding="utf-8")
print("Écrit", sortie)
