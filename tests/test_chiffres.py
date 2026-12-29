"""Les chiffres confirmés (ADR-0005) : ce qu'une lettre peut donner sur la personne, et jusqu'à quand."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from tests.aide_session import connecter
from veille import chiffres, config, db
from veille.app import app

GRAINE = """
- {fait: Vérifications automatisées, valeur: "640", evolue: false, confirme_le: 2026-01-05}
- {fait: Récits suivis, valeur: "95", evolue: true, confirme_le: "2026-01-05"}
- {fait: Équipes servies, valeur: "4", evolue: true}
"""


@pytest.fixture
def dossier_config(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "CHEMIN_DB", tmp_path / "veille.sqlite3")
    monkeypatch.setattr(config, "DOSSIER_CONFIG", tmp_path)
    monkeypatch.setattr(chiffres, "_aujourd_hui", lambda: date(2026, 1, 5))
    db.initialiser()
    return tmp_path


@pytest.fixture
def client(dossier_config):
    with TestClient(app, follow_redirects=False) as c:
        connecter(c)
        yield c


def _etats():
    return {c.fait: chiffres.etat(c) for c in chiffres.lister()}


def test_la_graine_ne_s_importe_qu_une_fois(dossier_config):
    (dossier_config / chiffres.FICHIER).write_text(GRAINE, encoding="utf-8")
    chiffres.initialiser()
    assert _etats() == {"Vérifications automatisées": "valable", "Récits suivis": "valable",
                        "Équipes servies": "a_confirmer"}
    for c in chiffres.lister():
        chiffres.retirer(c.id)
    chiffres.initialiser()
    assert chiffres.lister() == []


def test_un_chiffre_qui_evolue_perime_un_resultat_fige_non(dossier_config, monkeypatch):
    chiffres.enregistrer("Récits suivis", "95", True)
    chiffres.enregistrer("Vérifications", "640", False)
    limite = date(2026, 1, 5) + chiffres.DUREE
    monkeypatch.setattr(chiffres, "_aujourd_hui", lambda: limite)
    assert {c.valeur for c in chiffres.valables()} == {"95", "640"}
    monkeypatch.setattr(chiffres, "_aujourd_hui", lambda: limite + timedelta(days=1))
    assert [c.valeur for c in chiffres.valables()] == ["640"]
    assert _etats()["Récits suivis"] == "a_revoir"
    chiffres.confirmer(chiffres.lister()[0].id)
    assert _etats()["Récits suivis"] == "valable"


@pytest.mark.parametrize("texte, dit", [
    ("fait: seul", "liste"), ("- {fait: A, valeur: '', evolue: true}", "valeur"),
    ("- {fait: A, valeur: '3', evolue: souvent}", "évolue"), ("- [", "illisible"),
    ("- {fait: A, valeur: '3', evolue: true, confirme_le: hier}", "chiffres.yaml"),
])
def test_une_graine_malformee_se_dit_et_n_arrete_rien(dossier_config, texte, dit):
    (dossier_config / chiffres.FICHIER).write_text(texte, encoding="utf-8")
    chiffres.initialiser()
    assert chiffres.lister() == [] and db.lire_reglage(chiffres.CLE) is None
    assert any(dit in p for p in config.verifier_dossier(dossier_config))


def test_la_liste_se_tient_au_telephone(client):
    client.post("/api/chiffres", json={"fait": "Récits  suivis", "valeur": "95", "evolue": True})
    (c,) = client.get("/api/chiffres").json()["chiffres"]
    assert (c["fait"], c["etat"], c["confirme_le"]) == ("Récits suivis", "valable", "2026-01-05")
    client.post("/api/chiffres", json={"id": c["id"], "fait": "Récits suivis", "valeur": "120", "evolue": True})
    (corrige,) = client.get("/api/chiffres").json()["chiffres"]
    assert corrige["valeur"] == "120" and corrige["id"] == c["id"]
    assert client.post(f"/api/chiffres/{c['id']}/confirmer").status_code == 200
    assert client.delete(f"/api/chiffres/{c['id']}").json()["chiffres"] == []


def test_un_chiffre_incomplet_ou_inconnu_est_refuse(client):
    r = client.post("/api/chiffres", json={"fait": "Récits", "valeur": " ", "evolue": True})
    assert r.status_code == 400 and "valeur" in r.json()["detail"]
    assert client.post("/api/chiffres/inconnu/confirmer").status_code == 404
    assert client.delete("/api/chiffres/inconnu").status_code == 404


def test_la_liste_demande_une_session(dossier_config):
    with TestClient(app, follow_redirects=False) as c:
        assert c.get("/api/chiffres").status_code == 401
