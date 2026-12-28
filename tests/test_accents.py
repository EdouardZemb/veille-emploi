"""On normalise pour COMPARER, jamais pour ÉCRIRE.

Edouard, le 02/10/2026 : « il y a encore ce problème d'encodage dans les
fichiers Markdown, à la lecture c'est un peu cracra. »

La passe précédente avait conclu « aucun défaut d'encodage », et c'était vrai
au sens strict : pas de mojibake, pas de U+FFFD, UTF-8 propre de bout en bout.
Le vrai défaut était ailleurs — **les chaînes étaient écrites sans accents**
dans `criteres.yaml` et dans le code, par une habitude née des couches de
citation qui mangent les caractères non-ASCII. Invisible dans le code, bien
visible dans la fiche d'offre et à l'écran :

    Famille : Recette des donnees et du decisionnel
    ELIMINATOIRE - hors de ta zone geographique
    A VERIFIER - Langue de travail anglaise annoncee

Ce fichier verrouille les deux moitiés de la règle :
  1. ce qui s'affiche porte ses accents ;
  2. ce qui compare normalise — et ne dépend donc pas de ces accents.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

from veille import config, scoring
from veille.config import charger_criteres, normaliser
from veille.models import Offre
from veille.schema_config import DESACCENTUES, mots_sans_accents

RACINE = Path(__file__).resolve().parent.parent

# La règle vit dans le code : `veille config verifier` l'applique à toute configuration.
_fautes = mots_sans_accents


# --------------------------------------------------------------------------
# 1. CE QUI S'AFFICHE PORTE SES ACCENTS
# --------------------------------------------------------------------------


def test_les_libelles_de_criteres_portent_leurs_accents():
    """Ils arrivent tels quels dans la fiche d'offre et dans la console."""
    brut = (config.CHEMIN_CRITERES).read_text(encoding="utf-8")
    fautifs = []
    for ligne in brut.splitlines():
        nu = ligne.lstrip()
        if nu.startswith(("libelle:", "motif:")) and _fautes(ligne):
            fautifs.append(f"{nu[:70]} -> {_fautes(ligne)}")
    assert fautifs == [], fautifs


def test_lexplication_dun_scoring_reel_porte_ses_accents():
    """Le chemin complet : critères -> contribution -> fiche d'offre."""
    o = Offre(titre="Ingenieur de test", lieu="Toulouse",
              description="Poste en presentiel, recette des logiciels.")
    scoring.scorer(o)
    for c in o.explication:
        assert not _fautes(c.libelle), f"{c.libelle} -> {_fautes(c.libelle)}"
        assert not _fautes(c.detail or ""), f"{c.detail} -> {_fautes(c.detail)}"


def test_une_offre_sans_famille_le_dit_avec_ses_accents():
    """L'autre chemin de la famille : aucun métier reconnu. Le libellé est écrit
    dans le code, pas dans les critères, et il s'affiche tel quel."""
    o = Offre(titre="Boulanger", lieu="Mulhouse", description="Fournil et levain.")
    scoring.scorer(o)
    assert not o.famille
    libelles = [c.libelle for c in o.explication]
    assert "Aucune famille de métier reconnue" in libelles, libelles
    for c in o.explication:
        assert not _fautes(c.libelle), f"{c.libelle} -> {_fautes(c.libelle)}"


def test_le_motif_de_rejet_porte_ses_accents():
    o = Offre(titre="QA Engineer", lieu="Toulouse",
              description="Poste en presentiel sur site.")
    scoring.scorer(o)
    assert o.rejete_auto
    assert not _fautes(o.motif_rejet_auto), _fautes(o.motif_rejet_auto)


