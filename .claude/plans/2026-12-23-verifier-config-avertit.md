# `veille config verifier` avertit de ce qui ne sert à rien (veille-emploi#52) — plan

**Objectif :** une clé inconnue, une valeur sans effet ou un libellé privé de ses accents se dit, sans jamais bloquer un déploiement.

**Architecture :** un module neuf, `src/veille/schema_config.py`, porte la liste des clés connues de `criteres.yaml` et de `sources.yaml`, avec la forme de chaque valeur, et la règle des accents. `config.verifier_dossier` ne change pas : ce qu'il rend reste un refus. La commande imprime les avertissements après les refus, sur la sortie d'erreur.

**Spec :** l'issue `veille-emploi#52`.

**Prototype :** le code des tâches 1 et 2 a été écrit en local pendant que l'issue attendait l'accord d'Edouard. Il ne part qu'après la revue de ce plan, qui peut le changer.

## Mécanismes annoncés

- `src/veille/config.py:412` — `def verifier_dossier` — il rend les refus ; toute ligne rendue fait un code 2
- `src/veille/cli.py:827` — `config.verifier_dossier(` — son seul appelant hors des tests ; la commande rend 2 dès qu'il y a un refus
- `deploiement/lib.sh:544` — `sortie="$(docker run` — la chaîne ne capture que la sortie standard : la sortie d'erreur va au journal de l'unité, sans être jugée
- `deploiement/lib.sh:548` — `code 0` — seul le code décide de la conformité
- `scripts/modele/verifier_donnees.py:364` — `r.stdout + r.stderr` — la CI du dépôt de données capture les deux sorties, et ne les montre pas au code 0 : un avertissement ne s'y voit pas
- `src/veille/scoring.py:406` — `suisse_teletravail_complet` — une autre valeur que les trois connues n'écarte ni ne signale, en silence
- `src/veille/scoring.py:568` — `disponibles.get(ch, "")` — un champ d'atout inconnu se lit comme vide ; le contrat s'y nomme `contrat`
- `src/veille/scoring.py:740` — `getattr(offre, nom, "")` — un champ d'éliminatoire est un attribut de l'offre ; le contrat s'y nomme `type_contrat`
- `src/veille/collectors/france_travail.py:206` — `k not in ("libelle", "plafond")` — les autres clés d'une recherche partent telles quelles à l'API
- `tests/test_accents.py:38` — `DESACCENTUES = (` — la règle des accents, qui passe dans le code
- `tests/test_porte.py:538` — `_CLES_DE_REGLE & cles` — le détecteur prend toute table de module à deux de ces clés pour une règle en dur, un schéma compris
- `exemple/criteres.yaml:883` — `seuil_plancher` — aucun module ne lit cette clé

## Outils et cas limites

- PyYAML — une section vide rend `None`, `non` est une chaîne (donc vraie pour le code), un nombre peut être une clé, et une date impossible lève `ValueError` — `test_une_section_vide_de_sources_yaml_n_avertit_pas`, le cas `mise_en_attente` de `test_une_valeur_sans_effet_ou_mal_formee_se_dit`, le cas `contrat.68` de `test_une_cle_inconnue_se_dit_a_chaque_niveau` et `test_une_date_impossible_est_un_refus`
- `isinstance` — `True` est un entier en Python — le cas `contrat.cdi_bonus` de `test_une_valeur_sans_effet_ou_mal_formee_se_dit`
- `re`, `\b` — un accent décomposé suit la lettre nue, et la limite de mot passe entre les deux — `test_un_accent_decompose_reste_un_accent`

## Effets cherchés

- des lignes de plus sur la sortie d'erreur, code 0 — le journal de la sonde de prod, et celui de la CI du code (`exemple/`) ; la CI des données les tait au code 0, et la documentation dit où les lire — `test_un_dossier_qui_n_a_que_des_avertissements_reste_sain`, et la lecture de `deploiement/lib.sh` ci-dessus
- une clé que le code se met à lire doit entrer dans la liste — tout lot suivant qui ajoute un critère — `test_l_exemple_ne_donne_aucun_avertissement` et `test_les_extraits_de_la_documentation_ne_donnent_aucun_avertissement`, si le lot l'écrit dans l'exemple ou la documentation ; dans l'autre sens, `test_chaque_cle_connue_est_encore_lue_par_le_code`
- la règle des accents lue sans égard à la casse, et sans les mots justes sans accent (« publie », « plafonne ») — `DESACCENTUES_DES_MESSAGES` de `tests/test_accents.py`, qui s'appuie sur elle en respectant la casse — cette liste garde en propre les formes en capitales et ces deux mots ; un mutant « VERIFIER » dans `cli.py`
- `schema_config.py` a la forme d'une table de règles — le détecteur des règles en dur, qui reste entier — ce seul module est exempté, par son nom, et pour ce seul constat
- `seuil_plancher` quitte l'exemple — une instance qui le porte encore — un avertissement, sans refus

## Revues

- la revue de chaque tâche : Tâche 1, Tâche 2
- la revue finale du lot et la relecture de ses corrections : Tâche 3

---

### Tâche 1 : la liste des clés et les contrôles

- [ ] Les tests d'abord, `tests/test_avertissements_config.py`, sur des copies de l'exemple. Ils échouent.
- [ ] `schema_config.py` : les formes, les deux schémas, le parcours, les renvois entre sections (un contexte à ignorer, un niveau de langue), les accents.
- [ ] `tests/test_accents.py` lit la liste du code ; le test de `tests/test_porte.py` exempte le schéma, par son nom ; le code se pose sur `principal` après `veille-emploi#46`, qui a touché ces tests.
- [ ] Vérification : ces trois fichiers, puis des mutants à la main, chacun tué.

### Tâche 2 : la commande et la documentation

- [ ] Les tests d'abord : code 0 et « sain » avec des avertissements, un refus qui reste un refus et n'est pas répété, un contrôle qui tombe sans faire tomber la commande.
- [ ] `cmd_config` imprime les avertissements ; `seuil_plancher` quitte l'exemple ; une date impossible devient un refus lisible, au lieu de faire tomber la commande.
- [ ] `docs/CRITERES.md`, `docs/exploitation.md` et `CLAUDE.md` à jour ; les deux pistes sortent de `docs/pistes.md`.
- [ ] Vérification : la suite entière.

### Tâche 3 : la revue finale

- [ ] Une relecture fraîche de toute la PR, puis la relecture de ses corrections.
- [ ] CI verte, fusion. Rien à regarder au staging : aucun écran ne change, et il ne lance pas `VERIFIER_CONFIG`.

### Tâche 4 : la clôture

- [ ] Une PR qui supprime ce plan, met à jour l'« État » de `CLAUDE.md` et `CHANGELOG.md`, relit le README, porte les leçons du lot à `docs/registre.md`, dit « Closes #52 » et nomme sa `Tête relue`.
