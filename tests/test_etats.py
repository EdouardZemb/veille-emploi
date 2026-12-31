from datetime import date

import pytest

from veille import etats
from veille.models import STATUTS, cle_poste

AUJ = date(2026, 11, 20)


def _o(id, statut, score=50, **champs):
    return {"id": id, "statut": statut, "score": score,
            "date_collecte": "2026-11-01T08:00:00", **champs}


@pytest.mark.parametrize("statut, etat", [
    ("nouveau", "a_voir"), ("a_traiter", "a_voir"), ("interessante", "je_postule"),
    ("candidature_envoyee", "envoyee"), ("relance_envoyee", "envoyee"),
    ("reponse_recue", "envoyee"), ("entretien", "entretien"),
    ("ecartee", "close"), ("refus", "close"), ("accepte", "close"),
    ("differee", "mise_de_cote"),
])
def test_chaque_statut_a_son_etat(statut, etat):
    assert etats.etat_de({"statut": statut}) == etat


def test_aucun_statut_connu_n_est_sans_etat():
    for s in STATUTS:
        assert etats.etat_de({"statut": s}) in (*etats.ETATS, etats.MISE_DE_COTE)


@pytest.mark.parametrize("offre", [{}, {"statut": None}, {"statut": "inconnu"}])
def test_un_statut_inconnu_leve(offre):
    with pytest.raises(ValueError):
        etats.etat_de(offre)


@pytest.mark.parametrize("offre, raison", [
    ({"statut": "candidature_envoyee", "date_relance_due": "2026-11-20"}, "relance_due"),
    ({"statut": "candidature_envoyee", "date_relance_due": "2026-11-19"}, "relance_due"),
    ({"statut": "relance_envoyee", "date_relance_due": "2026-11-01"}, "relance_due"),
    ({"statut": "candidature_envoyee", "date_relance_due": "2026-11-21"}, None),
    ({"statut": "candidature_envoyee", "date_relance_due": None}, None),
    ({"statut": "reponse_recue", "date_relance_due": "2026-11-01"}, None),
    ({"statut": "interessante", "dossier_chemin": "2026-11-20_x_y"}, "a_envoyer"),
    ({"statut": "interessante", "dossier_chemin": "d", "dossier_incomplet": False}, "a_envoyer"),
    ({"statut": "interessante", "dossier_chemin": "d", "dossier_incomplet": True}, "a_completer"),
    ({"statut": "interessante", "dossier_chemin": "d", "lettre_a_completer": 1}, "a_completer"),
    ({"statut": "interessante", "dossier_chemin": "d", "lettre_a_completer": 0}, "a_envoyer"),
    ({"statut": "interessante", "dossier_chemin": "", "dossier_incomplet": True}, "a_preparer"),
    ({"statut": "interessante", "dossier_chemin": ""}, "a_preparer"),
    ({"statut": "interessante", "dossier_chemin": None}, "a_preparer"),
    ({"statut": "nouveau"}, None),
    ({"statut": "entretien"}, None),
    # Une réponse d'attente revient au jour choisi, jamais par l'ancienne date de relance.
    ({"statut": "reponse_recue", "date_reprise": "2026-11-20"}, "a_reprendre"),
    ({"statut": "reponse_recue", "date_reprise": "2026-11-21"}, None),
    ({"statut": "candidature_envoyee", "date_reprise": "2026-11-01"}, None),
    # Un entretien reste affiché tout son jour ; passé, il se tait jusqu'à sa reprise.
    ({"statut": "entretien", "date_entretien": "2026-12-05T10:00"}, "entretien"),
    ({"statut": "entretien", "date_entretien": "2026-11-20"}, "entretien"),
    ({"statut": "entretien", "date_entretien": "2026-11-20T09:00"}, "entretien"),
    ({"statut": "entretien", "date_entretien": "2026-11-19T09:00",
      "date_reprise": "2026-11-26"}, None),
    ({"statut": "entretien", "date_entretien": "2026-11-13", "date_reprise": "2026-11-20"},
     "apres_entretien"),
    ({"statut": "entretien", "date_reprise": "2026-11-20"}, "entretien_a_dater"),
    ({"statut": "entretien", "date_reprise": "2026-11-21"}, None),
])
def test_la_raison_d_a_finir(offre, raison):
    assert etats.raison_a_finir(offre, AUJ) == raison