@pytest.mark.parametrize("lieu,description,attendu", [
    ("", "Rejoignez notre équipe.", "Lieu non précisé"),
    ("Mulhouse", "Rejoignez notre équipe.", "Télétravail non précisé"),
    ("Sundgau, France", "Rejoignez notre équipe.", "Lieu imprécis - à vérifier"),
    ("Grand Est, France", "Rejoignez notre équipe.", "Lieu imprécis - à vérifier"),
    ("Zzvillebourg", "Rejoignez notre équipe.", "À VÉRIFIER - pays indéterminé"),
])
def test_les_libelles_du_lieu_et_du_teletravail_portent_leurs_accents(lieu, description, attendu):
    """« Télétravail non precise » et ses voisins : écrits dans le code, pas dans les
    critères, ils s'affichent tels quels — libellé, détail et motif de rejet."""
    o = Offre(titre="QA Engineer", lieu=lieu, description=description)
    scoring.scorer(o)
    libelles = [c.libelle for c in o.explication]
    assert attendu in libelles, libelles
    for c in o.explication:
        assert not _fautes(c.libelle), f"{c.libelle} -> {_fautes(c.libelle)}"
        assert not _fautes(c.detail or ""), f"{c.detail} -> {_fautes(c.detail)}"
    assert not _fautes(o.motif_rejet_auto or ""), _fautes(o.motif_rejet_auto)


def test_une_presence_exigee_hors_de_portee_le_dit_avec_ses_accents():
    """Le motif de rejet d'une zone tenable deux jours par semaine seulement."""
    o = Offre(titre="QA Engineer", lieu="Colmar",
              description="Presence sur site tous les jours.")
    scoring.scorer(o)
    assert o.rejete_auto
    assert o.motif_rejet_auto.startswith("Présence à temps plein exigée à Colmar")
    assert not _fautes(o.motif_rejet_auto), _fautes(o.motif_rejet_auto)


# --------------------------------------------------------------------------
# 1 bis. LES MESSAGES ÉCRITS DANS LE CODE
#
# La ligne de commande, la relance et l'affinement parlent à Edouard. Leurs
# messages se lisent dans la source, chacun sans avoir à provoquer son cas.
# --------------------------------------------------------------------------

MODULES_ACCENTUES = (
    "cli.py", "relance.py", "affinement.py", "app.py", "collecte.py", "completude.py", "db.py",
    "documents.py", "dossier.py", "enrichissement.py", "entretien.py",
    "notifications.py", "preparation.py", "reglages.py", "rendu.py", "scoring.py",
    "verification.py",
)

# Ce que ces modules écrivent sans l'afficher : la consigne et la lettre qui partent au
# modèle, son script, et les mots que l'on compare au texte rendu.
NON_AFFICHES = ("_CONSIGNE_MODELE", "_SCRIPT", "_SURVENTE", "prompt", "DECLENCHEURS_GENERIQUES",
                "PHRASES_EXPIREES")

# Seulement des formes sans autre lecture : « enregistre » ou « change » sont aussi des mots justes.
DESACCENTUES_DES_MESSAGES = DESACCENTUES + (
    # Cette liste respecte la casse : les capitales s'y écrivent. Les deux derniers mots se
    # disent aussi sans accent (« il publie ») : ils ne jugent que les messages du code.
    "ELIMINATOIRE", "COMPLETER", "VERIFIER", "publie", "plafonne",
    "recalculee", "criteres", "cote", "ete", "decisions", "touchees", "examinee", "automatisee",
    "archivee", "archivees", "completees", "retiree", "retirees", "CONSERVEES", "triees", "etait",
    "envoyee", "Envoyee", "envoyees", "reponse", "Reponse", "reponses", "collectees",
    "ecartement", "incomplete", "tetes", "creees", "expediteur", "expediteurs", "deja",
    "configurees", "declare", "entree", "libelle", "regle", "regler", "presentes", "pret",
    "trouvee", "trouvees", "generation", "echouera", "piece", "pieces", "Pieces", "francaise",
    "francais", "etiquettes", "separees", "redigee", "redigees", "Reference", "figee", "reecrite",
    "ecart", "ECART", "cles", "demarrage", "telephone", "Reglages", "echecs", "ECHEC", "ARRET",
    "REFUSES", "expedier", "reellement", "revoquees", "resolu", "prevue", "periode", "instantane",
    "fenetre", "defaut", "verifie", "verification", "derniere", "resoudre", "demarre", "designe",
    "boite", "reutilise", "deplacee", "assemblee", "reecrit", "reecrits", "etre", "retravailles",
    "inventes", "inventees", "ampute", "moitie", "remede", "reessayer", "elements", "etat",
    "annoncait", "dela", "indeterminee",
)
_MOTIF_MESSAGES = re.compile(
    r"\b(" + "|".join(DESACCENTUES_DES_MESSAGES) + r")\b"
    r"|\bA (?=regarder|REGARDER|ajouter|AJOUTER|coller)")
