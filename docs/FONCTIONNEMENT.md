# Comment marche la console : la collecte, le score, les notifications

Une seule page pour **voir** les offres qui te correspondent, les **trier**,
**déclencher** le dossier de candidature, **piloter** l'avancement, consulter
tes **documents** et ajuster tes **réglages**. Elle a trois onglets.

| Onglet | Ce qu'on y fait |
|--------|-----------------|
| **À faire** | ce qui attend un geste, puis les offres à décider |
| **Candidatures** | trois groupes : *Je postule* (« dossier prêt », « lettre à compléter », « dossier incomplet » ou « à préparer »), *Envoyée* (avec la date de relance, ou de reprise de contact) et *Entretien* (avec sa date) |
| **Plus** | six lignes : *Chercher une offre*, *Toutes les offres*, *Mes critères*, *Bilan*, *Documents* et *Réglages* (notifications, appareils connectés, seuil de notification, accord pour la rédaction par Claude, fréquence de collecte, état des sources) |

« À faire » montre d'abord « À finir » : un entretien à venir, une relance due
ou un contact à reprendre, un entretien sans nouvelles, un dossier prêt à
envoyer, une lettre à compléter ou un dossier incomplet, un dossier à préparer, une annonce retirée. Puis « À voir » : au plus 50 offres au-dessus
du seuil, dix d'abord, puis dix de plus à chaque « Voir la suite », avec des liens vers les autres et vers celles sous le seuil. Puis
« Plus tard », replié. Une offre remise à plus tard revient sept jours après,
dans « À voir », devant les offres déjà vues et quel que soit son score ; « Changer la date » choisit un
autre jour. Chaque carte d'« À voir » dit le salaire, le contrat, la
source et l'âge de l'annonce : « publiée il y a 3 jours », « reçue par mail »
quand la date est celle de l'alerte, « collectée » quand la source n'en donne
pas ; passé 30 jours, l'âge se remarque. La carte a trois boutons :
« Je postule », « Plus tard » et « Non » (un motif, un fréquent écartant en un
toucher, ou « N'est plus en ligne »). Toucher une notification ouvre
« À faire » ; celle d'une seule offre y ouvre aussi sa fiche, et celle d'une
lettre son dossier, après la connexion s'il le faut.

La file ne montre que le récent et le vivant
([ADR-0006](decisions/0006-la-file-montre-le-recent-et-le-vivant.md)) :

- **Les nouvelles d'abord.** Les offres arrivées depuis ta dernière visite
  passent en tête d'« À voir », marquées « Nouvelle » ; les autres suivent par
  score. Une visite dure tant que tu rouvres la file à moins de deux heures
  d'intervalle. Elle se garde sur l'appareil : la première, sur un nouvel
  appareil, ne marque rien.
- **Les anciennes à part.** Une offre « À voir » restée trente jours sans
  décision passe dans « Anciennes », la première liste du Bilan, et le pied de
  la file dit combien y sont, avec un lien. Son état ne change pas et rien ne
  s'efface. « Remettre dans la file » l'y ramène pour trente jours ; revenir à
  « À voir » depuis un autre état, ou sortir de l'archive, aussi. Une offre
  « Plus tard » suit sa date de reprise, pas ce délai.
- **Une annonce retirée le dit.** Quand la vérification a établi que l'annonce
  d'une offre « Je postule » a quitté son site, « À finir » montre « Annonce
  retirée » à la place du dossier, avec « Archiver » et « Elle est encore en
  ligne ». Un site qui interdit la lecture, ou qui ne répond pas, ne fait rien
  dire de tel.
- **Un poste, une ligne.** Une offre « À voir » ou « Je postule » qui reprend un
  poste déjà en candidature (même employeur, même intitulé, même lieu) se range
  sous lui : la file ne la montre pas, et la fiche de la candidature la cite
  sous « Le même poste, vu aussi ailleurs ». Une candidature envoyée ne se
  range jamais, et rien ne se range sous une annonce retirée ; une retirée
  se range sous une vivante, sauf si elle porte le seul dossier. Le même poste
  dans deux villes reste deux offres. « Candidatures » et « Toutes les offres »
  montrent toujours les deux.

Après un changement d'état (« Plus tard », « Non », « Je l'ai envoyée », une
réponse), le message propose « Annuler » pendant huit secondes : l'offre retrouve
son état d'avant, motif et dates compris. Seul le dernier geste s'annule ainsi.

