"""Les routes en lecture du parcours : « À faire », « Candidatures », motifs fréquents."""

from __future__ import annotations

import inspect
import uuid
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from veille import app as app_module
from veille import db, reglages
from veille.app import app
from veille.models import Offre
from veille.scoring import scorer

from tests.aide_session import connecter


@pytest.fixture(autouse=True)
def _base_propre(tmp_path, monkeypatch):
    """Une base neuve par test : les offres ne restent pas pour les autres fichiers."""
    monkeypatch.setattr(db, "CHEMIN_DB", tmp_path / "veille.sqlite3")
    db.initialiser()


@pytest.fixture
def client(_base_propre):
    with TestClient(app, follow_redirects=False) as c:
        yield c


@pytest.fixture
def connecte(client):
    connecter(client)
    return client


def _offre(statut="nouveau", score=None, **champs) -> int:
    jeton = uuid.uuid4().hex
    offre = scorer(
        Offre(
            titre=f"Poste inventé {jeton}",
            employeur=f"Société inventée {jeton[:8]}",
            lieu="Basel, Switzerland",
            description="Description inventée.",
            url=f"https://offres.exemple.invalid/parcours/{jeton}",
            source="test",
        )
    )
    offre_id, _ = db.enregistrer_offre(offre)
    if statut != "nouveau":
        db.changer_statut(offre_id, statut, motif=champs.pop("motif", None))
    if score is not None:
        with db.connexion() as cx:
            cx.execute("UPDATE offres SET score = ? WHERE id = ?", (score, offre_id))
    if champs:
        db.maj_champs(offre_id, **champs)
    return offre_id


def _ids(liste):
    return {o["id"] for o in liste}


def test_les_routes_du_parcours_exigent_la_session(client):
    client.cookies.clear()
    for chemin in ("/api/a-faire", "/api/candidatures", "/api/motifs"):
        assert client.get(chemin).status_code == 401


def test_a_faire_range_chaque_offre_dans_son_groupe(connecte):
    s = reglages.lire_seuil()
    haute = _offre(score=s + 10)
    basse = _offre(score=s - 10)
    a_traiter = _offre("a_traiter", score=s + 5)
    interessante = _offre("interessante", score=s + 5)
    r = connecte.get("/api/a-faire")
    assert r.status_code == 200
    d = r.json()
    assert d["seuil"] == s
    assert haute in _ids(d["a_voir"])
    assert basse not in _ids(d["a_voir"])
    assert d["sous_le_seuil"] >= 1
    assert a_traiter in _ids(d["plus_tard"])
    fini = {o["id"]: o for o in d["a_finir"]}
    assert fini[interessante]["raison"] == "a_preparer"


def test_une_candidature_archivee_reste_suivie(connecte):
    s = reglages.lire_seuil()
    hier = (date.today() - timedelta(days=1)).isoformat()
    envoyee = _offre("candidature_envoyee", score=s + 5)
    db.maj_champs(envoyee, date_relance_due=hier)
    db.archiver(envoyee, "retirée du site")
    nouvelle = _offre(score=s + 10)
    db.archiver(nouvelle, "retirée du site")
    d = connecte.get("/api/a-faire").json()
    fini = {o["id"]: o for o in d["a_finir"]}
    assert fini[envoyee]["raison"] == "relance_due"
    assert nouvelle not in _ids(d["a_voir"])
    assert envoyee in _ids(connecte.get("/api/candidatures").json()["envoyee"])


def test_candidatures_groupe_les_trois_etats(connecte):
    a = _offre("interessante", score=50)
    b = _offre("reponse_recue", score=50)
    c = _offre("entretien", score=50)
    e = _offre("refus", score=50)
    d = connecte.get("/api/candidatures").json()
    assert a in _ids(d["je_postule"])
    assert b in _ids(d["envoyee"])
    assert c in _ids(d["entretien"])
    tous = _ids(d["je_postule"]) | _ids(d["envoyee"]) | _ids(d["entretien"])
    assert e not in tous


def _dans(jours: int) -> str:
    return (date.today() + timedelta(days=jours)).isoformat()


def _poser(client, offre_id: int, **corps):
    return client.post(f"/api/offres/{offre_id}/statut", json=corps)


def test_je_l_ai_envoyee_prend_les_dates_choisies(connecte):
    offre_id = _offre("interessante")
    r = _poser(connecte, offre_id, statut="candidature_envoyee", canal="LinkedIn",
               date_candidature=_dans(-3), date_relance_due=_dans(4))
    assert r.status_code == 200
    offre = db.lire_offre(offre_id)
    assert (offre["date_candidature"], offre["date_relance_due"]) == (_dans(-3), _dans(4))
    assert offre["canal_candidature"] == "LinkedIn"


