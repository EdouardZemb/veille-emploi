"""Les cinq états d'une offre et la file « À faire » (ADR-0003, § 1).

Module pur : aucune lecture de base, d'horloge ni de configuration. Tout arrive
en paramètre. Les onze statuts de `models.STATUTS` restent ceux de la base ;
l'état n'en est qu'une lecture, jamais écrite.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Iterable, Mapping

from .models import CONSTATS_RETIREE, cle_poste, meme_lieu
from .suivi import jour_de

ETATS: tuple[str, ...] = ("a_voir", "je_postule", "envoyee", "entretien", "close")
MISE_DE_COTE = "mise_de_cote"

# La seule traduction du statut vers l'état.
_ETAT_DU_STATUT: dict[str, str] = {
    "nouveau": "a_voir",
    "a_traiter": "a_voir",
    "interessante": "je_postule",
    "candidature_envoyee": "envoyee",
    "relance_envoyee": "envoyee",
    "reponse_recue": "envoyee",
    "entretien": "entretien",
    "ecartee": "close",
    "refus": "close",
    "accepte": "close",
    "differee": MISE_DE_COTE,
}

# Les filtres de « Toutes les offres » : les cinq états, puis la mise de côté.
ETATS_FILTRABLES: tuple[str, ...] = ETATS + (MISE_DE_COTE,)
# Sans filtre, la liste montre les offres en cours.
EN_COURS: tuple[str, ...] = ("a_voir", "je_postule", "envoyee", "entretien")

_STATUTS_RELANCABLES = ("candidature_envoyee", "relance_envoyee")
# Ce qui a une échéance passe devant, chaque groupe par date ; puis les dossiers.
_ORDRE_RAISON = {"entretien": 0, "relance_due": 1, "a_reprendre": 1, "apres_entretien": 1,
                 "entretien_a_dater": 1,
                 "a_envoyer": 2, "a_completer": 3, "a_preparer": 4, "annonce_retiree": 5}
# Une offre « À voir » restée ce nombre de jours sans décision quitte la file (ADR-0006).
DELAI_ANCIENNE = 30


def etat_de(offre: Mapping[str, Any]) -> str:
    statut = offre.get("statut")
    try:
        return _ETAT_DU_STATUT[statut]
    except (KeyError, TypeError):
        raise ValueError(f"statut sans état : {statut!r}") from None


def statuts_du_filtre(etat: str | None) -> tuple[str, ...]:
    """Les statuts d'un filtre d'état, dans l'ordre de `_ETAT_DU_STATUT` ; sans état, ceux des offres en cours."""
    if etat is None:
        voulus: tuple[str, ...] = EN_COURS
    elif etat in ETATS_FILTRABLES:
        voulus = (etat,)
    else:
        raise ValueError(f"état inconnu : {etat!r}")
    return tuple(s for s, e in _ETAT_DU_STATUT.items() if e in voulus)


def etat_du_lien(filtre: str | None) -> str | None:
    """L'état qu'un ancien lien d'entrée (`?filtre=<statut>`) demande ; `nouveau`, absent ou inconnu : aucun."""
    if filtre == "nouveau":
        return None
    return _ETAT_DU_STATUT.get(filtre)


def a_reprendre(offre: Mapping[str, Any], aujourd_hui: date) -> bool:
    """Le jour choisi pour y revenir est-il arrivé ? Sans date, jamais."""
    reprise = offre.get("date_reprise")
    return bool(reprise) and reprise <= aujourd_hui.isoformat()


def revenue(offre: Mapping[str, Any], aujourd_hui: date) -> bool:
    """Remise à plus tard, et son jour est venu : elle se décide comme une offre neuve."""
    return offre.get("statut") == "a_traiter" and a_reprendre(offre, aujourd_hui)


def ancienne(offre: Mapping[str, Any], aujourd_hui: date) -> bool:
    """« À voir » depuis trop longtemps, sans décision. Le délai part de la collecte, ou du dernier
    geste qui l'a remise dans la file. Une date illisible ne fait vieillir aucune offre."""
    jours = [j for c in ("date_collecte", "remise_en_file_le") if (j := jour_de(offre.get(c)))]
    return (offre.get("statut") == "nouveau" and bool(jours)
            and (aujourd_hui - max(jours)).days >= DELAI_ANCIENNE)


