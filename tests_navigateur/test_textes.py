"""Ce que les écrans donnent à lire : des libellés et des dates en français, jamais une clé."""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import expect

from .test_cibles_tactiles import page_au_telephone
from .test_parcours_candidature import _inventer, _ouvrir

CLE = re.compile(r"\b[a-z]+_[a-z_]+\b|\d{4}-\d\d-\d\d")


@pytest.fixture(scope="module")
def offre(serveur) -> int:
    (offre_id,) = _inventer(["Testeur inventé des textes"], "textes", "nouveau")
    return offre_id


@pytest.fixture
def telephone(navigateur, serveur, offre):
    with page_au_telephone(navigateur, serveur) as page:
        _ouvrir(page, serveur)
        yield page


@pytest.fixture
def seuil():
    from veille import reglages

    avant = reglages.lire_seuil()
    yield avant
    reglages.ecrire_seuil(avant)


def test_l_historique_se_lit_sans_cle_ni_date_technique(telephone, offre):
    from veille import db

    db.changer_statut(offre, "candidature_envoyee", canal="canal inventé")
    for type_evenement in ("lettre_affinee_appliquee", "exigences_proposees", "verifiee_par_edouard"):
        db.journaliser(offre, type_evenement)
    telephone.evaluate("id => ouvrirDetail(id)", offre)
    historique = telephone.locator("#fenetre-contenu ul.fichiers").last
    expect(historique).to_contain_text("Passée à « Envoyée » : canal inventé")
    for libelle in ("Lettre affinée gardée", "Exigences relevées", "Vérifiée par toi"):
        expect(historique).to_contain_text(libelle)
    assert not CLE.search(historique.text_content()), historique.text_content()


def test_chaque_statut_a_son_libelle(telephone):
    from veille.models import STATUTS

    assert set(telephone.evaluate("Object.keys(LIBELLES_STATUT)")) == set(STATUTS)


def test_la_collecte_coupee_n_annonce_aucun_passage(telephone):
    """Hors de la prod, le planificateur ne tourne pas : l'heure annoncée ne venait jamais."""
    telephone.evaluate("afficherVue('reglages')")
    contenu = telephone.locator("#contenu-reglages")
    expect(contenu).to_contain_text("La collecte est coupée sur cette console")
    expect(contenu).not_to_contain_text("Prochain passage")


def test_le_seuil_change_s_applique_sans_recharger(telephone, seuil):
    telephone.evaluate("afficherVue('reglages')")
    telephone.locator("#seuil").fill("93")
    telephone.locator("#btn-seuil").click()
    expect(telephone.locator("#messages")).to_contain_text("Seuil réglé sur 93")
    assert telephone.evaluate("[niveau(92), niveau(93)]") == ["moyenne", "bonne"]
    telephone.evaluate("afficherVue('offres')")
    expect(telephone.locator("#vue-offres")).to_contain_text("au-dessus du seuil de 93")


def test_un_outil_absent_dit_sa_raison_et_replie_le_reste(telephone):
    telephone.evaluate("""() => {
        document.querySelector('.vue:not(.cachee)').innerHTML = indisponible(
          'Affinement indisponible', {raison: 'raison inventée', remede: 'VARIABLE_INVENTEE à poser'});
    }""")
    expect(telephone.get_by_text("Affinement indisponible : raison inventée.")).to_be_visible()
    expect(telephone.get_by_text("VARIABLE_INVENTEE à poser")).to_be_hidden()


def test_le_bilan_nomme_les_sources(telephone):
    """Le nom est celui des cartes : la clé `france_travail` ne se montre pas."""
    telephone.route("**/api/entonnoir", lambda route: route.fulfill(json={
        **route.fetch().json(),
        "par_source": [{"source": "france_travail", "collectees": 5, "retenues": 3, "candidatures": 2}],
    }))
    telephone.evaluate("afficherVue('bilan')")
    expect(telephone.locator("#contenu-bilan")).to_contain_text("France Travail")
    expect(telephone.locator("#contenu-bilan")).not_to_contain_text("france_travail")


@pytest.mark.parametrize("adresse, lien", [
    ("https://annonces.example.invalid/1", True), ("http://annonces.example.invalid/1", True),
    ("javascript:alert(1)", False), ("data:text/html,x", False), ("", False), (None, False)])
def test_seule_une_adresse_web_devient_un_lien(telephone, adresse, lien):
    assert ("<a " in telephone.evaluate("u => lienAnnonce(u, 'Voir')", adresse)) is lien


def test_une_adresse_piegee_n_est_un_lien_nulle_part(telephone, offre):
    from veille import db

    with db.connexion() as cx:
        avant = cx.execute("SELECT url FROM offres WHERE id = ?", (offre,)).fetchone()["url"]
        cx.execute("UPDATE offres SET url = 'javascript:void(0)' WHERE id = ?", (offre,))
    try:
        telephone.evaluate("id => ouvrirDetail(id)", offre)
        expect(telephone.locator("#notes")).to_be_visible()
        telephone.evaluate("afficherVue('offres')")
        assert telephone.locator('a[href^="javascript"]').count() == 0
    finally:
        with db.connexion() as cx:
            cx.execute("UPDATE offres SET url = ? WHERE id = ?", (avant, offre))
