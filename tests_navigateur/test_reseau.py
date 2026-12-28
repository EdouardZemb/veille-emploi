"""Quand la console n'est pas joignable : la panne se dit en français, une seule fois, avec
« Réessayer », et l'écran se recharge au retour du réseau.

`contexte.set_offline` coupe le réseau du navigateur, comme un téléphone qui perd le sien ;
Chromium lance alors `online` quand il revient. Une panne partielle se joue par une route.
"""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import expect

from .test_cibles_tactiles import DOIGT, page_au_telephone
from .test_parcours_candidature import _attendre, _inventer, _ouvrir, _retenir

A_FAIRE = re.compile(r"/api/a-faire$")
PANNE = "La console n'a pas pu être jointe"
# Les écrans de « Plus » qui se chargent, et leur zone.
ECRANS = {"offres": "#liste-offres", "criteres": "#contenu-criteres", "bilan": "#contenu-bilan",
          "documents": "#contenu-documents", "reglages": "#contenu-reglages"}


@pytest.fixture(scope="module")
def offre(serveur) -> int:
    (offre_id,) = _inventer(["Testeur inventé de la panne"], "panne", "nouveau")
    return offre_id


@pytest.fixture
def telephone(navigateur, serveur, offre):
    # Chromium écrit ses propres erreurs pour chaque requête coupée ou refusée.
    with page_au_telephone(navigateur, serveur, ["Failed to load resource"]) as page:
        yield page


def _panne(page):
    return page.locator("#panne")


def _messages(page) -> list[str]:
    return page.locator("#messages .message").all_inner_texts()


@pytest.mark.parametrize(("vue", "zone"), ECRANS.items(), ids=ECRANS)
def test_un_ecran_sans_reseau_le_dit_une_fois_puis_se_recharge(telephone, serveur, vue, zone):
    _ouvrir(telephone, serveur)
    expect(_panne(telephone)).to_be_hidden()
    telephone.click('.onglet[data-vue="plus"]')
    telephone.context.set_offline(True)
    telephone.click(f'.lien-plus[data-vue="{vue}"]:not([data-chercher])')

    expect(_panne(telephone)).to_contain_text(PANNE)
    expect(telephone.locator(zone)).to_contain_text("pas pu se charger")
    assert _messages(telephone) == []
    assert "Failed to fetch" not in telephone.locator("body").inner_text()

    telephone.context.set_offline(False)
    expect(_panne(telephone)).to_be_hidden()
    expect(telephone.locator(zone)).not_to_contain_text("pas pu se charger")


def test_reessayer_se_touche_du_doigt_et_recharge_l_ecran(telephone, serveur, offre):
    """La panne d'un serveur ne lance aucun `online` : le bouton est le seul chemin."""
    telephone.route(A_FAIRE, lambda route: route.abort())
    telephone.goto(f"{serveur}/")
    expect(_panne(telephone)).to_be_visible()
    bouton = _panne(telephone).get_by_role("button", name="Réessayer")
    assert bouton.bounding_box()["height"] >= DOIGT

    # Toujours en panne : le bouton revient, prêt pour un autre essai.
    bouton.click()
    expect(bouton).to_be_enabled()
    expect(_panne(telephone)).to_be_visible()

    telephone.unroute(A_FAIRE)
    bouton.click()
    expect(telephone.locator(f'.carte-a-voir[data-id="{offre}"]')).to_be_visible()
    expect(_panne(telephone)).to_be_hidden()


def _reprendre_apres_la_panne_d_une_autre_fiche(page):
    """Sans `rafraichir()`, qui oublierait lui-même l'offre attendue."""
    page.context.set_offline(True)
    page.evaluate("ouvrirFiche(999999999).catch(() => {})")
    expect(_panne(page)).to_be_visible()
    with page.expect_response(A_FAIRE):
        page.context.set_offline(False)
    expect(_panne(page)).to_be_hidden()
    page.wait_for_timeout(200)


