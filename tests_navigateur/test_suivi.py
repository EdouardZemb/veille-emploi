"""Les dates du suivi, au téléphone : l'envoi, la relance, l'attente, l'entretien, « Plus tard »
(ADR-0004). Chaque test a son offre inventée, au statut dont il part."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from playwright.sync_api import expect

from .test_cibles_tactiles import DOIGT

SOURCE = "suivi"


def _dans(jours: int) -> str:
    return (date.today() + timedelta(days=jours)).isoformat()


def _lisible(jours: int) -> str:
    return (date.today() + timedelta(days=jours)).strftime("%d/%m/%Y")


@pytest.fixture
def offre(serveur, request):
    """Une fabrique d'offres inventées, closes à la fin du test : la base est partagée."""
    from veille import db, reglages
    from veille.collectors.base import ingerer
    from veille.models import Offre

    creees: list[int] = []

    def creer(statut: str, **dates: str) -> int:
        adresse = f"https://exemple.invalid/suivi/{request.node.name}/{len(creees)}"
        ingerer([Offre(titre=f"Suivi inventé {request.node.name} {len(creees)}",
                       employeur=f"Employeur inventé {request.node.name} {len(creees)}",
                       lieu="Lieu inventé", description="Offre inventée.", url=adresse)], SOURCE)
        with db.connexion() as cx:
            offre_id = cx.execute("SELECT id FROM offres WHERE url = ?", (adresse,)).fetchone()["id"]
            cx.execute("UPDATE offres SET score = ? WHERE id = ?",
                       (reglages.lire_seuil() - 5, offre_id))
        db.changer_statut(offre_id, statut)
        if dates:
            db.maj_champs(offre_id, **dates)
        creees.append(offre_id)
        return offre_id

    yield creer
    for offre_id in creees:
        db.changer_statut(offre_id, "ecartee", motif="fin du test inventée")


def _fiche(page, offre_id: int):
    page.evaluate("id => ouvrirFiche(id)", offre_id)
    fiche = page.locator(f'#fenetre .fiche[data-id="{offre_id}"]')
    expect(fiche).to_be_visible()
    return fiche


def _lire(offre_id: int) -> dict:
    from veille import db

    return db.lire_offre(offre_id)


def _enregistrer(page) -> None:
    page.locator("#fenetre").get_by_role("button", name="Enregistrer", exact=True).click()


def _refus(page):
    """Le refus dit dans le panneau, sous les champs : jamais en bas de l'écran, loin d'eux."""
    refus = page.locator(".panneau-dates").get_by_role("alert")
    expect(refus).to_be_in_viewport()
    expect(page.locator(".message.erreur")).to_have_count(0)
    return refus


def test_je_l_ai_envoyee_propose_les_dates_et_la_relance_suit_l_envoi(telephone, offre):
    offre_id = offre("interessante")
    _fiche(telephone, offre_id).locator('[data-action="envoyee"]').click()
    envoi, relance = (telephone.get_by_label(t) for t in ("Envoyée le", "Relancer le"))
    expect(envoi).to_have_value(_dans(0))
    expect(relance).to_have_value(_dans(10))
    envoi.fill(_dans(-3))
    envoi.blur()
    expect(relance).to_have_value(_dans(7))
    telephone.locator('[data-canal="LinkedIn"]').click()
    expect(telephone.locator("#fenetre")).not_to_be_visible()
    o = _lire(offre_id)
    assert (o["statut"], o["date_candidature"], o["date_relance_due"], o["canal_candidature"]) == (
        "candidature_envoyee", _dans(-3), _dans(7), "LinkedIn")


