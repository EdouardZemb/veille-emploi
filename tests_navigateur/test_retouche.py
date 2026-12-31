"""« Modifier la lettre » dans un vrai Chromium, au téléphone : la vraie route, un vrai dossier.

Le PDF n'est pas regardé ici (`tests/test_retouche.py`) : le job du navigateur peut ne pas avoir
WeasyPrint, et le texte s'enregistre de toute façon.
"""

from __future__ import annotations

import itertools
import re
import sys
from pathlib import Path

import pytest
from playwright.sync_api import expect

from .test_cibles_tactiles import DOIGT, TELEPHONE

# Sans CV, et sans PDF là où WeasyPrint manque, le dossier de ces tests peut être incomplet.
ECRAN_DU_DOSSIER = re.compile(r"Dossier (prêt|incomplet)|Lettre à compléter")
LETTRE = """Camille Exemple

Madame, Monsieur,

<!-- Note du gabarit, inventée. -->

Je postule auprès de [[contact - A COMPLETER]], par une phrase inventée assez longue pour tenir sur plusieurs lignes au téléphone.

Au revoir, [[ta ville]].

---

Pour toi, pas pour le recruteur : note interne inventée.
"""
_NUMEROS = itertools.count(1)


@pytest.fixture
def dossier_invente(serveur, monkeypatch):
    """Une offre « Je postule » neuve, son dossier et sa lettre sur le disque. L'exemple est désigné :
    sans configuration, la console refuse d'écrire une lettre."""
    from veille import db, dossier
    from veille.models import Offre

    monkeypatch.setenv("VEILLE_CONFIG", str(Path(__file__).resolve().parent.parent / "exemple"))
    n = next(_NUMEROS)
    offre_id, _ = db.enregistrer_offre(Offre(
        titre=f"Lettre inventée à retoucher {n}", employeur=f"Employeur inventé {n}",
        lieu="Lieu inventé", description="Texte inventé.",
        url=f"https://exemple.invalid/retouche/{n}", source="retouche"))
    repertoire = dossier.CHEMIN_DOSSIERS / f"retouche-{n}"
    repertoire.mkdir(parents=True)
    (repertoire / "lettre-de-motivation.md").write_text(LETTRE, encoding="utf-8")
    db.changer_statut(offre_id, "interessante")
    db.maj_champs(offre_id, dossier_chemin=str(repertoire))
    return offre_id, repertoire / "lettre-de-motivation.md"


def _editer(page, offre_id: int):
    """La fiche, « Dossier prêt › », puis « Modifier » ; rend les paragraphes."""
    page.evaluate("id => ouvrirFiche(id)", offre_id)
    fenetre = page.locator("#fenetre")
    fenetre.get_by_role("button", name=ECRAN_DU_DOSSIER).click()
    fenetre.locator("#btn-modifier-lettre").click()
    expect(fenetre.locator("h2")).to_have_text("Modifier la lettre")
    return fenetre.locator(".paragraphes-lettre textarea")


def _bouton(page, nom: str):
    return page.locator("#fenetre").get_by_role("button", name=nom, exact=True)


def test_un_marqueur_se_touche_se_remplace_et_s_enregistre(telephone, dossier_invente):
    offre_id, lettre = dossier_invente
    zones = _editer(telephone, offre_id)
    expect(zones).to_have_count(4)
    assert "Note" not in "".join(z.input_value() for z in zones.all())
    _bouton(telephone, "À compléter (2)").click()
    telephone.keyboard.type("Dominique Inventé")
    expect(_bouton(telephone, "À compléter (1)")).to_be_visible()
    # Une ligne vide commence un paragraphe ; une zone vidée en retire un.
    zones.nth(0).fill("Camille Exemple\n\nUne ligne de plus")
    zones.nth(1).fill("")
    _bouton(telephone, "Enregistrer").click()
    expect(telephone.locator("#fenetre h2")).to_have_text(ECRAN_DU_DOSSIER)
    assert lettre.read_text(encoding="utf-8").split("\n\n") == [
        "Camille Exemple", "Une ligne de plus",
        "Je postule auprès de Dominique Inventé, par une phrase inventée assez longue pour tenir "
        "sur plusieurs lignes au téléphone.", "Au revoir, [[ta ville]].",
    ]
    assert telephone.evaluate("id => localStorage.getItem(cleBrouillon(id))", offre_id) is None


