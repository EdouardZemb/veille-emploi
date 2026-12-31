"""Retoucher la lettre d'un dossier : le texte, l'historique, le PDF et les paquets."""

from __future__ import annotations

import html
import shutil
import tempfile
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from veille import app as module_app
from veille import db, documents, dossier, lettre, porte, preparation, rendu, retouche
from veille.app import app
from veille.models import Offre

from tests.aide_session import connecter

LETTRE = """Camille Exemple

Alex Inventé
1 rue Inventée

Madame, Monsieur,

<!-- Note du gabarit : pourquoi cet employeur. -->

Je postule au poste inventé, auprès de [[contact - A COMPLETER]].

Camille Exemple

---

Pour toi, pas pour le recruteur : une note interne.
"""
MONTRES = [
    "Camille Exemple", "Alex Inventé\n1 rue Inventée", "Madame, Monsieur,",
    "Je postule au poste inventé, auprès de [[contact - A COMPLETER]].", "Camille Exemple",
]
RETOUCHEE = "Madame, Monsieur,\n\nUne phrase écrite de ma main.\n\nCamille Exemple"
NOTE = {"contact_nom": "Alex Inventé", "contact_civilite": "",
        "adresse_entreprise": "1 rue Inventée\n68000 Exempleville", "reference_annonce": ""}


@pytest.fixture(autouse=True)
def _base_propre(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "CHEMIN_DB", tmp_path / "veille.sqlite3")
    # Un dossier court, pour MAX_PATH sous Windows (voir test_preparation_api).
    court = Path(tempfile.mkdtemp(prefix="vr"))
    monkeypatch.setattr(dossier, "CHEMIN_DOSSIERS", court)
    monkeypatch.setattr(documents, "CHEMIN_DOSSIERS", court)
    db.initialiser()
    yield
    shutil.rmtree(court, ignore_errors=True)


@pytest.fixture
def pdf(monkeypatch):
    """Le rendu simulé : le PDF porte le texte de la lettre, et `pdf["ok"]` le met en panne."""
    etat = {"ok": True}

    def ecrire(markdown, destination):
        if not etat["ok"]:
            return rendu.Rendu(None, False, "panne inventée du rendu")
        Path(destination).write_text(markdown, encoding="utf-8")
        return rendu.Rendu(destination, True)

    monkeypatch.setattr(rendu, "lettre_en_pdf", ecrire)
    return etat


@pytest.fixture
def client(_base_propre):
    with TestClient(app, follow_redirects=False) as c:
        connecter(c)
        yield c


def _offre(texte: str | None = LETTRE, statut: str = "interessante") -> tuple[int, Path]:
    offre_id, _ = db.enregistrer_offre(Offre(
        titre="Poste inventé", employeur="Société inventée", lieu="Exempleville",
        description="Nous recherchons une personne pour les tests de la société, avec une équipe et "
                    "des outils inventés pour le poste.", url="https://offres.exemple.invalid/retouche",
        source="test"))
    repertoire = dossier.CHEMIN_DOSSIERS / "dossier-invente"
    repertoire.mkdir()
    if texte is not None:
        (repertoire / lettre.NOM_LETTRE).write_text(texte, encoding="utf-8")
    db.changer_statut(offre_id, statut)
    db.maj_champs(offre_id, dossier_chemin=str(repertoire))
    return offre_id, repertoire


def _sur_le_disque(repertoire: Path) -> str:
    return (repertoire / lettre.NOM_LETTRE).read_text(encoding="utf-8")


def _nom_lettre() -> str:
    return f"{rendu.prefixe()}-Lettre-de-motivation.pdf"


def test_l_editeur_montre_les_paragraphes_du_pdf_et_n_ecrit_rien():
    offre_id, repertoire = _offre()
    assert retouche.ouvrir(offre_id) == {
        "paragraphes": MONTRES, "empreinte": lettre.empreinte(LETTRE), "retouchee": False}
    assert [f.name for f in repertoire.iterdir()] == [lettre.NOM_LETTRE]