def _ids(offres):
    return [o["id"] for o in offres]


def test_la_file_compose_ses_trois_groupes():
    offres = [
        _o(1, "nouveau", 80), _o(2, "nouveau", 60), _o(3, "nouveau", 30),
        _o(4, "a_traiter", 70), _o(5, "interessante", 50),
        _o(6, "interessante", 40, dossier_chemin="d"),
        _o(7, "candidature_envoyee", date_relance_due="2026-11-19"),
        _o(8, "candidature_envoyee", date_relance_due="2026-11-30"),
        _o(9, "relance_envoyee", date_relance_due="2026-11-20"),
    ]
    file = etats.composer_a_faire(offres, 45, AUJ)
    assert _ids(file["a_finir"]) == [7, 9, 6, 5]
    assert _ids(file["a_voir"]) == [1, 2]
    assert _ids(file["plus_tard"]) == [4]
    assert file["a_voir_restantes"] == 0
    assert all("etat" in o for g in ("a_finir", "a_voir", "plus_tard") for o in file[g])
    assert [o["raison"] for o in file["a_finir"]] == [
        "relance_due", "relance_due", "a_envoyer", "a_preparer"]


def test_a_finir_met_les_echeances_devant():
    offres = [
        _o(1, "interessante", 90),
        _o(2, "candidature_envoyee", 90, date_relance_due="2026-11-18"),
        _o(3, "reponse_recue", 50, date_reprise="2026-11-17"),
        _o(4, "entretien", 50, date_entretien="2026-11-10", date_reprise="2026-11-19"),
        _o(5, "entretien", 90, date_entretien="2026-11-25T09:00"),
        _o(6, "entretien", 50, date_entretien="2026-11-21"),
        _o(7, "interessante", 10, dossier_chemin="d"),
        _o(8, "interessante", 95),
        _o(9, "entretien", 50, date_reprise="2026-11-20"),
    ]
    file = etats.composer_a_faire(offres, 45, AUJ)
    assert _ids(file["a_finir"]) == [6, 5, 3, 2, 4, 9, 7, 8, 1]


def test_une_plus_tard_echue_revient_en_tete_d_a_voir():
    offres = [
        _o(1, "nouveau", 99),
        _o(2, "a_traiter", 10, date_reprise="2026-11-20"),
        _o(3, "a_traiter", 90, date_reprise="2026-11-21"),
        _o(4, "a_traiter", 20, date_reprise="2026-11-18"),
        _o(5, "a_traiter", 95),
        _o(6, "a_traiter", 80, date_reprise="2026-11-01", archivee_le="2026-11-10"),
    ]
    file = etats.composer_a_faire(offres, 45, AUJ, limite_a_voir=2)
    assert _ids(file["a_voir"]) == [4, 2]
    assert [o["revenue"] for o in file["a_voir"] + file["plus_tard"]] == [True, True, False, False]
    assert file["a_voir_restantes"] == 1
    # Les prochaines à revenir d'abord ; celles d'avant ce lot, sans date, en dernier.
    assert _ids(file["plus_tard"]) == [3, 5]


def test_seule_une_plus_tard_est_revenue():
    echue = {"date_reprise": "2026-11-20"}
    assert etats.revenue({"statut": "a_traiter", **echue}, AUJ) is True
    assert etats.revenue({"statut": "reponse_recue", **echue}, AUJ) is False
    assert etats.revenue({"statut": "a_traiter"}, AUJ) is False


def test_les_entretiens_se_trient_par_date():
    offres = [_o(1, "entretien", 90), _o(2, "entretien", 10, date_entretien="2026-12-02"),
              _o(3, "entretien", 10, date_entretien="2026-12-01T09:00")]
    assert _ids(etats.grouper_candidatures(offres)["entretien"]) == [3, 2, 1]


def test_une_reponse_d_attente_se_trie_par_sa_reprise():
    offres = [_o(1, "candidature_envoyee", date_relance_due="2026-11-25"),
              _o(2, "reponse_recue", date_relance_due="2026-11-01", date_reprise="2026-11-28")]
    assert _ids(etats.grouper_candidatures(offres)["envoyee"]) == [1, 2]


