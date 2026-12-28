"""« Préparer ma candidature » : de « Je postule » au dossier prêt (ADR-0003, § 5).

`preparer` enchaîne ce qui se fait seul et ne s'arrête que sur ce qui manque : le texte de
l'annonce (étape `texte`), une information trop mince (`mince`), ou une génération en échec
(`echec`). Sinon, le dossier est prêt (`pret`). Un dossier déjà sur le disque est rendu, pas
refait : seul `regenerer` le refait. Le module n'appelle que l'existant, sans le changer : la
lecture et l'enregistrement du texte (`enrichissement`), la complétude, la génération et la
note du destinataire qu'elle laisse (`dossier`), l'historique de la lettre (`lettre`), les noms
d'envoi (`rendu`), les états et la base.

L'ORDRE COMPTE.
- Le statut s'écrit avant le texte. `db.enregistrer_texte_complet` peut écarter une offre
  dont le statut est automatique (`nouveau`), jamais une offre `interessante` : écrit après,
  un texte qui révèle un critère éliminatoire écarterait l'offre dont Edouard vient de dire
  « Je postule ». L'alerte se dit à la place, en tête des avertissements de l'étape.
- Un texte fourni s'enregistre avant toute génération : une génération en échec ne le perd
  pas (invariant 2 du projet).
- La lettre courante entre dans l'historique avant la génération, qui la réécrit sans
  l'historiser : une régénération n'efface rien, pas même en échec (invariant 4 du projet).
"""

from __future__ import annotations

import logging
import re
import shutil
import zipfile
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from . import completude, db, dossier, enrichissement, etats, lettre, porte, rendu

log = logging.getLogger(__name__)

ETAPES: tuple[str, ...] = ("texte", "mince", "pret", "echec")
# L'étiquette, dans l'historique de la lettre, de celle qu'une régénération remplace.
ETIQUETTE_REGENERATION = "avant-regeneration"
# Celle de la lettre que chaque génération écrit : « Revenir à la version assemblée » la rend.
ETIQUETTE_ASSEMBLEE = "assemblee"
# Les statuts que « Je postule » fait passer en `interessante`. `differee` aussi : la fiche
# d'une offre mise de côté propose « Je postule » depuis le lot 1.
STATUTS_A_PRENDRE: tuple[str, ...] = ("nouveau", "a_traiter", "differee")
# Une offre envoyée, en entretien ou close n'a plus de candidature à préparer.
ETATS_PREPARABLES: tuple[str, ...] = ("a_voir", "mise_de_cote", "je_postule")
# Un extrait, l'annonce « reçue en extrait » (ADR-0003, Contexte) : une description plus courte,
# ou marquée `donnees_partielles`, telle que la source l'a donnée.
LONGUEUR_EXTRAIT = 400
MANQUES_MONTRES = 3
# À qui la lettre est adressée, sous les clés de l'offre (la route `api_maj` les enregistre).
CHAMPS_DESTINATAIRE = dossier.CHAMPS_DESTINATAIRE
# La base porte un autre destinataire que la lettre : la vue détaillée l'a enregistré sans
# régénérer, ou une régénération a échoué. Le geste nommé est celui de « Dossier prêt ».
ECART_DESTINATAIRE = (
    "Un autre destinataire est enregistré, que la lettre n'a pas encore. Pour l'y mettre, touche "
    "« Modifier le destinataire », puis « Enregistrer et régénérer »."
)

# La dernière génération n'est pas allée au bout : la lettre peut être neuve, et le zip l'ancien.
DOSSIER_INACHEVE = (
    "Dossier inachevé : la dernière génération n'est pas allée au bout, et la lettre et le zip "
    "peuvent ne pas se correspondre. Touche « Régénérer le dossier » avant d'envoyer."
)
# La lettre a été retouchée, et son PDF n'a pas pu être refait : celui du zip est d'avant.
PDF_A_REFAIRE = (
    "Le PDF et le zip n'ont pas encore ta dernière lettre : le PDF n'a pas pu être refait. Ton texte "
    "est gardé. Touche « Modifier la lettre », puis « Enregistrer », avant d'envoyer."
)
AUCUNE_LETTRE = "Aucune lettre dans le paquet d'envoi : à vérifier avant envoi."
# Un CV que `rendu.nom_pour_envoi` ne nomme pas « -CV » : « Camille-Exemple-CV.pdf ».
_CV = re.compile(r"(^|[-_. ])(cv[-_. ]|curriculum)", re.IGNORECASE)


