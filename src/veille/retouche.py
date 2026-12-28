"""Retoucher la lettre d'un dossier dans la console, puis refaire son PDF et ses paquets.

C'est Edouard qui écrit : le module ne rédige rien. L'éditeur montre les paragraphes que le PDF
montre, sans les notes du gabarit, et ce qu'il enregistre devient la lettre.

- ENREGISTRER N'EST JAMAIS REFUSÉ pour ce que dit le texte, même vide (invariant 2 du projet) :
  « Dossier prêt » en avertit (`porte.alertes_du_texte`).
- LA LETTRE REMPLACÉE RESTE DANS L'HISTORIQUE (invariant 4) : les notes du gabarit, que la lettre
  retouchée n'a plus, y restent avec elle.
- LE TEXTE S'ÉCRIT AVANT LE PDF : un rendu en échec garde la retouche, et le dossier le dit
  (`lettre.NOM_PDF_A_REFAIRE`).
"""

from __future__ import annotations

import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from . import db, dossier, etats, lettre, preparation, rendu

log = logging.getLogger(__name__)

ETIQUETTE = "redigee"


class LettreAbsente(LookupError):
    """L'offre n'a pas de dossier sur le disque, ou il n'a pas de lettre."""


def _repertoire(offre: dict[str, Any]) -> Path:
    base = dossier.chemin_du_dossier(offre)
    if base is None or not (base / lettre.NOM_LETTRE).exists():
        raise LettreAbsente
    return base


def _montres(base: Path) -> list[str]:
    """Les paragraphes à modifier. Une lettre retouchée n'a plus de note de gabarit : on la montre
    entière, sans quoi une formule prise pour une note cacherait la suite, puis la perdrait."""
    texte = (base / lettre.NOM_LETTRE).read_text(encoding="utf-8")
    return rendu.blocs_rendus(texte, notes_comprises=lettre.est_retouchee(base))


def ouvrir(offre_id: int) -> dict[str, Any]:
    """Ce que l'éditeur montre. N'écrit rien."""
    offre = db.lire_offre(offre_id)
    if offre is None:
        raise preparation.OffreInconnue
    base = _repertoire(offre)
    return {"paragraphes": _montres(base), "retouchee": lettre.est_retouchee(base)}


def enregistrer(offre_id: int, texte: str) -> preparation.Etape:
    """`texte` devient la lettre ; rend l'étape « Dossier prêt », relue sur le dossier.

    Une ligne vide sépare deux paragraphes. Un texte inchangé ne crée pas de version, mais refait
    le PDF : c'est le geste qui rattrape un rendu en échec."""
    offre = db.lire_offre(offre_id)
    if offre is None:
        raise preparation.OffreInconnue
    if etats.etat_de(offre) not in preparation.ETATS_PREPARABLES:
        raise preparation.EtatIncompatible
    base = _repertoire(offre)
    net = texte.replace("\r\n", "\n").replace("\r", "\n")
    paragraphes = [p.strip() for p in re.split(r"\n\s*\n", net) if p.strip()]
    if paragraphes != _montres(base):
        _remplacer(base, "\n\n".join(paragraphes))
        db.journaliser(offre_id, "lettre_retouchee", "")
    rendu_pdf = dossier.regenerer_pdf(base)
    if not rendu_pdf["ok"]:
        log.warning("offre %s : lettre retouchée, PDF non refait : %s", offre_id, rendu_pdf["message"])
    pret = preparation.dossier_pret(offre)
    return preparation.Etape(
        "pret", url=offre["url"] or offre["url_canonique"] or "", dossier=pret,
        avertissements=list(pret["avertissements"]),
    )


def _remplacer(base: Path, texte: str) -> None:
    try:
        courante = lettre.lire(base)
    except (ValueError, TypeError, AttributeError):
        # Une méta illisible ne coûte que la provenance, jamais l'enregistrement.
        courante = lettre.lire(base, ignorer_meta=True)
    lettre.historiser_si_inconnue(base, courante.etat)
    avant = courante.texte
    anciens = [{**p.as_dict(), "position": i} for i, p in enumerate(courante.paragraphes)]
    paragraphes, borne = lettre.reassocier(lettre.decouper(texte), anciens, courante.dernier_id)
    # Posé avant la lettre : d'ici au PDF refait, celui du disque est d'avant.
    (base / lettre.NOM_PDF_A_REFAIRE).touch()
    lettre.ecrire(lettre.Lettre(
        repertoire=base, etat="redigee", paragraphes=paragraphes, filiation=courante.filiation,
        redigee_le=courante.redigee_le or datetime.now().astimezone().isoformat(timespec="seconds"),
        dernier_id=borne,
    ))
    if not _note_encore_vraie(dossier.lire_note_destinataire(base), avant, texte):
        (base / lettre.NOM_DESTINATAIRE).unlink(missing_ok=True)
    lettre.historiser(base, ETIQUETTE)


def _note_encore_vraie(note: dict[str, str] | None, avant: str, apres: str) -> bool:
    """La note du destinataire décrit-elle encore la lettre ? Non dès qu'une ligne du destinataire
    en est partie, ou qu'un marqueur a été complété : il a pu écrire le nom lui-même."""
    if note is None or rendu.compter_marqueurs(avant) != rendu.compter_marqueurs(apres):
        return False
    lignes = [ligne.strip() for valeur in note.values() for ligne in valeur.splitlines()]
    return all(ligne in apres for ligne in lignes if ligne and ligne in avant)