def test_un_texte_non_enregistre_survit_a_l_application_rechargee(telephone, dossier_invente):
    offre_id, lettre = dossier_invente
    _editer(telephone, offre_id).nth(1).fill("Bonjour,")
    telephone.reload()
    expect(telephone.locator("#contenu-a-faire")).not_to_be_empty()
    zones = _editer(telephone, offre_id)
    expect(zones.nth(1)).to_have_value("Bonjour,")
    expect(telephone.locator("#fenetre")).to_contain_text("pas encore enregistré")
    assert lettre.read_text(encoding="utf-8") == LETTRE
    _bouton(telephone, "Repartir de la lettre enregistrée").click()
    expect(zones.nth(1)).to_have_value("Madame, Monsieur,")
    _bouton(telephone, "Revenir au dossier").click()
    expect(telephone.locator("#fenetre h2")).to_have_text(ECRAN_DU_DOSSIER)
    expect(_editer(telephone, offre_id).nth(1)).to_have_value("Madame, Monsieur,")
    expect(_bouton(telephone, "Repartir de la lettre enregistrée")).to_have_count(0)


def test_un_enregistrement_en_echec_garde_le_texte(telephone, dossier_invente, console_attendue):
    console_attendue.append("500 (Internal Server Error)")
    offre_id, _ = dossier_invente
    telephone.route(f"**/api/offres/{offre_id}/lettre", lambda route: (
        route.fulfill(status=500, body="panne inventée") if route.request.method == "POST"
        else route.continue_()))
    zones = _editer(telephone, offre_id)
    zones.nth(1).fill("Bonjour,")
    _bouton(telephone, "Enregistrer").click()
    expect(_bouton(telephone, "Enregistrer")).to_be_enabled()
    expect(zones.nth(1)).to_have_value("Bonjour,")
    assert "Bonjour," in telephone.evaluate("id => lireBrouillon(id).paragraphes", offre_id)


def test_l_editeur_tient_dans_l_ecran_et_montre_tout_le_texte(telephone, dossier_invente):
    offre_id, _ = dossier_invente
    zones = _editer(telephone, offre_id)
    zones.nth(1).fill("Motinventésansespace" * 12 + "\n" * 6 + "fin")
    for zone in zones.all():
        assert zone.evaluate("z => z.scrollHeight <= z.clientHeight"), "du texte est caché"
    hauteurs = telephone.locator("#fenetre").locator("button, textarea").evaluate_all(
        "es => es.filter(e => e.getClientRects().length).map(e => e.getBoundingClientRect().height)")
    assert min(hauteurs) >= DOIGT
    assert telephone.evaluate("document.documentElement.scrollWidth") <= TELEPHONE["viewport"]["width"]
    assert telephone.eval_on_selector("#fenetre", "f => f.scrollWidth <= f.clientWidth")


@pytest.mark.parametrize("pdf", ["rendu", "impossible"])
def test_regenerer_une_lettre_retouchee_le_dit(telephone, dossier_invente, monkeypatch, pdf):
    """Sans PDF, le dossier n'a pas de zip et le bouton prend sa place : il prévient aussi."""
    if pdf == "impossible":
        monkeypatch.setitem(sys.modules, "weasyprint", None)
    offre_id, lettre = dossier_invente
    _editer(telephone, offre_id).nth(1).fill("Bonjour,")
    _bouton(telephone, "Enregistrer").click()
    fenetre = telephone.locator("#fenetre")
    expect(fenetre.locator("h2")).to_have_text(ECRAN_DU_DOSSIER)
    # Le job « navigateur » de la CI n'a pas WeasyPrint : « rendu » n'y a pas de zip non plus.
    if fenetre.locator("#autres-actions").count():
        fenetre.locator("#autres-actions summary").click()
    fenetre.locator("#btn-regenerer, #btn-regenerer-pret").click()
    expect(fenetre).to_contain_text("régénérer la refait sans tes retouches")
    expect(_bouton(telephone, "Régénérer maintenant")).to_be_visible()
    assert "Bonjour," in lettre.read_text(encoding="utf-8")


