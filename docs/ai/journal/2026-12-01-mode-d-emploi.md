# Journal — 1er décembre 2026 — Mode d'emploi (onglet « Guide »)

- **Humain :** Arthur
- **Outil :** Claude Code, session dans le cloud (suite de la session du 1er décembre)
- **Niveau :** N3 (code, textes et illustrations générés par l'IA, relus par l'IA ; pas encore relus par un membre)

## Demande

« Un onglet "comment utiliser" qui explique de manière claire et illustrée comment marche notre système, le
dashboard, Discord, comment ça marche avec les branches, les PR et tout. »

Le besoin est apparu le jour même : une réunion avait été créée comme tâche depuis le tableau de bord, faute de
savoir où la mettre.

## Ce qui a été fait

- **Page `/guide`** (`frontend/src/pages/Guide.tsx`), septième onglet, aussi dans la palette. Contenu : schéma du
  système, « pour commencer », la vie d'une tâche en six étapes, « où va quoi ? », les écrans et les raccourcis,
  Discord, les branches et les merge requests, l'usage de l'IA, l'aperçu web du jeu. Détail : `docs/UX.md`
  §4.6 bis.
- **Illustrations** (`frontend/src/components/guideArt.tsx`) : schéma du système en HTML (lisible à toutes les
  largeurs), fiches d'exemple faites avec les classes des vraies fiches, annonce Discord d'exemple calquée sur ce
  que publie réellement le bot (`app/bot/notifications.py`), graphe d'une branche en SVG avec repères numérotés,
  noms de branche et de commit décortiqués, vignettes des écrans. Aucune image : tout est du code, donc tout
  suit l'apparence de l'interface.
- **Contrat** : `Snapshot.settings.channels` (noms des salons Discord) et `Snapshot.settings.schedule` (jour et
  heure du récap, seuils et heure des rappels), des deux côtés (`frontend/src/lib/types.ts`,
  `app/core/models.py`), construits dans `app/core/snapshot.py`. La page ne recopie donc ni les seuils, ni les
  horaires, ni les noms des salons.
- **Barre du haut** : le nom du projet s'efface entre 768 et 1280 px, les rappels de raccourcis n'apparaissent
  qu'à partir de 1280 px, et l'onglet courant reste visible dans la barre qui défile sur téléphone.
- **Niveaux d'usage de l'IA** : la liste N1 à N4 passe dans `frontend/src/lib/voice.ts`, partagée par l'onglet IA
  et le guide.
- Captures de `docs/apercu/` refaites (septième onglet), `guide.jpg` ajoutée.

## Sources des règles écrites dans la page

- `CONTRIBUTING.md` du repo du jeu, relu sur la branche `main` avant d'écrire : colonnes, domaines, nom des
  branches, format des commits, contenu d'une merge request, règles d'usage de l'IA, aperçu web, rythme.
- `docs/UX.md` et `docs/DISCORD_SETUP.md` de ce repo : écrans, raccourcis, commandes du bot, automatisations.
- Le nom des paramètres des commandes vient du code du bot (`app/bot/runner.py`).

## Choix faits sans validation du groupe

- Deux règles sont écrites dans « Où va quoi ? » alors qu'elles n'ont été discutées qu'entre Arthur et l'IA :
  une tâche est « quelque chose à produire, avec une fin qu'on peut vérifier », et une réunion se planifie par
  un événement Discord. À confirmer par le groupe, ou à retirer.
- Le nom du bot (« Le surveillant ») est écrit en dur dans l'annonce d'exemple.
- Le nom du fichier `CONTRIBUTING.md` et les quatre dossiers du cœur du gameplay sont écrits en dur : ils
  viennent du repo du jeu, que le tableau de bord ne lit pas pour cela.

## Vérifications

- `make test` (427), `make lint`, `npm run build` : passent.
- Navigateur, données d'exemple : onglet, sommaire, adresse par section, lien direct, copie des commandes
  (presse-papiers relu), vignettes, palette ; aucune erreur dans la console.
- Navigateur, serveur et faux GitLab, après connexion : les salons, horaires et seuils affichés sont ceux de la
  configuration ; « pour commencer » reflète l'état réel.
- 390, 820 et 1440 px : pas de débordement ; barre du haut sur une ligne à partir de 1024 px.

## Limites

- Les états « bot connecté » et « compte Discord relié » de la page n'ont pas été vus à l'écran (pas de bot sur le
  poste de développement).
- Le guide résume des règles qui vivent ailleurs : si `CONTRIBUTING.md` change, la page doit être mise à jour à
  la main.
- Personne d'autre que l'IA n'a encore lu la page.
