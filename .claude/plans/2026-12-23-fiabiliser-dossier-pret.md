# Fiabiliser « Dossier prêt » et le retour à la version assemblée (veille-emploi#47) — plan

**Objectif :** ce que dit « Dossier prêt » reste vrai quand on y revient plus tard, après une régénération, une panne ou un affinement, et « Revenir à la version assemblée » rend toujours la lettre de la dernière génération.

**Architecture :** rien ne se met en base. L'historique de la lettre reçoit la lettre de chaque génération, sous l'étiquette `assemblee`. « Dossier prêt » relit ses avertissements sur le dossier à chaque ouverture, au lieu de les garder du passage qui génère : un dossier déjà en prod en profite donc aussi. Un fichier du dossier, posé au début de la génération et retiré à la fin, dit qu'elle n'est pas allée au bout.

**Spec :** l'issue `veille-emploi#47`.

**Prototype :** le code des tâches 1 à 4 a été écrit en local pendant que l'issue attendait l'accord d'Edouard. Il ne part qu'après la revue de ce plan, qui peut le changer.

## Mécanismes annoncés

- `src/veille/preparation.py:147` — `lettre.historiser(ancien, ETIQUETTE_REGENERATION)` — la lettre remplacée entre dans l'historique avant la génération ; la lettre neuve n'y entre pas
- `src/veille/app.py:613` — `derniere_version(base, "assemblee")` — le retour rend la dernière version `assemblee`, donc celle d'avant la régénération
- `src/veille/lettre.py:537` — `etat = "assemblee"` — sans `lettre.meta.json`, que rien n'écrit encore, l'état de toute lettre est `assemblee`
- `src/veille/app.py:577` — `_lettre.historiser(base, courante.etat)` — le second affinement range donc le premier sous l'étiquette `assemblee`
- `src/veille/app.py:618` — `assemblee = base / "lettre-assemblee.md"` — sans version `assemblee`, le retour se rabat sur ce fichier
- `src/veille/preparation.py:180` — `if source.is_dir() and not cible.exists():` — l'historique ne se copie que si le nouveau dossier n'en a pas : la lettre neuve s'y range donc après la copie
- `src/veille/dossier.py:762` — `if gabarit_lettre:` — sans gabarit, aucune lettre ne s'écrit, et celle du même jour reste sur le disque
- `src/veille/dossier.py:751` — `(cible / lettre.NOM_DESTINATAIRE).unlink(missing_ok=True)` — la note du destinataire part au début de la génération
- `src/veille/dossier.py:925` — `for vieux in cible.glob("*.zip"):` — l'ancien paquet ne part qu'après la lettre et son PDF : une panne entre les deux laisse un dossier mêlé
- `src/veille/dossier.py:841` — `Aucun CV PDF retenu` — cet avertissement et celui du paquet vide ne se disent qu'au passage qui génère
- `src/veille/rendu.py:116` — `def _en_html` — il compte les marqueurs que le PDF montre, sans ceux des blocs internes ; `_corps` a retiré les commentaires avant lui
- `src/veille/documents.py:32` — `EXTENSIONS = {` — *Plus › Documents* ne sert que ces extensions : un fichier `.en-cours` n'y paraît pas
- `src/veille/static/app.js:1084` — `id="btn-regenerer"` — « Régénérer le dossier » ne paraît que sans paquet d'envoi
- `pyproject.toml:54` — `only_mutate` — la mutation porte sur `preparation.py`, sous `tests/test_preparation.py` seulement

## Outils et cas limites

- mutmut — il ne tourne pas sous Windows, et ne lit que `tests/test_preparation.py` : les tests des routes ne tuent aucun mutant — chaque avertissement et chaque nom de CV a son cas dans `tests/test_preparation.py`
- WeasyPrint — il manque sous Windows : aucun PDF de lettre, et un paquet vide avec le kit de l'exemple — les tests de route ne comparent que les avertissements qu'ils visent ; le job `verifier` les passe avec WeasyPrint

## Effets cherchés

