"""La rédaction par Claude (ADR-0005) : ses gardes, sa pose dans le dossier, ses routes.

Aucun appel réseau : `redaction.appeler` est remplacé partout. Ce qui se teste ici est ce qui
protège la personne qui signe, pas le talent du modèle.
"""

from __future__ import annotations

import json
import re
import shutil
import tempfile
from datetime import date, timedelta
from pathlib import Path

import httpx2
import pytest
from fastapi.testclient import TestClient

from tests.aide_session import connecter
from tests.test_preparation_api import _offre, _preparer
from veille import chiffres, db, dossier, lettre, preparation, redaction, reglages
from veille.app import app
from veille.redaction import Brouillon, Ecoute, Paragraphe, Piece, Relecture, Reproche, Source, Tournure

CV = ("Testeuse logiciel, Entreprise Exemple SA, depuis 2023. Automatisation des tests d'un "
      "logiciel de gestion d'entrepôt avec pytest et Appium. 640 vérifications auto-\nmatisées "
      "reliées à 95 récits. Certification ISTQB CTFL.")
FAITS = [Piece("cv.fr.pdf", CV)]
VOIX = [Piece("lettre_fr.md", "Je dirige depuis dix ans, écrit la lettre type.")]
OFFRE = {"titre": "Ingénieur tests", "employeur": "Fret Digital AG", "lieu": "Bâle",
         "description": "Nous cherchons une personne qui connaît Appium et Kubernetes, sous 30 jours."}
REMPLISSAGE = ("Ce travail demande de la rigueur et de la patience, et je tiens à ce que chaque "
               "contrôle dise clairement ce qu'il vérifie et pourquoi il compte pour les équipes. ") * 5

LETTRE = """Camille Exemple

Fret Digital AG

**Objet : candidature au poste de Ingénieur tests**

Madame, Monsieur,

Je postule au poste de Ingénieur tests.

Votre annonce cite Appium.

Je vous prie d'agréer, Madame, Monsieur, l'expression de mes salutations distinguées.

Camille Exemple
"""


def _brouillon(texte="J'automatise des tests avec Appium. ", extrait="avec pytest et Appium", piece="cv.fr.pdf"):
    return Brouillon(paragraphes=[
        Paragraphe(texte=texte + REMPLISSAGE, sources=[Source(piece=piece, extrait=extrait)])], manques=["Kubernetes"])


def _refus(brouillon):
    return " | ".join(redaction.controler(brouillon, FAITS, OFFRE).refus)


# --- Les contrôles sans modèle ---------------------------------------------------------------


def test_un_brouillon_fidele_passe():
    c = redaction.controler(_brouillon(), FAITS, OFFRE)
    assert c.refus == [] and c.de_l_annonce == []


def test_un_passage_introuvable_refuse():
    assert "passage introuvable" in _refus(_brouillon(extrait="dix ans de management"))


def test_un_passage_attribue_a_une_autre_piece_refuse():
    assert "passage introuvable" in _refus(_brouillon(piece="cv.en.pdf"))


def test_un_passage_trop_court_ne_prouve_rien():
    assert "passage introuvable" in _refus(_brouillon(extrait="tests"))


def test_la_coupure_de_ligne_du_pdf_ne_refuse_pas():
    assert _refus(_brouillon(extrait="640 vérifications automatisées")) == ""


def test_un_brouillon_sans_aucune_source_refuse():
    b = _brouillon()
    b.paragraphes[0].sources = []
    assert "ne s'appuie sur ton CV" in _refus(b)


@pytest.mark.parametrize("phrase, attendu", [
    ("Je pratique aussi Selenium. ", "Selenium"),
    ("Je connais la norme GxP. ", "GxP"),
])
def test_un_nom_absent_partout_refuse(phrase, attendu):
    assert attendu in _refus(_brouillon(texte=phrase))


@pytest.mark.parametrize("phrase, attendu", [
    ("J'ai relié 640 vérifications. ", "640"),
    ("J'y travaille depuis 2023. ", "2023"),
    ("J'ai encadré huit personnes. ", "huit"),
    ("I test six business domains. ", "six"),
])
def test_un_chiffre_sur_la_personne_refuse_meme_s_il_est_dans_le_cv(phrase, attendu):
    assert f"sans chiffre : {attendu}" in _refus(_brouillon(texte=phrase))


def test_ce_qui_ne_vient_que_de_l_annonce_se_signale_sans_refuser():
    c = redaction.controler(_brouillon(texte="Votre équipe emploie Kubernetes, sous 30 jours. "), FAITS, OFFRE)
    assert c.refus == [] and c.de_l_annonce == ["30", "Kubernetes"]


def test_l_employeur_et_le_lieu_ne_se_signalent_pas():
    c = redaction.controler(_brouillon(texte="Rejoindre Fret Digital à Bâle me plaît. "), FAITS, OFFRE)
    assert c.refus == [] and c.de_l_annonce == []


def test_la_survente_refuse():
    assert "survente" in _refus(_brouillon(texte="J'apporte une forte expertise. "))


