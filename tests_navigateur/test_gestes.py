"""Ce que dit la console après un geste, et ce qu'elle garde de la saisie (`veille-emploi#66`).

Même forme que `test_parcours_candidature.py`, dont ce fichier reprend les offres inventées et
la page au téléphone.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from .test_cibles_tactiles import DOIGT
from .test_parcours_candidature import (  # noqa: F401 (des fixtures)
    _carte,
    _dossier,
    _etape,
    _inventer,
    _ouvrir,
    _simuler_preparation,
    console_attendue,
    parcours,
    telephone,
)

# Pas `parcours` : la fixture de ce nom compte les offres de sa source.
SOURCE = "gestes"
# L'élément que rencontre un doigt posé au milieu du message : lui, ou ce qui le couvre.
TOUCHE = """m => { const b = m.getBoundingClientRect();
    return m.contains(document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2)); }"""


@pytest.fixture(scope="module", autouse=True)
def _rendre_la_file(parcours):  # noqa: F811
    """Les offres de ce fichier s'en vont avec lui : la file, qui montre ses cartes par lots,
    repousserait celles des fichiers suivants."""
    yield
    from veille import db

    with db.connexion() as cx:
        cx.execute("DELETE FROM evenements WHERE offre_id IN (SELECT id FROM offres WHERE source = ?)",
                   (SOURCE,))
        cx.execute("DELETE FROM offres WHERE source = ?", (SOURCE,))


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
    fenetre.get_by_role("button", name="Fermer", exact=True).click()
    expect(fenetre).to_be_hidden()
    erreur = telephone.locator(".message.erreur")
    expect(erreur).to_be_visible()
    assert erreur.evaluate(TOUCHE)


def test_mes_chiffres_se_tiennent_dans_reglages(telephone, parcours):  # noqa: F811
    """Un chiffre s'ajoute, se corrige, se confirme quand il a vieilli, puis se retire."""
    from dataclasses import replace

    from veille import chiffres

    chiffres._ecrire([])
    _ouvrir(telephone, parcours["url"])
    telephone.evaluate("afficherVue('reglages')")
    liste = telephone.locator("#liste-chiffres")
    liste.locator("summary", has_text="Ajouter un chiffre").click()
    ajout = liste.locator("form").last
    ajout.get_by_label("Le fait").fill("Récits <b>suivis</b>")
    ajout.get_by_label("Sa valeur").fill("95")
    ajout.get_by_label("Il évolue encore").check()
    ajout.get_by_role("button", name="Enregistrer").click()
    ligne = liste.locator(".ligne-chiffre")
    expect(ligne).to_contain_text("Récits <b>suivis</b> : 95")
    expect(ligne).to_contain_text("Confirmé le")

    chiffres._ecrire([replace(c, confirme_le="2020-01-01") for c in chiffres.lister()])
    telephone.evaluate("chargerChiffres()")
    expect(ligne).to_contain_text("à revoir")
    ligne.get_by_role("button", name="Toujours vrai").click()
    expect(ligne).not_to_contain_text("à revoir")
    ligne.locator("summary", has_text="Corriger").click()
    ligne.get_by_label("Sa valeur").fill("120")
    ligne.get_by_role("button", name="Enregistrer").click()
    expect(ligne).to_contain_text(": 120")
    telephone.once("dialog", lambda d: d.accept())
    ligne.get_by_role("button", name="Retirer").click()
    expect(ligne).to_have_count(0)
    assert chiffres.lister() == []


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


def test_annuler_se_retente_quand_le_reseau_manque(  # noqa: F811
        telephone, parcours, console_attendue):
    from veille import db

    console_attendue.append("ERR_INTERNET_DISCONNECTED")
    (offre_id,) = _inventer(["Offre inventée, sans réseau"], "hors-ligne", "nouveau", SOURCE)
    _ouvrir(telephone, parcours["url"])
    _carte(telephone, offre_id).locator('[data-action="plus-tard"]').click()
    annulation = f"**/api/offres/{offre_id}/statut/annuler"
    telephone.route(annulation, lambda route: route.abort("internetdisconnected"))
    telephone.locator(".message.action button").click()
    geste = telephone.locator(".message.action")
    expect(geste).to_contain_text("La console n'a pas pu être jointe")
    telephone.unroute(annulation)
    geste.get_by_role("button", name="Annuler").click()
    expect(_carte(telephone, offre_id)).to_be_visible()
    assert db.lire_offre(offre_id)["statut"] == "nouveau"


