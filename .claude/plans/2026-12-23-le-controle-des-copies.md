# Le contrôle des copies, et l'issue « Au prochain passage »

**Objectif.** Refuser en CI le code recopié, tests compris, et recueillir les petites suites sans
urgence d'un lot dans une issue que chaque PR regarde (#51). Les deux habitudes viennent du dépôt
`ancrage`. L'issue du lot est #50.

**Décisions.**

1. L'outil est jscpd, comme chez `ancrage`, et non un outil propre à Python : il lit aussi le
   JavaScript, le CSS et le HTML de la console. Il se lance par `npx`, à une version exacte, sans
   `package.json` : ce dépôt n'est pas un projet Node.
2. La version et les réglages vivent dans `scripts/copies.py` seul. La CI, le poste et les tests
   passent par lui.
3. Toute copie d'au moins 10 lignes et 50 jetons est refusée, sans tolérance. jscpd compare l'écart
   entre la première et la dernière ligne : réglé à 10, il laisse passer une copie de 10 lignes qui
   finit un fichier. Il est donc réglé à 9, et refuse aussi certaines copies de 9 lignes. Sur
   43 000 lignes, il trouvait 5 copies le 23/12/2026 à 10 ; une sixième, cachée par l'une d'elles,
   et une septième, à 9, sont retirées avec elles. Aucune liste d'exceptions n'est nécessaire.
4. L'étape vit dans le job `verifier`, que `deploiement` et `image` attendent déjà : une copie
   empêche la publication de l'image, sans changer la règle de protection.

## Mécanismes annoncés

- `tests/sauts.py:19` — `SUITE_COMPLETE` — en CI, un test sauté faute de Node échoue au lieu de se
  sauter ; les tests du contrôle suivent la même règle
- `.github/workflows/ci.yml:30` — `name: verifier` — le job où l'étape s'ajoute, attendu par
  `deploiement` et `image`
- `.dockerignore:45` — `scripts` — le script du contrôle n'entre pas dans l'image
- `src/veille/collectors/parsers/base.py:115` — `def conteneur_parent` — le bloc d'une annonce, que
  les trois lecteurs lisaient chacun par la même suite d'appels

## Outils et cas limites

- jscpd — une copie de 10 lignes est refusée, suivie de code ou en fin de fichier ; 8 lignes passent — `test_une_copie_de_dix_lignes_est_refusee`, `test_une_copie_en_fin_de_fichier_est_refusee` et `test_un_bloc_commun_de_huit_lignes_passe`
- jscpd — un dossier sans fichier à lire passe, quand un autre en a ; le script le refuse — `test_un_dossier_sans_rien_a_lire_echoue`
- jscpd — une marque `jscpd:ignore-start` jamais refermée éteint le contrôle jusqu'au bout du fichier ; le script la refuse, comme une marque sans raison — `test_une_marque_mal_formee_est_refusee`
- jscpd — une copie encadrée par `jscpd:ignore-start` et `jscpd:ignore-end` ne compte pas — `test_une_copie_voulue_se_marque`
- npx — absent, le script rend 1 et le dit, au lieu de passer — `test_sans_npx_le_controle_echoue`

## Effets cherchés

- Une copie de 10 lignes ou plus est refusée — toute PR, le job `verifier` — l'étape « Chercher les copies (jscpd) » lue dans le journal de la PR du code
- Le contrôle se lance sur le poste — Windows, où npx est un `.cmd` — `python scripts/copies.py` lancé sur le poste, code 0
- Les lecteurs d'alertes partagent des aides de `base.py` — la collecte des courriels, en prod — `tests/test_parsers.py` passe sans être modifié
- Les suites sans urgence vont dans l'issue « Au prochain passage » — le `CLAUDE.md`, lu par chaque session — la règle écrite dans « Ce qui fait foi »

## Revues

- La revue du code : Tâche 3
- La revue finale et la relecture de ses corrections : Tâche 4

### Tâche 1 : le contrôle et ses tests

`tests/test_copies.py` d'abord, puis `scripts/copies.py`. Le seuil changé à 8, puis à 10, doit
faire échouer un test. Vérification : `python -m pytest -q tests/test_copies.py`.

### Tâche 2 : retirer les copies, puis brancher la CI

- Dans `parsers/base.py`, `lire_le_bloc` pour les lecteurs Indeed, jobs.ch et générique, et
  `liens_d_annonces` pour les deux premiers. `base.py` garde ses fins de ligne CRLF (invariant 7).
- `CORPS` dans `tests/test_porte.py`, commun au gabarit et à la lettre ; leurs textes ne changent pas.
- `page_au_telephone` dans `tests_navigateur/test_cibles_tactiles.py`, pour les quatre fixtures
  `telephone`.
- L'étape dans `ci.yml`, la commande et la règle « Au prochain passage » dans `CLAUDE.md`.

Vérification : `python scripts/copies.py` rend 0 ; la suite et `tests_navigateur` sont vertes.

### Tâche 3 : la revue du code

Par une autre session : le comportement des trois lecteurs, et les cas où le contrôle passerait sans
avoir tourné.

### Tâche 4 : la revue finale

Sur la tête qui part, puis la relecture des corrections.

### Tâche 5 : la clôture

Le plan est supprimé. L'« État » de `CLAUDE.md` et le journal des versions sont à jour. Le README est
relu. Les leçons du lot sont au registre. La PR porte « Closes » et le numéro de l'issue, et la ligne
« Tête relue ». Le lot ne change aucun écran : il n'y a rien à essayer au téléphone.