def test_une_affirmation_interdite_par_la_configuration_refuse(monkeypatch):
    regle = redaction.preferences.Preference("affirmations_refusees", "", motifs=["cheffe d equipe"], libelle="Management")
    monkeypatch.setattr(redaction.preferences, "affirmations_refusees", lambda: ([regle], "repli"))
    assert "Management" in _refus(_brouillon(texte="Je suis cheffe d'équipe. "))


@pytest.mark.parametrize("texte", ["[[à compléter]] ", "**Objet** ", "# Titre "])
def test_un_marqueur_ou_une_mise_en_forme_refuse(texte):
    assert "marqueur" in _refus(_brouillon(texte=texte))


def test_une_longueur_hors_bornes_refuse():
    court = _brouillon()
    court.paragraphes[0].texte = "Trop court."
    long = _brouillon(texte=REMPLISSAGE * 4)
    assert "mots, hors de" in _refus(court) and "mots, hors de" in _refus(long)


# --- La reprise ------------------------------------------------------------------------------


class _Modele:
    """Rend les réponses dans l'ordre, et garde ce qu'on lui a demandé. La relecture de la langue ne
    trouve rien, sauf si la réponse suivante est la sienne."""

    def __init__(self, *reponses):
        self.reponses, self.demandes = list(reponses), []

    def __call__(self, consigne, demande, forme, effort):
        if forme is Ecoute and not (self.reponses and isinstance(self.reponses[0], Ecoute | Exception)):
            return Ecoute(tournures=[])
        self.demandes.append((demande, forme))
        reponse = self.reponses.pop(0)
        if isinstance(reponse, Exception):
            raise reponse
        return reponse


def test_un_refus_est_repris_une_fois_avec_ses_raisons():
    m = _Modele(_brouillon(texte="Je pratique Selenium. "), _brouillon(), Relecture(reproches=[]))
    r = redaction.rediger(OFFRE, FAITS, "fr", VOIX, appel=m)
    assert r.ok and [f for _, f in m.demandes] == [Brouillon, Brouillon, Relecture]
    assert "Selenium" in m.demandes[1][0]


def _de_mots(nombre):
    b = _brouillon()
    b.paragraphes[0].texte = " ".join(f"{b.paragraphes[0].texte} {REMPLISSAGE * 3}".split()[:nombre])
    return b


def test_une_lettre_un_peu_longue_se_reprend_une_fois_puis_passe():
    longue = _de_mots(redaction.MOTS_MAX + 2)
    m = _Modele(longue, longue, Relecture(reproches=[]))
    r = redaction.rediger(OFFRE, FAITS, "fr", VOIX, appel=m)
    assert r.ok and f"{redaction.MOTS_MAX + 2} mots" in m.demandes[1][0]
    assert f"{redaction.MOTS_VISES} au plus" in m.demandes[1][0]


def test_une_lettre_vraiment_trop_longue_reste_refusee():
    longue = _de_mots(redaction.MOTS_PLAFOND + 1)
    r = redaction.rediger(OFFRE, FAITS, "fr", VOIX, appel=_Modele(longue, longue))
    assert not r.ok and "mots, hors de" in r.refus[0]


def test_la_lettre_type_donne_la_voix_et_jamais_une_preuve():
    m = _Modele(_brouillon(), Relecture(reproches=[]))
    redaction.rediger(OFFRE, FAITS, "fr", VOIX, appel=m)
    ecriture, relecture = m.demandes[0][0], m.demandes[1][0]
    assert VOIX[0].texte in ecriture and VOIX[0].texte not in relecture


def test_les_interdits_de_la_configuration_sont_dits_au_modele(monkeypatch):
    regle = redaction.preferences.Preference(
        "affirmations_refusees", "Ne jamais écrire qu'elle a managé.", motifs=["manage"], libelle="Management")
    monkeypatch.setattr(redaction.preferences, "affirmations_refusees", lambda: ([regle], "repli"))
    m = _Modele(_brouillon(), Relecture(reproches=[]))
    redaction.rediger(OFFRE, FAITS, "fr", VOIX, appel=m)
    assert "Management : Ne jamais écrire qu'elle a managé." in m.demandes[0][0]


def test_la_relecture_refuse_ce_que_les_mots_ne_trahissent_pas():
    reproche = Relecture(reproches=[Reproche(phrase="J'automatise.", raison="le CV ne le dit pas")])
    m = _Modele(_brouillon(), reproche, _brouillon(), reproche)
    r = redaction.rediger(OFFRE, FAITS, "fr", VOIX, appel=m)
    assert not r.ok and m.reponses == [] and "le CV ne le dit pas" in r.refus[0]


RIEN = Relecture(reproches=[])
BANCALE = Ecoute(tournures=[Tournure(phrase="J'automatise des tests avec Appium.", conseil="tournure de CV")])


def _redigee(*reponses):
    m = _Modele(*reponses)
    r = redaction.rediger(OFFRE, FAITS, "fr", VOIX, appel=m)
    assert r.ok and m.reponses == []
    return r.brouillon.paragraphes[0].texte, m.demandes


def test_une_langue_qui_sonne_faux_se_reprend_une_fois():
    texte, demandes = _redigee(_brouillon(), RIEN, BANCALE, _brouillon(texte="Je teste avec Appium. "), RIEN)
    assert texte.startswith("Je teste avec Appium.") and "tournure de CV" in demandes[3][0]
    # Ce lecteur n'a que la lettre : ni le CV, ni l'annonce, ni les lettres types.
    assert "Kubernetes" not in demandes[2][0] and "640" not in demandes[2][0]