class OffreInconnue(LookupError):
    """Aucune offre ne porte cet identifiant."""


class EtatIncompatible(ValueError):
    """L'offre est envoyée, en entretien ou close : il n'y a plus de candidature à préparer."""


@dataclass
class Etape:
    """Ce que rend la préparation : l'étape suivante, et de quoi l'afficher.

    `url` porte toujours le lien de l'annonce. `mince` porte la complétude et ses manques les
    plus lourds ; `pret`, le dossier, et au seul passage qui génère, la complétude, `genere`,
    `kit_provisoire` et les avertissements de la génération, sans la phrase du kit provisoire,
    que dit `kit_provisoire`, ni celles que le dossier redit. `avertissements` commence par
    l'alerte éliminatoire du texte enregistré par ce passage, s'il en porte une, et une étape
    `pret` le finit par ceux du dossier."""

    etape: str
    message: str = ""
    url: str = ""
    manques: list[dict[str, Any]] = field(default_factory=list)
    completude: dict[str, Any] | None = None
    dossier: dict[str, Any] | None = None
    genere: bool = False
    avertissements: list[str] = field(default_factory=list)
    kit_provisoire: bool = False

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def preparer(
    offre_id: int,
    texte: str | None = None,
    forcer: bool = False,
    regenerer: bool = False,
) -> Etape:
    """L'étape suivante de la candidature à cette offre.

    `texte`, le texte de l'annonce collé par Edouard, s'enregistre d'abord ; vide ou blanc, il
    vaut None. `forcer` génère malgré un extrait ou une complétude mince (« Générer avec
    l'extrait », « Générer quand même »). Un dossier déjà sur le disque est rendu tel quel :
    un double appel ne régénère jamais. `regenerer` le refait sans rien redemander, puisqu'il a
    déjà été accepté une fois, et sans rien perdre : la lettre remplacée entre dans
    l'historique, qui suit le dossier d'un autre jour. Lève `OffreInconnue`, ou
    `EtatIncompatible` sans rien écrire."""
    offre = db.lire_offre(offre_id)
    if offre is None:
        raise OffreInconnue
    if etats.etat_de(offre) not in ETATS_PREPARABLES:
        raise EtatIncompatible
    if offre["statut"] in STATUTS_A_PRENDRE:
        db.changer_statut(offre_id, "interessante")
    # Le lien montré à Edouard, comme la fiche ; vide, l'écran ne le montre pas.
    lien = offre["url"] or offre["url_canonique"] or ""
    alertes: list[str] = []
    if (texte or "").strip():
        refus = _enregistrer(offre_id, texte, "collé à la main", alertes)
        if refus is not None:
            return Etape("texte", message=refus, url=lien)
    offre = db.lire_offre(offre_id)
    ancien = dossier.chemin_du_dossier(offre)
    # `is_dir`, comme `dossier_pret` : un fichier à cette place n'est pas un dossier à rendre.
    if not regenerer and ancien is not None and ancien.is_dir():
        pret = dossier_pret(offre)
        return Etape(
            "pret", url=lien, dossier=pret, avertissements=[*alertes, *pret["avertissements"]],
        )
    # Ni lecture ni complétude ne retiennent « Générer avec l'extrait », « Générer quand même »,
    # ni une régénération : le dossier a déjà été accepté une fois.
    passer = forcer or regenerer
    if not passer and est_un_extrait(offre):
        # Un extrait n'a aucun texte enregistré : un refus de la lecture ne suit aucune alerte.
        refus = _lire_l_annonce(offre_id, offre, alertes)
        if refus is not None:
            return Etape("texte", message=refus, url=lien)
        offre = db.lire_offre(offre_id)
    bilan = completude.evaluer(offre)
    if not passer and not bilan.suffisant_pour_dossier:
        return Etape(
            "mince", url=lien, manques=[m.as_dict() for m in bilan.manques[:MANQUES_MONTRES]],
            completude=bilan.as_dict(), avertissements=alertes,
        )
    if ancien is not None:
        # `generer` réécrit la lettre sans l'historiser : elle y entre d'abord, affinée peut-être,
        # et y reste si la génération échoue. Sans lettre, `historiser` n'écrit rien. Hors
        # régénération, on n'arrive ici que sans dossier sur le disque : rien à historiser.
        lettre.historiser(ancien, ETIQUETTE_REGENERATION)
        # Un autre jour, `generer` travaille dans un autre dossier : en échec, l'offre garde
        # l'ancien, qui doit dire lui aussi que la génération demandée n'a pas abouti.
        dossier.marquer_inacheve(ancien)
    try:
        resultat = dossier.generer(offre)
    except Exception as erreur:
        log.exception("offre %s : la génération du dossier a échoué", offre_id)  # pragma: no mutate
        return Etape(
            "echec", message=str(erreur) or type(erreur).__name__, url=lien, avertissements=alertes,
        )
    _emporter_l_historique(ancien, resultat.chemin)
    if resultat.gabarit_lettre:
        # « Revenir à la version assemblée » rend la dernière version `assemblee` : celle-ci, pas
        # la lettre d'avant la régénération. Sans gabarit, aucune lettre n'a été écrite, et celle
        # du disque, s'il y en a une, est d'une génération d'avant.
        lettre.historiser(resultat.chemin, ETIQUETTE_ASSEMBLEE)
    db.maj_champs(offre_id, dossier_chemin=str(resultat.chemin))
    if ancien is not None:
        # Une fois l'offre passée au nouveau dossier, pas avant : une panne d'ici là se dit encore.
        dossier.marquer_acheve(ancien)
    db.journaliser(
        offre_id, "dossier_regenere" if regenerer else "dossier_genere", resultat.gabarit_lettre,
    )
    pret = dossier_pret(db.lire_offre(offre_id))
    # Le bloc de « Dossier prêt » dit le kit provisoire : la phrase de `generer` ne se redit pas.
    generes = [
        a for a in resultat.avertissements
        if not (resultat.kit_provisoire and a == dossier.AVERTISSEMENT_KIT_PROVISOIRE)
        and a not in pret["avertissements"]
    ]
    return Etape(
        "pret", url=lien, completude=bilan.as_dict(), dossier=pret, genere=True,
        avertissements=[*alertes, *generes, *pret["avertissements"]],
        kit_provisoire=resultat.kit_provisoire,
    )


