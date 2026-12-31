"""Structures de donnees partagees entre collecteurs, scoring et console."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

# Statuts du pipeline de candidature. L'ordre compte : c'est celui de l'entonnoir.
STATUTS = [
    "nouveau",
    "a_traiter",
    "interessante",
    "differee",
    "candidature_envoyee",
    "relance_envoyee",
    "reponse_recue",
    "entretien",
    "refus",
    "accepte",
    "ecartee",
]

# Statuts qui retirent definitivement l'offre du flux de veille.
STATUTS_CLOS = {"ecartee", "refus", "accepte"}

# Statuts qui sortent du flux courant sans etre un refus :
# "differee" = recevable plus tard, quand son allemand aura progresse.
STATUTS_HORS_FLUX = {"ecartee", "differee"}

# Parametres de tracking a retirer d'une URL avant de la comparer.
_PARAMS_TRACKING = re.compile(
    r"^(utm_|ut_|trk|trackingId|refId|eBP|lipi|midToken|midSig|trkEmail|otpToken"
    r"|sig|jsa|from|source|src|campaign|mc_cid|mc_eid|gclid|fbclid|_ga|ref)",
    re.IGNORECASE,
)


# Sites qui publient la MEME annonce sous plusieurs domaines nationaux.
# Sans cette table, une offre vue sur arbeitnow.ch et sur arbeitnow.fr compte
# pour deux offres differentes et pollue la liste.
_ALIAS_HOTES = (
    (re.compile(r"^arbeitnow\.[a-z.]{2,6}$"), "arbeitnow.com"),
)


def _hote_canonique(hote: str) -> str:
    for motif, remplacant in _ALIAS_HOTES:
        if motif.match(hote):
            return remplacant
    return hote


def canoniser_url(url: str | None) -> str:
    """Retire les parametres de tracking et normalise la forme de l'URL.

    Les alertes mail encapsulent les liens dans des redirecteurs ; ceux-ci sont
    resolus en amont par `collectors.liens.resoudre()`. Ici on ne fait que
    nettoyer ce qui reste, pour que deux annonces identiques recues par deux
    canaux differents produisent la meme empreinte.
    """
    if not url:
        return ""
    parts = urlsplit(url.strip())
    if not parts.netloc:
        return url.strip()
    hote = parts.netloc.lower()
    if hote.startswith("www."):
        hote = hote[4:]
    hote = _hote_canonique(hote)
    # LinkedIn : /jobs/view/1234567890/?... -> on ne garde que l'identifiant
    chemin = parts.path.rstrip("/")
    garde = [(k, v) for k, v in parse_qsl(parts.query) if not _PARAMS_TRACKING.match(k)]
    garde.sort()
    return urlunsplit(("https", hote, chemin, urlencode(garde), ""))


def empreinte(url_canonique: str, titre: str, employeur: str, lieu: str = "") -> str:
    """Cle de deduplication principale, fondee sur l'URL.

    On prefere l'URL canonique quand elle existe. Sinon - cas d'un mail qui ne
    donne qu'un extrait sans lien exploitable - on retombe sur titre+employeur,
    et sur le lieu s'il est connu. Une offre d'avant, dont l'empreinte n'a pas
    ce lieu, se retrouve par `empreinte_titre`.
    """
    from .config import normaliser

    base = url_canonique or f"{normaliser(titre)}|{normaliser(employeur)}"
    if not url_canonique and (mots := _mots_du_lieu(lieu)):
        base += "|" + " ".join(sorted(mots))
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:32]


def _mots_du_lieu(lieu: str) -> frozenset[str]:
    """Les mots d'un lieu, sans accents ni casse, et sans numero de departement ni code postal."""
    from .config import normaliser

    mots = normaliser(lieu).replace("/", " ").split()
    return frozenset(
        {"st": "saint", "ste": "sainte"}.get(m, m) for m in mots if not any(c.isdigit() for c in m))


# Un pays seul ne dit pas la ville ; chaque canal le nomme dans sa langue.
_PAYS = {
    "france": "fr", "suisse": "ch", "switzerland": "ch", "schweiz": "ch", "svizzera": "ch",
    "allemagne": "de", "germany": "de", "deutschland": "de",
}
# « Suisse (Sur site) » : le mode de travail n'est pas une ville non plus.
_A_DISTANCE = frozenset({"remote", "teletravail", "distance", "homeoffice", "home"})
_MODES = _A_DISTANCE | {"sur", "site", "on", "a", "full", "office", "hybride", "hybrid", "presentiel"}
# « Basel BS » : le canton separe deux villes du meme nom, « Buchs ZH » et « Buchs AG ».
_CANTONS = frozenset(
    "ag ai ar be bl bs fr ge gl gr ju lu ne nw ow sg sh so sz tg ti ur vd vs zg zh".split())
