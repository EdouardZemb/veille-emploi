@docs/modele/essentiel.md

# veille-emploi

Console de recherche d'emploi : collecte, score explicable, candidature, pilotage.

Pour Edouard seul. La console tourne sur son serveur et se consulte au téléphone, en application web installée.

## État

Ce dépôt de code est né le 04/11/2026 de la scission (M-0006 § 7). Le dépôt privé d'avant la scission, renommé `veille-emploi-donnees`, garde l'historique, l'instance et les issues ouvertes. Un numéro d'issue ou de PR cité sans dépôt est le sien. Ceux de ce dépôt repartent de #1 et se citent `veille-emploi#N`. L'histoire des lots, des versions et des alignements est dans [le journal des versions](CHANGELOG.md).

Aligné sur `modele-projet` `v0.17.4` : cible `serveur`, nature `code`, mode de fusion `session` (`docs/modele/methode.md`, « Qui fusionne »). La règle de protection de `principal` requiert `texte-pr`, `socle / secrets` et `socle / confidentialite`.

L'instance réelle vit au dépôt de données, `veille-emploi-donnees`, privé : sa configuration (`config/`, que la console lit par `VEILLE_CONFIG` en mode local, ou par le montage `/config` en conteneur), ses secrets chiffrés, ses fichiers d'environnement, l'état du serveur et ses commandes. La chaîne du modèle déploie un couple : l'image de ce dépôt et un commit des données. Ce dépôt n'en porte rien : la porte de confidentialité le refuse, au hook comme en CI, et relit l'historique chaque semaine (`modele-historique.yml`).

En service : la prod sur `v0.5.0` et la plus haute étiquette de données ; le staging sur `:main` et `principal` des données, marqué « TEST » (`docs/exploitation.md`). Le staging lit la configuration réelle (`STAGING_CONFIG=montee`, `deploiement/projet.env`). En prod et au staging, le planificateur collecte, et lance la passe de vérification chaque soir à 22 h 30. Le code a deux modes : en conteneur (`VEILLE_EMPLOI_ENV` posée : `prod`, `staging` ou `ci`) ou, sans elle, le mode local, celui du poste, des tests et du test de restauration du modèle (`docs/exploitation.md`, « Le mode local »). Il tourne par défaut sur `exemple/`, une personne inventée (Camille Exemple).

La console se connecte par passkeys (ADR-0001) et suit le parcours de l'ADR-0003 : trois onglets, « À faire », « Candidatures » et « Plus », sur cinq états lus dans les onze statuts (`src/veille/etats.py`), et « Préparer ma candidature » jusqu'à « Dossier prêt » (`src/veille/preparation.py`) ; les dates du suivi sont dans `src/veille/suivi.py` (ADR-0004), et ce que la file montre ou range à part dans `etats.py` (ADR-0006). Le job CI `mutation` passe mutmut sur ces trois modules. Le détail est dans `docs/FONCTIONNEMENT.md` et `docs/CANDIDATURE.md`. Claude rédige le corps de la lettre depuis le CV, et Edouard valide (ADR-0005, `src/veille/redaction.py`), sans chiffre sur Edouard, sinon ceux qu'Edouard confirme dans Réglages (`src/veille/chiffres.py`) ; sans clé d'accès, la lettre assemblée reste. L'accord pour l'envoi du CV se donne une fois, dans Réglages, et « Je postule » lance alors la rédaction (ADR-0007) ; le destinataire se met à ses places par `src/veille/destinataire.py`. « Modifier », sur « Dossier prêt », enregistre la lettre retouchée et refait le PDF et les paquets (`src/veille/retouche.py`) ; la porte de validation n'y est branchée qu'en partie (voir `docs/pistes.md`).