def _emporter_l_historique(ancien: Path | None, nouveau: Path) -> None:
    """Un autre jour, `generer` crée un autre dossier (son nom porte la date) : l'historique de
    la lettre y est copié, s'il existe et si le nouveau dossier n'en a pas. Jamais fusionné :
    les numéros des deux historiques se heurteraient. L'ancien dossier reste sur le disque."""
    if ancien is None or nouveau == ancien:
        return
    source, cible = ancien / lettre.NOM_HISTORIQUE, nouveau / lettre.NOM_HISTORIQUE
    if source.is_dir() and not cible.exists():
        shutil.copytree(source, cible)


def est_un_extrait(offre: Mapping[str, Any]) -> bool:
    """Une description plus courte que `LONGUEUR_EXTRAIT`, ou marquée partielle, que la source a
    donnée : un texte complet déjà enregistré (`enrichi_le`, que `appliquer_texte` pose et que
    `db.annuler_texte_complet` retire) n'en est plus un, quelle que soit sa longueur. Court, la
    complétude le dira (« Description complete de l'annonce ») ; la préparation ne le redemande
    pas."""
    recue_en_extrait = offre["donnees_partielles"] or len(offre["description"] or "") < LONGUEUR_EXTRAIT
    return recue_en_extrait and not offre["enrichi_le"]


def _enregistrer(offre_id: int, texte: str, origine: str, alertes: list[str]) -> str | None:
    """Enregistre le texte de l'annonce et garde son alerte ; rend le refus du `Rapport`, ou None."""
    rapport = enrichissement.appliquer_texte(offre_id, texte, origine)
    if not rapport.ok:
        return rapport.message
    if rapport.alerte_eliminatoire:
        alertes.append(rapport.alerte_eliminatoire)
    return None