@pytest.mark.parametrize("corps, phrase", [
    ({"date_relance_due": "2027-02-30"}, "La date de relance n'est pas une date valide."),
    ({"date_candidature": _dans(2)}, "La date d'envoi est dans le futur."),
    ({"date_candidature": _dans(-1), "date_relance_due": _dans(-2)}, "La relance ne peut pas"),
])
def test_une_date_refusee_ne_change_rien(connecte, corps, phrase):
    offre_id = _offre("interessante")
    r = _poser(connecte, offre_id, statut="candidature_envoyee", **corps)
    assert r.status_code == 400
    assert r.json()["detail"].startswith(phrase)
    assert db.lire_offre(offre_id)["statut"] == "interessante"


def test_une_relance_invalide_est_refusee_a_la_mise_a_jour(connecte):
    offre_id = _offre("candidature_envoyee")
    avant = db.lire_offre(offre_id)
    r = connecte.post(f"/api/offres/{offre_id}", json={"date_relance_due": "n'importe quoi",
                                                      "notes": "note inventée"})
    assert r.status_code == 400
    assert db.lire_offre(offre_id) == avant


def test_les_dates_se_changent_et_se_journalisent(connecte):
    offre_id = _offre("candidature_envoyee")
    r = connecte.post(f"/api/offres/{offre_id}", json={"date_relance_due": _dans(20)})
    assert r.status_code == 200
    offre = db.lire_offre(offre_id)
    assert offre["date_relance_due"] == _dans(20)
    assert offre["evenements"][-1]["type"] == "dates"


def test_mettre_a_jour_une_offre_inconnue_repond_404(connecte):
    assert connecte.post("/api/offres/99999", json={"notes": "x"}).status_code == 404


def test_une_reponse_d_attente_fait_taire_la_relance_jusqu_au_jour_choisi(connecte):
    offre_id = _offre("candidature_envoyee", date_relance_due=_dans(-1))
    assert _poser(connecte, offre_id, statut="reponse_recue",
                  date_reprise=_dans(5)).status_code == 200
    assert offre_id not in _ids(connecte.get("/api/a-faire").json()["a_finir"])
    db.maj_champs(offre_id, date_reprise=_dans(0))
    fini = {o["id"]: o for o in connecte.get("/api/a-faire").json()["a_finir"]}
    assert fini[offre_id]["raison"] == "a_reprendre"


def test_une_relance_apres_une_reponse_d_attente_garde_la_reponse(connecte):
    offre_id = _offre("reponse_recue", date_reprise=_dans(-1))
    assert connecte.post(f"/api/offres/{offre_id}/relance/envoyee").status_code == 200
    offre = db.lire_offre(offre_id)
    assert (offre["statut"], offre["date_reprise"]) == ("reponse_recue", _dans(10))
    assert "relance_envoyee" in [e["type"] for e in offre["evenements"]]


def test_un_entretien_date_est_en_tete_d_a_finir(connecte):
    relance = _offre("candidature_envoyee", date_relance_due=_dans(-1))
    offre_id = _offre("candidature_envoyee")
    r = _poser(connecte, offre_id, statut="entretien", date_entretien=f"{_dans(3)}T14:30")
    assert r.status_code == 200
    a_finir = connecte.get("/api/a-faire").json()["a_finir"]
    assert [o["id"] for o in a_finir] == [offre_id, relance]
    assert a_finir[0]["date_entretien"] == f"{_dans(3)}T14:30"
    offre = db.lire_offre(offre_id)
    assert offre["date_reprise"] == _dans(10)
    assert offre["evenements"][-1]["detail"] == f"date_entretien {_dans(3)}T14:30"


def test_plus_tard_revient_le_jour_venu_meme_sous_le_seuil(connecte):
    offre_id = _offre("a_traiter", score=reglages.lire_seuil() - 10)
    assert db.lire_offre(offre_id)["date_reprise"] == _dans(7)
    assert offre_id in _ids(connecte.get("/api/a-faire").json()["plus_tard"])
    db.maj_champs(offre_id, date_reprise=_dans(0))
    d = connecte.get("/api/a-faire").json()
    assert offre_id in _ids(d["a_voir"])
    assert offre_id not in _ids(d["plus_tard"])
    assert connecte.get(f"/api/offres/{offre_id}").json()["revenue"] is True


def test_une_base_d_avant_recoit_les_dates_sans_rien_perdre(connecte):
    offre_id = _offre("entretien")
    with db.connexion() as cx:
        cx.execute("ALTER TABLE offres DROP COLUMN date_entretien")
        cx.execute("ALTER TABLE offres DROP COLUMN date_reprise")
    db.initialiser()
    offre = db.lire_offre(offre_id)
    assert (offre["statut"], offre["date_entretien"], offre["date_reprise"]) == (
        "entretien", None, None)


def test_les_motifs_frequents_sans_les_automatiques(connecte):
    for _ in range(3):
        _offre("ecartee", motif="motif inventé A")
    for _ in range(2):
        _offre("ecartee", motif="motif inventé B")
    _offre("ecartee", motif=db.PREFIXE_AUTOMATIQUE + "motif inventé C")
    motifs = connecte.get("/api/motifs?limite=20").json()["motifs"]
    assert motifs.index("motif inventé A") < motifs.index("motif inventé B")
    assert not any(m.startswith(db.PREFIXE_AUTOMATIQUE) for m in motifs)
    assert len(connecte.get("/api/motifs?limite=0").json()["motifs"]) <= 1