def test_enregistrer_ecrit_la_lettre_et_garde_l_ancienne(pdf):
    offre_id, repertoire = _offre()
    e = retouche.enregistrer(offre_id, RETOUCHEE)
    assert e.etape == "pret"
    assert e.url == "https://offres.exemple.invalid/retouche"
    assert e.dossier["retouchee"] is True
    assert _sur_le_disque(repertoire) == RETOUCHEE
    versions = lettre.versions(repertoire)
    assert [v.etiquette for v in versions] == ["assemblee", "redigee"]
    # L'ancienne entière, notes du gabarit comprises.
    assert lettre.texte_de_version(repertoire, 1) == LETTRE
    assert lettre.texte_de_version(repertoire, 2) == RETOUCHEE
    assert retouche.ouvrir(offre_id)["paragraphes"] == RETOUCHEE.split("\n\n")


def test_la_provenance_distingue_ce_qu_il_a_ecrit(pdf):
    offre_id, repertoire = _offre()
    retouche.enregistrer(offre_id, RETOUCHEE)
    origines = {p.texte: p.origine for p in lettre.lire(repertoire).paragraphes}
    assert origines == {"Madame, Monsieur,": "gabarit", "Une phrase écrite de ma main.": "edouard",
                        "Camille Exemple": "gabarit"}


def test_une_ligne_vide_separe_et_un_paragraphe_vide_disparait(pdf):
    offre_id, repertoire = _offre()
    retouche.enregistrer(offre_id, "Un.\r\n  \r\n\r\n\r\nDeux,\r\nsur deux lignes.\n\n   \n\n")
    assert _sur_le_disque(repertoire) == "Un.\n\nDeux,\nsur deux lignes."


def test_un_texte_inchange_ne_cree_pas_de_version_et_garde_les_notes(pdf):
    offre_id, repertoire = _offre()
    e = retouche.enregistrer(offre_id, "\n\n".join(MONTRES))
    assert _sur_le_disque(repertoire) == LETTRE
    assert lettre.versions(repertoire) == []
    assert e.dossier["retouchee"] is False


def test_une_seconde_retouche_ne_range_pas_deux_fois_la_premiere(pdf):
    offre_id, repertoire = _offre()
    retouche.enregistrer(offre_id, RETOUCHEE)
    retouche.enregistrer(offre_id, RETOUCHEE + "\n\nEncore.")
    assert [v.etiquette for v in lettre.versions(repertoire)] == ["assemblee", "redigee", "redigee"]


def test_le_pdf_et_les_deux_paquets_portent_la_retouche(pdf):
    offre_id, repertoire = _offre()
    (repertoire / "cv.fr.pdf").write_bytes(b"cv invente")
    (repertoire / "photo.png").write_bytes(b"image inventee")
    (repertoire / "fiche-offre.md").write_text("score invente", encoding="utf-8")
    complet = repertoire / f"{repertoire.name}-DOSSIER-COMPLET.zip"
    contenus = [lettre.NOM_LETTRE, "photo.png", "fiche-offre.md", _nom_lettre()]
    with zipfile.ZipFile(complet, "w") as z:
        for nom in contenus:
            z.writestr(nom, "ancien")
    e = retouche.enregistrer(offre_id, RETOUCHEE)
    with zipfile.ZipFile(repertoire / f"{rendu.prefixe()}-candidature.zip") as z:
        # Ni fiche, ni image : ce que `generer` envoie, rien de plus.
        assert sorted(z.namelist()) == sorted([_nom_lettre(), rendu.nom_pour_envoi("cv.fr.pdf")])
        assert z.read(_nom_lettre()).decode() == RETOUCHEE
    with zipfile.ZipFile(complet) as z:
        assert z.namelist() == contenus
        assert z.read(lettre.NOM_LETTRE).decode() == RETOUCHEE
        assert z.read(_nom_lettre()).decode() == RETOUCHEE
        assert z.read("photo.png") == b"image inventee"
    assert e.avertissements == []


def test_un_rendu_en_panne_garde_le_texte_et_le_dit_jusqu_au_suivant(pdf):
    offre_id, repertoire = _offre()
    pdf["ok"] = False
    e = retouche.enregistrer(offre_id, RETOUCHEE)
    assert _sur_le_disque(repertoire) == RETOUCHEE
    assert preparation.PDF_A_REFAIRE in e.avertissements
    assert preparation.PDF_A_REFAIRE in preparation.preparer(offre_id).avertissements
    # Le même texte, enregistré de nouveau, refait le PDF.
    pdf["ok"] = True
    e = retouche.enregistrer(offre_id, RETOUCHEE)
    assert preparation.PDF_A_REFAIRE not in e.avertissements
    assert [v.etiquette for v in lettre.versions(repertoire)] == ["assemblee", "redigee"]