def _lire_l_annonce(offre_id: int, offre: Mapping[str, Any], alertes: list[str]) -> str | None:
    """Lit le texte de l'annonce quand la source et la cadence le permettent ; rend le premier
    refus, ou None. La lecture prend l'adresse canonique, sinon l'adresse, comme `api_enrichir`."""
    adresse = offre["url_canonique"] or offre["url"] or ""
    politique = enrichissement.politique(adresse)
    if not politique.autorise:
        return politique.raison
    possible, message = enrichissement.verifier_cadence()
    if not possible:
        return message
    texte, message = enrichissement.recuperer(adresse)
    if not texte:
        return message
    return _enregistrer(offre_id, texte, f"récupéré sur {politique.domaine}", alertes)


def dossier_pret(offre: Mapping[str, Any]) -> dict[str, Any] | None:
    """Ce que montre l'écran « Dossier prêt » ; None sans dossier sur le disque.

    Une pièce est un fichier du dossier dont le nom d'envoi figure dans le paquet d'envoi : un
    formulaire en ligne reçoit les mêmes noms que le zip. Un paquet absent ou illisible (un
    dossier ancien, un paquet tronqué) ne donne aucune pièce, et `archive` le dit. Deux pièces
    au même nom d'envoi n'arriveraient pas toutes les deux : un avertissement les nomme.

    Les avertissements se lisent sur le dossier, à chaque ouverture : une génération qui n'est
    pas allée au bout, d'abord, un PDF en retard sur la lettre, puis ce qui manque au paquet
    (`_manques_du_paquet`) et ce que dit le texte (`porte.alertes_du_texte`).

    `lettre` dit s'il y a une lettre à modifier ; `retouchee`, si Edouard l'a reprise dans la
    console (`retouche`) : régénérer remplacerait alors son travail.

    `destinataire` est celui de la base, que « Modifier le destinataire » préremplit ;
    `destinataire_lettre`, celui que porte la lettre, d'après la note que chaque génération
    complète laisse dans le dossier, ou None sans note (un dossier d'avant le lot 2, une
    génération en échec). Quand les deux diffèrent, un dernier avertissement le dit.
    `destinataire_en_rouge` dit si le PDF montre un marqueur de destinataire, et `lettre`, si le
    dossier a une lettre à lire.

    `incomplet` : le paquet n'a pas de CV, pas de lettre, ou une lettre qui n'est que le
    squelette ; l'écran s'intitule alors « Dossier incomplet », et l'envoi reste possible.
    `langue_a_choisir` : aucune lettre dans le paquet, parce que l'annonce ne dit pas sa langue,
    ou en dit une que le code ne sert pas. `langue_choisie` : celle qu'Edouard a choisie, que
    « Régénérer le dossier » propose de changer."""
    repertoire = dossier.chemin_du_dossier(offre)
    if repertoire is None or not repertoire.is_dir():
        return None
    try:
        # Refermé en sortant : ouvert, Windows refuserait à `generer` de supprimer le paquet.
        with zipfile.ZipFile(repertoire / f"{rendu.prefixe()}-candidature.zip") as paquet:
            noms = set(paquet.namelist())
    except (FileNotFoundError, zipfile.BadZipFile):
        noms, archive = set(), False
    else:
        archive = True
    # Les fichiers dans l'ordre de leur nom (des chaînes : l'ordre ne dépend pas du système),
    # puis triés par nom d'envoi : deux pièces au même nom d'envoi gardent l'ordre de leur nom.
    noms_sur_le_disque = sorted(f.name for f in repertoire.iterdir())
    envoi = {fichier: rendu.nom_pour_envoi(fichier) for fichier in noms_sur_le_disque}
    pieces = sorted(
        ({"nom": nom, "fichier": fichier} for fichier, nom in envoi.items() if nom in noms),
        key=lambda piece: piece["nom"],
    )
    par_nom: dict[str, list[str]] = {}
    for piece in pieces:
        par_nom.setdefault(piece["nom"], []).append(piece["fichier"])
    avertissements = []
    if (repertoire / lettre.NOM_GENERATION).exists():
        avertissements.append(DOSSIER_INACHEVE)
    if (repertoire / lettre.NOM_PDF_A_REFAIRE).exists():
        avertissements.append(PDF_A_REFAIRE)
    essentiels, a_completer = _manques_du_paquet(repertoire, pieces)
    langue = dossier.detecter_langue(offre)
    langue_a_choisir = (
        archive and langue not in dossier.LANGUES_SERVIES
        and not any(piece["nom"] == _nom_de_la_lettre() for piece in pieces)
    )
    if langue_a_choisir:
        # Une seule cause : le CV et la lettre qui manquent ne se redisent pas à côté.
        essentiels = [dossier.avertissement_langue(langue)]
    if archive:
        avertissements += [*essentiels, *a_completer]
    avertissements += [
        f"{', '.join(memes)} partent sous le même nom, {nom} : le recruteur n'en recevra "
        f"qu'une. Renomme les autres dans le kit."
        for nom, memes in par_nom.items()
        if len(memes) > 1
    ]
    avertissements += porte.alertes_du_texte(repertoire)
    enregistre = {cle: offre.get(cle) or "" for cle in CHAMPS_DESTINATAIRE}
    note = dossier.lire_note_destinataire(repertoire)
    if note is not None and note != enregistre:
        avertissements.append(ECART_DESTINATAIRE)
    return {
        "nom": repertoire.name,
        "pieces": pieces,
        "archive": archive,
        "destinataire": enregistre,
        "destinataire_lettre": note,
        "destinataire_en_rouge": dossier.destinataire_en_rouge(repertoire),
        "lettre": dossier.lire_lettre(repertoire) is not None,
        "retouchee": lettre.est_retouchee(repertoire),
        "incomplet": bool(essentiels),
        "langue_a_choisir": langue_a_choisir,
        "langue_choisie": offre.get("langue_choisie") or "",
        "avertissements": avertissements,
    }


