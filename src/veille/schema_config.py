"""Les clés qu'une configuration peut porter, et ce que leur valeur doit être.

`config.verifier_dossier` refuse ce qui empêche la console de noter. Ici, on AVERTIT de ce
qui passe sans bruit et ne sert à rien : une clé mal tapée, une valeur que le code ne connaît
pas, un libellé privé de ses accents. Un avertissement n'est jamais un refus : la vérification
tourne à chaque déploiement, et rien de tout cela ne vaut d'arrêter la console.

Une clé que le code se met à lire s'ajoute ici, sinon elle avertit à tort ; une clé qu'il ne
lit plus en part (`tests/test_avertissements_config.py`).
"""

from __future__ import annotations

import difflib
import re
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any

import yaml

from .exigences import ATTRIBUTS
from .models import Offre
from .scoring import PAYS_SERVIS

# --------------------------------------------------------------------------
# Les accents
# --------------------------------------------------------------------------

# Orthographes désaccentuées de mots qui en portent. En trouver une dans un texte
# destiné à être lu, c'est le défaut (invariant 1 : on normalise pour comparer,
# jamais pour écrire). `tests/test_accents.py` lit cette même liste. Un mot juste sans
# accent (« il publie ») n'y va pas ; un mot anglais (« Experience ») peut avertir à tort.
DESACCENTUES = (
    "reglementee", "qualite", "donnees", "reperee", "eliminatoire",
    "systeme", "systemes", "informatises", "developpement",
    "ingenierie", "conformite", "teletravail", "genere", "generee",
    "annoncee", "detectee", "validee", "differee", "ecartee", "completer",
    "preparation", "interet", "verifier",
    "experience", "metier", "maitrise", "geographique",
    "imprecis", "interim", "region", "duree", "soiree",
    "clientele", "securite", "precise", "indetermine", "exigee",
    "bareme",
)
_DESACCENTUE = re.compile(r"\b(" + "|".join(DESACCENTUES) + r")\b", re.IGNORECASE)


def mots_sans_accents(texte: str) -> list[str]:
    """Les mots de `texte` qui ont perdu leurs accents, tels qu'ils y sont écrits."""
    # Un accent décomposé (« e » suivi du signe) reste un accent : on recompose d'abord.
    recompose = unicodedata.normalize("NFC", texte)
    return sorted({m.group(1) for m in _DESACCENTUE.finditer(recompose)})


# --------------------------------------------------------------------------
# La forme attendue
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Table:
    """Des clés nommées. `libre` : les autres sont admises, sauf une clé presque connue."""

    cles: dict[str, Any]
    libre: bool = False


@dataclass(frozen=True)
class Noms:
    """Une table dont les clés sont des noms choisis par la personne."""

    element: Any


@dataclass(frozen=True)
class Liste:
    element: Any


@dataclass(frozen=True)
class Valeur:
    """Une valeur simple. `lisible` : un texte affiché ou envoyé, qui porte ses accents.
    `facultatif` : laissée vide, elle vaut absente, et le code le prévoit."""

    types: tuple[type, ...]
    attendu: str
    lisible: bool = False
    parmi: tuple[str, ...] = field(default=())
    facultatif: bool = False


TEXTE = Valeur((str,), "un texte est attendu")
LISIBLE = Valeur((str,), "un texte est attendu", lisible=True)
NOMBRE = Valeur((int, float), "un nombre est attendu")
BOOLEEN = Valeur((bool,), "true ou false est attendu")
FACULTATIF = Valeur((str,), "un texte est attendu", facultatif=True)
TEXTES = Liste(TEXTE)


def _parmi(*valeurs: str, admis: tuple[str, ...] = ()) -> Valeur:
    """L'une de ces valeurs. `admis` : celles que le code lit aussi, sans qu'on les propose."""
    choix = ", ".join(valeurs[:-1]) + f" ou {valeurs[-1]}"
    return Valeur((str,), f"valeur inconnue : {choix} est attendu",
                  parmi=valeurs + admis)


# La phrase du CV se compose dans ces deux langues (`assemblage.phrase_cv`).
_FORMULE = Table({"fr": LISIBLE, "en": TEXTE})

