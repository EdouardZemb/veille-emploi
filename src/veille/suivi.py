"""Les dates du suivi d'une candidature : l'envoi, la relance, l'entretien, la reprise (ADR-0004).

Module pur : aucune lecture de base ni d'horloge. `date_reprise` est le jour où une offre
revient dans « À faire » : remise à plus tard, en attente après une réponse, ou sans nouvelles
après un entretien. Une date refusée lève `DateRefusee`, dont le message se montre tel quel.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Any, Mapping

DELAI_RELANCE = 10
DELAI_ATTENTE = 10
DELAI_PLUS_TARD = 7
DELAI_APRES_ENTRETIEN = 7
# Au-delà, c'est une année mal tapée.
HORIZON = timedelta(days=730)

COLONNES: tuple[str, ...] = (
    "date_candidature", "date_relance_due", "date_entretien", "date_reprise")

# Les dates que chaque statut porte. Demandée ailleurs, une date est refusée, jamais ignorée.
_DATES_DU_STATUT: dict[str, tuple[str, ...]] = {
    "a_traiter": ("date_reprise",),
    "candidature_envoyee": ("date_candidature", "date_relance_due"),
    "relance_envoyee": ("date_candidature", "date_relance_due"),
    "reponse_recue": ("date_candidature", "date_reprise"),
    "entretien": ("date_candidature", "date_entretien", "date_reprise"),
}

_NOMS = {
    "date_candidature": "La date d'envoi",
    "date_relance_due": "La date de relance",
    "date_entretien": "La date de l'entretien",
    "date_reprise": "La date de reprise",
}

_RE_JOUR = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)
_RE_JOUR_ET_HEURE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", re.ASCII)


class DateRefusee(ValueError):
    """Une date impossible, ou qui contredit une autre."""


def jour_de(valeur: str | None) -> date | None:
    """Le jour d'une date enregistrée, avec ou sans heure ; None si elle manque ou est illisible."""
    try:
        return date.fromisoformat(str(valeur)[:10])
    except ValueError:
        return None


def _lisible(jour: date) -> str:
    return jour.strftime("%d/%m/%Y")


def _lire(colonne: str, valeur: Any) -> date:
    """Le jour d'une date demandée. Seul l'entretien porte une heure, facultative."""
    texte = str(valeur)
    try:
        if _RE_JOUR.fullmatch(texte):
            return date.fromisoformat(texte)
        if colonne == "date_entretien" and _RE_JOUR_ET_HEURE.fullmatch(texte):
            return datetime.fromisoformat(texte).date()
    except ValueError:
        pass
    raise DateRefusee(f"{_NOMS[colonne]} n'est pas une date valide.")


def _apres(jours: int, depart: date) -> str:
    return (depart + timedelta(days=jours)).isoformat()


def _verifier_demandees(statut: str, demandees: Mapping[str, str], aujourd_hui: date) -> None:
    """Chaque date demandée, prise seule : sa forme, l'horloge, et le statut qui la porte."""
    for colonne, valeur in demandees.items():
        if colonne not in _DATES_DU_STATUT.get(statut, ()):
            raise DateRefusee(f"{_NOMS[colonne]} ne se règle pas dans l'état de cette offre.")
        jour = _lire(colonne, valeur)
        if colonne == "date_candidature" and jour > aujourd_hui:
            raise DateRefusee("La date d'envoi est dans le futur.")
        if colonne == "date_reprise" and jour < aujourd_hui:
            raise DateRefusee("La date de reprise est déjà passée.")
        if jour > aujourd_hui + HORIZON:
            raise DateRefusee(f"{_NOMS[colonne]} est trop lointaine.")


def _verifier_ensemble(statut: str, dates: Mapping[str, Any]) -> None:
    """Les dates de l'offre, telles qu'elles seraient après : aucune n'en contredit une autre."""
    if statut in ("candidature_envoyee", "relance_envoyee"):
        envoi, relance = jour_de(dates.get("date_candidature")), jour_de(dates.get("date_relance_due"))
        if envoi and relance and relance < envoi:
            raise DateRefusee(f"La relance ne peut pas précéder l'envoi, le {_lisible(envoi)}.")
    if statut == "entretien":
        entretien, reprise = jour_de(dates.get("date_entretien")), jour_de(dates.get("date_reprise"))
        if entretien and reprise and reprise < entretien:
            raise DateRefusee(
                f"La date de reprise ne peut pas précéder l'entretien, le {_lisible(entretien)}.")


def _avec_reprise_apres_entretien(dates: dict[str, Any]) -> dict[str, Any]:
    """Une nouvelle date d'entretien déplace la reprise, sauf si une autre est demandée."""
    entretien = jour_de(dates.get("date_entretien"))
    if entretien and not dates.get("date_reprise"):
        dates["date_reprise"] = _apres(DELAI_APRES_ENTRETIEN, entretien)
    return dates


def dates_a_modifier(statut: str, demandees: Mapping[str, str], offre: Mapping[str, Any],
                     aujourd_hui: date) -> dict[str, Any]:
    """Les colonnes à écrire quand on change des dates sans changer de statut."""
    _verifier_demandees(statut, demandees, aujourd_hui)
    dates = _avec_reprise_apres_entretien(dict(demandees))
    _verifier_ensemble(statut, {**offre, **dates})
    return dates


def dates_du_statut(statut: str, demandees: Mapping[str, str], offre: Mapping[str, Any],
                    aujourd_hui: date) -> dict[str, Any]:
    """Les colonnes à écrire quand une offre prend `statut` : les dates demandées, sinon leur
    défaut. La reprise d'un état d'avant s'efface : elle ne vaut que pour lui."""
    _verifier_demandees(statut, demandees, aujourd_hui)
    dates: dict[str, Any] = {"date_reprise": None}
    if statut == "a_traiter":
        dates["date_reprise"] = _apres(DELAI_PLUS_TARD, aujourd_hui)
    elif statut == "candidature_envoyee":
        dates["date_candidature"] = aujourd_hui.isoformat()
        envoi = jour_de(demandees.get("date_candidature")) or aujourd_hui
        dates["date_relance_due"] = _apres(DELAI_RELANCE, envoi)
    elif statut == "relance_envoyee":
        dates["date_relance_due"] = _apres(DELAI_RELANCE, aujourd_hui)
    elif statut == "reponse_recue":
        dates["date_reprise"] = _apres(DELAI_ATTENTE, aujourd_hui)
    elif statut == "entretien":
        dates["date_entretien"] = None
    dates.update(demandees)
    dates = _avec_reprise_apres_entretien(dates)
    _verifier_ensemble(statut, {**offre, **dates})
    return dates