def test_les_fichiers_de_l_editeur_ne_partent_jamais(pdf):
    offre_id, repertoire = _offre()
    retouche.enregistrer(offre_id, RETOUCHEE)
    pdf["ok"] = False
    e = retouche.enregistrer(offre_id, RETOUCHEE + "\n\nEncore.")
    internes = {lettre.NOM_META, lettre.NOM_PDF_A_REFAIRE, lettre.NOM_HISTORIQUE}
    assert internes <= {f.name for f in repertoire.iterdir()}
    assert internes <= set(lettre.JAMAIS_AU_RECRUTEUR)
    assert not internes & {p["fichier"] for p in e.dossier["pieces"]}
    [ligne] = documents.lister_dossiers()
    assert not internes & {f["nom"] for f in ligne["fichiers"]}


@pytest.mark.parametrize("texte, gardee", [
    ("Alex Inventé\n1 rue Inventée\n\nAutre phrase, [[contact - A COMPLETER]].", True),
    # Le nom est parti, puis une ligne de l'adresse.
    ("1 rue Inventée\n\nAutre phrase, [[contact - A COMPLETER]].", False),
    ("Alex Inventé\n\nAutre phrase, [[contact - A COMPLETER]].", False),
    # Un marqueur complété : il a pu écrire le nom lui-même.
    ("Alex Inventé\n1 rue Inventée\n\nAutre phrase, Dominique.", False),
])
def test_la_note_du_destinataire_part_quand_elle_ne_decrit_plus_la_lettre(pdf, texte, gardee):
    offre_id, repertoire = _offre()
    dossier.ecrire_note_destinataire(repertoire, NOTE)
    e = retouche.enregistrer(offre_id, texte)
    assert e.dossier["destinataire_lettre"] == (NOTE if gardee else None)


def test_une_meta_illisible_n_empeche_pas_d_enregistrer(pdf):
    for contenu in ("{ tronque", "[]", '{"paragraphes": [3]}'):
        offre_id, repertoire = _offre()
        (repertoire / lettre.NOM_META).write_text(contenu, encoding="utf-8")
        retouche.enregistrer(offre_id, RETOUCHEE)
        assert _sur_le_disque(repertoire) == RETOUCHEE, contenu
        assert lettre.lire(repertoire).etat == "redigee"
        shutil.rmtree(repertoire)


# --------------------------------------------------------------------------
# Ce que « Dossier prêt » dit du texte, sans rien bloquer
# --------------------------------------------------------------------------


def test_une_lettre_vide_s_enregistre_et_se_dit(pdf):
    offre_id, repertoire = _offre()
    e = retouche.enregistrer(offre_id, "  \n\n ")
    assert _sur_le_disque(repertoire) == ""
    assert any(a.startswith("La lettre est vide") for a in e.avertissements)
    assert retouche.ouvrir(offre_id)["paragraphes"] == []


def test_une_formule_prise_pour_une_note_se_dit_et_ne_perd_pas_la_suite(pdf):
    """Le PDF s'arrête à la formule : l'écran le dit, et l'éditeur montre pourtant toute la lettre."""
    texte = "Madame, Monsieur,\n\nVous demandez de ne pas envoyer de photo.\n\nCamille Exemple"
    offre_id, _ = _offre()
    e = retouche.enregistrer(offre_id, texte)
    [alerte] = [a for a in e.avertissements if a.startswith("Le PDF s'arrête")]
    assert "Vous demandez de ne pas envoyer de photo." in alerte
    assert retouche.ouvrir(offre_id)["paragraphes"] == texte.split("\n\n")


def test_la_note_interne_du_gabarit_ne_se_dit_pas():
    _, repertoire = _offre()
    assert porte.alertes_du_texte(repertoire) == []


def test_une_affirmation_interdite_ne_se_cherche_que_dans_ce_que_le_pdf_montre():
    """La note du gabarit rappelle ce qu'il ne faut pas écrire : elle n'affirme rien."""
    from veille import preferences

    [regle, *_], _ = preferences.affirmations_refusees()
    _, repertoire = _offre()
    chemin = repertoire / lettre.NOM_LETTRE
    texte = chemin.read_text(encoding="utf-8")
    chemin.write_text(f"{texte}\n\n<!-- Pour toi.\n\nNe jamais écrire {regle.motifs[0]}. -->\n", encoding="utf-8")
    assert porte.alertes_du_texte(repertoire) == []
    chemin.write_text(texte.replace("Madame, Monsieur,", f"Madame, Monsieur,\n\nJe suis {regle.motifs[0]}.", 1),
                      encoding="utf-8")
    assert any(a.startswith("La lettre affirme") for a in porte.alertes_du_texte(repertoire))