def test_la_limite_des_motifs_est_bornee(connecte):
    """21 motifs distincts : la limite demandée est ramenée entre 1 et 20."""
    for n in range(21):
        _offre("ecartee", motif=f"motif inventé {n:02d}")
    assert len(connecte.get("/api/motifs?limite=99").json()["motifs"]) == 20
    assert len(connecte.get("/api/motifs?limite=0").json()["motifs"]) == 1


def test_l_offre_porte_son_etat(connecte):
    i = _offre("interessante", score=50)
    assert connecte.get(f"/api/offres/{i}").json()["etat"] == "je_postule"
    offres = connecte.get("/api/offres").json()["offres"]
    assert offres and all("etat" in o for o in offres)


_STATUTS_DES_FILTRES = {
    "a_voir": ("nouveau", "a_traiter"),
    "je_postule": ("interessante",),
    "envoyee": ("candidature_envoyee", "relance_envoyee", "reponse_recue"),
    "entretien": ("entretien",),
    "close": ("ecartee", "refus", "accepte"),
    "mise_de_cote": ("differee",),
}
_TOUS_LES_STATUTS = (
    "nouveau", "a_traiter", "interessante", "candidature_envoyee", "relance_envoyee",
    "reponse_recue", "entretien", "ecartee", "refus", "accepte", "differee",
)


@pytest.mark.parametrize("champs, extrait", [
    ({"source": "france_travail", "description": "x" * 400}, False),
    ({"source": "france_travail", "description": "x" * 399}, True),
    ({"source": "france_travail", "description": "x" * 900, "donnees_partielles": 1}, True),
    # Un mail de 400 caractères et plus n'est pas marqué partiel, et n'est pourtant pas l'annonce.
    ({"source": "mail:indeed", "description": "x" * 600}, True),
    ({"source": "mail:indeed", "description": "x" * 600, "enrichi_le": "2026-12-01"}, False),
    ({"source": None, "description": "x" * 400}, False),
])
def test_l_offre_dit_si_son_texte_n_est_qu_un_extrait(connecte, champs, extrait):
    offre_id = _offre()
    with db.connexion() as cx:
        for champ, valeur in {"donnees_partielles": 0, **champs}.items():
            cx.execute(f"UPDATE offres SET {champ} = ? WHERE id = ?", (valeur, offre_id))
    assert connecte.get(f"/api/offres/{offre_id}").json()["extrait"] is extrait


def _une_offre_par_statut() -> dict[str, int]:
    return {
        s: _offre(s, motif="motif inventé" if s in ("ecartee", "refus") else None)
        for s in _TOUS_LES_STATUTS
    }


@pytest.mark.parametrize("filtre", list(_STATUTS_DES_FILTRES))
def test_le_filtre_d_etat_rend_les_offres_de_cet_etat(connecte, filtre):
    par_statut = _une_offre_par_statut()
    attendus = {par_statut[s] for s in _STATUTS_DES_FILTRES[filtre]}
    offres = connecte.get(f"/api/offres?etat={filtre}&limite=500").json()["offres"]
    assert _ids(offres) == attendus
    assert all(o["etat"] == filtre for o in offres)


def test_sans_etat_la_liste_rend_les_offres_en_cours(connecte):
    par_statut = _une_offre_par_statut()
    ids = _ids(connecte.get("/api/offres?limite=500").json()["offres"])
    for s in ("ecartee", "refus", "accepte", "differee"):
        assert par_statut[s] not in ids
    for s in ("nouveau", "a_traiter", "interessante", "candidature_envoyee",
              "relance_envoyee", "reponse_recue", "entretien"):
        assert par_statut[s] in ids


def test_un_etat_vide_vaut_aucun_etat(connecte):
    _une_offre_par_statut()
    sans = _ids(connecte.get("/api/offres?limite=500").json()["offres"])
    vide = _ids(connecte.get("/api/offres?etat=&limite=500").json()["offres"])
    assert vide == sans and sans


def test_inclure_ecartees_rend_toujours_tout(connecte):
    par_statut = _une_offre_par_statut()
    ids = _ids(connecte.get("/api/offres?inclure_ecartees=true&limite=500").json()["offres"])
    assert ids == set(par_statut.values()) and len(ids) == 11


def _chez(employeur: str, statut: str, **champs) -> int:
    """Une offre inventée d'un employeur donné (`maj_champs` ne touche pas l'employeur)."""
    offre_id = _offre(statut, **champs)
    with db.connexion() as cx:
        cx.execute("UPDATE offres SET employeur = ? WHERE id = ?", (employeur, offre_id))
    return offre_id