def test_un_paragraphe_se_deplace_s_ajoute_et_s_enleve(telephone, dossier_invente):
    offre_id, lettre = dossier_invente
    zones = _editer(telephone, offre_id)
    zones.nth(1).fill("B")
    zones.nth(0).fill("A")
    zones.nth(2).fill("C")
    _bouton(telephone, "Monter").click()
    assert [z.input_value() for z in zones.all()][:3] == ["A", "C", "B"]
    _bouton(telephone, "Descendre").click()
    _bouton(telephone, "Descendre").click()
    _bouton(telephone, "Descendre").click()
    assert [z.input_value() for z in zones.all()] == ["A", "B", "Au revoir, [[ta ville]].", "C"]
    _bouton(telephone, "Ajouter").click()
    telephone.keyboard.type("D")
    zones.nth(2).click()
    _bouton(telephone, "Enlever").click()
    expect(telephone.locator("#btn-passage")).to_be_hidden()
    attendu = ["A", "B", "C", "D"]
    assert [z.input_value() for z in zones.all()] == attendu
    assert telephone.evaluate("id => lireBrouillon(id).paragraphes", offre_id) == attendu
    for hauteur in telephone.locator(".outils-paragraphe button").evaluate_all(
            "es => es.map(e => e.getBoundingClientRect().height)"):
        assert hauteur >= DOIGT
    _bouton(telephone, "Enregistrer").click()
    expect(telephone.locator("#fenetre h2")).to_have_text(ECRAN_DU_DOSSIER)
    assert lettre.read_text(encoding="utf-8") == "A\n\nB\n\nC\n\nD"


def test_la_derniere_zone_enlevee_se_vide(telephone, dossier_invente):
    offre_id, _ = dossier_invente
    zones = _editer(telephone, offre_id)
    zones.nth(0).click()
    for _ in range(4):
        _bouton(telephone, "Enlever").click()
    expect(zones).to_have_count(1)
    expect(zones).to_have_value("")


def test_une_version_d_avant_se_lit_et_se_reprend(telephone, dossier_invente):
    offre_id, lettre = dossier_invente
    _editer(telephone, offre_id).nth(1).fill("Bonjour,")
    _bouton(telephone, "Enregistrer").click()
    _bouton(telephone, "Modifier").click()
    _bouton(telephone, "Versions d'avant").click()
    version = telephone.locator("#versions-lettre details")
    expect(version).to_have_count(1)
    version.locator("summary").click()
    expect(version).to_contain_text("Madame, Monsieur,")
    version.get_by_role("button", name="Reprendre cette version").click()
    zones = telephone.locator(".paragraphes-lettre textarea")
    expect(zones.nth(1)).to_have_value("Madame, Monsieur,")
    expect(telephone.locator("#fenetre")).to_contain_text("est reprise ici")
    # Rien n'est écrit avant « Enregistrer ».
    assert "Bonjour," in lettre.read_text(encoding="utf-8")
    _bouton(telephone, "Enregistrer").click()
    expect(telephone.locator("#fenetre h2")).to_have_text(ECRAN_DU_DOSSIER)
    assert "Madame, Monsieur," in lettre.read_text(encoding="utf-8")


CHANGEE = "La lettre du dossier a changé"