def test_une_affirmation_interdite_se_dit_sans_bloquer(pdf):
    from veille import preferences

    [regle, *_], _ = preferences.affirmations_refusees()
    offre_id, repertoire = _offre()
    texte = f"Madame, Monsieur,\n\nJe suis {regle.motifs[0]}."
    e = retouche.enregistrer(offre_id, texte)
    assert _sur_le_disque(repertoire) == texte
    [alerte] = [a for a in e.avertissements if a.startswith("La lettre affirme")]
    assert regle.libelle in alerte


# --------------------------------------------------------------------------
# Régénérer, ou revenir : la lettre n'est plus la sienne
# --------------------------------------------------------------------------


def test_regenerer_remplace_la_retouche_et_la_garde_dans_l_historique(pdf):
    offre_id, repertoire = _offre()
    assert preparation.preparer(offre_id, regenerer=True).etape == "pret"
    repertoire = dossier.chemin_du_dossier(db.lire_offre(offre_id))
    pdf["ok"] = False
    assert retouche.enregistrer(offre_id, RETOUCHEE).dossier["retouchee"] is True
    pdf["ok"] = True
    e = preparation.preparer(offre_id, regenerer=True)
    assert e.dossier["retouchee"] is False
    assert preparation.PDF_A_REFAIRE not in e.avertissements
    assert RETOUCHEE in [lettre.texte_de_version(repertoire, v.numero)
                         for v in lettre.versions(repertoire)]


def test_revenir_a_l_assemblee_ne_la_dit_plus_retouchee(pdf, client):
    offre_id, repertoire = _offre()
    retouche.enregistrer(offre_id, RETOUCHEE)
    assert client.post(f"/api/offres/{offre_id}/affiner/annuler").status_code == 200
    assert _sur_le_disque(repertoire) == LETTRE
    assert lettre.est_retouchee(repertoire) is False


# --------------------------------------------------------------------------
# Les routes
# --------------------------------------------------------------------------


def test_les_routes_exigent_la_session():
    with TestClient(app, follow_redirects=False) as c:
        assert c.get("/api/offres/1/lettre").status_code == 401
        r = c.post("/api/offres/1/lettre", json={"texte": "x"}, headers={"Origin": "http://testserver"})
        assert r.status_code == 401


def test_la_route_lit_puis_enregistre(pdf, client):
    offre_id, repertoire = _offre()
    assert client.get(f"/api/offres/{offre_id}/lettre").json()["paragraphes"] == MONTRES
    r = client.post(f"/api/offres/{offre_id}/lettre", json={"texte": RETOUCHEE})
    assert r.status_code == 200
    assert r.json()["etape"] == "pret"
    assert _sur_le_disque(repertoire) == RETOUCHEE


@pytest.mark.parametrize("methode", ["get", "post"])
def test_sans_lettre_ou_sans_offre_la_route_rend_404(client, methode):
    corps = {"json": {"texte": "x"}} if methode == "post" else {}
    assert getattr(client, methode)("/api/offres/999/lettre", **corps).status_code == 404
    offre_id, _ = _offre(texte=None)
    r = getattr(client, methode)(f"/api/offres/{offre_id}/lettre", **corps)
    assert r.status_code == 404
    assert "lettre" in r.json()["detail"]


def test_une_candidature_envoyee_ne_se_retouche_plus(client):
    offre_id, repertoire = _offre(statut="candidature_envoyee")
    r = client.post(f"/api/offres/{offre_id}/lettre", json={"texte": RETOUCHEE})
    assert (r.status_code, r.json()["erreur"]) == (409, "etat_incompatible")
    assert _sur_le_disque(repertoire) == LETTRE


def test_enregistrer_attend_la_fin_d_une_preparation(client):
    offre_id, repertoire = _offre()
    with module_app._seule_a_ecrire_le_dossier(offre_id):
        r = client.post(f"/api/offres/{offre_id}/lettre", json={"texte": RETOUCHEE})
        assert (r.status_code, r.json()["erreur"]) == (409, "preparation_en_cours")
    assert _sur_le_disque(repertoire) == LETTRE
    assert offre_id not in module_app._EN_PREPARATION