def test_un_dossier_incomplet_vient_entre_le_pret_et_l_a_preparer():
    file = etats.composer_a_faire([
        _o(1, "interessante", 90),
        _o(2, "interessante", 80, dossier_chemin="d", dossier_incomplet=True),
        _o(3, "interessante", 10, dossier_chemin="d"),
    ], 45, AUJ)
    assert [o["raison"] for o in file["a_finir"]] == ["a_envoyer", "a_completer", "a_preparer"]


def test_le_seuil_est_inclus():
    file = etats.composer_a_faire([_o(1, "nouveau", 45)], 45, AUJ)
    assert _ids(file["a_voir"]) == [1]


def test_a_voir_s_arrete_a_la_limite():
    offres = [_o(i, "nouveau", 50 + i) for i in range(55)]
    file = etats.composer_a_faire(offres, 45, AUJ, limite_a_voir=50)
    assert len(file["a_voir"]) == 50
    assert _ids(file["a_voir"]) == list(range(54, 4, -1))
    assert file["a_voir_restantes"] == 5


def test_a_score_egal_la_plus_recente_d_abord():
    offres = [
        _o(1, "nouveau", 60, date_collecte="2026-11-01T09:00:00"),
        _o(2, "nouveau", 60, date_collecte="2026-11-02T09:00:00"),
    ]
    file = etats.composer_a_faire(offres, 45, AUJ)
    assert _ids(file["a_voir"]) == [2, 1]


def test_a_date_de_relance_egale_le_meilleur_score_d_abord():
    offres = [
        _o(1, "candidature_envoyee", 40, date_relance_due="2026-11-10"),
        _o(2, "candidature_envoyee", 70, date_relance_due="2026-11-10"),
    ]
    file = etats.composer_a_faire(offres, 45, AUJ)
    assert _ids(file["a_finir"]) == [2, 1]


def test_un_score_absent_compte_pour_zero():
    offres = [_o(1, "a_traiter", None), _o(2, "a_traiter", 10)]
    file = etats.composer_a_faire(offres, 0, AUJ)
    assert _ids(file["plus_tard"]) == [2, 1]


def test_une_offre_nouvelle_archivee_n_est_pas_a_voir():
    offres = [_o(1, "nouveau", 80, archivee_le="2026-11-10"),
              _o(2, "a_traiter", 80, archivee_le="2026-11-10")]
    file = etats.composer_a_faire(offres, 45, AUJ)
    assert file["a_voir"] == [] and file["plus_tard"] == []


def test_une_candidature_archivee_reste_suivie():
    offres = [_o(1, "candidature_envoyee", date_relance_due="2026-11-10",
                 archivee_le="2026-11-12"),
              _o(2, "interessante", archivee_le="2026-11-12")]
    file = etats.composer_a_faire(offres, 45, AUJ)
    assert _ids(file["a_finir"]) == [1, 2]
    groupes = etats.grouper_candidatures(offres)
    assert _ids(groupes["envoyee"]) == [1]
    assert _ids(groupes["je_postule"]) == [2]


def test_la_composition_ne_touche_pas_les_offres_recues():
    offres = [_o(1, "nouveau", 80), _o(2, "interessante"), _o(3, "a_traiter")]
    etats.composer_a_faire(offres, 45, AUJ)
    etats.grouper_candidatures(offres)
    assert all("etat" not in o and "raison" not in o and "dossier" not in o
               for o in offres)


def test_les_candidatures_se_groupent():
    offres = [
        _o(1, "interessante", 50, dossier_chemin="d"),
        _o(2, "interessante", 60, dossier_chemin=""),
        _o(3, "candidature_envoyee", date_relance_due="2026-11-25"),
        _o(4, "relance_envoyee", date_relance_due="2026-11-22"),
        _o(5, "reponse_recue"),
        _o(6, "entretien"),
        _o(7, "nouveau"), _o(8, "ecartee"), _o(9, "differee"),
    ]
    g = etats.grouper_candidatures(offres)
    assert list(g) == ["je_postule", "envoyee", "entretien"]
    assert _ids(g["je_postule"]) == [2, 1]
    assert [o["dossier"] for o in g["je_postule"]] == [False, True]
    assert _ids(g["envoyee"]) == [4, 3, 5]
    assert _ids(g["entretien"]) == [6]
    assert all(o["etat"] for liste in g.values() for o in liste)


def test_les_entretiens_se_trient_par_score_puis_par_collecte():
    offres = [
        _o(1, "entretien", 40),
        _o(2, "entretien", 80),
        _o(3, "entretien", 40, date_collecte="2026-11-05T08:00:00"),
    ]
    assert _ids(etats.grouper_candidatures(offres)["entretien"]) == [2, 3, 1]


