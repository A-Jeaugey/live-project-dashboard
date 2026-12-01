# Journal — 1er décembre 2026 — Registre de l'IA : séparer ce que l'IA a constaté de ce que l'humain écrit

- **Humain :** Arthur
- **Outil :** Claude Code, session dans le cloud (suite de la session du 1er décembre)
- **Niveau :** N3 (code généré par l'IA, relu par l'IA ; pas encore relu par un membre)

## Demande

En ouvrant la tuile « À compléter par toi », Arthur a vu son champ prérempli par des phrases comme « Arthur a
validé le plan… » et a demandé pourquoi. Ces phrases avaient été écrites par l'IA en fin de session, dans la
colonne « Ce que l'humain a vérifié ou modifié », faute d'autre place. Sa proposition : « une partie séparée où
l'IA met ce qu'elle a vu, notée clairement. »

## Ce qui a été demandé avant de coder

Le format du registre est une règle des deux repos (« les colonnes ne changent jamais »). La forme proposée (une
neuvième colonne, « Ce que l'IA a constaté », juste avant celle de l'humain), ce qu'elle touche dans les deux
repos et la nécessité d'écrire dans le vrai GitLab du jeu ont été exposés à Arthur, qui a répondu « go ».
Décision D-027.

## Ce qui a été fait dans ce repo

- **Parseur** (`app/core/ailog.py`) : `EXPECTED_COLUMNS` a neuf colonnes ; `LEGACY_COLUMNS` garde l'ancien format,
  toujours lu. L'en-tête d'un tableau fixe le nombre de colonnes de ses lignes ; sans en-tête, chaque ligne est
  lue selon son nombre de colonnes. `AiSession.observed`. Le remplacement de la cellule de la personne vise
  l'avant-dernière colonne, dans les deux formats.
- **Interface** : la tuile affiche « Ce que l'IA a constaté · écrit par l'IA » en lecture seule, et le champ de
  la personne démarre vide quand la cellule ne contient qu'une mention d'attente. Le tableau des sessions a la
  colonne de l'IA quand le registre en a une.
- **Registre de ce repo** converti : les constats notés par l'IA passent dans la nouvelle colonne, la colonne de
  l'humain dit « À compléter » partout. Aucune phrase n'a été inventée : chaque constat reprend ce qui était
  déjà écrit, et la première ligne, qui n'en avait pas, porte un tiret.
- **Consigne pour les IA** (`AGENTS.md`) : l'IA n'écrit jamais dans la colonne de l'humain.
- Faux GitLab de développement et données d'exemple au nouveau format.

## Ce qui est fait dans le repo du jeu

Issue #25, branche `docs/25-registre-constat-ia`, merge request !4 : le registre est converti (quatre lignes,
plus celle de cette session) et les consignes données aux IA sont mises à jour (`/fin-session`, `AGENTS.md`,
`CONTRIBUTING.md`), avec la décision D-013 du jeu. Détail dans son propre journal. Les constats déplacés sont
repris mot pour mot. Une ligne (« binaires du niveau ») avait dans la colonne de l'humain un texte écrit par une
autre session d'IA : il est passé dans la colonne de l'IA comme les autres, et c'est signalé à Arthur. La merge
request se fusionne après le déploiement de cette version du tableau de bord.

## Vérifications

- `make test` : 523 passent. `make lint`, `npm run build` : passent.
- Navigateur, contre le faux GitLab au nouveau format : constat de l'IA affiché à part, champ vide, refus d'un
  champ vide et de « à compléter », envoi, une seule ligne modifiée dans la branche, fusion, tableau.
- Le registre converti de ce repo est relu par le parseur : 13 sessions, aucune ligne à corriger.

## Limites

- Un tableau de bord resté à la version précédente ne sait pas lire un registre à neuf colonnes : d'où l'ordre
  de mise en service.
- Les constats de l'IA sont ce que l'IA affirme avoir vu : ils valent comme un témoignage de l'outil, pas comme
  une déclaration de la personne.