def annonce_retiree(offre: Mapping[str, Any]) -> bool:
    """Une offre « Je postule » dont l'annonce a quitté son site : la vérification l'a établi, ou
    Edouard l'a constaté. Un site illisible ou injoignable ne pose aucune de ces deux marques ;
    `disparue_le`, qu'une page vue vivante efface et qu'une sonde sans conclusion garde, dit si
    l'archivée est encore tenue pour absente."""
    return offre.get("statut") == "interessante" and bool(
        offre.get("probablement_retiree")
        or (offre.get("archivee_le") and offre.get("disparue_le")))


def _archivee_de_sa_main(offre: Mapping[str, Any]) -> bool:
    """Le motif, et pas `verifiee_par` seul : « Vérifier maintenant » réécrit celui-ci."""
    return bool(offre.get("archivee_le")) and (
        offre.get("verifiee_par") == "edouard" or offre.get("archive_motif") in CONSTATS_RETIREE)


def raison_a_finir(offre: Mapping[str, Any], aujourd_hui: date) -> str | None:
    """`dossier_incomplet` et `lettre_a_completer` ne se lisent pas en base :
    `preparation.dire_les_incomplets` les pose."""
    statut = offre.get("statut")
    if statut == "entretien":
        # Le jour seul compte : un entretien de ce matin reste affiché jusqu'à ce soir.
        if (offre.get("date_entretien") or "") >= aujourd_hui.isoformat():
            return "entretien"
        if not a_reprendre(offre, aujourd_hui):
            return None
        return "apres_entretien" if offre.get("date_entretien") else "entretien_a_dater"
    if statut == "reponse_recue":
        return "a_reprendre" if a_reprendre(offre, aujourd_hui) else None
    if statut in _STATUTS_RELANCABLES:
        due = offre.get("date_relance_due")
        if due and due <= aujourd_hui.isoformat():
            return "relance_due"
        return None
    if statut == "interessante":
        # Archivée de sa main, elle n'attend plus de geste ; par la vérification seule, elle le dit.
        if _archivee_de_sa_main(offre):
            return None
        if annonce_retiree(offre):
            return "annonce_retiree"
        if not offre.get("dossier_chemin"):
            return "a_preparer"
        reste = offre.get("dossier_incomplet") or offre.get("lettre_a_completer")
        return "a_completer" if reste else "a_envoyer"
    return None


def _score(offre: Mapping[str, Any]) -> float:
    return offre.get("score") or 0


def _collecte(offre: Mapping[str, Any]) -> str:
    return offre.get("date_collecte") or ""