# --------------------------------------------------------------------------
# Les brouillons
# --------------------------------------------------------------------------

BROUILLONS = "Object.keys(localStorage).filter(c => c.startsWith('veille:brouillon:'))"


def _ouvrir_notes(page, offre_id: int):
    """Les notes de la fiche, ouverte par « Candidatures »."""
    page.click('.onglet[data-vue="candidatures"]')
    page.locator(f'.ligne-candidature[data-id="{offre_id}"]').click()
    fiche = page.locator(f'#fenetre .fiche[data-id="{offre_id}"]')
    expect(fiche).to_be_visible()
    return fiche


def test_une_note_survit_au_retour_et_part_une_fois_enregistree(telephone, parcours):  # noqa: F811
    from veille import db

    (offre_id,) = _inventer(["Offre inventée à noter"], "notes", "interessante", SOURCE)
    db.maj_champs(offre_id, notes="Note enregistrée")
    _ouvrir(telephone, parcours["url"])
    fiche = _ouvrir_notes(telephone, offre_id)
    fiche.locator("summary", has_text="Notes").click()
    fiche.locator("textarea").fill("Note inventée, pas finie")
    telephone.go_back()
    expect(telephone.locator("#fenetre")).to_be_hidden()

    # Le volet s'ouvre de lui-même sur la saisie retrouvée, même après un rechargement.
    telephone.reload()
    fiche = _ouvrir_notes(telephone, offre_id)
    expect(fiche.locator("textarea")).to_be_visible()
    expect(fiche.locator("textarea")).to_have_value("Note inventée, pas finie")
    expect(fiche.locator(".avis-brouillon")).to_contain_text("Pas encore enregistré")
    assert db.lire_offre(offre_id)["notes"] == "Note enregistrée"

    fiche.locator('[data-action="notes"]').click()
    expect(fiche.locator(".avis-brouillon")).to_have_count(0)
    expect(fiche.locator("textarea")).to_have_value("Note inventée, pas finie")
    assert db.lire_offre(offre_id)["notes"] == "Note inventée, pas finie"
    assert telephone.evaluate(BROUILLONS) == []


def test_un_brouillon_se_rejette(telephone, parcours):  # noqa: F811
    """Une note vidée est aussi une saisie ; « Revenir au texte enregistré » rend l'ancienne."""
    from veille import db

    (offre_id,) = _inventer(["Offre inventée à la note vidée"], "rejet", "interessante", SOURCE)
    db.maj_champs(offre_id, notes="Ligne une\r\nLigne deux")
    _ouvrir(telephone, parcours["url"])
    fiche = _ouvrir_notes(telephone, offre_id)
    expect(fiche.locator(".avis-brouillon")).to_have_count(0)
    fiche.locator("summary", has_text="Notes").click()
    fiche.locator("textarea").fill("")
    telephone.go_back()
    fiche = _ouvrir_notes(telephone, offre_id)
    expect(fiche.locator("textarea")).to_have_value("")
    fiche.get_by_role("button", name="Revenir au texte enregistré").click()
    expect(fiche.locator("textarea")).to_have_value("Ligne une\nLigne deux")
    assert telephone.evaluate(BROUILLONS) == []


def _retenir_l_enregistrement(page, offre_id: int) -> list:
    """Le réseau est lent : chaque écriture sur l'offre attend, dans la liste, son `fallback`."""
    attente: list = []
    page.route(f"**/api/offres/{offre_id}", lambda route: attente.append(route)
               if route.request.method == "POST" else route.fallback())
    return attente