@pytest.mark.parametrize("suite", [
    [BANCALE, _brouillon(texte="Je pratique Selenium. ")],
    [BANCALE, _brouillon(), Relecture(reproches=[Reproche(phrase="J'automatise.", raison="non prouvé")])],
    [BANCALE, redaction.RedactionImpossible("délai")],
    [redaction.RedactionImpossible("délai")],
    [Ecoute(tournures=[Tournure(phrase="phrase que la lettre n'a pas", conseil="?")])],
])
def test_la_langue_ne_fait_jamais_perdre_une_lettre_juste(suite):
    texte, _ = _redigee(_brouillon(), RIEN, *suite)
    assert texte.startswith("J'automatise des tests avec Appium.")


# --- La composition --------------------------------------------------------------------------


def test_le_corps_seul_change():
    texte = redaction.composer(LETTRE, ["Un.", "Deux."])
    avant, apres = LETTRE.split("Je postule")[0], LETTRE[LETTRE.index("Je vous prie"):]
    assert texte == avant + "Un.\n\nDeux.\n\n" + apres


@pytest.mark.parametrize("ligne", ["Mulhouse, le {}", "Bâle, {}", "Le {}", "{}"])
def test_la_date_de_l_en_tete_devient_celle_du_jour(ligne):
    vieille = LETTRE.replace("Fret Digital AG", "Fret Digital AG\n" + ligne.format("18/11/2025"), 1)
    texte = redaction.composer(vieille, ["Un."])
    assert ligne.format(f"{date.today():%d/%m/%Y}") in texte.splitlines() and "18/11/2025" not in texte


@pytest.mark.parametrize("ligne", ["Votre annonce du 18/11/2025", "Réf. A, publiée le 18/11/2025 à Bâle"])
def test_une_date_qui_n_est_pas_celle_de_la_lettre_reste(ligne):
    assert ligne in redaction.composer(LETTRE.replace("Fret Digital AG", ligne, 1), ["Un."])


@pytest.mark.parametrize("fin", [
    "Dans l'attente de vous lire, je vous prie d'agréer mes salutations.", "Cordialement,", "Veuillez agréer mes salutations.",
])
def test_les_formules_de_politesse_courantes_se_reconnaissent(fin):
    texte = redaction.composer(f"Madame, Monsieur,\n\nAncien.\n\n{fin}\n\nCamille", ["Neuf."])
    assert texte == f"Madame, Monsieur,\n\nNeuf.\n\n{fin}\n\nCamille"


def test_une_lettre_anglaise_se_compose():
    assert redaction.composer("Dear Hiring Team,\n\nOld.\n\nYours sincerely,\n\nC.", ["New."]) == \
        "Dear Hiring Team,\n\nNew.\n\nYours sincerely,\n\nC."


@pytest.mark.parametrize("texte", [
    "Bonjour,\n\nCorps.\n\nCordialement,", "Madame, Monsieur,\n\nCorps.\n\nCamille",
    "Madame, Monsieur,\nCorps collé.\n\nSuite.\n\nCordialement,",
])
def test_un_gabarit_non_reconnu_ne_se_devine_pas(texte):
    assert redaction.composer(texte, ["Neuf."]) is None


GABARIT = """**Camille Exemple**

[[ton téléphone]]

{{employeur}}  ·  {{contact_civilite}} {{contact}}

{{adresse_entreprise}}

**Application — Computerised System Validation (CSV) Engineer**

Dear {{contact_civilite}} {{contact}},

Old.

Yours sincerely,

**Camille Exemple**

Enclosures: CV · four certificates
"""


# La lettre que la génération rend vraiment, et celle d'un dossier d'avant les libellés.
KIT = dossier._remplir(GABARIT, {"employeur": "Fret Digital AG"})[0]
KIT_ANCIEN = re.sub(r"\{\{(\w+)\}\}", r"[[\1 - À COMPLÉTER]]",
                    GABARIT.replace("{{employeur}}", "Fret Digital AG"))


@pytest.mark.parametrize("kit", [KIT, KIT_ANCIEN])
def test_ce_qui_depend_de_l_offre_suit_le_corps(kit):
    assert redaction.composer(kit, ["New."], "Test Manager", "Dominique Modèle", "Rue Inventée 1, Bâle") == """\
**Camille Exemple**

[[ton téléphone]]

Fret Digital AG  ·  Dominique Modèle

Rue Inventée 1, Bâle

**Application: Test Manager**

Dear Dominique Modèle,

New.

Yours sincerely,

**Camille Exemple**

"""


@pytest.mark.parametrize("kit", [KIT, KIT_ANCIEN])
def test_sans_destinataire_dans_l_annonce_aucun_marqueur_ne_reste(kit):
    texte = redaction.composer(kit, ["New."], "Test Manager")
    assert "COMPLÉTER" not in texte and "Fret Digital AG\n\n**Application" in texte
    assert "Dear Hiring Team," in texte