# --------------------------------------------------------------------------
# Les versions d'avant
# --------------------------------------------------------------------------


def test_les_versions_d_avant_se_lisent_de_la_plus_recente_a_la_plus_ancienne(pdf):
    offre_id, repertoire = _offre()
    assert retouche.versions(offre_id) == []
    retouche.enregistrer(offre_id, RETOUCHEE)
    retouche.enregistrer(offre_id, "Une autre lettre.")
    avant = sorted(f.name for f in repertoire.rglob("*"))
    vues = retouche.versions(offre_id)
    assert [(v["numero"], v["libelle"], v["paragraphes"]) for v in vues] == [
        (2, "retouchée", RETOUCHEE.split("\n\n")), (1, "générée", MONTRES)]
    assert vues[0]["date"] == lettre.versions(repertoire)[1].lisible
    assert sorted(f.name for f in repertoire.rglob("*")) == avant


def test_une_version_reprise_n_en_efface_aucune_et_ne_parait_qu_une_fois(pdf):
    offre_id, repertoire = _offre()
    retouche.enregistrer(offre_id, RETOUCHEE)
    retouche.enregistrer(offre_id, "Une autre lettre.")
    retouche.enregistrer(offre_id, "\n\n".join(retouche.versions(offre_id)[0]["paragraphes"]))
    assert _sur_le_disque(repertoire) == RETOUCHEE
    assert len(lettre.versions(repertoire)) == 4
    # La lettre en place, rangée deux fois dans l'historique, n'est pas une version d'avant.
    assert [v["paragraphes"] for v in retouche.versions(offre_id)] == [["Une autre lettre."], MONTRES]


def test_deux_versions_de_la_meme_minute_se_distinguent(pdf, monkeypatch):
    monkeypatch.setattr(lettre.Version, "lisible", "28/12 07:44")
    offre_id, _ = _offre()
    for texte in ("Une lettre.", "Une autre lettre.", "Une dernière lettre."):
        retouche.enregistrer(offre_id, texte)
    assert [(v["date"], v["libelle"]) for v in retouche.versions(offre_id)] == [
        ("28/12 07:44 (n° 3)", "retouchée"), ("28/12 07:44 (n° 2)", "retouchée"),
        ("28/12 07:44", "générée")]


def test_une_version_retouchee_se_montre_entiere(pdf):
    texte = "Bonjour,\n\nVous demandez de ne pas envoyer de photo.\n\nCamille Exemple"
    offre_id, _ = _offre()
    retouche.enregistrer(offre_id, texte)
    retouche.enregistrer(offre_id, "Une autre lettre.")
    assert retouche.versions(offre_id)[0]["paragraphes"] == texte.split("\n\n")


def test_une_version_retouchee_rangee_deux_fois_reste_entiere(pdf):
    """Régénérer range la retouche une seconde fois, sous l'étiquette de la régénération."""
    texte = "Bonjour,\n\nVous demandez de ne pas envoyer de photo.\n\nCamille Exemple"
    offre_id, repertoire = _offre()
    retouche.enregistrer(offre_id, texte)
    lettre.historiser(repertoire, preparation.ETIQUETTE_REGENERATION)
    (repertoire / lettre.NOM_LETTRE).write_text("Une lettre refaite.", encoding="utf-8")
    assert [v["paragraphes"] for v in retouche.versions(offre_id)] == [texte.split("\n\n"), MONTRES]


def test_la_route_des_versions(pdf, client):
    offre_id, _ = _offre()
    client.post(f"/api/offres/{offre_id}/lettre", json={"texte": RETOUCHEE})
    [version] = client.get(f"/api/offres/{offre_id}/lettre/versions").json()["versions"]
    assert version["paragraphes"] == MONTRES
    assert client.get("/api/offres/999/lettre/versions").status_code == 404
    client.cookies.clear()
    assert client.get(f"/api/offres/{offre_id}/lettre/versions").status_code == 401


def test_une_lettre_changee_entre_temps_ne_se_remplace_pas_sans_le_dire(pdf, client):
    offre_id, repertoire = _offre()
    route = f"/api/offres/{offre_id}/lettre"
    depart = client.get(route).json()["empreinte"]
    retouche.enregistrer(offre_id, "Une autre lettre.")
    r = client.post(route, json={"texte": RETOUCHEE, "depart": depart})
    assert (r.status_code, r.json()) == (409, {"erreur": "lettre_changee"})
    assert _sur_le_disque(repertoire) == "Une autre lettre."
    # Le même texte que la lettre en place : une réponse perdue se rejoue.
    assert client.post(route, json={"texte": "Une autre lettre.", "depart": depart}).status_code == 200
    depart = client.get(route).json()["empreinte"]
    assert client.post(route, json={"texte": RETOUCHEE, "depart": depart}).status_code == 200
    assert _sur_le_disque(repertoire) == RETOUCHEE
    assert retouche.versions(offre_id)[0]["paragraphes"] == ["Une autre lettre."]