# Ce qu'un canal ajoute autour du nom d'une ville, sans en changer. Tout autre mot en plus fait une
# autre ville : « Saint-Louis-lès-Bitche » n'est pas « Saint-Louis ».
_AUTOUR = frozenset({
    "arrondissement", "e", "er", "eme", "cedex", "centre", "ville", "city", "stadt", "area",
    "greater", "region", "metropolitaine", "metropolitan", "ch", "et", "de", "d", "peripherie", "environs", "alentours",
})


def _ville(lieu: str) -> frozenset[str]:
    """Les mots de la ville : la premiere partie du lieu qui dit autre chose qu'un pays, un mode de
    travail ou un numero ; vide si aucune ne le fait. Une virgule, une parenthese ou un tiret
    entoure d'espaces separe."""
    for partie in re.split(r"[,()]|\s[-–—]\s", lieu):
        if mots := _mots_du_lieu(partie) - _PAYS.keys() - _MODES:
            # « Villé » est une ville : ces mots ne s'enlevent qu'autour d'un autre.
            return mots - _AUTOUR - _CANTONS or mots
    return frozenset()


# « 68 - MULHOUSE », « Saint-Louis (68) », « 75015 Paris » ; « 974 » outre-mer.
_DEPARTEMENT = re.compile(r"^\s*(\d{2,3})\s*-|\((\d{2,3})\)|\b(97\d)\d\d\b|\b(\d\d)\d{3}\b")


def _reperes(lieu: str) -> tuple[set[str], ...]:
    """Le pays, le canton et le departement que dit un lieu, chacun vide s'il n'est pas dit."""
    mots = _mots_du_lieu(lieu)
    departements = {next(filter(None, d)) for d in _DEPARTEMENT.findall(lieu)}
    return {_PAYS[m] for m in mots & _PAYS.keys()}, set(mots & _CANTONS), departements


def _se_contredisent(un: str, autre: str) -> bool:
    """Vrai si les deux lieux disent un pays, un canton ou un departement, et pas le meme."""
    return any(x and y and not x & y for x, y in zip(_reperes(un), _reperes(autre)))


def precise_le_lieu(connu: str, nouveau: str) -> bool:
    """Vrai si `nouveau` dit une ville que `connu` ne disait pas."""
    return bool(_ville(nouveau)) and not _ville(connu)


def meme_lieu(un: str, autre: str) -> bool:
    """Vrai si rien ne dit que ce sont deux endroits : la meme ville, ou un lieu absent.

    Chaque canal ecrit le lieu a sa facon : « 68 - MULHOUSE », « Mulhouse, Haut-Rhin » et
    « Mulhouse, Grand Est, France » sont le meme. Seules les villes se comparent, car un canton
    ou un departement porte souvent le nom d'une ville : « Winterthur, Zurich » n'est pas
    « Zurich ».

    Dans le doute, deux offres : un doublon se voit, un poste perdu non. Un pays seul, ou un poste
    a distance, n'est donc pas une ville de ce pays, car peu de canaux disent le pays a cote de la
    ville. Une ville ecrite dans deux langues (« Bâle », « Basel ») en donne deux, et une region
    seule (« Grand Est ») passe pour une ville.
    """
    if _se_contredisent(un, autre):
        return False
    a, b = _ville(un), _ville(autre)
    if a and b:
        return a == b
    # Ce que dit, sans ville, un lieu qui n'est pas absent : un pays, ou « à distance ».
    dit, autre_dit = (_mots_du_lieu(x) & (_PAYS.keys() | _A_DISTANCE) for x in (un, autre))
    if a or b:
        return not (autre_dit if a else dit)
    return not dit or not autre_dit or bool(dit & _A_DISTANCE) == bool(autre_dit & _A_DISTANCE)


# « Testeur (H/F) », « Testeur (m/w/d) » : la mention ne dit rien du poste.
_MENTION_DE_GENRE = re.compile(
    r"(?<![\w/])[hfmwdx](?:\s*[/|,-]\s*[hfmwdx]){1,2}(?![\w/])", re.IGNORECASE)
_FORMES_JURIDIQUES = frozenset({"sa", "sas", "sasu", "sarl", "ag", "gmbh", "ltd", "inc"})


# Le motif d'archive de son constat : la trace qu'une sonde lancée ensuite n'efface pas.
CONSTAT_RETIREE = "constatée retirée par Edouard"
# La même, écrite sans accents avant `veille-emploi#86` : la base en garde.
CONSTATS_RETIREE = frozenset({CONSTAT_RETIREE, "constate retiree par Edouard"})