@pytest.mark.parametrize("rendu, titre, attendu", [
    ("Manager Quality Assurance", "Manger Quality Assurance 100%", "Manager Quality Assurance"),
    ("Directeur des tests", "Ingénieur tests H/F", "Ingénieur tests H/F"),
    ("", "Ingénieur tests", "Ingénieur tests"),
])
def test_l_intitule_ne_s_ecarte_du_titre_que_d_une_faute(rendu, titre, attendu):
    assert redaction._poste_lisible(rendu, titre) == attendu


def test_un_contact_que_l_annonce_ne_nomme_pas_se_tait():
    offre = {**OFFRE, "description": "Contact : Dominique\nModèle"}
    assert redaction._de_l_annonce("Dominique Modèle", offre) == "Dominique Modèle"
    assert redaction._de_l_annonce("Alex Inconnu", offre) == ""


# --- Dans le dossier -------------------------------------------------------------------------


class _Fil:
    """Un `Thread` qui travaille au `start` : le test lit le résultat aussitôt."""

    def __init__(self, target, args, **_):
        self.travail = lambda: target(*args)

    def start(self):
        self.travail()


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "CHEMIN_DB", tmp_path / "veille.sqlite3")
    court = Path(tempfile.mkdtemp(prefix="vr"))
    monkeypatch.setattr(dossier, "CHEMIN_DOSSIERS", court)
    monkeypatch.setattr(dossier, "regenerer_pdf", lambda _: {"ok": True, "marqueurs_restants": 0})
    monkeypatch.setenv(redaction.VARIABLE_CLE, "cle-de-test")
    monkeypatch.setattr(redaction, "faits_du_kit", lambda _: FAITS)
    monkeypatch.setattr(redaction, "appeler", _Modele(_brouillon(), Relecture(reproches=[])))
    monkeypatch.setattr(redaction, "Thread", _Fil)
    db.initialiser()
    with TestClient(app, follow_redirects=False) as c:
        connecter(c)
        yield c
    shutil.rmtree(court, ignore_errors=True)


@pytest.fixture
def pret(client):
    """Une offre et son dossier, sans rédaction encore."""
    base = dossier.CHEMIN_DOSSIERS / "2026-12-28_fret_tests"
    base.mkdir()
    (base / lettre.NOM_LETTRE).write_text(LETTRE, encoding="utf-8")
    return _offre("interessante", dossier_chemin=str(base)), base


def _texte(base):
    return (base / lettre.NOM_LETTRE).read_text(encoding="utf-8")


def test_le_brouillon_devient_la_lettre_et_l_ancienne_reste(client, pret):
    offre_id, base = pret
    (base / lettre.NOM_META).write_text("{}", encoding="utf-8")
    client.post(f"/api/offres/{offre_id}/redaction")
    r = client.get(f"/api/offres/{offre_id}/redaction").json()
    assert r["etat"] == "prete" and r["manques"] == ["Kubernetes"]
    assert r["paragraphes"][0]["sources"] == [{"piece": "cv.fr.pdf", "extrait": "avec pytest et Appium"}]
    assert "J'automatise des tests avec Appium." in _texte(base)
    assert not (base / lettre.NOM_META).exists()
    versions = {v.etiquette: lettre.texte_de_version(base, v.numero) for v in lettre.versions(base)}
    assert versions == {"avant-redaction": LETTRE, "brouillon-claude": _texte(base)}


def test_une_lettre_modifiee_entre_temps_n_est_pas_remplacee(client, pret, monkeypatch):
    offre_id, base = pret

    class Modifie(_Modele):
        def __call__(self, *a):
            (base / lettre.NOM_LETTRE).write_text(LETTRE + "De ma main.", encoding="utf-8")
            return super().__call__(*a)

    monkeypatch.setattr(redaction, "appeler", Modifie(_brouillon(), Relecture(reproches=[])))
    client.post(f"/api/offres/{offre_id}/redaction")
    assert redaction.lire_etat(base)["etat"] == "a_part"
    assert _texte(base) == LETTRE + "De ma main."
    assert client.post(f"/api/offres/{offre_id}/affiner/appliquer").status_code == 200
    assert "J'automatise des tests avec Appium." in _texte(base)


def test_un_dossier_regenere_entre_temps_ne_recoit_rien(client, pret, pushs, monkeypatch):
    offre_id, base = pret

    class Regenere(_Modele):
        def __call__(self, *a):
            (base / lettre.NOM_REDACTION).unlink(missing_ok=True)
            return super().__call__(*a)

    monkeypatch.setattr(redaction, "appeler", Regenere(_brouillon(), Relecture(reproches=[])))
    client.post(f"/api/offres/{offre_id}/redaction")
    assert _texte(base) == LETTRE and redaction.lire_etat(base) is None and pushs == []


def test_le_brouillon_attend_que_le_dossier_se_libere(client, pret, monkeypatch):
    from veille import app as console
    offre_id, base = pret
    lettres = []

    def liberer(_):
        lettres.append(_texte(base))
        console._EN_PREPARATION.discard(offre_id)

    monkeypatch.setattr(redaction.time, "sleep", liberer)
    monkeypatch.setattr(console, "_EN_PREPARATION", {offre_id})
    client.post(f"/api/offres/{offre_id}/redaction")
    assert lettres == [LETTRE] and redaction.lire_etat(base)["etat"] == "prete"


