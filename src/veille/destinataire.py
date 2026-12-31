"""À qui la lettre s'adresse : une seule saisie, et une lettre qui se tient sans elle.

Un nom que l'on n'a pas n'est pas un manque : la lettre garde alors « Madame, Monsieur, », ou
« Dear Hiring Team, », et le PDF n'a rien en rouge pour lui. Un nom donné se met à ses places
connues, et nulle part ailleurs : l'en-tête, la formule d'appel, la formule de politesse. Le reste
de la lettre, retouché ou non, ne bouge pas.

Module pur : ni base, ni disque. Il travaille sur les blocs de `lettre.decouper`.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

from . import accord, rendu

POLITESSE = re.compile(
    r"^\W*(je vous prie d.agr[ée]er|veuillez (agr[ée]er|recevoir)|recevez,|cordialement"
    r"|bien cordialement|(dans|en) l.attente.{0,160}(agr[ée]er|salutations)"
    r"|yours (sincerely|faithfully|truly)|(kind|best|warm) regards|sincerely)",
    re.IGNORECASE | re.DOTALL,
)
OBJET = re.compile(r"^\W*(objet|subject|application|candidature)\b", re.IGNORECASE)

_GENERIQUES = {False: "Madame, Monsieur,", True: "Dear Hiring Team,"}
# La civilité écrite, et celle que la langue de la lettre emploie : (français, anglais).
_CIVILITES = {
    "madame": ("Madame", "Ms"), "mme": ("Madame", "Ms"), "ms": ("Madame", "Ms"),
    "mrs": ("Madame", "Mrs"), "monsieur": ("Monsieur", "Mr"), "m": ("Monsieur", "Mr"),
    "mr": ("Monsieur", "Mr"),
}


def lire_saisie(saisie: str, anglais: bool = False) -> tuple[str, str]:
    """La civilité et le nom d'une saisie d'une ligne : « Mme Durand » rend « Madame » et
    « Durand ». Une civilité absente ne se devine pas."""
    mots = saisie.replace("[", "").replace("]", "").split()
    connue = _CIVILITES.get(mots[0].rstrip(".,").lower()) if mots else None
    # « M » seul est une initiale, pas « Monsieur ».
    if connue is None or (len(mots) == 1 and len(mots[0]) < 3):
        return "", " ".join(mots)
    return connue[anglais], " ".join(mots[1:])


def _marqueur(*cles: str) -> str:
    """Le motif du marqueur resté vide de l'une de ces clés : par son libellé, comme la génération
    l'écrit, ou par sa clé, comme dans les lettres d'avant les libellés."""
    noms = "|".join(re.escape(nom) for cle in cles for nom in (cle, accord.LIBELLES[cle]))
    return rf"\[\[(?:{noms})[ \t]*-[^\]]*\]\]"


# La civilité et le nom se suivent : ensemble, ils font place à un seul contact.
_UN_CONTACT = _marqueur("contact_civilite", "contact")
_CONTACT = re.compile(rf"{_UN_CONTACT}(?:[ \t]*{_UN_CONTACT})*")
_ADRESSE = re.compile(_marqueur("adresse_entreprise"))
# Une formule d'appel que la console reconnaît. « Madame Durand » ouvre aussi une phrase : seule la
# virgule finale en fait une formule, comme pour les marqueurs d'un nom retiré.
_APPEL = re.compile(r"^\s*(?:Madame, Monsieur|Madame,|Monsieur,|Dear |(?:Madame|Monsieur) [^\n]{1,80},\s*$"
                    rf"|{_CONTACT.pattern},\s*$)")
# La ligne que la console ajoute quand l'en-tête n'a pas de place pour un nom.
_ATTENTION = {False: "À l'attention de", True: "Attn:"}
_ATTENTION_VIDE = re.compile(rf"^(?:À l'attention de|Attn:)[ \t]*(?:{_CONTACT.pattern})[ \t]*$", re.MULTILINE)
_SANS_CIVILITE = re.compile(rf"{_marqueur('contact_civilite')}(?:[ \t]*{_marqueur('contact')})?")

Blocs = list[tuple[str, str]]


def _sans_moitie(bloc: str, civilite: str, nom: str) -> str:
    """Un contact dont une seule moitié est connue redevient vide, pour se remplir d'un coup :
    « [[civilité…]] Petit » et « Madame [[nom…]] » viennent d'un destinataire changé à moitié."""
    vide = accord.a_completer("contact_civilite")
    if nom and not civilite:
        bloc = re.sub(rf"{_marqueur('contact_civilite')}[ \t]*{re.escape(nom)}(?!\w)", lambda _: vide, bloc)
    if civilite and not nom:
        bloc = re.sub(rf"(?<!\w){re.escape(civilite)}[ \t]*{_marqueur('contact')}", lambda _: vide, bloc)
    return bloc


def _entete(bloc: str, contact: str, adresse: str) -> str:
    """Un bloc d'avant la formule d'appel, ses marqueurs restants remplis ou retirés. Les tiens,
    ceux de tes coordonnées, restent : le PDF les montre."""
    if "[[" not in bloc:
        return bloc
    if not contact:
        bloc = _ATTENTION_VIDE.sub("", bloc)
    bloc = _CONTACT.sub(lambda _: contact, bloc)
    bloc = _ADRESSE.sub(lambda _: adresse, bloc)
    return re.sub(r"[ \t]*·[ \t]*$", "", bloc, flags=re.MULTILINE).strip()