def test_ce_qui_se_tape_pendant_l_envoi_reste(telephone, parcours):  # noqa: F811
    """Le réseau est lent, la frappe continue : la suite n'est ni effacée, ni donnée pour partie."""
    from veille import db

    (offre_id,) = _inventer(["Offre inventée au réseau lent"], "lent", "interessante", SOURCE)
    attente = _retenir_l_enregistrement(telephone, offre_id)
    _ouvrir(telephone, parcours["url"])
    fiche = _ouvrir_notes(telephone, offre_id)
    fiche.locator("summary", has_text="Notes").click()
    fiche.locator("textarea").fill("Début inventé")
    with telephone.expect_request(f"**/api/offres/{offre_id}"):
        fiche.locator('[data-action="notes"]').click()
    fiche.locator("textarea").fill("Début inventé, et la suite")
    attente[0].fallback()
    expect(telephone.locator(".message", has_text="Notes enregistrées.")).to_be_visible()
    expect(fiche.locator("textarea")).to_have_value("Début inventé, et la suite")
    assert db.lire_offre(offre_id)["notes"] == "Début inventé"
    telephone.go_back()
    fiche = _ouvrir_notes(telephone, offre_id)
    expect(fiche.locator("textarea")).to_have_value("Début inventé, et la suite")
    # Le texte enregistré est celui dont la saisie est partie : rien n'a changé ailleurs.
    expect(fiche.locator(".avis-brouillon")).not_to_contain_text("a changé")


def test_revenir_au_texte_d_avant_pendant_l_envoi_reste_une_saisie(telephone, parcours):  # noqa: F811
    """« B » part, « A », la note d'avant, est retapée : enregistrée, « B » ne la remplace pas."""
    from veille import db

    (offre_id,) = _inventer(["Offre inventée au repentir"], "repentir", "interessante", SOURCE)
    db.maj_champs(offre_id, notes="A")
    attente = _retenir_l_enregistrement(telephone, offre_id)
    _ouvrir(telephone, parcours["url"])
    fiche = _ouvrir_notes(telephone, offre_id)
    fiche.locator("summary", has_text="Notes").click()
    fiche.locator("textarea").fill("B")
    with telephone.expect_request(f"**/api/offres/{offre_id}"):
        fiche.locator('[data-action="notes"]').click()
    fiche.locator("textarea").fill("A")
    attente[0].fallback()
    expect(telephone.locator(".message", has_text="Notes enregistrées.")).to_be_visible()
    telephone.go_back()
    fiche = _ouvrir_notes(telephone, offre_id)
    expect(fiche.locator("textarea")).to_have_value("A")
    assert db.lire_offre(offre_id)["notes"] == "B"


def test_une_note_changee_ailleurs_se_voit_avant_d_etre_remplacee(  # noqa: F811
        telephone, parcours):
    from veille import db

    (offre_id,) = _inventer(["Offre inventée à deux appareils"], "ailleurs", "interessante", SOURCE)
    _ouvrir(telephone, parcours["url"])
    fiche = _ouvrir_notes(telephone, offre_id)
    fiche.locator("summary", has_text="Notes").click()
    fiche.locator("textarea").fill("Saisie du téléphone")
    telephone.go_back()
    db.maj_champs(offre_id, notes="Note <b>du poste</b>")
    fiche = _ouvrir_notes(telephone, offre_id)
    expect(fiche.locator("textarea")).to_have_value("Saisie du téléphone")
    expect(fiche.locator(".avis-brouillon")).to_contain_text("a changé depuis")
    expect(fiche.locator(".texte-enregistre")).to_have_text("Note <b>du poste</b>")