def test_une_recherche_sans_etat_trouve_les_closes_mais_pas_les_archivees(connecte):
    employeur = "Employeur inventé commun"
    refusee = _chez(employeur, "refus")
    de_cote = _chez(employeur, "differee")
    en_cours = _chez(employeur, "interessante")
    archivee = _chez(employeur, "ecartee", motif="motif inventé")
    db.archiver(archivee, "annonce retirée")
    _chez("Autre employeur inventé", "interessante")
    r = connecte.get(
        "/api/offres", params={"recherche": employeur, "inclure_ecartees": "true"}
    ).json()
    assert _ids(r["offres"]) == {refusee, de_cote, en_cours}
    assert r["total"] == 3


def _intituler(offre_id: int, titre: str, lieu: str = "") -> int:
    with db.connexion() as cx:
        cx.execute("UPDATE offres SET titre = ?, lieu = ? WHERE id = ?", (titre, lieu, offre_id))
    return offre_id


@pytest.mark.parametrize(
    "recherche",
    ["Ingénieur", "ingenieur", "INGÉNIEUR", "bale ingénieur", "  python   ingenieur ",
     "société inventee", "saint louis", "saint-louis", "ingénieur python 100%",
     "ingénieur, bâle", "oeuvre", "maître d'œuvre"],
)
def test_la_recherche_ignore_accents_casse_et_ordre(connecte, recherche):
    """Chaque mot se cherche seul, dans l'intitulé, l'employeur ou le lieu."""
    voulue = _intituler(_chez("Société inventée", "interessante"),
                        "Ingénieur Python, 100% à distance, Maître d'Œuvre", "Bâle / Saint-Louis")
    _intituler(_chez("Autre employeur", "interessante"), "Testeuse logiciel", "Mulhouse")
    r = connecte.get("/api/offres", params={"recherche": recherche}).json()
    assert _ids(r["offres"]) == {voulue}
    assert r["total"] == 1


@pytest.mark.parametrize("recherche", ["%", "_", "ingénieur_python", "ingénieur java"])
def test_la_recherche_prend_ses_signes_a_la_lettre(connecte, recherche):
    """« % » et « _ » ne valent pas « n'importe quoi », et un mot absent écarte l'offre."""
    _intituler(_chez("Employeur inventé", "interessante"), "Ingénieur Python", "Mulhouse")
    r = connecte.get("/api/offres", params={"recherche": recherche}).json()
    assert (r["offres"], r["total"]) == ([], 0)


def test_une_annonce_entiere_collee_dans_la_recherche_ne_casse_rien(connecte):
    r = connecte.get("/api/offres", params={"recherche": " ".join(f"mot{n}" for n in range(1500))})
    assert (r.status_code, r.json()["total"]) == (200, 0)


def test_une_recherche_sans_mot_ne_filtre_rien(connecte):
    offre_id = _offre("interessante")
    for recherche in ("", "   ", "-"):
        r = connecte.get("/api/offres", params={"recherche": recherche}).json()
        assert _ids(r["offres"]) == {offre_id}


# --------------------------------------------------------------------------
# « Annuler », après un geste
# --------------------------------------------------------------------------


def _etat(offre_id: int) -> dict:
    offre = db.lire_offre(offre_id)
    return {cle: offre[cle] for cle in (
        "statut", "motif_ecartement", "canal_candidature", "date_candidature", "date_relance_due",
        "date_entretien", "date_reprise")}


def _changer(client, offre_id: int, **corps) -> dict:
    r = client.post(f"/api/offres/{offre_id}/statut", json=corps)
    assert r.status_code == 200
    corps = r.json()
    return {"avant": corps["avant"], "apres": corps["apres"]}


def _annuler(client, offre_id: int, geste: dict):
    return client.post(f"/api/offres/{offre_id}/statut/annuler", json=geste)


@pytest.mark.parametrize("geste", [
    {"statut": "ecartee", "motif": "autre motif inventé"},
    {"statut": "a_traiter"},
    {"statut": "candidature_envoyee", "canal": "mail direct"},
])
def test_annuler_rend_l_etat_d_avant(connecte, geste):
    """Statut, motif, dates et canal : ceux d'une offre écartée après un envoi, aucun n'est vide."""
    offre_id = _offre("candidature_envoyee")
    db.changer_statut(offre_id, "ecartee", motif="motif inventé")
    with db.connexion() as cx:
        cx.execute("UPDATE offres SET date_candidature = '2026-01-02', canal_candidature = 'cooptation',"
                   " date_relance_due = '2026-01-12', date_entretien = '2026-01-20T09:30',"
                   " date_reprise = '2026-01-27' WHERE id = ?", (offre_id,))
    etat = _etat(offre_id)
    assert all(etat.values())
    fait = _changer(connecte, offre_id, **geste)
    assert fait == {"avant": etat, "apres": _etat(offre_id)}
    assert etat != _etat(offre_id)
    assert _annuler(connecte, offre_id, fait).status_code == 200
    assert _etat(offre_id) == etat
    dernier = db.lire_offre(offre_id)["evenements"][-1]
    assert (dernier["type"], dernier["detail"]) == ("statut:ecartee", "geste annulé")


