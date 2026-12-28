"""Accorder « de » avec la valeur qui le suit : « au poste d'Ingénieur tests ».

Un gabarit écrit « au poste de {{titre}} » sans savoir quel intitulé viendra. Remplacé tel quel, le
marqueur donnait « au poste de Ingénieur tests », dans la lettre comme dans la relance.

CE MODULE NE RÉDIGE RIEN. Il n'élide que le « de » que le gabarit a écrit juste avant un marqueur,
et seulement devant une valeur qui commence par une voyelle, ou par un des h muets connus. Dans le
doute (un autre h, un y, un sigle comme « SRE »), le texte du gabarit reste tel quel.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

from .config import normaliser

# « de », un blanc, d'éventuelles étoiles de gras ou d'italique, puis le marqueur. Rien de ce qui
# finit par « de » ne convient : ni « mode », ni « là-de ».
_DE_MARQUEUR = re.compile(r"([ \t]*)(?<![\w'’-])([dD])e(\s+)(\**\{\{\s*([a-z_]+)\s*\}\})")

_VOYELLES = tuple("aeiou")
# Les h muets des intitulés de poste. Un h aspiré, ou anglais (« Head of QA »), garde « de ».
_H_MUETS = ("habill", "harmonis", "histo", "homolog", "horlog", "hospital", "hote ", "hotel",
            "hotes", "huiss", "hydr", "hygien")


def _s_elide(valeur: str) -> bool:
    # Une valeur qui s'ouvre sur un signe (« [employeur non identifié] ») ne s'élide pas :
    # `normaliser` l'effacerait, comme un « Œ » majuscule, d'où `lower`. Il sert à comparer, jamais à écrire (invariant 1 du projet).
    if not valeur.lstrip()[:1].isalpha():
        return False
    return normaliser(valeur.lower()).lstrip().startswith(_VOYELLES + _H_MUETS)


def accorder(gabarit: str, valeurs: Mapping[str, str]) -> str:
    """Le gabarit, chaque « de » élidé là où la valeur du marqueur qui le suit le demande. Les
    marqueurs restent à remplacer. Un retour à la ligne entre « de » et le marqueur passe avant
    « d' » : la coupe du gabarit est gardée."""

    def elider(m: re.Match) -> str:
        avant, d, blanc, marqueur, cle = m.groups()
        if not _s_elide(valeurs.get(cle) or ""):
            return m.group(0)
        return f"{blanc if chr(10) in blanc else avant}{d}'{marqueur}"

    return _DE_MARQUEUR.sub(elider, gabarit)
