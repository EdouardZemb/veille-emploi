# ADR-0005 — La lettre : Claude en rédige le corps depuis le CV, et la personne valide

- **Statut** : accepté le 2026-12-28 dans son principe (« Claude rédige, tu valides »), et le même jour
  pour l'accès à Claude (§ 4 de la décision). Complété par l'ADR-0007 : l'accord se donne une fois,
  et la rédaction ne suit la génération qu'avec lui
- **Contexte amont** : le retour d'usage du 2026-12-28 : la lettre générée ne part jamais sans une
  reprise pénible ; ADR-0003 (« Dossier prêt ») ; `docs/LIMITES.md`, § 5, que cette décision change

## Contexte

`dossier.generer` remplit un gabarit et y pose une phrase qui cite l'annonce. Le corps est donc le
même pour toutes les offres d'une famille, quelle que soit l'annonce. Trois effets se voient à
chaque candidature : la lettre ne répond pas à ce que l'offre demande ; son objet et ses pièces
jointes, figés dans le gabarit, peuvent être faux pour elle ; sans gabarit propre à la famille, il ne
reste qu'un squelette. L'affinement ne rattrape rien : il ne touche qu'aux transitions, et n'est pas
dans l'image.

## Options

- **A. De meilleurs gabarits.** Rien ne sort du serveur, et chaque phrase est de la main de la
  personne. Mais un gabarit ne lit pas l'annonce, et il en faut un par famille et par langue.
- **B. Claude rédige tout, la lettre part telle quelle.** Le moins de gestes, et personne ne relit
  ce qu'un recruteur demandera de défendre.
- **C. Claude rédige le corps, la personne valide.** Un brouillon propre à l'offre, contrôlé avant
  d'être montré, avec la preuve de chaque paragraphe. Le CV et l'annonce sont envoyés à Anthropic.

## Décision

**L'option C.** Le code est dans `src/veille/redaction.py`.

1. **Les faits viennent du CV, et de lui seul.** Une lettre type écrite pour convaincre dit
   volontiers un peu plus que le CV : elle donne la voix, jamais une preuve.
   Par défaut, la lettre ne donne **aucun chiffre sur la personne** : un CV vieillit, et rien ne dit
   que ses chiffres sont encore vrais. Le contrôle refuse un nombre que l'annonce ne porte pas.
   Un paragraphe peut avoir une **variante chiffrée**, que la personne prend ou non. Elle ne puise que
   dans une liste tenue dans Réglages, où chaque chiffre a la date de sa confirmation : un résultat
   figé vaut pour toujours, un chiffre qui évolue trois mois (`src/veille/chiffres.py`). Tout
   nombre qu'elle ajoute vient de cette liste, jamais de l'annonce ni du CV, et la confirmation se
   relit quand on la propose et quand on la prend. Une variante fautive disparaît sans faire refuser
   le brouillon.
2. **Trois gardes, dans cet ordre.** Chaque paragraphe cite mot pour mot le passage du CV dont il est
   tiré. Un contrôle sans modèle refuse un sigle ou un nom absent du CV et de l'annonce,
   la survente, et les `affirmations_refusees` de la configuration. Une seconde lecture par le modèle
   cherche ce que le CV ne prouve pas. Un brouillon refusé est repris une fois ; refusé encore, la
   lettre assemblée reste, et l'écran dit pourquoi.
   La langue se relit à part, après les gardes : un lecteur qui n'a que la lettre relève ce qui sonne
   faux, et le brouillon est repris une fois. Cette relecture ne refuse jamais une lettre juste.
3. **La rédaction suit la génération, en arrière-plan.** Le dossier est rendu tout de suite, avec la
   lettre assemblée. Le brouillon la remplace s'il passe, et elle reste dans l'historique
   (invariant 4). Une lettre modifiée entre-temps n'est jamais remplacée : le brouillon attend à côté.
   L'objet et le destinataire viennent de l'annonce, et la liste des pièces jointes du gabarit part.
4. **L'accès passe par une clé d'API**, `ANTHROPIC_API_KEY`, et la bibliothèque `anthropic`. Un
   abonnement Claude passerait par le SDK Agent, dont le programme pèse plus de 300 Mo, et dont la
   documentation demande une clé d'API pour un service. La clé est celle d'une organisation dont les
   crédits mensuels sont inclus dans un abonnement, sans recharge automatique : épuisés, ils arrêtent
   la rédaction au lieu de coûter. L'écran le dit, et la lettre en place reste. Sans clé, rien ne
   part, et l'écran le dit aussi.

## Conséquences

- Le texte du CV, les lettres types, les chiffres confirmés et l'annonce quittent le serveur à chaque rédaction. L'écran le
  dit. Le modèle retenu demande à Anthropic de les garder trente jours.
- Chaque lettre consomme les crédits du compte de la clé. Un solde vide se reconnaît en partie au
  texte de l'erreur, faute de code : si ce texte change, l'écran donne l'erreur générale.
- « Aucune prose inventée » devient « aucun fait inventé » : un texte écrit par un modèle peut
  partir, relu, si chaque fait vient du CV.
- La bibliothèque pèse près de 90 Mo en mémoire : elle n'est chargée qu'à la première rédaction.
- Le staging et la prod ont chacun leur clé. Celle du staging vient d'abord, pour l'essai ; celle de
  la prod n'entre dans `prod.cles` qu'une fois l'essai concluant. Le staging porte donc un
  secret réel, ce que l'ADR-0002 (§ 9) excluait : l'essai demande de vrais appels, et il n'y part que
  le CV et les offres factices.

### Difficile à changer

- L'habitude de relire au lieu d'écrire. Si les gardes se relâchent, c'est elle qui coûte.

## Confirmation

`tests/test_redaction.py`, sans appel réseau : chaque garde, la reprise, la pose dans le dossier, et
ce qui empêche de remplacer une lettre modifiée. Aucun test ne juge la qualité d'une lettre : c'est
la personne qui signe.

## Révision

- Si la seconde lecture refuse plus d'un brouillon sur trois, ses consignes sont à revoir.
- Si les lettres partent encore après une longue reprise, l'option C ne sert pas son but.