@pytest.mark.parametrize(("chemin", "corps"), [
    ("/statut", {"statut": "a_traiter"}),
    # Le statut reste celui du geste : la date ou le canal, corrigés ailleurs, ne se perdent pas.
    ("", {"date_relance_due": (date.today() + timedelta(days=20)).isoformat()}),
    ("", {"canal_candidature": "cooptation"}),
])
def test_annuler_n_ecrase_pas_un_geste_plus_recent(connecte, chemin, corps):
    offre_id = _offre()
    fait = _changer(connecte, offre_id, statut="candidature_envoyee", canal="mail direct")
    assert connecte.post(f"/api/offres/{offre_id}{chemin}", json=corps).status_code == 200
    etat = _etat(offre_id)
    assert etat != fait["apres"]
    assert _annuler(connecte, offre_id, fait).status_code == 409
    assert _etat(offre_id) == etat


@pytest.mark.parametrize("defaut", [{"statut": "inventé"}, {"titre": "un champ de trop"}, None])
def test_un_etat_d_avant_illisible_est_refuse(connecte, defaut):
    offre_id = _offre()
    fait = _changer(connecte, offre_id, statut="a_traiter")
    faux = {**fait["avant"], **defaut} if defaut else {"statut": "nouveau"}
    assert _annuler(connecte, offre_id, {**fait, "avant": faux}).status_code == 400
    assert _annuler(connecte, offre_id, {**fait, "apres": {}}).status_code == 400
    assert _etat(offre_id)["statut"] == "a_traiter"


# --------------------------------------------------------------------------
# Le Bilan compte des candidatures
# --------------------------------------------------------------------------


def test_le_bilan_compte_les_candidatures_par_leur_statut(connecte):
    """Une offre envoyée par erreur, puis revenue, garde sa date et ne compte plus ; un entretien
    sans envoi, qui n'en a pas, compte."""
    for statut in ("nouveau", "ecartee", "interessante"):
        offre_id = _offre("candidature_envoyee")
        db.changer_statut(offre_id, statut, motif="motif inventé")
        assert db.lire_offre(offre_id)["date_candidature"]
    assert connecte.get("/api/entonnoir").json()["envoyees"] == 0

    for statut in ("candidature_envoyee", "relance_envoyee", "reponse_recue", "entretien", "refus",
                   "accepte"):
        assert statut == "candidature_envoyee" or not db.lire_offre(_offre(statut))["date_candidature"]
    _offre("candidature_envoyee")
    e = connecte.get("/api/entonnoir").json()
    assert (e["envoyees"], e["repondues"], e["taux_reponse_global"]) == (6, 4, 67)
    assert [(c["canal"], c["envoyees"], c["reponses"]) for c in e["par_canal"]] == [
        ("non précisé", 6, 4)]
    assert sum(f["envoyees"] for f in e["par_famille"]) == 6
    assert [s["candidatures"] for s in e["par_source"]] == [6]


def test_etat_et_statut_se_combinent(connecte):
    par_statut = _une_offre_par_statut()
    r = connecte.get("/api/offres?etat=envoyee&statut=reponse_recue").json()
    assert _ids(r["offres"]) == {par_statut["reponse_recue"]}
    assert r["total"] == 1
    r = connecte.get("/api/offres?etat=close&statut=interessante").json()
    assert r["offres"] == [] and r["total"] == 0


def test_un_statut_seul_garde_son_sens(connecte):
    par_statut = _une_offre_par_statut()
    r = connecte.get("/api/offres?statut=refus").json()
    assert _ids(r["offres"]) == {par_statut["refus"]}
    r = connecte.get("/api/offres?statut=ecartee").json()
    assert _ids(r["offres"]) == {par_statut["ecartee"]}


def test_un_etat_inconnu_rend_400(connecte):
    reponse = connecte.get("/api/offres?etat=plus_tard")
    assert reponse.status_code == 400
    assert "état inconnu" in reponse.text


def test_une_archivee_reste_hors_du_filtre(connecte):
    archivee = _offre("ecartee", motif="motif inventé")
    gardee = _offre("refus")
    db.archiver(archivee, "annonce retirée")
    ids = _ids(connecte.get("/api/offres?etat=close").json()["offres"])
    assert ids == {gardee}


def test_la_liste_dit_son_vrai_nombre(connecte):
    _une_offre_par_statut()
    r = connecte.get("/api/offres?etat=close&limite=2").json()
    assert len(r["offres"]) == 2 and r["total"] == 3
    r = connecte.get("/api/offres?etat=close").json()
    assert len(r["offres"]) == 3 and r["total"] == 3
    r = connecte.get("/api/offres?etat=entretien").json()
    assert len(r["offres"]) == 1 and r["total"] == 1


