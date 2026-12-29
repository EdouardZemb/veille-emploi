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
    enregistre. `remplacements` dit chaque passage changé, avec les mots qui l'entourent."""
    offre = db.lire_offre(offre_id)
    if offre is None:
        raise preparation.OffreInconnue
    _repertoire(offre)
    valeurs = {marqueur: (offre.get(champ) or "").strip() for champ, marqueur in MARQUEURS.items()}
    anciennes = {(marqueur, (ancien.get(champ) or "").strip())
                 for ancien in anciens for champ, marqueur in MARQUEURS.items()}
    remplacements: list[dict[str, str]] = []
    poses = [_poser(p, valeurs, anciennes, remplacements) for p in paragraphes]
    return {"paragraphes": poses, "remplacements": remplacements}


# « Madame, Monsieur » s'adresse à qui l'on ne connaît pas : aucun des deux n'y est le destinataire.
_CIVILITES = ("Madame", "Monsieur", "Madam", "Sir")
_LIAISONS = (",", " et", " ou", " or", " and")
_HORS_COUPLE = ("".join(rf"(?<!\b{c}{lien}\s)" for c in _CIVILITES for lien in _LIAISONS),
                rf"(?!(?:{'|'.join(_LIAISONS)})\s+(?:{'|'.join(_CIVILITES)})\b)")
# Un nom d'un seul mot peut être un mot de la lettre : « la Rose des Vents », « Rose Martin ».
_PAS_UN_ARTICLE = "".join(rf"(?<!\b(?i:{a})\s)" for a in (
    "la", "le", "les", "un", "une", "du", "des", "au", "aux", "the"))
_PAS_LA_SUITE_D_UN_NOM = r"(?![ \t]+(?:(?:de|du|des)\b|d['’]|[^\W\d_a-zà-öø-ÿ]))"


def _motif_ancien(cle: str, valeur: str, noms: list[str]) -> str:
    """Où l'ancienne valeur est bien le destinataire. Plus elle est courte, plus elle peut être un
    mot de la lettre : elle demande alors une place qui ne laisse pas de doute."""
    lignes = r"\s*\n\s*".join(re.escape(ligne.strip()) for ligne in valeur.splitlines())
    entier = rf"(?<![\w-]){lignes}(?![\w-])"
    seul_mot = len(valeur.split()) == 1
    if cle == "contact_civilite" and seul_mot:
        suite = "|".join([r"[ \t]*(?:,|$)", *(rf"[ \t]+{re.escape(nom)}(?![\w-])" for nom in noms),
                          rf"[ \t]+{_marqueur('contact')}"])
        return rf"{_HORS_COUPLE[0]}{entier}{_HORS_COUPLE[1]}(?={suite})"
    if cle == "contact" and seul_mot:
        return rf"{_PAS_UN_ARTICLE}{entier}{_PAS_LA_SUITE_D_UN_NOM}"
    if cle == "adresse_entreprise" and "\n" not in valeur:
        # Une adresse d'une ligne peut n'être qu'une ville, que la lettre nomme ailleurs.
        return rf"^{entier}(?=[ \t]*,?[ \t]*$)"
    return entier


def _marqueur(cle: str) -> str:
    noms = "|".join(re.escape(nom) for nom in (accord.LIBELLES[cle], cle))
    return rf"\[\[\s*(?:{noms})\s*(?:-[^\]]*)?\]\]"


def _poser(texte: str, valeurs: dict[str, str], anciennes: set[tuple[str, str]],
           remplacements: list[dict[str, str]]) -> str:
    noms = sorted({v for c, v in (*anciennes, *valeurs.items()) if c == "contact" and v})
    # Du plus long au plus court : « Madame Durand » se remplace avant « Durand ».
    motifs = []
    for cle, valeur in sorted(anciennes, key=lambda c: (-len(c[1]), c)):
        # Une référence vidée n'a pas de marqueur à laisser à sa place.
        if valeur and valeur != valeurs[cle] and (valeurs[cle] or cle != "reference"):
            motifs.append((cle, _motif_ancien(cle, valeur, noms)))
    motifs += [(cle, _marqueur(cle)) for cle, valeur in valeurs.items() if valeur]
    if not motifs:
        return texte
    # Le tout en une passe : une valeur posée n'est jamais relue. « d' » redevient « de » devant ce
    # qui change, et l'accord se refait comme à la génération.
    unis = re.compile(r"(?:(?<![\w'’-])(?P<de>[dD])(?:['’]|e[ \t]+))?(?:"
                      + "|".join(f"(?P<m{i}>{motif})" for i, (_, motif) in enumerate(motifs)) + ")",
                      re.MULTILINE)

    def remplacer(m: re.Match) -> str:
        cle = next(cle for i, (cle, _) in enumerate(motifs) if m[f"m{i}"] is not None)
        avant = f"{m['de']}e " if m["de"] else ""
        marque = f"{avant}{{{{{cle}}}}}"
        pose = (accord.accorder(marque, valeurs)
                .replace(f"{{{{{cle}}}}}", valeurs[cle] or accord.a_completer(cle)))
        # `\Z`, pas `$`, qui s'arrête avant un retour à la ligne final et collerait les deux lignes.
        debut = re.search(r"(?:\S+\s+){0,3}\S*\Z", texte[:m.start()])[0]
        fin = re.match(r"\S*(?:\s+\S+){0,3}", texte[m.end():])[0]
        remplacements.append({"avant": f"{debut}{m[0]}{fin}", "apres": f"{debut}{pose}{fin}"})
        return pose

    return unis.sub(remplacer, texte)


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
