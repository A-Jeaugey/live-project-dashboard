# Journal — 1er décembre 2026 — Compléter le registre de l'IA depuis l'onglet « IA »

- **Humain :** Arthur
- **Outil :** Claude Code, session dans le cloud (suite de la session du 1er décembre)
- **Niveau :** N3 (code généré par l'IA, relu par l'IA ; pas encore relu par un membre)

## Demande

Dans l'onglet IA, trois lignes du registre du jeu disent « Relecture du contenu : à compléter par Arthur ». Les
remplir demandait d'éditer le fichier dans GitLab, sur une branche, avec une merge request. Arthur : « au pire on
fait une partie dans le dashboard où on peut compléter ça et ça fait toute la tuyauterie tout seul. »

## Ce qui a été demandé avant de coder

La fonction change deux choses actées : le rôle du token du serveur (Reporter dans D-009, Developer ici) et le
principe « l'outil ne modifie jamais le registre » de `docs/UX.md`. Les deux ont été exposés à Arthur avec leurs
conséquences, ainsi que deux choix (pas de tâche créée pour ces relectures ; une seule merge request ouverte par
personne). Il a répondu « go ». Décision D-026.

Constat fait en lecture sur le vrai projet : le robot du tableau de bord a le rôle Reporter ; la branche
principale n'accepte poussées et fusions que des Maintainers ; GitLab donne bien le rôle du compte dans la fiche
du projet (`permissions.project_access.access_level`).

## Ce qui a été fait

- **Règles pures** (`app/core/ailog.py`) : `is_pending`, `clean_statement`, `replace_checked` (remplace une
  cellule et rend le reste du fichier au caractère près), `proposals_from`, et les noms et textes de la
  proposition (branche, titre, message de commit, description de la merge request). Le découpage d'une ligne en
  cellules donne maintenant aussi leur position (`_cell_spans`), sans changer `split_row`.
- **Rôle du token** (`app/core/planning.py`) : `assess_registry_access`.
- **Client GitLab** : lecture d'un fichier avec son dernier commit, lecture d'une branche, commit par l'API,
  création d'une merge request.
- **Synchroniseur** : `capabilities.registry_write`, lignes marquées `pending`, propositions lues dans les merge
  requests ouvertes dont la branche commence par `docs/registre-`, `refresh_registry`.
- **Action** `complete_registry` et route `POST /api/ai-log/complete`. Un refus d'écrire dans le dépôt ne
  désactive pas les actions sur les tâches.
- **Interface** : tuile « À compléter par toi » de l'onglet IA ; mention dans le tableau des sessions ; guide.
- **Faux GitLab** (développement et tests) : branches, commits, merge requests, rôle du token,
  `/_dev/merge_requests/{iid}/merge`, `/_dev/token?role=`. Le registre d'exemple a deux lignes à compléter.

## Garde-fous

- Jamais d'écriture sur la branche principale : l'action ne sait faire qu'un commit sur une branche de relecture.
- Une personne ne complète que les lignes où elle est citée.
- Le texte est refusé, pas corrigé, s'il casserait le tableau (barre verticale, accent grave non refermé) ou s'il
  dit encore « à compléter ».
- Le serveur vérifie que la cellule est toujours celle que la personne avait sous les yeux, et donne à GitLab le
  dernier commit connu du fichier.
- Ni le commit ni la merge request ne portent `[IA]` : le texte est écrit par la personne.

## Un défaut trouvé par les tests

La première version de `replace_checked` acceptait de modifier la ligne de séparation du tableau si on lui
donnait son contenu. L'action ne pouvait pas l'atteindre (elle ne vise que des sessions lues par le parseur),
mais la fonction refuse maintenant l'en-tête et la séparation.

## Retour d'Arthur après la mise en ligne

Le champ est prérempli avec le texte déjà présent dans le registre (les faits notés à la fin de la session, suivis
de « à compléter »). Arthur a demandé pourquoi c'était déjà écrit : une phrase d'explication a été ajoutée
au-dessus du champ.

## Vérifications

- `make test` : 517 passent (51 nouveaux). `make lint`, `npm run build` : passent.
- Navigateur, contre le faux GitLab : parcours complet, fusion comprise, token Reporter, téléphone. Détail dans
  `docs/ETAT_ACTUEL.md`.

## Limites

- Rien n'a été essayé contre le vrai GitLab : il faut d'abord un token au rôle Developer, que seul un membre
  peut créer.
- L'adresse « noreply » donnée comme auteur du commit suit le format par défaut de GitLab
  (`identifiant-compte@users.noreply.<hôte>`). Si l'instance en utilise un autre, le commit porte quand même le
  nom de la personne, sans lien vers son compte.
- Si l'ouverture de la merge request échoue après le commit, une branche reste sans merge request ; l'essai
  suivant en crée une autre, numérotée.
- Une ligne citant deux personnes est complétée par la première qui s'y met : son texte remplace toute la
  cellule.
- La merge request est ouverte par le robot : la relance des relectures en retard ne mentionnera personne.
