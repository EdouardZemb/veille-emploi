"""Le contrôle des copies (`scripts/copies.py`), sur ses cas limites.

Il passe par npx, qui télécharge jscpd au premier appel. Sans Node, ces tests se sautent, ce que
`SUITE_COMPLETE=1` interdit (CI).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.sauts import sauter

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "copies.py"

pytestmark = pytest.mark.skipif(sauter(lambda: shutil.which("npx") is not None),
                                reason="npx absent")


def _controler(dossier: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(SCRIPT), str(dossier)], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=120)


def _deux_fichiers(dossier: Path, lignes: int, avant: str = "", apres: str = "") -> None:
    """Deux fichiers qui partagent un bloc de `lignes` lignes, et rien d'autre."""
    bloc = "".join(f"valeur_{i} = calcul(entree, {i}, 'texte {i}') + autre[{i}]\n"
                   for i in range(lignes))
    (dossier / "un.py").write_text(f"import un\n{avant}{bloc}{apres}un.finir()\n",
                                   encoding="utf-8")
    (dossier / "deux.py").write_text(f"class Deux: pass\n{avant}{bloc}{apres}print([2])\n",
                                     encoding="utf-8")


def test_une_copie_de_dix_lignes_est_refusee(tmp_path):
    _deux_fichiers(tmp_path, 10)
    r = _controler(tmp_path)
    assert r.returncode == 1, r.stdout + r.stderr
    assert "Found 1 clones" in r.stdout
    assert "un.py" in r.stdout and "deux.py" in r.stdout


def test_un_bloc_commun_de_neuf_lignes_passe(tmp_path):
    _deux_fichiers(tmp_path, 9)
    r = _controler(tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Found 0 clones" in r.stdout


def test_une_copie_voulue_se_marque(tmp_path):
    _deux_fichiers(tmp_path, 10, avant="# jscpd:ignore-start — voulue\n",
                   apres="# jscpd:ignore-end\n" + "".join(f"import module_{i}\n" for i in range(3)))
    # Un troisième fichier, assez long pour être lu : sans lui, plus rien ne reste à lire.
    (tmp_path / "trois.py").write_text(
        "".join(f"autre_{i} = [{i}, {i} * {i}, 'mot {i}']\n" for i in range(12)), encoding="utf-8")
    r = _controler(tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr


def test_un_controle_qui_n_a_rien_lu_echoue(tmp_path):
    r = _controler(tmp_path)
    assert r.returncode == 1, r.stdout + r.stderr
    assert "analyzed no files" in r.stdout + r.stderr


def test_sans_npx_le_controle_echoue(tmp_path):
    r = subprocess.run([sys.executable, str(SCRIPT), str(tmp_path)], capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=120,
                       env={**os.environ, "PATH": str(tmp_path), "PYTHONIOENCODING": "utf-8"})
    assert r.returncode == 1, r.stdout + r.stderr
    assert "npx est introuvable" in r.stderr