def test_un_dossier_reste_occupe_garde_sa_lettre(client, pret, monkeypatch):
    from veille import app as console
    offre_id, base = pret
    monkeypatch.setattr(redaction, "ATTENTE", -1)
    monkeypatch.setattr(console, "_EN_PREPARATION", {offre_id})
    client.post(f"/api/offres/{offre_id}/redaction")
    assert "resté occupé" in redaction.lire_etat(base)["message"] and _texte(base) == LETTRE


def test_les_versions_nomment_celle_de_claude(client, pret):
    offre_id, _ = pret
    client.post(f"/api/offres/{offre_id}/redaction")
    versions = client.get(f"/api/offres/{offre_id}/lettre/versions").json()["versions"]
    assert [v["libelle"] for v in versions] == ["avant la rédaction par Claude"]
    from veille import retouche
    assert retouche.LIBELLES[redaction.ETIQUETTE_BROUILLON]


def test_un_brouillon_refuse_laisse_la_lettre_et_dit_pourquoi(client, pret, monkeypatch):
    offre_id, base = pret
    faux = _brouillon(texte="Je pratique Selenium. ")
    monkeypatch.setattr(redaction, "appeler", _Modele(faux, faux))
    client.post(f"/api/offres/{offre_id}/redaction")
    etat = redaction.lire_etat(base)
    assert etat["etat"] == "refusee" and "Selenium" in etat["refus"][0] and _texte(base) == LETTRE


def test_un_appel_en_echec_se_dit(client, pret, monkeypatch):
    offre_id, base = pret

    def panne(*_):
        raise redaction.RedactionImpossible("Claude est injoignable depuis le serveur.")

    monkeypatch.setattr(redaction, "appeler", panne)
    client.post(f"/api/offres/{offre_id}/redaction")
    assert redaction.lire_etat(base)["message"] == "Claude est injoignable depuis le serveur."
    assert _texte(base) == LETTRE


def test_sans_cle_rien_ne_part_et_l_ecran_le_dit(client, pret, monkeypatch):
    offre_id, base = pret
    monkeypatch.delenv(redaction.VARIABLE_CLE)
    dit = client.post(f"/api/offres/{offre_id}/redaction").json()["message"]
    # Lu au téléphone : la variable à poser est dans la documentation.
    assert "clé d'accès" in dit and redaction.VARIABLE_CLE not in dit
    r = client.get(f"/api/offres/{offre_id}/redaction").json()
    assert r["possible"] is False and r["etat"] == "" and not (base / lettre.NOM_REDACTION).exists()


def test_une_lettre_d_avant_ne_se_redige_pas_dans_une_langue_a_choisir(client, pret, monkeypatch):
    """Le dossier garde la lettre française quand le texte complet se révèle allemand : la rédiger
    la remettrait dans le paquet, et le choix de la langue disparaîtrait."""
    offre_id, base = pret
    monkeypatch.setattr(dossier, "detecter_langue", lambda _: "de")
    r = client.post(f"/api/offres/{offre_id}/redaction").json()
    assert r["message"] == "Régénère le dossier, puis choisis la langue de ta candidature."
    assert redaction.appeler.demandes == [] and _texte(base) == LETTRE


def test_une_redaction_en_cours_n_est_pas_doublee(client, pret):
    offre_id, base = pret
    redaction._ecrire_etat(base, redaction.EN_COURS, jeton="autre")
    client.post(f"/api/offres/{offre_id}/redaction")
    assert redaction.appeler.demandes == []


def test_une_redaction_interrompue_se_relance(client, pret, monkeypatch):
    offre_id, base = pret
    redaction._ecrire_etat(base, redaction.EN_COURS, jeton="autre")
    plus_tard = redaction._maintenant() + redaction.PEREMPTION + timedelta(seconds=1)
    monkeypatch.setattr(redaction, "_maintenant", lambda: plus_tard)
    assert client.get(f"/api/offres/{offre_id}/redaction").json()["etat"] == "echec"
    client.post(f"/api/offres/{offre_id}/redaction")
    assert redaction.lire_etat(base)["etat"] == "prete"


def test_preparer_lance_la_redaction_au_seul_passage_qui_genere(client, monkeypatch):
    lances = []
    monkeypatch.setattr(redaction, "lancer", lambda offre_id, _: lances.append(offre_id))
    reglages.ecrire_accord_redaction(True)
    offre_id = _offre()
    for _ in range(2):
        assert _preparer(client, offre_id, forcer=True).json()["etape"] == "pret"
    assert lances == [offre_id]


def test_sans_accord_rien_ne_part_seul_et_le_geste_marche(client, pret, monkeypatch):
    """L'accord est refusé par défaut, et se retire (ADR-0007)."""
    for geste in (lambda: None, lambda: reglages.ecrire_accord_redaction(True),
                  lambda: reglages.ecrire_accord_redaction(False)):
        geste()
        redaction.appeler.demandes.clear()
        autre = _offre()
        _preparer(client, autre, forcer=True)
        assert bool(redaction.appeler.demandes) is bool(reglages.lire_accord_redaction())
        with db.connexion() as cx:
            cx.execute("DELETE FROM offres WHERE id = ?", (autre,))
    offre_id, base = pret
    monkeypatch.setattr(redaction, "appeler", _Modele(_brouillon(), Relecture(reproches=[])))
    assert client.get(f"/api/offres/{offre_id}/redaction").json()["accord"] is False
    client.post(f"/api/offres/{offre_id}/redaction")
    assert redaction.lire_etat(base)["etat"] == "prete"