def test_une_date_refusee_garde_le_panneau_et_sa_saisie(telephone, offre, console_attendue):
    console_attendue.append("400 (Bad Request)")
    offre_id = offre("interessante")
    _fiche(telephone, offre_id).locator('[data-action="envoyee"]').click()
    telephone.get_by_label("Relancer le").fill(_dans(-1))
    expect(telephone.locator("#fenetre")).to_contain_text("Toucher un canal enregistre l'envoi")
    telephone.locator('[data-canal="LinkedIn"]').click()
    expect(_refus(telephone)).to_contain_text("La relance ne peut pas précéder l'envoi")
    expect(telephone.get_by_label("Relancer le")).to_have_value(_dans(-1))
    expect(telephone.locator('[data-canal="LinkedIn"]')).to_be_enabled()
    assert _lire(offre_id)["statut"] == "interessante"

    # Un second refus remplace le premier, et un envoi accepté ferme le panneau.
    telephone.get_by_label("Envoyée le").fill(_dans(5))
    telephone.locator('[data-canal="LinkedIn"]').click()
    expect(_refus(telephone)).not_to_contain_text("précéder l'envoi")
    telephone.get_by_label("Envoyée le").fill(_dans(-2))
    telephone.get_by_label("Relancer le").fill(_dans(8))
    telephone.locator('[data-canal="LinkedIn"]').click()
    expect(telephone.locator("#fenetre")).not_to_be_visible()
    assert _lire(offre_id)["statut"] == "candidature_envoyee"


def test_un_refus_venu_apres_la_fermeture_se_dit_quand_meme(telephone, offre, console_attendue):
    console_attendue.append("400 (Bad Request)")
    offre_id = offre("interessante")
    retenues: list = []
    telephone.route(f"**/api/offres/{offre_id}/statut", retenues.append)
    _fiche(telephone, offre_id).locator('[data-action="envoyee"]').click()
    telephone.get_by_label("Relancer le").fill(_dans(-1))
    telephone.locator('[data-canal="LinkedIn"]').click()
    expect(telephone.locator('[data-canal="cabinet"]')).to_be_disabled()
    telephone.get_by_role("button", name="Fermer").click()
    retenues[0].continue_()
    expect(telephone.locator(".message.erreur")).to_contain_text("précéder l'envoi")


def test_la_relance_se_deplace_depuis_la_fiche(telephone, offre):
    offre_id = offre("candidature_envoyee")
    fiche = _fiche(telephone, offre_id)
    fiche.locator('[data-action="dates"]').click()
    telephone.get_by_label("Relancer le").fill(_dans(20))
    _enregistrer(telephone)
    expect(fiche.locator(".ligne-actions")).to_contain_text(f"Relance le {_lisible(20)}")
    assert _lire(offre_id)["date_candidature"] == _dans(0)

    # La date d'envoi se corrige du même panneau, et la relance choisie reste.
    fiche.locator('[data-action="dates"]').click()
    telephone.get_by_label("Envoyée le").fill(_dans(-4))
    _enregistrer(telephone)
    expect(fiche.locator(".ligne-actions")).to_contain_text(f"Relance le {_lisible(20)}")
    o = _lire(offre_id)
    assert (o["date_candidature"], o["date_relance_due"]) == (_dans(-4), _dans(20))


def test_une_reponse_d_attente_reporte_la_reprise(telephone, offre):
    offre_id = offre("candidature_envoyee", date_relance_due=_dans(-1))
    fiche = _fiche(telephone, offre_id)
    fiche.get_by_role("button", name="Réponse d'attente").click()
    telephone.get_by_label("Reprendre contact le").fill(_dans(15))
    _enregistrer(telephone)
    expect(fiche.locator(".ligne-actions")).to_contain_text(
        f"Réponse d'attente · Reprendre contact le {_lisible(15)}")
    expect(fiche.get_by_role("button", name="Réponse d'attente")).to_have_count(0)
    expect(telephone.locator(f'#vue-a-faire [data-id="{offre_id}"]')).to_have_count(0)
    assert _lire(offre_id)["statut"] == "reponse_recue"