Une note ou un texte d'annonce pas encore enregistré se garde sur l'appareil :
il revient dans son champ après un retour, une fenêtre fermée ou une session
expirée. Si la note a changé entre-temps sur un autre appareil, la console la
montre à côté de ta saisie, avant que tu l'enregistres. L'enregistrer efface le
brouillon, se déconnecter efface tous les brouillons.

Dans « Plus », *Toutes les offres* montre une ligne par offre (l'intitulé,
l'employeur, le score, l'état), qui ouvre sa fiche, sous trois filtres
toujours visibles : la recherche, l'état et la famille. Sans état choisi, elle
montre les offres « En cours » (À voir, Je postule, Envoyée, Entretien), et une
recherche porte sur toutes les offres, closes et mises de côté comprises. Elle ignore les
accents, la casse et l'ordre des mots, dans l'intitulé, l'employeur et le lieu.
« Chercher une offre » l'ouvre, le curseur dans la recherche. *Mes critères*
porte les offres à classer, « Recalculer tous les scores » et le rappel que
les critères se changent dans la configuration de l'instance ; la pastille de
« Plus » compte les offres à classer. Le *Bilan* porte l'entonnoir (une
candidature y compte par son état : revenue « À voir », elle ne compte plus), les
tableaux par canal, par famille et par source, tes motifs d'écartement
et, à part, les rejets du score, puis quatre listes repliées : les anciennes, les archivées, les closes et les mises de côté. Une
pastille sur sa ligne compte les archivées nouvelles, et s'éteint quand on
déplie leur liste. *Réglages* porte les notifications en tête et « Quitter »
au pied. Le retour d'Android ferme la fenêtre ouverte, sauf depuis
l'éditeur de la lettre, où il revient d'abord à « Dossier prêt » ; sans fenêtre, il
revient à la vue d'avant, qui s'ouvre en haut ; depuis « À faire », il quitte
l'application.

Deux cas que Chrome traite autrement que les tests de navigateur sont acceptés
(revue du plan, `veille-emploi#28`) : Chrome peut sauter une entrée poussée
sans geste, si bien que le retour depuis Toutes les offres ouverte par un lien
d'entrée (`/?filtre=interessante`) peut quitter l'application au lieu de
revenir à « À faire » ; et une notification touchée, la console ouverte, la
recharge dans la même fenêtre (`WindowClient.navigate()`), si bien que le
retour depuis « À faire » peut revenir aux vues d'avant au lieu de quitter. Ce
que font précisément ces deux cas au téléphone n'a pas été relevé. Les filtres
de Toutes les offres ne vivent que dans la page : un rechargement, ou Android
qui décharge l'application en arrière-plan, rouvre la vue sans eux, et un lien
d'entrée (`/?filtre=…`) ne vaut qu'au premier chargement, l'adresse redevenant
`/`.

### Quand la console n'est pas joignable

Sans réseau, ou quand le serveur ne répond pas, un bandeau le dit sous les
onglets, avec « Réessayer ». Ce que l'écran montrait y reste ; un écran resté
vide dit ce qui n'a pas pu se charger. Tout se recharge seul au retour du
réseau, ou quand l'application revient au premier plan, la fiche qu'une
notification n'a pas pu ouvrir comprise. Une lecture sans
réponse au bout de 20 secondes compte pour une panne. Un geste (« Plus tard »,
« Je postule ») qui n'est pas parti le dit dans un message, et son bouton
revient : il se touche de nouveau. Il n'y a aucun cache hors ligne : la console
ne montre pas d'offres périmées à son ouverture (`sw.js`).

### Les cinq états d'une offre

L'état n'est qu'une lecture des onze statuts enregistrés (`src/veille/etats.py`, [ADR-0003](decisions/0003-le-parcours-jusqu-a-la-candidature.md), § 1).

| État affiché | Statuts lus |
|---|---|
| À voir | `nouveau` ; `a_traiter`, affiché « Plus tard » |
| Je postule | `interessante` |
| Envoyée | `candidature_envoyee`, `relance_envoyee`, `reponse_recue` |
| Entretien | `entretien` |
| Close | `ecartee`, `refus`, `accepte`, avec leur motif |