def test_les_je_postule_se_trient_par_score_puis_par_collecte():
    offres = [
        _o(1, "interessante", 40),
        _o(2, "interessante", 80),
        _o(3, "interessante", 40, date_collecte="2026-11-05T08:00:00"),
    ]
    assert _ids(etats.grouper_candidatures(offres)["je_postule"]) == [2, 3, 1]


def test_les_envoyees_a_echeance_egale_le_meilleur_score_d_abord():
    offres = [
        _o(1, "candidature_envoyee", 30, date_relance_due="2026-11-25"),
        _o(2, "relance_envoyee", 70, date_relance_due="2026-11-25"),
        _o(3, "reponse_recue", 20),
        _o(4, "reponse_recue", 90),
    ]
    assert _ids(etats.grouper_candidatures(offres)["envoyee"]) == [2, 1, 4, 3]


def test_une_a_traiter_sous_le_seuil_reste_dans_plus_tard():
    file = etats.composer_a_faire([_o(1, "a_traiter", 10)], 45, AUJ)
    assert _ids(file["plus_tard"]) == [1]
    assert file["a_voir"] == []


def test_une_offre_sans_date_de_collecte_se_trie_apres_celle_qui_en_a_une():
    sans = {"id": 1, "statut": "nouveau", "score": 60}
    avec = _o(2, "nouveau", 60)
    file = etats.composer_a_faire([sans, avec], 45, AUJ)
    assert _ids(file["a_voir"]) == [2, 1]
    sans_none = {**sans, "date_collecte": None}
    file = etats.composer_a_faire([sans_none, avec], 45, AUJ)
    assert _ids(file["a_voir"]) == [2, 1]


def test_un_statut_inconnu_est_nomme_dans_l_erreur():
    with pytest.raises(ValueError, match="statut sans état.*'inconnu'"):
        etats.etat_de({"statut": "inconnu"})


def test_un_score_absent_passe_apres_un_score_fractionnaire():
    offres = [_o(1, "entretien", None), _o(2, "entretien", 0.5)]
    assert _ids(etats.grouper_candidatures(offres)["entretien"]) == [2, 1]


def test_la_limite_de_a_voir_vaut_cinquante_par_defaut():
    offres = [_o(i, "nouveau", 50) for i in range(51)]
    file = etats.composer_a_faire(offres, 45, AUJ)
    assert len(file["a_voir"]) == 50
    assert file["a_voir_restantes"] == 1


def test_une_offre_archivee_n_arrete_pas_la_composition():
    offres = [_o(1, "nouveau", 80, archivee_le="2026-11-10"),
              _o(2, "nouveau", 70),
              _o(3, "interessante")]
    file = etats.composer_a_faire(offres, 45, AUJ)
    assert _ids(file["a_voir"]) == [2]
    assert _ids(file["a_finir"]) == [3]


_STATUTS_DES_FILTRES = [
    ("a_voir", ("nouveau", "a_traiter")),
    ("je_postule", ("interessante",)),
    ("envoyee", ("candidature_envoyee", "relance_envoyee", "reponse_recue")),
    ("entretien", ("entretien",)),
    ("close", ("ecartee", "refus", "accepte")),
    ("mise_de_cote", ("differee",)),
]


@pytest.mark.parametrize("etat, statuts", _STATUTS_DES_FILTRES)
def test_les_statuts_de_chaque_etat(etat, statuts):
    assert etats.statuts_du_filtre(etat) == statuts


def test_sans_etat_le_filtre_rend_les_offres_en_cours():
    assert etats.statuts_du_filtre(None) == (
        "nouveau", "a_traiter", "interessante", "candidature_envoyee",
        "relance_envoyee", "reponse_recue", "entretien",
    )


@pytest.mark.parametrize("inconnu", ["ecartee", "Close", "", "plus_tard"])
def test_un_etat_inconnu_leve(inconnu):
    with pytest.raises(ValueError, match="état inconnu"):
        etats.statuts_du_filtre(inconnu)


def test_les_filtres_font_le_tour_des_statuts():
    mis_bout_a_bout = [s for etat in etats.ETATS_FILTRABLES for s in etats.statuts_du_filtre(etat)]
    assert sorted(mis_bout_a_bout) == sorted(STATUTS)
    assert len(mis_bout_a_bout) == len(STATUTS) == 11


