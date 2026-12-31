"""Le destinataire de la lettre (#114) : ses places, et une lettre qui se tient sans lui."""

import pytest

from veille import accord, destinataire, lettre

FR = """Camille Exemple

Employeur inventé  ·  {civilite} {contact}

{adresse}

**Objet : candidature**

Madame, Monsieur,

Le corps nomme [[ton téléphone]].

Je vous prie d'agréer, Madame, Monsieur, mes salutations.
"""
EN = """Employeur inventé

Dear {civilite} {contact},

The body.

Yours sincerely,
"""
MARQUEURS = {"civilite": accord.a_completer("contact_civilite"), "contact": accord.a_completer("contact"),
             "adresse": accord.a_completer("adresse_entreprise")}


def _mettre(texte, civilite="", nom="", adresse="", anglais=False):
    return lettre.recoller(destinataire.mettre(
        lettre.decouper(texte), {"contact": nom, "contact_civilite": civilite, "adresse_entreprise": adresse},
        "Employeur inventé", anglais))


@pytest.mark.parametrize("saisie, anglais, attendu", [
    ("Mme Durand", False, ("Madame", "Durand")),
    ("  m.  Jean Petit ", False, ("Monsieur", "Jean Petit")),
    ("Mme Durand", True, ("Ms", "Durand")),
    ("Dominique Durand", False, ("", "Dominique Durand")),
    ("Madame", False, ("Madame", "")),
    ("M", False, ("", "M")),
    ("[[Durand]]", False, ("", "Durand")),
    ("", False, ("", "")),
])
def test_une_ligne_donne_la_civilite_et_le_nom(saisie, anglais, attendu):
    assert destinataire.lire_saisie(saisie, anglais) == attendu


def test_sans_nom_la_lettre_se_tient_sans_rien_en_rouge_pour_lui():
    texte = _mettre(FR.format(**MARQUEURS))
    assert "Employeur inventé\n\n**Objet" in texte and "\n\nMadame, Monsieur,\n\n" in texte
    # Ce qui n'est pas le destinataire reste à compléter.
    assert texte.count("[[") == 1 and "[[ton téléphone]]" in texte
    assert _mettre(EN.format(**MARQUEURS), anglais=True) == EN.replace("{civilite} {contact}", "Hiring Team")


def test_un_nom_se_met_a_toutes_ses_places():
    texte = _mettre(FR.format(**MARQUEURS), "Madame", "Durand", "1 rue Fictive")
    assert texte == (FR.replace("Madame, Monsieur", "Madame Durand", 1).replace("Madame, Monsieur", "Madame")
                     .format(civilite="Madame", contact="Durand", adresse="1 rue Fictive"))
    assert "Dear Ms Durand," in _mettre(EN.format(**MARQUEURS), "Ms", "Durand", anglais=True)


def test_un_gabarit_sans_place_en_recoit_une():
    sans = "Employeur inventé\n\n**Objet : x**\n\nMadame, Monsieur,\n\nLe corps."
    assert _mettre(sans, "Madame", "Durand", "1 rue Fictive") == (
        "Employeur inventé  ·  Madame Durand\n\n1 rue Fictive\n\n**Objet : x**\n\nMadame Durand,\n\nLe corps.")
    assert _mettre(sans.replace("Employeur inventé", "Autre"), "Madame", "Durand") == (
        "Autre\n\nÀ l'attention de Madame Durand\n\n**Objet : x**\n\nMadame Durand,\n\nLe corps.")


def test_un_nom_sans_civilite_ne_change_pas_la_formule_francaise():
    texte = _mettre("Employeur inventé\n\nMadame, Monsieur,\n\nLe corps.", nom="Dominique Durand")
    assert texte == "Employeur inventé  ·  Dominique Durand\n\nMadame, Monsieur,\n\nLe corps."


@pytest.mark.parametrize("texte", [
    "Bonjour à tous,\n\nLe corps.",
    # Une phrase qui commence comme une formule n'en est pas une.
    "Madame Durand dirige l'équipe que je veux rejoindre.",
    # La formule et la suite sur la même ligne de bloc : on ne sait pas où elle finit.
    "Madame, Monsieur,\nLe corps.",
])
def test_sans_formule_d_appel_reconnue_rien_ne_change(texte):
    assert _mettre(texte, "Madame", "Durand") == texte


def test_remettre_le_meme_ne_change_rien():
    une = _mettre(FR.format(**MARQUEURS), "Madame", "Durand", "1 rue Fictive")
    assert _mettre(une, "Madame", "Durand", "1 rue Fictive") == une