ANCIEN = {"contact_nom": "Marie Durand", "contact_civilite": "Madame Durand",
          "adresse_entreprise": "9 rue Inventée\nBâle", "reference_annonce": ""}
NOUVEAU = {"contact_nom": "Anne Petit", "contact_civilite": "Madame Petit",
           "adresse_entreprise": "1 rue Fictive\nColmar", "reference_annonce": "R-2"}


@pytest.mark.parametrize("avant, apres", [
    ("auprès de Marie Durand, de l'équipe", "auprès d'Anne Petit, de l'équipe"),
    ("Madame Durand,", "Madame Petit,"),
    ("9 rue Inventée\nBâle", "1 rue Fictive\nColmar"),
    ("de [[nom du contact - À COMPLÉTER]]", "d'Anne Petit"),
    ("de [[contact - A COMPLETER]]", "d'Anne Petit"),
    ("Réf. [[référence de l'annonce - À COMPLÉTER]]", "Réf. R-2"),
    ("Durandal, [[ta ville]]", "Durandal, [[ta ville]]"),
])
def test_le_destinataire_se_met_dans_le_texte_sans_toucher_au_reste(avant, apres):
    offre_id, repertoire = _offre()
    db.maj_champs(offre_id, **NOUVEAU)
    r = retouche.poser_destinataire(offre_id, ["Mon texte.", avant], [ANCIEN])
    assert r["paragraphes"] == ["Mon texte.", apres]
    assert bool(r["remplacements"]) == (avant != apres)
    assert _sur_le_disque(repertoire) == LETTRE


def test_un_destinataire_change_ou_vide_defait_l_accord_d_avant():
    offre_id, _ = _offre()
    db.maj_champs(offre_id, **(ANCIEN | {"contact_civilite": ""}))
    r = retouche.poser_destinataire(offre_id, ["La part d'Anne Petit", "Madame Petit, réf. R-2"], [NOUVEAU])
    # Le champ vidé redevient un passage à compléter ; la référence n'en a pas.
    assert r["paragraphes"] == ["La part de Marie Durand",
                                "[[civilité du contact - À COMPLÉTER]], réf. R-2"]


def test_un_passage_a_completer_garde_son_apostrophe_dans_le_pdf():
    """Le texte du marqueur s'échappait deux fois : le PDF imprimait « l&#x27;entreprise »."""
    rendu_html = rendu.lettre_en_html("[[adresse de l'entreprise - À COMPLÉTER]] <b>")
    assert html.unescape(rendu_html) == (
        '<p><span class="acompleter">[adresse de l\'entreprise - À COMPLÉTER]</span> <b></p>')
    assert "<b>" not in rendu_html


COURT = {"contact_nom": "Rose", "contact_civilite": "Madame", "adresse_entreprise": "Bâle",
         "reference_annonce": ""}
COURT_APRES = {"contact_nom": "Bruno Petit", "contact_civilite": "Monsieur",
               "adresse_entreprise": "Colmar", "reference_annonce": ""}


@pytest.mark.parametrize("avant, apres", [
    ("Madame,", "Monsieur,"),
    ("Je vous prie d'agréer, Madame, mes salutations.", "Je vous prie d'agréer, Monsieur, mes salutations."),
    ("À l'attention de Madame Rose", "À l'attention de Monsieur Bruno Petit"),
    ("Madame [[nom du contact - À COMPLÉTER]]", "Monsieur Bruno Petit"),
    ("auprès de Rose, par écrit", "auprès de Bruno Petit, par écrit"),
    ("Bâle", "Colmar"),
    # Un mot de la lettre n'est pas le destinataire.
    ("Je vous prie d'agréer, Madame, Monsieur, mes salutations.", None),
    ("Monsieur, Madame,", None),
    ("Madame,\nMonsieur,", None),
    ("Madame ou Monsieur,", None),
    ("Madame la Directrice,", None),
    ("la Rose des Vents", None),
    ("La Rose, un café", None),
    ("l'équipe de Rose Martin", None),
    ("le projet Rose-Marie", None),
    ("J'habite à Bâle depuis dix ans", None),
])
def test_un_mot_de_la_lettre_n_est_pas_pris_pour_le_destinataire(avant, apres):
    offre_id, _ = _offre()
    db.maj_champs(offre_id, **COURT_APRES)
    r = retouche.poser_destinataire(offre_id, [avant], [COURT])
    # Une formule d'appel qui ne le nomme pas reçoit une ligne au-dessus d'elle ; elle ne bouge pas.
    ajoute = r["paragraphes"][:-1]
    assert ajoute in ([], ["À l'attention de Monsieur Bruno Petit"])
    assert r["paragraphes"][-1] == (apres or avant)
    assert bool(r["remplacements"]) == bool(apres or ajoute)