@pytest.mark.parametrize("filtre, etat", [
    ("a_traiter", "a_voir"), ("interessante", "je_postule"),
    ("candidature_envoyee", "envoyee"), ("relance_envoyee", "envoyee"),
    ("reponse_recue", "envoyee"), ("entretien", "entretien"),
    ("ecartee", "close"), ("refus", "close"), ("accepte", "close"),
    ("differee", "mise_de_cote"),
])
def test_un_lien_d_entree_se_traduit_en_etat(filtre, etat):
    assert etats.etat_du_lien(filtre) == etat


@pytest.mark.parametrize("filtre", [None, "", "nouveau", "inconnu", "close"])
def test_un_lien_vers_la_file_ne_demande_aucun_etat(filtre):
    assert etats.etat_du_lien(filtre) is None


# --- La file ne montre que le récent et le vivant (ADR-0006) ------------------------------


def test_les_nouvelles_passent_devant_puis_les_revenues_puis_le_score():
    offres = [
        _o(10, "nouveau", 90), _o(11, "nouveau", 50), _o(12, "nouveau", 60),
        _o(3, "a_traiter", 10, date_reprise="2026-11-20"), _o(4, "nouveau", 70),
    ]
    file = etats.composer_a_faire(offres, 45, AUJ, depuis=10)
    assert _ids(file["a_voir"]) == [12, 11, 3, 10, 4]
    assert [o.get("nouvelle") for o in file["a_voir"]] == [True, True, None, False, False]


def test_sans_visite_d_avant_aucune_n_est_nouvelle():
    file = etats.composer_a_faire([_o(1, "nouveau", 50), _o(2, "nouveau", 60)], 45, AUJ)
    assert _ids(file["a_voir"]) == [2, 1]
    assert [o["nouvelle"] for o in file["a_voir"]] == [False, False]


@pytest.mark.parametrize("champs, attendu", [
    ({"date_collecte": "2026-10-21T08:00:00"}, True),
    ({"date_collecte": "2026-10-22T08:00:00"}, False),
    ({"date_collecte": "2026-08-01T08:00:00", "remise_en_file_le": "2026-10-22T23:00:00"}, False),
    ({"date_collecte": "2026-08-01T08:00:00", "remise_en_file_le": "2026-10-21T01:00:00"}, True),
    ({"date_collecte": "2026-08-01T08:00:00", "remise_en_file_le": None}, True),
    ({"date_collecte": "illisible"}, False),
    ({"date_collecte": None}, False),
])
def test_trente_jours_sans_decision_font_une_ancienne(champs, attendu):
    assert etats.ancienne({"statut": "nouveau", **champs}, AUJ) is attendu


@pytest.mark.parametrize("statut", [s for s in STATUTS if s != "nouveau"])
def test_seule_une_offre_sans_decision_vieillit(statut):
    assert etats.ancienne({"statut": statut, "date_collecte": "2026-01-01"}, AUJ) is False


def test_les_anciennes_quittent_la_file_par_score():
    vieille = {"date_collecte": "2026-08-01T08:00:00"}
    offres = [
        _o(1, "nouveau", 50, **vieille), _o(2, "nouveau", 80, **vieille), _o(3, "nouveau", 60),
        _o(4, "nouveau", 44, **vieille), _o(5, "nouveau", 90, archivee_le="2026-11-01", **vieille),
        _o(6, "a_traiter", 90, **vieille),
    ]
    file = etats.composer_a_faire(offres, 45, AUJ, limite_a_voir=1)
    assert _ids(file["a_voir"]) == [3]
    assert file["a_voir_restantes"] == 0
    assert _ids(file["anciennes"]) == [2, 1]
    assert _ids(file["plus_tard"]) == [6]


