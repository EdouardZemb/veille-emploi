# « Préparer ma candidature »

Un toucher par offre. « Je postule » lance la préparation : la console crée un
dossier daté, y met la lettre préremplie, les pièces de ton kit et une fiche de
l'offre, puis te rend chaque pièce, et le tout en `.zip`. Elle ne s'arrête que
sur ce qui manque.

**Rien n'est rédigé à ta place.** Le programme remplace des marqueurs dans un
gabarit que tu as écrit, et copie des fichiers. C'est tout.

Les exemples ci-dessous sont ceux de l'exemple livré avec le code (Camille
Exemple, `exemple/`). Le kit de l'instance réelle, ses lettres, les constats
sur sa base et ce que l'affinement y réutilise sont dans
le `docs/CANDIDATURE.md` du dépôt de données.

---

## D'un toucher au dossier prêt

Sur une offre « À voir », ou mise de côté, « Je postule » passe l'offre à
l'état « Je postule » et lance aussitôt la préparation. Sur la fiche d'une
offre « Je postule » sans dossier, « Préparer ma candidature » la reprend, et
« Je l'ai envoyée » dit une candidature faite sans dossier, par un formulaire
en ligne. Une préparation laissée en route attend dans « À finir », marquée
« Dossier à préparer ».

Pendant le travail, le bouton se désactive et compte les secondes
(« Préparation… 12 s ») : un double toucher ne lance rien deux fois.

La préparation enchaîne seule ce qui peut l'être. Elle ne s'arrête que sur
l'une de ces étapes.

**Le texte de l'annonce.** Une annonce reçue en extrait (moins de 400
caractères, ou marquée données partielles) se lit d'abord toute seule, quand
la source l'autorise et que la cadence des lectures le permet. Sinon, l'écran
dit pourquoi, et propose « Ouvrir l'annonce › », une zone où coller le texte,
puis « Préparer avec ce texte ». Un texte collé est enregistré avant toute
génération : un échec ensuite ne le perd pas. Un texte complet déjà enregistré,
collé ou lu, n'est plus un extrait, même court.

Quand le texte ne se copie pas (au téléphone, une annonce LinkedIn qui s'ouvre
dans son application), « Générer avec l'extrait » mène quand même au dossier.
La lettre sera plus générique.

**L'information trop mince.** La complétude reste sous le seuil (voir plus
bas). L'écran montre le score, le seuil et les manques les plus lourds, trois
au plus, chacun avec le geste qui le comble. « Coller le texte de l'annonce »
ramène à l'étape du texte ; « Générer quand même » passe outre.

**L'échec.** La génération a échoué : l'écran en dit la cause. L'offre reste
« Je postule », un texte collé reste enregistré, et « Réessayer » relance la
même demande.

**Le dossier prêt.** Quand rien ne manque, ou après « Générer avec l'extrait »
ou « Générer quand même », l'écran « Dossier prêt » s'ouvre (voir plus bas).

**L'alerte éliminatoire passe toujours en premier.** Quand le texte que la
préparation enregistre révèle un critère éliminatoire, l'offre reste
« Je postule », puisque tu viens de le dire. L'alerte s'affiche au-dessus de
l'écran qui suit, quel qu'il soit.

---

## Ce que contient le dossier généré

```
2026-09-27_fret-digital-ag_testeur-logiciel/
├── lettre-de-motivation.md      ← ton gabarit, marqueurs remplis
├── cv.pdf                       ← copié du kit
├── annexe-technique.pdf         ← copié du kit
├── fiche-offre.md               ← l'offre + pourquoi elle est sortie
└── 2026-09-27_fret-digital-ag_….zip       ← l'ensemble
```

La **fiche-offre** sert à préparer l'entretien : elle reprend l'annonce telle
que collectée, et le détail du score ligne par ligne.

---

## Copier ton kit sur le serveur

En prod, le kit vit dans `/donnees/kit`, dans le même dossier protégé que la
base : le dossier des données de la prod. Sa copie est un geste depuis
PowerShell sur ton PC, une commande `scp`, puis `veille kit`, qui dit ce qui a
été reconnu : « Copier le kit en prod », dans
[`exploitation.md`](exploitation.md) (« Ce qui est propre à la console »).

Rien d'autre à faire : **le dossier est relu à chaque ouverture de la console**.
Tu peux y ajouter des pièces quand tu veux, elles apparaîtront sans
redémarrage et sans modification du code.

Tant que le kit n'a pas de lettre, la console retombe sur les gabarits
provisoires de la configuration (`gabarits/`) et **l'écrit à chaque génération** :