Restent ouverts : `scripts/tailnet/maj-jeton-claude.sh`, que le dépôt de données garde jusqu'à ce qu'Edouard décide où il va (l'écart déclaré du lot « la fin du mode systemd », accepté le 22/11/2026, constat LE-21) ; un push que le service push accepte peut se perdre quand le téléphone n'est pas joignable (AM-5).

Dernière chose faite : le dossier prêt en un geste (`veille-emploi#114`, ADR-0007). Avant elle : la file ne montre que le récent et le vivant (`veille-emploi#113`, ADR-0006). Prochain : à placer par Edouard.

## Commandes

Sur le poste, où se fait le travail (un environnement par worktree) :

- `python -m venv .venv`, puis `.venv\Scripts\python -m pip install -e .[dev]` : l'environnement. Ajouter l'extra `pdf` là où WeasyPrint s'installe.
- Après un changement des dépendances, de `version` ou de `requires-python` dans `pyproject.toml` : `uv lock`, et `uv.lock` dans le même commit. Sans lui, le job `verifier` et l'image échouent (`--locked`). Sans uv sur le poste : `.venv\Scripts\python -m pip install uv`, puis `.venv\Scripts\uv lock`.
- `.venv\Scripts\veille servir` : la console du poste, en mode local, sans `VEILLE_EMPLOI_ENV` (`docs/exploitation.md`, « Le mode local »). Ses données vont dans `donnees/` du clone, clés des notifications comprises, et ses secrets se désignent par `VEILLE_ENV` : aucun fichier n'est lu d'office.
- `.venv\Scripts\python -m pytest -q` : la suite. Sous Windows, les tests qui demandent WeasyPrint ou les groupes de processus POSIX se sautent, comme ceux qui demandent Node (`tests/test_service_worker.py`, `tests/test_copies.py`) là où il manque ; la CI les fait tourner, avec `SUITE_COMPLETE=1`, qui leur interdit de se sauter (`tests/sauts.py`). Un échec en CI sur WeasyPrint, les groupes de processus ou Node est une dépendance perdue, pas un test à faire taire. Neuf tests se sautent partout, CI comprise : les trois de `test_kit_fige` (« pas de kit ici »), trois qui lisaient le kit réel : `test_aucun_gabarit_du_kit_ne_porte_de_caractere_douteux`, `test_aucun_gabarit_ne_porte_de_signature_de_mauvais_encodage` et `test_les_deux_cv_restent_telechargeables` (`test_dossier`), et trois cas de `test_javascript` (deux « ne construit pas de HTML » et « config absent »). La suite ne lit que des fixtures (`VEILLE_ENV` désigne un fichier absent, `VEILLE_KIT` les gabarits de l'exemple) ; le kit réel se vérifie par `veille empreintes-kit`, dans le conteneur de la prod. La suite tourne dans un dossier temporaire, même si une variable `VEILLE_*` est exportée (`tests/test_isolation.py`).
- `.venv\Scripts\python -m pip install -e .[dev,navigateur]`, puis `.venv\Scripts\python -m playwright install chromium`, puis `.venv\Scripts\python -m pytest -q -p no:cacheprovider tests_navigateur` : dans un vrai navigateur, le parcours de connexion, le parcours de candidature (la file, la fiche par état, « Préparer ma candidature » jusqu'à « Dossier prêt », `/preparer` simulé, « Candidatures » et « Plus »), les écrans de « Plus », Réglages et le push côté client (`test_plus.py`), le retour d'Android (`test_retour.py`) et les cibles tactiles (`tests_navigateur/`). La CI le fait dans le job `navigateur` ; la suite de `tests/` ne le collecte pas.
- `python scripts/copies.py` : jscpd, par npx (Node), refuse toute copie d'au moins 10 lignes et 50 jetons dans `src/`, `tests/` et `tests_navigateur/`, comme en CI. Une copie se retire, par une aide ou une fixture partagée ; une copie voulue se marque, avec sa raison (l'en-tête du script).

Pour le conteneur (voir `docs/exploitation.md`) :

- `docker exec veille-emploi-app-1 veille empreintes-kit`, sur le serveur : le kit de la prod contre la référence de sa configuration. On attend « Aucun écart : le kit est celui qui a été validé. » : son code 0 ne suffit pas, car « Kit indisponible » rend 0 aussi. La copie du kit en prod est dans `docs/exploitation.md`, « Ce qui est propre à la console ».
- `veille instantane creer <dossier>` et `veille instantane verifier <dossier>` : l'instantané de `/donnees` que le modèle sauvegarde et restaure (`deploiement/projet.env`). `verifier` rend 0 (sain), 2 (non sain) ou 64 (usage).
- `veille oublier-adresse [--oui]` : efface tous les accès, sans tri : toutes les passkeys, les sessions, les liens de connexion et les abonnements push. En prod, juste après la restauration d'une base servie à une autre adresse, tous viennent de cette ancienne adresse (`docs/exploitation.md`, « Restaurer »). Sans `--oui`, elle les compte, n'efface rien et rend 64 ; avec, elle efface toutes leurs lignes en une transaction et rend 0.
- `veille factice` : charge le jeu de `factice/` dans une base vide (le staging le fait seul au démarrage).
- `sh tests/deploiement/lancer.sh` : le banc de tests du déploiement, qui demande Docker.
- `copier update` sous Git Bash demande `MSYS_NO_PATHCONV=1`, sinon `/sante` est réécrit en chemin Windows. Le dossier `.superpowers/` est à sortir du dépôt le temps de la mise à jour : copier le prend pour un arbre sale.

La ligne de commande, `veille`, sur toute console (`veille --help` les liste toutes) :

- `veille servir` : la console, sur `127.0.0.1:8460` par défaut.
- `veille collecter` (tous les collecteurs ; `--source courriel --jours 3` pour une seule) et `veille rescorer` (après un changement de critères) : ils refusent sans configuration désignée, puisqu'ils noteraient les offres avec l'exemple.
- `veille etat` : le résumé de la base. Sa ligne `notification` dit si le push et le repli mail ont échoué.
- `veille config verifier <dossier>` : la configuration est-elle saine ? 0, 2 ou 64. Un avertissement (une clé inconnue, une valeur mal formée, un libellé sans accents) ne change pas ce code.
- `veille tester-sources`, `veille tester-mail`, `veille tester-notification [--envoyer]` et `veille kit` : ce qui marche déjà et ce qui attend une action, source par source ; le canal IMAP, étape par étape ; le push et le repli mail ; ce qui partirait dans un dossier.
- `veille lien` : un lien à usage unique (24 h) pour enregistrer une passkey. `veille passkeys` les liste, et `--retirer <n°>` révoque celle d'un appareil perdu.

## Ce qui fait foi

*Pour chaque sujet, l'endroit où la réponse se trouve. En cas de désaccord, c'est cet endroit qui a raison.*

- Le comportement, c'est le code et les tests.
- Les décisions, ce sont `docs/decisions/` et `docs/modele/decisions/`.
- La feuille de route, ce sont les issues (une milestone par étape) et `docs/pistes.md`. Les issues ouvertes avant la naissance (#6, #12) sont restées au dépôt de données.
- Les suites sans urgence d'un lot, c'est l'issue « Au prochain passage » (`veille-emploi#51`). Une PR qui touche un fichier de cette liste regarde sa case, et la coche si elle la règle.
- L'histoire des lots, des versions et des alignements sur le modèle, c'est [le journal des versions](CHANGELOG.md).
- Les constats, c'est `docs/registre.md`, celui des deux dépôts : le dépôt de données n'a pas de registre. Les leçons d'avant le modèle sont dans `docs/METHODE.md`.
- Ce qui tourne sur le serveur, c'est un couple : l'image de ce dépôt et un commit du dépôt de données, la plus haute `vX.Y.Z` et la plus haute étiquette de données en prod, `:main` et `principal` en staging (`docs/exploitation.md`). La console du tailnet, un clone du code sur `principal`, est retirée depuis le 11/11/2026, et ses restes ont quitté le serveur le 22/11/2026.
- Les critères de score, ce sont le `config/criteres.yaml` du dépôt de données (la configuration de l'instance ; le code tourne par défaut sur `exemple/`) et `docs/CRITERES.md`. Le seuil de notification et la fréquence de collecte se règlent dans Réglages. Le seuil vit en base (table `reglages`), et `seuil_interessant` du YAML n'en est que la graine, importée au premier démarrage. La fréquence vit en base aussi, dans tous les modes (`src/veille/reglages.py`).
- Ce qui tourne dans le conteneur, c'est `deploiement/` (les fichiers gérés par le modèle, `projet.env`, `compose.projet.yml`, les `.cles`) et `docs/exploitation.md`.
- Le besoin de départ, ce sont [le brief](docs/00-brief-initial.md) et [le cadrage](docs/cadrage.md), figés. Le projet est antérieur au modèle : ils disent quels documents en tiennent lieu.
- Le mode d'emploi, c'est [le README](README.md) et les documents qu'il liste. Ce qui est propre à l'instance réelle (le serveur, ses chemins et ses adresses, les arbitrages et les constats sur sa base), c'est le dépôt de données : son `CLAUDE.md` et son `docs/`, où chaque document porte le nom de son document d'origine.

## Invariants — ne jamais violer

Les invariants communs sont dans `docs/modele/essentiel.md`. Ceux-ci sont propres au projet.

1. **On normalise pour comparer, jamais pour écrire.** Ce qui part chez un recruteur garde ses accents : les libellés d'un fichier de critères sont accentués (ceux de `exemple/criteres.yaml`, que `tests/test_accents.py` garde), et les fixtures de `tests/test_assemblage.py` le sont aussi depuis le correctif du 15/10. Les libellés de la configuration d'une instance, aucun test ne les garde, puisque la suite ne la lit pas : `veille config verifier` avertit de ceux qui paraissent privés de leurs accents, sans refuser.
2. **Enregistrer n'est jamais bloqué ; envoyer peut l'être.** Un éditeur qui refuse de sauvegarder un texte intermédiaire est inutilisable, à plus forte raison au téléphone (`src/veille/porte.py`).
3. **Un contrôle qui n'a pas pu tourner est `indisponible`, jamais `ok`.** Un vert sans vérification trompe au moment précis où l'on s'y fie (`src/veille/porte.py`).
4. **Un retour arrière est une nouvelle version, jamais une suppression.** Ce qu'on remplace entre d'abord dans l'historique : écrasé à chaque affinement, l'ancien `lettre-assemblee.md` a fait restaurer un texte écrit par le modèle.
5. **Les secrets ne vont pas dans les tests.** Un fichier de test est versionné, lu, copié, envoyé ; `tests/test_javascript.py` y cherche les formes de secret (`docs/METHODE.md`).
6. **Une variable `VEILLE_*` ou `FT_*` inconnue arrête le programme.** Un nom mal tapé, ignoré en silence, a fait tourner un script sur la vraie base (`docs/METHODE.md`, `config.verifier_environnement()`).
7. **Les fins de ligne ne se normalisent pas en passant.** 40 fichiers sont en CRLF et 2 mêlent les deux, et une normalisation changerait les empreintes du kit et des gabarits : elle se fait dans une PR qui n'a que ce but.
