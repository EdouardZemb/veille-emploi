# ADR-0006 — La file ne montre que le récent et le vivant

- **Statut** : accepté le 2026-12-31 (`veille-emploi#113`)
- **Contexte amont** : l'ADR-0003, § 3, que celui-ci complète ; l'ADR-0004, dont une offre « Plus
  tard » échue passait en tête d'« À voir » ; les mesures sont dans
  `EdouardZemb/veille-emploi-donnees#72`

## Contexte

« À voir » triait par score seul. Les mêmes offres, bien notées et jamais décidées, restaient en
tête, et celles du jour se perdaient dessous. « À finir » proposait d'envoyer un dossier pour une
annonce que la vérification savait retirée. Et un poste vu par deux sources, sous deux graphies que
la collecte ne rapproche pas, y tenait deux lignes.

## Options

- **A. Écarter ou archiver seul ce qui est vieux.** La file se vide, mais la console décide à la
  place de la personne, et le Bilan compte des refus qu'elle n'a pas faits.
- **B. Faire baisser le score avec l'âge.** Une seule règle, mais le score dit si le poste convient,
  pas s'il est frais : son explication deviendrait fausse.
- **C. Ne changer que ce que la file montre.** L'état, le score et l'offre ne bougent pas ; la file
  se compose autrement, et ce qui en sort se retrouve en un toucher.

## Décision

**L'option C.** Les règles sont dans `src/veille/etats.py`, un module pur.

1. **Les nouvelles d'abord.** Est nouvelle une offre arrivée depuis la visite d'avant. L'ordre
   d'« À voir » est : les nouvelles, les « Plus tard » échues, puis les autres, par score. La visite
   se garde sur l'appareil, par le numéro de la dernière offre vue : une date dépendrait de deux
   horloges, et une colonne demanderait un état par appareil. Rouvrir la file à moins de deux heures
   prolonge la visite, pour qu'un geste ou un rechargement n'efface pas les marques.
2. **Trente jours sans décision, puis « Anciennes ».** Le délai part de la collecte, ou du dernier
   geste qui a remis l'offre dans la file : la colonne facultative `remise_en_file_le`, que l'image
   précédente ignore. La liste est dans le Bilan, et le pied de la file la compte. « Plus tard »
   suit sa date de reprise.
3. **« Annonce retirée » remplace le dossier.** Seulement quand la vérification l'a établi, ou que la
   personne l'a constaté. Un site qui interdit la lecture ou ne répond pas ne prouve rien. « Elle est
   encore en ligne » efface la marque ; une nouvelle preuve d'absence la remet.
   Archivée de la main de la personne, une offre « Je postule » n'attend plus de geste : elle ne
   paraît que dans « Candidatures ».
4. **Un poste, une ligne.** Une offre « À voir » ou « Je postule » se range sous la candidature du
   même poste : même employeur, sans sa forme juridique ; même intitulé, sans sa mention de genre ;
   même lieu. Un lieu absent d'un seul côté laisse deux lignes : un poste caché à tort coûte plus
   qu'une ligne de trop. Le rapprochement se calcule à la lecture, rien ne fusionne en base. Une
   candidature envoyée ne se range jamais, et rien ne se range sous une annonce retirée, puisque la
   nouvelle est peut-être la seule encore en ligne. Une retirée se range sous une vivante, sauf si
   elle porte le seul dossier du poste : sa ligne dit alors que l'annonce de ce dossier est partie.

## Conséquences

- Une offre ancienne que « Recalculer tous les scores » fait passer au-dessus du seuil, ou sort des
  mises de côté, va droit dans « Anciennes » : un critère changé ne remplit pas la file de vieilles
  annonces.
- Une offre rangée ne paraît plus dans la file ; « Candidatures » et « Toutes les offres » la
  montrent toujours.
- Un nouvel appareil, ou un navigateur vidé, ne marque aucune nouvelle à sa première visite.

## Confirmation

- `tests/test_etats.py` garde les quatre règles, et le job `mutation` y passe mutmut.
- `tests/test_parcours_api.py` garde les routes et la colonne ; `tests_navigateur/test_file_fraiche.py`
  garde l'écran.
- À reprendre si « Anciennes » se remplit d'offres que la personne remet souvent dans la file : le
  délai serait alors trop court.