`differee`, la mise de côté automatique du score, est hors des cinq états et
hors de la file. La fiche d'une offre montre les mêmes repères que sa carte et
le texte de l'annonce, coupé après huit lignes ; elle dit quand ce n'est qu'un
extrait, et mène à l'écran qui le complète. Elle n'a qu'une ligne d'actions,
celle de son état. Sur une offre « À voir » ou mise de côté, « Je postule » passe l'offre à
l'état « Je postule » et lance aussitôt la préparation de la candidature. Sur
la fiche « Je postule » sans dossier, « Préparer ma candidature » la reprend,
et « Je l'ai envoyée » dit une candidature faite sans dossier (un formulaire
en ligne) ; avec son dossier, la fiche propose « Je l'ai envoyée » et
« Dossier prêt › ».
Les étapes de la préparation et l'écran « Dossier prêt » sont dans
[CANDIDATURE.md](CANDIDATURE.md). Trois volets restent repliés :
« Pourquoi ce score », « Notes » et « Autres actions ». Ce dernier mène au
détail complet (le texte, les exigences, la vérification, l'historique) et,
hors de l'état À voir, au retour à cet état. La fiche d'une archivée le dit,
avec son motif, et propose « Remettre dans le flux » : « Plus tard » et le
retour à « À voir » n'y paraissent qu'après, puisqu'ils n'y auraient aucun
effet visible.

Après l'envoi, la fiche dit ce que l'offre attend et quand, et « Changer les
dates » le modifie. « Réponse d'attente » demande quand reprendre contact ;
« Entretien » demande le jour, et l'heure si elle est connue. Les dates et leurs
défauts sont dans `src/veille/suivi.py`
([ADR-0004](decisions/0004-les-dates-du-suivi.md)).

La configuration (critères, sources, gabarits) est un dossier que désigne
`VEILLE_CONFIG`. Sans lui, la console sert l'exemple livré avec le code,
[`exemple/`](../exemple/) — Camille Exemple, une personne inventée — et refuse
de collecter. `veille config verifier <dossier>` dit si un dossier est sain.

## Le principe de collecte

**On ne va pas chercher les annonces : on ingère ce que les sites envoient.**

Trois canaux, par ordre de fiabilité :

1. **API officielles** — France Travail (publique, gratuite), Arbeitnow.
2. **Flux RSS** publiés par les sites.
3. **Alertes mail** sur recherches enregistrées — c'est ce qui débloque tout le
   reste : LinkedIn, Indeed, jobs.ch, et les employeurs sans API ni flux, dont
   la page carrières envoie des alertes.

Deux avantages au canal mail : les filtres de LinkedIn sont meilleurs que ce
qu'on reconstituerait de l'extérieur, donc on hérite de ton ciblage et le
scoring affine par-dessus ; et les employeurs sans API entrent enfin dans le
dispositif.

> ⛔ **Aucun parcours automatisé de LinkedIn**, ni d'un site qui l'interdit.
> Ton compte est l'infrastructure de ta recherche. Voir
> [LIMITES.md](LIMITES.md).

La collecte tourne plusieurs fois par jour, après les envois d'alertes. Sa
fréquence se change dans Réglages, parmi celles que la console propose ; les
heures par défaut sont dans `src/veille/reglages.py`.

Chaque soir, la passe de vérification relit les annonces déjà collectées. Une
offre dont l'annonce a quitté son site part dans l'archive : à la première
vérification si le site la déclare supprimée (HTTP 410, sur un site qui sert
encore des annonces vivantes), sinon après deux preuves, ou trois indices,
espacés d'au moins vingt heures. La passe ne sonde jamais un site qui
l'interdit. Elle signale sans l'archiver une offre en cours de candidature
(intéressante, à traiter, envoyée), une offre dont tu as généré le dossier et
une offre que tu as remise dans le flux. Les règles sont dans
`src/veille/verification.py`. En prod, le planificateur la lance à l'heure que
fixe `src/veille/planificateur.py`, jamais pendant une collecte ;
`veille verifier` la lance à la main.

## Le score

Chaque règle produit une ligne : un libellé, des points, une raison. **Le score
est exactement leur somme** — l'explication affichée dans la console *est* le
calcul, il n'y a rien derrière. Avec les critères de l'exemple :

```
+32  Famille : Automatisation des tests (web, mobile, API)   "test automation" dans l'intitulé
+18  Zone : Télétravail intégral                              "full remote" dans le texte de l'annonce
+12  Salaire publié                                           48 000 EUR - dans ta cible
────
 62
```

Une règle **éliminatoire** ne met pas le score à zéro : elle range l'offre au
rebut avec son motif, et le score reste calculé pour que tu puisses vérifier
que le rejet est justifié.

### Les atouts

Une offre ne reçoit qu'**une** famille de métier, mais les **atouts se
cumulent** par-dessus : ce que tu apportes et que d'autres n'apportent pas.

Dans l'exemple, le plus lourd est **l'accessibilité numérique** (`+25`), l'atout
rare de Camille. Viennent ensuite les applications mobiles (`+8`), les outils
de test qu'elle pratique (pytest, Postman, Appium… `+5` chacun, plafonné), sa
stack et le domaine de la logistique, qui ne vaut pas pareil en France et en
Suisse (`poids_par_pays`, [CRITERES.md](CRITERES.md)).

Un atout peut être **mis en avant** (`mis_en_avant`, un seul au plus) : sa
bascule, en tête de *Plus › Toutes les offres*, isole d'un toucher les offres
qui le portent.

Quand une alerte mail ne contient qu'un extrait, l'offre est marquée **données
partielles** : le score ne porte alors que sur l'intitulé et le lieu, et
l'explication le dit — plutôt que de faire semblant.

## Les notifications

Le **push web** est le canal principal : téléphone Android, PWA installable sur
l'écran d'accueil ([DEMARRAGE.md](DEMARRAGE.md), § 5), notification dès qu'une
offre dépasse le seuil de notification, réglé dans Réglages. Son prérequis est
le HTTPS — c'est la première brique à valider, tout le volet mobile en dépend.

Une autre dit que Claude a fini une lettre, ou qu'il n'a pas pu l'écrire
([ADR-0007](decisions/0007-l-accord-se-donne-une-fois.md)). Elle n'a pas de repli
par mail : le dossier reste dans « À finir ».

Le bloc « Notifications » de *Plus › Réglages* dit si cet appareil les reçoit.
« Activer les notifications » l'abonne, puis envoie une notification d'essai ;
quand il les reçoit, le bouton devient « Envoyer une notification d'essai ».
Un essai qui ne part pas refait l'abonnement de l'appareil, puis se relance,
une fois. À chaque ouverture, la console renvoie l'abonnement au serveur, ou
le refait s'il est perdu ou fait avec une autre clé VAPID, sans jamais
demander la permission ; le service worker écoute aussi
`pushsubscriptionchange`.

Une notification n'en remplace une autre que si elle ouvre le même écran : deux
offres annoncées seules restent toutes les deux dans le volet, et un résumé
remplace le résumé d'avant.

La réparation a une limite : un essai à 0 pour une autre cause qu'un 404 ou un
410 laisse l'ancien abonnement en base à côté du nouveau, une ligne de plus par
essai tant que la cause dure, et le `WARNING` `abonnement push retire` qui suit
peut viser un abonnement que le téléphone a lui-même quitté, pas une perte ;
`veille tester-notification` compte ces lignes. Un push que le service push
accepte peut encore se perdre quand le téléphone n'est pas joignable :
`pywebpush` l'envoie avec un `TTL` de 0 (AM-5).

Le **mail** est le repli, et ne part que si aucun push n'a pu être remis. Il
sort par `smtp.gmail.com:587` avec le même mot de passe d'application que
l'IMAP — *pas* par un serveur de messagerie local, qui souvent n'achemine rien
vers l'extérieur. Quand plus aucun appareil n'est abonné, le mail le dit, avec
le geste qui répare, et la ligne `notification` de `veille etat` dit
`repli mail (aucun appareil abonné)`.

Si les deux canaux échouent, `veille etat` l'affiche sur la ligne
`notification`.

## Le code

Un module par responsabilité, sous `src/veille/` ; la docstring de chacun dit
ce qu'il fait. Les collecteurs sont sous `src/veille/collectors/`, et chaque
format d'alerte mail y a son parseur, sous `collectors/parsers/`.

### Ajouter un site d'alerte mail

1. copie `collectors/parsers/generique.py` en `mon_site.py` ;
2. adapte `reconnait()` (expéditeur/sujet) et `extraire()` (structure HTML) ;
3. inscris la classe dans `parsers/__init__.py`, **avant** `ParseurGenerique`
   qui accepte tout et doit rester en dernier.

Rien d'autre à toucher.

### Ce que les tests gardent

En priorité, les règles dont l'erreur coûterait cher : les critères
éliminatoires, les planchers salariaux, la durée minimale d'intérim suisse — et
les régressions déjà rencontrées sur de vraies données (zone déduite de la
prose, poste republié sous un nouvel identifiant, page principale en erreur
500). La commande qui les lance est dans [CLAUDE.md](../CLAUDE.md#commandes).
