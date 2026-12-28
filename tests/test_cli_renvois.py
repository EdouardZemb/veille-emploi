"""Les messages de la ligne de commande renvoient aux écrans qui existent (lot 3 de l'ADR-0003).

Depuis le lot 3, l'archive est au Bilan, les offres mises de côté se trouvent par le filtre d'état
de Toutes les offres, et un appareil s'abonne aux notifications dans Plus › Réglages : l'en-tête
n'a plus de bouton « Notifications ». Les clés VAPID naissent au démarrage de la console, dans
tous les modes : `veille init` est retirée (la fin du mode systemd). Les messages portent
leurs accents (`tests/test_accents.py`).
"""

from __future__ import annotations

import argparse

import pytest

from veille import cli, db, notifications, verification


def test_verifier_renvoie_au_bilan_pour_les_archivees(monkeypatch, capsys):
    monkeypatch.setattr(
        verification, "passe", lambda **k: verification.Rapport(sondees=[1], archivees=[1])
    )
    assert cli.cmd_verifier(argparse.Namespace(limite=60, sans_enrichir=True)) == 0
    sortie = capsys.readouterr().out
    assert "1 offre(s) archivées. Plus › Bilan pour les voir, " in sortie
    assert "Archive pour" not in sortie


def test_rescorer_renvoie_au_filtre_d_etat_pour_les_mises_de_cote(monkeypatch, capsys):
    monkeypatch.setattr(db, "rescorer_tout", lambda: (3, 0, 0, 2))
    assert cli.cmd_rescorer(argparse.Namespace()) == 0
    sortie = capsys.readouterr().out
    assert (
        "2 offre(s) mise(s) de côté : recevables plus tard, consultables par le filtre d'état "
        "« Mises de côté » de Plus › Toutes les offres, et dans le Bilan." in sortie
    )
    assert "filtre Statut" not in sortie


def test_tester_notification_dit_ou_naissent_les_cles_et_ou_s_abonner(monkeypatch, tmp_path,
                                                                      capsys):
    monkeypatch.setattr(notifications, "CHEMIN_VAPID", tmp_path / "absent.json")
    db.initialiser()
    for a in db.lister_abonnements():
        db.supprimer_abonnement(a["endpoint"])
    cli.cmd_tester_notification(argparse.Namespace(envoyer=False))
    sortie = capsys.readouterr().out
    assert "  clés VAPID absentes : elles naissent au démarrage de la console\n" in sortie
    assert "veille init" not in sortie
    assert "Il faut d'abord ouvrir la console sur le téléphone, puis" in sortie
    assert "Plus › Réglages, « Activer les notifications »" in sortie
    assert "lance `veille init`" not in sortie
    assert "tailnet" not in sortie


@pytest.mark.parametrize("resultat, signale", [
    ("ÉCHEC TOTAL : 2 offre(s) non signalée(s)", True),
    ("ECHEC TOTAL : 2 offre(s) non signalee(s)", True),
    ("échec : délai dépassé", True),
    ("12 lues, 0 échec", False),
])
def test_l_etat_signale_un_echec_avec_ou_sans_accent(capsys, resultat, signale):
    """Les bases gardent des résultats écrits avant les accents."""
    db.initialiser()
    db.marquer_etat_collecte("source-inventee", resultat=resultat)
    assert cli.cmd_etat(argparse.Namespace()) == 0
    (ligne,) = [x for x in capsys.readouterr().out.splitlines() if "source-inventee" in x]
    assert ("À REGARDER" in ligne) is signale