# Un nom de commande, de clé ou de dossier se cite tel qu'il s'écrit.
# Un statut entre apostrophes, dans une requête, est une clé.
_CITATIONS = re.compile(r"`[^`]*`|'[a-z_]+'|veille config verifier|\bcreer \| verifier\b|^veille [a-z]+$|/donnees\b")

# Une requête, ou le morceau d'une f-string qui en porte une : ses colonnes sont des clés.
_SQL = re.compile(r"\bSELECT |\bFROM offres\b|\bGROUP BY ")

def _messages(source: str) -> list[tuple[int, str]]:
    """Les chaînes de plus d'un mot, hors docstrings et hors `NON_AFFICHES`."""
    arbre = ast.parse(source)
    ecartes: set[int] = set()
    for n in ast.walk(arbre):
        if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant):
            ecartes.add(id(n.value))
        elif isinstance(n, (ast.Assign, ast.AnnAssign)) and any(
                isinstance(c, ast.Name) and c.id in NON_AFFICHES
                for c in getattr(n, "targets", None) or [n.target]):
            ecartes.update(id(m) for m in ast.walk(n.value))
    return [(n.lineno, n.value) for n in ast.walk(arbre)
            if isinstance(n, ast.Constant) and isinstance(n.value, str)
            and id(n) not in ecartes and " " in n.value.strip() and not _SQL.search(n.value)]


def _fautes_des_messages(source: str) -> list[str]:
    return [f"{ligne} : {m.group(0)}" for ligne, texte in _messages(source)
            for m in _MOTIF_MESSAGES.finditer(_CITATIONS.sub("", texte))]


@pytest.mark.parametrize("module", MODULES_ACCENTUES)
def test_les_messages_du_code_portent_leurs_accents(module):
    source = (RACINE / "src" / "veille" / module).read_text(encoding="utf-8")
    assert len(_messages(source)) > 3, "un garde qui ne lit rien passe toujours"
    assert _fautes_des_messages(source) == []


@pytest.mark.parametrize("source,fautes", [
    ('print("Reponse vide.")', ["1 : Reponse"]),
    ('print(f"{n} offre(s) recalculee(s)")', ["1 : recalculee"]),
    ('"""Une docstring sans accents, deja la."""', []),
    ('prompt = f"La lettre assemblee : {x}"', []),
    ('print("sous `expediteurs:` du fichier")', []),
    ('print("le kit va dans /donnees/kit")', []),
    ('sql = "UPDATE offres SET statut=\'ecartee\' WHERE id=?"', []),
    ('x = d["cree_le"], d["archivees"]', []),
])
def test_le_garde_des_messages_lit_ce_qui_s_affiche(source, fautes):
    assert _fautes_des_messages(source) == fautes


@pytest.mark.parametrize("code,attendu", [
    ("fr", "français"), ("en", "anglais"), ("de", "allemand"), ("", "indéterminée"),
])
def test_la_langue_se_nomme_avec_ses_accents(code, attendu):
    from veille.dossier import langue_lisible

    assert langue_lisible(code) == attendu


