"""Les chiffres que la personne a confirmés, les seuls qu'une lettre peut donner sur elle.

Un CV n'est daté nulle part : rien ne dit que ses chiffres sont encore vrais. Chaque chiffre a donc
la date où elle l'a confirmé. Un résultat figé (« 113 cas de test réécrits ») se confirme une fois.
Un chiffre qui évolue (« six périmètres suivis ») n'est plus proposé au-delà de `DUREE`.

La liste vit en base, et se tient dans Réglages. `chiffres.yaml`, facultatif dans la configuration,
n'en est que la graine, importée une fois : elle évite de tout saisir au téléphone.
"""

from __future__ import annotations

import json
import logging
import uuid
from dataclasses import asdict, dataclass, replace
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import yaml

from . import config, db

log = logging.getLogger(__name__)

CLE = "chiffres"
FICHIER = "chiffres.yaml"
DUREE = timedelta(days=92)
LONGUEUR_MAX = 200


class ChiffreInconnu(LookupError):
    """Aucun chiffre de la liste ne porte cet identifiant."""


@dataclass(frozen=True)
class Chiffre:
    id: str
    fait: str
    valeur: str
    evolue: bool
    # La date ISO de la confirmation ; vide, il ne l'est pas encore.
    confirme_le: str = ""


def _aujourd_hui() -> date:
    return date.today()


def etat(chiffre: Chiffre) -> str:
    """`valable`, `a_confirmer` (jamais confirmé) ou `a_revoir` (il évolue, et sa date est passée)."""
    if not chiffre.confirme_le:
        return "a_confirmer"
    if chiffre.evolue and _aujourd_hui() - date.fromisoformat(chiffre.confirme_le) > DUREE:
        return "a_revoir"
    return "valable"


def _nouveau(fait: Any, valeur: Any, evolue: Any, confirme_le: Any = "") -> Chiffre:
    """Un chiffre, ou `ValueError` avec ce qui ne va pas."""
    fait, valeur = " ".join(str(fait or "").split()), " ".join(str(valeur or "").split())
    if not fait or not valeur:
        raise ValueError("Donne le fait et sa valeur.")
    if len(fait) > LONGUEUR_MAX or len(valeur) > LONGUEUR_MAX:
        raise ValueError(f"Le fait et sa valeur tiennent chacun en {LONGUEUR_MAX} caractères.")
    if not isinstance(evolue, bool):
        raise ValueError("Dis si le chiffre évolue : oui ou non.")
    # YAML rend une date ; `fromisoformat` refuse ce qui n'en est pas une.
    confirme = date.fromisoformat(str(confirme_le)).isoformat() if confirme_le else ""
    return Chiffre(uuid.uuid4().hex, fait, valeur, evolue, confirme)


def _depuis_le_fichier(chemin: Path) -> list[Chiffre]:
    brut = yaml.safe_load(chemin.read_text(encoding="utf-8")) or []
    if not isinstance(brut, list) or not all(isinstance(c, dict) for c in brut):
        raise ValueError("une liste de chiffres est attendue à la racine")
    return [_nouveau(c.get("fait"), c.get("valeur"), c.get("evolue"), c.get("confirme_le")) for c in brut]


def probleme_du_fichier(dossier: Path) -> str:
    """Ce qui empêche de lire la graine de cette configuration ; vide si elle est saine ou absente."""
    chemin = Path(dossier) / FICHIER
    if not chemin.exists():
        return ""
    try:
        _depuis_le_fichier(chemin)
    except ValueError as e:
        return f"{chemin} : {e}"
    except Exception as e:  # noqa: BLE001 — PyYAML lève d'autres erreurs que les siennes
        return f"{chemin} : illisible ({type(e).__name__})"
    return ""


def initialiser() -> None:
    """Importe la graine, une seule fois. Illisible, elle n'arrête pas la console."""
    chemin = config.DOSSIER_CONFIG / FICHIER
    if db.lire_reglage(CLE) is not None or not chemin.exists():
        return
    probleme = probleme_du_fichier(config.DOSSIER_CONFIG)
    if probleme:
        log.error("chiffres non importés : %s", probleme)
        return
    _ecrire(_depuis_le_fichier(chemin))


def _ecrire(chiffres: list[Chiffre]) -> None:
    db.ecrire_reglage(CLE, json.dumps([asdict(c) for c in chiffres], ensure_ascii=False))


def lister() -> list[Chiffre]:
    return [Chiffre(**c) for c in json.loads(db.lire_reglage(CLE) or "[]")]


def valables() -> list[Chiffre]:
    """Ceux qu'une lettre peut donner aujourd'hui."""
    return [c for c in lister() if etat(c) == "valable"]


def enregistrer(fait: str, valeur: str, evolue: bool, identifiant: str = "") -> None:
    """Ajoute un chiffre, ou corrige celui de cet identifiant. L'écrire, c'est le confirmer."""
    neuf = _nouveau(fait, valeur, evolue, _aujourd_hui().isoformat())
    if not identifiant:
        _ecrire([*lister(), neuf])
        return
    _remplacer(identifiant, replace(neuf, id=identifiant))


def confirmer(identifiant: str) -> None:
    """« Toujours vrai », à la date du jour."""
    _remplacer(identifiant, replace(_trouver(identifiant), confirme_le=_aujourd_hui().isoformat()))


def retirer(identifiant: str) -> None:
    _trouver(identifiant)
    _ecrire([c for c in lister() if c.id != identifiant])


def _trouver(identifiant: str) -> Chiffre:
    for c in lister():
        if c.id == identifiant:
            return c
    raise ChiffreInconnu


def _remplacer(identifiant: str, neuf: Chiffre) -> None:
    _trouver(identifiant)
    _ecrire([neuf if c.id == identifiant else c for c in lister()])