def test_regenerer_oublie_l_etat_de_la_redaction(client, monkeypatch):
    monkeypatch.setattr(redaction, "lancer", lambda *_: None)
    offre_id = _offre()
    _preparer(client, offre_id, forcer=True)
    base = dossier.chemin_du_dossier(db.lire_offre(offre_id))
    redaction._ecrire_etat(base, redaction.PRETE)
    _preparer(client, offre_id, regenerer=True)
    assert redaction.lire_etat(base) is None


def test_l_etat_ne_part_jamais_au_recruteur():
    assert lettre.NOM_REDACTION in lettre.JAMAIS_AU_RECRUTEUR


# --- Le kit ----------------------------------------------------------------------------------


def test_les_faits_viennent_du_cv_et_la_voix_des_lettres_de_la_langue(tmp_path, monkeypatch):
    for nom in ("cv.fr.pdf", "cv.en.pdf", "dossier-technique.pdf"):
        (tmp_path / nom).write_bytes(b"")
    (tmp_path / "lettre_fr.md").write_text(
        "<!-- note -->\nMadame, Monsieur,\n\nJe teste {{titre}} avec soin.\n\nNe pas envoyer : interne", encoding="utf-8")
    (tmp_path / "lettre_en.md").write_text("Dear {{contact}},\n\nI test.", encoding="utf-8")
    monkeypatch.setattr(dossier, "CHEMIN_KIT", tmp_path)
    monkeypatch.setattr(redaction, "_texte_du_pdf", lambda f: f"texte de {f.name}")
    offre = {"titre": "Testeur", "description": "Vous serez dans une équipe pour les tests, avec nous et sur le site."}
    assert [p.nom for p in redaction.faits_du_kit(offre)] == ["cv.fr.pdf"]
    assert redaction.voix_du_kit("fr") == [Piece("lettre_fr.md", "Madame, Monsieur,\n\nJe teste … avec soin.")]
    assert [p.nom for p in redaction.voix_du_kit("en")] == ["lettre_en.md"]


def test_un_kit_sans_cv_ne_donne_aucun_fait(tmp_path, monkeypatch):
    (tmp_path / "lettre_fr.md").write_text("Madame, Monsieur,", encoding="utf-8")
    monkeypatch.setattr(dossier, "CHEMIN_KIT", tmp_path)
    assert redaction.faits_du_kit({"titre": "Testeur"}) == []


def test_le_texte_d_un_vrai_pdf_se_lit(tmp_path):
    from tests.sauts import sauter
    try:
        from weasyprint import HTML
    except (ImportError, OSError):
        sauter("WeasyPrint absent")
    HTML(string="<p>Automatisation des tests avec Appium</p>").write_pdf(tmp_path / "cv.pdf")
    assert "Automatisation des tests avec Appium" in redaction._texte_du_pdf(tmp_path / "cv.pdf")


def _reponse_en_erreur(monkeypatch, statut, erreur):
    """La vraie bibliothèque, devant un service qui rend cette erreur : aucun appel ne sort."""
    import anthropic

    corps = {"type": "error", "error": erreur}
    service = anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(
        lambda _: httpx2.Response(statut, json=corps, headers={"x-should-retry": "false"})))
    client = anthropic.Anthropic
    monkeypatch.setattr(anthropic, "Anthropic", lambda **options: client(**options, http_client=service))
    monkeypatch.setenv(redaction.VARIABLE_CLE, "cle-de-test")
    with pytest.raises(redaction.RedactionImpossible) as refus:
        redaction.appeler("consigne", "demande", Relecture, "low")
    return str(refus.value)


@pytest.mark.parametrize("statut, erreur", [
    (402, {"type": "billing_error", "message": "There's an issue with your billing."}),
    (400, {"type": "invalid_request_error", "message": "Your credit balance is too low to access the API."}),
    (400, {"type": "invalid_request_error", "message": "You have reached your specified API usage limits."}),
    (429, {"type": "rate_limit_error", "message": "x", "details": {"error_code": "enforced_spend_limit_reached"}}),
])
def test_des_credits_epuises_se_disent(monkeypatch, statut, erreur):
    message = _reponse_en_erreur(monkeypatch, statut, erreur)
    assert "crédits" in message and "La lettre en place reste" in message


@pytest.mark.parametrize("statut, erreur, attendu", [
    (429, {"type": "rate_limit_error", "message": "Too many requests."}, "limite les demandes"),
    (400, {"type": "invalid_request_error", "message": "max_tokens: too large"}, "erreur (400)"),
    (401, {"type": "authentication_error", "message": "invalid x-api-key"}, "refusée"),
])
def test_une_autre_erreur_n_accuse_pas_les_credits(monkeypatch, statut, erreur, attendu):
    message = _reponse_en_erreur(monkeypatch, statut, erreur)
    assert attendu in message and "crédit" not in message