def test_un_entretien_se_date_et_se_rappelle(telephone, offre):
    offre_id = offre("candidature_envoyee")
    fiche = _fiche(telephone, offre_id)
    fiche.get_by_role("button", name="Entretien", exact=True).click()
    # Sans jour, rien ne part, et le panneau reste.
    _enregistrer(telephone)
    expect(_refus(telephone)).to_contain_text("Choisis un jour")
    telephone.get_by_label("Le", exact=True).fill(_dans(1))
    telephone.get_by_label("À (facultatif)").fill("14:30")
    _enregistrer(telephone)
    expect(fiche.locator(".ligne-actions")).to_contain_text(
        f"Entretien le {_lisible(1)} à 14:30 · Sans nouvelles, rappel le {_lisible(8)}")
    expect(telephone.locator(f'#vue-a-faire .ligne-a-finir[data-id="{offre_id}"]')).to_contain_text(
        "Entretien demain à 14:30")
    assert _lire(offre_id)["date_entretien"] == f"{_dans(1)}T14:30"

    # L'heure change seule ; le jour reste.
    fiche.locator('[data-action="dates"]').click()
    expect(telephone.get_by_label("À (facultatif)")).to_have_value("14:30")
    telephone.get_by_label("À (facultatif)").fill("09:00")
    _enregistrer(telephone)
    expect(fiche.locator(".ligne-actions")).to_contain_text("à 09:00")
    assert _lire(offre_id)["date_entretien"] == f"{_dans(1)}T09:00"

    # Reporté sans nouvelle date : le jour effacé emporte l'heure.
    fiche.locator('[data-action="dates"]').click()
    telephone.get_by_label("Entretien le").fill("")
    _enregistrer(telephone)
    expect(fiche.locator(".ligne-actions")).to_contain_text(
        f"Date d'entretien à noter · Rappel le {_lisible(7)}")
    assert _lire(offre_id)["date_entretien"] is None


def test_un_envoi_lent_ne_part_qu_une_fois_et_laisse_la_fiche_ouverte_depuis(telephone, offre):
    offre_id, autre = offre("interessante"), offre("candidature_envoyee")
    retenues: list = []
    telephone.route(f"**/api/offres/{offre_id}/statut", retenues.append)
    _fiche(telephone, offre_id).locator('[data-action="envoyee"]').click()
    telephone.locator('[data-canal="LinkedIn"]').click()
    expect(telephone.locator('[data-canal="cabinet"]')).to_be_disabled()
    fiche = _fiche(telephone, autre)
    assert len(retenues) == 1
    retenues[0].continue_()
    expect(telephone.locator(".message", has_text="Notée comme envoyée")).to_be_visible()
    expect(fiche).to_be_visible()


def test_un_entretien_sans_date_le_dit_dans_candidatures(telephone, offre):
    offre_id = offre("candidature_envoyee")
    fiche = _fiche(telephone, offre_id)
    fiche.get_by_role("button", name="Entretien", exact=True).click()
    telephone.get_by_role("button", name="Pas encore de date").click()
    expect(fiche.locator(".ligne-actions")).to_contain_text("Date d'entretien à noter")
    telephone.get_by_role("button", name="Fermer").click()
    telephone.locator('.onglet[data-vue="candidatures"]').click()
    expect(telephone.locator(f'[data-groupe="entretien"] [data-id="{offre_id}"]')).to_contain_text(
        "date à noter")


def test_plus_tard_dit_son_retour_et_se_change(telephone, offre):
    offre_id = offre("a_traiter")
    telephone.reload()
    telephone.locator("details.plus-tard > summary").click()
    carte = telephone.locator(f'.carte-plus-tard[data-id="{offre_id}"]')
    expect(carte).to_contain_text(f"Revient le {_lisible(7)}")
    carte.locator('[data-action="dates"]').click()
    telephone.get_by_label("Me la remontrer le").fill(_dans(0))
    _enregistrer(telephone)
    # Son jour est venu : elle est à voir, sous le seuil, et « Plus tard » lui revient.
    revenue = telephone.locator(f'.carte-a-voir[data-id="{offre_id}"]')
    expect(revenue).to_contain_text("Tu l'avais remise à plus tard")
    expect(revenue.locator('[data-action="plus-tard"]')).to_have_count(1)


@pytest.mark.parametrize("statut", ["a_traiter", "candidature_envoyee", "reponse_recue", "entretien"])
def test_les_panneaux_de_dates_se_touchent_du_doigt_et_tiennent_dans_l_ecran(
        telephone, offre, statut):
    offre_id = offre(statut)
    _fiche(telephone, offre_id).locator('[data-action="dates"]').click()
    expect(telephone.locator(".panneau-dates")).to_be_visible()
    mesures = telephone.locator(".panneau-dates input, .panneau-dates button").evaluate_all(
        "es => es.map(e => e.getBoundingClientRect().height)")
    assert len(mesures) >= 2
    assert min(mesures) >= DOIGT
    assert telephone.eval_on_selector("#fenetre", "f => f.scrollWidth <= f.clientWidth")