def test_la_liste_compte_au_dessus_du_seuil_au_dela_de_sa_limite(connecte):
    """Le résumé ne comptait que les offres rendues : 200 au plus. Une offre au seuil juste compte,
    et les filtres valent pour ce compte comme pour la liste."""
    seuil = reglages.lire_seuil()
    for score in (seuil + 20, seuil + 10, seuil, seuil - 1):
        _offre(score=score)
    _offre("ecartee", score=seuil + 30, motif="motif inventé")
    r = connecte.get("/api/offres?limite=1").json()
    assert (len(r["offres"]), r["total"], r["au_dessus_du_seuil"], r["seuil"]) == (1, 4, 3, seuil)
    r = connecte.get("/api/offres?etat=close").json()
    assert (r["total"], r["au_dessus_du_seuil"]) == (1, 1)
    r = connecte.get("/api/offres?inclure_ecartees=true").json()
    assert (r["total"], r["au_dessus_du_seuil"]) == (5, 4)


@pytest.mark.parametrize("demande, suite", [
    ("?offre=12", "?offre=12"),
    ("?dossier=12", "?dossier=12"),
    ("?dossier=//ailleurs.invalid", ""),
    ("", ""),
    ("?offre=", ""),
    ("?offre=0", ""),
    ("?offre=-1", ""),
    ("?offre=//ailleurs.invalid", ""),
    ("?offre=1%26filtre%3Dclose", ""),
    ('?offre=1"onload="x', ""),
    ("?filtre=nouveau", ""),
])
def test_l_offre_d_une_notification_traverse_la_connexion(client, demande, suite):
    """Sans session, `/` et `/connexion` portent l'offre demandée, et rien d'autre."""
    client.cookies.clear()
    r = client.get(f"/{demande}", follow_redirects=False)
    assert (r.status_code, r.headers["location"]) == (303, f"/connexion{suite}")
    assert f'data-suite="/{suite}"' in client.get(f"/connexion{demande}").text
    connecter(client)
    r = client.get(f"/connexion{demande}", follow_redirects=False)
    assert (r.status_code, r.headers["location"]) == (303, f"/{suite}")


def test_le_lien_d_entree_porte_l_etat_demande(connecte):
    for adresse, attendu in (
        ("/?filtre=a_traiter", "a_voir"),
        ("/?filtre=differee", "mise_de_cote"),
        ("/", ""),
        ("/?filtre=nouveau", ""),
        ("/?filtre=inconnu", ""),
    ):
        page = connecte.get(adresse).text
        assert f'data-etat-demande="{attendu}"' in page, adresse


def test_les_routes_retirees_n_existent_plus(connecte):
    """« Générer le dossier » (`POST /api/offres/{id}/dossier`) et la liste des relances ont
    quitté l'API : la préparation et « Candidatures » les remplacent."""
    chemins = {(m, r.path) for r in app.routes for m in getattr(r, "methods", ())}
    assert ("POST", "/api/offres/{offre_id}/dossier") not in chemins
    assert not any(chemin.endswith("/api/relances") for _, chemin in chemins)
    offre_id = _offre()
    assert connecte.post(f"/api/offres/{offre_id}/dossier").status_code != 200
    assert connecte.get("/api/relances").status_code != 200


def test_les_parametres_retires_ne_sont_plus_lus():
    """Un paramètre inconnu est ignoré sans erreur : seule la signature prouve qu'il est parti."""
    lus = set(inspect.signature(app_module.api_offres).parameters)
    assert not lus & {"verification", "tri", "a_documenter"}
    lus = set(inspect.signature(db.lister_offres).parameters)
    assert not lus & {"verification", "tri"}
    lus = set(inspect.signature(db.compter_offres).parameters)
    assert "verification" not in lus


def test_la_liste_ne_porte_plus_le_compte_a_documenter(connecte):
    _offre()
    assert set(connecte.get("/api/offres").json()) == {
        "offres", "total", "au_dessus_du_seuil", "seuil"}


def test_la_liste_est_triee_par_score_puis_par_collecte_recente(connecte):
    """Seul ordre de la liste, depuis que `tri` est parti : le score, puis la collecte la plus
    récente."""
    faible = _offre(score=50)
    ancienne = _offre(score=80)
    recente = _offre(score=80)
    with db.connexion() as cx:
        for offre_id, jour in ((faible, "2026-03-01"), (ancienne, "2026-01-01"),
                               (recente, "2026-02-01")):
            cx.execute("UPDATE offres SET date_collecte = ? WHERE id = ?", (jour, offre_id))
    ids = [o["id"] for o in connecte.get("/api/offres").json()["offres"]]
    assert ids == [recente, ancienne, faible]


# --- La file ne montre que le récent et le vivant (ADR-0006) ------------------------------


def _vieillir(offre_id: int, jours: int = 40) -> None:
    quand = (datetime.now() - timedelta(days=jours)).isoformat(timespec="seconds")
    with db.connexion() as cx:
        cx.execute("UPDATE offres SET date_collecte = ?, remise_en_file_le = NULL WHERE id = ?",
                   (quand, offre_id))