> *Kit de candidature provisoire : les pièces viennent de gabarits/ et non de
> ton CV maître.*

---

## Consulter tes documents depuis ton téléphone

Dans **Plus › Documents** de la console. Deux sections :

**Ton kit**, rangé par catégorie — CV, dossier de candidature, lettres,
préparation d'entretien, stratégie, annexes et certifications. Chaque pièce
affiche son contexte (*français*, *Suisse, anglais*), sa taille et sa date.

**Les dossiers générés**, un par candidature, rattachés à leur offre avec son
statut. Le paquet d'envoi est en tête, le reste du dossier est replié. Tant que l'offre est « Je postule », ses pièces d'envoi se téléchargent
aussi depuis sa fiche, par « Dossier prêt › ».

Tout est derrière ta connexion par passkey, comme le reste de la console. Aucun chemin
n'est servi sans vérification : un fichier demandé doit être *contenu* dans le
dossier autorisé, liens symboliques résolus.

> Les liens **téléchargent** plutôt qu'ils n'affichent : un PDF de CV se lit
> mal dans un onglet de téléphone. Pour un aperçu, ajoute `?apercu=true` à
> l'adresse — utile pour les fichiers `.md`, comme ta préparation d'entretien.

### Fichiers reconnus dans le kit

| Fichier | Rôle |
|---------|------|
| `lettre_atout_<atout>.md` | Lettre spécifique à un atout — ex. `lettre_atout_domaine_logistique.md` |
| `lettre_<famille>.md` | Lettre spécifique à une famille — ex. `lettre_automatisation_tests.md` |
| `lettre_fr.md` / `lettre_en.md` | Lettre par langue de l'annonce |
| `lettre.md` | Lettre par défaut |
| `*.pdf` `*.docx` `*.odt` `*.png` `*.jpg` | Pièces jointes (voir ci-dessous) |

**Choix de la lettre**, dans l'ordre : atout → famille → langue → défaut. La
langue est détectée sur le texte de l'annonce, sauf si tu l'as choisie pour cette
offre (voir « Le mot de relance »). Les clés de famille et d'atout
sont celles du `criteres.yaml` de ta configuration ; dans l'exemple, les
familles `automatisation_tests`, `test_fonctionnel`, `test_performance`,
`qualification_logicielle`, `pilotage_tests`, `recette_donnees` et
`developpement_outillage`.

### Pièces : les étiquettes de contexte

Un kit peut contenir un **CV français** et un **dossier suisse en anglais**. Les
deux ne doivent jamais partir ensemble.

Le mécanisme : des **étiquettes séparées par des points**, avant l'extension.
Une pièce n'est jointe que si **toutes** ses étiquettes conviennent à l'offre.

| Nom de fichier | Part avec |
|----------------|-----------|
| `annexe-technique.pdf` | **toutes** les offres — aucune étiquette |
| `cv.fr.pdf` | les offres en français |
| `cv.ch.en.pdf` | les offres **suisses** rédigées en **anglais** |
| `dossier-complet.ch.en.pdf` | idem |

Étiquettes reconnues : `fr` `en` `de` pour la langue, `ch` `suisse` `france`
pour le pays. Plus deux étiquettes spéciales :

- **`manuel`** — la pièce n'est **jamais** jointe automatiquement, mais reste
  téléchargeable depuis *Plus › Documents*.
- aucune étiquette — pièce **universelle**, jointe partout.

Les pièces écartées sont **annoncées** à la génération :

> *Offre détectée : en/ch. Pièces non jointes car destinées à un autre
> contexte : cv.fr.pdf*

### Trois CV, et lequel part

Un kit peut porter trois CV, par exemple :

| Fichier | Part avec | Photo |
|---|---|---|
| `cv.fr.pdf` | les offres en français | non |
| **`cv.en.pdf`** | les offres en anglais, **tous pays** | **non** |
| `cv.ch.en.pdf` | les offres en anglais **en Suisse** | oui |

Un CV **sans** photo n'est jamais un faux pas ; un CV **avec** photo peut en
être un — politiques anti-discrimination, analyse automatisée des
candidatures — et la photo n'est attendue qu'en Suisse et en Allemagne. D'où un
CV anglais sans photo par défaut, et la version avec photo pour la Suisse.

Attention à l'étiquette `manuel` dans ce cas : un nom sans étiquette reconnue
vaut « pièce universelle », et partirait **en plus** du bon CV.

### Quand deux pièces conviennent : la plus spécifique gagne

Pour une offre **suisse en anglais**, `cv.en.pdf` et `cv.ch.en.pdf` conviennent
tous les deux. Les joindre ensemble remettrait **deux CV dans la même
enveloppe**. La console ne garde donc qu'**une pièce par famille** — la famille
étant le nom avant la première étiquette, ici `cv` — et c'est celle qui porte
**le plus d'étiquettes** qui l'emporte :

