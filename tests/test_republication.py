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


@pytest.mark.parametrize("vague", ["", "68", "(Sur site)"])
def test_une_offre_au_lieu_vague_prend_la_ville_puis_laisse_entrer_les_autres(vague):
    premiere, _ = _collecter(vague, 1)
    assert _collecter("Mulhouse, France", 2) == (premiere, False)
    assert db.lire_offre(premiere)["lieu"] == "Mulhouse, France"
    belfort, nouvelle = _collecter("Belfort, France", 3)
    assert nouvelle and belfort != premiere
    # Et le vague ne l'efface pas.
    assert _collecter(vague, 4)[1] is False
    assert db.lire_offre(premiere)["lieu"] == "Mulhouse, France"


def test_une_ville_retrouve_son_offre_avant_celle_au_lieu_vague():
    """Une base d'avant peut porter les deux."""
    vague, _ = _collecter("", 1)
    with db.connexion() as cx:
        cx.execute("UPDATE offres SET lieu = 'Belfort' WHERE id = ?", (vague,))
    mulhouse, _ = _collecter("Mulhouse", 2)
    with db.connexion() as cx:
        cx.execute("UPDATE offres SET lieu = '' WHERE id = ?", (vague,))
    assert _collecter("Mulhouse", 3) == (mulhouse, False)
    assert db.lire_offre(vague)["lieu"] == ""


@pytest.mark.parametrize(("pays", "ville"), [
    ("Suisse", "Basel"), ("France", "68 - MULHOUSE"), ("Suisse", "68 - MULHOUSE"),
    ("France", "Mulhouse, Haut-Rhin, France"),
])
def test_un_pays_seul_n_avale_pas_une_ville(pays, ville):
    """Le moteur écarte souvent un pays seul : la ville y disparaîtrait."""
    premiere, _ = _collecter(pays, 1)
    seconde, nouvelle = _collecter(ville, 2)
    assert nouvelle and seconde != premiere
    assert [db.lire_offre(i)["lieu"] for i in (premiere, seconde)] == [pays, ville]


def test_le_score_se_refait_quand_la_ville_arrive():
    """Le lieu compte dans le score : garder celui d'avant le rendrait faux."""
    vague, _ = _collecter("", 1)
    precise, _ = _collecter("Mulhouse", 2, employeur="Autre Exemple")
    db.rescorer_offre(vague)
    db.rescorer_offre(precise)
    assert db.lire_offre(vague)["zone"] != db.lire_offre(precise)["zone"]
    _collecter("Mulhouse", 3)
    assert db.lire_offre(vague)["zone"] == db.lire_offre(precise)["zone"]


def _rejeter(offre_id: int, motif: str) -> None:
    db.changer_statut(offre_id, "ecartee", motif=motif)


def test_la_ville_rouvre_ce_que_le_moteur_avait_ecarte_pas_ce_qu_edouard_ecarte():
    d_office, _ = _collecter("", 1)
    _rejeter(d_office, db.PREFIXE_AUTOMATIQUE + "règle inventée")
    par_lui, _ = _collecter("", 2, employeur="Autre Exemple")
    _rejeter(par_lui, "motif inventé")
    _collecter("Mulhouse", 3)
    _collecter("Mulhouse", 4, employeur="Autre Exemple")
    assert [db.lire_offre(i)["statut"] for i in (d_office, par_lui)] == ["nouveau", "ecartee"]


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
    ("Suisse", "Winterthur, Zurich, Suisse", False),
    ("Schweiz", "Suisse", True),
    ("Suisse (Sur site)", "Zurich (Hybride)", False),
    ("Suisse (Sur site)", "Schweiz", True),
    ("France", "Winterthur, Zurich, Suisse", False),
    ("Suisse, Zurich", "Zurich", True),
    ("Paris 8e Arrondissement", "Paris, Île-de-France, France", True),
    ("Mulhouse et périphérie", "Mulhouse, Grand Est, France", True),
    ("68 - Mulhouse, France", "Mulhouse - Haut-Rhin", True),
    ("St-Louis", "Saint-Louis, Haut-Rhin", True),
    ("Ste-Marie", "Sainte-Marie", True),
    # Deux villes du même nom, que le pays ou le canton sépare.
    ("Rheinfelden, Suisse", "Rheinfelden, Allemagne", False),
    ("Buchs ZH", "Buchs AG", False),
    ("93 - ST DENIS", "Saint-Denis (974)", False),
    ("93 - ST DENIS", "97400 Saint-Denis", False),
    ("90 - BELFORT", "90000 Belfort", True),
    ("93 - ST DENIS", "93200 Saint-Denis", True),
    ("Paris 15", "75 - Paris", True),
    ("8000 Zurich", "Zurich 5051", True),
    ("Basel BS", "CH-4000 Basel", True),
    ("67 - VILLE", "68 - MULHOUSE", False),
    # Un nom contenu dans un autre n'est pas la même ville.
    ("Saint-Louis (68)", "Saint-Louis-lès-Bitche (57)", False),
    ("Bâle", "Bâle-Campagne", False),
    ("Région de Mulhouse", "Mulhouse", True),
    ("Greater Zurich Area, Switzerland", "Zurich", True),
    # Un poste à distance n'est pas un poste sur place, et garde son pays.
    ("France (À distance)", "Suisse (À distance)", False),
    ("Suisse (Présentiel)", "Suisse (À distance)", False),
    ("France (À distance)", "France", False),
    ("Suisse", "Remote", False),
    ("", "Remote", True),
    ("Remote", "Mulhouse", False),
    ("Remote", "France (Télétravail)", True),
    ("Mulhouse (À distance)", "Mulhouse", True),
])
def test_meme_lieu(un, autre, pareil):
    assert meme_lieu(un, autre) is meme_lieu(autre, un) is pareil
