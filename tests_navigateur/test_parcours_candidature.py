"""La file « À faire », le panneau « Non », la fiche par état, les onglets « Candidatures » et
« Plus », et « Préparer ma candidature », au téléphone (ADR-0003, §§ 2 à 5).

Même forme que `test_cibles_tactiles.py` : Chromium à la taille d'un téléphone, une session
ouverte par `auth.ouvrir_session`, aucune erreur dans la console. La base est partagée par
toute la session de tests : on ne regarde que les offres de la source `parcours`, et chaque
test qui change un statut a son offre à lui.
"""

from __future__ import annotations

import json
import re
from datetime import date, timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.sync_api import expect

from .test_cibles_tactiles import DOIGT, TELEPHONE, page_au_telephone

SOURCE = "parcours"
MOTIF = "motif inventé du parcours"
# Un intitulé de 200 caractères sans espace : il ne se coupe que si la page le permet.
LONG = ("Ingénieurqualitélogicielleinventé" * 7)[:200]
LONGUE = ("Candidatureinventéetrèslongue" * 8)[:200]
# Les deux offres du double « Non ».
PREMIERE = "Première offre inventée du panneau Non"
SECONDE = "Seconde offre inventée du panneau Non"
# Dans le désordre : la carte montre les deux contributions positives les plus fortes.
EXPLICATION = [
    {"libelle": "Raison inventée faible", "points": 5, "detail": ""},
    {"libelle": "Raison inventée contraire", "points": -10, "detail": ""},
    {"libelle": "Raison inventée forte", "points": 30, "detail": ""},
    {"libelle": "Raison inventée moyenne", "points": 15, "detail": ""},
]
VIDE = {"a_finir": [], "a_voir": [], "a_voir_restantes": 0, "plus_tard": [],
        "sous_le_seuil": 0, "seuil": 45}
# Les offres de la fiche et de « Candidatures », et le statut que reçoit chacune. Les tests
# de la file n'y touchent pas ; un test qui change un statut a la sienne.
FICHES = {
    "parcours": "nouveau",
    "a_voir": "nouveau",
    "plus_tard": "a_traiter",
    "de_cote": "differee",
    "a_preparer": "interessante",
    "pret": "interessante",
    "envoyee": "candidature_envoyee",
    "revenir": "relance_envoyee",
    "entretien": "entretien",
    "close": "ecartee",
    "preparer": "interessante",
    # Elle garde la date de relance de son envoi : la fixture la pose, comme `changer_statut`
    # la laisse quand une réponse arrive.
    "reponse": "reponse_recue",
    # Écartée, puis refusée : le motif de l'écartement reste en base (la fixture la refuse).
    "refus": "ecartee",
    "recharge": "candidature_envoyee",
    # « Préparer ma candidature » (lot 2) : la simulation de `/preparer` écrit le statut et le
    # dossier, chaque test a donc son offre.
    "temps": "nouveau",
    "colle": "nouveau",
    "echec": "nouveau",
    "alerte": "nouveau",
    "extrait": "interessante",
    "texte_vide": "interessante",
    "texte_refuse": "interessante",
    "mince": "interessante",
    "vers_pret": "interessante",
    "destinataire": "interessante",
    "sans_paquet": "interessante",
    "reessayer": "interessante",
    "affiner": "interessante",
    "doigt": "interessante",
    "en_cours": "interessante",
    "defiler": "interessante",
}
# Les offres qui ont déjà un dossier : un dossier temporaire (décision 11 du plan).
AVEC_DOSSIER = ("pret", "vers_pret", "destinataire", "sans_paquet", "reessayer", "affiner", "doigt",
                "en_cours", "defiler")

# Les réponses simulées de `/preparer`, inventées.
ANNONCE = "https://exemple.invalid/parcours/annonce-inventee"
RAISON_TEXTE = "Raison inventée : ce site interdit la lecture automatique."
TEXTE_COLLE = "Texte inventé de l'annonce, collé à la main : missions, profil, conditions."
PANNE = "Panne inventée de la génération"
ALERTE = "Alerte inventée : une astreinte le week-end, éliminatoire."
# Une pièce au nom d'envoi accentué, et un fichier dont le nom porte une espace et un accent :
# son adresse passe par `encodeURIComponent`.
PIECES = [
    {"nom": "Personne-Inventee-CV.pdf", "fichier": "cv.fr.pdf"},
    {"nom": "Personne-Inventée-Lettre.pdf", "fichier": "lettre inventée.pdf"},
]
DESTINATAIRE = {
    "contact_nom": "Dominique Inventé",
    "contact_civilite": "Madame Inventé",
    "adresse_entreprise": "Rue inventée 1\n0000 Ville inventée",
    "reference_annonce": "REF-INVENTEE-1",
}


@pytest.fixture(scope="module")
def parcours(serveur):
    """Cinq offres inventées en `nouveau`, au-dessus du seuil, dont une à l'intitulé de
    200 caractères ; une sixième, écartée, donne son motif au panneau « Non »."""
    from veille import db, reglages
    from veille.collectors.base import ingerer
    from veille.models import Offre

    assert len(LONG) == 200
    titres = [f"Testeur inventé du parcours {n}" for n in range(1, 5)]
    titres += [LONG, "Offre écartée inventée du parcours"]
    ingerer(
        [
            Offre(
                titre=titre,
                employeur=f"Employeur inventé {n}",
                lieu="Lieu inventé",
                description="Tests automatisés, inventés pour le parcours.",
                url=f"https://exemple.invalid/parcours/{n}",
            )
            for n, titre in enumerate(titres, 1)
        ],
        SOURCE,
    )
    with db.connexion() as cx:
        ids = [r["id"] for r in cx.execute(
            "SELECT id FROM offres WHERE source = ? ORDER BY id", (SOURCE,))]
    assert len(ids) == len(titres)
    # Les critères de l'exemple notent ces offres à leur façon : on fixe le score et
    # l'explication, comme le ferait un recalcul.
    with db.connexion() as cx:
        for offre_id in ids:
            cx.execute("UPDATE offres SET score = ?, explication = ? WHERE id = ?",
                       (reglages.lire_seuil() + 20,
                        json.dumps(EXPLICATION, ensure_ascii=False), offre_id))
    *a_voir, ecartee = ids
    for offre_id in a_voir:
        db.changer_statut(offre_id, "nouveau")
    db.changer_statut(ecartee, "ecartee", motif=MOTIF)
    plus_tard, non, en_ligne, temoin, long = a_voir
    return {"url": serveur, "plus_tard": plus_tard, "non": non, "en_ligne": en_ligne,
            "temoin": temoin, "long": long}


@pytest.fixture(scope="module")
def fiches(parcours):
    """Une offre inventée par entrée de `FICHES`, créée après celles de la file. Celles de
    `AVEC_DOSSIER` ont un dossier : un dossier temporaire (décision 7 du lot 1) ; « destinataire »
    a les quatre champs du destinataire."""
    from veille import db, reglages
    from veille.collectors.base import ingerer
    from veille.models import Offre

    adresses = {cle: f"https://exemple.invalid/parcours/{n}" for n, cle in enumerate(FICHES, 11)}
    ingerer(
        [
            Offre(
                titre=f"Candidature inventée du parcours, {cle}",
                employeur=f"Employeur inventé {cle}",
                lieu="Lieu inventé",
                description="Tests automatisés, inventés pour la fiche.",
                url=adresse,
            )
            for cle, adresse in adresses.items()
        ],
        SOURCE,
    )
    ids = {}
    with db.connexion() as cx:
        for cle, adresse in adresses.items():
            ids[cle] = cx.execute("SELECT id FROM offres WHERE url = ?", (adresse,)).fetchone()["id"]
            cx.execute("UPDATE offres SET score = ?, explication = ? WHERE id = ?",
                       (reglages.lire_seuil() + 20,
                        json.dumps(EXPLICATION, ensure_ascii=False), ids[cle]))
    for cle, statut in FICHES.items():
        db.changer_statut(ids[cle], statut, motif=MOTIF if statut == "ecartee" else None)
    for cle in AVEC_DOSSIER:
        db.maj_champs(ids[cle], dossier_chemin=_dossier_complet(f"dossier-{cle}"))
    db.maj_champs(ids["destinataire"], **DESTINATAIRE)
    db.maj_champs(ids["reponse"], date_relance_due=(date.today() + timedelta(days=3)).isoformat())
    db.changer_statut(ids["refus"], "refus")
    return ids


def _dossier_complet(nom: str) -> str:
    """Un dossier sur le disque, dont le paquet a un CV et une lettre ; rend son chemin."""
    import zipfile

    from veille import dossier, rendu

    repertoire = dossier.CHEMIN_DOSSIERS / nom
    repertoire.mkdir(parents=True, exist_ok=True)
    prefixe = rendu.prefixe()
    with zipfile.ZipFile(repertoire / f"{prefixe}-candidature.zip", "w") as paquet:
        for piece in ("cv.fr.pdf", f"{prefixe}-Lettre-de-motivation.pdf"):
            (repertoire / piece).write_bytes(b"%PDF-1.4 piece inventee")
            paquet.writestr(rendu.nom_pour_envoi(piece), b"%PDF-1.4 piece inventee")
    return str(repertoire)


def _inventer(titres: list[str], chemin: str, statut: str, source: str = SOURCE) -> list[int]:
    """Des offres inventées de `source`, au-dessus du seuil, dans `statut`."""
    from veille import db, reglages
    from veille.collectors.base import ingerer
    from veille.models import Offre

    adresses = [f"https://exemple.invalid/parcours/{chemin}/{n}" for n in range(1, len(titres) + 1)]
    ingerer(
        [
            Offre(
                titre=titre,
                employeur=f"Employeur inventé {chemin} {n}",
                lieu="Lieu inventé",
                description="Tests automatisés, inventés pour le parcours.",
                url=adresse,
            )
            for n, (titre, adresse) in enumerate(zip(titres, adresses), 1)
        ],
        source,
    )
    ids = []
    with db.connexion() as cx:
        for adresse in adresses:
            offre_id = cx.execute("SELECT id FROM offres WHERE url = ?", (adresse,)).fetchone()["id"]
            cx.execute("UPDATE offres SET score = ?, explication = ? WHERE id = ?",
                       (reglages.lire_seuil() + 20,
                        json.dumps(EXPLICATION, ensure_ascii=False), offre_id))
            ids.append(offre_id)
    for offre_id in ids:
        db.changer_statut(offre_id, statut)
    return ids


@pytest.fixture(scope="module")
def deux_non(parcours):
    """Deux offres à voir, pour deux « Non » de suite."""
    return _inventer([PREMIERE, SECONDE], "non", "nouveau")


@pytest.fixture(scope="module")
def a_ecarter(parcours):
    (offre_id,) = _inventer(["Offre à écarter inventée"], "a-ecarter", "nouveau")
    return offre_id


@pytest.fixture(scope="module")
def deux_gestes(parcours):
    return _inventer(["Offre inventée du geste, une", "Offre inventée du geste, deux"], "geste", "nouveau")


@pytest.fixture(scope="module")
def situee(parcours):
    """Une offre à voir, dont chaque test réécrit la source, les dates, le contrat et le texte."""
    (offre_id,) = _inventer(["Offre située inventée"], "situee", "nouveau")
    return offre_id


@pytest.fixture(scope="module")
def longue_candidature(parcours):
    """Une candidature envoyée à l'intitulé de 200 caractères sans espace."""
    (offre_id,) = _inventer([LONGUE], "longue", "candidature_envoyee")
    return offre_id


@pytest.fixture
def console_attendue() -> list[str]:
    """Les erreurs de la console qu'un test provoque exprès, par fragment : Chromium écrit
    « Failed to load resource … 409 (Conflict) » pour toute réponse en erreur, même attendue."""
    return []


@pytest.fixture
def telephone(navigateur, parcours, console_attendue):
    with page_au_telephone(navigateur, parcours["url"], console_attendue) as page:
        yield page


def _ouvrir(page, url: str, chemin: str = "/") -> None:
    page.goto(f"{url}{chemin}")
    expect(page.locator("#contenu-a-faire")).not_to_be_empty()


def _carte(page, offre_id: int):
    return page.locator(f'#vue-a-faire .carte-a-voir[data-id="{offre_id}"]')