> *Version moins spécifique non jointe : cv.en.pdf (au profit de cv.ch.en.pdf).
> Si tu préfères l'autre, télécharge-la depuis Plus › Documents.*

C'est le même principe que partout ailleurs dans ce projet — le plus spécifique
d'abord — et c'est celui qui a corrigé le choix de la lettre.

**Les trois CV restent dans le kit et téléchargeables**, quelle que soit la
règle : si un recruteur demande explicitement un CV sans photo sur une offre
suisse, ou l'inverse, tu prends l'autre dans *Plus › Documents*.

### Vérifier avant la première candidature

Sur le serveur :

```bash
docker exec veille-emploi-app-1 veille kit
```

Liste ce que contient le kit, les étiquettes détectées, et ce qui partirait
pour une offre française puis pour une offre suisse anglophone.

---

## Les marqueurs disponibles

| Marqueur | Contenu |
|----------|---------|
| `{{titre}}` | Intitulé du poste |
| `{{employeur}}` | Employeur |
| `{{lieu}}` | Lieu annoncé |
| `{{url}}` | Lien vers l'annonce |
| `{{contrat}}` | Type de contrat |
| `{{salaire}}` | Salaire publié, ou `non publie` |
| `{{famille}}` / `{{zone}}` | Clés attribuées par le scoring |
| `{{source}}` | Canal de collecte |
| `{{date}}` / `{{date_iso}}` | Date du jour |
| `{{score}}` | Score de l'offre |

Un « de » que ton gabarit écrit juste avant un marqueur s'accorde avec sa valeur :
« au poste de {{titre}} » donne « au poste d'Ingénieur tests ». C'est le seul mot
de ton gabarit que la console retouche, dans la lettre et dans la relance.

Un marqueur inconnu ou vide **reste visible** dans le fichier généré :

```
[[contrat - À COMPLÉTER]]
```

Il porte le nom de ce qui manque ; un marqueur inconnu garde le nom que ton gabarit écrit.

C'est délibéré. Une case vide se voit à la relecture ; une valeur inventée,
non. Le destinataire fait exception : sans lui, la lettre garde une formule d'appel
générique (voir « Le destinataire »).

---

## Après l'envoi

Sur « Dossier prêt », ou dans la fiche de l'offre, touche **« Je l'ai envoyée »** et choisis le canal. La console :

- date l'envoi du jour, ou du jour que tu choisis ;
- programme la **relance à 10 jours**, ou au jour que tu choisis : sa date paraît sur la ligne « Envoyée » de « Candidatures », et la relance due passe dans « À finir », sous « À faire », devant les dossiers ;
- compte ce canal dans l'entonnoir, pour que tu voies lesquels répondent.

Ces dates se changent ensuite dans la fiche, par « Changer les dates ». Une date impossible, un envoi dans le futur ou une relance avant l'envoi sont refusés.

Quand l'employeur répond, la fiche propose :

- **« Réponse d'attente »** : la relance se tait, et l'offre revient dans « À finir » au jour choisi, dix jours après par défaut ;
- **« Entretien »** : son jour et son heure se rappellent en tête d'« À finir ». Sept jours après, sans nouvelles, il y revient. Sans date, il y revient sept jours plus tard, pour la noter ; reporté, sa date s'efface par « Changer les dates » ;
- **« Refus »** ou **« Acceptée »**.

Les délais par défaut sont dans `src/veille/suivi.py`.

### Le mot de relance

« Mot de relance », dans la fiche d'une offre envoyée, remplit ton gabarit
(`relance.md`, ou `relance_en.md` pour une annonce en anglais). La console n'envoie
rien : tu relis, tu copies, tu envoies. Chaque passage à compléter a son bouton au-dessus
du texte, comme dans l'éditeur de la lettre : tu le touches, puis tu tapes par-dessus.

Quand la langue de l'annonce n'est pas reconnue, ou n'est ni le français ni
l'anglais, l'écran propose « Français » et « Anglais », puis rédige depuis le gabarit
de la langue choisie. Le choix est gardé sur l'offre, et vaut aussi pour sa lettre et
ses pièces à la prochaine génération. L'écran propose ensuite l'autre langue, pour
corriger une erreur.

---

## Le score de complétude — et pourquoi il n'est pas le score de correspondance

Deux chiffres, deux questions, **jamais mélangés** :