# Un atout lit le contrat sous `contrat` (`scoring._regle_atouts`), un éliminatoire sous le
# nom de l'attribut de l'offre, `type_contrat` (`scoring._texte_des_champs`).
_CHAMPS_D_ATOUT = Liste(_parmi("titre", "employeur", "lieu", "description", "contrat"))
# N'importe quel attribut texte de l'offre y est lu : on propose les plus utiles, on admet les autres.
_TEXTES_DE_L_OFFRE = tuple(c.name for c in fields(Offre) if str(c.type).startswith("str"))
_CHAMPS_D_OFFRE = Liste(_parmi("titre", "employeur", "lieu", "description", "type_contrat",
                               admis=("texte_complet", *_TEXTES_DE_L_OFFRE)))

_BAREME = Table({
    "devise": TEXTE, "plancher": NOMBRE, "cible_basse": NOMBRE, "cible_haute": NOMBRE,
    "poids_dans_cible": NOMBRE, "poids_au_dessus_cible": NOMBRE,
})

_LANGUE_D_ANNONCE = Table({
    "libelle": LISIBLE, "mise_en_attente": BOOLEEN, "motif": LISIBLE,
    "exception_langue_de_travail": Table({"libelle": LISIBLE, "motifs": TEXTES}),
})

CRITERES = Table({
    "version": NOMBRE,
    # Le reste du profil se lit par la personne (docs/CRITERES.md).
    "profil": Table({"nom": TEXTE, "nom_fichier": TEXTE}, libre=True),
    "familles": Noms(Table({
        "libelle": LISIBLE, "poids": NOMBRE, "formule_cv": _FORMULE, "motifs": TEXTES,
    })),
    "atouts": Noms(Table({
        "libelle": LISIBLE, "poids": NOMBRE, "plafond": NOMBRE,
        "poids_par_pays": Table({pays: NOMBRE for pays in PAYS_SERVIS}),
        "champs": _CHAMPS_D_ATOUT, "ignorer_contextes": TEXTES, "formule": _FORMULE,
        # `false` vaut « pas mis en avant », ce que la vérification admet.
        "mis_en_avant": Table({
            "libelle": LISIBLE, "titre": LISIBLE, "bouton": LISIBLE, "bouton_titre": LISIBLE,
        }),
        "motifs": TEXTES,
    })),
    "zones": Noms(Table({
        "libelle": LISIBLE, "poids": NOMBRE, "acces": _parmi("quotidien", "hybride"),
        "motifs": TEXTES,
    })),
    "geographie": Table({
        "indices_lieu": TEXTES,
        "teletravail_complet_motifs": TEXTES,
        "presence_partielle_motifs": TEXTES,
        "presence_totale_motifs": TEXTES,
        "pays": Noms(TEXTES),
        "bruit_agregateur": TEXTES,
        "employeur_lointain_motifs": TEXTES,
        "suisse_teletravail_complet": _parmi("signaler", "ecarter", "ignorer"),
        "lieu_inconnu_poids": NOMBRE,
        "lieux_imprecis": Noms(Table({"poids": NOMBRE, "motifs": TEXTES})),
        "lieu_imprecis_bruit": TEXTES,
    }),
    "langues": Noms(Table({
        "libelle": LISIBLE, "poids": NOMBRE, "exigence": _parmi(*ATTRIBUTS), "valeurs": TEXTES,
        "eliminatoire": BOOLEEN, "mise_en_attente": BOOLEEN, "motifs": TEXTES,
    })),
    "eliminatoires": Noms(Table({
        "libelle": LISIBLE, "champs": _CHAMPS_D_OFFRE, "motifs": TEXTES,
        "toujours_motifs": TEXTES,
        "sauf_si": Table({
            "famille_attribuee": BOOLEEN, "champs": _CHAMPS_D_OFFRE, "motifs": TEXTES,
        }),
    })),
    "salaire": Table({**{pays: _BAREME for pays in PAYS_SERVIS}, "poids_absent": NOMBRE}),
    "contrat": Table({
        "interim_suisse_duree_minimale_mois": NOMBRE, "interim_motifs": TEXTES,
        "cdi_bonus": NOMBRE,
    }),
    "scoring": Table({
        "poids_description": NOMBRE, "seuil_interessant": NOMBRE,
        "malus_donnees_partielles": NOMBRE,
    }),
    # Les langues que `dossier.detecter_langue` sait rendre.
    "langue_annonce": Table({langue: _LANGUE_D_ANNONCE for langue in ("fr", "en", "de")}),
    "contextes_ignores": Noms(Table({"libelle": LISIBLE, "motifs": TEXTES})),
    "affirmations_refusees": Liste(Table({
        "libelle": LISIBLE, "valeur": LISIBLE, "provenance": LISIBLE, "motifs": TEXTES,
    })),
    "entretien": Table({
        "declencheurs": Liste(Table({
            "cle_section": TEXTE, "categorie": TEXTE, "pourquoi": LISIBLE, "motifs": TEXTES,
            "pays": TEXTE,
        })),
        "intitules_a_risque": Table({"motifs": TEXTES, "avertissement": LISIBLE}),
    }),
})

