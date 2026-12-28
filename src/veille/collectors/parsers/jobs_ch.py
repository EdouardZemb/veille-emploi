"""Parseur des alertes mail jobs.ch / jobup.ch / jobscout24.

Formats proches : liens vers /vacancies/detail/<id> ou /fr/vacancies/detail/.
Le lieu est presque toujours un canton ou une ville suisse, et les montants
sont en CHF - ce qui bascule le bareme salarial du scoring cote suisse.
"""

from __future__ import annotations

import re
from typing import Iterable

from bs4 import BeautifulSoup

from .base import AnnonceBrute, lire_le_bloc, liens_d_annonces

_RE_LIEN_OFFRE = re.compile(
    r"(jobs\.ch|jobup\.ch|jobscout24\.ch)/[^\"'\s]*?(vacancies?/detail|job/|stelle|emploi)",
    re.IGNORECASE,
)
_RE_ID = re.compile(r"detail/([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}|\d{5,})", re.IGNORECASE)
_RE_SUISSE = re.compile(r"\b(suisse|schweiz|switzerland|svizzera)\b", re.IGNORECASE)
_RE_SALAIRE_CHF = re.compile(r"(CHF\s*\d[\d\s .,']{3,}[^\n]{0,40}|\d[\d\s .,']{3,}\s*CHF[^\n]{0,40})", re.IGNORECASE)
_RE_TAUX = re.compile(r"(\d{2,3}\s*[-–]\s*\d{2,3}\s*%|\d{2,3}\s*%)")


def _dire_la_suisse(lieu: str) -> str:
    """Le lieu, disant toujours la Suisse.

    Le nom d'une petite ville ne dit pas son pays au scoring : sans la Suisse, le
    bon bareme salarial et le bon CV ne s'appliquent pas.
    """
    if not lieu:
        return "Suisse"
    return lieu if _RE_SUISSE.search(lieu) else f"{lieu}, Suisse"


class ParseurJobsCh:
    cle = "jobs_ch"
    libelle = "jobs.ch / jobup.ch - alertes offres"

    def reconnait(self, expediteur: str, sujet: str) -> bool:
        e = (expediteur or "").lower()
        return any(d in e for d in ("jobs.ch", "jobup.ch", "jobscout24", "jobcloud"))

    def extraire(self, soup: BeautifulSoup, texte: str) -> Iterable[AnnonceBrute]:
        vues: set[str] = set()
        annonces: list[AnnonceBrute] = []

        for lien, href, titre in liens_d_annonces(soup, _RE_LIEN_OFFRE):
            m_id = _RE_ID.search(href)
            cle_dedup = m_id.group(1) if m_id else titre.lower()
            if cle_dedup in vues:
                continue
            vues.add(cle_dedup)

            employeur, lieu, bloc_texte = lire_le_bloc(lien, titre, ", ")

            m_sal = _RE_SALAIRE_CHF.search(bloc_texte)
            m_taux = _RE_TAUX.search(bloc_texte)

            annonces.append(
                AnnonceBrute(
                    titre=titre,
                    url=href,
                    employeur=employeur,
                    lieu=_dire_la_suisse(lieu),
                    extrait=bloc_texte[:600],
                    salaire_texte=m_sal.group(1) if m_sal else "",
                    contrat=f"Taux {m_taux.group(1)}" if m_taux else "",
                )
            )
        return annonces
