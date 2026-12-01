# M-0002 — Garde-fous et confidentialité : dépôts publics protégés par une règle, hooks locaux en renfort

- **Statut** : accepté le 2026-10-16
- **Amendé** le 2026-10-17, après la revue finale du lot 1 : dans un dépôt privé, la porte de
  confidentialité avertit sur ce qui identifie et refuse toujours les secrets (décision d'Edouard)
- **Amendé** le 2026-10-18, avec la cible `serveur` : qui fusionne se choisit par la réponse
  `fusion`, et les étiquettes et les publications sont à Edouard (décision d'Edouard)
- **Amendé** le 2026-10-27, avec le lot 8 : le `pre-commit` refuse un fichier du modèle que le
  `.gitignore` du projet masque (LE-23), et un hook `SessionStart` affiche ce qui est rouge sur
  GitHub
- **Amendé** le 2026-10-29, avec le lot 11 : la porte suit la nature du dépôt, de code ou de données (M-0006)
- **Amendé** le 2026-10-29, avec le lot 12 : dans un dépôt de code, la porte refuse aussi les
  fichiers de l'instance, lus sur leur chemin, et toute clé publique `age` ; le garde refuse l'envoi
  d'une étiquette de données (M-0006, § 3 et § 6)
- **Amendé** le 2026-11-04, avec le correctif modele-projet#94 : en cible `donnees`, la porte des
  fichiers masqués examine aussi l'instance, dont les secrets chiffrés, et son remède n'admet que ce
  qu'elle examine, par des lignes ancrées
- **Amendé** le 2026-11-06, avec le lot 14 : la CI refuse aussi la licence et la carte de la racine,
  et le hook `SessionStart` signale un gabarit resté vide que le README lie
- **Amendé** le 2026-11-22, avec le lot 20 : le hook `SessionStart` signale aussi un « État »
  trop long, et la copie ou l'issue citée du README
- **Amendé** le 2026-11-22, avec le lot 20 : la section « Confirmation »
- **Amendé** le 2026-11-30, avec le lot 22 : la CI mesure la mémoire de `CLAUDE.md` à une étape à
  elle, la dernière, et avertit au-delà du budget ; elle refusera le dépassement à la version
  suivante du modèle
- **Contexte amont** : M-0001 (les garde-fous de qualité comme condition d'entrée)

## Contexte

Un projet né du modèle doit pouvoir refuser, sans surveillance, ce qu'une session fatiguée ou un
agent trop zélé ferait : pousser sur la branche principale, envoyer un secret ou une adresse interne
dans l'historique, fusionner avec des contrôles rouges.

GitHub refuse la protection de branche sur les dépôts **privés** d'un compte gratuit (erreur HTTP
403). Edouard ne prend pas GitHub Pro. La question est donc : où poser la protection qui ne dépend
pas de la discipline de celui qui travaille ?

## Options

| Option | Verdict | Raison |
|---|---|---|
| A. Prendre GitHub Pro | Écartée | Un coût mensuel pour une protection que les dépôts publics ont gratuitement |
| B. Dépôts publics par défaut, protégés par une règle GitHub (*ruleset*) | **Retenue** | Gratuite, appliquée côté serveur, hors de portée d'une session |
| C. Hooks locaux seulement (hook git et hook Claude) | **Retenue en complément** | Seule protection d'un dépôt privé ; en plus de la règle pour un dépôt public |

## Décision

- **Les dépôts sont publics par défaut**, protégés par une règle GitHub : tout commit qui arrive sur
  la branche principale est la tête d'une PR dont les contrôles requis sont verts ; un envoi direct
  de cette tête est accepté et marque la PR fusionnée, sans squash. Côté agent, c'est le refus de
  pousser vers la branche principale par le garde qui ferme ce chemin. Ni force-push ni suppression
  de la branche principale.
- **En plus**, dans tous les cas : des hooks git (`pre-commit`, `commit-msg`, `pre-push`) et un hook
  Claude `PreToolUse` sur les outils `Bash`, `PowerShell` et `Monitor`, et sur tout outil MCP qui
  porte une commande. Le garde refuse toute modification de `core.hooksPath`, sauf la réparation
  `git config core.hooksPath .githooks`.
- Un dépôt **privé** reste possible. Il n'a alors que les hooks et la CI (le socle et `texte-pr`).
- **La porte de confidentialité est obligatoire**, dans tous les projets. Ses motifs génériques sont
  versionnés ; ses motifs privés (noms de machines, d'utilisateurs, chemins) sont gardés hors dépôt,
  sur le poste et dans un secret de la CI. Une session à distance n'a pas la liste privée : la CI
  rattrape le reste. Ce secret est posé deux fois par dépôt, comme secret Actions et comme secret Dependabot,
  car les exécutions de Dependabot ne reçoivent pas les secrets Actions.
- **La porte suit la nature du dépôt** (amendement du 2026-10-29, M-0006). Dans un dépôt de code, tout
  constat refuse. Dans un dépôt de données, la porte avertit sur ce qui identifie et refuse toujours
  les secrets (amendement du 2026-10-17, qui valait alors pour tout dépôt privé). Un dépôt de données
  peut ainsi nommer son propre serveur. Ce qui identifie (adresses privées et Tailscale, cibles SSH
  et scp, noms MagicDNS, motifs de la liste privée) s'affiche, avec son emplacement et le nom du
  motif, jamais la valeur, et ne refuse pas. Un secret (clé privée age ou PEM, jeton GitHub, JWT,
  jeton de tunnel, adresse de ping) refuse partout, au `pre-commit` comme en CI : une clé ne part
  jamais sur le dépôt distant avec un simple avertissement. gitleaks les cherche aussi, en CI, donc
  après l'envoi. Les erreurs d'usage et l'absence de la liste privée exigée refusent toujours.
- **Dans un dépôt de code, la porte suit aussi les chemins** (amendement du 2026-10-29, avec le
  lot 12, M-0006 § 3). Un dépôt de code ne porte rien de l'instance. La porte y refuse, au hook
  comme en CI, les fichiers de l'instance, lus sur leur seul chemin :
  - un fichier nommé `*.enc` ou `.sops.yaml`, et un `*.pub` dans un dossier `cles/`, à toute
    profondeur, sauf un gabarit `….jinja`, qui n'est pas le fichier qu'il rend : `.sops.yaml.jinja`
    ou `serveur.pub.jinja` ne refusent pas ;
  - un fichier dont le premier segment du chemin est `instance/`, `config/` ou `contenu/`, gabarit
    compris : `config/x.jinja` refuse, et un `src/config/` reste du code.

  Elle y refuse aussi une clé publique `age` (`age1…`), où qu'elle soit écrite. Dans un dépôt de
  données, ces fichiers sont chez eux, et ces règles ne donnent aucun constat. Le dépôt modèle
  passe sa propre porte : les clés du parc sont sorties de son arbre et sont devenues des réponses
  (`cle_serveur`, `cle_hors_ligne`), et les commits anciens qui les portent sont nommés dans son
  `.github/constats-acceptes.txt`.
- **En CI, la nature ne se lit pas dans la PR.** La visibilité réelle du dépôt
  (`github.event.repository.private`) l'emporte : un dépôt public est toujours un dépôt de code. Un
  dépôt privé prend la nature écrite sur sa branche par défaut, jamais celle de la PR, qui pourrait
  la réécrire. Une nature illisible vaut `code`.
- **Passer en public.** Un dépôt de code né après M-0006 ne demande que sa règle de protection ; son
  historique est relu chaque semaine par la porte, qui refuse tout constat absent d'une liste
  acceptée. Un dépôt d'avant M-0006 ne passe pas en public : il se scinde (M-0006, § 7). Les
  binaires de l'historique ne sont pas examinés.
- **Qui fusionne : la réponse `fusion`** (amendement du 2026-10-18), choisie à la création du
  projet. En mode `session`, la session fusionne sa PR une fois tous les contrôles verts. En mode
  `edouard`, elle ouvre la PR, attend le vert, le dit et s'arrête : le garde refuse toute fusion,
  par `gh pr merge` (`--auto` et `--admin` compris), par l'API ou par GraphQL. Le mode lui-même se
  lit sur GitHub, par l'API (`gh api`), dans le `.copier-answers.yml` de la branche principale, et
  non dans celui de la copie locale ni dans `origin/<branche>`, qu'une session peut réécrire. Tout
  ce qui est illisible vaut `edouard`. Deux entrées restent locales : le nom de la branche passée
  en `ref=` vient des réglages de la copie (`BRANCHE_PRINCIPALE`, dans
  `scripts/modele/reglages.py`, ou l'option `--branche` du garde) ; et l'option `--fusion` du
  garde, posée sur la commande du hook dans un `settings.json` de la copie, l'emporte sur cette
  lecture.
- **Les étiquettes et les publications sont à Edouard**, dans les deux modes (amendement du
  2026-10-18) : une étiquette `vX.Y.Z` met un projet `serveur` en production. Le garde refuse
  l'envoi d'une étiquette et toute écriture de publication (`gh release` en écriture, l'API
  `…/releases`) ; une session peut préparer l'étiquette en local. Une étiquette de données
  `donnees-AAAA.MM.JJ.n` met en production une configuration ou un contenu (M-0006, § 6) : le garde
  refuse son envoi de même, par `git push origin donnees-…` comme par un refspec qui la nomme
  (amendement du 2026-10-29).
- **Un fichier du modèle que le `.gitignore` du projet masque fait refuser le commit** (amendement
  du 2026-10-27). Copier écrit sur le disque un fichier géré que le `.gitignore` ignore, sans rien
  en dire : il n'entre alors dans aucun commit, et le projet n'a pas ce que le modèle lui a donné
  (LE-23). La porte `masques.py` tourne dans le `pre-commit`, avant la confidentialité, et ne
  s'applique qu'au commit qui modifie `.copier-answers.yml` : celui d'un alignement ou d'une mise à
  jour. Elle nomme chaque fichier et la règle qui le masque, et donne son remède, des exceptions au
  `.gitignore` : `!/<chemin>`, ou les lignes du plus haut dossier exclu, car git ne regarde pas dans
  un dossier exclu. En cible `donnees`, elle examine aussi `config/README.md` et
  `contenu/README.md`, et, sauf `cible_code: aucune`, l'instance : `.sops.yaml`, `env/prod.env`,
  `env/staging.env`, `cles/*.pub` et les secrets chiffrés `secrets/*.env.enc`, que la chaîne lit
  (amendement du 2026-11-04). En cible `serveur`, elle n'examine sous `deploiement/` que ce que le
  modèle y écrit, ses fichiers de premier niveau par leur nom, et l'instance et ses secrets chiffrés
  qu'à un dépôt, en nature `donnees` : un dépôt de code a les siens dans `<nom>-donnees`. Le remède
  n'admet que ce que la porte examine, toujours par des lignes ancrées : un dossier du modèle se
  lève par `!/<dossier>/` ; un dossier mixte, où un fichier local peut vivre à côté d'un fichier
  examiné, se lève, en exclut le contenu, puis n'admet que ce qu'elle y examine, et un ancêtre
  exclu, de même, suivi des lignes de ses dossiers. Sous un `.gitignore` imbriqué, ces lignes
  partent de son dossier. Ce que la porte n'examine pas reste masqué, sans refus, un semé du projet
  sous un ancêtre levé compris, que la vérification de `docs/aligner.md` voit. Sous un dossier du
  modèle, tout fichier est du modèle, sauf un dossier de secrets ou de clés imbriqué, ou un cache
  Python : un autre fichier local posé là, même un `.env`, est refusé comme fichier du modèle.
  Ailleurs, le masque d'un secret en clair ne se lève jamais. Le hook est le bon endroit : c'est le
  seul moment où le fichier manquant se voit encore, avant le commit, et il vaut pour une session
  comme pour Edouard. La vérification à la main de `docs/aligner.md` reste, la porte refuse si on
  l'oublie.
- **Un hook `SessionStart` affiche ce qui est rouge sur GitHub** (amendement du 2026-10-27). Au
  démarrage et à la reprise, `signaux.py` lit les exécutions de la branche principale, les PR
  ouvertes et les workflows désactivés, et les montre à la session. Il ne bloque jamais : il sort
  toujours 0, et un `gh` absent ou illisible ne dit rien de faux. Sur un dépôt public, n'importe
  qui écrit depuis un fork, et ce texte entrerait dans le contexte de Claude : les exécutions de PR
  (`pull_request…`) sont écartées, car elles prennent le fichier de workflow du fork, et une
  PR ou un workflow venus d'ailleurs que le dépôt s'affichent sans le texte qu'ils portent. Une PR
  d'un fork paraît ainsi sans titre ni nom de contrôle, un workflow absent de la copie, sans son
  nom. La CI du socle exige ce hook comme elle exige le garde : sans lui, un rouge passerait
  inaperçu jusqu'à la prochaine PR. Il signale aussi un gabarit resté vide que le README lie, et un
  README qui ne lie aucun document du dépôt (amendement du 2026-11-06) : personne n'ouvre une
  exécution verte, et ce hook est le seul canal qu'une session lit. Ce contrôle avertit, sans
  jamais refuser, et lit la copie sans lancer de sous-processus. Il signale encore un « État » de
  `CLAUDE.md` de plus de 40 lignes, et, dans le README, une copie qui se périme (une version, une
  heure, un arbre de fichiers, un lot au futur) ou une issue citée (amendement du 2026-11-22) : des
  recherches dans le texte, qui avertissent de même et ne lisent pas le réseau.
- **La CI refuse la licence et la carte de la racine** (amendement du 2026-11-06), par
  `scripts/modele/documentation.py`, à l'avant-dernière étape du job `confidentialite` du socle,
  déjà requis par la règle de protection. En nature `code`, `LICENSE` doit être présent et non
  vide ; la nature s'y lit comme la lit la porte, jamais dans la PR. Dans tout dépôt, chaque fichier
  `.md` de la racine, sauf `README.md`, est lié par un lien Markdown, `CLAUDE.md` depuis le README,
  un autre depuis le README ou depuis « Ce qui fait foi » de `CLAUDE.md` : un nom entre accents
  graves ne se suit pas ; `README.md` et `CLAUDE.md` doivent exister.
- **La CI mesure la mémoire de `CLAUDE.md`** (amendement du 2026-11-30), par
  `scripts/modele/documentation.py --memoire`, à la dernière étape du même job, après la licence et
  la carte : un refus de l'une la saute, la CI étant déjà rouge. La mémoire est ce que Claude Code
  charge au démarrage (`CLAUDE.md`, `.claude/CLAUDE.md`, `.claude/rules/` et ce qu'ils importent),
  pesée en octets contre un budget de 22 000 octets. Elle avertit dans cette version, sans jamais
  refuser ; elle refusera le dépassement du budget à la version suivante du modèle. Un import absent
  ou hors du dépôt avertit toujours. Le hook `SessionStart` signale la même mémoire, sans
  sous-processus.
- **Le modèle lui-même est public.** Rien de ce qu'il contient ne nomme le serveur, son utilisateur
  ou son réseau.
- **Un refus se corrige, il ne se contourne jamais.**

## Conséquences

- Un dépôt public expose son code et son historique : la porte de confidentialité n'est pas une
  option, et un secret poussé est à considérer comme compromis, même supprimé ensuite.
- Un dépôt privé est moins bien protégé qu'un dépôt public : rien ne retient un contournement des
  hooks. C'est un risque accepté : le garde de Claude est alors la seule serrure côté agent, et la
  CI (le socle et `texte-pr`) le seul filet.
- Dans un dépôt de données, la porte n'empêche plus un nom de serveur ou une adresse d'entrer dans
  l'historique : elle le signale. Elle y refuse toujours les secrets. L'historique d'un dépôt de
  données n'est donc pas prêt à être publié : il ne le sera jamais, et un dépôt d'avant M-0006 se
  scinde au lieu de passer en public (M-0006, § 7).
- Les journaux d'Actions d'un dépôt public sont publics : la porte n'y affiche jamais la valeur
  trouvée, seulement l'emplacement et le nom du motif.
- En mode `edouard`, chaque fusion attend Edouard : c'est le prix d'un dépôt dont une fusion
  touche une machine partagée. La PR qui apporte l'option `fusion` à un projet existant se fusionne
  à la main : tant que la branche principale n'a pas la réponse, le garde la lit comme `edouard`.
- Une mise en production attend toujours Edouard, quel que soit le mode : la session prépare
  l'étiquette, il l'envoie.
- **Difficile à changer** : la nature d'un dépôt, et sa visibilité une fois son historique publié.

## Confirmation

Dans le projet :

- `.githooks/pre-commit` : la porte de confidentialité et celle des fichiers masqués, avant chaque
  commit ;
- `.githooks/commit-msg` : le format et la confidentialité du message ;
- `.githooks/pre-push` : le refus d'envoyer sur la branche principale ;
- `scripts/modele/masques.py` : le refus d'un fichier du modèle que le `.gitignore` masque ;
- `scripts/modele/garde_claude.py` : le garde de Claude (envois, fusions, étiquettes, hooks) ;
- `scripts/modele/signaux.py` : le hook `SessionStart`, qui montre ce qui est rouge ;
- `.claude/settings.json` : le garde et les signaux, branchés ;
- `.github/workflows/modele-socle.yml` : la confidentialité, gitleaks et la vérification du
  branchement du garde et des signaux ;
- `.github/workflows/modele-texte-pr.yml` : le texte de la PR, écarts à la spec et tête relue ;
- `.github/workflows/modele-historique.yml` : la relecture de l'historique chaque semaine ;
- `scripts/modele/documentation.py` : la licence d'un dépôt de code, la carte de la racine, la
  mémoire de `CLAUDE.md` et les avertissements ;
- `.github/modele/ruleset-main.json` (hors cible `donnees`) : la règle de protection de la branche
  principale.

Dans `modele-projet` :

- `tests/test_hooks.py` : les hooks git ;
- `tests/test_garde_claude.py` : le garde de Claude ;
- `tests/test_signaux.py` : le hook `SessionStart` ;
- `tests/test_confidentialite.py` : la porte de confidentialité ;
- `tests/test_masques.py` : la porte des fichiers masqués ;
- `tests/test_documentation.py` : la licence, la carte de la racine et les avertissements ;
- `tests/test_memoire.py` : la mémoire de `CLAUDE.md` ;
- `tests/test_texte_pr.py` : le texte de la PR ;
- `tests/test_ci_socle.py` : le socle de la CI et la règle de protection.

## Révision

Cet ADR doit être rouvert si :

- GitHub étend la protection de branche aux dépôts privés des comptes gratuits ;
- Edouard prend un abonnement qui l'autorise ;
- un contournement des hooks est constaté dans un projet : la règle correspondante devient alors une
  porte côté serveur ;
- une fusion en mode `edouard`, une étiquette ou une publication passe sans Edouard.