def cle_poste(titre: str | None, employeur: str | None) -> str:
    """Ce qui nomme un poste, d'une source à l'autre : l'employeur sans sa forme juridique, et
    l'intitulé sans sa mention de genre. Vide si l'un des deux manque : rien ne dit alors que deux
    offres sont le même poste. Le lieu se compare à part (`meme_lieu`)."""
    from .config import normaliser

    intitule = normaliser(_MENTION_DE_GENRE.sub(" ", titre or "")).strip()
    mots = normaliser(employeur).split()
    while len(mots) > 1 and mots[-1] in _FORMES_JURIDIQUES:
        mots.pop()
    return f"{intitule}|{' '.join(mots)}" if intitule and mots else ""


def empreinte_titre(titre: str, employeur: str) -> str:
    """Cle de deduplication secondaire, fondee sur l'intitule et l'employeur.

    POURQUOI ELLE EXISTE : un meme poste est souvent republie avec un nouvel
    identifiant. Observe en conditions reelles chez un employeur dont une offre
    arrivait trois fois sous les URL ...-100001, ...-100002 et
    ...-100003. Aucune normalisation d'URL ne peut les rapprocher.

    Elle sert aussi quand la meme annonce arrive par deux canaux : une alerte
    LinkedIn et l'API France Travail. La premiere vue est conservee, les
    suivantes sont enregistrees comme un simple evenement "revue".

    Elle rapproche, et le lieu departage (`meme_lieu`, dans
    `db.enregistrer_offre`) : le meme poste ouvert dans deux villes donne deux
    offres. Limite assumee : deux ouvertures distinctes, au meme intitule, chez
    le meme employeur et dans la meme ville sont fusionnees.
    """
    from .config import normaliser

    if not titre.strip():
        return ""
    base = f"{normaliser(titre)}|{normaliser(employeur)}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:32]


@dataclass
class Contribution:
    """Une ligne de l'explication du score."""

    libelle: str
    points: float
    detail: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {"libelle": self.libelle, "points": round(self.points, 1), "detail": self.detail}


@dataclass
class Offre:
    """Une annonce, quelle que soit sa provenance."""

    titre: str
    employeur: str = ""
    lieu: str = ""
    description: str = ""
    url: str = ""
    source: str = ""
    date_publication: date | None = None

    salaire_min: float | None = None
    salaire_max: float | None = None
    salaire_devise: str | None = None

    type_contrat: str = ""
    duree_mois: int | None = None

    # Vrai quand le mail ne contenait qu'un extrait : le score porte alors sur
    # un titre et un lieu seulement, et l'explication doit le dire.
    donnees_partielles: bool = False

    # Exigences qu'EDOUARD a validees sur cette annonce, relevees dans le texte
    # colle : {attribut: {"valeur": ..., "citation": ...}}. Elles REMPLACENT
    # une detection par motifs, elles n'ajoutent aucun bareme : les points
    # restent ceux de criteres.yaml. Une proposition non validee n'arrive
    # jamais ici — voir `exigences.py`.
    exigences: dict[str, dict[str, str]] = field(default_factory=dict)

    # Famille qu'EDOUARD a validee quand aucun motif ne l'a trouvee. Elle
    # prime sur la detection, et le bareme reste celui de criteres.yaml.
    famille_validee: str = ""

    # Renseignes par le scoring.
    score: float = 0.0
    famille: str = ""
    zone: str = ""
    # Cles des groupes d'atouts declenches (contexte_mobile, outils_test...).
    # Sert a filtrer dans la console : "montre-moi tout ce qui touche au mobile".
    atouts: list[str] = field(default_factory=list)
    rejete_auto: bool = False
    motif_rejet_auto: str = ""
    # Recevable plus tard : mise de cote sans refus.
    differee: bool = False
    motif_differe: str = ""
    explication: list[Contribution] = field(default_factory=list)

    date_collecte: datetime = field(default_factory=datetime.now)

    @property
    def url_canonique(self) -> str:
        return canoniser_url(self.url)

    @property
    def empreinte(self) -> str:
        return empreinte(self.url_canonique, self.titre, self.employeur, self.lieu)

    @property
    def empreinte_titre(self) -> str:
        return empreinte_titre(self.titre, self.employeur)

    @property
    def texte_complet(self) -> str:
        return " \n ".join(
            p for p in (self.titre, self.employeur, self.lieu, self.description, self.type_contrat) if p
        )

    @property
    def salaire_affiche(self) -> str:
        if self.salaire_min is None and self.salaire_max is None:
            return ""
        dev = self.salaire_devise or ""
        if self.salaire_min is not None and self.salaire_max is not None:
            if self.salaire_min == self.salaire_max:
                return f"{self.salaire_min:,.0f} {dev}".replace(",", " ")
            return f"{self.salaire_min:,.0f} - {self.salaire_max:,.0f} {dev}".replace(",", " ")
        seul = self.salaire_min if self.salaire_min is not None else self.salaire_max
        prefixe = "a partir de" if self.salaire_min is not None else "jusqu'a"
        return f"{prefixe} {seul:,.0f} {dev}".replace(",", " ")