def test_une_lettre_changee_entre_temps_laisse_choisir(telephone, dossier_invente, console_attendue):
    offre_id, lettre = dossier_invente
    zones = _editer(telephone, offre_id)
    zones.nth(1).fill("Bonjour,")
    lettre.write_text("Une autre lettre inventée.", encoding="utf-8")
    console_attendue.append("409")
    _bouton(telephone, "Enregistrer").click()
    expect(telephone.locator("#fenetre")).to_contain_text(CHANGEE)
    expect(zones.nth(1)).to_have_value("Bonjour,")
    assert lettre.read_text(encoding="utf-8") == "Une autre lettre inventée."
    # Prévenu, il garde la sienne du même bouton ; l'autre reste dans les versions d'avant.
    _bouton(telephone, "Enregistrer").click()
    expect(telephone.locator("#fenetre h2")).to_have_text(ECRAN_DU_DOSSIER)
    assert "Bonjour," in lettre.read_text(encoding="utf-8")
    _bouton(telephone, "Modifier").click()
    _bouton(telephone, "Versions d'avant").click()
    expect(telephone.locator("#versions-lettre")).to_contain_text("Une autre lettre inventée.")


def test_un_brouillon_d_une_lettre_changee_le_dit_et_se_lache(telephone, dossier_invente):
    offre_id, lettre = dossier_invente
    zones = _editer(telephone, offre_id)
    zones.nth(1).fill("Bonjour,")
    lettre.write_text("Une autre lettre inventée.", encoding="utf-8")
    telephone.reload()
    _editer(telephone, offre_id)
    expect(telephone.locator("#fenetre")).to_contain_text(CHANGEE)
    _bouton(telephone, "Repartir de la lettre enregistrée").click()
    expect(zones).to_have_count(1)
    expect(zones).to_have_value("Une autre lettre inventée.")
    assert telephone.evaluate("id => lireBrouillon(id)", offre_id) is None


def test_rien_ne_se_tape_pendant_l_enregistrement(telephone, dossier_invente, console_attendue):
    """La lettre enregistrée efface le brouillon : une frappe de plus partirait avec lui."""
    console_attendue.append("500 (Internal Server Error)")
    offre_id, _ = dossier_invente
    en_attente = []
    telephone.route(f"**/api/offres/{offre_id}/lettre", lambda route: (
        en_attente.append(route) if route.request.method == "POST" else route.continue_()))
    zones = _editer(telephone, offre_id)
    zones.nth(1).fill("Bonjour,")
    with telephone.expect_request(lambda r: r.method == "POST"):
        _bouton(telephone, "Enregistrer").click()
    telephone.keyboard.type("perdu")
    assert zones.nth(1).evaluate("z => { z.focus(); return document.activeElement === z; }") is False
    expect(zones.nth(1)).to_have_value("Bonjour,")
    en_attente[0].fulfill(status=500, body="panne inventée")
    expect(_bouton(telephone, "Enregistrer")).to_be_enabled()
    assert zones.nth(1).evaluate("z => { z.focus(); return document.activeElement === z; }")


def test_un_brouillon_de_la_premiere_version_de_l_editeur_se_reprend(telephone, dossier_invente):
    offre_id, _ = dossier_invente
    telephone.evaluate("id => localStorage.setItem(`veille-lettre-${id}`, '[\"Bonjour,\"]')", offre_id)
    expect(_editer(telephone, offre_id)).to_have_value("Bonjour,")


def test_le_passage_suivant_se_vise_sans_remonter(telephone, dossier_invente):
    offre_id, lettre = dossier_invente
    lettre.write_text("[[un]] et [[deux]]\n\nMilieu inventé.\n\n[[trois]]", encoding="utf-8")
    zones = _editer(telephone, offre_id)
    choisi = "() => getSelection().toString()"
    passage = telephone.locator("#btn-passage")
    vus = []
    for _ in range(4):
        passage.click()
        vus.append(telephone.evaluate(choisi))
    assert vus == ["[[un]]", "[[deux]]", "[[trois]]", "[[un]]"]
    telephone.keyboard.type("Premier")
    passage.click()
    telephone.keyboard.type("Deuxième")
    expect(zones.nth(0)).to_have_value("Premier et Deuxième")
    expect(passage).to_have_text("À compléter (1)")


