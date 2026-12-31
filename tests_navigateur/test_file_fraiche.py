"""La file ne montre que le récent et le vivant, au téléphone (ADR-0006) : les nouvelles en tête,
les anciennes au Bilan, une annonce retirée qui se dit, et un poste par ligne. Chaque test a ses
offres inventées, closes à sa fin : la base est partagée."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from playwright.sync_api import expect

from .test_cibles_tactiles import DOIGT, TELEPHONE

SOURCE = "file"
LONG = ("Intituléinventésansespace" * 8)[:180]


@pytest.fixture
def offre(serveur, request):
    from veille import db, reglages
    from veille.collectors.base import ingerer
    from veille.models import Offre

    creees: list[int] = []

    def creer(statut: str = "nouveau", titre: str = "", employeur: str = "", jours: int = 0,
              source: str = SOURCE) -> int:
        adresse = f"https://exemple.invalid/file/{request.node.name}/{len(creees)}"
        ingerer([Offre(titre=titre or f"File inventée {request.node.name} {len(creees)}",
                       employeur=employeur or f"Employeur inventé {request.node.name}",
                       lieu="Bourg-Exemple", description="Offre inventée.", url=adresse)], source)
        with db.connexion() as cx:
            offre_id = cx.execute("SELECT id FROM offres WHERE url = ?", (adresse,)).fetchone()["id"]
        db.changer_statut(offre_id, statut)
        quand = (datetime.now() - timedelta(days=jours)).isoformat(timespec="seconds")
        with db.connexion() as cx:
            # Un score au-dessus de toute autre offre de la base : la carte est parmi les premières.
            cx.execute("UPDATE offres SET score = ?, date_collecte = ?, remise_en_file_le = NULL "
                       "WHERE id = ?", (reglages.lire_seuil() + 100 - len(creees), quand, offre_id))
        creees.append(offre_id)
        return offre_id

    yield creer
    for offre_id in creees:
        db.changer_statut(offre_id, "ecartee", motif="fin du test inventée")


def _carte(page, offre_id: int):
    return page.locator(f'#vue-a-faire .carte-a-voir[data-id="{offre_id}"]')


def _recharger(page) -> None:
    with page.expect_response(lambda r: "/api/a-faire" in r.url):
        page.reload()
    expect(page.locator("#contenu-a-faire")).not_to_be_empty()


def _laisser_passer_la_visite(page, heures: int = 3) -> None:
    page.evaluate("""ms => {
        const v = JSON.parse(localStorage.getItem('veille:file-vue'));
        localStorage.setItem('veille:file-vue', JSON.stringify({ ...v, le: v.le - ms }));
    }""", heures * 3600 * 1000)


def test_une_offre_arrivee_depuis_la_visite_est_en_tete_et_marquee(telephone, offre):
    connue = offre()
    _recharger(telephone)
    # Première visite de cet appareil : rien n'est dit nouveau.
    expect(telephone.locator("#vue-a-faire").get_by_text("Nouvelle", exact=True)).to_have_count(0)

    _laisser_passer_la_visite(telephone)
    neuve = offre()
    _recharger(telephone)
    premiere = telephone.locator("#vue-a-faire .carte-a-voir").first
    expect(premiere).to_have_attribute("data-id", str(neuve))
    expect(premiere.get_by_text("Nouvelle", exact=True)).to_be_visible()
    expect(_carte(telephone, connue).get_by_text("Nouvelle", exact=True)).to_have_count(0)

    # La visite continue : ni un geste ni une page rechargée n'efface la marque.
    _laisser_passer_la_visite(telephone, heures=1)
    _recharger(telephone)
    expect(_carte(telephone, neuve).get_by_text("Nouvelle", exact=True)).to_be_visible()

    _laisser_passer_la_visite(telephone)
    _recharger(telephone)
    expect(_carte(telephone, neuve)).to_be_visible()
    expect(_carte(telephone, neuve).get_by_text("Nouvelle", exact=True)).to_have_count(0)


def test_l_application_rouverte_apres_des_heures_recharge_la_file(telephone, offre):
    neuve = offre()
    revenir = "document.dispatchEvent(new Event('visibilitychange'))"
    appels: list[str] = []
    telephone.on("request", lambda r: appels.append(r.url) if "/api/a-faire" in r.url else None)
    telephone.evaluate(revenir)
    telephone.wait_for_timeout(150)
    assert appels == []
    _laisser_passer_la_visite(telephone)
    telephone.evaluate(revenir)
    expect(_carte(telephone, neuve).get_by_text("Nouvelle", exact=True)).to_be_visible()


def test_une_ancienne_se_retrouve_au_bilan_et_revient_dans_la_file(telephone, offre):
    from veille import db

    vieille = offre(titre=LONG, jours=45)
    _recharger(telephone)
    expect(_carte(telephone, vieille)).to_have_count(0)
    lien = telephone.get_by_role("button", name="1 offre de plus de 30 jours est passée dans « Anciennes » ›")
    assert lien.bounding_box()["height"] >= DOIGT
    lien.click()

    liste = telephone.locator('#contenu-bilan details[data-liste="anciennes"]')
    expect(liste).to_have_attribute("open", "")
    expect(liste.locator("summary")).to_have_text("Anciennes (1)")
    expect(liste.locator("summary")).to_be_in_viewport()
    assert telephone.evaluate("document.documentElement.scrollWidth") <= TELEPHONE["viewport"]["width"]
    remettre = liste.get_by_role("button", name="Remettre dans la file")
    assert remettre.bounding_box()["height"] >= DOIGT
    remettre.click()
    expect(liste.locator("summary")).to_have_text("Anciennes (0)")
    assert db.lire_offre(vieille)["statut"] == "nouveau"

    telephone.go_back()
    expect(_carte(telephone, vieille)).to_be_visible()
    expect(telephone.locator("[data-vers-anciennes]")).to_have_count(0)


def _signaler(offre_id: int) -> None:
    from veille import db

    db.signaler_probablement_retiree(offre_id, "Absente à deux vérifications inventées")


def test_une_annonce_retiree_se_dit_et_s_archive_d_un_toucher(telephone, offre):
    from veille import db

    offre_id = offre("interessante", titre=LONG)
    _signaler(offre_id)
    _recharger(telephone)
    ligne = telephone.locator(f'#vue-a-faire .ligne-retiree[data-id="{offre_id}"]')
    expect(ligne.locator(".raison")).to_have_text("Annonce retirée")
    assert telephone.evaluate("document.documentElement.scrollWidth") <= TELEPHONE["viewport"]["width"]
    for nom in ("Archiver", "Elle est encore en ligne"):
        assert ligne.get_by_role("button", name=nom).bounding_box()["height"] >= DOIGT
    ligne.get_by_role("button", name="Archiver").click()
    expect(ligne).to_have_count(0)
    assert db.lire_offre(offre_id)["archivee_le"]
    assert db.lire_offre(offre_id)["statut"] == "interessante"

    telephone.locator('.onglet[data-vue="candidatures"]').click()
    expect(telephone.locator(f'#vue-candidatures [data-id="{offre_id}"] .repere')).to_have_text(
        "annonce retirée")


def test_encore_en_ligne_depuis_la_fiche_rend_sa_raison_a_la_ligne(telephone, offre):
    offre_id = offre("interessante")
    _signaler(offre_id)
    _recharger(telephone)
    telephone.locator(f'#vue-a-faire .ligne-retiree[data-id="{offre_id}"] .offre-titre').click()
    fiche = telephone.locator(f'#fenetre .fiche[data-id="{offre_id}"]')
    expect(fiche.locator(".bloc-archivee")).to_contain_text("Absente à deux vérifications inventées")
    fiche.get_by_role("button", name="Elle est encore en ligne").click()
    expect(fiche.locator(".bloc-archivee")).to_have_count(0)
    expect(telephone.locator(f'#vue-a-faire .ligne-a-finir[data-id="{offre_id}"] .raison')).to_have_text(
        "Dossier à préparer")


def test_un_poste_revu_ailleurs_se_range_sous_sa_candidature(telephone, offre):
    premiere = offre("interessante", titre="Testeur rangé inventé", employeur="Rangé Exemple SA")
    seconde = offre(titre="Testeur rangé inventé (H/F)", employeur="Rangé Exemple", source="rss:voisin")
    _recharger(telephone)
    expect(_carte(telephone, seconde)).to_have_count(0)
    telephone.locator(f'#vue-a-faire .ligne-a-finir[data-id="{premiere}"]').click()
    fiche = telephone.locator(f'#fenetre .fiche[data-id="{premiere}"]')
    expect(fiche.locator(".meme-poste h3")).to_have_text("Le même poste, vu aussi ailleurs")
    fiche.locator(f'.meme-poste [data-id="{seconde}"]').click()
    autre = telephone.locator(f'#fenetre .fiche[data-id="{seconde}"]')
    expect(autre.locator(".meme-poste h3")).to_have_text("Tu as déjà une candidature pour ce poste")
    expect(autre.locator(f'.meme-poste [data-id="{premiere}"]')).to_be_visible()


def test_un_poste_republie_mot_pour_mot_se_lit_sur_la_fiche(telephone, offre):
    from veille.collectors.base import ingerer
    from veille.models import Offre

    offre_id = offre("interessante", titre="Testeur republié inventé", employeur="Republié Exemple")
    ingerer([Offre(titre="Testeur republié inventé", employeur="Republié Exemple", lieu="Bourg-Exemple",
                   url="https://exemple.invalid/file/republiee", source="rss:voisin")], "rss:voisin")
    telephone.evaluate("id => ouvrirFiche(id)", offre_id)
    mention = telephone.locator("#fenetre .meme-poste li")
    expect(mention).to_contain_text("Voisin, le ")
    expect(mention.locator("a")).to_have_attribute("href", "https://exemple.invalid/file/republiee")