@pytest.mark.parametrize("champs, raison", [
    ({"probablement_retiree": 1}, "annonce_retiree"),
    ({"probablement_retiree": 1, "dossier_chemin": "", }, "annonce_retiree"),
    ({"probablement_retiree": 1, "dossier_incomplet": True}, "annonce_retiree"),
    # Archivée par la vérification avant « Je postule » : il n'a encore rien décidé.
    ({"archivee_le": "2026-11-10", "disparue_le": "2026-11-08"}, "annonce_retiree"),
    # Archivée de sa main : plus rien à finir.
    ({"archivee_le": "2026-11-10", "verifiee_par": "edouard"}, None),
    # Une sonde lancée après son archivage réécrit `verifiee_par`, pas le motif.
    ({"archivee_le": "2026-11-10", "verifiee_par": "auto",
      "archive_motif": "constatée retirée par Edouard"}, None),
    ({"archivee_le": "2026-11-10", "verifiee_par": "auto",
      "archive_motif": "constate retiree par Edouard"}, None),
    # Archivée par la vérification, puis revue vivante.
    ({"archivee_le": "2026-11-10", "disparue_le": None}, "a_envoyer"),
    # Signalée retirée, après son dernier constat « encore en ligne ».
    ({"probablement_retiree": 1, "verifiee_par": "edouard"}, "annonce_retiree"),
    # Ce que la console n'a pas pu vérifier n'est jamais dit retiré.
    ({"probablement_retiree": 0, "verdict_verification": "interdite"}, "a_envoyer"),
    ({"probablement_retiree": 0, "verdict_verification": "injoignable"}, "a_envoyer"),
    # Une première absence n'est pas encore une preuve.
    ({"probablement_retiree": 0, "verdict_verification": "retiree", "echecs_verification": 1},
     "a_envoyer"),
])
def test_un_dossier_dont_l_annonce_est_retiree_le_dit(champs, raison):
    offre = {"statut": "interessante", "dossier_chemin": "d", **champs}
    assert etats.raison_a_finir(offre, AUJ) == raison


def test_une_candidature_envoyee_ne_se_dit_pas_retiree():
    offre = {"statut": "candidature_envoyee", "probablement_retiree": 1,
             "date_relance_due": "2026-11-20"}
    assert etats.annonce_retiree(offre) is False
    assert etats.raison_a_finir(offre, AUJ) == "relance_due"


def test_les_annonces_retirees_ferment_a_finir():
    file = etats.composer_a_faire([
        _o(1, "interessante", 50, probablement_retiree=1, dossier_chemin="d"),
        _o(2, "interessante", 90, probablement_retiree=1), _o(3, "interessante", 10),
    ], 45, AUJ)
    assert _ids(file["a_finir"]) == [3, 2, 1]


def test_candidatures_dit_l_annonce_retiree():
    groupes = etats.grouper_candidatures([
        _o(1, "interessante", 90, probablement_retiree=1), _o(2, "interessante", 10)])
    assert [o["annonce_retiree"] for o in groupes["je_postule"]] == [True, False]


def _p(id, statut, lieu="Bourg-Exemple", titre="Testeur", employeur="Exemple SA", **champs):
    return _o(id, statut, 60, titre=titre, employeur=employeur, lieu=lieu, **champs)


def test_un_poste_une_ligne_dans_a_finir():
    """Le dossier prêt l'emporte sur celui à préparer, puis la première vue."""
    offres = [_p(1, "interessante"), _p(2, "interessante", dossier_chemin="d"),
              _p(3, "interessante"), _p(4, "nouveau"), _p(5, "a_traiter")]
    assert etats.ranger_les_memes_postes(offres) == {1: 2, 3: 2, 4: 2, 5: 2}
    file = etats.composer_a_faire(offres, 45, AUJ)
    assert _ids(file["a_finir"]) == [2]
    assert file["a_voir"] == file["plus_tard"] == file["anciennes"] == []


def test_une_offre_rangee_n_arrete_pas_la_composition():
    offres = [_p(1, "interessante"), _p(2, "nouveau"), _p(3, "nouveau", titre="Autre")]
    assert _ids(etats.composer_a_faire(offres, 45, AUJ)["a_voir"]) == [3]


@pytest.mark.parametrize("statut", ["candidature_envoyee", "relance_envoyee", "reponse_recue",
                                    "entretien"])
def test_un_poste_deja_envoye_range_les_autres(statut):
    offres = [_p(1, "interessante", dossier_chemin="d"), _p(2, statut), _p(3, "nouveau")]
    assert etats.ranger_les_memes_postes(offres) == {1: 2, 3: 2}


def test_une_candidature_envoyee_ne_se_range_jamais():
    offres = [_p(1, "candidature_envoyee"), _p(2, "candidature_envoyee"), _p(3, "entretien"),
              _p(4, "nouveau")]
    assert etats.ranger_les_memes_postes(offres) == {4: 3}


