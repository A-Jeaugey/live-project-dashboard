# Journal — 3 décembre 2026 — Règle du tag [IA] : seulement en N3 et N4

- **Humain :** Arthur
- **Outil :** Claude Code, session dans le cloud (suite des sessions du 1er et du 2 décembre)
- **Niveau :** N3 (textes rédigés par l'IA à partir de la règle validée par le groupe)

## Demande

En préparant le commit de sa tâche #26 du jeu, écrite surtout par lui avec quelques parties proposées par l'IA,
Arthur a jugé que la règle du tag `[IA]` (dès qu'une IA a écrit du contenu) le mettrait sur presque tous les
commits. Il a proposé : N1 et N2, pas de tag mais une ligne au registre ; N3 et N4, tag et ligne. Puis : « c'est
validé par le groupe, mets à jour la règle ».

## Ce qui a été fait

- **Repo du jeu** (écrit avec l'accord d'Arthur) : issue #27, branche `docs/27-regle-tag-ia`, merge request !7.
  `CONTRIBUTING.md`, `/fin-session`, en-tête du registre, décision D-014, état actuel, journal et ligne du
  registre de la session. Aucun fichier Python.
- **Ce repo** : `frontend/src/pages/Guide.tsx`. Le titre de commit décortiqué porte « si N3 ou N4 » sous
  `[IA]`, avec une phrase sur N1 et N2 ; la carte « Tu relis, et tu l'écris » ne parle plus du tag ; la carte des
  quatre niveaux marque N3 et N4 d'un `[IA]` et dit comment choisir le niveau d'une session.
- **Aide-mémoire « Travailler sur le jeu »** (artifact hors repo) : les étapes du commit et de l'usage de l'IA
  suivent la nouvelle règle.

## Choix faits

- **Le niveau d'une session est celui de la plus grande part du travail.** L'IA avait conseillé plus tôt de
  prendre le niveau le plus élevé en cas d'hésitation ; Arthur l'a contesté, et la règle aurait fait passer en N3
  une session écrite à la main pour l'essentiel. Le conseil est retiré et la précision est écrite dans le registre
  du jeu.
- **L'onglet « IA » ne change pas** : le marqueur reste `[IA]` (`marqueur_commit` dans la configuration) ; seul
  le sens du compte change, et le Guide l'explique.
- **Les commits déjà sur `main` du jeu gardent leur titre** : ils relèvent tous de sessions N3.

## Comment vérifier

- `cd frontend && npm run build` : passe.
- `npm run dev:mock`, onglet « Guide », section sur l'IA et section sur les branches : captures relues, aucune
  erreur dans la console.
- Le registre du jeu modifié est lu par `parse_ai_log` : 7 sessions, aucune ligne à corriger.

## Problèmes non résolus

- La merge request !7 du jeu doit être fusionnée par un membre. Celle de l'issue #26, qu'Arthur prépare, ajoute
  aussi une ligne au registre : en cas de conflit, garder les deux lignes.