def test_chaque_remplacement_se_montre_avec_ses_mots_voisins():
    offre_id, _ = _offre()
    db.maj_champs(offre_id, **NOUVEAU)
    r = retouche.poser_destinataire(
        offre_id, ["Un début. Je vous écris auprès de Marie Durand, par une phrase bien longue."], [ANCIEN])
    assert r["remplacements"] == [{
        "avant": "vous écris auprès de Marie Durand, par une phrase",
        "apres": "vous écris auprès d'Anne Petit, par une phrase"}]


def test_un_remplacement_garde_les_lignes_voisines():
    offre_id, _ = _offre()
    db.maj_champs(offre_id, **NOUVEAU)
    r = retouche.poser_destinataire(
        offre_id, ["Employeur inventé\n9 rue Inventée\nBâle\nLe 2 mai"], [ANCIEN])
    assert r["remplacements"] == [{"avant": "Employeur inventé\n9 rue Inventée\nBâle\nLe 2 mai",
                                   "apres": "Employeur inventé\n1 rue Fictive\nColmar\nLe 2 mai"}]


def test_la_route_du_destinataire(client):
    offre_id, _ = _offre()
    db.maj_champs(offre_id, **NOUVEAU)
    corps = {"paragraphes": ["Madame Durand,"], "anciens": [ANCIEN]}
    route = f"/api/offres/{offre_id}/lettre/destinataire"
    assert client.post(route, json=corps).json() == {
        "paragraphes": ["Madame Petit,"],
        "remplacements": [{"avant": "Madame Durand,", "apres": "Madame Petit,"}]}
    assert client.post("/api/offres/999/lettre/destinataire", json=corps).status_code == 404
    client.cookies.clear()
    assert client.post(route, json=corps).status_code == 401


# --- Le destinataire, en tête de la lettre (#114) --------------------------------------------

GENEREE = """Camille Exemple

Employeur inventé  ·  Madame Durand

Madame Durand,

Le corps, que Madame Durand lira.

Je vous prie d'agréer, Madame, mes salutations.

Notes de gabarit : Madame Durand
"""


def _adressee(texte=GENEREE):
    offre_id, repertoire = _offre()
    with db.connexion() as cx:
        cx.execute("UPDATE offres SET employeur = 'Employeur inventé' WHERE id = ?", (offre_id,))
    db.maj_champs(offre_id, contact_nom="Durand", contact_civilite="Madame")
    (repertoire / lettre.NOM_LETTRE).write_text(texte, encoding="utf-8")
    dossier.ecrire_note_destinataire(repertoire, db.lire_offre(offre_id))
    return offre_id, repertoire


def test_changer_le_destinataire_change_ses_places_et_garde_l_ancienne_lettre(pdf):
    offre_id, repertoire = _adressee()
    etape = retouche.adresser(offre_id, "M. Petit")
    assert _sur_le_disque(repertoire) == GENEREE.replace("Madame Durand", "Monsieur Petit", 3).replace(
        "agréer, Madame,", "agréer, Monsieur,")
    assert GENEREE in [lettre.texte_de_version(repertoire, v.numero) for v in lettre.versions(repertoire)]
    assert (etape.etape, etape.dossier["retouchee"]) == ("pret", False)
    assert not {retouche.SANS_PLACE, preparation.ECART_DESTINATAIRE} & set(etape.avertissements)
    offre = db.lire_offre(offre_id)
    assert (offre["contact_civilite"], offre["contact_nom"]) == ("Monsieur", "Petit")
    assert dossier.lire_note_destinataire(repertoire)["contact_nom"] == "Petit"