# --- Les variantes chiffrées -----------------------------------------------------------------

CONFIRMES = [chiffres.Chiffre("a", "Vérifications automatisées", "640", False, "2026-12-28")]
AVEC = "J'automatise des tests avec Appium, soit 640 vérifications. " + REMPLISSAGE


def _a_variante(variante):
    brouillon = _brouillon()
    brouillon.paragraphes[0].variante = variante
    return brouillon


def _variante_rendue(variante, *relectures):
    r = redaction.rediger(OFFRE, FAITS, "fr", VOIX, confirmes=CONFIRMES, appel=_Modele(
        _a_variante(variante), Relecture(reproches=[]), *relectures))
    assert r.ok  # le brouillon sans chiffres, lui, ne dépend jamais de sa variante
    return r.brouillon.paragraphes[0].variante


def test_une_variante_prend_un_chiffre_confirme():
    assert _variante_rendue(AVEC, Relecture(reproches=[])) == AVEC


@pytest.mark.parametrize("variante", [
    AVEC.replace("640", "95"),  # au CV, mais pas confirmé
    AVEC.replace("640", "quarante"),
    AVEC.replace("640", "aucune de mes"),  # sans chiffre, elle n'apporte rien
    AVEC.replace("Appium", "Cypress"),
    AVEC + "\n\nUn paragraphe de plus.",
    # Un nombre de l'annonce (« sous 30 jours ») parle du poste, pas de la personne.
    AVEC.replace("640 vérifications", "640 vérifications et 30 récits"),
])
def test_une_variante_fautive_disparait_sans_perdre_le_brouillon(variante):
    assert _variante_rendue(variante) == ""


def test_la_relecture_retire_la_variante_qu_elle_vise():
    vise = Relecture(reproches=[Reproche(phrase="soit 640 vérifications", raison="un autre travail")])
    assert _variante_rendue(AVEC, vise) == ""
    ailleurs = Relecture(reproches=[Reproche(phrase="phrase que la lettre n'a pas", raison="?")])
    assert _variante_rendue(AVEC, ailleurs) == ""


def test_seuls_les_chiffres_valables_partent_a_claude(client, pret, monkeypatch):
    monkeypatch.setattr(chiffres, "valables", lambda: CONFIRMES)
    client.post(f"/api/offres/{pret[0]}/redaction")
    assert "- Vérifications automatisées : 640" in redaction.appeler.demandes[0][0]


@pytest.fixture
def a_choisir(client, pret, monkeypatch):
    monkeypatch.setattr(chiffres, "valables", lambda: CONFIRMES)
    monkeypatch.setattr(redaction, "appeler", _Modele(
        _a_variante(AVEC), Relecture(reproches=[]), Relecture(reproches=[])))
    offre_id, base = pret
    client.post(f"/api/offres/{offre_id}/redaction")

    def choisir(chiffree, paragraphe=0):
        return client.post(f"/api/offres/{offre_id}/redaction/variante",
                           json={"paragraphe": paragraphe, "chiffree": chiffree})

    def premier():
        return client.get(f"/api/offres/{offre_id}/redaction").json()["paragraphes"][0]

    def chiffree():
        return premier()["chiffree"]

    choisir.premier = premier

    return choisir, chiffree, base


def test_une_variante_se_prend_puis_se_rend(a_choisir):
    choisir, chiffree, base = a_choisir
    assert "640" not in _texte(base) and chiffree() is False
    assert choisir(True).status_code == 200
    assert "soit 640 vérifications" in _texte(base) and chiffree() is True
    assert "Je vous prie d'agréer" in _texte(base) and "Objet" in _texte(base)
    assert choisir(False).status_code == 200
    assert "640" not in _texte(base) and chiffree() is False


RETIRES = [
    [],  # retiré, ou à revoir
    [chiffres.Chiffre("a", "Vérifications automatisées", "700", False, "2026-12-29")],
    [chiffres.Chiffre("b", "Équipes servies", "640", False, "2026-12-29")],  # le même nombre, un autre fait
]


@pytest.mark.parametrize("restants", RETIRES)
def test_une_variante_ne_se_prend_plus_quand_son_chiffre_n_est_plus_confirme(
        a_choisir, monkeypatch, restants):
    choisir, _, base = a_choisir
    monkeypatch.setattr(chiffres, "valables", lambda: restants)
    assert choisir.premier()["variante"] == ""
    refus = choisir(True)
    assert refus.status_code == 409 and refus.json()["erreur"] == "chiffre_a_revoir"
    assert "640" not in _texte(base)


def test_une_variante_deja_prise_se_signale_et_se_rend_encore(a_choisir, monkeypatch):
    choisir, chiffree, base = a_choisir
    choisir(True)
    assert choisir.premier()["a_revoir"] is False
    monkeypatch.setattr(chiffres, "valables", lambda: [])
    assert choisir.premier()["a_revoir"] is True and chiffree() is True
    assert choisir(False).status_code == 200 and "640" not in _texte(base)