def test_le_dossier_dit_qu_une_retouche_attend(telephone, dossier_invente):
    offre_id, _ = dossier_invente
    zones = _editer(telephone, offre_id)
    fenetre = telephone.locator("#fenetre")
    zones.nth(1).fill("Bonjour,")
    _bouton(telephone, "Revenir au dossier").click()
    expect(fenetre).to_contain_text("n'est pas enregistrée")
    _bouton(telephone, "Reprendre ma retouche").click()
    expect(zones.nth(1)).to_have_value("Bonjour,")
    # Ramenée au texte enregistré, elle n'attend plus.
    zones.nth(1).fill("Madame, Monsieur,")
    _bouton(telephone, "Revenir au dossier").click()
    expect(_bouton(telephone, "Modifier")).to_be_visible()
    expect(fenetre).not_to_contain_text("n'est pas enregistrée")
    _editer(telephone, offre_id).nth(1).fill("Bonjour,")
    _bouton(telephone, "Enregistrer").click()
    expect(fenetre.locator("h2")).to_have_text(ECRAN_DU_DOSSIER)
    expect(fenetre).not_to_contain_text("n'est pas enregistrée")


def test_un_paragraphe_en_gras_se_modifie_sans_ses_etoiles(telephone, dossier_invente):
    offre_id, lettre = dossier_invente
    lettre.write_text("**Objet : inventé**\n\nUn **mot** en gras.", encoding="utf-8")
    zones = _editer(telephone, offre_id)
    expect(zones.nth(0)).to_have_value("Objet : inventé")
    expect(zones.nth(1)).to_have_value("Un **mot** en gras.")
    zones.nth(0).fill("Objet : changé\n\nEt sa suite")
    _bouton(telephone, "Enregistrer").click()
    expect(telephone.locator("#fenetre h2")).to_have_text(ECRAN_DU_DOSSIER)
    assert lettre.read_text(encoding="utf-8") == "**Objet : changé**\n\n**Et sa suite**\n\nUn **mot** en gras."


def test_une_version_reprise_garde_a_part_le_texte_non_enregistre(telephone, dossier_invente):
    offre_id, lettre = dossier_invente
    zones = _editer(telephone, offre_id)
    zones.nth(1).fill("Bonjour,")
    _bouton(telephone, "Enregistrer").click()
    expect(telephone.locator("#fenetre h2")).to_have_text(ECRAN_DU_DOSSIER)
    _editer(telephone, offre_id).nth(1).fill("Mon texte pas enregistré")
    _bouton(telephone, "Versions d'avant").click()
    telephone.locator("#versions-lettre summary").click()
    _bouton(telephone, "Reprendre cette version").click()
    expect(zones.nth(1)).to_have_value("Madame, Monsieur,")
    # Il survit aussi à l'application rechargée.
    telephone.reload()
    _editer(telephone, offre_id)
    _bouton(telephone, "Retrouver mon texte").click()
    expect(zones.nth(1)).to_have_value("Mon texte pas enregistré")
    expect(_bouton(telephone, "Retrouver mon texte")).to_have_count(0)
    # « Repartir de la lettre enregistrée » ne le perd pas non plus.
    _bouton(telephone, "Repartir de la lettre enregistrée").click()
    expect(zones.nth(1)).to_have_value("Bonjour,")
    _bouton(telephone, "Retrouver mon texte").click()
    expect(zones.nth(1)).to_have_value("Mon texte pas enregistré")
    _bouton(telephone, "Enregistrer").click()
    expect(telephone.locator("#fenetre h2")).to_have_text(ECRAN_DU_DOSSIER)
    assert "Mon texte pas enregistré" in lettre.read_text(encoding="utf-8")