def test_dans_le_detail_la_reference_suit_l_enregistrement(telephone, parcours):  # noqa: F811
    """« A », « B » enregistrée, puis « A » retapée : cette dernière est bien une saisie à garder."""
    from veille import db

    (offre_id,) = _inventer(["Offre inventée au détail"], "detail", "interessante", SOURCE)
    db.maj_champs(offre_id, notes="A")
    _ouvrir(telephone, parcours["url"])
    fiche = _ouvrir_notes(telephone, offre_id)
    fiche.locator("summary", has_text="Autres actions").click()
    fiche.get_by_role("button", name="Texte, exigences").click()
    telephone.fill("#notes", "B")
    telephone.click("#enregistrer-notes")
    expect(telephone.locator(".message", has_text="Notes enregistrées.")).to_be_visible()
    assert telephone.evaluate(BROUILLONS) == []
    telephone.fill("#notes", "A")
    assert telephone.evaluate(BROUILLONS) == [f"veille:brouillon:notes:{offre_id}"]
    telephone.fill("#notes", "B")
    assert telephone.evaluate(BROUILLONS) == []


def test_un_texte_colle_survit_a_une_session_expiree(  # noqa: F811
        telephone, parcours, console_attendue):
    """La session tombe pendant « Préparer avec ce texte » : reconnecté, on retrouve le texte."""
    from veille import auth, db

    console_attendue.append("401")
    (offre_id,) = _inventer(["Offre inventée au texte collé"], "colle", "interessante", SOURCE)
    texte = "Texte inventé de l'annonce, collé à la main. " * 20
    etape = {"etape": "texte", "message": "Raison inventée.", "url": "", "avertissements": []}
    telephone.route(f"**/api/offres/{offre_id}/preparer", lambda route: route.fulfill(
        json=etape) if "texte" not in route.request.post_data else route.fallback())
    _ouvrir(telephone, parcours["url"])
    fiche = _ouvrir_notes(telephone, offre_id)
    fiche.locator('[data-action="preparer"]').click()
    telephone.fill("#texte-etape", texte)
    telephone.context.clear_cookies()
    telephone.click("#btn-preparer-texte")
    telephone.wait_for_url("**/connexion")
    assert db.lire_offre(offre_id)["description"] != texte

    telephone.context.add_cookies([{"name": auth.nom_cookie(), "url": parcours["url"],
                                    "value": auth.ouvrir_session("Téléphone")}])
    _ouvrir(telephone, parcours["url"])
    fiche = _ouvrir_notes(telephone, offre_id)
    fiche.locator('[data-action="preparer"]').click()
    expect(telephone.locator("#texte-etape")).to_have_value(texte)

    # Enregistré avec l'offre, il n'est plus un brouillon.
    telephone.unroute(f"**/api/offres/{offre_id}/preparer")
    telephone.route(f"**/api/offres/{offre_id}/preparer", lambda route: route.fulfill(
        json={**etape, "etape": "echec"}))
    telephone.click("#btn-preparer-texte")
    expect(telephone.locator("#fenetre h2")).to_have_text("La génération a échoué")
    assert telephone.evaluate(BROUILLONS) == []


def test_se_deconnecter_efface_les_brouillons(telephone, parcours):  # noqa: F811
    _ouvrir(telephone, parcours["url"])
    telephone.evaluate("""() => { localStorage.setItem('veille:brouillon:notes:1', 'note inventée');
        localStorage.setItem('veille-lettre-1', '["lettre inventée"]'); }""")
    telephone.click('.onglet[data-vue="plus"]')
    telephone.click('.lien-plus[data-vue="reglages"]')
    telephone.get_by_role("button", name="Quitter").click()
    telephone.wait_for_url("**/connexion")
    # Reste la visite de la file : des numéros d'offre et une heure, rien de ce qui a été saisi.
    assert telephone.evaluate("""Object.keys(localStorage)
        .filter(c => c.startsWith('veille') && c !== 'veille:file-vue')""") == []


# --------------------------------------------------------------------------
# « Dossier incomplet »
# --------------------------------------------------------------------------