def dire_les_incomplets(offres: Iterable[dict[str, Any]]) -> None:
    """Pose `dossier_incomplet` sur chaque offre « Je postule » qui a un dossier : les listes et la
    fiche disent alors la même chose que l'écran du dossier. Un dossier qui a quitté le disque
    n'est pas dit prêt. Un dossier qui ne se lit pas (une génération l'écrit peut-être en ce
    moment, ou un fichier est abîmé) non plus, et n'empêche pas la file de s'afficher."""
    for offre in offres:
        if offre["statut"] != "interessante" or not offre["dossier_chemin"]:
            continue
        try:
            lu = dossier_pret(offre)
        except Exception:
            log.exception("offre %s : dossier illisible", offre["id"])  # pragma: no mutate
            lu = None
        offre["dossier_incomplet"] = lu is None or lu["incomplet"]


def _nom_de_la_lettre() -> str:
    return f"{rendu.prefixe()}-Lettre-de-motivation.pdf"


def _manques_du_paquet(
    repertoire: Path, pieces: list[dict[str, str]],
) -> tuple[list[str], list[str]]:
    """Ce qui manque au paquet d'envoi : l'essentiel (tout, sinon le CV, la lettre, ou une lettre
    qui n'est encore que le squelette), puis ce que la lettre laisse à compléter. Les phrases de
    `dossier` sont celles de la génération."""
    if not pieces:
        return [dossier.AVERTISSEMENT_PAQUET_VIDE], []
    manques = []
    nom_cv = f"{rendu.prefixe()}-CV"
    if not any(
        piece["fichier"].lower().endswith(".pdf")
        and (piece["nom"].startswith(nom_cv) or _CV.search(piece["fichier"]))
        for piece in pieces
    ):
        manques.append(dossier.AVERTISSEMENT_AUCUN_CV)
    if not any(piece["nom"] == _nom_de_la_lettre() for piece in pieces):
        return [*manques, AUCUNE_LETTRE], []
    squelette = dossier.avertissement_squelette(repertoire)
    if squelette:
        manques.append(squelette)
    restants = dossier.marqueurs_restants(repertoire)
    return manques, [dossier.avertissement_marqueurs(restants)] if restants else []
