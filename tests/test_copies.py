"""Le contrôle des copies (`scripts/copies.py`), sur ses cas limites.

Il passe par npx, qui télécharge jscpd au premier appel. Sans Node, les tests qui
l'appellent se sautent, ce que `SUITE_COMPLETE=1` interdit (CI).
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

avec_npx = pytest.mark.skipif(sauter(lambda: shutil.which("npx") is not None),
                              reason="npx absent")


def _controler(*dossiers: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, dossiers)], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=300)


def _deux_fichiers(dossier: Path, lignes: int, avant: str = "", apres: str = "",
                   fin: bool = True) -> None:
    """Deux fichiers qui partagent un bloc de `lignes` lignes, et rien d'autre."""
    bloc = "".join(f"valeur_{i} = calcul(entree, {i}, 'texte {i}') + autre[{i}]\n"
                   for i in range(lignes))
    (dossier / "un.py").write_text(f"import un\n{avant}{bloc}{apres}" + "un.finir()\n" * fin,
                                   encoding="utf-8")
    (dossier / "deux.py").write_text(f"class Deux: pass\n{avant}{bloc}{apres}" + "print([2])\n" * fin,
                                     encoding="utf-8")


@avec_npx
def test_une_copie_de_dix_lignes_est_refusee(tmp_path):
    _deux_fichiers(tmp_path, 10)
    r = _controler(tmp_path)
    assert r.returncode == 1, r.stdout + r.stderr
    assert "Found 1 clones" in r.stdout
    assert "un.py" in r.stdout and "deux.py" in r.stdout


@avec_npx
@pytest.mark.parametrize("suffixe, ligne", [
    (".js", "const valeur_{i} = calcul(entree, {i}, 'texte {i}');\n"),
    (".css", ".classe-{i} {{ color: red; margin: {i}px; }}\n"),
    (".html", '<p class="classe-{i}" id="p{i}">texte {i}</p>\n'),
])
def test_une_copie_est_refusee_hors_de_python(tmp_path, suffixe, ligne):
    bloc = "".join(ligne.format(i=i) for i in range(12))
    for nom in ("un", "deux"):
        (tmp_path / f"{nom}{suffixe}").write_text(bloc, encoding="utf-8")
    r = _controler(tmp_path)
    assert r.returncode == 1, r.stdout + r.stderr
    assert "Found 1 clones" in r.stdout


@avec_npx
def test_une_copie_en_fin_de_fichier_est_refusee(tmp_path):
    """Dix lignes qui finissent les deux fichiers : réglé à 10, jscpd les laisserait passer."""
    _deux_fichiers(tmp_path, 10, fin=False)
    r = _controler(tmp_path)
    assert r.returncode == 1, r.stdout + r.stderr
    assert "Found 1 clones" in r.stdout


@avec_npx
def test_un_bloc_commun_de_huit_lignes_passe(tmp_path):
    _deux_fichiers(tmp_path, 8)
    r = _controler(tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Found 0 clones" in r.stdout


@avec_npx
def test_une_copie_voulue_se_marque(tmp_path):
    _deux_fichiers(tmp_path, 10, avant="# jscpd:ignore-start — voulue\n",
                   apres="# jscpd:ignore-end\n" + "".join(f"import module_{i}\n" for i in range(3)))
    # Un troisième fichier, assez long pour être lu : sans lui, plus rien ne reste à lire.
    (tmp_path / "trois.py").write_text(
        "".join(f"autre_{i} = [{i}, {i} * {i}, 'mot {i}']\n" for i in range(12)), encoding="utf-8")
    r = _controler(tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr


def test_un_dossier_sans_rien_a_lire_echoue(tmp_path):
    """Un dossier vide échoue, même à côté d'un dossier qui a du code."""
    (tmp_path / "plein").mkdir()
    (tmp_path / "vide").mkdir()
    _deux_fichiers(tmp_path / "plein", 3)
    r = _controler(tmp_path / "plein", tmp_path / "vide")
    assert r.returncode == 1, r.stdout + r.stderr
    assert "aucun fichier à lire" in r.stderr


def test_un_fichier_hors_d_utf_8_est_refuse(tmp_path):
    (tmp_path / "un.py").write_bytes("texte = 'é'\n".encode("latin-1"))
    r = _controler(tmp_path)
    assert r.returncode == 1, r.stdout + r.stderr
    assert "pas en UTF-8" in r.stderr


@pytest.mark.parametrize("marques, dit", [
    (["start — voulue"], "jamais refermée"),
    (["start — voulue", "start — voulue", "end"], "sans sa paire"),
    (["end"], "sans sa paire"),
    (["start", "end"], "sans raison"),
])
def test_une_marque_mal_formee_est_refusee(tmp_path, marques, dit):
    (tmp_path / "un.py").write_text("".join(f"# jscpd:{'ignore'}-{m}\n" for m in marques),
                                    encoding="utf-8")
    r = _controler(tmp_path)
    assert r.returncode == 1, r.stdout + r.stderr
    assert dit in r.stderr


def test_sans_npx_le_controle_echoue(tmp_path):
    _deux_fichiers(tmp_path, 3)
    r = subprocess.run([sys.executable, str(SCRIPT), str(tmp_path)], capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=300,
                       env={**os.environ, "PATH": str(tmp_path)})
    assert r.returncode == 1, r.stdout + r.stderr
    assert "npx est introuvable" in r.stderr