def test_un_dossier_incomplet_se_dit_et_se_complete_par_la_langue(telephone, parcours):  # noqa: F811
    """Un dossier sans paquet : la file, « Candidatures » et la fiche disent « incomplet ». La
    langue choisie s'enregistre, puis le dossier se régénère. L'envoi reste offert."""
    from veille import db, dossier

    (offre_id,) = _inventer(["Offre inventée sans langue"], "incomplet", "interessante", SOURCE)
    sans_paquet = dossier.CHEMIN_DOSSIERS / "dossier-sans-paquet"
    sans_paquet.mkdir(parents=True)
    db.maj_champs(offre_id, dossier_chemin=str(sans_paquet))
    corps = _simuler_preparation(telephone, offre_id, [
        _etape("pret", dossier=_dossier(incomplet=True, langue=True)),
        _etape("pret", genere=True, dossier=_dossier(choisie="en")),
        _etape("pret", genere=True, dossier=_dossier(choisie="fr")),
    ])
    _ouvrir(telephone, parcours["url"])
    expect(telephone.locator(f'.ligne-a-finir[data-id="{offre_id}"] .raison')).to_have_text(
        "Dossier incomplet")
    telephone.click('.onglet[data-vue="candidatures"]')
    expect(telephone.locator(f'.ligne-candidature[data-id="{offre_id}"] .repere')).to_have_text(
        "dossier incomplet")
    fiche = _ouvrir_notes(telephone, offre_id)
    fiche.get_by_role("button", name="Dossier incomplet ›").click()
    fenetre = telephone.locator("#fenetre")
    expect(fenetre.locator("h2")).to_have_text("Dossier incomplet")
    expect(fenetre.get_by_role("button", name="Je l'ai envoyée")).to_be_enabled()
    fenetre.get_by_role("button", name="Anglais").click()
    expect(fenetre.locator("h2")).to_have_text("Dossier prêt")
    expect(fenetre.locator(".choix-langue")).to_have_count(0)
    assert db.lire_offre(offre_id)["langue_choisie"] == "en"
    assert corps == [{}, {"regenerer": True}]

    # Touchée par erreur, elle se change en régénérant.
    fenetre.locator("#autres-actions summary").click()
    fenetre.get_by_role("button", name="Régénérer le dossier").click()
    expect(fenetre.locator(".choix-langue button")).to_have_text(["Français"])
    fenetre.get_by_role("button", name="Français").click()
    expect(fenetre.locator(".choix-langue")).to_have_count(0)
    assert db.lire_offre(offre_id)["langue_choisie"] == "fr"
    assert corps == [{}, {"regenerer": True}, {"regenerer": True}]


@pytest.mark.parametrize("statut, dit", [("refus", "Refus noté."), ("accepte", "Acceptation notée.")])
def test_une_reponse_dit_son_geste_sans_couvrir_fermer(  # noqa: F811
        telephone, parcours, statut, dit):
    """Le message nomme le geste et, au bas de la fiche, « Fermer » se touche pendant qu'il est là."""
    (offre_id,) = _inventer([f"Offre inventée, réponse {statut}"], f"reponse-{statut}",
                            "candidature_envoyee", SOURCE)
    _ouvrir(telephone, parcours["url"], f"/?offre={offre_id}")
    fiche = telephone.locator(f'#fenetre .fiche[data-id="{offre_id}"]')
    fiche.locator(f'[data-action="reponse"][data-statut="{statut}"]').click()
    expect(telephone.locator(".message.action")).to_contain_text(dit)
    expect(fiche.locator('[data-action="reponse"]')).to_have_count(0)
    # Un écran bas, où la fiche défile : sans défiler, « Fermer » ne descend pas sous le message.
    telephone.set_viewport_size({"width": 390, "height": 420})
    fenetre = telephone.locator("#fenetre")
    assert fenetre.evaluate("f => { f.scrollTop = f.scrollHeight; return f.scrollTop; }") > 0
    fermer = fenetre.get_by_role("button", name="Fermer", exact=True)
    bas = fermer.bounding_box()
    assert telephone.locator(".message.action").bounding_box()["y"] >= bas["y"] + bas["height"]
    fermer.click()
    expect(fenetre).to_be_hidden()
