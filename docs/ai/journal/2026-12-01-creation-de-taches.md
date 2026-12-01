# Journal — 1er décembre 2026 — Créer une tâche directement, et premières tâches du jeu

- **Humain :** Arthur
- **Outil :** Claude Code, session dans le cloud (suite de la session du 1er décembre)
- **Niveau :** N3 pour le code (généré par l'IA, relu par l'IA ; pas encore relu par un membre) ; N1 pour la
  liste de tâches (proposition de l'IA, acceptée par Arthur)

## Demandes

1. « Il faudrait maintenant qu'on sache quoi faire, qu'on fasse les tâches. »
2. « Comment on crée une tâche ? », puis : « il faudrait qu'on puisse créer des tâches directement, pourquoi on
   l'a pas codé avant ? »
3. Les tâches ne doivent pas avoir « Claude code » comme créateur dans GitLab.

## Premières tâches du jeu

- Lecture seule du repo du jeu (design, architecture, état, issues, jalons). Constat : aucune tâche ouverte,
  modules vides, remise du CdST la semaine du 7 décembre.
- Proposition de 20 tâches : 7 pour la remise du CdST, 1 pour sa validation, 12 pour la première soutenance,
  chacune avec un domaine et un critère « Fini quand ». Rien n'est proposé pour les soutenances suivantes.
  Arthur a accepté la liste.
- **Aucune écriture de l'IA dans le projet GitLab du jeu.** Pour qu'Arthur soit l'auteur des tâches, la liste lui
  a été remise sous forme d'un fichier CSV qu'il importe lui-même (*Issues → Actions → Import CSV*). D'après la
  documentation de GitLab, l'auteur des issues importées est la personne qui importe, et les actions rapides
  écrites dans la description (`/label`) posent les labels. L'instance de l'école est en version 19.5.
- Ce que l'IA ne savait pas : ce que l'école demande dans le CdST et en soutenance. Les tâches « Rédiger le
  CdST » et « Préparer la première soutenance » sont donc à découper par le groupe.

## Pourquoi la création directe n'existait pas

Le cahier des charges et `docs/UX.md` prévoyaient un seul geste de création : noter une idée en une ligne, triée
ensuite au point hebdomadaire. Une tâche complète (jalon, description) se créait dans GitLab. Conséquence qui
n'avait pas été signalée pendant la phase 2 : une tâche née dans le tableau de bord n'avait pas de jalon, donc ne
comptait pas dans l'avancement de son échéance.

## Ce qui a été fait dans ce repo

- **Règles pures** (`app/core/planning.py`) : `clean_done_when`, `task_description`, `plan_edit`.
- **Actions** (`app/actions/`) : `create_task` (une création d'issue, avec jalon) et `edit` (une modification :
  domaine, échéance). `create_idea` passe par `create_task` ; ce qu'il écrit ne change pas.
- **Routes et contrat** : `POST /api/tasks`, `POST /api/issues/{iid}/edit` ; `TaskRequest` et `EditRequest` des
  deux côtés (`frontend/src/lib/types.ts`, `app/core/models.py`).
- **Interface** : la saisie d'idée devient une saisie à deux modes (« Idée », « Tâche ») ; touche `T` ; « ＋ » en
  tête de « À faire » ; commande de la palette ; listes « Domaine » et « Échéance » dans le détail d'une tâche.
- **Faux GitLab** (développement et tests) : le jalon est pris en compte à la création et à la modification.
- Mode d'emploi, `docs/UX.md` (§3.3 bis, §4.2, §5, §6, §7.2), décision D-025, captures.

## Vérifications

- `make test` : 466 passent (39 nouveaux). `make lint`, `npm run build` : passent.
- Navigateur, contre le faux GitLab : création complète, création minimale, modifications depuis le détail,
  bascule, « ＋ », palette, téléphone. Détail dans `docs/ETAT_ACTUEL.md`.

## Limites

- Rien de tout cela n'a été essayé contre le vrai GitLab. `milestone_id` à la création et `milestone_id: 0` pour
  retirer un jalon viennent de la documentation de l'API.
- L'import CSV a été fait par Arthur le soir même, puis relu dans l'API : 20 tâches sur 20 conformes (labels,
  jalon, description, auteur). Les actions rapides de la description fonctionnent donc sur l'instance de l'école.
- Le bot Discord ne sait toujours créer que des idées (`/idee`).
- Une issue qui porte plusieurs labels de domaine n'en garde qu'un si on change son domaine depuis le détail.
