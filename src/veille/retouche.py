"""Retoucher la lettre d'un dossier dans la console, puis refaire son PDF et ses paquets.

C'est Edouard qui écrit : le module ne rédige rien. L'éditeur montre les paragraphes que le PDF
montre, sans les notes du gabarit, et ce qu'il enregistre devient la lettre.

- ENREGISTRER N'EST JAMAIS REFUSÉ pour ce que dit le texte, même vide (invariant 2 du projet) :
  « Dossier prêt » en avertit (`porte.alertes_du_texte`).
- LA LETTRE REMPLACÉE RESTE DANS L'HISTORIQUE (invariant 4) : les notes du gabarit, que la lettre
  retouchée n'a plus, y restent avec elle.
- UNE LETTRE CHANGÉE ENTRE-TEMPS NE SE REMPLACE PAS SANS LE DIRE : une génération a pu en écrire
  une autre pendant qu'il écrivait. L'écran garde son texte, le dit, et le laisse choisir.
- LE TEXTE S'ÉCRIT AVANT LE PDF : un rendu en échec garde la retouche, et le dossier le dit
  (`lettre.NOM_PDF_A_REFAIRE`).
"""

from __future__ import annotations

import logging
import re
from collections import Counter
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path
from typing import Any

from . import accord, db, dossier, etats, lettre, preparation, rendu

log = logging.getLogger(__name__)

ETIQUETTE = "redigee"


class LettreAbsente(LookupError):
    """L'offre n'a pas de dossier sur le disque, ou il n'a pas de lettre."""


class LettreChangee(RuntimeError):
    """La lettre du dossier n'est plus celle d'où part le texte à enregistrer."""


def _repertoire(offre: dict[str, Any]) -> Path:
    base = dossier.chemin_du_dossier(offre)
    if base is None or not (base / lettre.NOM_LETTRE).exists():
        raise LettreAbsente
    return base


def _empreinte(base: Path) -> str:
    return lettre.empreinte((base / lettre.NOM_LETTRE).read_text(encoding="utf-8"))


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
    return {"paragraphes": _montres(base), "empreinte": _empreinte(base),
            "retouchee": lettre.est_retouchee(base)}


# Les marqueurs que remplit chaque champ du destinataire.
MARQUEURS = {
    "contact_nom": "contact", "contact_civilite": "contact_civilite",
    "adresse_entreprise": "adresse_entreprise", "reference_annonce": "reference",
}


def poser_destinataire(offre_id: int, paragraphes: list[str],
                       anciens: list[Mapping[str, str]]) -> dict[str, Any]:
    """Les paragraphes de l'éditeur, avec le destinataire enregistré à la place des marqueurs et de
    ceux d'avant : celui de la lettre, et celui qu'une retouche pas enregistrée porte peut-être
    déjà. N'écrit rien : un nom peut se lire ailleurs dans la lettre, donc il relit, puis
    enregistre. `pose` dit si quelque chose a changé."""
    offre = db.lire_offre(offre_id)
    if offre is None:
        raise preparation.OffreInconnue
    _repertoire(offre)
    valeurs = {marqueur: (offre.get(champ) or "").strip() for champ, marqueur in MARQUEURS.items()}
    anciennes = {(marqueur, (ancien.get(champ) or "").strip())
                 for ancien in anciens for champ, marqueur in MARQUEURS.items()}
    poses = [_poser(p, valeurs, anciennes) for p in paragraphes]
    return {"paragraphes": poses, "pose": poses != paragraphes}


