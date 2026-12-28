"""Les dates du suivi : leurs défauts par statut, et ce qui se refuse (ADR-0004)."""

from __future__ import annotations

from datetime import date

import pytest

from veille import suivi
from veille.models import STATUTS

AUJ = date(2026, 12, 28)


@pytest.mark.parametrize("statut, attendu", [
    ("nouveau", {"date_reprise": None}),
    ("interessante", {"date_reprise": None}),
    ("a_traiter", {"date_reprise": "2027-01-04"}),
    ("candidature_envoyee", {"date_candidature": "2026-12-28", "date_relance_due": "2027-01-07",
                             "date_reprise": None}),
    ("relance_envoyee", {"date_relance_due": "2027-01-07", "date_reprise": None}),
    ("reponse_recue", {"date_reprise": "2027-01-07"}),
    ("entretien", {"date_entretien": None, "date_reprise": "2027-01-04"}),
    ("refus", {"date_reprise": None}),
])
def test_chaque_statut_pose_ses_dates(statut, attendu):
    assert suivi.dates_du_statut(statut, {}, {}, AUJ) == attendu


def test_une_date_demandee_remplace_son_defaut():
    assert suivi.dates_du_statut("a_traiter", {"date_reprise": "2027-02-01"}, {}, AUJ) == {
        "date_reprise": "2027-02-01"}


def test_la_relance_par_defaut_suit_la_date_d_envoi_choisie():
    dates = suivi.dates_du_statut("candidature_envoyee", {"date_candidature": "2026-12-20"}, {}, AUJ)
    assert dates["date_candidature"] == "2026-12-20"
    assert dates["date_relance_due"] == "2026-12-30"


def test_un_entretien_date_revient_sept_jours_apres():
    dates = suivi.dates_du_statut("entretien", {"date_entretien": "2027-01-12T14:30"}, {}, AUJ)
    assert dates == {"date_entretien": "2027-01-12T14:30", "date_reprise": "2027-01-19"}


def test_une_reprise_demandee_avec_l_entretien_est_gardee():
    demandees = {"date_entretien": "2027-01-12", "date_reprise": "2027-01-15"}
    assert suivi.dates_du_statut("entretien", demandees, {}, AUJ) == demandees
    assert suivi.dates_a_modifier("entretien", demandees, {}, AUJ) == demandees


def test_deplacer_l_entretien_deplace_la_reprise():
    offre = {"date_entretien": "2027-01-05", "date_reprise": "2027-01-12"}
    assert suivi.dates_a_modifier("entretien", {"date_entretien": "2027-01-20"}, offre, AUJ) == {
        "date_entretien": "2027-01-20", "date_reprise": "2027-01-27"}


def test_corriger_l_heure_garde_la_reprise_choisie():
    offre = {"date_entretien": "2027-01-05T14:30", "date_reprise": "2027-01-08"}
    assert suivi.dates_a_modifier(
        "entretien", {"date_entretien": "2027-01-05T15:00"}, offre, AUJ) == {
        "date_entretien": "2027-01-05T15:00"}


def test_un_entretien_reporte_sans_date_revient_pour_la_noter():
    offre = {"date_entretien": "2027-01-05T14:30", "date_reprise": "2027-01-12"}
    assert suivi.dates_a_modifier("entretien", {"date_entretien": ""}, offre, AUJ) == {
        "date_entretien": None, "date_reprise": "2027-01-04"}
    assert suivi.dates_a_modifier(
        "entretien", {"date_entretien": "", "date_reprise": "2027-01-06"}, offre, AUJ) == {
        "date_entretien": None, "date_reprise": "2027-01-06"}


def test_changer_la_relance_ne_touche_qu_elle():
    offre = {"date_candidature": "2026-12-20", "date_relance_due": "2026-12-30"}
    assert suivi.dates_a_modifier(
        "candidature_envoyee", {"date_relance_due": "2027-01-15"}, offre, AUJ) == {
        "date_relance_due": "2027-01-15"}


@pytest.mark.parametrize("valeur", [
    "", "demain", "2027-02-30", "2027-1-5", "20270105", "2027-W01-1", "2027-01-05T10:00",
    "2027-01-05 ", "2027-01-05\n", "٢٠٢٧-٠١-٠٥",
])
def test_une_date_impossible_est_refusee(valeur):
    with pytest.raises(suivi.DateRefusee) as refus:
        suivi.dates_a_modifier("candidature_envoyee", {"date_relance_due": valeur}, {}, AUJ)
    assert str(refus.value) == "La date de relance n'est pas une date valide."


@pytest.mark.parametrize("valeur", ["2027-01-12T25:00", "2027-01-12T10:00:00", "2027-01-12T", "x"])
def test_une_heure_d_entretien_impossible_est_refusee(valeur):
    with pytest.raises(suivi.DateRefusee) as refus:
        suivi.dates_a_modifier("entretien", {"date_entretien": valeur}, {}, AUJ)
    assert str(refus.value) == "La date de l'entretien n'est pas une date valide."


