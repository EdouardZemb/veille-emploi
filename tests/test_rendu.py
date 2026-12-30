"""La lettre en PDF : une page, tant qu'elle peut y tenir en restant lisible."""

from __future__ import annotations

import pytest
from pypdf import PdfReader

from tests.sauts import sauter
from tests.test_dossier import _weasyprint_utilisable
from veille import rendu

pytestmark = pytest.mark.skipif(sauter(_weasyprint_utilisable), reason="WeasyPrint indisponible sur cette machine")

PHRASE = "Je prépare les jeux de données et je qualifie chaque écart avec l'équipe qui livre. "


@pytest.fixture
def ecrire(tmp_path):
    def _ecrire(mots: int) -> list:
        corps = (PHRASE * 100).split()[:mots]
        paragraphes = [" ".join(corps[i:i + 65]) for i in range(0, mots, 65)]
        lettre = "\n\n".join(["Camille Exemple\nadresse inventée", "Fret Digital AG\nBâle",
                              "Mulhouse, le 18/11/2026", "**Objet : candidature**", "Madame, Monsieur,",
                              *paragraphes, "Je vous prie d'agréer mes salutations.", "Camille Exemple"])
        assert rendu.lettre_en_pdf(lettre, tmp_path / "l.pdf").ok
        return PdfReader(tmp_path / "l.pdf").pages

    return _ecrire


def _corps_du_texte(page) -> float:
    tailles = []
    page.extract_text(visitor_text=lambda t, cm, tm, f, taille: tailles.append(taille) if t.strip() else None)
    return max(set(tailles), key=tailles.count)


def test_une_lettre_du_plafond_tient_sur_une_page(ecrire):
    """Avant les crans, la signature partait seule sur la seconde page."""
    from veille.redaction import MOTS_PLAFOND

    assert len(ecrire(MOTS_PLAFOND)) == 1


def test_une_lettre_courte_garde_sa_mise_en_page_et_une_trop_longue_aussi(ecrire):
    [courte], longue = ecrire(200), ecrire(1000)
    assert len(longue) > 1
    assert _corps_du_texte(courte) == _corps_du_texte(longue[0]) > _corps_du_texte(ecrire(450)[0])