def test_un_paragraphe_enleve_se_remet_a_sa_place(telephone, dossier_invente):
    offre_id, _ = dossier_invente
    zones = _editer(telephone, offre_id)
    avant = [z.input_value() for z in zones.all()]
    zones.nth(1).fill("Bonjour,")
    remettre = _bouton(telephone, "Remettre")
    expect(remettre).to_have_count(0)
    for _ in range(4):
        _bouton(telephone, "Enlever").click()
    expect(zones).to_have_value("")
    for _ in range(4):
        remettre.click()
    assert [z.input_value() for z in zones.all()] == [avant[0], "Bonjour,", *avant[2:]]
    expect(remettre).to_have_count(0)
    assert telephone.evaluate("id => lireBrouillon(id).paragraphes[1]", offre_id) == "Bonjour,"


def test_un_destinataire_se_met_dans_une_lettre_retouchee(telephone, dossier_invente):
    offre_id, lettre = dossier_invente
    zones = _editer(telephone, offre_id)
    zones.nth(0).fill("Camille Exemple, retouché")
    _bouton(telephone, "Enregistrer").click()
    fenetre, champ = telephone.locator("#fenetre"), telephone.locator("#destinataire-lettre")
    champ.fill("Mme Inventée")
    _bouton(telephone, "Mettre dans la lettre").click()
    expect(fenetre.locator("#lettre-lue")).to_contain_text("Madame Inventée,")
    texte = lettre.read_text(encoding="utf-8")
    assert "Camille Exemple, retouché" in texte and "auprès d'Inventée, par" in texte
    # Vidé, il rend la formule générique.
    champ.fill("")
    champ.press("Enter")
    expect(fenetre.locator("#lettre-lue")).to_contain_text("Madame, Monsieur,")
    assert "retouché" in lettre.read_text(encoding="utf-8")


def test_un_destinataire_se_met_dans_une_retouche_en_attente(telephone, dossier_invente):
    """Rien n'est écrit dans la lettre avant qu'il ait relu, et enregistré."""
    offre_id, lettre = dossier_invente
    zones = _editer(telephone, offre_id)
    zones.nth(0).fill("Camille Exemple, retouché")
    _bouton(telephone, "Revenir au dossier").click()
    fenetre = telephone.locator("#fenetre")
    fenetre.locator("#destinataire-lettre").fill("Mme Inventée")
    _bouton(telephone, "Mettre dans la lettre").click()
    expect(fenetre).to_contain_text("Le destinataire est mis dans la lettre")
    expect(fenetre.locator(".remplacements")).to_contain_text("« Madame, Monsieur, » devient « À l'attention de Madame Inventée")
    assert [z.input_value() for z in zones.all()][:3] == [
        "Camille Exemple, retouché", "À l'attention de Madame Inventée", "Madame Inventée,"]
    assert lettre.read_text(encoding="utf-8") == LETTRE
    _bouton(telephone, "Enregistrer").click()
    expect(fenetre.locator("h2")).to_have_text(ECRAN_DU_DOSSIER)
    assert "Madame Inventée," in lettre.read_text(encoding="utf-8")


def test_completer_mene_au_premier_passage(telephone, dossier_invente):
    offre_id, _ = dossier_invente
    telephone.evaluate("id => ouvrirFiche(id)", offre_id)
    fenetre = telephone.locator("#fenetre")
    fenetre.get_by_role("button", name=ECRAN_DU_DOSSIER).click()
    fenetre.get_by_role("button", name="Compléter la lettre (2)").click()
    expect(fenetre.locator("#btn-passage")).to_have_text("À compléter (2)")
    assert telephone.evaluate("() => getSelection().toString()") == "[[contact - A COMPLETER]]"