def test_l_offre_d_une_notification_revient_avec_le_reseau(telephone, serveur, offre):
    """L'adresse ne porte plus l'offre : « Réessayer » rouvre la fiche, tant qu'elle manque."""
    lecture = re.compile(rf"/api/offres/{offre}$")
    fiche = telephone.locator(f'#fenetre .fiche[data-id="{offre}"]')
    telephone.route(lecture, lambda route: route.abort())
    _ouvrir(telephone, serveur, f"/?offre={offre}")
    reessayer = _panne(telephone).get_by_role("button", name="Réessayer")
    expect(_panne(telephone)).to_be_visible()

    # Toujours en panne : l'offre reste attendue.
    reessayer.click()
    expect(reessayer).to_be_enabled()
    expect(_panne(telephone)).to_be_visible()

    telephone.unroute(lecture)
    reessayer.click()
    expect(fiche).to_be_visible()
    expect(_panne(telephone)).to_be_hidden()

    # Ouverte, elle n'est plus attendue : une panne suivante ne la rouvre pas.
    telephone.go_back()
    expect(fiche).to_be_hidden()
    _reprendre_apres_la_panne_d_une_autre_fiche(telephone)
    expect(fiche).to_be_hidden()


def test_l_offre_attendue_ouverte_depuis_sa_carte_ne_revient_pas(telephone, serveur, offre):
    lecture = re.compile(rf"/api/offres/{offre}$")
    telephone.route(lecture, lambda route: route.abort())
    _ouvrir(telephone, serveur, f"/?offre={offre}")
    expect(_panne(telephone)).to_be_visible()
    telephone.unroute(lecture)
    telephone.locator(f'.carte-a-voir[data-id="{offre}"] [data-action="fiche"]').click()
    expect(telephone.locator("#fenetre .fiche")).to_be_visible()
    telephone.go_back()
    expect(telephone.locator("#fenetre")).to_be_hidden()
    _reprendre_apres_la_panne_d_une_autre_fiche(telephone)
    expect(telephone.locator("#fenetre")).to_be_hidden()


def test_la_fiche_d_une_notification_ne_s_ouvre_pas_sur_un_autre_ecran(telephone, serveur, offre):
    """Sa lecture réussit, mais après le changement d'écran."""
    lecture = re.compile(rf"/api/offres/{offre}$")
    lectures = _retenir(telephone, lecture)
    _ouvrir(telephone, serveur, f"/?offre={offre}")
    _attendre(telephone, lectures)
    telephone.click('.onglet[data-vue="candidatures"]')
    with telephone.expect_response(lecture):
        lectures[0].continue_()
    telephone.wait_for_timeout(200)
    expect(telephone.locator("#fenetre")).to_be_hidden()


def test_deux_reprises_n_ouvrent_la_fiche_qu_une_fois(telephone, serveur, offre):
    """La première lecture, tardive, puis celle de « Réessayer » : la fiche fermée le reste."""
    lecture = re.compile(rf"/api/offres/{offre}$")
    lectures = _retenir(telephone, lecture)
    telephone.route(A_FAIRE, lambda route: route.abort())
    telephone.goto(f"{serveur}/?offre={offre}")
    _attendre(telephone, lectures)
    _panne(telephone).get_by_role("button", name="Réessayer").click()
    _attendre(telephone, lectures, 2)
    lectures[1].continue_()
    expect(telephone.locator("#fenetre .fiche")).to_be_visible()
    telephone.go_back()
    expect(telephone.locator("#fenetre")).to_be_hidden()
    with telephone.expect_response(lecture):
        lectures[0].continue_()
    telephone.wait_for_timeout(200)
    expect(telephone.locator("#fenetre")).to_be_hidden()


@pytest.mark.parametrize("tardif", [False, True], ids=["avant", "apres"])
def test_l_offre_attendue_s_oublie_quand_on_change_d_ecran(telephone, serveur, offre, tardif):
    """Que sa lecture échoue avant ou après le changement d'écran."""
    lectures = _retenir(telephone, re.compile(rf"/api/offres/{offre}$"))
    _ouvrir(telephone, serveur, f"/?offre={offre}")
    _attendre(telephone, lectures)
    if not tardif:
        lectures[0].abort()
        expect(_panne(telephone)).to_be_visible()
    telephone.click('.onglet[data-vue="candidatures"]')
    expect(telephone.locator("#contenu-candidatures")).not_to_be_empty()
    if tardif:
        lectures[0].abort()
        expect(_panne(telephone)).to_be_visible()
    telephone.unroute_all()
    telephone.context.set_offline(True)
    telephone.evaluate("lecturesEnPanne.size || rafraichir()")
    expect(_panne(telephone)).to_be_visible()
    telephone.context.set_offline(False)
    expect(_panne(telephone)).to_be_hidden()
    telephone.wait_for_timeout(100)
    expect(telephone.locator("#fenetre")).to_be_hidden()