def rang_de_l_appel(blocs: Blocs) -> int | None:
    """Le bloc de la formule d'appel, seule sur sa ligne ; None si aucun ne la porte."""
    rang = next((i for i, (b, _) in enumerate(blocs) if _APPEL.match(b)), None)
    # Une formule que son paragraphe suit à la ligne : on ne sait pas où elle finit.
    return None if rang is None or len(blocs[rang][0].strip().splitlines()) > 1 else rang


def mettre(blocs: Blocs, valeurs: Mapping[str, str], employeur: str, anglais: bool) -> Blocs:
    """Les blocs, avec ce destinataire à ses places, et sans marqueur là où il manque. `valeurs`
    porte `contact`, `contact_civilite` et `adresse_entreprise`. Sans formule d'appel reconnue,
    rien ne change : on ne devine pas où commence la lettre."""
    civilite, nom, adresse = (
        (valeurs.get(c) or "").strip() for c in ("contact_civilite", "contact", "adresse_entreprise"))
    vides = [(_sans_moitie(b, civilite, nom), s) for b, s in blocs]
    appel = rang_de_l_appel(vides)
    if appel is None:
        return blocs
    # Dans le corps, un nom sans civilité se lit tel quel, et ce qui manque reste à compléter.
    seul = re.compile(rf"{_marqueur('contact_civilite')}[ \t]*(?={re.escape(nom)}(?!\w))") if nom else None
    blocs = vides[:appel + 1] + [
        v if POLITESSE.match(b) else (seul.sub("", b) if seul else b, s)
        for v, (b, s) in zip(vides[appel + 1:], blocs[appel + 1:])]
    # Une « formule d'appel » saisie dans le détail peut déjà porter le nom : « Madame Durand ».
    entier = civilite if " " in civilite else " ".join(filter(None, (civilite, nom)))
    adresse_a_un_marqueur = any(_ADRESSE.search(b) for b, _ in blocs[:appel])
    tete = [(_entete(b, entier, adresse), s) for b, s in blocs[:appel]]
    tete = [(b, s) for b, s in tete if b.strip()]
    # La formule d'appel comprise : un en-tête d'où il a retiré le nom ne le reprend pas.
    deja = any(entier in b or (" " in nom and nom in b) for b, _ in [*tete, blocs[appel]])
    if (nom or " " in civilite) and not deja:
        tete = _ajouter_le_nom(tete, entier, employeur, anglais)
    if adresse and not adresse_a_un_marqueur and not any(adresse in b for b, _ in tete):
        rang = _bloc_de_l_employeur(tete, employeur)
        if rang is not None:
            tete.insert(rang + 1, (adresse, "\n\n"))
    salut, separateur = blocs[appel]
    if _CONTACT.search(salut) or salut.strip() in _GENERIQUES.values():
        # En français, un nom sans civilité n'entre pas dans la formule d'appel.
        qui = entier if (nom or not anglais) and (anglais or civilite) else ""
        salut = (f"Dear {qui}," if anglais else f"{qui},") if qui else _GENERIQUES[anglais]
    suite = blocs[appel + 1:]
    if not anglais:
        suite = [(_politesse(b, civilite.split(" ")[0]), s) if POLITESSE.match(b) else (b, s)
                 for b, s in suite]
    return [*tete, (salut, separateur), *suite]


def _politesse(bloc: str, civilite: str) -> str:
    """« Madame, Monsieur, » y devient « Madame, », comme en tête de lettre, et y revient."""
    if civilite in ("Madame", "Monsieur"):
        return re.sub(r"\bMadame,\s+Monsieur\b", civilite, bloc)
    return _SANS_CIVILITE.sub("Madame, Monsieur", bloc)


def _bloc_de_l_employeur(tete: Blocs, employeur: str) -> int | None:
    employeur = employeur.strip()
    return next((i for i, (b, _) in enumerate(tete)
                 if employeur and b.strip().startswith(employeur)), None)


def _ajouter_le_nom(tete: Blocs, entier: str, employeur: str, anglais: bool) -> Blocs:
    """À côté de l'employeur, seul sur sa ligne ; sinon sur une ligne à lui, avant l'objet."""
    rang = _bloc_de_l_employeur(tete, employeur)
    if rang is not None:
        bloc, separateur = tete[rang]
        lignes = bloc.strip().split("\n")
        if lignes[0].strip() == employeur.strip():
            lignes[0] = f"{lignes[0].strip()}  ·  {entier}"
            return [*tete[:rang], ("\n".join(lignes), separateur), *tete[rang + 1:]]
    objet = next((i for i, (b, _) in enumerate(tete) if OBJET.match(b)), len(tete))
    return [*tete[:objet], (f"{_ATTENTION[anglais]} {entier}", "\n\n"), *tete[objet:]]


def avant_les_notes(blocs: Blocs) -> int:
    """Le rang du premier bloc interne d'une lettre générée : le PDF s'arrête là."""
    return next((i for i, (b, _) in enumerate(blocs) if rendu.bloc_a_jeter(b)), len(blocs))