| | Question | Où le voir |
|---|---|---|
| **Score** | ce poste me va-t-il ? | pastille pleine, en haut à droite de la carte |
| **Dossier** *(complétude)* | en sait-on assez pour écrire une candidature qui tienne ? | l'étape « Information trop mince » de la préparation, sous le seuil |

Une offre à **110 / dossier 28** est excellente et indocumentée : elle mérite dix
minutes de recherche. Une offre à **25 / dossier 90** est parfaitement documentée
et ne t'intéresse pas. Fusionner les deux ferait disparaître exactement
l'information qui te dit **où passer ton temps**, donc aucune moyenne n'existe
nulle part — et un test le vérifie.

### Ce que la complétude mesure

| Élément | Points | Pourquoi |
|---|---:|---|
| Description complète | 35 | sans elle, une lettre ne peut être que générique |
| Fourchette de salaire | 12 | sinon tu négocies à l'aveugle |
| Ville exacte | 10 | décide si le poste est tenable au quotidien |
| Nom de l'employeur | 10 | impossible d'écrire sur eux sans lui |
| Source primaire | 10 | la version d'origine est plus complète, et donne le process |
| Télétravail / présence | 8 | le critère qui tranche le plus souvent |
| Taille et secteur | 5 | situer l'entreprise vaut mieux que parler de soi |
| Langue attendue | 5 | déterminant sur le bassin bâlois |
| Interlocuteur nommé | 5 | une lettre adressée passe mieux |

**Seuil : 55/100.** En dessous, « Préparer ma candidature » s'arrête sur
l'information trop mince et te dit **les manques les plus lourds, trois au
plus, chacun avec le geste qui le comble**. Tu peux passer outre —
« Générer quand même » — mais plus sans le savoir.

**La conséquence pratique.** Le collage du texte complet vaut 35 points à lui
seul, et c'est le seul geste qui débloque à peu près toutes les offres venues
des alertes mail, qui n'en portent qu'un extrait. Tu n'as pas à les chercher :
sur une offre mal documentée, « Je postule » lit le texte de l'annonce quand il
le peut, et te le demande sinon.

---

## Les gabarits de lettre

Un gabarit est **ta** lettre : seuls les passages qui varient deviennent des
marqueurs.

| Marqueur | Rempli par |
|---|---|
| `{{employeur}}` `{{titre}}` `{{date}}` | la console, depuis l'offre |
| `{{source_lisible}}` | le nom du site (LinkedIn, jobs.ch, l'Apec…) |
| `{{contact}}` `{{contact_civilite}}` | **toi**, pour chaque offre — la console les signale |
| `[[…]]` (ton adresse, ton téléphone) | **toi, une seule fois**, dans le gabarit |

Les `[[…]]` du gabarit ne changent pas d'une candidature à l'autre : corrige-les
une fois dans les fichiers du kit et ils ne reviendront plus. Les deux
premiers marqueurs sont de la recherche par offre — trouver le nom d'un
interlocuteur vaut mieux que de le contourner.

### Quelle lettre est choisie

Du plus spécifique au plus général : **atout**, puis **famille**, puis langue,
puis défaut. Dans l'exemple, une offre de test *dans la logistique* prend la
lettre de l'atout logistique, pas la lettre générique.

---

## Ce que « Préparer ma candidature » produit

### L'écran « Dossier prêt »

Il porte, de haut en bas :

- le titre, « Dossier prêt », seulement quand la lettre et le CV sont là et que
  rien ne reste à compléter. Sinon « Lettre à compléter (2) », et « Compléter la
  lettre (2) » ouvre l'éditeur sur le premier passage ; ou « Dossier incomplet »
  (plus bas) ;
- où en est la rédaction par Claude ;
- la lettre, telle que le PDF la met en page, sans rien déplier, ce qui reste à
  compléter en rouge. « À qui s'adresse la lettre » est en tête (voir « Le
  destinataire »). Sous chaque paragraphe que Claude a écrit, « D'où ça vient »
  déplie le passage du CV dont il est tiré, et sa variante chiffrée s'il en a une ;
- « Modifier », l'éditeur (voir plus bas), et « Réécrire », qui demande un autre
  brouillon à Claude ;
- les pièces d'envoi, une à une, chacune sous le nom qu'elle porte dans le
  zip : un formulaire en ligne, au téléphone, les demande souvent une par une,
  et doit recevoir `Camille-Exemple-CV-France.pdf`, jamais `cv.fr.pdf` ;
- « Tout en un zip », le paquet d'envoi, puis « Voir l'annonce › » ;
- « Je l'ai envoyée » ;
- « Autres actions », où « Régénérer le dossier » dit ce qu'il remplace et attend
  « Régénérer maintenant ». Il sert, par exemple, quand le texte complet de
  l'annonce est arrivé après la lettre.

