"""Ce que dit la console après un geste, et ce qu'elle garde de la saisie (`veille-emploi#66`).

Même forme que `test_parcours_candidature.py`, dont ce fichier reprend les offres inventées et
la page au téléphone.
"""

from __future__ import annotations

from playwright.sync_api import expect

from .test_parcours_candidature import (  # noqa: F401 (des fixtures)
    _carte,
    _ouvrir,
    console_attendue,
    parcours,
    telephone,
)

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
