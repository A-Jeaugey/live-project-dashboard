# Journal — 3 décembre 2026 — Relecture allégée

- **Humain :** Arthur
- **Outil :** Claude Code, session dans le cloud (suite de la session sur le tag `[IA]`)
- **Niveau :** N3 (textes rédigés par l'IA à partir de la décision d'Arthur)

## Demande

Pour la merge request !8 du jeu, l'IA avait proposé au relecteur de cloner le repo à part et de relancer le jeu.
Arthur l'a jugé trop lourd (« on va juste jamais avancer »), a retiré le relecteur désigné, et a demandé
d'assouplir les règles partout où elles étaient aussi strictes, pour que les IA des autres membres ne proposent
pas la même chose. Il a retenu la proposition de fusionner la documentation sans relecture.

## Ce qui a été fait

- **Repo du jeu** (écrit avec l'accord d'Arthur) : issue #28, branche `docs/28-relecture-allegee`, merge request
  !9. `CONTRIBUTING.md` (section « Merge requests »), `/fin-session` (les IA ne proposent pas de relecture plus
  lourde), décision D-015, état actuel, journal et ligne du registre.
- **Ce repo** : `frontend/src/pages/Guide.tsx`. Étape « Tu ouvres une merge request », introduction et étapes de
  la section Git, « Comment tester » de la description, deux puces sur la relecture et la doc seule.
- **Aide-mémoire « Travailler sur le jeu »** (artifact hors repo) : étapes 4.9 et 4.10.

## Choix faits

- **La relecture du code reste** : en soutenance, chacun doit pouvoir expliquer n'importe quel fichier. Elle se
  limite à lire les changements dans GitLab ; le pipeline lance les tests.
- **Un changement des règles du groupe se discute d'abord avec le groupe**, même s'il ne touche que des `.md`.
- **Le bot ne change pas** : sans relecteur désigné, sa relance dans `#code` mentionne l'auteur, ce qui convient
  quand n'importe qui peut relire.
- **Écarté** : laisser l'auteur fusionner son code au bout d'un délai sans relecture ; faire approuver par le
  relecteur et fusionner par l'auteur (Arthur a jugé que ça ne changeait presque rien).

## Comment vérifier

- `cd frontend && npm run build` : passe. `make test` et `make lint` : passent.
- `npm run dev:mock`, onglet « Guide » : sections « La vie d'une tâche » et « Branches, commits, merge requests »
  relues sur capture, aucune erreur dans la console.

## Problèmes non résolus

- Le réglage GitLab « Pipelines must succeed » n'est pas activé dans le projet du jeu : rien n'empêche de
  fusionner avec un pipeline rouge. Il se règle par un Maintainer.

## Complément : la fusion vaut relecture

Après la fusion de la merge request !9 du jeu, Arthur a demandé si la personne qui relit doit noter quelque part
qu'elle a relu. Non : la fusion vaut relecture, GitLab garde le nom de qui a fusionné. Écrit dans le repo du jeu
(issue #29, merge request !10), dans le Guide (une puce de la section Git) et dans l'étape 4.10 de
l'aide-mémoire. Même session : pas de nouvelle ligne au registre.