En tête, l'écran dit ce qui compte avant d'envoyer. Il le relit sur le dossier à
chaque ouverture, pas seulement au passage qui génère :

- le dossier est inachevé : la dernière génération n'est pas allée au bout, et la
  lettre et le zip peuvent ne pas se correspondre ;
- le paquet d'envoi est vide, ou n'a pas de CV, ou pas de lettre. Un CV se
  reconnaît au mot `cv`, ou `curriculum`, dans le nom de sa pièce (`cv.fr.pdf`) ;
- le PDF n'a pas encore ta dernière retouche de la lettre ;
- la lettre est encore le squelette de la configuration, sans aucune de tes
  phrases ; l'avertissement part dès que tu la retouches ou l'affines ;
- la lettre porte encore des marqueurs à compléter, et combien ;
- deux pièces partent sous le même nom.

Sans CV, sans lettre, ou avec une lettre qui n'est que le squelette, l'écran
s'intitule « Dossier incomplet ». « À faire », « Candidatures » et la fiche
portent le même titre que l'écran. L'envoi reste toujours possible.

Quand il n'y a pas de lettre parce que la langue de l'annonce n'est pas
reconnue, ou n'est pas servie, l'écran le dit en une phrase, avec le CV
s'il manque aussi, et propose « Français » et « Anglais » : la langue choisie reste
sur l'offre, et le dossier se refait dans cette langue, sans les pièces d'avant.
« Régénérer le dossier » propose ensuite l'autre, pour corriger une erreur.

Un paquet d'envoi absent ou illisible (un dossier ancien, un zip tronqué) ne
donne aucune pièce. L'écran le dit, et « Régénérer le dossier » prend la place
de « Tout en un zip ».

À qui la lettre est adressée se lit dans la note que la console laisse dans le
dossier, `lettre.destinataire.json`. Un destinataire enregistré depuis, dans le
détail de l'offre, n'est pas dans la lettre : l'écran le dit en tête, et « Mettre
dans la lettre » l'y met. La note ne part jamais : ni pièce, ni zip, ni
*Plus › Documents*. Un dossier sans note, généré avant le lot 2 de l'ADR-0003 ou
laissé par une génération en échec, ne dit rien d'un écart.

Sur la fiche d'une offre « Je postule » qui a déjà son dossier,
« Dossier prêt › », ou le titre qu'il porte alors, ouvre cet écran sans rien
générer.

### Deux paquets, et c'est le point important

| Paquet | Contenu | Pour qui |
|---|---|---|
| `<nom_fichier>-candidature.zip` | `<nom_fichier>-Lettre-de-motivation.pdf`, `<nom_fichier>-CV.pdf`, `<nom_fichier>-Dossier-technique.pdf` | **le recruteur** |
| `…-DOSSIER-COMPLET.zip` | tout, dont `fiche-offre.md` | **toi** |

`<nom_fichier>` est `profil.nom_fichier` du fichier de critères (dans l'exemple,
`Camille-Exemple`), et `Candidature` sans lui ([CRITERES.md](CRITERES.md)).

`fiche-offre.md` contient ton score, l'explication ligne à ligne et le texte
brut de l'annonce : c'est ta note de préparation d'entretien. **Elle ne part
jamais.** « Tout en un zip » sert le paquet d'envoi ; le dossier complet se
demande explicitement, dans *Plus › Documents*.

Les paquets d'une génération précédente sont **supprimés** à chaque
régénération : un paquet périmé qui traîne est un paquet qui peut partir.

### Modifier la lettre

« Modifier », sous la lettre, ouvre les paragraphes que le PDF
montre, chacun dans sa zone, sans les notes du gabarit. C'est toi qui écris : la
console n'y ajoute rien.

- Une ligne vide commence un nouveau paragraphe ; un paragraphe vidé disparaît.
- Sous le paragraphe touché : « Monter », « Descendre », « Ajouter », « Enlever ».
  « Remettre » rend un paragraphe enlevé.
- « À compléter », en bas de l'écran, sélectionne le passage suivant :
  tu tapes par-dessus, puis tu touches de nouveau. Il dit combien il en reste.
- Un paragraphe tout en gras, comme l'objet, se montre en gras, sans ses étoiles.
- « Enregistrer » écrit la lettre, puis refait le PDF, le zip d'envoi et le
  dossier complet, et revient à « Dossier prêt ».
- Un texte pas encore enregistré se garde sur l'appareil : fermer l'écran ou
  l'application ne le perd pas, et l'éditeur le reprend, en le disant.
  « Dossier prêt » avertit que le PDF et le zip ne l'ont pas encore.
