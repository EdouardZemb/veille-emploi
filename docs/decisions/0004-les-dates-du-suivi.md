# ADR-0004 — Les dates du suivi, et la réponse d'attente

- **Statut** : accepté le 2026-12-28 (`veille-emploi#73`)
- **Contexte amont** : l'ADR-0003, § 1, que celui-ci complète sur deux points : `reponse_recue`
  s'écrit de nouveau, et la base reçoit deux colonnes
- **Complété par** : l'[ADR-0006](0006-la-file-montre-le-recent-et-le-vivant.md) : les offres nouvelles
  passent devant une offre « Plus tard » échue

## Contexte

Après l'envoi, la console fixait seule ses dates : l'envoi au jour même, la relance à dix jours.
Un employeur qui répond « nous revenons vers vous » ne se notait pas, et la relance restait due.
Un entretien n'avait pas de date, et rien ne le rappelait. Une offre mise « Plus tard » restait
repliée sans terme.

L'ADR-0003 avait retiré `reponse_recue` de l'écriture : « Entretien », « Refus » et « Acceptée »
devaient suffire. L'usage montre une quatrième réponse, qui n'est ni un oui ni un non.

## Options

- **A. Une date de reprise commune, et une date d'entretien.** `date_reprise` est le jour où
  l'offre revient dans « À faire », quel que soit son état. Deux colonnes, une seule règle.
- **B. Réutiliser `date_relance_due` pour l'attente.** Aucune colonne pour elle, mais les offres
  `reponse_recue` d'avant gardent la date de leur envoi, qui les ferait toutes revenir d'un coup.
- **C. Un agenda : une table d'échéances par offre.** Elle garderait plusieurs entretiens, ce que
  personne n'a demandé, et l'image précédente ne la lirait pas.

## Décision

**L'option A.** Les dates et leurs règles vivent dans `src/veille/suivi.py`, un module pur.

| Statut | Dates portées | Défaut |
|---|---|---|
| `a_traiter` (« Plus tard ») | `date_reprise` | sept jours après |
| `candidature_envoyee` | `date_candidature`, `date_relance_due` | le jour même, puis dix jours après l'envoi |
| `relance_envoyee` | les mêmes | relance dix jours après |
| `reponse_recue` (« Réponse d'attente ») | `date_candidature`, `date_reprise` | dix jours après |
| `entretien` | `date_candidature`, `date_entretien` (l'heure est facultative), `date_reprise` | aucune date ; reprise sept jours après l'entretien, ou sept jours plus tard pour en noter la date |

- Changer de statut efface la reprise d'avant : elle ne vaut que pour son état.
- « À finir » montre d'abord les entretiens à venir, puis ce qui est échu : relance, reprise de
  contact, entretien sans nouvelles ou sans date. Une offre « Plus tard » échue revient en tête d'« À voir »,
  quel que soit son score.
- « Plus tard » reste un seul toucher : son échéance se change ensuite.
- Une relance envoyée après une réponse d'attente garde `reponse_recue`, que le Bilan compte comme
  une réponse ; seule sa reprise repart.
- L'entretien qui change de jour déplace sa reprise ; sa date s'efface s'il est reporté sans
  nouvelle date.
- L'API refuse une date impossible ou à plus de deux ans d'aujourd'hui, un envoi dans le futur, une reprise
  passée, une relance avant l'envoi et une reprise avant l'entretien.

## Conséquences

- Les deux colonnes sont facultatives : l'image précédente lit la base, et le retour arrière par
  l'étiquette d'avant reste possible. Elle ne montre alors plus ces échéances.
- Les offres d'avant n'ont pas de date de reprise : elles restent où elles étaient, et rien ne
  revient d'un coup.
- La table des états de l'ADR-0003 ne change pas : une réponse d'attente s'affiche « Envoyée ».

### Difficile à changer

- Le sens commun de `date_reprise` : trois états s'y appuient.

## Révision

- Si plusieurs tours d'entretien par offre deviennent courants, l'option C se rouvre.
- Si les offres « Plus tard » reviennent toutes pour repartir « Plus tard », sept jours est trop court.
