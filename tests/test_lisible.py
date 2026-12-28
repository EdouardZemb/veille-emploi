"""Ce que l'API rend à lire : des noms et des dates, jamais une clé de la base."""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from tests.aide_session import connecter
from veille import db, documents, dossier, reglages
from veille.app import app
from veille.config import charger_criteres
from veille.models import Offre


@pytest.fixture
def client():
    db.initialiser()
    with TestClient(app, follow_redirects=False) as c:
        connecter(c)
        yield c


def _offre(cle: str, source: str = "test", **champs) -> int:
    offre_id, _ = db.enregistrer_offre(Offre(
        titre=f"Testeur lisible {cle}", employeur=f"Lisible {cle}", lieu="Lieu inventé",
        url=f"https://annonces.example.invalid/lisible/{cle}", source=source))
    if champs:
        with db.connexion() as cx:
            cx.execute(f"UPDATE offres SET {', '.join(f'{c} = ?' for c in champs)} WHERE id = ?",
                       (*champs.values(), offre_id))
    return offre_id


@pytest.mark.parametrize("cle, nom", [
    ("france_travail", "France Travail"),
    ("arbeitnow", "Arbeitnow"),
    ("mail:site_invente", "Alertes mail (site_invente)"),
    ("rss:site_invente", "Flux RSS (site_invente)"),
    ("inconnue", "Inconnue"),
    ("source_inventee", "source_inventee"),
])
def test_une_source_se_lit_par_son_nom(cle, nom):
    assert reglages.source_lisible(cle) == nom


def test_le_bilan_nomme_les_familles_et_les_sources(client):
    cle, famille = next(iter(charger_criteres().familles.items()))
    _offre("famille", famille=cle, date_candidature="2026-12-01", statut="candidature_envoyee")
    _offre("sans-famille", source="mail:site_invente", famille="",
           date_candidature="2026-12-01", statut="candidature_envoyee")
    e = client.get("/api/entonnoir").json()
    familles = {ligne["famille"] for ligne in e["par_famille"]}
    assert {famille["libelle"], "Sans famille"} <= familles
    assert not familles & (set(charger_criteres().familles) | {"inconnue"})
    assert "Alertes mail (site_invente)" in {ligne["source"] for ligne in e["par_source"]}


def test_le_bilan_separe_ses_non_des_rejets_du_score(client):
    """Mêlés, les rejets du score passaient pour des motifs d'Edouard, et comptaient dans les trente
    qui conseillent de revoir les critères."""
    _offre("non", statut="ecartee", motif_ecartement="motif inventé par lui")
    _offre("rejet", statut="ecartee",
           motif_ecartement=db.PREFIXE_AUTOMATIQUE + "motif inventé du score")
    e = client.get("/api/entonnoir").json()
    siens = [m["motif"] for m in e["motifs_ecartement"]]
    du_score = [m["motif"] for m in e["rejets_automatiques"]]
    assert "motif inventé par lui" in siens and "motif inventé du score" in du_score
    assert not [m for m in siens if m.startswith(db.PREFIXE_AUTOMATIQUE)]
    assert "motif inventé par lui" not in du_score


def test_le_prochain_passage_se_lit_en_francais():
    assert re.fullmatch(r"\d\d/\d\d/\d{4} à \d\d:\d\d", reglages.lire_frequence()["prochain_passage"])


def test_une_exigence_validee_porte_ses_libelles(client):
    offre_id = _offre("exigence")
    with db.connexion() as cx:
        cx.execute("INSERT INTO exigences (offre_id, attribut, valeur, citation, proposee_par,"
                   " validee_le) VALUES (?, 'allemand', 'souhaite', 'citation inventée', 'test', ?)",
                   (offre_id, "2026-12-01T08:00:00"))
    (exigence,) = client.get(f"/api/offres/{offre_id}/exigences").json()["validees"]
    assert exigence["libelle"] and exigence["libelle"] != "allemand"
    assert exigence["valeur_lisible"] == "souhaité"
    assert exigence["valeur"] == "souhaite", "la clé, que la validation renvoie, ne change pas"


def test_ce_que_dit_un_kit_absent_ne_cite_pas_de_variable(monkeypatch, tmp_path):
    monkeypatch.setattr(documents, "CHEMIN_KIT", tmp_path / "absent")
    for texte in (documents.lister_kit()["message"], dossier.AVERTISSEMENT_KIT_PROVISOIRE):
        assert not re.search(r"VEILLE_|\.env|\.yaml", texte), texte