def test_les_offres_arrivees_depuis_la_visite_d_avant_sont_en_tete(connecte):
    s = reglages.lire_seuil()
    connue = _offre(score=s + 50)
    visite = connecte.get("/api/a-faire").json()["derniere"]
    assert visite == connue
    neuve = _offre(score=s + 1)
    d = connecte.get(f"/api/a-faire?depuis={visite}").json()
    assert [(o["id"], o["nouvelle"]) for o in d["a_voir"]] == [(neuve, True), (connue, False)]
    assert d["derniere"] == neuve


def test_une_base_vide_n_a_pas_de_derniere_offre(connecte):
    assert connecte.get("/api/a-faire").json()["derniere"] == 0


def test_une_ancienne_quitte_la_file_et_se_reprend_sans_changer_de_statut(connecte):
    s = reglages.lire_seuil()
    vieille, basse = _offre(score=s + 5), _offre(score=s - 5)
    _vieillir(vieille)
    _vieillir(basse)
    d = connecte.get("/api/a-faire").json()
    assert vieille not in _ids(d["a_voir"])
    assert d["anciennes"] == 1
    anciennes = connecte.get("/api/anciennes").json()
    assert (_ids(anciennes["offres"]), anciennes["total"]) == ({vieille}, 1)
    assert connecte.get("/api/anciennes?limite=0").json() == {"offres": [], "total": 1}
    assert db.lire_offre(vieille)["statut"] == "nouveau"

    assert connecte.post(f"/api/offres/{vieille}/remettre-dans-la-file").status_code == 200
    d = connecte.get("/api/a-faire").json()
    assert vieille in _ids(d["a_voir"])
    assert d["anciennes"] == 0
    offre = db.lire_offre(vieille)
    assert offre["statut"] == "nouveau"
    assert offre["evenements"][-1]["type"] == "remise_en_file"


def test_remettre_une_offre_inconnue_repond_404(connecte):
    assert connecte.post("/api/offres/999999/remettre-dans-la-file").status_code == 404


def test_les_routes_des_anciennes_exigent_la_session(client):
    client.cookies.clear()
    assert client.get("/api/anciennes").status_code == 401
    assert client.post("/api/offres/1/remettre-dans-la-file",
                       headers={"Origin": "http://testserver"}).status_code == 401


@pytest.mark.parametrize("geste", ["statut", "desarchiver"])
def test_une_vieille_offre_remise_a_voir_y_parait(connecte, geste):
    """La fiche annonce « De retour dans « À voir » » : elle ne part pas droit dans Anciennes."""
    offre_id = _offre("interessante" if geste == "statut" else "nouveau",
                      score=reglages.lire_seuil() + 5)
    _vieillir(offre_id)
    if geste == "statut":
        _poser(connecte, offre_id, statut="nouveau")
    else:
        db.archiver(offre_id, "retirée du site")
        connecte.post(f"/api/offres/{offre_id}/desarchiver")
    assert offre_id in _ids(connecte.get("/api/a-faire").json()["a_voir"])


def _raisons(client) -> dict[int, str]:
    return {o["id"]: o["raison"] for o in client.get("/api/a-faire").json()["a_finir"]}


def test_une_annonce_retiree_se_dit_puis_s_archive_ou_se_garde(connecte):
    archivee, gardee = _offre("interessante"), _offre("interessante")
    for offre_id in (archivee, gardee):
        db.signaler_probablement_retiree(offre_id, "absente à deux vérifications")
    assert _raisons(connecte) == {archivee: "annonce_retiree", gardee: "annonce_retiree"}
    assert connecte.get(f"/api/offres/{gardee}").json()["annonce_retiree"] is True

    connecte.post(f"/api/offres/{archivee}/constat?en_ligne=false")
    connecte.post(f"/api/offres/{gardee}/constat?en_ligne=true")
    assert _raisons(connecte) == {gardee: "a_preparer"}
    assert db.lire_offre(archivee)["statut"] == "interessante"
    # Archivée, elle reste suivie dans « Candidatures », et se remet dans le flux.
    assert archivee in _ids(connecte.get("/api/candidatures").json()["je_postule"])
    connecte.post(f"/api/offres/{archivee}/desarchiver")
    assert _raisons(connecte)[archivee] == "a_preparer"


@pytest.mark.parametrize("verdict", ["interdite", "injoignable"])
def test_une_annonce_non_verifiable_n_est_pas_dite_retiree(connecte, verdict):
    offre_id = _offre("interessante")
    db.enregistrer_verification(offre_id, verdict, "raison inventée", datetime.now(),
                                avance=False, reinitialise=False)
    assert _raisons(connecte) == {offre_id: "a_preparer"}
    assert connecte.get(f"/api/offres/{offre_id}").json()["annonce_retiree"] is False


