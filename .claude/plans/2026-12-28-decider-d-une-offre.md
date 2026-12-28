# Décider d'une offre sans quitter la file ni la fiche (veille-emploi#71) — plan

**Objectif :** la fiche et la carte portent de quoi décider, la file tient en quelques écrans, et une notification mène à l'offre qu'elle annonce.

**Architecture :** aucune colonne neuve, aucun appel de plus : tout ce que la fiche et la carte montrent est déjà dans la réponse de l'API. Le serveur ne change que pour compter les offres au-dessus du seuil, et pour porter l'offre d'une notification à travers la connexion. Le code part en une PR : ses trois tâches touchent les mêmes lignes de `app.js`, et ont été relues ensemble.

**Spec :** l'issue `veille-emploi#71`.

## Mécanismes annoncés

- `src/veille/app.py:510` — `return {"offres": offres, "total": total}` — la liste rend le nombre total, mais pas celui des offres au-dessus du seuil
- `src/veille/static/app.js:199` — `const bonnes = d.offres.filter` — le résumé compte donc sur les 200 lignes affichées, au plus
- `src/veille/notifications.py:272` — `url="/?filtre=nouveau"` — une notification ouvre la file, même pour une seule offre
- `src/veille/app.py:444` — `return RedirectResponse("/connexion", status_code=303)` — sans session, l'adresse demandée se perd
- `src/veille/static/connexion.js:110` — `location.href = '/';` — la connexion ramène toujours à la racine
- `src/veille/static/sw.js:39` — `f.navigate(cible)` — une console ouverte est rechargée à l'adresse de la notification : une entrée neuve, sans état
- `src/veille/static/app.js:2592` — `history.replaceState` — une entrée neuve devient « À faire », à l'adresse `/`
- `src/veille/collectors/courriel.py:358` — `date_publication=recu_le` — la date de publication d'une offre venue d'un mail est celle du mail
- `src/veille/static/app.js:1493` — `slice(0, 1200)` — le texte de l'annonce est au bas de l'écran de détail, coupé
- `src/veille/static/app.js:764` — `$('#motif-non').value = b.dataset.motif;` — un motif fréquent remplit le champ, sans écarter
- `src/veille/etats.py:104` — `limite_a_voir: int = 50` — la file reçoit cinquante cartes, toutes affichées

## Outils et cas limites

- Chromium (Playwright) — la coupe d'un texte par `-webkit-line-clamp` ne dit pas si elle a coupé : « Lire la suite » se décide sur la hauteur mesurée, fenêtre ouverte — un texte court, sans bouton, et un texte long, avec

## Effets cherchés

- `au_dessus_du_seuil` et `seuil` dans la réponse de `/api/offres` — une page ouverte avant le déploiement, qui les ignore — les clés s'ajoutent, aucune ne change
- la notification d'une seule offre ouvre `/?offre=<id>` — une console de version précédente, après un retour arrière — elle ignore le paramètre et ouvre « À faire »
- l'offre portée par `/connexion?offre=<id>` — la page de connexion, ouverte à tous — seul un entier positif passe : le test essaie une adresse à la place
- la carte et la fiche reçoivent des lignes neuves — les écrans à 390 px et les intitulés de 200 caractères sans espace — `test_une_source_et_un_contrat_longs_ne_debordent_pas`
- un motif fréquent écarte aussitôt — un toucher qui visait autre chose, ou un geste déjà en cours — les motifs restent éteints un instant à leur arrivée, et le panneau ne fait partir qu'un geste ; `test_les_motifs_arrives_apres_coup_n_ecartent_pas_aussitot` et `test_un_seul_geste_a_la_fois_dans_non`
- « Voir la suite » pendant une préparation — le bouton éteint d'une carte déjà à l'écran — `test_voir_la_suite_ne_rallume_pas_un_geste_en_cours`
- dix cartes au lieu de cinquante — le lot du suivi (« Plus tard » avec une échéance), dont les offres échues reviennent en tête d'« À voir » — la file garde l'ordre du serveur : elles restent parmi les dix premières

## Revues

- la revue du code, avant sa fusion : Tâche 1, Tâche 2, Tâche 3
- la revue finale et la relecture de ses corrections : Tâche 4

---

### Tâche 1 : compter toutes les offres, et ouvrir celle de la notification

- [ ] Les tests d'abord : l'API sur plus d'offres que sa limite, le résumé, l'adresse de la notification pour une et pour deux offres, `/?offre=` avec et sans session, une offre inconnue.
- [ ] `db.compter_offres` reçoit un score minimal ; `/api/offres` rend `au_dessus_du_seuil` et `seuil`, et le résumé les dit.
- [ ] `prevenir_nouvelles_offres` ouvre l'offre quand elle est seule. `/`, `/connexion` et `connexion.js` portent son numéro jusqu'à la console, qui ouvre sa fiche sur « À faire ».

### Tâche 2 : la fiche et la carte portent de quoi décider

- [ ] Les tests d'abord : le texte entier et l'extrait, le salaire, le contrat, la source, et l'ancienneté selon que la date vient de l'annonce, d'un mail ou de la collecte.
- [ ] La fiche montre l'annonce sous les actions, repliée, avec « Lire la suite » quand elle dépasse.
- [ ] La carte et la fiche partagent les mêmes étiquettes. Une annonce de plus de trente jours se remarque.

### Tâche 3 : une file courte, et « Non » en un toucher

- [ ] Les tests d'abord : dix cartes, « Voir la suite », un geste qui ne referme rien ; un motif fréquent qui écarte, un double toucher qui n'écrit qu'une fois.
- [ ] « À faire » montre dix cartes, puis dix de plus à chaque « Voir la suite ».
- [ ] Un motif fréquent écarte aussitôt ; un motif écrit garde « Écarter ».

### Tâche 4 : la revue finale

- [ ] Une session neuve relit le lot sur `principal`. Ses constats sont corrigés, et les corrections relues.
- [ ] L'essai sur le staging, au format téléphone.

### Tâche 5 : la clôture

- [ ] Le plan est supprimé ; `CLAUDE.md` (« État ») et `CHANGELOG.md` à jour ; le README relu ; les leçons du lot au registre.
- [ ] La PR porte `Closes #71` et la ligne `Tête relue`.