def test_une_lecture_reussie_ne_cache_pas_la_panne_d_une_autre(telephone, serveur):
    """Le Bilan lit `/api/offres` deux fois : les closes, en panne, puis les mises de côté."""
    _ouvrir(telephone, serveur)
    closes = re.compile(r"/api/offres\?etat=close$")
    telephone.route(closes, lambda route: route.abort())
    with telephone.expect_response(re.compile(r"etat=mise_de_cote$")):
        telephone.evaluate("afficherVue('bilan')")
    expect(telephone.locator("#contenu-bilan")).to_contain_text("pas pu se charger")
    expect(_panne(telephone)).to_be_visible()
    telephone.unroute(closes)
    _panne(telephone).get_by_role("button", name="Réessayer").click()
    expect(telephone.locator("#contenu-bilan details").first).to_be_visible()
    expect(_panne(telephone)).to_be_hidden()


def test_une_recherche_reprise_oublie_la_panne_de_la_precedente(telephone, serveur):
    _ouvrir(telephone, serveur)
    telephone.evaluate("afficherVue('offres')")
    ancienne = re.compile(r"recherche=ancienne")
    telephone.route(ancienne, lambda route: route.abort())
    telephone.fill("#f-recherche", "ancienne")
    expect(_panne(telephone)).to_be_visible()
    telephone.fill("#f-recherche", "neuve")
    expect(_panne(telephone)).to_be_hidden()


def test_la_liste_deja_montree_reste_pendant_la_panne(telephone, serveur, offre):
    _ouvrir(telephone, serveur)
    carte = telephone.locator(f'.carte-a-voir[data-id="{offre}"]')
    expect(carte).to_be_visible()
    telephone.context.set_offline(True)
    telephone.evaluate("rafraichir()")
    expect(_panne(telephone)).to_be_visible()
    expect(carte).to_be_visible()


def test_un_geste_sans_reseau_le_dit_en_francais_et_se_retente(telephone, serveur, offre):
    from veille import db

    _ouvrir(telephone, serveur)
    bouton = telephone.locator(f'.carte-a-voir[data-id="{offre}"]').get_by_text("Plus tard")
    telephone.context.set_offline(True)
    bouton.click()
    expect(telephone.locator(".message.erreur")).to_contain_text(PANNE)
    # Le même échec, deux fois : un seul message.
    expect(bouton).to_be_enabled()
    bouton.click()
    expect(bouton).to_be_enabled()
    assert len(_messages(telephone)) == 1
    assert db.lire_offre(offre)["statut"] == "nouveau"


@pytest.mark.parametrize(("reponse", "attendu"), [
    ({"status": 502, "content_type": "text/html", "body": "<h1>Bad gateway</h1>"},
     "La console ne répond pas : elle redémarre peut-être. Réessaie dans une minute."),
    ({"status": 500, "content_type": "text/plain", "body": "Internal Server Error"},
     "Le serveur a rencontré une erreur (500)."),
    ({"status": 422, "content_type": "application/json",
      "body": '{"detail": [{"msg": "Input should be a valid number"}]}'},
     "Le serveur a refusé une valeur."),
], ids=["passerelle", "erreur", "valeur"])
def test_une_reponse_en_erreur_se_dit_en_francais(telephone, serveur, reponse, attendu):
    _ouvrir(telephone, serveur)
    telephone.route(re.compile(r"/api/essai$"), lambda route: route.fulfill(**reponse))
    assert telephone.evaluate("api('/api/essai', { method: 'POST' }).catch(e => e.message)") == attendu


def test_un_ecran_refuse_par_le_serveur_propose_de_reessayer(telephone, serveur, offre):
    telephone.route(A_FAIRE, lambda route: route.fulfill(status=500, body="Internal Server Error"))
    telephone.goto(f"{serveur}/")
    zone = telephone.locator("#contenu-a-faire")
    expect(zone).to_contain_text("La file n'a pas pu se charger")
    telephone.unroute(A_FAIRE)
    zone.get_by_role("button", name="Réessayer").click()
    expect(telephone.locator(f'.carte-a-voir[data-id="{offre}"]')).to_be_visible()


def test_la_page_de_connexion_dit_la_panne(navigateur, serveur):
    contexte = navigateur.new_context()
    page = contexte.new_page()
    try:
        page.goto(f"{serveur}/connexion")
        contexte.set_offline(True)
        page.click("#btn-passkey")
        expect(page.locator("#message")).to_have_text(f"{PANNE}. Vérifie ta connexion, puis réessaie.")
    finally:
        contexte.close()