def test_la_barre_reste_au_dessus_du_clavier(telephone, dossier_invente):
    """Chromium sans clavier : la page réduite à ce qu'il laisse, comme le demande sa balise."""
    offre_id, _ = dossier_invente
    zones = _editer(telephone, offre_id)
    assert "interactive-widget=resizes-content" in telephone.locator(
        "meta[name=viewport]").get_attribute("content")
    zones.nth(2).click()
    telephone.set_viewport_size({"width": 390, "height": 480})
    enregistrer = _bouton(telephone, "Enregistrer")
    expect(enregistrer).to_be_in_viewport(ratio=1)
    telephone.keyboard.press("Control+End")
    for i in range(14):
        telephone.keyboard.type(f"ligne {i}")
        telephone.keyboard.press("Enter")
    telephone.keyboard.type("fin")
    expect(enregistrer).to_be_in_viewport(ratio=1)
    # La dernière ligne, où se tient le curseur, n'est ni sous la barre ni hors de l'écran.
    bas_du_texte = zones.nth(2).evaluate("z => z.getBoundingClientRect().bottom")
    haut_de_la_barre = telephone.locator(".barre-lettre").evaluate("b => b.getBoundingClientRect().top")
    assert 0 < bas_du_texte <= haut_de_la_barre + 1


def test_couche_clavier_ouvert_la_ligne_tapee_se_voit(telephone, dossier_invente):
    """Le téléphone couché ne laisse qu'une bande de page : la barre n'y est plus fixée."""
    offre_id, _ = dossier_invente
    zones = _editer(telephone, offre_id)
    zones.nth(2).click()
    telephone.set_viewport_size({"width": 844, "height": 121})
    telephone.keyboard.press("Control+End")
    telephone.keyboard.press("Enter")
    telephone.keyboard.type("fin")
    zone = zones.nth(2).evaluate("""z => {
      const f = document.querySelector('#fenetre').getBoundingClientRect();
      const style = getComputedStyle(z);
      const bas = z.getBoundingClientRect().bottom - parseFloat(style.paddingBottom)
        - parseFloat(style.borderBottomWidth);
      return {bas, debut: bas - parseFloat(style.lineHeight), haut: f.top, fond: f.bottom};
    }""")
    # La dernière ligne, où se tient le curseur, tient entière dans la fenêtre.
    assert zone["haut"] <= zone["debut"] and zone["bas"] <= zone["fond"]
    assert telephone.locator(".barre-lettre").evaluate(
        "b => b.getBoundingClientRect().top") >= zone["bas"]


@pytest.mark.parametrize("retour", ["historique", "fenetre"])
def test_le_retour_d_android_revient_au_dossier(telephone, dossier_invente, retour):
    """Un Chrome récent demande à la fenêtre (`cancel`, ici Échap), un autre passe par l'historique."""
    offre_id, _ = dossier_invente
    fenetre = telephone.locator("#fenetre")

    def revenir():
        if retour == "historique":
            telephone.go_back()
        else:
            telephone.keyboard.press("Escape")

    _editer(telephone, offre_id).nth(1).fill("Bonjour,")
    revenir()
    expect(fenetre.locator("h2")).to_have_text(ECRAN_DU_DOSSIER)
    expect(_bouton(telephone, "Reprendre ma retouche")).to_be_visible()
    assert telephone.evaluate("history.state.fenetre") is True
    revenir()
    expect(fenetre).to_be_hidden()
    expect(telephone.locator("#vue-a-faire")).to_be_visible()


def test_un_second_retour_quitte_l_editeur_sans_serveur(telephone, dossier_invente, console_attendue):
    console_attendue.append("500 (Internal Server Error)")
    offre_id, _ = dossier_invente
    _editer(telephone, offre_id).nth(1).fill("Bonjour,")
    telephone.route(f"**/api/offres/{offre_id}/preparer",
                    lambda route: route.fulfill(status=500, body="panne inventée"))
    telephone.go_back()
    expect(_bouton(telephone, "Revenir au dossier")).to_be_enabled()
    telephone.go_back()
    expect(telephone.locator("#fenetre")).to_be_hidden()
    assert "Bonjour," in telephone.evaluate("id => lireBrouillon(id).paragraphes", offre_id)