@pytest.mark.parametrize("statut, demandees, offre, message", [
    ("candidature_envoyee", {"date_candidature": "2026-12-29"}, {},
     "La date d'envoi est dans le futur."),
    ("candidature_envoyee",
     {"date_candidature": "2026-12-20", "date_relance_due": "2026-12-19"}, {},
     "La relance ne peut pas précéder l'envoi, le 20/12/2026."),
    ("relance_envoyee", {"date_relance_due": "2026-01-07"}, {"date_candidature": "2026-12-20"},
     "La relance ne peut pas précéder l'envoi, le 20/12/2026."),
    ("candidature_envoyee", {"date_candidature": "2026-12-20"}, {"date_relance_due": "2026-12-19"},
     "La relance ne peut pas précéder l'envoi, le 20/12/2026."),
    ("a_traiter", {"date_reprise": "2026-12-27"}, {}, "La date de reprise est déjà passée."),
    ("entretien", {"date_reprise": "2027-01-11"}, {"date_entretien": "2027-01-12T09:00"},
     "La date de reprise ne peut pas précéder l'entretien, le 12/01/2027."),
    ("entretien", {"date_entretien": "2027-01-14", "date_reprise": "2027-01-13"},
     {"date_entretien": "2027-01-12"},
     "La date de reprise ne peut pas précéder l'entretien, le 14/01/2027."),
])
def test_une_date_qui_en_contredit_une_autre_est_refusee(statut, demandees, offre, message):
    with pytest.raises(suivi.DateRefusee) as refus:
        suivi.dates_a_modifier(statut, demandees, offre, AUJ)
    assert str(refus.value) == message


@pytest.mark.parametrize("statut, demandees, message", [
    # L'envoi par défaut est d'aujourd'hui : la relance choisie ne le précède pas.
    ("candidature_envoyee", {"date_relance_due": "2026-12-27"},
     "La relance ne peut pas précéder l'envoi, le 28/12/2026."),
    ("relance_envoyee", {"date_relance_due": "2026-11-30"},
     "La relance ne peut pas précéder l'envoi, le 01/12/2026."),
    ("candidature_envoyee", {"date_candidature": "9999-12-31"},
     "La date d'envoi est dans le futur."),
    ("entretien", {"date_entretien": "9999-12-31"}, "La date de l'entretien est trop lointaine."),
    ("candidature_envoyee", {"date_candidature": "2024-12-27"},
     "La date d'envoi est trop ancienne."),
    ("a_traiter", {"date_reprise": "2028-12-28"}, "La date de reprise est trop lointaine."),
    ("entretien", {"date_entretien": "2027-01-12", "date_reprise": "2027-01-11"},
     "La date de reprise ne peut pas précéder l'entretien, le 12/01/2027."),
])
def test_un_nouveau_statut_refuse_les_memes_dates(statut, demandees, message):
    with pytest.raises(suivi.DateRefusee) as refus:
        suivi.dates_du_statut(statut, demandees, {"date_candidature": "2026-12-01"}, AUJ)
    assert str(refus.value) == message


def test_un_nouvel_entretien_ne_lit_pas_celui_d_avant():
    offre = {"date_entretien": "2027-03-01", "date_reprise": "2027-03-08"}
    assert suivi.dates_du_statut("entretien", {}, offre, AUJ) == {
        "date_entretien": None, "date_reprise": "2027-01-04"}


@pytest.mark.parametrize("statut, demandees, offre", [
    ("candidature_envoyee", {"date_candidature": "2026-12-28", "date_relance_due": "2026-12-28"}, {}),
    ("a_traiter", {"date_reprise": "2026-12-28"}, {}),
    # Un ancien entretien ne contraint que l'état « Entretien ».
    ("reponse_recue", {"date_reprise": "2026-12-29"}, {"date_entretien": "2027-01-12"}),
    ("entretien", {"date_entretien": "2027-01-12", "date_reprise": "2027-01-12"}, {}),
    ("entretien", {"date_entretien": "2027-01-12T09:00", "date_reprise": "2027-01-12"}, {}),
    ("candidature_envoyee", {"date_relance_due": "2028-12-27"}, {}),
    ("candidature_envoyee", {"date_candidature": "2024-12-28"}, {}),
    # Une reprise passée ne bloque que si on la redemande.
    ("reponse_recue", {"date_candidature": "2026-12-01"}, {"date_reprise": "2026-12-20"}),
    # Un entretien passé se note après coup.
    ("entretien", {"date_entretien": "2026-12-01"}, {}),
    # Une date d'avant illisible ne bloque pas la nouvelle.
    ("candidature_envoyee", {"date_relance_due": "2027-01-12"}, {"date_candidature": "illisible"}),
])
def test_les_bornes_sont_admises(statut, demandees, offre):
    dates = suivi.dates_a_modifier(statut, demandees, offre, AUJ)
    assert demandees.items() <= dates.items()


@pytest.mark.parametrize("statut", STATUTS)
def test_une_date_etrangere_au_statut_est_refusee(statut):
    for colonne in suivi.COLONNES:
        admise = colonne in suivi._DATES_DU_STATUT.get(statut, ())
        try:
            suivi.dates_a_modifier(statut, {colonne: "2026-12-28"}, {}, AUJ)
        except suivi.DateRefusee as refus:
            assert not admise
            assert str(refus).endswith(" ne se règle pas dans l'état de cette offre.")
        else:
            assert admise


@pytest.mark.parametrize("valeur, jour", [
    (None, None), ("", None), ("illisible", None),
    ("2027-01-12", date(2027, 1, 12)), ("2027-01-12T14:30", date(2027, 1, 12)),
])
def test_le_jour_d_une_date_enregistree(valeur, jour):
    assert suivi.jour_de(valeur) == jour