def test_un_destinataire_vide_rend_la_formule_generique(pdf):
    offre_id, repertoire = _adressee()
    retouche.adresser(offre_id, "  ")
    texte = _sur_le_disque(repertoire)
    assert "Employeur inventé\n\nMadame, Monsieur,\n" in texte and "agréer, Madame, Monsieur," in texte


@pytest.mark.parametrize("saisie, entete, appel, corps, politesse", [
    ("Dominique Martin", "Dominique Martin", "Madame, Monsieur,", "que Dominique Martin lira", "agréer, Madame, Monsieur,"),
    ("Mme", "Madame", "Madame,", "que Madame [[", "agréer, Madame,"),
])
def test_un_destinataire_a_moitie_dit_remplace_l_ancien_sans_marqueur(
        pdf, saisie, entete, appel, corps, politesse):
    offre_id, repertoire = _adressee()
    etape = retouche.adresser(offre_id, saisie)
    texte = _sur_le_disque(repertoire)
    assert f"Employeur inventé  ·  {entete}\n\n{appel}\n" in texte and corps in texte and politesse in texte
    assert retouche.SANS_PLACE not in etape.avertissements


def test_le_destinataire_garde_les_retouches(pdf):
    offre_id, repertoire = _adressee()
    retouche.enregistrer(offre_id, "Employeur inventé\n\nMadame, Monsieur,\n\nUne phrase à moi.")
    etape = retouche.adresser(offre_id, "Mme Petit")
    assert _sur_le_disque(repertoire) == (
        "Employeur inventé  ·  Madame Petit\n\nMadame Petit,\n\nUne phrase à moi.")
    assert etape.dossier["retouchee"] is True


def test_un_destinataire_sans_place_se_dit(pdf):
    offre_id, repertoire = _adressee("Bonjour à tous,\n\nLe corps.")
    assert retouche.adresser(offre_id, "Mme Petit").avertissements[0] == retouche.SANS_PLACE
    assert _sur_le_disque(repertoire) == "Bonjour à tous,\n\nLe corps."


def test_un_squelette_adresse_reste_un_squelette(pdf):
    offre_id, repertoire = _adressee()
    dossier.ecrire_note_destinataire(repertoire, db.lire_offre(offre_id), squelette="Un squelette.")
    retouche.adresser(offre_id, "Mme Petit")
    assert dossier.avertissement_squelette(repertoire) == "Un squelette."


def test_le_brouillon_a_cote_prend_le_meme_destinataire(pdf):
    offre_id, repertoire = _adressee()
    (repertoire / lettre.NOM_PROPOSITION).write_text("Madame Durand,\n\nBrouillon.", encoding="utf-8")
    retouche.adresser(offre_id, "Mme Petit")
    assert (repertoire / lettre.NOM_PROPOSITION).read_text(encoding="utf-8").endswith(
        "Madame Petit,\n\nBrouillon.")


def test_la_route_du_champ_attend_la_fin_d_une_redaction(pdf, client):
    from veille import redaction
    offre_id, repertoire = _adressee()
    route = f"/api/offres/{offre_id}/destinataire"
    redaction._ecrire_etat(repertoire, redaction.EN_COURS, jeton="x")
    r = client.post(route, json={"nom": "Mme Petit"})
    assert (r.status_code, r.json()["erreur"]) == (409, "redaction_en_cours")
    assert db.lire_offre(offre_id)["contact_nom"] == "Durand"
    (repertoire / lettre.NOM_REDACTION).unlink()
    assert client.post(route, json={"nom": "Mme Petit"}).json()["etape"] == "pret"
    assert client.post("/api/offres/999/destinataire", json={"nom": "x"}).status_code == 404
    client.cookies.clear()
    assert client.post(route, json={"nom": "x"}).status_code == 401


def test_le_nom_saisi_avec_une_retouche_en_attente_ne_touche_pas_la_lettre(client):
    offre_id, repertoire = _adressee()
    r = client.post(f"/api/offres/{offre_id}/lettre/destinataire", json={
        "paragraphes": ["Madame, Monsieur,", "Ma phrase."], "anciens": [], "nom": "Mme Petit"})
    assert r.json()["paragraphes"] == ["À l'attention de Madame Petit", "Madame Petit,", "Ma phrase."]
    assert _sur_le_disque(repertoire) == GENEREE and db.lire_offre(offre_id)["contact_nom"] == "Petit"