- Si la lettre du dossier a changé pendant que tu écrivais, « Enregistrer » ne la
  remplace pas d'emblée : l'éditeur le dit et garde ton texte. Enregistre de
  nouveau pour garder le tien, ou repars de la lettre enregistrée.

La lettre remplacée reste dans l'historique du dossier, notes du gabarit
comprises. « Versions d'avant », au bas de l'éditeur, les montre, la plus
récente d'abord. « Reprendre cette version » la met dans l'éditeur, et rien ne
s'écrit avant « Enregistrer », qui en fait une version de plus. Si tu avais un
texte pas enregistré, il est gardé à part jusque-là : « Retrouver mon texte » le
rend. Si le PDF ne peut pas être refait, ton texte est gardé, et « Dossier prêt »
le dit jusqu'à ce qu'il le soit : enregistre de nouveau.

Rien de ce que dit le texte n'empêche d'enregistrer. « Dossier prêt » avertit
d'une lettre vide, d'une affirmation que ta configuration interdit
(`affirmations_refusees`), et d'une phrase que le PDF prendrait pour une note
interne, comme « ne pas envoyer » : il s'arrêterait là, sans la suite.

**Régénérer refait la lettre sans tes retouches**, et « Réécrire » la remplace par
un autre brouillon : l'écran le dit avant, et attend ta confirmation. Changer de
destinataire garde tout le reste.

Une candidature envoyée ne se retouche plus.

### Régénérer sans rien perdre

La lettre que « Régénérer le dossier » remplace ne se perd pas : avant de régénérer, la console range la lettre en place, affinée ou non,
dans l'historique du dossier (`lettre.historique/`), sous l'étiquette
`avant-regeneration`.

Un autre jour, la régénération crée un nouveau dossier daté. L'historique de
l'ancien y est copié, si le nouveau n'en a pas déjà un, et l'ancien dossier
reste sur le disque. Une régénération en échec ne perd rien non plus : la
lettre remplacée est déjà dans l'historique, et l'offre garde son dossier.
Mais le même jour, elle peut le laisser à moitié refait : la lettre, et son
PDF, déjà neufs, le zip encore l'ancien, ou supprimé. L'écran d'échec le dit :
réessaie avant d'envoyer. « Dossier prêt » le redit à chaque ouverture, jusqu'à
une génération réussie : un fichier du dossier, `generation.en-cours`, posé au
début de la génération, n'est retiré qu'à la fin. Un autre jour, l'ancien
dossier, que l'offre garde, le dit aussi. La note du destinataire part
dès le début de la génération, et ne revient qu'à la fin d'une génération
complète.

### La lettre est assemblée à partir de l'annonce

Le scoring relève, dans l'annonce, les termes exacts qui comptent. La lettre les
reprend **mot pour mot**, juste après le paragraphe qui nomme le poste :

> *Your advertisement mentions wcag, warehouse management and appium. That
> is precisely the ground I work on today, and what the paragraph above
> describes.*

**Rien n'est inventé.** Chaque phrase vient soit de ton gabarit, soit de
l'annonce ; les seules formulations produites sont des charnières, qui ne disent
rien de toi. Deux exigences au maximum — une lettre qui récite l'annonce se voit
autant qu'une lettre générique.

**C'est déterministe** : deux fois la même offre donne deux fois le même texte.

Si l'annonce n'a qu'un extrait, le paragraphe n'est pas écrit et la console le
dit : *« colle le texte complet, le paragraphe se construira tout seul. »* Elle
ne fabrique rien à partir de rien.

Cette lettre est le point de départ : si la console a accès à Claude, son
brouillon la remplace ensuite.

### Claude rédige le corps

Le dossier est rendu tout de suite, avec la lettre assemblée. Claude écrit
ensuite un corps propre à l'offre, en arrière-plan : fermer l'écran ou
l'application n'arrête rien. À la fin, une notification dit que la lettre est
prête, ou qu'elle n'a pas pu être rédigée, et ouvre le dossier. Le brouillon
devient la lettre ; l'écran donne le passage du CV dont vient chaque paragraphe,
et ce que l'annonce demande et que le CV ne montre pas (ADR-0005).

**Ton accord se donne une fois**, dans *Plus › Réglages › Rédaction par Claude*,
qui dit ce qui quitte le serveur, et s'y retire (ADR-0007). Il est refusé par
défaut. Donné, « Je postule » lance la rédaction de lui-même. Sans lui, rien ne
part seul : « Rédiger avec Claude », sous la lettre, dit ce qui part et attend ta
confirmation, pour ce dossier seulement.