def _en_francais(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%d/%m/%Y")


def _actif(page):
    return page.locator(".onglet.actif")


def test_la_console_s_ouvre_sur_a_faire(telephone, parcours):
    _ouvrir(telephone, parcours["url"])
    expect(telephone.locator("#vue-a-faire")).to_be_visible()
    expect(_actif(telephone)).to_have_attribute("data-vue", "a-faire")
    expect(telephone.locator("#vue-offres")).to_be_hidden()


def test_une_notification_mene_a_a_faire(telephone, parcours):
    """La notification push ouvre `/?filtre=nouveau` (notifications.py) : la file, pas une
    liste filtrée cachée sous « Plus » (décision 6 du plan)."""
    _ouvrir(telephone, parcours["url"], "/?filtre=nouveau")
    expect(telephone.locator("#vue-a-faire")).to_be_visible()
    expect(telephone.locator("#vue-offres")).to_be_hidden()
    expect(_actif(telephone)).to_have_attribute("data-vue", "a-faire")


def test_la_notification_d_une_seule_offre_ouvre_sa_fiche(telephone, parcours):
    """`/?offre=<id>` : la fiche, sur « À faire ». Le retour la ferme, et un rechargement ne la
    rouvre pas : l'adresse est redevenue `/`."""
    _ouvrir(telephone, parcours["url"], f"/?offre={parcours['temoin']}")
    fiche = telephone.locator(f'#fenetre .fiche[data-id="{parcours["temoin"]}"]')
    expect(fiche).to_be_visible()
    expect(_actif(telephone)).to_have_attribute("data-vue", "a-faire")
    assert telephone.url == f"{parcours['url']}/"
    telephone.go_back()
    expect(telephone.locator("#fenetre")).to_be_hidden()
    expect(telephone.locator("#vue-a-faire")).to_be_visible()
    telephone.reload()
    expect(telephone.locator("#contenu-a-faire")).not_to_be_empty()
    expect(telephone.locator("#fenetre")).to_be_hidden()


@pytest.mark.parametrize("console_attendue", [["404"]])
def test_la_notification_d_une_offre_disparue_le_dit(telephone, parcours):
    _ouvrir(telephone, parcours["url"], "/?offre=999999999")
    expect(telephone.locator(".message.erreur")).to_have_text("offre inconnue")
    expect(telephone.locator("#fenetre")).to_be_hidden()


def test_un_autre_filtre_mene_a_toutes_les_offres(telephone, parcours):
    """Le serveur traduit le statut du lien en état (`etats.etat_du_lien`) : le filtre d'état."""
    telephone.goto(f"{parcours['url']}/?filtre=interessante")
    expect(telephone.locator("#vue-offres")).to_be_visible()
    expect(telephone.locator("#vue-a-faire")).to_be_hidden()
    expect(_actif(telephone)).to_have_attribute("data-vue", "plus")
    expect(telephone.locator("#f-etat")).to_have_value("je_postule")


def test_plus_mene_a_ses_ecrans(telephone, parcours):
    _ouvrir(telephone, parcours["url"])
    # Le nom d'un bouton comprend le texte de sa pastille : « Plus » devient « Plus 2 ».
    telephone.locator('.onglet[data-vue="plus"]').click()
    expect(telephone.locator("#vue-plus")).to_be_visible()
    telephone.locator('.lien-plus[data-vue="bilan"]').click()
    expect(telephone.locator("#vue-bilan details[data-liste]").first).to_be_visible()
    expect(telephone.locator("#vue-plus")).to_be_hidden()
    expect(_actif(telephone)).to_have_attribute("data-vue", "plus")

    telephone.get_by_role("button", name="‹ Plus").click()
    expect(telephone.locator("#vue-plus")).to_be_visible()
    expect(telephone.locator("#vue-bilan")).to_be_hidden()
    expect(_actif(telephone)).to_have_attribute("data-vue", "plus")


def test_une_carte_a_voir_porte_trois_boutons_du_doigt(telephone, parcours):
    _ouvrir(telephone, parcours["url"])
    expect(_carte(telephone, parcours["temoin"])).to_be_visible()
    cartes = telephone.eval_on_selector_all(
        "#vue-a-faire .carte-a-voir",
        """cs => cs.map(c => [...c.querySelectorAll('.actions button')]
              .map(b => [b.textContent.trim(), b.getBoundingClientRect().height]))""")
    assert cartes
    for boutons in cartes:
        assert [texte for texte, _ in boutons] == ["Je postule", "Plus tard", "Non"]
        assert min(hauteur for _, hauteur in boutons) >= DOIGT


def test_une_carte_a_voir_montre_ses_deux_raisons_les_plus_fortes(telephone, parcours):
    _ouvrir(telephone, parcours["url"])
    carte = _carte(telephone, parcours["temoin"])
    expect(carte).to_be_visible()
    texte = carte.inner_text()
    assert "Employeur inventé 4" in texte
    assert "Lieu inventé" in texte
    assert texte.index("Raison inventée forte") < texte.index("Raison inventée moyenne")
    assert "Raison inventée faible" not in texte
    assert "Raison inventée contraire" not in texte


def _dater(offre_id: int, **champs) -> None:
    """Ce que la collecte écrit, et que `db.maj_champs` ne touche pas."""
    from veille import db

    with db.connexion() as cx:
        for champ, valeur in champs.items():
            cx.execute(f"UPDATE offres SET {champ} = ? WHERE id = ?", (valeur, offre_id))


def _il_y_a(jours: int) -> str:
    return (date.today() - timedelta(days=jours)).isoformat()


@pytest.mark.parametrize("champs, attendues, ancienne", [
    ({"source": "france_travail", "date_publication": 3, "type_contrat": "CDI",
      "salaire_min": 45000, "salaire_max": 45000, "salaire_devise": "EUR"},
     ["45\u202f000 EUR", "CDI", "France Travail", "publiée il y a 3 jours"], False),
    # La date d'une alerte est celle du mail, pas celle de l'annonce.
    ({"source": "mail:linkedin", "date_publication": 1, "type_contrat": "CDD", "duree_mois": 6},
     ["CDD, 6 mois", "LinkedIn", "reçue par mail hier"], False),
    # Sans date de publication, celle de la collecte, et elle le dit.
    ({"source": "rss:flux_invente", "date_publication": None, "date_collecte": 0, "type_contrat": ""},
     ["Flux invente", "collectée aujourd'hui"], False),
    ({"source": "arbeitnow", "date_publication": 30}, ["Arbeitnow", "publiée il y a 30 jours"], False),
    ({"source": "arbeitnow", "date_publication": 31}, ["Arbeitnow", "publiée il y a 31 jours"], True),
    ({"source": "arbeitnow", "date_publication": 95}, ["Arbeitnow", "publiée il y a 3 mois"], True),
    # Une date à venir ne donne pas un âge négatif.
    ({"source": "arbeitnow", "date_publication": -2}, ["Arbeitnow", "publiée aujourd'hui"], False),
])
def test_la_carte_et_la_fiche_situent_l_offre(telephone, parcours, situee, champs, attendues, ancienne):
    """Le salaire, le contrat, la source et l'âge, les mêmes sur la carte et dans la fiche."""
    vides = {"type_contrat": "", "duree_mois": None, "salaire_min": None, "salaire_max": None}
    _dater(situee, **{**vides, **champs, **{
        c: _il_y_a(champs[c]) for c in ("date_publication", "date_collecte")
        if champs.get(c) is not None}})
    _ouvrir(telephone, parcours["url"])
    carte = _carte(telephone, situee)
    if "salaire_min" not in champs:
        attendues = ["salaire non publié", *attendues]
    expect(carte.locator(".etiquette")).to_have_text(attendues)
    expect(carte.locator(".etiquette", has_text=re.compile("il y a|aujourd|hier"))).to_have_class(
        "etiquette alerte" if ancienne else "etiquette")
    carte.locator('[data-action="fiche"]').click()
    expect(telephone.locator("#fenetre .fiche .etiquette")).to_have_text(attendues)


def test_la_fiche_montre_l_annonce_et_la_replie(telephone, parcours, situee):
    """Le texte entier sous les actions, coupé, puis déplié d'un toucher ; un geste qui rouvre la
    fiche le laisse déplié. Le texte d'une annonce ne s'interprète pas."""
    _dater(situee, donnees_partielles=0, source="arbeitnow", description="Début inventé <b>brut</b>.\n\n\n\n"
           + "Une ligne inventée de l'annonce.\n" * 40 + "Fin inventée.")
    _ouvrir(telephone, parcours["url"])
    _carte(telephone, situee).locator('[data-action="fiche"]').click()
    fiche = telephone.locator("#fenetre .fiche")
    texte = fiche.locator(".texte-annonce")
    expect(texte).to_contain_text("Début inventé <b>brut</b>.")
    assert "brut</b>.\n\nUne ligne" in texte.text_content()
    expect(fiche.locator(".annonce")).not_to_contain_text("extrait")
    replie = texte.bounding_box()["height"]
    suite = fiche.locator(".lire-suite")
    expect(suite).to_have_text("Lire la suite")
    assert suite.bounding_box()["height"] >= DOIGT
    suite.click()
    expect(suite).to_have_text("Replier")
    expect(suite).to_have_attribute("aria-expanded", "true")
    assert texte.bounding_box()["height"] > 3 * replie
    fiche.locator('details[data-repli="notes"] summary').click()
    with telephone.expect_response(f"**/api/offres/{situee}"):
        fiche.get_by_role("button", name="Enregistrer").click()
    expect(telephone.locator(".message")).to_have_text("Notes enregistrées.")
    expect(suite).to_have_text("Replier")
    suite.click()
    assert texte.bounding_box()["height"] == replie


@pytest.mark.parametrize("description, note", [
    ("Extrait inventé, court.", "Ce n'est qu'un extrait"),
    ("", "Aucun texte n'est enregistré"),
])
def test_la_fiche_dit_quand_l_annonce_est_incomplete(telephone, parcours, situee, description, note):
    """Un texte court n'a pas de « Lire la suite » ; un extrait mène à l'écran qui le complète."""
    _dater(situee, donnees_partielles=1, source="arbeitnow", description=description)
    _ouvrir(telephone, parcours["url"])
    _carte(telephone, situee).locator('[data-action="fiche"]').click()
    annonce = telephone.locator("#fenetre .annonce")
    expect(annonce).to_contain_text(note)
    expect(annonce.locator(".texte-annonce")).to_have_count(1 if description else 0)
    expect(telephone.locator("#fenetre .lire-suite:visible")).to_have_count(0)
    annonce.get_by_role("button", name="Compléter le texte ›").click()
    expect(telephone.locator("#texte-annonce")).to_be_visible()


def test_l_ecran_du_texte_dit_l_extrait_comme_la_fiche(telephone, parcours, situee):
    """Le long texte d'une alerte mail n'est pas marqué partiel en base : c'est pourtant un extrait."""
    _dater(situee, donnees_partielles=0, source="mail:indeed", description="Une ligne inventée.\n" * 40)
    _ouvrir(telephone, parcours["url"])
    _carte(telephone, situee).locator('[data-action="fiche"]').click()
    annonce = telephone.locator("#fenetre .annonce")
    expect(annonce).to_contain_text("Ce n'est qu'un extrait")
    annonce.get_by_role("button", name="Compléter le texte ›").click()
    expect(telephone.locator("#fenetre")).to_contain_text("Cette offre n'a qu'un extrait")
    expect(telephone.locator("#fenetre")).not_to_contain_text("Le texte complet est disponible")


def test_l_annonce_coupee_par_une_rotation_se_deplie(telephone, parcours, situee):
    """Le texte tient en paysage ; en portrait il dépasse, et « Lire la suite » paraît."""
    _dater(situee, donnees_partielles=0, source="arbeitnow",
           description="Un texte inventé qui tient sur quelques lignes larges. " * 9)
    telephone.set_viewport_size({"width": 915, "height": 412})
    _ouvrir(telephone, parcours["url"])
    _carte(telephone, situee).locator('[data-action="fiche"]').click()
    suite = telephone.locator("#fenetre .lire-suite")
    expect(telephone.locator("#fenetre .texte-annonce")).to_be_visible()
    expect(suite).to_be_hidden()
    telephone.set_viewport_size({"width": 412, "height": 915})
    expect(suite).to_be_visible()
    suite.click()
    expect(suite).to_have_text("Replier")
    telephone.set_viewport_size({"width": 915, "height": 412})
    telephone.wait_for_timeout(100)
    # Déplié, il garde de quoi se replier ; replié, il tient de nouveau : rien à lire de plus.
    expect(suite).to_be_visible()
    suite.click()
    expect(suite).to_be_hidden()


def test_plus_tard_ne_compte_qu_une_fois(telephone, parcours):
    """Un double toucher : un seul changement de statut, une seule ligne d'historique."""
    from veille import db

    offre_id = parcours["plus_tard"]
    envois: list[str] = []
    telephone.on("request", lambda r: envois.append(r.url)
                 if r.method == "POST" and r.url.endswith("/statut") else None)
    _ouvrir(telephone, parcours["url"])
    _carte(telephone, offre_id).locator('[data-action="plus-tard"]').dblclick()

    expect(telephone.locator(
        f'#vue-a-faire details.plus-tard [data-id="{offre_id}"]')).to_have_count(1)
    expect(_carte(telephone, offre_id)).to_have_count(0)
    assert len(envois) == 1
    offre = db.lire_offre(offre_id)
    assert offre["statut"] == "a_traiter"
    assert [e["type"] for e in offre["evenements"]].count("statut:a_traiter") == 1


def test_non_propose_les_motifs_et_ecarte(telephone, parcours):
    from veille import db

    offre_id = parcours["non"]
    _ouvrir(telephone, parcours["url"])
    _carte(telephone, offre_id).locator('[data-action="non"]').click()
    fenetre = telephone.locator("#fenetre")
    motif = fenetre.get_by_role("button", name=MOTIF, exact=True)
    expect(motif).to_be_visible()

    # Sans motif, rien ne s'écarte.
    fenetre.get_by_role("button", name="Écarter", exact=True).click()
    expect(telephone.locator(".message.erreur")).to_be_visible()
    assert db.lire_offre(offre_id)["statut"] == "nouveau"

    # Un motif fréquent écarte d'un toucher ; un double toucher n'écrit qu'une fois.
    motif.dblclick()
    expect(fenetre).to_be_hidden()
    expect(telephone.locator(f'#vue-a-faire [data-id="{offre_id}"]')).to_have_count(0)
    offre = db.lire_offre(offre_id)
    assert offre["statut"] == "ecartee"
    assert offre["motif_ecartement"] == MOTIF
    assert [e["type"] for e in offre["evenements"]].count("statut:ecartee") == 1


@pytest.mark.parametrize("console_attendue", [["500"]])
def test_non_se_reessaie_apres_un_echec(telephone, parcours, a_ecarter):
    """Un écartement refusé rend la main, sur le même motif ; un motif écrit garde « Écarter »."""
    from veille import db

    refus = [True]
    telephone.route("**/statut", lambda route: route.fulfill(status=500, json={"detail": "Panne inventée"})
                    if refus and refus.pop() else route.fallback())
    _ouvrir(telephone, parcours["url"])
    _carte(telephone, a_ecarter).locator('[data-action="non"]').click()
    fenetre = telephone.locator("#fenetre")
    motif = fenetre.get_by_role("button", name=MOTIF, exact=True)
    motif.click()
    expect(telephone.locator(".message.erreur")).to_have_text("Panne inventée")
    expect(motif).to_be_enabled()
    fenetre.locator("textarea").fill("motif inventé écrit à la main")
    assert db.lire_offre(a_ecarter)["statut"] == "nouveau"
    fenetre.get_by_role("button", name="Écarter", exact=True).click()
    expect(fenetre).to_be_hidden()
    assert db.lire_offre(a_ecarter)["motif_ecartement"] == "motif inventé écrit à la main"


def _retenir(page, motif: str) -> list:
    """Les requêtes que le test libère lui-même, dans leur ordre d'arrivée."""
    retenues: list = []
    page.route(motif, lambda route: retenues.append(route))
    return retenues


def _attendre(page, retenues: list, nombre: int = 1) -> None:
    for _ in range(100):
        if len(retenues) >= nombre:
            return
        page.wait_for_timeout(20)
    raise AssertionError(f"{len(retenues)} requête(s) sur {nombre}")


def test_un_seul_geste_a_la_fois_dans_non(telephone, parcours, deux_gestes):
    """Deux motifs touchés de suite, puis « N'est plus en ligne » : seul le premier part. Sa réponse,
    arrivée quand « Non » est ouvert sur une autre offre, ne ferme pas ce panneau-là."""
    premiere, seconde = deux_gestes
    telephone.route("**/api/motifs*", lambda route: route.fulfill(
        json={"motifs": ["motif inventé un", "motif inventé deux"]}))
    statuts = _retenir(telephone, "**/statut")
    constats = _retenir(telephone, "**/constat*")
    _ouvrir(telephone, parcours["url"])
    _carte(telephone, premiere).locator('[data-action="non"]').click()
    fenetre = telephone.locator("#fenetre")
    fenetre.get_by_role("button", name="motif inventé un").click()
    fenetre.get_by_role("button", name="motif inventé deux").click()
    fenetre.get_by_role("button", name="N'est plus en ligne").click()
    _attendre(telephone, statuts)
    fenetre.get_by_role("button", name="Fermer").click()
    _carte(telephone, seconde).locator('[data-action="non"]').click()
    fenetre.locator("textarea").fill("motif en cours de frappe")
    assert statuts[0].request.post_data_json["motif"] == "motif inventé un"
    with telephone.expect_response("**/api/a-faire"):
        statuts[0].continue_()
    expect(telephone.locator(f'#vue-a-faire [data-id="{premiere}"]')).to_have_count(0)
    expect(fenetre.locator("textarea")).to_have_value("motif en cours de frappe")
    expect(fenetre).to_be_visible()
    assert (len(statuts), len(constats)) == (1, 0)


@pytest.mark.parametrize("depuis_la_fiche", [False, True], ids=["file", "fiche"])
def test_non_n_ouvre_pas_le_clavier(telephone, parcours, situee, depuis_la_fiche):
    """Un motif touché suffit : le curseur va au titre, pas au champ. Une seule sortie, « Fermer »."""
    _ouvrir(telephone, parcours["url"])
    # Le focus passé par le champ, même un instant, ferait monter le clavier.
    telephone.evaluate("""() => { window.champs = 0; document.addEventListener('focusin',
        ev => { if (ev.target.matches('textarea')) window.champs += 1; }, true); }""")
    zone = _carte(telephone, situee)
    if depuis_la_fiche:
        zone.locator('[data-action="fiche"]').click()
        zone = telephone.locator("#fenetre .fiche")
    zone.locator('[data-action="non"]').click()
    fenetre = telephone.locator("#fenetre")
    expect(fenetre.get_by_role("heading", name="Pourquoi non ?")).to_be_focused()
    assert telephone.evaluate("window.champs") == 0
    expect(fenetre.get_by_role("button", name="Annuler")).to_have_count(0)
    fenetre.get_by_role("button", name="Fermer").click()
    expect(fenetre).to_be_hidden()


def test_non_rouvert_sur_la_meme_offre_n_ecarte_qu_une_fois(telephone, parcours, situee):
    """« Non », « Fermer », « Non » : les motifs demandés par le premier panneau, arrivés dans le
    second, y poseraient le geste du premier, hors du verrou du second."""
    motifs = _retenir(telephone, "**/api/motifs*")
    statuts = _retenir(telephone, "**/statut")
    _ouvrir(telephone, parcours["url"])
    non = _carte(telephone, situee).locator('[data-action="non"]')
    fenetre = telephone.locator("#fenetre")
    non.click()
    _attendre(telephone, motifs)
    fenetre.get_by_role("button", name="Fermer").click()
    non.click()
    _attendre(telephone, motifs, 2)
    with telephone.expect_response("**/api/motifs*"):
        motifs[0].fulfill(json={"motifs": ["motif du premier panneau"]})
    telephone.wait_for_timeout(100)
    expect(fenetre.locator("[data-motif]")).to_have_count(0)
    motifs[1].fulfill(json={"motifs": ["motif du second panneau", "motif inventé de trop"]})
    fenetre.get_by_role("button", name="motif du second panneau").click()
    fenetre.get_by_role("button", name="motif inventé de trop").click()
    _attendre(telephone, statuts)
    telephone.wait_for_timeout(100)
    assert [r.request.post_data_json["motif"] for r in statuts] == ["motif du second panneau"]


def test_les_motifs_arrives_apres_coup_n_ecartent_pas_aussitot(telephone, parcours, situee):
    """Les motifs décalent le panneau en arrivant : le toucher qui visait le champ ne compte pas."""
    motifs = _retenir(telephone, "**/api/motifs*")
    statuts = _retenir(telephone, "**/statut")
    _ouvrir(telephone, parcours["url"])
    _carte(telephone, situee).locator('[data-action="non"]').click()
    _attendre(telephone, motifs)
    # Le toucher part dans la tâche même où le bouton paraît.
    telephone.evaluate("""() => new MutationObserver((_, o) => {
        const b = document.querySelector('[data-motif]');
        if (b) { o.disconnect(); b.click(); window.touche = true; }
    }).observe(document.querySelector('.motifs'), { childList: true })""")
    motifs[0].fulfill(json={"motifs": ["motif inventé tardif"]})
    expect(telephone.locator("[data-motif]")).to_be_enabled()
    # Pas de `wait_for_function` : la politique de sécurité de la page refuse `eval`.
    assert telephone.evaluate("window.touche") is True
    assert statuts == []


def test_voir_la_suite_ne_rallume_pas_un_geste_en_cours(telephone, parcours, situee):
    """Les cartes déjà à l'écran ne se redessinent pas : « Je postule » reste éteint pendant sa
    préparation, et ne part pas deux fois."""
    from veille import db

    modele = {**db.lire_offre(situee), "etat": "a_voir"}
    _servir_a_faire(telephone, {**VIDE, "a_voir": [{**modele, "id": 880000 + n} for n in range(1, 13)]})
    preparations = _retenir(telephone, "**/preparer")
    _ouvrir(telephone, parcours["url"])
    postuler = _carte(telephone, 880001).locator('[data-action="postuler"]')
    postuler.click()
    _attendre(telephone, preparations)
    telephone.locator(".voir-suite").click()
    expect(telephone.locator("#vue-a-faire .carte-a-voir")).to_have_count(12)
    expect(postuler).to_be_disabled()
    expect(postuler).to_contain_text("Préparation…")


def test_la_fiche_d_une_notification_ne_remplace_pas_une_fenetre(telephone, parcours, situee):
    """Pendant qu'elle se charge, « Non » s'est ouvert sur une autre offre : la saisie reste."""
    fiches = _retenir(telephone, f"**/api/offres/{situee}")
    _ouvrir(telephone, parcours["url"], f"/?offre={situee}")
    _carte(telephone, parcours["temoin"]).locator('[data-action="non"]').click()
    champ = telephone.locator("#motif-non")
    champ.fill("motif en cours de frappe")
    _attendre(telephone, fiches)
    with telephone.expect_response(f"**/api/offres/{situee}"):
        fiches[0].continue_()
    telephone.wait_for_timeout(100)
    expect(champ).to_have_value("motif en cours de frappe")
    expect(champ).to_be_visible()


def test_une_source_et_un_contrat_longs_ne_debordent_pas(telephone, parcours, situee):
    _dater(situee, source=f"rss:{LONG}", type_contrat=LONG)
    _ouvrir(telephone, parcours["url"])
    carte = _carte(telephone, situee)
    expect(carte).to_be_visible()
    assert telephone.evaluate("document.documentElement.scrollWidth") <= TELEPHONE["viewport"]["width"]
    carte.locator('[data-action="fiche"]').click()
    expect(telephone.locator("#fenetre .fiche")).to_be_visible()
    assert telephone.eval_on_selector("#fenetre", "f => f.scrollWidth <= f.clientWidth")


def test_la_file_montre_dix_cartes_puis_la_suite(telephone, parcours, situee):
    """Dix cartes, puis dix de plus ; un geste qui recharge la file ne referme pas la suite. Les
    offres au-delà de la file ne s'annoncent qu'à la fin."""
    from veille import db

    modele = {**db.lire_offre(situee), "etat": "a_voir"}
    offres = [{**modele, "id": 880000 + n, "titre": f"Offre de la suite inventée {n}"}
              for n in range(1, 24)]
    _servir_a_faire(telephone, {**VIDE, "a_voir": offres, "a_voir_restantes": 5})
    _ouvrir(telephone, parcours["url"])
    cartes = telephone.locator("#vue-a-faire .carte-a-voir")
    suite = telephone.locator(".voir-suite")
    autres = telephone.get_by_role("button", name="Voir les 5 autres au-dessus du seuil ›")
    expect(cartes).to_have_count(10)
    expect(suite).to_have_text("Voir la suite (13)")
    expect(autres).to_have_count(0)
    assert suite.bounding_box()["height"] >= DOIGT
    suite.click()
    expect(cartes).to_have_count(20)
    expect(cartes.nth(10).locator(".offre-titre")).to_be_focused()
    expect(suite).to_have_text("Voir la suite (3)")
    telephone.evaluate("rafraichir()")
    expect(cartes).to_have_count(20)
    suite.click()
    expect(cartes).to_have_count(23)
    expect(suite).to_have_count(0)
    expect(autres).to_be_visible()


def test_n_est_plus_en_ligne_archive(telephone, parcours):
    from veille import db

    offre_id = parcours["en_ligne"]
    _ouvrir(telephone, parcours["url"])
    _carte(telephone, offre_id).locator('[data-action="non"]').click()
    fenetre = telephone.locator("#fenetre")
    fenetre.get_by_role("button", name="N'est plus en ligne").click()
    expect(fenetre).to_be_hidden()
    expect(telephone.locator(f'#vue-a-faire [data-id="{offre_id}"]')).to_have_count(0)
    assert db.lire_offre(offre_id)["archivee_le"]


def test_non_nomme_l_offre_et_ecarte_la_bonne(telephone, parcours, deux_non):
    """« Non » sur une offre, puis sur une autre, et les motifs fréquents qui arrivent dans le
    désordre : le panneau nomme la seconde, et son motif écarte la seconde. Chaque réponse
    porte un motif à elle, pour savoir laquelle a rempli le panneau."""
    from veille import db

    premiere, seconde = deux_non
    retenues: list = []
    telephone.route("**/api/motifs*", lambda route: retenues.append(route))
    _ouvrir(telephone, parcours["url"])
    _carte(telephone, premiere).locator('[data-action="non"]').click()
    # Le panneau de la première, s'il s'est ouvert, se referme.
    telephone.keyboard.press("Escape")
    _carte(telephone, seconde).locator('[data-action="non"]').click()
    for _ in range(100):
        if len(retenues) == 2:
            break
        telephone.wait_for_timeout(50)
    assert len(retenues) == 2

    def motifs(texte: str) -> dict:
        return {"status": 200, "content_type": "application/json",
                "body": json.dumps({"motifs": [texte]}, ensure_ascii=False)}

    fenetre = telephone.locator("#fenetre")
    retenues[1].fulfill(**motifs("motif inventé de la seconde"))
    expect(fenetre).to_contain_text(SECONDE)
    expect(fenetre.get_by_role("button", name="motif inventé de la seconde")).to_be_visible()
    with telephone.expect_response("**/api/motifs*"):
        retenues[0].fulfill(**motifs("motif inventé de la première"))

    fenetre.get_by_role("button", name="motif inventé de la seconde").click()
    expect(fenetre).to_be_hidden()
    assert db.lire_offre(seconde)["statut"] == "ecartee"
    assert db.lire_offre(seconde)["motif_ecartement"] == "motif inventé de la seconde"
    assert db.lire_offre(premiere)["statut"] == "nouveau"
    # Un sélecteur, pas `get_by_role` : il ignore les éléments cachés, et la fenêtre est fermée.
    expect(fenetre.locator('[data-motif="motif inventé de la première"]')).to_have_count(0)
    assert PREMIERE not in fenetre.inner_text()


def test_le_panneau_non_se_touche_du_doigt(telephone, parcours):
    """Les motifs fréquents, « Écarter », « N'est plus en ligne » et « Fermer »."""
    _ouvrir(telephone, parcours["url"])
    _carte(telephone, parcours["temoin"]).locator('[data-action="non"]').click()
    fenetre = telephone.locator("#fenetre")
    expect(fenetre).to_contain_text("Testeur inventé du parcours 4")
    expect(fenetre.get_by_role("button", name=MOTIF, exact=True)).to_be_visible()
    mesures = fenetre.locator("button").evaluate_all(
        "bs => bs.map(b => [b.textContent.trim(), b.getBoundingClientRect().height])")
    textes = [texte for texte, _ in mesures]
    for attendu in (MOTIF, "Écarter", "N'est plus en ligne", "Fermer"):
        assert attendu in textes
    for texte, hauteur in mesures:
        assert hauteur >= DOIGT, (texte, hauteur)
    fenetre.get_by_role("button", name="Fermer").click()
    expect(fenetre).to_be_hidden()


def _servir_a_faire(page, corps: dict) -> None:
    page.route("**/api/a-faire", lambda route: route.fulfill(
        status=200, content_type="application/json", body=json.dumps(corps)))


def test_a_faire_vide_le_dit(telephone, parcours):
    _servir_a_faire(telephone, VIDE)
    telephone.goto(f"{parcours['url']}/")
    expect(telephone.locator("#vue-a-faire")).to_contain_text(
        "Rien à faire pour l'instant : aucune offre au-dessus du seuil de 45.")


def _attendre_demande_offres(page, condition):
    """Attend la demande de Toutes les offres dont les paramètres remplissent `condition`."""
    return page.expect_request(lambda r: urlsplit(r.url).path == "/api/offres"
                               and condition(parse_qs(urlsplit(r.url).query)))


def test_les_offres_sous_le_seuil_menent_a_toutes_les_offres(telephone, parcours):
    """L'état « À voir », les autres filtres vidés (décision 3 du plan du lot 3, réponse 25) :
    une recherche laissée dans Toutes les offres ne cache pas les offres annoncées."""
    _servir_a_faire(telephone, {**VIDE, "sous_le_seuil": 3})
    telephone.goto(f"{parcours['url']}/")
    telephone.locator('.onglet[data-vue="plus"]').click()
    telephone.locator('.lien-plus[data-vue="offres"]:not([data-chercher])').click()
    with _attendre_demande_offres(telephone, lambda p: p.get("recherche") == ["recherche laissée"]):
        telephone.locator("#f-recherche").fill("recherche laissée")
    telephone.locator('.onglet[data-vue="a-faire"]').click()

    with _attendre_demande_offres(telephone, lambda p: p.get("etat") == ["a_voir"]) as demande:
        telephone.get_by_role("button", name="Voir les 3 sous le seuil ›").click()
    assert parse_qs(urlsplit(demande.value.url).query) == {"etat": ["a_voir"]}
    expect(telephone.locator("#vue-offres")).to_be_visible()
    expect(telephone.locator("#f-etat")).to_have_value("a_voir")
    expect(telephone.locator("#f-recherche")).to_have_value("")
    expect(_actif(telephone)).to_have_attribute("data-vue", "plus")


def test_a_faire_tient_dans_l_ecran(telephone, parcours):
    """Un intitulé très long ne fait pas défiler la file de côté."""
    _ouvrir(telephone, parcours["url"])
    expect(_carte(telephone, parcours["long"])).to_be_visible()
    largeur = telephone.evaluate("document.documentElement.scrollWidth")
    assert largeur <= TELEPHONE["viewport"]["width"]


def test_les_cibles_de_a_faire_se_touchent_du_doigt(telephone, parcours):
    """Une ligne d'« À finir », « Voir les N autres… », « Voir les M sous le seuil » et le
    volet « Plus tard » (ADR-0003, § 7). Plus de 50 offres au-dessus du seuil ne se créent
    pas ici : la file est servie."""
    plus_tard = {"id": parcours["temoin"], "titre": "Offre inventée remise à plus tard",
                 "employeur": "Employeur inventé", "lieu": "Lieu inventé", "score": 65,
                 "statut": "a_traiter", "explication": EXPLICATION}
    a_finir = {"id": parcours["temoin"], "titre": "Offre inventée à finir",
               "employeur": "Employeur inventé", "raison": "a_preparer"}
    _servir_a_faire(telephone, {**VIDE, "a_finir": [a_finir], "plus_tard": [plus_tard],
                                "a_voir_restantes": 3, "sous_le_seuil": 2})
    telephone.goto(f"{parcours['url']}/")
    expect(telephone.locator("#vue-a-faire .ligne-a-finir")).to_be_visible()
    mesures = telephone.locator(
        "#vue-a-faire .ligne-a-finir, #vue-a-faire .vers-toutes button, "
        "#vue-a-faire details.plus-tard > summary").evaluate_all(
        "es => es.map(e => [e.textContent.trim(), e.getBoundingClientRect().height])")
    textes = [" ".join(texte.split()) for texte, _ in mesures]
    assert textes == ["Dossier à préparer Offre inventée à finir Employeur inventé",
                      "Voir les 3 autres au-dessus du seuil ›", "Voir les 2 sous le seuil ›",
                      "Plus tard (1)"]
    for texte, hauteur in mesures:
        assert hauteur >= DOIGT, (texte, hauteur)


# ---------------------------------------------------------------------------
# La fiche par état et l'onglet « Candidatures » (ADR-0003, § 4)
# ---------------------------------------------------------------------------


def _fiche(page, offre_id: int):
    return page.locator(f'#fenetre .offre.fiche[data-id="{offre_id}"]')


def _fermer(page) -> None:
    page.locator("#fenetre").get_by_role("button", name="Fermer").click()
    expect(page.locator("#fenetre")).to_be_hidden()
    # La fermeture retire l'entrée de la fenêtre par un retour asynchrone (`history.go(-1)`) :
    # un `page.goto` lancé avant qu'il soit posé serait annulé (net::ERR_ABORTED).
    page.wait_for_function("() => !(history.state && history.state.fenetre)")


def _ouvrir_candidatures(page, url: str) -> None:
    _ouvrir(page, url)
    page.locator('.onglet[data-vue="candidatures"]').click()
    expect(page.locator("#contenu-candidatures")).not_to_be_empty()


def _ligne_candidature(page, groupe: str, offre_id: int):
    return page.locator(f'#vue-candidatures [data-groupe="{groupe}"] '
                        f'button.offre[data-action="fiche"][data-id="{offre_id}"]')


def _actions(fiche) -> list[str]:
    return fiche.locator(".ligne-actions [data-action]").evaluate_all(
        "es => es.map(e => e.dataset.action)")


def _statut_ecrit(page):
    return page.expect_response(
        lambda r: r.request.method == "POST" and r.url.endswith("/statut"))


def test_le_parcours_de_la_file_a_l_entretien(telephone, parcours, fiches):
    """De la carte « À voir » à l'entretien, chaque geste sur la fiche de l'état atteint."""
    from veille import db

    offre_id = fiches["parcours"]
    # La préparation est testée en Python ; ici, elle est simulée (décision 11 du plan).
    corps = _simuler_preparation(telephone, offre_id, [
        _etape("pret", genere=True, dossier=_dossier())])
    _ouvrir(telephone, parcours["url"])
    _carte(telephone, offre_id).locator('[data-action="postuler"]').click()
    expect(telephone.locator("#fenetre h2")).to_have_text("Dossier prêt")
    assert corps == [{}]
    assert db.lire_offre(offre_id)["statut"] == "interessante"

    _fermer(telephone)
    telephone.locator('.onglet[data-vue="a-faire"]').click()
    ligne = telephone.locator(f'#vue-a-faire .ligne-a-finir[data-id="{offre_id}"]')
    expect(ligne).to_contain_text("Dossier prêt à envoyer")
    ligne.click()
    fiche = _fiche(telephone, offre_id)
    expect(fiche.locator(".etat-fiche")).to_have_text("Je postule")
    expect(fiche.locator('[data-action="envoyee"]')).to_have_count(1)

    fiche.locator('[data-action="envoyee"]').click()
    with _statut_ecrit(telephone):
        telephone.locator("#fenetre").get_by_role("button", name="LinkedIn", exact=True).click()
    assert db.lire_offre(offre_id)["statut"] == "candidature_envoyee"

    telephone.locator('.onglet[data-vue="candidatures"]').click()
    _ligne_candidature(telephone, "envoyee", offre_id).click()
    with _statut_ecrit(telephone):
        fiche.locator('[data-action="reponse"][data-statut="entretien"]').click()
        telephone.get_by_role("button", name="Pas encore de date").click()
    expect(fiche.locator('[data-action="entretien"]')).to_have_count(1)
    expect(fiche.locator(".etat-fiche")).to_have_text("Entretien")
    assert db.lire_offre(offre_id)["statut"] == "entretien"


def test_la_fiche_ne_montre_que_les_actions_de_son_etat(telephone, parcours, fiches):
    offre_id = fiches["envoyee"]
    _ouvrir_candidatures(telephone, parcours["url"])
    _ligne_candidature(telephone, "envoyee", offre_id).click()
    fiche = _fiche(telephone, offre_id)
    expect(fiche.locator('[data-action="relance"]')).to_have_count(1)
    expect(fiche.locator('[data-action="reponse"]')).to_have_count(4)
    expect(fiche.locator('[data-action="postuler"]')).to_have_count(0)
    statuts = fiche.locator('[data-action="reponse"]').evaluate_all(
        "bs => bs.map(b => b.dataset.statut)")
    assert statuts == ["reponse_recue", "entretien", "refus", "accepte"]


def test_chaque_etat_a_sa_ligne_d_actions(telephone, parcours, fiches):
    """Le tableau de la fiche (ADR-0003, § 4), statut par statut ; « Revenir à « À voir » »
    est dans « Autres actions », hors de l'état « À voir »."""
    from veille import db

    attendu = {
        "a_voir": ("À voir", ["postuler", "plus-tard", "non"], False),
        "de_cote": ("Mise de côté", ["postuler", "plus-tard", "non"], True),
        "plus_tard": ("Plus tard", ["postuler", "non", "dates"], False),
        # Sans dossier, « Je l'ai envoyée » suit la préparation (décision 20 du plan du lot 3).
        "a_preparer": ("Je postule", ["preparer", "envoyee"], True),
        "pret": ("Je postule", ["envoyee", "preparer"], True),
        "envoyee": ("Envoyée", ["relance", "reponse", "reponse", "reponse", "reponse", "dates"],
                    True),
        "entretien": ("Entretien", ["entretien", "reponse", "reponse", "dates"], True),
        "close": ("Close", [], True),
    }
    _ouvrir(telephone, parcours["url"])
    for cle, (libelle, actions, revenir) in attendu.items():
        offre_id = fiches[cle]
        telephone.evaluate("id => ouvrirFiche(id)", offre_id)
        fiche = _fiche(telephone, offre_id)
        expect(fiche.locator(".etat-fiche")).to_have_text(libelle)
        assert _actions(fiche) == actions, cle
        expect(fiche.locator('[data-action="revenir"]')).to_have_count(1 if revenir else 0)

    # Le paquet d'envoi est sur « Dossier prêt », plus sur la fiche (décision 12 du plan). La
    # fiche d'abord : avant elle, celle de « close » ne porterait aucun lien non plus.
    telephone.evaluate("id => ouvrirFiche(id)", fiches["pret"])
    expect(_fiche(telephone, fiches["pret"])).to_be_visible()
    expect(_fiche(telephone, fiches["pret"]).locator(".ligne-actions a[download]")).to_have_count(0)
    telephone.evaluate("id => ouvrirFiche(id)", fiches["envoyee"])
    relance = db.lire_offre(fiches["envoyee"])["date_relance_due"]
    expect(_fiche(telephone, fiches["envoyee"]).locator(".ligne-actions")).to_contain_text(
        _en_francais(relance))
    telephone.evaluate("id => ouvrirFiche(id)", fiches["close"])
    expect(_fiche(telephone, fiches["close"]).locator(".ligne-actions")).to_contain_text(MOTIF)


def test_les_boutons_de_la_fiche_se_touchent_du_doigt(telephone, parcours, fiches):
    _ouvrir(telephone, parcours["url"])
    for cle in ("a_voir", "pret", "envoyee", "entretien"):
        telephone.evaluate("id => ouvrirFiche(id)", fiches[cle])
        fiche = _fiche(telephone, fiches[cle])
        expect(fiche).to_be_visible()
        cibles = fiche.locator(".ligne-actions button, .ligne-actions a, .lien-annonce, summary")
        mesures = cibles.evaluate_all(
            "es => es.map(e => [e.textContent.trim(), e.getBoundingClientRect().height])")
        assert len(mesures) >= 5, cle
        for texte, hauteur in mesures:
            assert hauteur >= DOIGT, (cle, texte, hauteur)


def test_candidatures_groupent_les_offres_par_etat(telephone, parcours, fiches):
    from veille import db

    _ouvrir_candidatures(telephone, parcours["url"])
    titres = telephone.locator("#vue-candidatures .titre-groupe").all_text_contents()
    assert titres == ["Je postule", "Envoyée", "Entretien"]
    expect(_ligne_candidature(telephone, "je_postule", fiches["pret"])).to_contain_text(
        "dossier prêt")
    expect(_ligne_candidature(telephone, "je_postule", fiches["a_preparer"])).to_contain_text(
        "à préparer")
    relance = db.lire_offre(fiches["envoyee"])["date_relance_due"]
    expect(_ligne_candidature(telephone, "envoyee", fiches["envoyee"])).to_contain_text(
        f"relance le {_en_francais(relance)}")
    expect(_ligne_candidature(telephone, "entretien", fiches["entretien"])).to_be_visible()
    for cle in ("a_voir", "plus_tard", "de_cote", "close"):
        expect(telephone.locator(f'#vue-candidatures [data-id="{fiches[cle]}"]')).to_have_count(0)


def test_candidatures_vides_le_dit(telephone, parcours):
    telephone.route("**/api/candidatures", lambda route: route.fulfill(
        status=200, content_type="application/json",
        body=json.dumps({"je_postule": [], "envoyee": [], "entretien": []})))
    _ouvrir(telephone, parcours["url"])
    telephone.locator('.onglet[data-vue="candidatures"]').click()
    expect(telephone.locator("#vue-candidatures")).to_contain_text("Aucune candidature en cours.")
    expect(_actif(telephone)).to_have_attribute("data-vue", "candidatures")


def test_revenir_puis_plus_tard_rouvrent_la_fiche(telephone, parcours, fiches):
    from veille import db

    offre_id = fiches["revenir"]
    _ouvrir_candidatures(telephone, parcours["url"])
    _ligne_candidature(telephone, "envoyee", offre_id).click()
    fiche = _fiche(telephone, offre_id)
    fiche.locator("summary", has_text="Autres actions").click()
    with _statut_ecrit(telephone):
        fiche.get_by_role("button", name="Revenir à « À voir »").click()
    expect(fiche.locator(".etat-fiche")).to_have_text("À voir")
    assert _actions(fiche) == ["postuler", "plus-tard", "non"]
    assert db.lire_offre(offre_id)["statut"] == "nouveau"

    with _statut_ecrit(telephone):
        fiche.locator('.ligne-actions [data-action="plus-tard"]').click()
    expect(fiche.locator('.ligne-actions [data-action="plus-tard"]')).to_have_count(0)
    expect(fiche.locator(".etat-fiche")).to_have_text("Plus tard")
    assert _actions(fiche) == ["postuler", "non", "dates"]
    assert db.lire_offre(offre_id)["statut"] == "a_traiter"


def test_les_notes_s_enregistrent_depuis_la_fiche(telephone, parcours, fiches):
    from veille import db

    offre_id = fiches["pret"]
    note = "Note inventée du parcours"
    _ouvrir_candidatures(telephone, parcours["url"])
    _ligne_candidature(telephone, "je_postule", offre_id).click()
    fiche = _fiche(telephone, offre_id)
    fiche.locator("summary", has_text="Notes").click()
    fiche.locator("textarea").fill(note)
    with telephone.expect_response(lambda r: r.request.method == "POST"
                                   and r.url.endswith(f"/api/offres/{offre_id}")):
        fiche.get_by_role("button", name="Enregistrer").click()
    expect(telephone.locator(".message", has_text="Notes enregistrées.")).to_be_visible()
    # Rouverte, la fiche garde ouvert le volet des notes, et les montre.
    expect(fiche.locator('details[data-repli="notes"]')).to_have_attribute("open", "")
    expect(fiche.locator("textarea")).to_have_value(note)
    assert db.lire_offre(offre_id)["notes"] == note


def test_la_fiche_tient_dans_l_ecran(telephone, parcours):
    """L'intitulé de 200 caractères ne fait défiler de côté ni la page ni la fenêtre."""
    _ouvrir(telephone, parcours["url"])
    _carte(telephone, parcours["long"]).locator('[data-action="fiche"]').click()
    fiche = _fiche(telephone, parcours["long"])
    expect(fiche.locator(".offre-titre")).to_have_text(LONG)
    largeur = telephone.evaluate("document.documentElement.scrollWidth")
    assert largeur <= TELEPHONE["viewport"]["width"]
    # La fenêtre défile pour son compte : la page ne verrait pas son débordement.
    assert telephone.eval_on_selector("#fenetre", "f => f.scrollWidth <= f.clientWidth")


def test_preparer_recharge_a_finir(telephone, parcours, fiches):
    """Derrière l'écran « Dossier prêt », « À finir » ne dit plus « Dossier à préparer ». La
    préparation est simulée (décision 11 du plan) : la simulation pose le dossier en base, puis
    répond comme la route."""
    offre_id = fiches["preparer"]
    _simuler_preparation(telephone, offre_id, [_etape("pret", genere=True, dossier=_dossier())])
    _ouvrir(telephone, parcours["url"])
    ligne = telephone.locator(f'#vue-a-faire .ligne-a-finir[data-id="{offre_id}"]')
    expect(ligne).to_contain_text("Dossier à préparer")
    ligne.click()
    _fiche(telephone, offre_id).locator('[data-action="preparer"]').click()
    expect(telephone.locator("#fenetre h2")).to_have_text("Dossier prêt")
    expect(ligne).to_contain_text("Dossier prêt à envoyer")


def test_une_reponse_recue_ne_montre_pas_de_relance(telephone, parcours, fiches):
    """Elle attend sa reprise (`etats.py`), jamais sa relance : ni « Candidatures » ni sa fiche ne
    la datent, même si la date de l'envoi reste en base."""
    from veille import db

    offre_id = fiches["reponse"]
    relance = db.lire_offre(offre_id)["date_relance_due"]
    assert relance
    _ouvrir_candidatures(telephone, parcours["url"])
    ligne = _ligne_candidature(telephone, "envoyee", offre_id)
    expect(ligne).to_be_visible()
    expect(ligne).not_to_contain_text(_en_francais(relance))
    ligne.click()
    fiche = _fiche(telephone, offre_id)
    expect(fiche.locator(".etat-fiche")).to_have_text("Envoyée")
    expect(fiche.locator(".ligne-actions")).not_to_contain_text(_en_francais(relance))


def test_une_close_ne_montre_que_le_motif_d_un_ecartement(telephone, parcours, fiches):
    """Écartée puis refusée, l'offre garde son ancien motif en base : sa fiche ne le montre
    pas (une écartée le montre, `test_chaque_etat_a_sa_ligne_d_actions`)."""
    from veille import db

    offre_id = fiches["refus"]
    assert db.lire_offre(offre_id)["motif_ecartement"] == MOTIF
    _ouvrir(telephone, parcours["url"])
    telephone.evaluate("id => ouvrirFiche(id)", offre_id)
    fiche = _fiche(telephone, offre_id)
    expect(fiche.locator(".etat-fiche")).to_have_text("Close")
    expect(fiche).not_to_contain_text(MOTIF)


def test_une_fiche_qui_ne_se_recharge_pas_se_ferme(telephone, parcours, fiches):
    """Le statut est écrit, puis la fiche ne se recharge pas (une réponse illisible, comme
    la page d'erreur d'un intermédiaire) : elle se ferme, un message le dit, et rien ne
    reste à toucher sur une fiche périmée, où un second toucher réécrirait le statut."""
    from veille import db

    offre_id = fiches["recharge"]
    envois: list[str] = []
    telephone.on("request", lambda r: envois.append(r.url)
                 if r.method == "POST" and r.url.endswith("/statut") else None)
    _ouvrir(telephone, parcours["url"])
    telephone.evaluate("id => ouvrirFiche(id)", offre_id)
    fiche = _fiche(telephone, offre_id)
    expect(fiche).to_be_visible()
    telephone.route(f"**/api/offres/{offre_id}", lambda route: route.fulfill(
        status=200, content_type="text/html", body="<p>panne inventée</p>")
        if route.request.method == "GET" else route.continue_())
    with _statut_ecrit(telephone):
        fiche.locator('[data-action="reponse"][data-statut="refus"]').click()
    expect(telephone.locator("#fenetre")).to_be_hidden()
    expect(telephone.locator(".message.erreur")).to_contain_text("fiche")
    assert len(envois) == 1
    assert db.lire_offre(offre_id)["statut"] == "refus"


def test_candidatures_se_touchent_du_doigt_et_tiennent_dans_l_ecran(
        telephone, parcours, fiches, longue_candidature):
    """Chaque ligne de « Candidatures » fait 44 px, et un intitulé de 200 caractères sans
    espace ne fait pas défiler l'écran de côté (ADR-0003, § 7)."""
    _ouvrir_candidatures(telephone, parcours["url"])
    expect(_ligne_candidature(telephone, "envoyee", longue_candidature)).to_contain_text(LONGUE)
    hauteurs = telephone.locator("#vue-candidatures .ligne-candidature").evaluate_all(
        "es => es.map(e => e.getBoundingClientRect().height)")
    assert len(hauteurs) >= 5
    assert min(hauteurs) >= DOIGT
    assert telephone.evaluate("document.documentElement.scrollWidth") <= TELEPHONE["viewport"]["width"]


def test_plus_se_touche_du_doigt_et_tient_dans_l_ecran(telephone, parcours):
    """Les lignes de « Plus », et « ‹ Plus » sur un de ses écrans (ADR-0003, § 7)."""
    _ouvrir(telephone, parcours["url"])
    telephone.locator('.onglet[data-vue="plus"]').click()
    expect(telephone.locator("#vue-plus")).to_be_visible()
    hauteurs = telephone.locator("#vue-plus .lien-plus").evaluate_all(
        "es => es.map(e => e.getBoundingClientRect().height)")
    assert len(hauteurs) == 6
    assert min(hauteurs) >= DOIGT
    assert telephone.evaluate("document.documentElement.scrollWidth") <= TELEPHONE["viewport"]["width"]

    telephone.get_by_role("button", name="Toutes les offres").click()
    retour = telephone.locator("#vue-offres .retour-plus")
    expect(retour).to_be_visible()
    assert retour.evaluate("e => e.getBoundingClientRect().height") >= DOIGT


# ---------------------------------------------------------------------------
# « Préparer ma candidature » (ADR-0003, § 5)
# ---------------------------------------------------------------------------


def _etape(etape: str, **champs) -> dict:
    """Une réponse de `/preparer`, ses neuf clés : celles de `preparation.Etape`."""
    from veille.preparation import Etape

    return Etape(etape, **champs).as_dict()


_MEME = object()


def _dossier(pieces: list[dict] = PIECES, archive: bool = True, lettre=_MEME,
             en_rouge: bool = False, lisible: bool = False, incomplet: bool = False,
             langue: bool = False, choisie: str = "", **destinataire) -> dict:
    """Le `dossier` d'une étape `pret`, tel que `preparation.dossier_pret` le rend
    (`test_le_dossier_simule_a_les_cles_du_vrai`). `destinataire` est celui de la base ;
    `lettre`, celui de la note de la lettre : par défaut le même, comme après une génération,
    None pour un dossier sans note (d'avant le lot 2), ou un autre."""
    from veille.preparation import CHAMPS_DESTINATAIRE

    base = {cle: destinataire.get(cle, "") for cle in CHAMPS_DESTINATAIRE}
    return {"nom": "dossier-invente", "pieces": list(pieces), "archive": archive,
            "destinataire": base,
            "destinataire_lettre": dict(base) if lettre is _MEME else lettre,
            "destinataire_en_rouge": en_rouge, "lettre": lisible, "retouchee": False,
            "incomplet": incomplet, "langue_a_choisir": langue, "langue_choisie": choisie,
            "avertissements": []}


def test_le_dossier_simule_a_les_cles_du_vrai(tmp_path, monkeypatch):
    """`_dossier()` est écrit à la main : ses clés, celles d'une pièce, du destinataire et de la
    note de la lettre sont celles d'un vrai `dossier_pret` (mineure 7 de la revue finale)."""
    import zipfile

    from veille import dossier, preparation, rendu

    monkeypatch.setattr(dossier, "CHEMIN_DOSSIERS", tmp_path)
    repertoire = tmp_path / "dossier-invente"
    repertoire.mkdir()
    (repertoire / "cv.fr.pdf").write_bytes(b"%PDF-1.4 piece inventee")
    with zipfile.ZipFile(repertoire / f"{rendu.prefixe()}-candidature.zip", "w") as paquet:
        paquet.writestr(rendu.nom_pour_envoi("cv.fr.pdf"), b"%PDF-1.4 piece inventee")
    offre = {"dossier_chemin": str(repertoire), **DESTINATAIRE}
    sans_note = preparation.dossier_pret(offre)
    dossier.ecrire_note_destinataire(repertoire, offre)
    vrai = preparation.dossier_pret(offre)
    simule = _dossier(**DESTINATAIRE)
    assert list(simule) == list(vrai)
    [piece] = vrai["pieces"]
    assert [list(p) for p in simule["pieces"]] == [list(piece)] * len(PIECES)
    assert simule["destinataire"] == vrai["destinataire"]
    assert simule["destinataire_lettre"] == vrai["destinataire_lettre"]
    assert _dossier(lettre=None)["destinataire_lettre"] is sans_note["destinataire_lettre"] is None


def _mince() -> dict:
    """Une étape `mince` : la complétude sous le seuil, et ses deux manques les plus lourds."""
    manques = [
        {"libelle": "Manque inventé le plus lourd", "points": 20,
         "quoi_faire": "Action inventée qui le comble"},
        {"libelle": "Manque inventé moins lourd", "points": 10,
         "quoi_faire": "Autre action inventée"},
    ]
    return _etape("mince", url=ANNONCE, manques=manques, completude={
        "score": 35, "niveau": "insuffisant", "manques": manques, "acquis": [],
        "suffisant_pour_dossier": False, "seuil": 55})


def _simuler_preparation(page, offre_id: int, reponses: list[dict]) -> list[dict]:
    """Simule `/preparer` pour cette offre (décision 11 du plan) : sert les réponses dans
    l'ordre, et rend la liste des corps reçus, qui s'allonge à chaque appel.

    Écrit en base ce que la route écrirait : `interessante` pour un statut que « Je postule »
    prend, et sur `pret`, le dossier d'une offre qui n'en a pas (une régénération change son
    chemin, que l'écran ne lit pas). Un appel de trop reçoit une erreur 500, que la console du
    navigateur signale : la fixture `telephone` le refuse."""
    from veille import db
    from veille.preparation import STATUTS_A_PRENDRE

    corps: list[dict] = []
    restantes = list(reponses)

    def servir(route):
        corps.append(route.request.post_data_json)
        if not restantes:
            route.fulfill(status=500, body="appel de /preparer non prévu par le test")
            return
        reponse = restantes.pop(0)
        offre = db.lire_offre(offre_id)
        if offre["statut"] in STATUTS_A_PRENDRE:
            db.changer_statut(offre_id, "interessante")
        if reponse["etape"] == "pret" and not offre["dossier_chemin"]:
            db.maj_champs(offre_id, dossier_chemin=_dossier_complet(reponse["dossier"]["nom"]))
        route.fulfill(status=200, content_type="application/json",
                      body=json.dumps(reponse, ensure_ascii=False))

    page.route(f"**/api/offres/{offre_id}/preparer", servir)
    return corps


def _titre(page):
    return page.locator("#fenetre h2")


def _preparer_depuis_la_fiche(page, url: str, offre_id: int) -> None:
    """La fiche « Je postule », puis son geste : « Préparer ma candidature » sans dossier,
    « Dossier prêt › » avec."""
    _ouvrir(page, url)
    page.evaluate("id => ouvrirFiche(id)", offre_id)
    _fiche(page, offre_id).locator('.ligne-actions [data-action="preparer"]').click()


def _cibles(page) -> list:
    """Le texte et la hauteur de chaque lien et bouton visible de la fenêtre."""
    return page.locator("#fenetre").locator("a, button").evaluate_all(
        """es => es.filter(e => e.getClientRects().length)
                   .map(e => [e.textContent.trim(), e.getBoundingClientRect().height])""")


def _tient_dans_l_ecran(page) -> None:
    assert page.evaluate("document.documentElement.scrollWidth") <= TELEPHONE["viewport"]["width"]
    # La fenêtre défile pour son compte : la page ne verrait pas son débordement.
    assert page.eval_on_selector("#fenetre", "f => f.scrollWidth <= f.clientWidth")


def test_je_postule_lance_la_preparation_et_montre_le_temps(telephone, parcours, fiches):
    """La requête retenue, le bouton reste désactivé et dit le temps écoulé ; un double toucher
    ne lance qu'une préparation (point d'attention 5). Servie, l'écran de l'étape s'ouvre."""
    from veille import db

    offre_id = fiches["temps"]
    retenues: list = []
    telephone.route(f"**/api/offres/{offre_id}/preparer", lambda route: retenues.append(route))
    _ouvrir(telephone, parcours["url"])
    bouton = _carte(telephone, offre_id).locator('[data-action="postuler"]')
    bouton.dblclick()
    expect(bouton).to_be_disabled()
    expect(bouton).to_have_text(re.compile(r"^Préparation… \d+ s$"))
    # Une seconde au moins : un second envoi aurait eu le temps de partir.
    expect(bouton).to_have_text(re.compile(r"[1-9]\d* s$"))
    expect(bouton).to_be_disabled()
    assert len(retenues) == 1

    db.changer_statut(offre_id, "interessante")
    retenues[0].fulfill(status=200, content_type="application/json", body=json.dumps(
        _etape("texte", message=RAISON_TEXTE, url=ANNONCE), ensure_ascii=False))
    expect(_titre(telephone)).to_have_text("Il manque le texte de l'annonce")
    assert len(retenues) == 1


def test_le_texte_colle_mene_au_dossier_pret_puis_a_l_envoi(telephone, parcours, fiches):
    """Le parcours de l'ADR-0003, § 7 : de la carte « À voir » à « Je l'ai envoyée », en
    passant par le texte collé et « Dossier prêt »."""
    from veille import db

    offre_id = fiches["colle"]
    corps = _simuler_preparation(telephone, offre_id, [
        _etape("texte", message=RAISON_TEXTE, url=ANNONCE),
        _etape("pret", url=ANNONCE, genere=True, dossier=_dossier(**DESTINATAIRE)),
    ])
    _ouvrir(telephone, parcours["url"])
    _carte(telephone, offre_id).locator('[data-action="postuler"]').click()
    fenetre = telephone.locator("#fenetre")
    expect(_titre(telephone)).to_have_text("Il manque le texte de l'annonce")
    expect(fenetre).to_contain_text(RAISON_TEXTE)
    lien = fenetre.get_by_role("link", name="Ouvrir l'annonce ›")
    expect(lien).to_have_attribute("href", ANNONCE)
    expect(lien).to_have_attribute("target", "_blank")
    expect(lien).to_have_attribute("rel", "noopener noreferrer")
    fenetre.locator("textarea").fill(TEXTE_COLLE)
    fenetre.get_by_role("button", name="Préparer avec ce texte").click()

    expect(_titre(telephone)).to_have_text("Dossier prêt")
    assert corps == [{}, {"texte": TEXTE_COLLE}]
    pieces = fenetre.locator(".fichiers a")
    expect(pieces).to_have_text([p["nom"] for p in PIECES])
    assert pieces.evaluate_all("as => as.map(a => a.getAttribute('href'))") == [
        f"/api/offres/{offre_id}/dossier/cv.fr.pdf?pour_envoi=true",
        f"/api/offres/{offre_id}/dossier/lettre%20invent%C3%A9e.pdf?pour_envoi=true",
    ]
    assert pieces.evaluate_all("as => as.map(a => a.hasAttribute('download'))") == [True, True]
    zip_ = fenetre.get_by_role("link", name="Tout en un zip")
    expect(zip_).to_have_attribute("href", f"/api/offres/{offre_id}/dossier/archive")
    expect(zip_).to_have_attribute("download", "")
    expect(fenetre).to_contain_text("Adressée à")
    expect(fenetre).to_contain_text(DESTINATAIRE["contact_nom"])
    expect(fenetre).to_contain_text(
        f"Référence de l'annonce : {DESTINATAIRE['reference_annonce']}")
    expect(fenetre.get_by_role("button", name="Modifier le destinataire")).to_be_visible()
    # Sans `kit_provisoire`, pas de bloc du kit ; `test_dossier_pret_sans_destinataire…` l'a.
    expect(fenetre).not_to_contain_text("Ton kit de candidature n'est pas branché")
    expect(fenetre.get_by_role("link", name="Voir l'annonce ›")).to_have_attribute("href", ANNONCE)

    fenetre.get_by_role("button", name="Je l'ai envoyée").click()
    with _statut_ecrit(telephone):
        fenetre.get_by_role("button", name="LinkedIn", exact=True).click()
    assert db.lire_offre(offre_id)["statut"] == "candidature_envoyee"


def test_l_etape_texte_propose_de_generer_avec_l_extrait(telephone, parcours, fiches):
    """Une annonce dont le texte ne se copie pas au téléphone mène quand même à son dossier
    (décision 4 du plan, point d'attention 3)."""
    offre_id = fiches["extrait"]
    corps = _simuler_preparation(telephone, offre_id, [
        _etape("texte", message=RAISON_TEXTE, url=ANNONCE),
        _etape("pret", url=ANNONCE, genere=True, dossier=_dossier()),
    ])
    _preparer_depuis_la_fiche(telephone, parcours["url"], offre_id)
    expect(_titre(telephone)).to_have_text("Il manque le texte de l'annonce")
    telephone.locator("#fenetre").get_by_role("button", name="Générer avec l'extrait").click()
    expect(_titre(telephone)).to_have_text("Dossier prêt")
    assert corps == [{}, {"forcer": True}]


def test_un_texte_vide_ne_part_pas(telephone, parcours, fiches):
    """Une zone blanche ne part pas : un message le dit. Sans adresse, le lien de l'annonce
    n'est pas montré."""
    offre_id = fiches["texte_vide"]
    corps = _simuler_preparation(telephone, offre_id, [_etape("texte", message=RAISON_TEXTE)])
    _preparer_depuis_la_fiche(telephone, parcours["url"], offre_id)
    fenetre = telephone.locator("#fenetre")
    expect(_titre(telephone)).to_have_text("Il manque le texte de l'annonce")
    expect(fenetre.locator("a.lien-annonce")).to_have_count(0)
    fenetre.locator("textarea").fill("  \n  ")
    fenetre.get_by_role("button", name="Préparer avec ce texte").click()
    expect(telephone.locator(".message.erreur")).to_contain_text(
        "Colle d'abord le texte de l'annonce.")
    assert len(corps) == 1


def test_un_texte_refuse_reste_dans_la_zone(telephone, parcours, fiches):
    """Un texte que l'enregistrement refuse (un fragment) ramène l'étape `texte`, avec la
    raison : ce qui a été collé reste dans la zone, à compléter plutôt qu'à recopier."""
    offre_id = fiches["texte_refuse"]
    refus = "Refus inventé : on dirait un fragment."
    corps = _simuler_preparation(telephone, offre_id, [
        _etape("texte", message=RAISON_TEXTE, url=ANNONCE),
        _etape("texte", message=refus, url=ANNONCE),
    ])
    _preparer_depuis_la_fiche(telephone, parcours["url"], offre_id)
    fenetre = telephone.locator("#fenetre")
    expect(_titre(telephone)).to_have_text("Il manque le texte de l'annonce")
    fenetre.locator("textarea").fill(TEXTE_COLLE)
    fenetre.get_by_role("button", name="Préparer avec ce texte").click()
    expect(fenetre).to_contain_text(refus)
    expect(fenetre.locator("textarea")).to_have_value(TEXTE_COLLE)
    assert corps == [{}, {"texte": TEXTE_COLLE}]


def test_mince_propose_de_coller_le_texte_ou_de_generer(telephone, parcours, fiches):
    offre_id = fiches["mince"]
    corps = _simuler_preparation(telephone, offre_id, [
        _mince(), _mince(), _etape("pret", url=ANNONCE, genere=True, dossier=_dossier())])
    _preparer_depuis_la_fiche(telephone, parcours["url"], offre_id)
    fenetre = telephone.locator("#fenetre")
    expect(fenetre).to_contain_text("35/100")
    expect(fenetre).to_contain_text("Le seuil est à 55.")
    for manque in _mince()["manques"]:
        expect(fenetre).to_contain_text(manque["libelle"])
        expect(fenetre).to_contain_text(manque["quoi_faire"])

    # « Coller le texte de l'annonce » ouvre l'écran `texte`, sans rien envoyer.
    fenetre.get_by_role("button", name="Coller le texte de l'annonce").click()
    expect(_titre(telephone)).to_have_text("Il manque le texte de l'annonce")
    expect(fenetre.locator("textarea")).to_be_visible()
    assert len(corps) == 1

    _fermer(telephone)
    _preparer_depuis_la_fiche(telephone, parcours["url"], offre_id)
    expect(fenetre).to_contain_text("35/100")
    fenetre.get_by_role("button", name="Générer quand même").click()
    expect(_titre(telephone)).to_have_text("Dossier prêt")
    assert corps == [{}, {}, {"forcer": True}]


def test_dossier_pret_suit_la_redaction_et_montre_d_ou_vient_chaque_paragraphe(
        telephone, parcours, fiches):
    """« Dossier prêt » suit la rédaction par Claude jusqu'au brouillon (ADR-0005), sans geste."""
    acces = {"possible": True, "raison": "", "ce_qui_part": "Ce qui part, inventé."}
    etats = [
        {**acces, "etat": "en_cours"},
        {**acces, "etat": "prete", "message": "Brouillon inventé prêt.",
         "paragraphes": [{"texte": "J'écris des <b>tests</b> inventés.",
                          "sources": [{"piece": "cv.fr.pdf", "extrait": "tests inventés du CV"}]}],
         "avertissements": ["Neuf"], "destinataire_en_rouge": False,
         "manques": ["Une exigence inventée"], "de_l_annonce": ["Outil inventé"]},
    ]
    offre_id = fiches["mince"]
    _simuler_preparation(telephone, offre_id, [
        _etape("pret", url=ANNONCE, genere=True, avertissements=["De l'offre", "3 passages à compléter"],
               dossier={**_dossier(), "avertissements": ["3 passages à compléter"]})])
    telephone.route(f"**/api/offres/{offre_id}/redaction", lambda route: route.fulfill(
        status=200, content_type="application/json",
        body=json.dumps(etats.pop(0) if len(etats) > 1 else etats[0], ensure_ascii=False)))
    _preparer_depuis_la_fiche(telephone, parcours["url"], offre_id)
    zone = telephone.locator("#zone-redaction")
    expect(zone).to_contain_text("Claude rédige ta lettre")
    expect(zone).to_contain_text("Brouillon inventé prêt.")
    # Les avertissements de l'ancienne lettre partent avec elle ; ceux de l'offre restent.
    fenetre = telephone.locator("#fenetre")
    expect(fenetre).to_contain_text("Neuf")
    expect(fenetre).to_contain_text("De l'offre")
    expect(fenetre).not_to_contain_text("3 passages à compléter")
    expect(zone).to_contain_text("Une exigence inventée")
    expect(zone).to_contain_text("Outil inventé")
    zone.locator("summary").click()
    # Le texte du modèle s'affiche tel quel, jamais en HTML.
    expect(zone).to_contain_text("J'écris des <b>tests</b> inventés.")
    expect(zone).to_contain_text("D'après cv.fr.pdf : « tests inventés du CV »")
    expect(zone.get_by_role("button", name="Demander un autre brouillon")).to_be_visible()


def test_une_variante_chiffree_se_prend_d_un_toucher(telephone, parcours, fiches):
    """« Prendre avec mes chiffres » échange le paragraphe, et l'écran propose d'y revenir."""
    paragraphe = {"texte": "J'automatise des vérifications.", "sources": [],
                  "variante": "J'automatise 120 vérifications."}
    offre_id, choix = fiches["mince"], []

    def repondre(route):
        if route.request.method == "POST":
            choix.append(route.request.post_data_json)
        corps = {"possible": True, "raison": "", "ce_qui_part": "", "etat": "prete",
                 "message": "Brouillon inventé prêt.", "manques": [], "de_l_annonce": [],
                 "paragraphes": [{**paragraphe, "chiffree": bool(choix) and choix[-1]["chiffree"],
                                  "a_revoir": bool(choix) and choix[-1]["chiffree"]},
                                 {**paragraphe, "chiffree": None}]}
        route.fulfill(status=200, content_type="application/json", body=json.dumps(corps, ensure_ascii=False))

    _simuler_preparation(telephone, offre_id, [
        _etape("pret", url=ANNONCE, genere=True, dossier=_dossier())])
    telephone.route(f"**/api/offres/{offre_id}/redaction**", repondre)
    telephone.route(f"**/api/offres/{offre_id}/redaction/variante", repondre)
    _preparer_depuis_la_fiche(telephone, parcours["url"], offre_id)
    zone = telephone.locator("#zone-redaction")
    zone.locator("summary", has_text="2 avec une variante chiffrée").click()
    expect(zone).to_contain_text("il ne s'échange plus ici")
    zone.get_by_role("button", name="Prendre avec mes chiffres").click()
    expect(zone).to_contain_text("Un chiffre de ce paragraphe n'est plus confirmé")
    # Le détail reste ouvert : le bouton du retour est là, sous le doigt.
    zone.get_by_role("button", name="Revenir sans chiffres").click()
    expect(zone.get_by_role("button", name="Prendre avec mes chiffres")).to_be_visible()
    assert choix == [{"paragraphe": 0, "chiffree": True}, {"paragraphe": 0, "chiffree": False}]


def test_un_echec_propose_de_reessayer(telephone, parcours, fiches):
    """La cause de l'échec, et « Réessayer » avec les mêmes options, le texte collé compris ;
    l'offre reste « Je postule » (ADR-0003, § 5)."""
    from veille import db

    offre_id = fiches["echec"]
    corps = _simuler_preparation(telephone, offre_id, [
        _etape("texte", message=RAISON_TEXTE, url=ANNONCE),
        _etape("echec", message=PANNE, url=ANNONCE),
        _etape("echec", message=PANNE, url=ANNONCE),
    ])
    _ouvrir(telephone, parcours["url"])
    _carte(telephone, offre_id).locator('[data-action="postuler"]').click()
    fenetre = telephone.locator("#fenetre")
    expect(_titre(telephone)).to_have_text("Il manque le texte de l'annonce")
    fenetre.locator("textarea").fill(TEXTE_COLLE)
    fenetre.get_by_role("button", name="Préparer avec ce texte").click()
    expect(_titre(telephone)).to_have_text("La génération a échoué")
    expect(fenetre).to_contain_text(PANNE)
    with telephone.expect_response(lambda r: r.url.endswith(f"/api/offres/{offre_id}/preparer")):
        fenetre.get_by_role("button", name="Réessayer").click()
    expect(_titre(telephone)).to_have_text("La génération a échoué")
    expect(fenetre.get_by_role("button", name="Réessayer")).to_be_enabled()
    # Une première génération n'a pas de dossier d'avant à dire à moitié refait.
    expect(fenetre).not_to_contain_text("à moitié refait")
    assert corps == [{}, {"texte": TEXTE_COLLE}, {"texte": TEXTE_COLLE}]

    telephone.evaluate("id => ouvrirFiche(id)", offre_id)
    fiche = _fiche(telephone, offre_id)
    expect(fiche.locator(".etat-fiche")).to_have_text("Je postule")
    # Sans dossier, « Je l'ai envoyée » suit la préparation (décision 20 du plan du lot 3).
    assert _actions(fiche) == ["preparer", "envoyee"]
    assert db.lire_offre(offre_id)["statut"] == "interessante"


def test_reessayer_une_regeneration_regenere(telephone, parcours, fiches):
    """Une régénération en échec se réessaie en régénérant : sans `regenerer`, la route
    rendrait l'ancien dossier, l'ancien destinataire sur la lettre, sans le dire. L'écran dit
    l'état du dossier, tel que le montre le test T2-M2 de la préparation : la lettre a pu être
    refaite, et le zip rester l'ancien."""
    offre_id = fiches["reessayer"]
    corps = _simuler_preparation(telephone, offre_id, [
        _etape("pret", url=ANNONCE, dossier=_dossier(pieces=[], archive=False)),
        _etape("echec", message=PANNE, url=ANNONCE),
        _etape("pret", url=ANNONCE, genere=True, dossier=_dossier()),
    ])
    _preparer_depuis_la_fiche(telephone, parcours["url"], offre_id)
    fenetre = telephone.locator("#fenetre")
    expect(_titre(telephone)).to_have_text("Dossier prêt")
    fenetre.get_by_role("button", name="Régénérer le dossier").click()
    expect(_titre(telephone)).to_have_text("La génération a échoué")
    expect(fenetre).to_contain_text(
        "Le dossier a pu rester à moitié refait : la lettre peut être déjà la nouvelle, et le "
        "zip encore l'ancien. Réessaie avant d'envoyer. La lettre d'avant est rangée dans "
        "l'historique du dossier.")
    fenetre.get_by_role("button", name="Réessayer").click()
    expect(fenetre.get_by_role("link", name="Tout en un zip")).to_be_visible()
    assert corps == [{}, {"regenerer": True}, {"regenerer": True}]


def test_l_alerte_eliminatoire_se_voit(telephone, parcours, fiches):
    """L'offre reste « Je postule », et l'écran le dit d'abord (décision 5 du plan)."""
    offre_id = fiches["alerte"]
    _simuler_preparation(telephone, offre_id, [_etape(
        "pret", url=ANNONCE, genere=True, dossier=_dossier(),
        avertissements=[ALERTE, "Avertissement inventé de la génération"])])
    _ouvrir(telephone, parcours["url"])
    _carte(telephone, offre_id).locator('[data-action="postuler"]').click()
    expect(_titre(telephone)).to_have_text("Dossier prêt")
    texte = telephone.locator("#fenetre-contenu").inner_text()
    assert texte.lstrip().startswith(ALERTE), texte[:200]


def test_ajouter_un_destinataire_enregistre_puis_regenere(telephone, parcours, fiches):
    """Le seul nom changé : la formule d'appel, l'adresse et la référence restent (point
    d'attention 2). Le destinataire s'enregistre, puis la lettre se régénère : `/preparer` ne
    part qu'une fois l'enregistrement fini, jamais à son départ."""
    from veille import db

    offre_id = fiches["destinataire"]
    nom = "Camille Inventée"
    corps = _simuler_preparation(telephone, offre_id, [
        _etape("pret", url=ANNONCE, dossier=_dossier(**DESTINATAIRE)),
        _etape("pret", url=ANNONCE, genere=True,
               dossier=_dossier(**{**DESTINATAIRE, "contact_nom": nom})),
    ])
    chemins = {f"/api/offres/{offre_id}", f"/api/offres/{offre_id}/preparer"}
    envois: list = []
    telephone.on("request", lambda r: envois.append((urlsplit(r.url).path, r.post_data_json))
                 if r.method == "POST" and urlsplit(r.url).path in chemins else None)
    # L'enregistrement est retenu ; la lecture de la fiche passe.
    retenus: list = []
    telephone.route(f"**/api/offres/{offre_id}", lambda route: retenus.append(route)
                    if route.request.method == "POST" else route.continue_())
    _preparer_depuis_la_fiche(telephone, parcours["url"], offre_id)
    fenetre = telephone.locator("#fenetre")
    expect(_titre(telephone)).to_have_text("Dossier prêt")
    fenetre.get_by_role("button", name="Modifier le destinataire").click()
    expect(fenetre.locator("#d-contact")).to_have_value(DESTINATAIRE["contact_nom"])
    # Régénérer remplace la lettre, même affinée : le bloc le dit (mineure 2 de la revue finale).
    expect(fenetre.locator("#zone-destinataire")).to_contain_text(
        "Régénérer remplace la lettre, même affinée : l'ancienne reste dans l'historique du "
        "dossier.")
    fenetre.locator("#d-contact").fill(nom)
    bouton = fenetre.get_by_role("button", name="Enregistrer et régénérer")
    bouton.click()
    expect(bouton).to_be_disabled()
    for _ in range(100):
        if retenus:
            break
        telephone.wait_for_timeout(50)
    assert len(retenus) == 1
    # Tant que l'enregistrement n'a pas répondu, rien ne régénère.
    telephone.wait_for_timeout(500)
    expect(bouton).to_have_text("Enregistrer et régénérer")
    assert corps == [{}]

    retenus[0].continue_()
    expect(fenetre).to_contain_text(nom)
    expect(fenetre.get_by_role("button", name="Modifier le destinataire")).to_be_visible()

    assert envois == [
        (f"/api/offres/{offre_id}/preparer", {}),
        (f"/api/offres/{offre_id}", {**DESTINATAIRE, "contact_nom": nom}),
        (f"/api/offres/{offre_id}/preparer", {"regenerer": True}),
    ]
    assert corps == [{}, {"regenerer": True}]
    offre = db.lire_offre(offre_id)
    assert {cle: offre[cle] for cle in DESTINATAIRE} == {**DESTINATAIRE, "contact_nom": nom}


def test_sans_paquet_dossier_pret_propose_de_regenerer(telephone, parcours, fiches):
    """Un dossier ancien, ou un paquet tronqué : aucune pièce, aucun zip, et « Régénérer le
    dossier » (décision 12 du plan)."""
    offre_id = fiches["sans_paquet"]
    corps = _simuler_preparation(telephone, offre_id, [
        _etape("pret", url=ANNONCE, dossier=_dossier(pieces=[], archive=False)),
        _etape("pret", url=ANNONCE, genere=True, dossier=_dossier()),
    ])
    _preparer_depuis_la_fiche(telephone, parcours["url"], offre_id)
    fenetre = telephone.locator("#fenetre")
    expect(_titre(telephone)).to_have_text("Dossier prêt")
    expect(fenetre.locator("a[download]")).to_have_count(0)
    expect(fenetre).to_contain_text("Aucune pièce")
    mesures = _cibles(telephone)
    assert "Régénérer le dossier" in [texte for texte, _ in mesures]
    for texte, hauteur in mesures:
        assert hauteur >= DOIGT, (texte, hauteur)
    fenetre.get_by_role("button", name="Régénérer le dossier").click()
    expect(fenetre.get_by_role("link", name="Tout en un zip")).to_be_visible()
    assert corps == [{}, {"regenerer": True}]


def test_dossier_pret_propose_toujours_de_regenerer(telephone, parcours, fiches):
    """Le paquet existe : « Régénérer le dossier », discret, dit ce qu'il remplace, et ne
    régénère qu'une fois confirmé."""
    offre_id = fiches["sans_paquet"]
    corps = _simuler_preparation(telephone, offre_id, [
        _etape("pret", url=ANNONCE, dossier=_dossier()),
        _etape("pret", url=ANNONCE, genere=True, dossier=_dossier()),
    ])
    _preparer_depuis_la_fiche(telephone, parcours["url"], offre_id)
    fenetre = telephone.locator("#fenetre")
    expect(_titre(telephone)).to_have_text("Dossier prêt")
    expect(fenetre.get_by_role("link", name="Tout en un zip")).to_be_visible()
    fenetre.get_by_role("button", name="Régénérer le dossier").click()
    expect(fenetre).to_contain_text("l'ancienne reste dans l'historique du dossier")
    assert corps == [{}]
    for texte, hauteur in _cibles(telephone):
        assert hauteur >= DOIGT, (texte, hauteur)
    _tient_dans_l_ecran(telephone)
    fenetre.get_by_role("button", name="Régénérer maintenant").click()
    # L'écran regénéré : le bouton est revenu, la confirmation est partie.
    expect(fenetre.get_by_role("button", name="Régénérer le dossier")).to_be_visible()
    expect(fenetre.get_by_role("button", name="Régénérer maintenant")).to_have_count(0)
    assert corps == [{}, {"regenerer": True}]


def _simuler_affinement(page, possible: bool) -> None:
    page.route("**/api/affinement", lambda route: route.fulfill(
        status=200, content_type="application/json", body=json.dumps(
            {"possible": possible, "raison": "Raison inventée", "remede": "", "ce_qui_part": ""})))


def test_sans_acces_a_claude_dossier_pret_ne_le_dit_qu_une_fois(telephone, parcours, fiches):
    """La rédaction donne la raison ; « Affiner la lettre », qui en donnerait une autre, s'efface."""
    offre_id = fiches["affiner"]
    _simuler_affinement(telephone, False)
    telephone.route(f"**/api/offres/{offre_id}/redaction", lambda route: route.fulfill(
        status=200, content_type="application/json", body=json.dumps(
            {"possible": False, "raison": "Il manque la clé inventée.", "ce_qui_part": "", "etat": ""})))
    _simuler_preparation(telephone, offre_id, [_etape("pret", url=ANNONCE, dossier=_dossier())])
    with telephone.expect_response("**/api/affinement"):
        _preparer_depuis_la_fiche(telephone, parcours["url"], offre_id)
    expect(telephone.locator("#zone-redaction")).to_have_text("Il manque la clé inventée.")
    expect(telephone.get_by_role("button", name="Affiner la lettre")).to_have_count(0)


def test_affiner_la_lettre_ne_regenere_pas(telephone, parcours, fiches):
    """« Affiner la lettre » montre l'affinement, sans rien régénérer (point reporté 4)."""
    _simuler_affinement(telephone, True)
    offre_id = fiches["affiner"]
    corps = _simuler_preparation(telephone, offre_id, [
        _etape("pret", url=ANNONCE, dossier=_dossier())])
    _preparer_depuis_la_fiche(telephone, parcours["url"], offre_id)
    fenetre = telephone.locator("#fenetre")
    expect(_titre(telephone)).to_have_text("Dossier prêt")
    fenetre.get_by_role("button", name="Affiner la lettre").click()
    expect(fenetre.get_by_role("button", name="Proposer une version affinée")).to_be_visible()
    assert corps == [{}]


def test_la_fiche_je_postule_avec_dossier_mene_au_dossier_pret(telephone, parcours, fiches):
    """« Je l'ai envoyée » et « Dossier prêt › » : ni lien du paquet, ni « Régénérer »
    (décision 12 du plan). « Dossier prêt › » passe par `/preparer`, sans rien demander."""
    offre_id = fiches["vers_pret"]
    corps = _simuler_preparation(telephone, offre_id, [
        _etape("pret", url=ANNONCE, dossier=_dossier())])
    _ouvrir(telephone, parcours["url"])
    telephone.evaluate("id => ouvrirFiche(id)", offre_id)
    fiche = _fiche(telephone, offre_id)
    expect(fiche.locator(".etat-fiche")).to_have_text("Je postule")
    lignes = fiche.locator(".ligne-actions button, .ligne-actions a").all_text_contents()
    assert [t.strip() for t in lignes] == ["Je l'ai envoyée", "Dossier prêt ›"]
    expect(fiche.locator(".ligne-actions a[download]")).to_have_count(0)
    expect(fiche.locator("button", has_text="Régénérer")).to_have_count(0)

    fiche.get_by_role("button", name="Dossier prêt ›").click()
    expect(_titre(telephone)).to_have_text("Dossier prêt")
    assert corps == [{}]


def test_dossier_pret_se_touche_du_doigt_et_tient_dans_l_ecran(telephone, parcours, fiches):
    """Une pièce au nom de 80 caractères sans espace, nommée aussi par un avertissement, et le
    kit provisoire : chaque lien et bouton fait 44 px, et rien ne défile de côté (ADR-0003,
    § 7). Une mesure avant d'ouvrir le destinataire et l'affinement, dont les boutons
    s'effacent ensuite, puis une autre, les deux blocs ouverts."""
    _simuler_affinement(telephone, True)
    offre_id = fiches["doigt"]
    nom = ("Piecejointeinventeeautreslongue" * 3)[:80]
    assert len(nom) == 80 and " " not in nom
    _simuler_preparation(telephone, offre_id, [_etape(
        "pret", url=ANNONCE, genere=True, kit_provisoire=True,
        avertissements=[f"Avertissement inventé : {nom} part sous un autre nom."],
        dossier=_dossier(pieces=[{"nom": nom, "fichier": nom}, PIECES[0]], **DESTINATAIRE))])
    _preparer_depuis_la_fiche(telephone, parcours["url"], offre_id)
    fenetre = telephone.locator("#fenetre")
    expect(_titre(telephone)).to_have_text("Dossier prêt")
    expect(fenetre).to_contain_text("Ton kit de candidature n'est pas branché")
    # Le bloc est seul à dire le kit provisoire : il reprend le remède (décision 16).
    for remede in ("VEILLE_KIT", "/donnees/kit", "gabarits/"):
        expect(fenetre).to_contain_text(remede)

    def mesurer(attendus: tuple[str, ...]) -> None:
        mesures = _cibles(telephone)
        textes = [texte for texte, _ in mesures]
        for attendu in (nom, PIECES[0]["nom"], "Tout en un zip", "Voir l'annonce ›",
                        "Je l'ai envoyée", "Fermer", *attendus):
            assert attendu in textes, attendu
        for texte, hauteur in mesures:
            assert hauteur >= DOIGT, (texte, hauteur)
        _tient_dans_l_ecran(telephone)

    expect(fenetre.get_by_role("button", name="Affiner la lettre")).to_be_visible()
    mesurer(("Modifier le destinataire", "Affiner la lettre", "Régénérer le dossier"))
    fenetre.get_by_role("button", name="Modifier le destinataire").click()
    expect(fenetre.get_by_role("button", name="Enregistrer et régénérer")).to_be_visible()
    fenetre.get_by_role("button", name="Affiner la lettre").click()
    expect(fenetre.get_by_role("button", name="Proposer une version affinée")).to_be_visible()
    mesurer(("Enregistrer et régénérer",))


def test_les_ecrans_de_la_preparation_se_touchent_du_doigt(telephone, parcours, fiches):
    """« Il manque le texte », « Information trop mince » et l'échec, chacun avec un
    avertissement sans espace : au doigt, et dans l'écran (ADR-0003, § 7)."""
    long = "Avertissementinventesansespace" * 4
    ecrans = [
        ("afficherEtapeTexte", "Il manque le texte de l'annonce",
         _etape("texte", message=RAISON_TEXTE, url=ANNONCE, avertissements=[long]),
         ["Ouvrir l'annonce ›", "Préparer avec ce texte", "Générer avec l'extrait"]),
        ("afficherEtapeMince", "Information trop mince pour un dossier sérieux",
         {**_mince(), "avertissements": [long]},
         ["Coller le texte de l'annonce", "Générer quand même"]),
        ("afficherEtapeEchec", "La génération a échoué",
         _etape("echec", message=long, url=ANNONCE, avertissements=[long]), ["Réessayer"]),
    ]
    _ouvrir(telephone, parcours["url"])
    for fonction, titre, etape, boutons in ecrans:
        telephone.evaluate(f"([id, r]) => {fonction}(id, r)", [fiches["doigt"], etape])
        expect(_titre(telephone)).to_have_text(titre)
        mesures = _cibles(telephone)
        textes = [texte for texte, _ in mesures]
        for attendu in (*boutons, "Fermer"):
            assert attendu in textes, (fonction, attendu)
        for texte, hauteur in mesures:
            assert hauteur >= DOIGT, (fonction, texte, hauteur)
        _tient_dans_l_ecran(telephone)


def test_dossier_pret_sans_destinataire_le_dit_et_montre_la_reference(telephone, parcours, fiches):
    """Sans destinataire : la phrase qui le dit, « Ajouter un destinataire », et la référence de
    l'annonce, montrée quand même (arbitrage du tour de correction 1). Avec la note, la phrase
    parle de la lettre ; sans elle (un dossier d'avant le lot 2), de ce qui est enregistré. Avec
    le kit provisoire, son bloc ; sans adresse, pas de « Voir l'annonce › »."""
    reference = DESTINATAIRE["reference_annonce"]
    phrases = {
        "rouge": "La lettre n'a pas de destinataire : elle le laisse en rouge dans le PDF, à "
                 "compléter.",
        "note": "La lettre ne nomme aucun destinataire.",
        "sans_note": "Aucun destinataire n'est enregistré.",
    }
    _ouvrir(telephone, parcours["url"])
    fenetre = telephone.locator("#fenetre")
    for cas, lettre in (("rouge", _MEME), ("note", _MEME), ("sans_note", None)):
        etape = _etape("pret", kit_provisoire=True, dossier=_dossier(
            lettre=lettre, en_rouge=cas == "rouge", reference_annonce=reference))
        telephone.evaluate("([id, r]) => afficherDossierPret(id, r)", [fiches["doigt"], etape])
        expect(_titre(telephone)).to_have_text("Dossier prêt")
        expect(fenetre).to_contain_text(phrases[cas])
        # Sans note, la lettre peut porter un destinataire d'avant : rien n'en est affirmé.
        for autre in set(phrases) - {cas}:
            expect(fenetre).not_to_contain_text(phrases[autre])
        expect(fenetre).not_to_contain_text("Adressée à")
        expect(fenetre).not_to_contain_text("Destinataire enregistré")
        expect(fenetre).to_contain_text(f"Référence de l'annonce : {reference}")
        expect(fenetre.get_by_role("button", name="Ajouter un destinataire")).to_be_visible()
        expect(fenetre.locator("button", has_text="Modifier le destinataire")).to_have_count(0)
        expect(fenetre).to_contain_text("Ton kit de candidature n'est pas branché")
        expect(fenetre.locator("a.lien-annonce")).to_have_count(0)


def test_dossier_pret_sans_note_ne_dit_que_le_destinataire_enregistre(telephone, parcours, fiches):
    """Un dossier d'avant le lot 2 n'a pas de note : rien ne dit ce que porte sa lettre, et
    l'écran dit « Destinataire enregistré », jamais « Adressée à »."""
    etape = _etape("pret", url=ANNONCE, dossier=_dossier(lettre=None, **DESTINATAIRE))
    _ouvrir(telephone, parcours["url"])
    telephone.evaluate("([id, r]) => afficherDossierPret(id, r)", [fiches["doigt"], etape])
    fenetre = telephone.locator("#fenetre")
    expect(_titre(telephone)).to_have_text("Dossier prêt")
    expect(fenetre).to_contain_text(f"Destinataire enregistré : {DESTINATAIRE['contact_nom']}")
    expect(fenetre).not_to_contain_text("Adressée à")
    expect(fenetre).to_contain_text(
        f"Référence de l'annonce : {DESTINATAIRE['reference_annonce']}")
    expect(fenetre.get_by_role("button", name="Modifier le destinataire")).to_be_visible()


def test_dossier_pret_montre_le_destinataire_de_la_lettre_et_dit_l_ecart(
        telephone, parcours, fiches):
    """La vue détaillée a enregistré un autre destinataire, sans régénérer : l'écran montre
    celui que porte la lettre, d'après sa note, et l'avertissement de `dossier_pret` dit
    l'écart et le geste qui le corrige. « Modifier le destinataire » préremplit celui de la
    base, qu'« Enregistrer et régénérer » mettra dans la lettre."""
    from veille.preparation import ECART_DESTINATAIRE

    nom = "Camille Inventée"
    reference = "REF-INVENTEE-2"
    etape = _etape(
        "pret", url=ANNONCE, avertissements=[ECART_DESTINATAIRE],
        dossier=_dossier(lettre=DESTINATAIRE,
                         **{**DESTINATAIRE, "contact_nom": nom, "reference_annonce": reference}))
    _ouvrir(telephone, parcours["url"])
    telephone.evaluate("([id, r]) => afficherDossierPret(id, r)", [fiches["doigt"], etape])
    fenetre = telephone.locator("#fenetre")
    expect(_titre(telephone)).to_have_text("Dossier prêt")
    expect(fenetre.locator(".avert").first).to_have_text(ECART_DESTINATAIRE)
    expect(fenetre).to_contain_text(f"Adressée à {DESTINATAIRE['contact_nom']}")
    expect(fenetre).to_contain_text(
        f"Référence de l'annonce : {DESTINATAIRE['reference_annonce']}")
    expect(fenetre).not_to_contain_text(nom)
    expect(fenetre).not_to_contain_text(reference)
    fenetre.get_by_role("button", name="Modifier le destinataire").click()
    expect(fenetre.locator("#d-contact")).to_have_value(nom)
    expect(fenetre.locator("#d-reference")).to_have_value(reference)
    expect(fenetre.get_by_role("button", name="Enregistrer et régénérer")).to_be_visible()


def test_un_ecart_sur_la_seule_reference_propose_de_modifier(telephone, parcours, fiches):
    """Ni la lettre ni la base n'ont de nom : l'écart ne porte que sur la référence, et le bouton
    est celui que nomme l'avertissement, « Modifier le destinataire »."""
    from veille.preparation import ECART_DESTINATAIRE

    etape = _etape(
        "pret", url=ANNONCE, avertissements=[ECART_DESTINATAIRE],
        dossier=_dossier(lettre={**_dossier()["destinataire"], "reference_annonce": "REF-A"},
                         reference_annonce="REF-B"))
    _ouvrir(telephone, parcours["url"])
    telephone.evaluate("([id, r]) => afficherDossierPret(id, r)", [fiches["doigt"], etape])
    fenetre = telephone.locator("#fenetre")
    expect(fenetre).to_contain_text("La lettre ne nomme aucun destinataire")
    expect(fenetre).to_contain_text("Référence de l'annonce : REF-A")
    expect(fenetre.get_by_role("button", name="Modifier le destinataire")).to_be_visible()
    expect(fenetre.locator("button", has_text="Ajouter un destinataire")).to_have_count(0)


def test_une_preparation_en_cours_rend_le_bouton(telephone, parcours, fiches, console_attendue):
    """Un 409 `preparation_en_cours` : la phrase d'`ERREURS_API`, puis le bouton rendu actif sous
    son libellé, et qui le garde (le minuteur est arrêté) : un bouton figé sur « Préparation… »
    obligerait à recharger la page au téléphone."""
    console_attendue.append("status of 409 (Conflict)")
    offre_id = fiches["en_cours"]
    telephone.route(f"**/api/offres/{offre_id}/preparer", lambda route: route.fulfill(
        status=409, content_type="application/json",
        body=json.dumps({"erreur": "preparation_en_cours"})))
    _ouvrir(telephone, parcours["url"])
    telephone.evaluate("id => ouvrirFiche(id)", offre_id)
    bouton = _fiche(telephone, offre_id).locator('.ligne-actions [data-action="preparer"]')
    expect(bouton).to_have_text("Dossier prêt ›")
    bouton.click()
    expect(telephone.locator(".message.erreur")).to_have_text(
        "La préparation de cette offre tourne déjà : attends qu'elle finisse.")
    expect(bouton).to_be_enabled()
    expect(bouton).to_have_text("Dossier prêt ›")
    # Plus d'une seconde après : un minuteur resté en marche aurait réécrit le libellé.
    telephone.wait_for_timeout(1500)
    assert bouton.text_content().strip() == "Dossier prêt ›"
    assert bouton.is_enabled()


def test_un_ecran_regenere_s_ouvre_en_haut(telephone, parcours, fiches):
    """« Enregistrer et régénérer », touché au bas d'un écran allongé par le destinataire :
    l'écran régénéré s'ouvre en haut, sur ses avertissements (décision 6 : seul le passage qui
    génère les porte), pas défilé vers le bas."""
    offre_id = fiches["defiler"]
    pieces = [{"nom": f"Piece-inventee-{n}.pdf", "fichier": f"piece-{n}.pdf"} for n in range(12)]
    nom = "Camille Inventée"
    _simuler_preparation(telephone, offre_id, [
        _etape("pret", url=ANNONCE, dossier=_dossier(pieces=pieces, **DESTINATAIRE)),
        _etape("pret", url=ANNONCE, genere=True, avertissements=[ALERTE],
               dossier=_dossier(pieces=pieces, **{**DESTINATAIRE, "contact_nom": nom})),
    ])
    _preparer_depuis_la_fiche(telephone, parcours["url"], offre_id)
    fenetre = telephone.locator("#fenetre")
    expect(_titre(telephone)).to_have_text("Dossier prêt")
    fenetre.get_by_role("button", name="Modifier le destinataire").click()
    expect(fenetre.get_by_role("button", name="Enregistrer et régénérer")).to_be_visible()
    # C'est la fenêtre qui défile, pas la page.
    assert fenetre.evaluate("f => f.scrollHeight > f.clientHeight")
    fenetre.evaluate("f => { f.scrollTop = f.scrollHeight; }")
    assert fenetre.evaluate("f => f.scrollTop") > 0
    fenetre.get_by_role("button", name="Enregistrer et régénérer").click()
    expect(fenetre).to_contain_text(nom)
    expect(fenetre).to_contain_text(ALERTE)
    # L'écran régénéré défile encore : sans retour en haut, il resterait défilé.
    assert fenetre.evaluate("f => f.scrollHeight > f.clientHeight")
    assert fenetre.evaluate("f => f.scrollTop") == 0


def test_la_relance_fait_choisir_la_langue_puis_se_redige(telephone, parcours, fiches):
    """La route est simulée (la console des tests refuse l'exemple) ; le choix, lui, s'enregistre
    vraiment, et la seconde lecture rend la relance de la langue enregistrée."""
    from veille import db
    from veille.relance import Relance

    offre_id = fiches["envoyee"]

    def servir(route):
        langue = db.lire_offre(offre_id)["langue_choisie"] or ""
        corps = Relance(langue_choisie=langue, texte=f"Relance inventée ({langue}).") if langue \
            else Relance(langue_a_choisir=True, avertissements=["Choisis la langue."])
        route.fulfill(status=200, content_type="application/json",
                      body=json.dumps(corps.as_dict(), ensure_ascii=False))

    telephone.route(re.compile(rf"/api/offres/{offre_id}/relance$"), servir)
    _ouvrir_candidatures(telephone, parcours["url"])
    _ligne_candidature(telephone, "envoyee", offre_id).click()
    _fiche(telephone, offre_id).locator('[data-action="relance"]').click()
    fenetre = telephone.locator("#fenetre-contenu")
    boutons = fenetre.locator(".choix-langue button")
    expect(boutons).to_have_text(["Français", "Anglais"])
    for bouton in boutons.all():
        assert bouton.bounding_box()["height"] >= 44
    expect(fenetre.locator("#texte-relance")).to_have_count(0)

    boutons.nth(1).click()
    expect(fenetre.locator("#texte-relance")).to_have_value("Relance inventée (en).")
    assert db.lire_offre(offre_id)["langue_choisie"] == "en"

    # Un choix se corrige : seule l'autre langue est proposée.
    expect(boutons).to_have_text(["Français"])
    boutons.click()
    expect(fenetre.locator("#texte-relance")).to_have_value("Relance inventée (fr).")
    expect(boutons).to_have_text(["Anglais"])


def test_un_passage_de_la_relance_se_touche_puis_se_remplace(telephone, parcours, fiches):
    """Les boutons de l'éditeur de la lettre servent la relance : aucun crochet à viser."""
    from veille.relance import Relance

    offre_id = fiches["envoyee"]
    texte = "Bonjour [[civilité du contact - À COMPLÉTER]],\n\n[[un fait nouveau, ou rien]]\n\nMerci."
    corps = Relance(texte=texte, gabarit="relance.md").as_dict()
    telephone.route(re.compile(rf"/api/offres/{offre_id}/relance$"), lambda route: route.fulfill(
        status=200, content_type="application/json", body=json.dumps(corps, ensure_ascii=False)))
    _ouvrir_candidatures(telephone, parcours["url"])
    _ligne_candidature(telephone, "envoyee", offre_id).click()
    _fiche(telephone, offre_id).locator('[data-action="relance"]').click()
    passages = telephone.locator("#marqueurs-relance button")
    expect(passages).to_have_text(["civilité du contact", "un fait nouveau, ou rien"])
    for bouton in passages.all():
        assert bouton.bounding_box()["height"] >= 44
    passages.first.click()
    telephone.keyboard.type("Madame")
    zone = telephone.locator("#texte-relance")
    expect(zone).to_have_value("Bonjour Madame,\n\n[[un fait nouveau, ou rien]]\n\nMerci.")
    passages.click()
    telephone.keyboard.press("Backspace")
    expect(passages).to_have_count(0)


def test_la_lettre_se_lit_sur_dossier_pret(telephone, parcours, fiches):
    """Le volet se charge à l'ouverture, et se relit à chaque fois : un affinement a pu changer la
    lettre. Sans lettre, pas de volet."""
    offre_id = fiches["doigt"]
    versions = ["<p>Première version.</p>",
                '<p>Seconde version, <span class="acompleter">[trou]</span>.</p>']
    telephone.route(f"**/api/offres/{offre_id}/lettre/lecture", lambda route: route.fulfill(
        status=200, content_type="application/json",
        body=json.dumps({"html": versions.pop(0)}, ensure_ascii=False)))
    _ouvrir(telephone, parcours["url"])
    montrer = "([id, r]) => afficherDossierPret(id, r)"
    telephone.evaluate(montrer, [offre_id, _etape("pret", dossier=_dossier())])
    volet = telephone.locator("#volet-lettre")
    expect(volet).to_have_count(0)

    telephone.evaluate(montrer, [offre_id, _etape("pret", dossier=_dossier(lisible=True))])
    resume = volet.locator("summary")
    expect(resume).to_have_text("Lire la lettre")
    assert resume.bounding_box()["height"] >= 44
    assert len(versions) == 2, "rien ne se charge avant l'ouverture"
    resume.click()
    expect(volet.locator(".lettre-lue")).to_have_text("Première version.")
    resume.click()
    resume.click()
    expect(volet.locator(".lettre-lue")).to_have_text("Seconde version, [trou].")
    expect(volet.locator(".acompleter")).to_have_count(1)
    _tient_dans_l_ecran(telephone)


def test_documents_montre_le_paquet_d_envoi_et_replie_le_reste(telephone, parcours):
    def fichier(nom, envoi=False):
        return {"nom": nom, "contexte": "", "taille": "1 ko", "modifie_le": "01/01/2026",
                "envoi": envoi}

    dossiers = [
        {"dossier": "d1", "titre": "Poste inventé", "employeur": "", "statut": "",
         "cree_le": "01/01/2026",
         "fichiers": [fichier("cv.fr.pdf"), fichier("Inventee-candidature.zip", True)]},
        {"dossier": "d2", "titre": "Poste ancien", "employeur": "", "statut": "",
         "cree_le": "01/01/2026", "fichiers": [fichier("fiche-offre.md")]},
    ]
    telephone.route("**/api/documents/dossiers", lambda route: route.fulfill(
        status=200, content_type="application/json",
        body=json.dumps({"dossiers": dossiers}, ensure_ascii=False)))
    _ouvrir(telephone, parcours["url"])
    telephone.evaluate("afficherVue('documents')")
    vue = telephone.locator("#contenu-documents")
    expect(vue.get_by_role("link", name="Inventee-candidature.zip")).to_be_visible()
    expect(vue.locator("summary")).to_have_text(
        ["Le reste du dossier (1)", "Les fichiers du dossier (1)"])
    expect(vue.get_by_role("link", name="cv.fr.pdf")).to_be_hidden()
    vue.locator("summary").first.click()
    expect(vue.get_by_role("link", name="cv.fr.pdf")).to_be_visible()