@pytest.mark.parametrize("verdict", ["interdite", "injoignable", "vivante", "retiree"])
def test_une_archivee_de_sa_main_ne_revient_pas_apres_une_verification(connecte, verdict):
    offre_id = _offre("interessante")
    connecte.post(f"/api/offres/{offre_id}/constat?en_ligne=false")
    db.enregistrer_verification(offre_id, verdict, "raison inventée", datetime.now(),
                                avance=verdict == "retiree", reinitialise=verdict == "vivante")
    if verdict == "retiree":
        db.signaler_probablement_retiree(offre_id, "absente à deux vérifications")
    assert _raisons(connecte) == {}


def test_une_archivee_revue_vivante_ne_redevient_pas_retiree_sans_preuve(connecte):
    offre_id, quand = _offre("interessante"), datetime.now()
    db.enregistrer_verification(offre_id, "retiree", "", quand, avance=True, reinitialise=False)
    db.archiver(offre_id, "absente à deux vérifications")
    assert _raisons(connecte) == {offre_id: "annonce_retiree"}
    db.enregistrer_verification(offre_id, "vivante", "", quand, avance=False, reinitialise=True)
    db.enregistrer_verification(offre_id, "injoignable", "", quand, avance=False,
                                reinitialise=False)
    assert _raisons(connecte) == {offre_id: "a_preparer"}


def test_un_rejet_leve_par_le_texte_complet_donne_trente_jours(connecte):
    offre_id = _offre("nouveau")
    _vieillir(offre_id)
    with db.connexion() as cx:
        cx.execute("UPDATE offres SET statut='ecartee', motif_ecartement=? WHERE id=?",
                   (db.PREFIXE_AUTOMATIQUE + "inventé", offre_id))
    offre = scorer(Offre(titre="Testeur", employeur="Exemple", description="Inventée.", url="",
                         source="test"))
    offre.rejete_auto, offre.differee = False, False
    db.enregistrer_texte_complet(offre_id, "Le texte entier, inventé.", offre, "collage")
    assert db.lire_offre(offre_id)["statut"] == "nouveau"
    assert db.lire_offre(offre_id)["remise_en_file_le"]


def _poste(titre="Testeur inventé", employeur="Exemple SA", lieu="Bourg-Exemple",
           source="test") -> int:
    offre = scorer(Offre(titre=titre, employeur=employeur, lieu=lieu, description="Inventée.",
                         url=f"https://offres.exemple.invalid/{uuid.uuid4().hex}", source=source))
    offre_id, _ = db.enregistrer_offre(offre)
    with db.connexion() as cx:
        cx.execute("UPDATE offres SET score = ?, statut = 'nouveau' WHERE id = ?",
                   (reglages.lire_seuil() + 5, offre_id))
    return offre_id


def test_un_poste_deja_en_je_postule_se_range_sous_sa_candidature(connecte):
    premiere = _poste()
    db.changer_statut(premiere, "interessante")
    seconde = _poste("Testeur inventé (H/F)", "Exemple", source="rss:autre")
    ailleurs = _poste("Testeur inventé (H/F)", "Exemple", "Ville-Exemple")
    d = connecte.get("/api/a-faire").json()
    assert _ids(d["a_finir"]) == {premiere}
    assert _ids(d["a_voir"]) == {ailleurs}

    mention = connecte.get(f"/api/offres/{premiere}").json()["meme_poste"]
    assert (mention["rangee"], _ids(mention["offres"])) == (False, {seconde})
    assert mention["offres"][0]["etat"] == "a_voir"
    mention = connecte.get(f"/api/offres/{seconde}").json()["meme_poste"]
    assert (mention["rangee"], _ids(mention["offres"])) == (True, {premiere})
    assert connecte.get(f"/api/offres/{ailleurs}").json()["meme_poste"] is None

    # La candidature écartée, l'autre annonce revient à décider.
    db.changer_statut(premiere, "ecartee", motif="inventé")
    assert seconde in _ids(connecte.get("/api/a-faire").json()["a_voir"])


def test_la_fiche_dit_ou_le_poste_a_ete_republie(connecte):
    """Le même intitulé, mot pour mot, n'ouvre pas de seconde offre à la collecte."""
    premiere = _poste()
    db.changer_statut(premiere, "interessante")
    for _ in range(2):
        revue = _poste(source="rss:autre")
        assert revue == premiere
        db.changer_statut(premiere, "interessante")
    republiee = connecte.get(f"/api/offres/{premiere}").json()["republiee"]
    assert [r["source"] for r in republiee] == ["rss:autre"]
    assert republiee[0]["url"].startswith("https://offres.exemple.invalid/")


def test_la_colonne_neuve_s_ajoute_a_une_base_d_avant(connecte):
    """L'image précédente lit et écrit toujours la base : la colonne est facultative."""
    offre_id = _offre()
    with db.connexion() as cx:
        cx.execute("ALTER TABLE offres DROP COLUMN remise_en_file_le")
    db.initialiser()
    with db.connexion() as cx:
        colonne = next(r for r in cx.execute("PRAGMA table_info(offres)")
                       if r["name"] == "remise_en_file_le")
    assert (colonne["notnull"], colonne["dflt_value"]) == (0, None)
    assert db.lire_offre(offre_id)["remise_en_file_le"] is None