- **Les faits viennent du CV seul.** Les lettres types du kit ne donnent que la
  voix.
- **Aucun chiffre sur toi** : ni quantité, ni durée, ni date. Ceux du CV
  vieillissent, et rien ne dit à la console qu'ils sont encore vrais. Tu peux en
  ajouter en modifiant la lettre.
- **Un brouillon est contrôlé avant d'être montré** : un passage introuvable, un
  nombre ou un nom absent du CV et de l'annonce, une affirmation de
  `affirmations_refusees`, ou une phrase que la seconde lecture ne trouve pas
  prouvée le font refuser. Il est repris une fois ; refusé encore, la lettre
  assemblée reste, avec les raisons. Un brouillon trop long est repris de même,
  puis accepté jusqu'à 450 mots.
- **La langue est relue à part.** Un second lecteur, qui n'a que la lettre, relève
  ce qui sonne faux : une tournure de CV, une phrase qui récite l'annonce. Le
  brouillon est repris une fois de plus ; si cette reprise est refusée, celui
  d'avant reste.
- **Ce qui change avec le corps** : la date, qui devient celle du jour ; l'objet, qui prend l'intitulé de l'annonce ;
  le nom et l'adresse que l'annonce donne, là où tu n'en as pas saisi ; la liste
  des pièces jointes du gabarit, qui part. Le nom et l'adresse trouvés s'enregistrent
  sur l'offre : le champ en tête de la lettre les montre, et les corrige.
- **Ta lettre n'est jamais remplacée** si tu l'as changée entre-temps : le
  brouillon attend à côté, et tu choisis. L'ancienne reste dans l'historique.

**Tes chiffres.** La lettre n'en donne aucun sur toi, parce qu'un CV vieillit.
Dans *Plus › Réglages › Mes chiffres*, tu tiens la liste de ceux que tu
confirmes : un résultat terminé se confirme une fois, un chiffre qui évolue tous
les trois mois. Quand l'un d'eux sert un paragraphe, « Dossier prêt » en montre
une variante sous lui, dans « D'où ça vient » : « Prendre avec mes chiffres » l'échange dans la
lettre, « Revenir sans chiffres » la rend. Un chiffre absent de la liste, ou à
revoir, n'est jamais proposé, même s'il l'était à la rédaction. S'il est déjà
dans la lettre, « Dossier prêt » te le signale.

Le texte du CV, les lettres types, tes chiffres confirmés et l'annonce sont envoyés à Anthropic. L'accès
demande `ANTHROPIC_API_KEY` (`docs/exploitation.md`) ; sans elle, rien ne part, et
l'écran le dit. Quand
les crédits de l'API sont épuisés, il le dit aussi, et la lettre en place reste.

### Le PDF

Rendu par WeasyPrint, installé **dans le venv du projet** — aucun paquet
système, la règle d'isolation tient. Les marqueurs non remplis sont
**surlignés en rouge** dans le PDF : impossible d'envoyer un
`[[contrat - À COMPLÉTER]]` sans le voir. Une lettre qui déborde de
quelques lignes se resserre un peu pour tenir sur une page ; beaucoup trop longue,
elle garde sa mise en page normale, sur deux.

### La phrase du CV

Pour `[[tailor per application]]`, la console **propose** une phrase construite
à partir de la famille et des atouts déjà attribués : `familles.<f>.formule_cv`
et `atouts.<a>.formule` du fichier de critères. Avec l'exemple, pour une offre
d'automatisation qui demande de l'accessibilité :

> *with a particular interest in test automation for web and mobile
> applications and APIs and digital accessibility testing (WCAG)*

Elle est proposée, **jamais appliquée**, et jamais dans le CV maître. Un CV qui
se réécrit tout seul est un CV que tu ne peux plus défendre en entretien.

---

## Quelle règle choisit les termes cités

Le paragraphe assemblé cite **au plus trois termes**, et seulement ceux qui
figurent dans le **corps** de l'annonce — pas dans son intitulé. Citer un mot du
titre montre qu'on a lu le titre ; citer une exigence enfouie dans la
description montre qu'on a lu l'annonce.

Parmi ceux-là, on garde **les plus rares**, et la rareté se **mesure** sur les
descriptions complètes de ta propre base : le terme cité par le moins
d'annonces passe en premier, et un terme présent dans une annonce sur cinq
n'est jamais retenu.

Un terme rare prouve la lecture ; un terme courant ne prouve rien. Si la base
est indisponible, on retombe sur la longueur du terme — « warehouse
management » est plus spécifique que « wms ».

---

## Le destinataire — mémorisé, jamais obligatoire

