"""Parseur des alertes mail France Travail ("Vous avez reçu N nouvelles offres").

Structure observee : le lien vers /offres/recherche/detail/<numero> porte A LUI
SEUL l'intitule, l'employeur et le lieu, chacun dans son element. Le parseur
generique prend le texte entier du lien pour intitule : l'employeur et le lieu
y disparaissaient, et le score ne voyait plus ou est le poste.
"""

from __future__ import annotations

import re
from typing import Iterable

from bs4 import BeautifulSoup

from .base import AnnonceBrute, conteneur_parent, est_bruit, liens_d_annonces, nettoyer, texte_du_bloc

_RE_LIEN_OFFRE = re.compile(r"francetravail\.fr/offres/recherche/detail/(\w+)", re.IGNORECASE)

# « 69 - Lyon 6e Arrondissement », « 2A - Ajaccio », « 974 - Saint-Denis »
_RE_DEPARTEMENT = re.compile(r"^(\d{2,3}|2[AB])\s*-\s*\S")
_RE_CONTRAT = re.compile(r"\b(CDI|CDD|Intérim|Profession libérale|Franchise)\b")


class ParseurFranceTravail:
    cle = "france_travail"
    libelle = "France Travail - alertes offres"

    def reconnait(self, expediteur: str, sujet: str) -> bool:
        return "francetravail.fr" in (expediteur or "").lower()

    def extraire(self, soup: BeautifulSoup, texte: str) -> Iterable[AnnonceBrute]:
        vues: set[str] = set()
        annonces: list[AnnonceBrute] = []

        for lien, href, _ in liens_d_annonces(soup, _RE_LIEN_OFFRE):
            numero = _RE_LIEN_OFFRE.search(href).group(1)
            morceaux = [m for m in (nettoyer(s) for s in lien.stripped_strings) if m]
            if numero in vues or not morceaux or est_bruit(morceaux[0]):
                continue
            vues.add(numero)

            titre, *suite = morceaux
            employeur, lieu = "", ""
            if suite and _RE_DEPARTEMENT.match(suite[-1]):
                # Le numero de departement prouve le pays, que le nom d'une
                # petite ville ne dit pas au scoring.
                employeur, lieu = " ".join(suite[:-1]), f"{suite[-1]}, France"
            elif len(suite) > 1:
                employeur, lieu = " ".join(suite[:-1]), suite[-1]
            elif suite:
                employeur = suite[0]

            bloc = texte_du_bloc(conteneur_parent(lien, niveaux=4))
            contrat = next((m.group(1) for m in map(_RE_CONTRAT.fullmatch, bloc) if m), "")
            annonces.append(
                AnnonceBrute(
                    titre=titre,
                    url=href,
                    employeur=employeur,
                    lieu=lieu,
                    extrait=" ".join(bloc)[:600],
                    contrat=contrat,
                )
            )
        return annonces
