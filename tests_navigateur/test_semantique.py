"""Ce qu'un lecteur d'écran annonce, et ce qui se lit sur le fond sombre, au téléphone.

Les noms sont ceux que calcule Chromium (`get_by_role`) ; les contrastes se calculent ici, par la
formule de WCAG 2.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from .test_cibles_tactiles import DOIGT, page_au_telephone
from .test_parcours_candidature import _inventer, _ouvrir

TITRE = "Testeur inventé de l'accessibilité"
# Pour chaque lien : son texte, son contraste avec le premier fond opaque sous lui, sa hauteur.
CONTRASTES = """liens => liens.map(a => {
  const lire = c => c.match(/[\\d.]+/g).map(Number);
  const lum = c => c.slice(0, 3).map(x => x / 255)
    .map(x => (x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4))
    .reduce((s, x, i) => s + x * [0.2126, 0.7152, 0.0722][i], 0);
  let fond = a;
  while ((lire(getComputedStyle(fond).backgroundColor)[3] ?? 1) < 1) fond = fond.parentElement;
  const x = lum(lire(getComputedStyle(a).color));
  const y = lum(lire(getComputedStyle(fond).backgroundColor));
  return [a.textContent.trim(), (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05),
          a.getBoundingClientRect().height];
})"""


@pytest.fixture(scope="module")
def offre(serveur) -> int:
    (offre_id,) = _inventer([TITRE], "accessibilite", "nouveau")
    return offre_id


@pytest.fixture
def telephone(navigateur, serveur, offre):
    with page_au_telephone(navigateur, serveur) as page:
        _ouvrir(page, serveur)
        yield page


@pytest.fixture
def detail(telephone, offre):
    telephone.evaluate("id => ouvrirDetail(id)", offre)
    expect(telephone.locator("#notes")).to_be_visible()
    return telephone


def test_les_liens_du_detail_se_lisent_et_se_touchent(detail):
    liens = detail.eval_on_selector_all("#fenetre-contenu a", CONTRASTES)
    assert [texte for texte, _, _ in liens] == [
        "Ouvrir l'annonce dans ton navigateur ›", "Ouvrir l'annonce ›"]
    assert min(contraste for _, contraste, _ in liens) >= 4.5, liens
    assert min(hauteur for _, _, hauteur in liens) >= DOIGT, liens


def test_un_lien_sans_classe_se_lit(telephone):
    telephone.evaluate("""() => {
        const a = document.createElement('a');
        a.id = 'lien-nu'; a.href = '/'; a.textContent = 'Lien inventé';
        document.querySelector('.vue:not(.cachee)').append(a);
    }""")
    ((_, contraste, _),) = telephone.eval_on_selector_all("#lien-nu", CONTRASTES)
    assert contraste >= 4.5


def test_les_champs_du_detail_ont_un_nom(detail):
    for nom in ("Notes", "Texte de l'annonce"):
        expect(detail.get_by_role("textbox", name=nom, exact=True)).to_be_visible()


def test_le_seuil_a_un_nom(telephone):
    telephone.evaluate("afficherVue('reglages')")
    expect(telephone.get_by_role("spinbutton", name="Seuil de notification")).to_be_visible()


def test_la_page_a_une_zone_principale_et_un_onglet_courant(telephone):
    expect(telephone.get_by_role("main").locator("#vue-a-faire")).to_be_visible()
    courant = telephone.locator('.onglet[aria-current="page"]')
    expect(courant).to_have_attribute("data-vue", "a-faire")
    telephone.click('.onglet[data-vue="plus"]')
    expect(courant).to_have_count(1)
    expect(courant).to_have_attribute("data-vue", "plus")


def test_la_fenetre_s_annonce_par_ce_qu_elle_montre(telephone, offre):
    telephone.locator(f'.carte-a-voir[data-id="{offre}"] button.offre-titre').click()
    expect(telephone.get_by_role("dialog", name=TITRE)).to_be_visible()
    telephone.locator('#fenetre [data-action="non"]').click()
    expect(telephone.get_by_role("dialog", name="Pourquoi non ?")).to_be_visible()


def test_reglages_tient_dans_un_petit_ecran(telephone):
    telephone.set_viewport_size({"width": 320, "height": 640})
    telephone.evaluate("afficherVue('reglages')")
    expect(telephone.locator("#seuil")).to_be_visible()
    assert telephone.evaluate("document.documentElement.scrollWidth") <= 320
