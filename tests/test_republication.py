"""Une annonce revue : la même offre au même lieu, une autre offre dans une autre ville.

Issue `veille-emploi#67`. Toutes les annonces sont inventées.
"""

from __future__ import annotations

import pytest

from veille import db
from veille.models import Offre, empreinte, meme_lieu


@pytest.fixture(autouse=True)
def _base_neuve(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "CHEMIN_DB", tmp_path / "veille.sqlite3")
    db.initialiser()


def _collecter(lieu: str, n: int = 0, **champs) -> tuple[int, bool]:
    """L'annonce, sous l'adresse `n` ; `n` nul : sans adresse, comme dans un extrait de mail."""
    return db.enregistrer_offre(Offre(**{
        "titre": "Testeuse logiciel", "employeur": "Société Exemple", "lieu": lieu,
        "description": "Texte inventé.", "source": "test",
        "url": f"https://exemple.invalid/annonce/{n}" if n else "", **champs}))


@pytest.mark.parametrize("adresses", [(1, 2, 3), (0, 0, 0)])
def test_deux_villes_font_deux_offres(adresses):
    un, deux, encore = adresses
    mulhouse, _ = _collecter("Mulhouse", un)
    belfort, nouvelle = _collecter("Belfort", deux)
    assert nouvelle and belfort != mulhouse
    assert [db.lire_offre(i)["lieu"] for i in (mulhouse, belfort)] == ["Mulhouse", "Belfort"]
    # Revue, chacune retrouve la sienne, pas la première venue.
    assert _collecter("BELFORT", encore) == (belfort, False)


@pytest.mark.parametrize("lieu", ["MULHOUSE", "Mulhouse, Grand Est, France", "68 - Mulhouse", ""])
@pytest.mark.parametrize("adresses", [(1, 2), (0, 0)])
def test_le_meme_lieu_reste_une_offre(lieu, adresses):
    premiere, _ = _collecter("Mulhouse", adresses[0])
    assert _collecter(lieu, adresses[1]) == (premiere, False)


def test_une_offre_sans_lieu_ne_se_double_pas():
    premiere, _ = _collecter("", 1)
    assert _collecter("Mulhouse", 2) == (premiere, False)


def test_une_offre_ecartee_ne_revient_pas_au_meme_lieu():
    premiere, _ = _collecter("Orléans", 1)
    db.changer_statut(premiere, "ecartee", motif="motif inventé")
    assert _collecter("orleans", 2) == (premiere, False)
    offre = db.lire_offre(premiere)
    assert offre["statut"] == "ecartee"
    assert offre["evenements"][-1]["type"] == "revue"


def test_une_offre_sans_adresse_d_avant_ce_changement_se_retrouve():
    """Son empreinte, en base, n'a pas le lieu."""
    ancienne, _ = _collecter("Mulhouse")
    with db.connexion() as cx:
        cx.execute("UPDATE offres SET empreinte = ? WHERE id = ?",
                   (empreinte("", "Testeuse logiciel", "Société Exemple"), ancienne))
    assert _collecter("Mulhouse") == (ancienne, False)
    assert _collecter("Belfort")[1] is True


@pytest.mark.parametrize(("un", "autre", "pareil"), [
    ("Orléans", "ORLEANS", True),
    ("68 - MULHOUSE", "Mulhouse, Grand Est, France", True),
    ("Paris 8e", "75015 Paris", True),
    ("Mulhouse, Haut-Rhin", "Mulhouse, Grand Est, France", True),
    ("Mulhouse (Haut-Rhin)", "Mulhouse, Grand Est", True),
    ("Belfort, Franche-Comté", "Mulhouse, Grand Est", False),
    (", France", "(Suisse)", False),
    ("", "Belfort", True),
    ("68", "Belfort", True),
    ("Belfort, France", "Mulhouse, France", False),
    ("Bâle", "Basel", False),
    # La ville porte souvent le nom de son canton ou de son département.
    ("Zurich, Zurich, Suisse", "Winterthur, Zurich, Suisse", False),
    ("Zurich", "Winterthur, Zurich, Suisse", False),
    ("Bâle, Suisse", "Allschwil, Bâle-Campagne, Suisse", False),
    ("Belfort", "Delle, Territoire de Belfort", False),
    # Un pays seul ne dit pas la ville.
    ("Suisse", "Winterthur, Zurich, Suisse", True),
    ("Schweiz", "Suisse", True),
    ("Suisse (Sur site)", "Zurich (Hybride)", True),
    ("France", "Winterthur, Zurich, Suisse", False),
    ("Suisse, Zurich", "Zurich", True),
    ("Paris 8e Arrondissement", "Paris, Île-de-France, France", True),
    ("Mulhouse et périphérie", "Mulhouse, Grand Est, France", True),
    ("68 - Mulhouse, France", "Mulhouse - Haut-Rhin", True),
    ("St-Louis", "Saint-Louis, Haut-Rhin", True),
    ("Ste-Marie", "Sainte-Marie", True),
])
def test_meme_lieu(un, autre, pareil):
    assert meme_lieu(un, autre) is meme_lieu(autre, un) is pareil
