# L'essentiel de la méthode

Ce fichier est **géré par le modèle**, comme `docs/modele/methode.md`, la méthode complète : on ne
les modifie pas dans le projet. `CLAUDE.md` importe ce fichier seul ; la méthode se lit à la
demande, la section que nomme « Quand lire quoi », à l'étape qui la demande.

## Les invariants communs

Ils s'ajoutent à ceux du projet.

1. Aucun secret ne passe par la conversation. Les étapes 👤 le disent.
2. Aucune donnée personnelle réelle dans le dépôt ni dans les tests ; dans le staging non plus,
   sauf si le projet déclare `STAGING_CONFIG=montee` (M-0006, § 5). Le jeu de données factice est
   **écrit**, pas dérivé de données réelles (M-0001).
3. Personne n'écrit sur le serveur après son amorçage : tout y arrive par git. Une session y lit,
   elle n'y écrit jamais. Seule exception : les gestes 👤 écrits à l'avance, qu'Edouard lance
   lui-même. Ce sont les gestes 👤 de `docs/exploitation.md` (la mise en service, et les secours :
   restaurer, revenir en arrière, arrêter), et ceux qu'un plan de lot écrit pour une migration.
4. Cible `serveur` : une migration, `compose.yml` et les `env/*.env` doivent laisser fonctionner
   l'image précédente. On ajoute avant d'enlever, et une variable nouvelle ne devient obligatoire
   qu'une version plus tard.
5. Un fichier géré par le modèle ne se modifie pas dans le projet : on corrige le modèle.

## Ce qu'aucune porte ne garde

- Un sujet, un worktree, dans `<nom>.worktrees\<sujet>`, jamais à côté du dépôt. Dans chaque
  clone et chaque worktree, `git config core.hooksPath .githooks` : sans lui, aucun hook ne tourne.
- `git add` par chemins explicites, jamais `git add .` ni `git add -A`. Les messages de commit en
  français. Fusion par squash.
- Le test d'abord : il est écrit, il échoue, puis le code le fait passer. Un test qui garde une
  valeur est éprouvé par un mutant : la valeur changée le fait échouer. Un contrôle qui dépend du
  comportement d'un outil a un test sur le cas limite que cet outil traite autrement.
- « Fini » : tests verts, CI verte, `CLAUDE.md` et ADR à jour, déployé, vérifié là où
  l'application sert (sur un téléphone Android pour une application mobile).
- Ne jamais relancer `texte-pr` : une relance relit le titre et le corps d'origine. Pour relire le
  texte d'une PR, on retouche son titre ou son corps.
- Les chemins gérés (`.githooks/`, `scripts/modele/`, `docs/modele/`, `.github/modele/`,
  `.github/workflows/modele-*.yml`, `.claude/skills/consigner/`) restent exclus des formateurs et
  des linters du projet.
- Un conflit de `copier update` dans un fichier géré se résout en faveur du modèle.
- Un constat de l'historique ne s'accepte dans `.github/constats-acceptes.txt` qu'avec Edouard, qui
  relit cette liste.
- La mutation des tests du domaine et le test d'isolation des chemins de données sont des
  obligations du projet, avec l'outil de sa stack.
- Les questions à Edouard partent en un seul bloc, numérotées, chacune avec sa réponse par défaut.

## Ce que les portes gardent

Leur refus dit quoi corriger. Un refus se corrige, il ne se contourne jamais : ni `--no-verify`,
ni `core.hooksPath` modifié.

- Les hooks git : la confidentialité de ce qui est indexé (`pre-commit`) ; le format Conventional
  Commits, l'en-tête à 100 caractères au plus (`commit-msg`) ; aucun envoi sur la branche
  principale (`pre-push`).
- Le garde de Claude : ni envoi ni force-push vers la branche principale ; ni étiquette ni
  publication, qui sont à Edouard ; aucune fusion avant que tout soit vert, ni en mode `edouard`.
  On fusionne par `gh pr merge <n>`, depuis le clone, sans `cd`. Un texte qui cite une commande
  refusée passe par un fichier : `git commit -F`, `gh pr create --body-file`.
- La CI : la confidentialité, les commits, les plans de `.claude/plans/`, la documentation de la
  racine, et la mémoire de `CLAUDE.md` (lui, `.claude/CLAUDE.md`, `.claude/rules/` et ce qu'ils
  importent) dans un budget en octets : elle avertit, puis refusera. Le workflow `texte-pr` relit
  le texte de chaque PR, ses écarts à la spec et sa tête relue.
- Au démarrage d'une session, le hook `SessionStart` dit ce qui est rouge sur GitHub et ce que la
  documentation signale.

## Quand lire quoi

Dans `docs/modele/methode.md`, avant de :

- ouvrir un lot, le mener, le clore : « Le cycle d'un lot », puis « Le registre » ;
- écrire un plan, le revoir, l'exécuter : « Les outils », dont « Les quatre sections d'un plan »,
  « Un lot en tranches », « La clôture d'un plan » et « La revue du plan », et, s'il touche
  plusieurs dépôts, « Le garde ne fusionne que dans le dépôt de la session » ;
- ouvrir une PR : « Le texte de la PR », dont « Éprouver le texte avant d'ouvrir la PR » ;
- fusionner : « Qui fusionne : la réponse `fusion` » et « Le garde ne fusionne que dans le dépôt
  de la session » ;
- étiqueter ou publier : « Les étiquettes et les publications sont à Edouard » ;
- comprendre le refus d'un hook, du garde ou de la CI : « Les garde-fous » ;
- toucher à un dépôt de données, à la nature d'un dépôt, à son passage en public, à la chaîne de
  déploiement ou au staging : « Dépôt de code, dépôt de données », et les paragraphes qui le
  suivent dans « Les garde-fous » ;
- mettre à jour depuis le modèle, ou changer de cible : « Les fichiers gérés par le modèle » ;
- juger les garde-fous qu'une application doit avoir : « Les familles de garde-fous de
  l'écosystème ».

« Les worktrees », « Fini », « Les commits », « Les questions groupées » et « Les invariants
communs » sont dits plus haut ; leur section les détaille.

Dans `docs/modele/documentation.md`, avant d'écrire le README, l'État de `CLAUDE.md` ou un ADR,
ou de retirer un texte : « Le README », « L'« État » et le journal », « Les ADR », « Retirer un
texte » ; pour répondre à l'avertissement de la mémoire : « La mémoire de CLAUDE.md (avertit en
CI) ».
