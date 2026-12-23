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
3. Le seuil est celui d'`ancrage` : 10 lignes et 50 jetons, sans tolérance. Sur 43 000 lignes,
   jscpd trouve 5 copies le 23/12/2026 ; une sixième, cachée par l'une d'elles, paraît une fois
   celle-ci retirée. Aucune liste d'exceptions n'est nécessaire.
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

- jscpd — le seuil exact : 9 lignes communes passent, 10 sont refusées — `test_un_bloc_commun_de_neuf_lignes_passe` et `test_une_copie_de_dix_lignes_est_refusee`
- jscpd — sans fichier à lire, il rend 0 par défaut ; `--fail-on-empty` le fait échouer — `test_un_controle_qui_n_a_rien_lu_echoue`
- jscpd — une copie encadrée par `jscpd:ignore-start` et `jscpd:ignore-end` ne compte pas — `test_une_copie_voulue_se_marque`
- npx — absent, le script rend 1 et le dit, au lieu de passer — `test_sans_npx_le_controle_echoue`

## Effets cherchés

- Une copie de 10 lignes ou plus est refusée — toute PR, le job `verifier` — l'étape « Chercher les copies (jscpd) » lue dans le journal de la PR du code
- Le contrôle se lance sur le poste — Windows, où npx est un `.cmd` — `python scripts/copies.py` lancé sur le poste, code 0
- Les trois lecteurs d'alertes partagent deux aides de `base.py` — la collecte des courriels, en prod — `tests/test_parsers.py` passe sans être modifié
- Les suites sans urgence vont dans l'issue « Au prochain passage » — le `CLAUDE.md`, lu par chaque session — la règle écrite dans « Ce qui fait foi »

## Revues

- La revue du code : Tâche 3
- La revue finale et la relecture de ses corrections : Tâche 4

### Tâche 1 : le contrôle et ses tests

`tests/test_copies.py` d'abord, puis `scripts/copies.py`. Le seuil changé à 9, puis à 11, doit
faire échouer un test. Vérification : `python -m pytest -q tests/test_copies.py`.

### Tâche 2 : retirer les copies, puis brancher la CI

- `liens_d_annonces` et `lire_le_bloc` dans `parsers/base.py`, pour les lecteurs Indeed, jobs.ch et
  générique. `base.py` garde ses fins de ligne CRLF (invariant 7).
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
