# Journal — 2 décembre 2026 — Commenter une tâche depuis le tableau de bord

- **Humain :** Arthur
- **Outil :** Claude Code, session dans le cloud (suite de la session du 1er décembre)
- **Niveau :** N3 (code généré par l'IA, relu par l'IA ; pas encore relu par un membre)

## Demande

Capture du détail de la tâche #11 du jeu (« Lancer le jeu sur les cinq machines », fini quand chaque membre a
écrit en commentaire si ça marche), avec la question : « tu fais pas une partie pour qu'on puisse mettre des
commentaires directement depuis le dashboard ? »

## Ce qui a été fait

- **Règles pures** (`app/core/planning.py`) : `clean_comment`, `neutralize_quick_actions`, `comment_body`,
  `signed_comment`.
- **Lecture** (`app/core/snapshot.py`, `build_issue_detail`) : un commentaire d'un robot qui porte la signature
  est rendu à la personne signataire, sans la signature, avec `via_dashboard`.
- **Écriture** : `GitLabClient.create_issue_note`, `Actions.comment`, route `POST /api/issues/{iid}/comments` qui
  renvoie le détail relu.
- **Interface** : champ de commentaire dans le détail d'une tâche, mention « depuis le tableau de bord ». Le lien
  « Répondre dans GitLab » disparaît : le lien « GitLab ↗ » du haut du détail reste. Guide mis à jour.
- Les deux faux GitLab acceptent les commentaires ; celui de développement exécute « /close » comme GitLab, ce
  qui a permis de vérifier que le désamorçage marche.

## Choix faits

- **Signature dans le texte** : les écritures passent par le token du serveur (D-009), donc GitLab attribue le
  commentaire au robot. Le prénom et le compte de la personne sont écrits en tête, lisibles dans GitLab et dans
  les notifications ; pas de mention `@`, qui notifierait la personne de son propre commentaire.
- **La signature n'est crue que si l'auteur GitLab est un robot** : quelqu'un qui recopie la signature dans
  GitLab garde son propre nom.
- **Désamorcer les commandes** : sans cela, une ligne « /close » ou « /assign » écrite dans le tableau de bord
  serait exécutée par GitLab au nom du robot.

## Vérifications

- `make test` : 537 passent (14 nouveaux). `make lint`, `npm run build` : passent.
- Navigateur, contre le faux GitLab : envoi au clavier, signature retirée à l'affichage, « /close » affiché sans
  effet, `Échap` dans un champ rempli ne ferme pas le détail, nombre de commentaires à jour, pas de débordement
  sur téléphone.

## Limites

- Rien n'a été essayé sur le vrai GitLab.
- Un commentaire ne se modifie ni ne se supprime depuis le tableau de bord : il faut passer par GitLab, où il
  appartient au robot. Seul un mainteneur peut alors le modifier.
- Le bot Discord n'annonce pas les commentaires ; l'intégration native de GitLab le fait déjà dans `#tableau`.
