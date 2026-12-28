"""Ce que dit la console après un geste, et ce qu'elle garde de la saisie (`veille-emploi#66`).

Même forme que `test_parcours_candidature.py`, dont ce fichier reprend les offres inventées et
la page au téléphone.
"""

from __future__ import annotations

from playwright.sync_api import expect

from .test_cibles_tactiles import DOIGT
from .test_parcours_candidature import (  # noqa: F401 (des fixtures)
    _carte,
    _inventer,
    _ouvrir,
    console_attendue,
    parcours,
    telephone,
)

# Pas `parcours` : la fixture de ce nom compte les offres de sa source.
SOURCE = "gestes"
# L'élément que rencontre un doigt posé au milieu du message : lui, ou ce qui le couvre.
TOUCHE = """m => { const b = m.getBoundingClientRect();
    return m.contains(document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2)); }"""


def test_un_message_se_lit_par_dessus_la_fenetre(telephone, parcours):  # noqa: F811
    """« Écarter » sans motif : le message n'est ni sous le voile, ni inerte."""
    _ouvrir(telephone, parcours["url"])
    _carte(telephone, parcours["temoin"]).locator('[data-action="non"]').click()
    fenetre = telephone.locator("#fenetre")
    fenetre.get_by_role("button", name="Écarter", exact=True).click()
    erreur = telephone.locator(".message.erreur")
    expect(erreur).to_have_text("Un motif est nécessaire.")
    assert erreur.evaluate(TOUCHE)


def test_un_message_reste_lisible_quand_la_fenetre_se_ferme(telephone, parcours):  # noqa: F811
    """Émis fenêtre ouverte, puis fenêtre fermée : il ne disparaît pas avec elle."""
    _ouvrir(telephone, parcours["url"])
    _carte(telephone, parcours["temoin"]).locator('[data-action="non"]').click()
    fenetre = telephone.locator("#fenetre")
    fenetre.get_by_role("button", name="Écarter", exact=True).click()
    fenetre.get_by_role("button", name="Annuler", exact=True).click()
    expect(fenetre).to_be_hidden()
    erreur = telephone.locator(".message.erreur")
    expect(erreur).to_be_visible()
    assert erreur.evaluate(TOUCHE)


def test_un_seuil_vide_est_refuse(telephone, parcours):  # noqa: F811
    """Le champ vidé ne vaut pas 0 : rien ne part, l'ancien seuil reste. Un 0 saisi reste permis."""
    from veille import reglages

    avant = reglages.lire_seuil()
    demandes: list[str] = []
    telephone.on("request", lambda r: demandes.append(r.url) if "/reglages/seuil" in r.url else None)
    _ouvrir(telephone, parcours["url"])
    telephone.click('.onglet[data-vue="plus"]')
    telephone.click('.lien-plus[data-vue="reglages"]')
    telephone.fill("#seuil", "")
    telephone.click("#btn-seuil")
    expect(telephone.locator(".message.erreur")).to_have_text(
        "Donne un seuil entre 0 et 200. L'ancien reste en place.")
    assert demandes == []
    assert reglages.lire_seuil() == avant
    try:
        telephone.fill("#seuil", "0")
        telephone.click("#btn-seuil")
        expect(telephone.locator(".message", has_text="Seuil réglé sur 0.")).to_be_visible()
        assert reglages.lire_seuil() == 0
    finally:
        reglages.ecrire_seuil(avant)


def test_annuler_un_non_en_un_toucher(telephone, parcours):  # noqa: F811
    from veille import db

    (offre_id,) = _inventer(["Offre inventée, écartée par erreur"], "annuler", "nouveau", SOURCE)
    motif = db.lire_offre(offre_id)["motif_ecartement"]
    _ouvrir(telephone, parcours["url"])
    _carte(telephone, offre_id).locator('[data-action="non"]').click()
    fenetre = telephone.locator("#fenetre")
    fenetre.locator("textarea").fill("motif inventé")
    fenetre.get_by_role("button", name="Écarter", exact=True).click()
    expect(fenetre).to_be_hidden()
    assert db.lire_offre(offre_id)["statut"] == "ecartee"

    geste = telephone.locator(".message.action")
    expect(geste).to_contain_text("Offre écartée.")
    annuler = geste.get_by_role("button", name="Annuler")
    # Encore là cinq secondes après, et assez grand pour un doigt.
    telephone.wait_for_timeout(5000)
    assert annuler.bounding_box()["height"] >= DOIGT
    annuler.click()
    expect(_carte(telephone, offre_id)).to_be_visible()
    offre = db.lire_offre(offre_id)
    assert (offre["statut"], offre["motif_ecartement"]) == ("nouveau", motif)


def test_annuler_depuis_la_fiche_la_rouvre_sur_l_etat_d_avant(telephone, parcours):  # noqa: F811
    from veille import db

    (offre_id,) = _inventer(["Offre inventée, remise à plus tard"], "annuler-fiche", "nouveau",
                             SOURCE)
    _ouvrir(telephone, parcours["url"])
    _carte(telephone, offre_id).locator(".offre-titre").click()
    fiche = telephone.locator(f'#fenetre .fiche[data-id="{offre_id}"]')
    fiche.locator('[data-action="plus-tard"]').click()
    expect(fiche.locator(".etat-fiche")).to_have_text("Plus tard")
    telephone.locator(".message.action").get_by_role("button", name="Annuler").click()
    expect(fiche.locator(".etat-fiche")).to_have_text("À voir")
    assert db.lire_offre(offre_id)["statut"] == "nouveau"


def test_un_seul_annuler_a_la_fois(telephone, parcours):  # noqa: F811
    """Le message d'un geste prend la place de celui du geste d'avant."""
    ids = _inventer(["Première offre à deux gestes", "Seconde offre à deux gestes"], "deux", "nouveau",
                    SOURCE)
    _ouvrir(telephone, parcours["url"])
    for offre_id in ids:
        _carte(telephone, offre_id).locator('[data-action="plus-tard"]').click()
        expect(_carte(telephone, offre_id)).to_have_count(0)
    expect(telephone.locator(".message.action")).to_have_count(1)
    telephone.locator(".message.action button").click()
    expect(_carte(telephone, ids[1])).to_be_visible()
    expect(_carte(telephone, ids[0])).to_have_count(0)