- la lettre générée entre dans l'historique — l'historique d'un dossier régénéré, qui compte une version de plus — `test_regenerer_le_meme_jour_historise_la_lettre_remplacee` et `test_regenerer_un_autre_jour_emporte_l_historique`
- le fichier `generation.en-cours` — les deux paquets, *Plus › Documents* et une image précédente qui l'ignore — `generer` fait ses paquets d'une liste de noms, `regenerer_pdf` et `documents.py` filtrent par extension ; un cas de test le cherche dans les paquets. Une image précédente qui régénère un dossier inachevé y laisse le fichier : le dossier se dit inachevé jusqu'à la régénération suivante, accepté
- les avertissements relus sur le dossier — les dossiers déjà en prod, qui peuvent dire dès l'ouverture qu'un CV ou une lettre manque — le kit réel nomme ses CV `cv.….pdf`, que reconnaît `test_un_cv_se_reconnait_a_son_nom`
- une régénération en échec un autre jour — l'ancien dossier, que l'offre garde — `test_une_regeneration_en_echec_un_autre_jour_se_dit_sur_l_ancien_dossier`
- la note du destinataire retirée au retour d'un texte ancien — « Dossier prêt », qui dit alors « Destinataire enregistré » — `test_revenir_a_un_texte_d_avant_la_regeneration_retire_la_note`

## Revues

- la revue de chaque tâche : Tâche 1, Tâche 2, Tâche 3, Tâche 4
- la revue finale du lot : Tâche 5
- la relecture des corrections de la revue finale : Tâche 5

---

### Tâche 1 : la version assemblée est celle de la dernière génération

- [ ] Les tests de route d'abord, sur le vrai `generer` : le retour après une régénération, après deux affinements, vers un texte ancien, et par `lettre-assemblee.md`. Ils échouent.
- [ ] `preparation.preparer` range la lettre neuve sous `assemblee`, après la copie de l'historique, et seulement si un gabarit a servi.
- [ ] `api_appliquer_affinement` ne range pas la lettre courante quand l'historique la connaît déjà, hors d'une copie `avant-…`.
- [ ] `api_annuler_affinement` retire la note du destinataire quand le texte rendu est plus ancien que la dernière régénération, ou d'origine inconnue ; un retour refusé (404) ne touche à rien.
- [ ] Vérification : `pytest tests/test_preparation_api.py tests/test_preparation.py tests/test_lettre_historique.py`.

### Tâche 2 : le dossier inachevé se dit

- [ ] Le test d'abord : une panne du vrai `generer`, puis « Dossier prêt », puis une génération réussie.
- [ ] `dossier.generer` pose `lettre.NOM_GENERATION` avant toute écriture dans le dossier et le retire à la fin ; `preparer` fait de même sur l'ancien dossier, pour un autre jour ; `dossier_pret` le dit en premier.
- [ ] Vérification : les mêmes fichiers de tests.

### Tâche 3 : les avertissements qui comptent, à chaque ouverture

- [ ] Les tests d'abord : un paquet complet, vide, sans CV, sans lettre, et les marqueurs restés.
- [ ] `dossier_pret` les relit sur le dossier, avec les phrases de `dossier.generer` ; l'étape `pret` d'un passage qui génère ne les répète pas.
- [ ] Vérification : `pytest tests/test_preparation.py`, puis le job `mutation` en CI.

### Tâche 4 : « Régénérer le dossier », toujours là

- [ ] Le test dans un navigateur d'abord : le bouton, ce qu'il remplace, la confirmation, les cibles de 44 px, l'écran sans débordement.
- [ ] Quand le paquet existe, le bouton discret ouvre un bloc ; « Régénérer maintenant » régénère. Sans paquet, rien ne change.
- [ ] `docs/CANDIDATURE.md` à jour ; les quatre pistes sortent de `docs/pistes.md`.
- [ ] Vérification : `pytest tests_navigateur/test_parcours_candidature.py`, puis la suite entière.

### Tâche 5 : la revue finale, puis le staging

- [ ] Une relecture fraîche de toute la PR, puis la relecture de ses corrections.
- [ ] CI verte, fusion, puis le staging déployé.
- [ ] 👤 Edouard, sur son téléphone, au staging : ouvrir « Dossier prêt › » d'une offre « Je postule », lire les avertissements, toucher « Régénérer le dossier », puis « Régénérer maintenant ». Sa réponse se note dans l'issue.

### Tâche 6 : la clôture

- [ ] Une PR qui supprime ce plan, met à jour l'« État » de `CLAUDE.md` et `CHANGELOG.md`, relit le README, porte les leçons du lot à `docs/registre.md`, dit « Closes #47 » et nomme sa `Tête relue`.