# --------------------------------------------------------------------------
# 2. CE QUI COMPARE NORMALISE
#
# C'est l'autre moitié, et elle a mordu le jour même : `enrichissement`
# testait `"ELIMINATOIRE" in c.libelle`. Le libellé accentué est devenu
# « ÉLIMINATOIRE », et le signalement des révélations défavorables s'est tu
# SANS BRUIT. Un test manquait exactement là.
# --------------------------------------------------------------------------


def test_aucune_comparaison_ne_depend_dun_accent():
    """Statique : on interdit de comparer sur une chaîne accentuée.

    Une comparaison doit passer par `normaliser()`. Si elle teste directement
    un fragment accentué, elle casse au premier libellé retouché.
    """
    fautifs = []
    for f in sorted((RACINE / "src" / "veille").rglob("*.py")):
        for i, ligne in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            nu = ligne.lstrip()
            if nu.startswith("#") or "normaliser" in ligne:
                continue
            # « "..." in <quelque chose>.libelle » ou « .startswith("...") »
            for m in re.finditer(r'"([^"\n]*[àâäéèêëîïôöùûüçÀÉÈÊÎÔÙÇ][^"\n]*)"'
                                 r'\s*in\s|\.startswith\("([^"\n]*'
                                 r'[àâäéèêëîïôöùûüçÀÉÈÊÎÔÙÇ][^"\n]*)"\)', ligne):
                fautifs.append(f"{f.name}:{i} {nu[:80]}")
    assert fautifs == [], (
        "ces comparaisons dependent d'un accent — passe par normaliser() :\n"
        + "\n".join(fautifs))


def test_les_revelations_defavorables_survivent_a_un_libelle_accentue():
    """Le defaut REEL du 02/10 : « ELIMINATOIRE » ne retrouvait plus
    « ÉLIMINATOIRE », et le signalement s'etait tu sans bruit."""
    from veille.enrichissement import Preuve  # noqa: F401
    from veille import enrichissement

    source = (RACINE / "src" / "veille" / "enrichissement.py").read_text(encoding="utf-8")
    assert '"ELIMINATOIRE" in c.libelle' not in source
    assert "normaliser(c.libelle)" in source


def test_normaliser_retire_bien_les_accents():
    """Le contrat de la fonction, pour que les deux moitiés tiennent."""
    assert "eliminatoire" in normaliser("ÉLIMINATOIRE - hors zone")
    assert "qualite" in normaliser("Test & Qualité")
    assert "interim" in normaliser("Intérim suisse")


# --------------------------------------------------------------------------
# 3. LA CHARGE UTILE N'EST JAMAIS NORMALISÉE
# --------------------------------------------------------------------------


def test_le_texte_de_lannonce_arrive_accentue_dans_la_lettre():
    """Si une normalisation touchait la charge utile, ce test tomberait."""
    from veille import assemblage

    offre = {
        "titre": "Ingénieur Qualité",
        "description": ("Vous interviendrez sur les tests système des "
                        "terminaux et la qualité des données."),
        "explication": [
            {"libelle": "Famille : Intégration, vérification et validation (IVVQ)",
             "points": 30, "detail": '"tests systeme" dans la description'},
        ],
    }
    a = assemblage.assembler(offre, langue="fr")
    if a.paragraphe:
        assert "système" in a.paragraphe or "systeme" not in a.paragraphe, (
            "le terme cité doit garder la casse ET les accents de l'annonce")


def test_la_raison_d_un_point_dit_l_intitule_avec_son_accent():
    """Un mot seul, glissé dans une phrase, échappe au contrôle des messages, qui lit les phrases."""
    o = Offre(titre="QA Engineer", lieu="Mulhouse", description="Rejoignez notre équipe.")
    scoring.scorer(o)
    details = [c.detail for c in o.explication if c.detail and "dans l'" in c.detail]
    assert any(d.endswith("dans l'intitulé") for d in details), details
