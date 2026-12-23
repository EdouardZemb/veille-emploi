"""Le contrôle des copies : aucun bloc recopié dans le code ni dans les tests.

    python scripts/copies.py              # src, tests et tests_navigateur
    python scripts/copies.py <dossier>…   # d'autres dossiers (les tests du contrôle)

jscpd, par npx (Node), refuse toute copie d'au moins 10 lignes et 50 jetons. Le script rend 1 aussi
quand un dossier manque ou n'a aucun fichier à lire : un contrôle qui n'a pas tourné n'est jamais
vert.

Une copie se retire, par une aide ou une fixture partagée. Une copie voulue s'encadre de
« # jscpd:ignore-start — <raison> » et « # jscpd:ignore-end », dans la forme de commentaire du
langage. Une marque sans raison ou jamais refermée est refusée, car jscpd ne lirait plus rien
jusqu'au bout du fichier.

Ses limites : une ligne insérée au milieu d'une copie la coupe en deux, et un script écrit dans une
page HTML n'est pas comparé aux fichiers `.js`. Un `.jscpd.json`, ou une clé `jscpd` dans un
`package.json`, changerait les réglages : ne pas en ajouter.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
DOSSIERS = ("src", "tests", "tests_navigateur")

# La version est écrite ici seulement : la CI, le poste et les tests passent par ce script.
OUTIL = "jscpd@5.4.3"
REGLAGES = (
    # jscpd compare l'écart entre la première et la dernière ligne : à 10, une copie de 10 lignes
    # qui finit un fichier passerait. À 9, certaines copies de 9 lignes sont refusées aussi.
    "--min-lines", "9",
    "--min-tokens", "50",
    "--threshold", "0",
    "--exit-code", "1",
    "--fail-on-empty",
    "--format", "python,javascript,css,markup",
    "--reporters", "console",
    "--no-colors",
    "--no-tips",
)

LUS = (".py", ".js", ".css", ".html")
MARQUE = re.compile(r"jscpd:ignore-(start|end)([^\n]*)")


def defauts(dossier: Path) -> list[str]:
    """Ce qui rendrait jscpd aveugle sans qu'il le dise : rien à lire, un fichier
    hors d'UTF-8, une marque mal formée."""
    fichiers = [f for f in sorted(dossier.rglob("*")) if f.suffix in LUS and f.is_file()]
    if not any(f.stat().st_size for f in fichiers):
        return [f"{dossier} : aucun fichier à lire"]
    trouves = []
    for fichier in fichiers:
        ouverte = False
        try:
            texte = fichier.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            trouves.append(f"{fichier} : pas en UTF-8, jscpd le sauterait")
            continue
        for m in MARQUE.finditer(texte):
            debut = m[1] == "start"
            if debut == ouverte:
                trouves.append(f"{fichier} : marque « ignore-{m[1]} » sans sa paire")
            if debut and not re.match(r"\s+—\s+\w", m[2]):
                trouves.append(f"{fichier} : marque « ignore-start » sans raison (« — <raison> »)")
            ouverte = debut
        if ouverte:
            trouves.append(f"{fichier} : marque « ignore-start » jamais refermée")
    return trouves


def principal(arguments: list[str]) -> int:
    dossiers = arguments or list(DOSSIERS)
    trouves = [d for dossier in dossiers for d in defauts(RACINE / dossier)]
    if trouves:
        print("copies :", *trouves, sep="\n  ", file=sys.stderr)
        return 1
    npx = shutil.which("npx")
    if npx is None:
        print("copies : npx est introuvable, le contrôle n'a pas tourné (installer Node)",
              file=sys.stderr)
        return 1
    # Aucun script d'installation d'un paquet npm ne tourne.
    environnement = {**os.environ, "npm_config_ignore_scripts": "true"}
    return subprocess.run([npx, "--yes", OUTIL, *REGLAGES, *dossiers],
                          cwd=RACINE, env=environnement, check=False).returncode


if __name__ == "__main__":
    for flux in (sys.stdout, sys.stderr):
        flux.reconfigure(encoding="utf-8")
    sys.exit(principal(sys.argv[1:]))