@pytest.mark.parametrize("autre", [
    {"lieu": "Ville-Exemple"}, {"lieu": ""}, {"lieu": None}, {"titre": "Testeur senior"},
    {"employeur": "Autre Exemple"}, {"employeur": ""}, {"titre": None},
])
def test_dans_le_doute_deux_lignes(autre):
    offres = [_p(1, "interessante"), _p(2, "interessante", **autre)]
    assert etats.ranger_les_memes_postes(offres) == {}


def test_le_meme_poste_dans_deux_villes_garde_ses_deux_lignes():
    offres = [_p(1, "interessante"), _p(2, "interessante", lieu="Ville-Exemple"),
              _p(3, "nouveau", lieu="Ville-Exemple")]
    assert etats.ranger_les_memes_postes(offres) == {3: 2}
    assert _ids(etats.composer_a_faire(offres, 45, AUJ)["a_finir"]) == [1, 2]


def test_une_offre_sans_employeur_n_empeche_pas_de_ranger_les_autres():
    offres = [_p(1, "entretien", employeur=""), _p(2, "interessante"), _p(3, "nouveau"),
              _p(4, "nouveau", employeur="")]
    assert etats.ranger_les_memes_postes(offres) == {3: 2}


def test_deux_lieux_absents_sont_le_meme():
    offres = [_p(1, "interessante", lieu=None), _p(2, "nouveau", lieu="")]
    assert etats.ranger_les_memes_postes(offres) == {2: 1}


def test_rien_ne_se_range_sous_une_annonce_retiree():
    """La nouvelle est peut-être la seule encore en ligne ; la retirée garde sa ligne."""
    offres = [_p(1, "interessante", dossier_chemin="d", probablement_retiree=1), _p(2, "nouveau"),
              _p(3, "interessante", archivee_le="2026-11-01", verifiee_par="edouard")]
    assert etats.ranger_les_memes_postes(offres) == {}


def test_une_archivee_revue_vivante_ne_range_rien_sous_elle():
    """Archivée de sa main, elle n'a pas de ligne dans la file : l'offre à voir y disparaîtrait."""
    offres = [_p(1, "interessante", archivee_le="2026-11-01"),
              _p(2, "nouveau")]
    assert etats.ranger_les_memes_postes(offres) == {}


@pytest.mark.parametrize("premiere, retiree, rangees", [
    ({"statut": "interessante"}, {}, {1: 2}),
    ({"statut": "interessante", "dossier_chemin": "d"}, {"dossier_chemin": "d"}, {1: 2}),
    ({"statut": "candidature_envoyee"}, {"dossier_chemin": "d"}, {1: 2}),
    # Le seul dossier du poste garde sa ligne : il dit que son annonce est partie.
    ({"statut": "interessante"}, {"dossier_chemin": "d"}, {}),
])
def test_une_retiree_se_range_sous_une_vivante(premiere, retiree, rangees):
    offres = [_p(1, "interessante", probablement_retiree=1, **retiree), _p(2, **premiere)]
    assert etats.ranger_les_memes_postes(offres) == rangees


def test_deux_offres_a_voir_restent_deux_et_une_close_ne_range_rien():
    offres = [_p(1, "nouveau"), _p(2, "nouveau"), _p(3, "refus"), _p(4, "differee"),
              _p(5, "ecartee")]
    assert etats.ranger_les_memes_postes(offres) == {}


@pytest.mark.parametrize("un, autre", [
    (("Testeur (H/F)", "Exemple SA"), ("Testeur", "Exemple")),
    (("Testeur (m/w/d)", "EXEMPLE GmbH"), ("Testeur H-F", "Exemple Sàrl")),
    (("Ingénieur qualité", "Éxemple"), ("ingenieur qualite", "Exemple")),
])
def test_un_poste_se_reconnait_d_une_source_a_l_autre(un, autre):
    assert cle_poste(*un) == cle_poste(*autre) != ""


@pytest.mark.parametrize("un, autre", [
    (("Testeur 50 %", "Exemple"), ("Testeur 100 %", "Exemple")),
    (("Développeur C", "Exemple"), ("Développeur D", "Exemple")),
    (("Testeur", "SA"), ("Testeur", "AG")),
])
def test_deux_postes_restent_distincts(un, autre):
    assert cle_poste(*un) != cle_poste(*autre)