SOURCES = Table({
    "france_travail": Table({
        "actif": BOOLEEN,
        # Les autres clés d'une recherche partent telles quelles à l'API.
        "recherches": Liste(Table({"libelle": TEXTE, "plafond": NOMBRE}, libre=True)),
    }),
    "arbeitnow": Table({"actif": BOOLEEN, "pages": NOMBRE, "mots_cles": TEXTES}),
    "courriel": Table({
        "mode": _parmi("libelle", "expediteurs", "union"), "libelle": TEXTE,
        "expediteurs": TEXTES,
    }),
    "rss": Liste(Table({
        "cle": TEXTE, "url": TEXTE, "actif": BOOLEEN, "mots_cles": TEXTES, "devise": TEXTE,
        "employeur_fixe": FACULTATIF, "employeur_motif": FACULTATIF, "lieu_motif": FACULTATIF,
        "lieu_par_defaut": TEXTE, "titre_nettoyage": FACULTATIF, "contrat_par_defaut": TEXTE,
    })),
    "enrichissement": Table({
        "actif": BOOLEEN, "domaines_interdits": TEXTES, "domaines_autorises": TEXTES,
        "plafond_quotidien": NOMBRE, "delai_entre_requetes_s": NOMBRE,
    }),
})


def cles_connues(*formes: Any) -> set[str]:
    """Toutes les clés nommées des deux fichiers."""
    trouvees: set[str] = set()
    for forme in formes or (CRITERES, SOURCES):
        if isinstance(forme, Table):
            trouvees |= set(forme.cles)
            trouvees |= cles_connues(*forme.cles.values()) if forme.cles else set()
        elif isinstance(forme, (Noms, Liste)):
            trouvees |= cles_connues(forme.element)
    return trouvees


# --------------------------------------------------------------------------
# Le contrôle
# --------------------------------------------------------------------------


def _nom(cle: Any) -> str:
    """Une clé dans un chemin, sur une seule ligne quoi qu'elle contienne."""
    return "".join(c if c.isprintable() else repr(c)[1:-1] for c in str(cle))


def _parcourir(noeud: Any, forme: Any, chemin: str) -> Iterator[tuple[str, str]]:
    """(chemin, écart) pour chaque écart de `noeud` à sa forme. Aucun ne cite une valeur
    mal formée : c'est une donnée de l'instance, et son chemin suffit à la retrouver."""
    if isinstance(forme, Valeur):
        if noeud is None or (noeud == "" and forme.parmi):
            if not forme.facultatif:
                attendu = forme.attendu.removeprefix("valeur inconnue : ")
                yield chemin, f"valeur vide : {attendu}"
            return
        # `True` est un entier en Python : un oui/non n'est pas un nombre.
        booleen_de_trop = isinstance(noeud, bool) and bool not in forme.types
        if not isinstance(noeud, forme.types) or booleen_de_trop:
            yield chemin, forme.attendu
        elif forme.parmi and noeud not in forme.parmi:
            yield chemin, forme.attendu
        elif forme.lisible and (mots := mots_sans_accents(noeud)):
            yield chemin, f"paraît privé de ses accents ({', '.join(mots)})"
        return

    # Une section vide vaut une section absente ; ce qu'elle casse est déjà refusé.
    if noeud is None:
        return
    if isinstance(forme, Liste):
        if not isinstance(noeud, list):
            yield chemin, "une liste est attendue"
            return
        for rang, element in enumerate(noeud):
            yield from _parcourir(element, forme.element, f"{chemin}[{rang}]")
        return

    if not isinstance(noeud, dict):
        if not (noeud is False and chemin.endswith(".mis_en_avant")):
            yield chemin, "une table est attendue"
        return
    for cle, valeur in noeud.items():
        sous = f"{chemin}.{_nom(cle)}" if chemin else _nom(cle)
        if isinstance(forme, Noms):
            yield from _parcourir(valeur, forme.element, sous)
        elif cle in forme.cles:
            yield from _parcourir(valeur, forme.cles[cle], sous)
        else:
            proches = difflib.get_close_matches(str(cle), list(forme.cles), n=1, cutoff=0.75)
            if proches:
                yield sous, f"clé inconnue, sans effet (clé proche : {proches[0]})"
            elif not forme.libre:
                yield sous, "clé inconnue, sans effet"