def _par_score(offres: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Score décroissant ; à score égal, la collecte la plus récente d'abord."""
    triees = sorted(offres, key=_collecte, reverse=True)
    return sorted(triees, key=_score, reverse=True)


# La date qui compte dans chaque statut ; les autres restent en base sans rien dire.
_ECHEANCE = {"candidature_envoyee": "date_relance_due", "relance_envoyee": "date_relance_due",
             "reponse_recue": "date_reprise", "entretien": "date_reprise",
             "a_traiter": "date_reprise"}


def _par_echeance(offres: list[dict[str, Any]], colonne: str | None = None) -> list[dict[str, Any]]:
    """Échéance croissante, les dates absentes en dernier ; puis le meilleur score."""
    def cle(offre: dict[str, Any]) -> tuple[bool, str | None]:
        echeance = offre.get(colonne or _ECHEANCE[offre["statut"]])
        # Le 1er élément sépare date absente et présente : None n'est jamais comparé à une chaîne.
        return echeance is None, echeance

    return sorted(_par_score(offres), key=cle)


def _avancement(offre: Mapping[str, Any]) -> tuple[int, bool, int]:
    """La candidature la plus avancée d'abord : l'état, puis un dossier, puis la première vue."""
    return -EN_COURS.index(etat_de(offre)), not offre.get("dossier_chemin"), offre["id"]


def _sans_annonce(offre: Mapping[str, Any]) -> bool:
    """« Je postule » dont l'annonce est retirée ou archivée : rien ne se range sous elle."""
    return annonce_retiree(offre) or (offre.get("statut") == "interessante"
                                      and bool(offre.get("archivee_le")))


def _meme_endroit(une: Mapping[str, Any], autre: Mapping[str, Any]) -> bool:
    """Le même lieu, dit des deux côtés ou d'aucun : un lieu absent d'un seul laisse un doute, et
    un poste caché à tort coûte plus qu'une ligne de trop."""
    ici, la = une.get("lieu"), autre.get("lieu")
    if not (ici and la):
        return not ici and not la
    return meme_lieu(ici, la)


def ranger_les_memes_postes(offres: Iterable[Mapping[str, Any]]) -> dict[int, int]:
    """Les offres à ranger sous une autre, `{offre: candidature}` : le même poste, chez le même
    employeur et au même endroit, est déjà en « Je postule » ou au-delà. Une candidature envoyée ne
    se range jamais, ses échéances comptent ; sous une annonce retirée ou archivée, rien ne se
    range : la nouvelle est peut-être la seule encore en ligne. Une retirée se range sous une
    vivante, sauf si elle porte le seul dossier du poste."""
    en_cours = [o for o in offres if etat_de(o) in EN_COURS]
    premieres: dict[str, list[Mapping[str, Any]]] = {}
    rangees: dict[int, int] = {}
    for offre in sorted(en_cours, key=lambda o: (_sans_annonce(o), _avancement(o))):
        cle, etat = cle_poste(offre.get("titre"), offre.get("employeur")), etat_de(offre)
        if not cle:
            continue
        memes = premieres.setdefault(cle, [])
        premiere = next((p for p in memes if _meme_endroit(p, offre)), None)
        if premiere and etat in ("a_voir", "je_postule"):
            seul_dossier = (offre.get("dossier_chemin") and etat_de(premiere) == "je_postule"
                            and not premiere.get("dossier_chemin"))
            if not (seul_dossier and _sans_annonce(offre)):
                rangees[offre["id"]] = premiere["id"]
        elif etat != "a_voir" and not _sans_annonce(offre):
            memes.append(offre)
    return rangees


def composer_a_faire(
    offres: list[dict[str, Any]],
    seuil: float,
    aujourd_hui: date,
    limite_a_voir: int = 50,
    depuis: int | None = None,
) -> dict[str, Any]:
    """`depuis` est la dernière offre connue à la visite d'avant : celles d'après sont nouvelles.
    Sans elle, aucune ne l'est."""
    a_finir: list[dict[str, Any]] = []
    revenues: list[dict[str, Any]] = []
    a_voir: list[dict[str, Any]] = []
    plus_tard: list[dict[str, Any]] = []
    anciennes: list[dict[str, Any]] = []
    rangees = ranger_les_memes_postes(offres)
    for source in offres:
        if source["id"] in rangees:
            continue
        etat = etat_de(source)
        offre = {**source, "etat": etat}
        if etat == "a_voir":
            # Une annonce disparue n'est plus à voir ; une candidature, elle, continue.
            if source.get("archivee_le"):
                continue
            if source["statut"] == "a_traiter":
                # Le jour venu, elle revient à décider, quel que soit son score.
                offre["revenue"] = revenue(source, aujourd_hui)
                (revenues if offre["revenue"] else plus_tard).append(offre)
            elif _score(source) >= seuil:
                offre["nouvelle"] = depuis is not None and source["id"] > depuis
                (anciennes if ancienne(source, aujourd_hui) else a_voir).append(offre)
            continue
        raison = raison_a_finir(source, aujourd_hui)
        if raison:
            a_finir.append({**offre, "raison": raison})

    def du_rang(rang: int) -> list[dict[str, Any]]:
        return [o for o in a_finir if _ORDRE_RAISON[o["raison"]] == rang]

    a_voir = (_par_score([o for o in a_voir if o["nouvelle"]]) + _par_echeance(revenues)
              + _par_score([o for o in a_voir if not o["nouvelle"]]))
    return {
        "a_finir": (_par_echeance(du_rang(0), "date_entretien") + _par_echeance(du_rang(1))
                    + _par_score(du_rang(2)) + _par_score(du_rang(3))
                    + _par_score(du_rang(4)) + _par_score(du_rang(5))),
        "a_voir": a_voir[:limite_a_voir],
        "a_voir_restantes": max(0, len(a_voir) - limite_a_voir),
        "plus_tard": _par_echeance(plus_tard),
        "anciennes": _par_score(anciennes),
    }


def grouper_candidatures(offres: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    je_postule: list[dict[str, Any]] = []
    envoyee: list[dict[str, Any]] = []
    entretien: list[dict[str, Any]] = []
    for source in offres:
        etat = etat_de(source)
        offre = {**source, "etat": etat}
        if etat == "je_postule":
            je_postule.append({**offre, "dossier": bool(source.get("dossier_chemin")),
                               "annonce_retiree": annonce_retiree(source)})
        elif etat == "envoyee":
            envoyee.append(offre)
        elif etat == "entretien":
            entretien.append(offre)
    return {
        "je_postule": _par_score(je_postule),
        "envoyee": _par_echeance(envoyee),
        "entretien": _par_echeance(entretien, "date_entretien"),
    }