Quatre champs : **nom du recruteur**, **formule d'appel**, **adresse de
l'entreprise**, et **référence de l'annonce**, que la console propose quand
elle la trouve dans le texte. Ils sont **enregistrés sur l'offre** : chercher
un nom de recruteur prend cinq minutes, ça ne se perd pas à la régénération
suivante.

**Le destinataire n'est jamais demandé avant le dossier.** « À qui s'adresse la
lettre », en tête de la lettre, prend le nom comme tu l'écrirais : « Mme Durand »,
« M. Jean Petit », ou un nom seul. « Mettre dans la lettre » le pose dans
l'en-tête, dans la formule d'appel et dans la formule de politesse, puis refait le
PDF. Rien d'autre ne bouge, ni tes retouches ni le texte de Claude, et la lettre
d'avant reste dans l'historique. La console ne devine pas une civilité : en
français, un nom seul va dans l'en-tête, et la formule d'appel reste générique.

Quand une retouche attend d'être enregistrée, le nom s'y met, et l'éditeur s'ouvre
sur chaque passage changé, avant et après : rien ne s'écrit avant que tu aies
enregistré. Un mot qui peut être autre chose que le destinataire reste comme il
est : « Madame, Monsieur », ou un prénom dans « la Rose des Vents ». Si la console
ne reconnaît pas la formule d'appel de ta lettre, elle le dit, et tu écris le nom
avec « Modifier ». Pendant que Claude rédige, le champ attend.

L'adresse et la référence se saisissent dans le détail de l'offre, où
« Enregistrer » ne touche pas la lettre : « Dossier prêt » dit l'écart, et « Mettre
dans la lettre » le règle.

Ils ne sont **jamais obligatoires**. Il existe des offres où le nom n'est nulle
part, et imposer la saisie transformerait une aide en obstacle. Sans nom, la
lettre garde « Madame, Monsieur, » ou « Dear Hiring Team, » ; sans adresse, la
ligne disparaît, comme la mention de la référence. Rien n'est en rouge pour eux.

---

## L'affinement — hors de l'écran depuis l'ADR-0007

« Dossier prêt » ne le propose plus : « Modifier » et « Réécrire » en tiennent lieu
(ADR-0007). Ses routes restent, et « Prendre le brouillon de Claude » passe par l'une
d'elles. Ce qui suit les décrit.

### Ce qu'il réutilise

L'affinement **n'utilise aucune clé d'API** : il s'authentifie par le jeton de
Claude Code (`CLAUDE_CODE_OAUTH_TOKEN`, rendu par `claude setup-token`, dans
l'environnement de la console du poste, ou dans le fichier que désigne
`VEILLE_ENV`), et réutilise une installation existante du SDK Agent, que
désigne `VEILLE_SDK_AGENT`. Sans identifiants, il se dit indisponible, avec
sa raison. Il n'est pas dans l'image (`docs/exploitation.md`).

**Conséquence : aucune clé à créer, aucune ligne de facturation nouvelle.**

### Ce qu'il a le droit de toucher

Les **transitions**, le **ton**, la **longueur**. Rien d'autre.

### Ce qu'un contrôle refuse

| Refus | Pourquoi |
|---|---|
| chiffre inventé | « 40 scénarios » ne devient pas « 400 » |
| date inventée | |
| sigle, outil ou certification ajouté | le cas le plus dangereux |
| survente (`expert`, `extensive experience`, `proven track record`) | « je n'ai encore mené aucune équipe » ne devient jamais une affirmation |
| marqueur `[[…]]` supprimé | ils signalent ce qu'il doit compléter |
| texte amputé de plus de moitié | |

Un résultat hors bornes **n'est jamais appliqué** : la version assemblée reste
en place et les refus sont affichés nommément.

### La réversibilité

`lettre-de-motivation.md` reste la version assemblée tant qu'il n'a pas validé.
S'il garde la proposition, l'assemblée est conservée sous
`lettre-assemblee.md` : le retour arrière reste possible **après coup**.

« Revenir à la version assemblée » rend la lettre de la dernière génération,
même après une régénération ou plusieurs affinements : chaque génération range
sa lettre dans l'historique, sous l'étiquette `assemblee`. Pour un dossier
régénéré avant que ce soit le cas, le texte rendu peut dater d'avant la
régénération : la note du destinataire part alors, et « Dossier prêt »
n'affirme plus à qui la lettre est adressée. Et si deux affinements y avaient
déjà été gardés, le texte rendu peut être le premier affinement.

> Une lettre qu'il ne reconnaît pas est une lettre qu'il ne défendra pas en
> entretien. C'est le critère qui prime sur la qualité du texte.