def _poser(texte: str, valeurs: dict[str, str], anciennes: set[tuple[str, str]]) -> str:
    # Du plus long au plus court : « Madame Durand » se remplace avant « Durand ».
    motifs = []
    for cle, valeur in sorted(anciennes, key=lambda c: (-len(c[1]), c)):
        # Une référence vidée n'a pas de marqueur à laisser à sa place.
        if valeur and valeur != valeurs[cle] and (valeurs[cle] or cle != "reference"):
            lignes = r"\s*\n\s*".join(re.escape(ligne.strip()) for ligne in valeur.splitlines())
            motifs.append((cle, rf"(?<!\w){lignes}(?!\w)"))
    for cle, valeur in valeurs.items():
        if valeur:
            noms = "|".join(re.escape(nom) for nom in (accord.LIBELLES[cle], cle))
            motifs.append((cle, rf"\[\[\s*(?:{noms})\s*(?:-[^\]]*)?\]\]"))
    if not motifs:
        return texte
    # Le tout en une passe : une valeur posée n'est jamais relue. « d' » redevient « de » devant ce
    # qui change, et l'accord se refait comme à la génération.
    unis = re.compile(r"(?:\b(?P<de>[dD])['’])?(?:"
                      + "|".join(f"(?P<m{i}>{motif})" for i, (_, motif) in enumerate(motifs)) + ")")

    def remplacer(m: re.Match) -> str:
        cle = next(cle for i, (cle, _) in enumerate(motifs) if m[f"m{i}"] is not None)
        avant = f"{m['de']}e " if m["de"] else ""
        marque = f"{avant}{{{{{cle}}}}}"
        return (accord.accorder(marque, valeurs)
                .replace(f"{{{{{cle}}}}}", valeurs[cle] or accord.a_completer(cle)))

    # « de » écrit en entier devant un marqueur : à élider si la valeur le demande.
    elidable = re.compile(r"(?<![\w'’-])([dD])e[ \t]+(?=" + "|".join(m for _, m in motifs) + ")")
    return unis.sub(remplacer, elidable.sub(r"\1'", texte))


# Ce que l'écran dit de chaque étiquette de l'historique ; une autre se montre sans précision.
LIBELLES = {
    preparation.ETIQUETTE_ASSEMBLEE: "générée",
    preparation.ETIQUETTE_REGENERATION: "avant une régénération",
    ETIQUETTE: "retouchée",
    "affinee": "affinée",
    "brouillon-claude": "écrite par Claude",
    "avant-redaction": "avant la rédaction par Claude",
    "avant-retour-arriere": "avant un retour",
    "assemblee-restauree": "générée, puis reprise",
}


def versions(offre_id: int) -> list[dict[str, Any]]:
    """Les versions d'avant de la lettre, la plus récente d'abord. N'écrit rien.

    Un texte ne paraît qu'une fois, à sa date la plus récente, et jamais s'il est celui de la
    lettre en place : l'historique le range à chaque transition, sous plusieurs étiquettes. La
    reprendre passe par l'éditeur, puis « Enregistrer » : elle devient une version de plus."""
    offre = db.lire_offre(offre_id)
    if offre is None:
        raise preparation.OffreInconnue
    base = _repertoire(offre)
    vus = [_montres(base)]
    anciennes = []
    rangees = [(v, lettre.texte_de_version(base, v.numero)) for v in lettre.versions(base)]
    # Régénérer range la lettre une seconde fois, sous une autre étiquette : c'est le texte qui dit
    # s'il est retouché, donc à montrer entier (`_montres`).
    retouches = {texte for v, texte in rangees if v.etiquette == ETIQUETTE}
    for v, texte in reversed(rangees):
        paragraphes = rendu.blocs_rendus(texte, notes_comprises=texte in retouches)
        if not paragraphes or paragraphes in vus:
            continue
        vus.append(paragraphes)
        anciennes.append({"numero": v.numero, "date": v.lisible,
                          "libelle": LIBELLES.get(v.etiquette, ""), "paragraphes": paragraphes})
    # L'historique date à la minute : deux versions du même titre se distinguent par leur numéro.
    titres = Counter((v["date"], v["libelle"]) for v in anciennes)
    for v in anciennes:
        if titres[v["date"], v["libelle"]] > 1:
            v["date"] += f" (n° {v['numero']})"
    return anciennes


def enregistrer(offre_id: int, texte: str, depart: str | None = None) -> preparation.Etape:
    """`texte` devient la lettre ; rend l'étape « Dossier prêt », relue sur le dossier.

    Une ligne vide sépare deux paragraphes. Un texte inchangé ne crée pas de version, mais refait
    le PDF : c'est le geste qui rattrape un rendu en échec. `depart` est l'empreinte rendue par
    `ouvrir` : si la lettre a changé depuis, rien ne s'écrit (`LettreChangee`)."""
    offre = db.lire_offre(offre_id)
    if offre is None:
        raise preparation.OffreInconnue
    if etats.etat_de(offre) not in preparation.ETATS_PREPARABLES:
        raise preparation.EtatIncompatible
    base = _repertoire(offre)
    net = texte.replace("\r\n", "\n").replace("\r", "\n")
    paragraphes = [p.strip() for p in re.split(r"\n\s*\n", net) if p.strip()]
    if paragraphes != _montres(base):
        if depart is not None and depart != _empreinte(base):
            raise LettreChangee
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
