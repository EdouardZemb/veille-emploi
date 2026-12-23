"""Le contrôle des copies : aucun bloc recopié dans le code ni dans les tests.

    python scripts/copies.py              # src, tests et tests_navigateur
    python scripts/copies.py <dossier>…   # d'autres dossiers (les tests du contrôle)

jscpd, par npx, refuse toute copie d'au moins 10 lignes et 50 jetons. Il rend 1 aussi quand un
dossier manque ou qu'il n'a lu aucun fichier : un contrôle qui n'a pas tourné n'est jamais vert.

Une copie se retire, par une aide ou une fixture partagée. Une copie voulue s'encadre de
« # jscpd:ignore-start — <raison> » et « # jscpd:ignore-end ».
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
DOSSIERS = ("src", "tests", "tests_navigateur")

# La version est écrite ici seulement : la CI, le poste et les tests passent par ce script.
OUTIL = "jscpd@5.4.3"
REGLAGES = (
    "--min-lines", "10",
    "--min-tokens", "50",
    "--threshold", "0",
    "--exit-code", "1",
    "--fail-on-empty",
    "--format", "python,javascript,css,markup",
    "--reporters", "console",
    "--no-colors",
    "--no-tips",
)


def principal(arguments: list[str]) -> int:
    npx = shutil.which("npx")
    if npx is None:
        print("copies : npx est introuvable, le contrôle n'a pas tourné (installer Node)",
              file=sys.stderr)
        return 1
    # Aucun script d'installation d'un paquet npm ne tourne.
    environnement = {**os.environ, "npm_config_ignore_scripts": "true"}
    return subprocess.run([npx, "--yes", OUTIL, *REGLAGES, *(arguments or DOSSIERS)],
                          cwd=RACINE, env=environnement, check=False).returncode


if __name__ == "__main__":
    sys.exit(principal(sys.argv[1:]))
