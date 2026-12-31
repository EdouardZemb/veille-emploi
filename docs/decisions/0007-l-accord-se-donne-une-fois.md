# ADR-0007 — L'accord pour la rédaction se donne une fois, et le dossier se lit d'un coup

- **Statut** : accepté le 2026-12-31 (`veille-emploi#114`)
- **Contexte amont** : l'ADR-0005, que celui-ci complète ; l'ADR-0003, § 5 (« Dossier prêt ») ; les
  mesures sont dans `EdouardZemb/veille-emploi-donnees#72`

## Contexte

La rédaction envoie le CV à Anthropic. L'ADR-0005 la lançait à chaque génération dès que la console
avait une clé : la clé du serveur valait accord. Rien ne disait que la lettre était prête, donc il
fallait rester devant l'écran, ou y revenir. Et cet écran donnait la lettre à lire deux fois, le
brouillon et ses preuves d'un côté, la lettre de l'autre, sous cinq commandes qui la changent. Il
s'intitulait « Dossier prêt » alors que le PDF avait encore des passages en rouge, le plus souvent
pour un destinataire que l'annonce ne nomme pas.

## Options

- **A. Demander l'accord à chaque dossier.** Le plus prudent. Mais c'est la même question, avec la
  même réponse, à chaque candidature, et la rédaction attend un geste de plus.
- **B. La clé du serveur vaut accord.** Aucun geste. Mais poser une clé ne dit pas ce qui part, et
  retirer l'accord demanderait d'aller sur le serveur.
- **C. Un accord donné une fois, dans Réglages.** Il dit ce qui part, garde sa date, et se retire du
  même endroit.

## Décision

**L'option C.**

1. **L'accord est refusé par défaut.** Donné, « Je postule » lance la rédaction dès le dossier
   généré. Sans lui, rien ne part seul : « Rédiger avec Claude » reste, dit ce qui part, et se
   confirme pour ce dossier. L'accord vit en base (`reglages`, `accord_redaction`). Le retirer
   n'interrompt pas une rédaction déjà partie.
2. **Une notification dit la fin**, réussie ou non, et ouvre le dossier (`/?dossier=<id>`). Elle ne
   donne pas la raison d'un refus, que l'écran dit en une phrase. Pas de repli par mail : le
   dossier attend dans « À finir ».
3. **Une seule lecture.** L'écran montre la lettre, avec l'origine de chaque paragraphe repliée sous
   lui. Un paragraphe retouché n'en a plus : il n'est plus celui de Claude. Deux commandes changent la
   lettre, « Modifier » et « Réécrire ». L'affinement quitte l'écran.
4. **Le destinataire n'est jamais un manque.** Sans nom, la lettre garde une formule d'appel
   générique, et rien n'est en rouge pour lui (`src/veille/destinataire.py`). Un nom se met à ses
   places connues, sans régénérer. Celui que l'annonce donne s'enregistre sur l'offre, sauf si la
   personne en a déjà choisi un.
5. **Le titre dit vrai.** « Dossier prêt » demande un CV, une lettre et aucun passage à compléter.
   Le même titre sert à « À finir », à « Candidatures » et à la fiche. L'envoi reste toujours possible.

## Conséquences

- La mise à jour coupe la rédaction automatique tant que l'accord n'est pas donné dans Réglages.
- Une copie de la base emporte l'accord avec elle, au staging par exemple.
- Une rédaction que le redémarrage de la console interrompt ne notifie rien : l'écran la dit
  interrompue, et propose de réessayer.
- La console ne devine pas une civilité. En français, un nom seul va dans l'en-tête, et la formule
  d'appel reste « Madame, Monsieur, ».
- Une lettre dont la console ne reconnaît pas la formule d'appel ne reçoit pas le nom : l'écran le
  dit, et la personne l'écrit.

## Confirmation

`tests/test_reglages.py` et `tests/test_redaction.py` gardent l'accord et la notification,
`tests/test_destinataire.py` et `tests/test_retouche.py` le destinataire, et
`tests_navigateur/test_parcours_candidature.py` l'écran.

## Révision

- Si ce qui part change (une autre pièce, un autre destinataire que la rédaction), l'accord donné ne
  le couvre pas : il se redemande.