def ecarts(brut: Any, forme: Table, fichier: str) -> list[str]:
    """Un avertissement par écart de `brut` à `forme`, dans l'ordre du fichier."""
    return [f"{fichier} : {chemin} : {ecart}" for chemin, ecart in _parcourir(brut, forme, "")]


def _renvois(brut: dict[str, Any]) -> list[str]:
    """Les valeurs qui ne se jugent qu'avec une autre section : un contexte à ignorer se
    déclare dans `contextes_ignores`, et un niveau de langue dépend de son exigence."""
    trouves: list[str] = []

    def blocs(section: str) -> Iterator[tuple[str, dict[str, Any]]]:
        table = brut.get(section)
        for nom, bloc in (table.items() if isinstance(table, dict) else ()):
            if isinstance(bloc, dict):
                yield f"criteres.yaml : {section}.{_nom(nom)}", bloc

    def textes(valeur: Any) -> Iterator[tuple[int, str]]:
        for rang, element in enumerate(valeur if isinstance(valeur, list) else ()):
            if isinstance(element, str):
                yield rang, element

    contextes = brut.get("contextes_ignores")
    declares = set(contextes) if isinstance(contextes, dict) else set()
    for chemin, atout in blocs("atouts"):
        trouves += [f"{chemin}.ignorer_contextes[{rang}] : absent de contextes_ignores, sans effet"
                    for rang, nom in textes(atout.get("ignorer_contextes")) if nom not in declares]
        if atout.get("champs") and atout.get("ignorer_contextes"):
            trouves.append(f"{chemin}.ignorer_contextes : sans effet quand champs est posé")
    for chemin, langue in blocs("langues"):
        exigence = langue.get("exigence")
        if not isinstance(exigence, str) or exigence not in ATTRIBUTS:
            continue
        connues = ATTRIBUTS[exigence]["valeurs"]
        trouves += [f"{chemin}.valeurs[{rang}] : valeur inconnue, sans effet : "
                    f"{', '.join(connues)} pour {exigence}"
                    for rang, valeur in textes(langue.get("valeurs")) if valeur not in connues]
    return trouves


def _lire_table(chemin: Path) -> dict[str, Any] | None:
    """La table d'un fichier, ou None : absent, illisible ou d'une autre forme, il est déjà
    refusé par `config.verifier_dossier`, ou n'a rien à dire."""
    try:
        brut = yaml.safe_load(chemin.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 — le refus de `config.verifier_dossier` le dit déjà
        return None
    return brut if isinstance(brut, dict) else None


def _deja_refuse(avertissement: str, refus: list[str]) -> bool:
    """Vrai si un refus nomme déjà le chemin de cet avertissement. Une section qui n'est pas
    une table est refusée par ce qui lui manque : le refus nomme alors un chemin sous elle."""
    fichier, chemin = avertissement.split(" : ")[:2]
    suite = r"(?=[ .\[])" if avertissement.endswith("une table est attendue") else "(?= )"
    motif = re.compile(rf"{re.escape(fichier)} : {re.escape(chemin)}{suite}")
    return any(motif.search(r) for r in refus)


def avertissements(dossier: Path, refus: list[str] | None = None) -> list[str]:
    """Ce qui ne sert à rien dans un dossier de configuration (liste vide : rien à dire).

    `refus` : ce que `config.verifier_dossier` a déjà dit, qu'on ne répète pas. Ne lève
    jamais : un contrôle qui n'a pas pu tourner est un avertissement de plus, ni un silence
    ni un déploiement arrêté.
    """
    trouves: list[str] = []
    for fichier, forme in (("criteres.yaml", CRITERES), ("sources.yaml", SOURCES)):
        try:
            brut = _lire_table(Path(dossier) / fichier)
            if brut is None:
                continue
            trouves += ecarts(brut, forme, fichier)
            if forme is CRITERES:
                trouves += _renvois(brut)
        except Exception as e:  # noqa: BLE001 — un avertissement n'arrête jamais la commande
            trouves.append(f"{fichier} : les contrôles des clés, des valeurs et des accents "
                           f"n'ont pas pu tourner ({type(e).__name__})")
    return [a for a in trouves if not _deja_refuse(a, refus or [])]