def test_un_paragraphe_retouche_ne_s_echange_plus(a_choisir):
    choisir, chiffree, base = a_choisir
    retouchee = _texte(base).replace("J'automatise", "Je continue d'automatiser")
    (base / lettre.NOM_LETTRE).write_text(retouchee, encoding="utf-8")
    assert chiffree() is None
    assert choisir(True).status_code == 409 and _texte(base) == retouchee


def test_l_etat_dit_les_avertissements_de_la_nouvelle_lettre(client, pret, monkeypatch):
    """L'écran, ouvert avant la rédaction, montre ceux de la lettre remplacée."""
    offre_id, base = pret
    client.post(f"/api/offres/{offre_id}/redaction")
    r = client.get(f"/api/offres/{offre_id}/redaction").json()
    vrai = preparation.dossier_pret(db.lire_offre(offre_id))
    assert r["dossier"] == vrai


def test_un_paragraphe_sans_variante_ne_s_echange_pas(a_choisir):
    choisir, _, _ = a_choisir
    assert choisir(True, 1).status_code == 409 and choisir(True, -1).status_code == 409


# --- La fin se dit au téléphone, et l'écran montre l'origine (#114) ---------------------------


@pytest.fixture
def pushs(monkeypatch):
    envois = []
    monkeypatch.setattr(redaction.notifications, "envoyer_push",
                        lambda titre, corps, url="/": envois.append((titre, corps, url)))
    return envois


def test_la_lettre_prete_se_notifie_et_ouvre_le_dossier(client, pret, pushs):
    offre_id, _ = pret
    client.post(f"/api/offres/{offre_id}/redaction")
    [(titre, corps, url)] = pushs
    assert titre == "Ta lettre est prête" and url == f"/?dossier={offre_id}"
    assert db.lire_offre(offre_id)["titre"] in corps


@pytest.mark.parametrize("panne", [False, True])
def test_une_lettre_pas_redigee_se_notifie_aussi(client, pret, pushs, monkeypatch, panne):
    offre_id, _ = pret
    faux = _brouillon(texte="Je pratique Selenium. ")

    def casse(*_):
        raise redaction.RedactionImpossible("Panne inventée.")

    monkeypatch.setattr(redaction, "appeler", casse if panne else _Modele(faux, faux))
    client.post(f"/api/offres/{offre_id}/redaction")
    assert [(t, u) for t, _, u in pushs] == [
        ("Ta lettre n'a pas été rédigée", f"/?dossier={offre_id}")]


def test_une_notification_en_panne_ne_perd_pas_la_lettre(client, pret, monkeypatch):
    offre_id, base = pret

    def casse(*_, **__):
        raise OSError("panne inventée")

    monkeypatch.setattr(redaction.notifications, "envoyer_push", casse)
    client.post(f"/api/offres/{offre_id}/redaction")
    assert redaction.lire_etat(base)["etat"] == "prete"


def test_la_lettre_se_lit_avec_l_origine_de_chaque_paragraphe(client, pret):
    offre_id, base = pret
    client.post(f"/api/offres/{offre_id}/redaction")

    def origines():
        lus = client.get(f"/api/offres/{offre_id}/lettre/lecture").json()["paragraphes"]
        return [p["origine"] for p in lus if p["origine"]]

    [origine] = origines()
    assert origine["rang"] == 0 and origine["sources"][0]["piece"] == "cv.fr.pdf"
    # Un paragraphe retouché n'est plus celui de Claude : rien n'affirme d'où il vient.
    (base / lettre.NOM_LETTRE).write_text(_texte(base).replace("J'automatise", "Je teste"), encoding="utf-8")
    assert origines() == []


def test_le_brouillon_pris_a_cote_garde_ses_origines(client, pret):
    offre_id, base = pret
    client.post(f"/api/offres/{offre_id}/redaction")
    etat = redaction.lire_etat(base)
    (base / lettre.NOM_PROPOSITION).write_text(_texte(base), encoding="utf-8")
    redaction._ecrire_etat(base, redaction.A_PART, paragraphes=etat["paragraphes"], message="à côté")
    client.post(f"/api/offres/{offre_id}/affiner/appliquer")
    assert redaction.lire_etat(base)["etat"] == "prete"


def test_le_contact_de_l_annonce_s_enregistre_sans_ecraser_le_sien(client, pret, monkeypatch):
    offre_id, base = pret
    brouillon = _brouillon()
    brouillon.contact = "Dominique Inventé"
    with db.connexion() as cx:
        cx.execute("UPDATE offres SET description = 'Écrire à Dominique Inventé. ' || description")
    monkeypatch.setattr(redaction, "appeler", _Modele(brouillon, Relecture(reproches=[])))
    client.post(f"/api/offres/{offre_id}/redaction")
    assert db.lire_offre(offre_id)["contact_nom"] == "Dominique Inventé"
    assert "Dominique Inventé" in _texte(base)
    # Le sien passe devant, à la rédaction suivante.
    db.maj_champs(offre_id, contact_nom="Autre Personne")
    monkeypatch.setattr(redaction, "appeler", _Modele(brouillon, Relecture(reproches=[])))
    client.post(f"/api/offres/{offre_id}/redaction")
    assert db.lire_offre(offre_id)["contact_nom"] == "Autre Personne"
