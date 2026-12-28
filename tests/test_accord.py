"""« au poste de {{titre}} » : « de » s'élide devant une voyelle, et rien d'autre ne change."""

from __future__ import annotations

import pytest

from veille import accord, dossier, relance

OFFRE = {
    "titre": "Ingénieure tests", "employeur": "Atelier Exemple", "lieu": "Mulhouse",
    "statut": "candidature_envoyee", "canal_candidature": "courriel",
    "date_candidature": "2026-12-01T10:00:00",
    "description": "Nous recherchons une personne pour la recette, dans une équipe et avec vous.",
}


@pytest.mark.parametrize("titre", [
    "Ingénieur tests", "ingénieur tests", "Automaticien", "Équipier qualité", "Œnologue",
    "UX designer", "Opérateur", "Hydraulicien", "Hôte d'accueil", "Homologation logicielle",
])
def test_de_s_elide_devant_une_voyelle_ou_un_h_muet(titre):
    assert accord.accorder("au poste de {{titre}}.", {"titre": titre}) == "au poste d'{{titre}}."


@pytest.mark.parametrize("titre", [
    "Testeur", "Head of QA", "Hotline", "Hotfix manager", "Yield manager", "SRE", "8 testeurs",
    "[employeur non identifié dans l'annonce]", "(Ingénieur)", "", "   ",
])
def test_de_reste_devant_une_consonne_et_dans_le_doute(titre):
    assert accord.accorder("au poste de {{titre}}.", {"titre": titre}) == "au poste de {{titre}}."


def test_un_marqueur_sans_valeur_garde_son_de():
    assert accord.accorder("poste de {{inconnu}}", {}) == "poste de {{inconnu}}"


@pytest.mark.parametrize(("gabarit", "attendu"), [
    ("Au poste de **{{titre}}**", "Au poste d'**{{titre}}**"),
    ("au poste de\n**{{titre}}** à", "au poste\nd'**{{titre}}** à"),
    ("De {{ titre }}", "D'{{ titre }}"),
    # Rien que le mot « de » : ni une fin de mot, ni un autre mot entre lui et le marqueur.
    ("en mode {{titre}}", "en mode {{titre}}"),
    ("là-de {{titre}}", "là-de {{titre}}"),
    ("de l'offre {{titre}}", "de l'offre {{titre}}"),
    ("le {{titre}}, que {{titre}}", "le {{titre}}, que {{titre}}"),
])
def test_seul_le_de_du_gabarit_change(gabarit, attendu):
    assert accord.accorder(gabarit, {"titre": "Ingénieur"}) == attendu


def test_la_lettre_accorde_et_laisse_les_notes_intactes():
    gabarit = "<!-- poste de {{titre}} -->Candidature au poste de {{titre}} chez {{employeur}}"
    texte, manquants = dossier._remplir(gabarit, dossier._valeurs(OFFRE))
    assert texte == ("<!-- poste de {{titre}} -->"
                     "Candidature au poste d'Ingénieure tests chez Atelier Exemple")
    assert manquants == []


def test_la_relance_accorde_son_objet_et_son_texte():
    r = relance.preparer(OFFRE)
    assert r.objet == "Candidature au poste d'Ingénieure tests — suivi"
    assert "au poste\nd'**Ingénieure tests** à Mulhouse" in r.texte
