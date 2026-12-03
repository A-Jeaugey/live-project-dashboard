# État actuel

Dernière mise à jour : **1er décembre 2026** : les trois phases du cahier des charges et le mode d'emploi sont
en ligne ; la création directe d'une tâche et la relecture du registre de l'IA depuis l'onglet « IA » sont
écrites et restent à déployer. La seconde demande en plus un nouveau token du serveur, au rôle Developer.

## Où on en est

**La phase 1 (lecture seule) est en ligne** sur le serveur d'Arthur, à l'adresse
<https://dashboard.arthurjeaugey.com>, depuis le 30 novembre 2026. La connexion par le GitLab de l'école, les
webhooks (signature HMAC comprise) et le tunnel Cloudflare fonctionnent en réel. Le serveur Discord est organisé
et reçoit les notifications natives de GitLab.

**La phase 2 (actions et bot Discord) est en ligne depuis le 1er décembre 2026**, déployée par Arthur. Les
actions du tableau de bord sont vérifiées de bout en bout dans un navigateur, contre le faux GitLab. En réel, deux
écritures ont été constatées dans GitLab : la création des labels et des jalons (30 novembre), et une idée notée
depuis le tableau de bord par Samuel (1er décembre, issue #3 du jeu). Le bot Discord est testé sans Discord : son
fonctionnement sur le vrai serveur n'a pas été observé depuis une session d'IA.

Ce que la phase 2 ajoute :

- **Actions du tableau de bord** : « Je prends », glisser une fiche d'une colonne à l'autre, noter une idée
  (touche `I`), prendre / rejoindre / se retirer / fermer / rouvrir / attribuer depuis le détail d'une tâche, vue
  « Point hebdo », création des labels et jalons manquants après confirmation (`docs/UX.md` §4.2 et §4.2 bis).
- **Écriture dans GitLab** : un seul module (`app/actions/`), partagé par le tableau de bord et le bot ; une
  écriture par action, puis relecture de l'issue dans GitLab. Si le token du serveur ne peut pas écrire,
  l'interface passe en lecture seule et l'explique.
- **Bot Discord** (`app/bot/`) : `/idee`, `/prends`, `/taches`, `/moi`, `/issue`, `/lier`, annonces dans
  `#tableau` avec bouton « Je prends » (`docs/DISCORD_SETUP.md` §3).

**La phase 3 (automatisations et transparence IA) est en ligne depuis le 1er décembre 2026**, avec la phase 2.
L'écran « Transparence IA » est vérifié de bout en bout contre le faux GitLab. Les automatisations sont testées
sans Discord : leurs messages réels (récap, rappels, relances) restent à constater.

**La création directe d'une tâche est écrite et poussée le 1er décembre 2026, pas encore déployée** (décision
D-025, `docs/UX.md` §3.3 bis). Demandée par Arthur après un constat : une tâche notée depuis le tableau de bord
n'avait ni échéance ni description, donc ne comptait pas dans l'avancement d'une échéance tant que quelqu'un
n'allait pas la compléter dans GitLab.

Ce qu'elle ajoute :

- **Créer une tâche** : touche `T`, « ＋ » en tête de « À faire », palette, ou bascule « Idée / Tâche » de la
  saisie d'idée. Titre, domaine, échéance, « Fini quand… ». La tâche naît dans « À faire » avec son jalon.
- **Changer le domaine ou l'échéance** d'une tâche existante, depuis son détail.
- **Contrat** : `POST /api/tasks` (`TaskRequest`) et `POST /api/issues/{iid}/edit` (`EditRequest`). La saisie
  d'idée (`POST /api/ideas`) et le bot Discord ne changent pas.
- Le mode d'emploi est mis à jour (touche `T`, « où va quoi ? »).

**Compléter le registre de l'IA depuis l'onglet « IA » est écrit et poussé le 1er décembre 2026, pas encore
déployé** (décision D-026, `docs/UX.md` §4.6). Demandé par Arthur : la colonne « Ce que l'humain a vérifié ou
modifié » du registre du jeu se remplissait à la main, par une branche et une merge request.

Ce que ça ajoute :

- **Tuile « À compléter par toi »** dans l'onglet IA : les lignes du registre où la personne connectée est citée
  et où la colonne attend encore son texte. Elle écrit, le serveur fait un commit à son nom sur une branche
  `docs/registre-prenom-nom` et ouvre une merge request ; un autre membre la fusionne.
- **Le serveur n'écrit jamais sur la branche principale**, ne modifie que le fichier du registre, qu'une cellule
  par ligne, et seulement pour la personne concernée.
- **Rôle du token** : il faut le rôle Developer. Le serveur lit son rôle dans la fiche du projet
  (`capabilities.registry_write`) ; avec le token Reporter actuel, la tuile s'affiche grisée et dit pourquoi.
  Les actions sur les tâches ne sont pas concernées.
- **Contrat** : `POST /api/ai-log/complete` (`RegistryRequest`) ; `AiSession.pending` et `AiSession.proposal` ;
  `Capabilities.registry_write` et `registry_reason`.

**Commenter une tâche depuis son détail** est écrit et poussé le 2 décembre 2026, pas encore déployé. Demandé par
Arthur, pour la tâche #11 du jeu (« chacun écrit en commentaire si le jeu se lance ») :

- un champ « Écrire un commentaire » sous les commentaires du détail d'une tâche ;
- dans GitLab, le commentaire est attribué au robot du token et commence par la signature de la personne ; le
  tableau de bord la retire à l'affichage et le rend à la personne (« depuis le tableau de bord ») ;
- une ligne qui commence par « / » est désamorcée, pour que GitLab ne l'exécute pas comme une commande ;
- contrat : `POST /api/issues/{iid}/comments` (`CommentRequest`), `Note.via_dashboard`.

Vérifié : 537 tests (14 de plus) ; dans un navigateur contre le faux GitLab, envoi au clavier, signature retirée,
« /close » sans effet sur la tâche, `Échap` qui ne perd pas le texte, nombre de commentaires à jour, téléphone.
Non vérifié sur le vrai GitLab : l'affichage de la signature dans GitLab et dans les notifications Discord de
GitLab, et le désamorçage par la barre oblique inverse, qui repose sur le fonctionnement documenté des commandes.

**Le registre passe à neuf colonnes** (décision D-027, proposée par Arthur le 1er décembre) : « Ce que l'IA a
constaté », écrit par l'IA, est séparé de « Ce que l'humain a vérifié ou modifié », écrit par la personne seule.
Le tableau de bord lit les deux formats ; la tuile montre le constat de l'IA en lecture seule et laisse le champ
de la personne vide. Le registre de ce repo est converti (13 sessions). Celui du repo du jeu l'est dans une
merge request à fusionner **après** le déploiement de cette version : un tableau de bord resté à l'ancienne
version classerait toutes les lignes à neuf colonnes en « lignes à corriger ».

**Le mode d'emploi (onglet « Guide ») est en ligne depuis le 1er décembre 2026**, déployé par Arthur. Demandé par
Arthur : une page qui explique, avec des illustrations, comment marche l'ensemble (`docs/UX.md` §4.6 bis,
décision D-024).

**Le Guide suit la nouvelle règle du tag `[IA]`** (3 décembre 2026, pas encore déployé) : le groupe a décidé que
le tag ne se met plus qu'à la fin du titre des commits d'une session N3 ou N4 (décision D-014 du repo du jeu,
merge request !7 du jeu, à fusionner par le groupe). Le titre de commit décortiqué, la carte « Tu relis, et tu
l'écris » et la carte des quatre niveaux sont mis à jour. L'onglet « IA » ne change pas : il compte toujours les
commits qui portent le marqueur, qui ne couvrent plus que les sessions N3 et N4.

**Le Guide suit aussi la relecture allégée** (3 décembre 2026, pas encore déployé ; décision D-015 du repo du jeu,
merge request !9 du jeu, à montrer au groupe avant fusion) : une merge request qui ne touche que de la doc est
fusionnée par son auteur, pipeline vert ; le code est relu par n'importe quel autre membre, dans GitLab, sans
tout relancer chez soi. Le bot ne change pas : sans relecteur désigné, sa relance mentionne l'auteur.

Ce que le mode d'emploi ajoute :

- **Onglet « Guide »** (`/guide`) : le schéma du système, la vie d'une tâche en six étapes, « où va quoi ? », les
  écrans et les raccourcis, Discord (salons, horaires, commandes), les branches et les merge requests (schéma,
  noms décortiqués, commandes à copier), l'usage de l'IA, l'aperçu web du jeu. Aussi dans la palette (`Ctrl K`,
  « guide »).
- **Contrat** : `Snapshot.settings` expose en plus les noms des salons Discord (`channels`) et les horaires des
  automatisations (`schedule`), pour que la page les lise dans la configuration au lieu de les recopier.
- **Barre du haut** : sept onglets. Entre 768 et 1280 px de large, le nom du projet laisse sa place aux onglets
  (le logo reste) ; les rappels de raccourcis n'apparaissent qu'à partir de 1280 px. Sur téléphone, l'onglet
  courant reste visible dans la barre qui défile.

Ce que la phase 3 ajoute :

- **Automatisations** (`app/automations/`, réglages dans `[automatisations]` de `config/projet.toml`) :
  récap du lundi à 9 h et rappels d'échéance à J-30, J-14, J-7 et J-1 dans `#annonces-projet` ; une fois par jour
  à 10 h, relance des relectures en retard dans `#code` et des tâches qui dorment dans `#tableau`, en
  mentionnant seulement les personnes concernées. Détail : `docs/DISCORD_SETUP.md` §4.
- **Transparence IA** (onglet **IA**) : lecture du registre `docs/ai/AI_LOG.md` du dépôt du jeu et des commits
  marqués `[IA]` (`docs/UX.md` §4.6). Le registre n'existe pas encore dans le dépôt du jeu : l'écran le dit et
  rappelle le format.
- **Onglet Projet** : tuile « Automatisations » (ce qui est prévu, derniers envois, raison si rien ne part).

Ce qui existait déjà (phase 1) :

- **Interface** : Aujourd'hui (tuile de l'échéance avec anneaux temps / tâches, équipe, à toi, à surveiller,
  à venir, activité), Tableau, Équipe (une tuile par membre), Échéances, Projet, détail d'une tâche, écran de
  connexion. Utilisable sur téléphone. Apparence choisie par Arthur parmi trois maquettes (`docs/UX.md` §8).
- **Serveur** : lecture de GitLab (issues, labels, jalons, membres, merge requests, pipelines, commits,
  événements), cache en mémoire, interrogation périodique, réception des webhooks, flux temps réel, connexion
  par OpenID Connect réservée aux membres du projet.
- **Déploiement** : `Dockerfile`, `docker-compose.yml` avec tunnel Cloudflare, `.env.example` documenté. En
  service sur le serveur d'Arthur dans `~/apps/live-project-dashboard` : conteneurs `app` et `cloudflared`, tunnel
  Cloudflare dédié (indépendant des autres projets de la machine), port local 8010 (le 8000 y est déjà pris).
- **Documentation** : `README.md` (essai local et installation), `docs/DISCORD_SETUP.md`.

Captures : `docs/apercu/`, refaites le 1er décembre avec l'interface des phases 2 et 3. Elles montrent des
données d'exemple (faux GitLab de développement).

## Ce qui a été vérifié, et comment

| Vérification | Résultat |
|---|---|
| Tests Python (`make test`) | 187 passent |
| Style (`make lint`) | propre |
| Types et compilation de l'interface (`npm run build`) | passent |
| Parcours dans un vrai navigateur, contre le faux GitLab : page de connexion, choix d'un membre, retour à la page demandée, tableau, détail avec description et commentaires, déconnexion | passe |
| Mise à jour en direct : une tâche prise dans le faux GitLab change de colonne à l'écran sans recharger ; sur l'accueil, la ligne de la personne se met à jour ; message « en direct : Louis a pris #12 » | passe, en moins d'une seconde avec webhook |
| Refus d'un compte qui n'est pas membre du projet | passe |
| Webhook sans secret ou avec un mauvais secret ; requête de modification venue d'un autre site | refusés (403) |
| Webhook reçu en double | ignoré (vérifié par les tests) |
| GitLab injoignable au démarrage, puis de retour | l'outil reste affichable et se resynchronise (vérifié pendant l'écriture du serveur, non rejoué ensuite) |
| Lecture du **vrai** projet GitLab (requêtes de lecture uniquement) | instantané correct d'un projet vide : 5 membres, 10 labels et 5 jalons manquants |
| Rendu sur ordinateur et téléphone | relu sur captures après la refonte |
| Affichage d'un projet vide | relu sur captures, avec des données d'exemple vides |
| Image Docker | construite et lancée dans le bac à sable, avec un Dockerfile adapté à son réseau |

### En réel, sur le serveur (30 novembre 2026)

| Vérification | Résultat |
|---|---|
| Image Docker construite avec le `Dockerfile` du repo, sans aucune modification | passe ; `app` *healthy*, système de fichiers en lecture seule, sans capacités, utilisateur `carnet` |
| Lecture du vrai projet avec le token du projet (rôle Reporter, portée `read_api` seule) | passe : aucun 401 ni 403, première synchronisation sans erreur |
| Tunnel Cloudflare dédié | 4 connexions enregistrées ; `/healthz` et l'interface répondent en HTTPS public, avec HSTS et CSP |
| Redirection de connexion | vers `gitlab.cri.epita.fr`, adresse de retour `https://dashboard.arthurjeaugey.com/auth/callback`, portée `openid` |
| Connexion OpenID Connect avec le vrai GitLab | passe : Arthur s'est connecté ; trois connexions et une déconnexion visibles dans les logs, sans erreur |
| Flux temps réel (SSE) à travers Cloudflare | le flux s'ouvre (200) après chaque connexion, sans erreur dans les logs |
| Webhook du vrai GitLab avec le *Secret token* (test *Push events*) | reçu, 200, heure du dernier webhook enregistrée |
| Webhook du vrai GitLab avec le *Secret token* **et** la signature HMAC (`whsec_…`) | reçu, 200 : ce qu'envoie GitLab correspond bien à la convention Standard Webhooks |
| Webhooks forgés envoyés à l'application en production : sans en-tête, faux token, bon token avec fausse signature | refusés (403 ; raisons `bad_token`, `bad_token`, `bad_signature`) |
| Reprise après un redémarrage de la machine | Docker démarre au boot et les conteneurs sont en `restart: unless-stopped` ; pas éprouvé par un vrai redémarrage |
| Serveur Discord : structure créée par le bot (`docs/DISCORD_SETUP.md`), historique des salons gardés intact | passe : 15, 1 et 1 messages conservés ; `#annonces-projet` refuse l'écriture à @everyone et l'autorise au bot |
| Intégration native GitLab → Discord (« Test settings ») | passe : message d'essai reçu dans `#tableau` |

### Phase 2, sur le poste de développement (30 novembre 2026)

| Vérification | Résultat |
|---|---|
| Tests Python (`make test`) | 343 passent (187 avant la phase 2) |
| Style (`make lint`) et compilation de l'interface (`npm run build`) | passent |
| Contrat serveur / interface (`frontend/src/lib/types.ts` et `app/core/models.py`) | comparés par script : aucun écart |
| Dans un navigateur, contre le faux GitLab : « Je prends », idée par la touche `I` avec « #son », fiche glissée vers une autre colonne, tâche rendue, « On la fait » du point hebdo | passe ; chaque action arrive dans le faux GitLab et l'écran se met à jour |
| Création des labels et jalons manquants : la confirmation liste ce qui sera créé, puis la tuile disparaît | passe |
| Token sans droit d'écriture : l'action est refusée, l'affichage revient en arrière, bandeau « Lecture seule », boutons retirés | passe |
| Tâches partagées, dans un navigateur : rejoindre une tâche déjà prise (« Je m'y mets aussi », sans confirmation), s'en retirer (elle reste en cours avec les autres), ajouter puis retirer quelqu'un d'autre (confirmation), retirer la dernière personne (retour dans « À faire ») | passe |
| Routes d'actions : sans session (401), origine étrangère (403), issue inconnue (404), labels de colonne absents (409) | passe (tests et essai réel) |
| Téléphone (largeur d'un iPhone 13) : tableau, point hebdo, détail avec actions | pas de débordement horizontal |
| Installation des dépendances comme dans l'image Docker (`uv sync --frozen --no-dev`, sans compilation, Python 3.13) | passe ; l'image elle-même n'a pas été construite (pas de Docker sur ce poste) |
| Bot Discord sans Discord : logique des commandes, correspondance des comptes, détection des événements, mise en forme des messages, construction des six commandes et du bouton, démarrage qui échoue sans arrêter le serveur | passe (tests) |

### Phase 3, sur le poste de développement (30 novembre 2026)

| Vérification | Résultat |
|---|---|
| Tests Python (`make test`) | 420 passent (343 avant la phase 3) |
| Style (`make lint`) et compilation de l'interface (`npm run build`) | passent |
| Dans un navigateur, contre le faux GitLab : onglet **IA** (10 sessions, quatre niveaux, cinq membres reconnus, deux lignes à corriger avec leur raison, liens de journal vers GitLab, cinq commits marqués) | passe |
| Registre retiré du faux GitLab, avec un webhook de poussée : l'écran passe à « Le registre n'existe pas encore » ; remis, il revient | passe |
| Onglet Projet, tuile « Automatisations », sans jeton de bot : « à l'arrêt », la raison, et les envois prévus avec leur date | passe |
| Détail d'une échéance : usage de l'IA sur la période | passe |
| Règles des rappels, sans horloge : seuils exacts, rattrapage du lendemain, pas de rafale au premier démarrage, redémarrage, changement d'heure, minuit à Paris, répétition des relances, rien si GitLab n'a pas été lu depuis 15 minutes | passe (tests) |
| Boucle des automatisations avec un bot simulé : un envoi n'est noté qu'après succès, un salon absent ou un bot déconnecté ne note rien et réessaie | passe (tests) |
| Texte des messages (`make dev-apercu QUAND=…`), sur les données d'exemple et sur un projet vide | relu : cohérent dans les deux cas |
| Graphiques de l'onglet IA : couleur des marques contrôlée par un validateur de palette (clarté et contraste sur le fond des tuiles) ; infobulle au survol et au clavier ; pas de débordement à 390 et 768 px | passe |

### Mode d'emploi, sur le poste de développement (1er décembre 2026)

| Vérification | Résultat |
|---|---|
| Tests Python (`make test`), style (`make lint`), compilation de l'interface (`npm run build`) | 427 passent ; propre ; passe |
| Dans un navigateur, avec les données d'exemple : arrivée par l'onglet, sommaire (défilement, section courante, adresse `/guide#discord`), lien direct `/guide#ia`, lien interne vers les commandes Git, bouton « Copier » (contenu du presse-papiers relu), vignettes vers les écrans, palette (« guide ») | passe |
| Dans un navigateur, contre le serveur et le faux GitLab, après connexion : salons, horaires et seuils affichés sont ceux de la configuration ; « Pour commencer » reflète l'état réel (bot absent, tâche en cours) ; lien vers `CONTRIBUTING.md` construit avec l'adresse du projet | passe |
| Illustrations inertes (aucun clic possible sur le faux bouton « Je prends ») | passe |
| Largeurs 390, 820 et 1440 px : pas de débordement horizontal ; barre du haut sur une ligne à partir de 1024 px ; onglet courant visible sur téléphone | passe |
| Captures de `docs/apercu/` refaites avec le septième onglet ; `guide.jpg` ajoutée | fait |

Non vérifié pour le mode d'emploi : le rendu avec un bot connecté et un compte Discord relié (les deux états
existent dans le code, seul « bot absent » a été vu) ; la lecture par un vrai membre qui découvre le projet.

### Création directe d'une tâche, sur le poste de développement (1er décembre 2026)

| Vérification | Résultat |
|---|---|
| Tests Python (`make test`) | 466 passent (427 avant) : règles pures, actions contre le GitLab simulé, routes |
| Style (`make lint`) et compilation de l'interface (`npm run build`) | passent |
| Dans un navigateur, contre le faux GitLab : `T` ouvre le formulaire ; tâche créée avec domaine, échéance et critère de fin ; elle apparaît dans « À faire » avec « Je prends » ; relue par l'API : colonne, domaine, jalon et description corrects | passe |
| Depuis le détail : changer l'échéance, changer le domaine, retirer l'échéance | passe ; la colonne et les personnes ne bougent pas |
| `I` ouvre toujours la saisie d'idée, sans échéance ; la bascule passe en mode tâche ; « ＋ » de « À faire » et la palette ouvrent le mode tâche ; tâche minimale avec « #son » | passe |
| Téléphone (390 px) : le formulaire tient dans l'écran | passe |

Constaté en réel le 1er décembre : l'import CSV de GitLab (version 19.5 de l'école) pose bien les labels écrits
en action rapide dans la description (`/label`) et le jalon de la colonne `milestone` ; l'auteur est la personne
qui importe.

Non vérifié : ces deux écritures sur le vrai GitLab. Poser un jalon à la création (`milestone_id`) et le retirer
(`milestone_id: 0`) reposent sur la documentation de l'API de GitLab, pas sur un essai réel.

### Relecture du registre de l'IA, sur le poste de développement (1er décembre 2026)

| Vérification | Résultat |
|---|---|
| Tests Python (`make test`) | 517 passent (466 avant) : règles pures, rôle du token, action contre le GitLab simulé, route |
| Style (`make lint`) et compilation de l'interface (`npm run build`) | passent |
| Règles pures : seule la cellule visée change, le reste du fichier est rendu au caractère près (fins de ligne, indentation, barres verticales entre accents graves) ; l'en-tête et la ligne de séparation ne sont pas modifiables ; un texte qui casserait le tableau est refusé | passe |
| Dans un navigateur, contre le faux GitLab : la tuile ne liste que mes lignes ; « à compléter » laissé tel quel et barre verticale refusés sans rien envoyer ; envoi, ligne marquée « proposé » avec sa merge request ; une seule ligne diffère entre la branche principale et la branche de relecture ; la merge request apparaît dans l'onglet Projet | passe |
| Fusion par un autre membre (simulée) : le texte arrive dans le registre, la tuile disparaît, le tableau des sessions affiche le nouveau texte | passe |
| Token au rôle Reporter : tuile grisée avec la raison ; une requête forcée est refusée (403) ; les actions sur les tâches restent permises | passe |
| Deuxième ligne pendant qu'une merge request est ouverte : elle s'ajoute à la même ; vieille branche sans merge request : une branche numérotée est créée ; auteur refusé par GitLab : nouvel essai au nom du robot | passe (tests) |
| Téléphone (390 px) | pas de débordement |

Format à neuf colonnes : 523 tests passent (6 de plus) ; le parcours dans un navigateur a été refait sur un
registre d'exemple à neuf colonnes (constat de l'IA affiché à part, champ vide, envoi, fusion, tableau).

Non vérifié : tout cela sur le vrai GitLab. Trois points reposent sur la documentation de son API et pas sur un
essai : le commit avec un auteur différent du compte du token (`author_name`, `author_email` à l'adresse
« noreply » du membre), le contrôle `last_commit_id`, et le droit pour un rôle Developer d'ouvrir la merge
request. Si l'instance refuse l'auteur, le commit part au nom du robot et la merge request dit qui a écrit.

## Ce qui n'a pas pu être vérifié

- **Le bot sur un vrai serveur Discord** : connexion, enregistrement des commandes, annonces dans `#tableau`,
  bouton « Je prends », récap, rappels et relances (mise en forme réelle, mentions, bouton-lien). Rien de cela
  n'a tourné contre Discord.
- **La lecture du registre et des commits sur le vrai GitLab** : aucun appel fait. Le dépôt du jeu ne contient
  aujourd'hui qu'un `README.md`.
- **Les écritures sur le vrai GitLab**, en partie. Vérifié en réel le 30 novembre : la création des labels et
  des jalons (relus dans l'API le 1er décembre : 10 labels aux bonnes couleurs, 5 jalons aux bonnes dates), et
  la création d'une idée depuis le tableau de bord (issue #3 du jeu, proposée par Samuel le 1er décembre, relue
  dans l'API). Pas encore constaté : prendre, rendre, déplacer, fermer. Deux points reposent sur la documentation
  de GitLab et non sur un essai :
  désassigner une issue avec `assignee_ids: [0]`, et la réponse exacte à la création d'un jalon qui existe déjà.
  **Plusieurs personnes sur une même issue** : constaté en réel le 2 décembre. L'issue #7 du jeu (« Désigner un
  responsable par module ») est « En cours » avec les cinq membres assignés (relu dans l'API).
  La lecture des droits du token (`GET /personal_access_tokens/self`) répond bien sur l'instance de l'école.
- **La construction de l'image Docker** avec la dépendance `discord.py`.

- **Un vrai événement de tâche** reçu par webhook puis affiché en direct : le projet n'a encore aucune issue, et
  GitLab refuse même d'envoyer le test *Issue events* dans ce cas. La première issue créée le montrera.
- **Les avatars** : sur le vrai GitLab, ils pointent vers le site de photos de l'école. S'ils ne se chargent pas,
  l'initiale de la personne s'affiche à la place.
- **La connexion des quatre autres membres**, et le refus d'un vrai compte extérieur au projet (vérifié seulement
  contre le faux GitLab).
- **Un vrai redémarrage du serveur.**

## Constats

1. **Le projet GitLab du jeu est toujours vide** (un commit, aucun label, aucun jalon, aucune issue). L'accueil
   affichera donc « Aucune tâche dans GitLab pour l'instant » et la liste de ce qu'il manque. Depuis la phase 2, la tuile « Mise en
   place » propose de créer les labels et les jalons ; tant qu'ils manquent, les actions sont refusées avec un
   message qui le dit (l'outil ne laisse jamais GitLab créer un label à la volée).
2. **Prendre une tâche ne laisse aucune trace dans le journal d'événements de GitLab.** Le fil d'activité ne
   montre donc que les ouvertures, fermetures, commentaires, merge requests et poussées. Le changement de colonne
   est quand même annoncé en direct par l'interface, et le bot le détecte en comparant deux lectures de GitLab.
3. **Pendant la semaine d'une échéance**, le compte à rebours affiche « cette semaine » plutôt qu'un nombre.
4. **Sur l'instance de l'école, *Issues events* s'appelle *Work item events*** dans la configuration des webhooks
   (version récente de GitLab). L'application accepte les deux (`work_item` dans `app/web/hooks.py`).
5. **Tant qu'aucune issue n'existe, le test *Issue events* échoue côté GitLab** (« Ensure the project has
   issues ») sans rien envoyer. Le test *Push events* s'appuie sur le dernier commit et fonctionne.

6. **Dans GitLab, tout ce qu'écrit l'outil est signé par le robot du token**, pas par la personne (D-009). Une
   idée créée par l'outil porte « Proposée par @compte depuis le tableau de bord » (ou « depuis Discord ») dans sa
   description ; pour le reste, l'auteur de l'action n'est noté que dans les journaux du serveur.
7. **`/lier` repose sur la déclaration de la personne** : n'importe qui sur le serveur Discord peut se relier à un
   compte GitLab du projet encore libre. La confirmation est donc publiée dans le salon, à la vue de tous, et un
   compte déjà relié ne peut pas être repris. Variante plus stricte possible : confirmer le lien en se connectant
   au tableau de bord avec son compte de l'école (à décider, voir « Questions encore ouvertes »).

8. **Au premier déploiement, le bot publie tout de suite ce qui est dû** : les rappels d'échéance dont le seuil
   tombe le jour même ou la veille (le 30 novembre : J-7 de la remise du CdST et J-14 de sa validation), le récap
   si c'est un lundi après 9 h, et après 10 h les relances en attente. Un seuil dépassé de plus d'un jour n'est
   jamais rattrapé.
9. **Le récap du lundi part même si le projet est vide** : il dit alors que rien n'est en cours, rappelle la
   prochaine échéance et liste les membres sans tâche.

10. **GitLab masque le nom du robot d'un token** (« **** ») à qui n'est pas mainteneur du projet. Le fil
    d'activité affiche donc « Le robot » pour ces comptes ; les créations de jalons y sont dites en français
    (corrigé le 1er décembre, après la première mise en service).

11. **Le repo du jeu existe maintenant pour de bon** (1er décembre) : squelette fusionné sur `main`, première
    issue fermée, registre `docs/ai/AI_LOG.md` présent. L'onglet **IA** et la tuile « Dernière version jouable »
    ont donc de vraies données à lire. Le registre du jeu a été relu par le parseur du tableau de bord avant
    chaque poussée : aucune ligne à corriger.
12. **Aperçu web du jeu** : le repo du jeu sait se publier en page web sur GitLab Pages (sa décision D-011). Le
    tableau de bord n'héberge rien : il affiche seulement un lien vers ce site, quand son adresse est renseignée
    (D-023).

## Décisions

Validées par Arthur le 27 novembre : React + TypeScript, connexion par le GitLab de l'école avec écritures par le
robot du projet, tunnel Cloudflare, les quatre ajouts proposés. Le 30 novembre : une tâche peut être à plusieurs,
on la rejoint au lieu de la reprendre à quelqu'un (D-022). Le reste de la proposition est appliqué par
défaut. Apparence : interface en tuiles sur fond graphite, choisie par Arthur (D-021). **En attente d'un avis** :
la numérotation des échéances en « nuits » (D-018). Les quatre autres membres ne se sont pas encore exprimés.
Détail : `docs/DECISIONS.md`.

## À faire par un membre

- [ ] Faire essayer le tableau de bord en ligne aux quatre autres membres : chacun se connecte sur
      <https://dashboard.arthurjeaugey.com> avec son compte de l'école.
- [x] Déployer sur le serveur d'Arthur (30 novembre, `docs/DEPLOIEMENT.md`).
- [x] Créer le webhook GitLab et cliquer « Test » (30 novembre, avec signature HMAC).
- [ ] **Mettre les phases 2 et 3 en service** sur le serveur :
  1. **fait le 30 novembre** : nouveau token d'accès du projet en portée `api` dans `GITLAB_TOKEN` (son robot a
     rejoint le projet à 21 h 55). Reste à révoquer l'ancien token `read_api` s'il ne l'est pas ;
  2. **fait le 1er décembre** : `git pull && docker compose up -d --build` ; l'interface des phases 2 et 3 est en
     ligne ;
  3. onglet **Projet** du tableau de bord : « Écriture : autorisée » et « Bot Discord : connecté », avec la liste
     des comptes reliés ; un compte qui manque se relie avec `/lier` ; tuile « Automatisations » sans message
     d'erreur ;
  4. **fait le 30 novembre à 21 h 58** : les 10 labels et les 5 jalons ont été créés depuis la tuile « Mise en
     place », qui n'apparaît donc plus (elle ne s'affiche que s'il manque quelque chose) ;
  5. vérifier que le rôle du bot peut **écrire dans `#code` et `#annonces-projet`**, pas seulement dans
     `#tableau` (sinon la tuile « Automatisations » de l'onglet Projet le signale) ;
  6. **fait le 30 novembre par Arthur** : dans GitLab, intégration *Discord Notifications*, les événements de
     tâches sont décochés (*A work item is created, closed, or reopened*, et sa variante *confidential*), pour ne
     pas avoir chaque annonce en double dans `#tableau`. Conséquence : tant que le bot n'est pas en service, plus
     rien n'annonce les nouvelles tâches dans Discord.
- [x] Créer les salons Discord et activer les notifications natives (30 novembre, `docs/DISCORD_SETUP.md`).
- [x] `url_web` renseigné dans `config/projet.toml` (1er décembre) : l'aperçu web du jeu est publié à l'adresse
      <https://5-nights-at-epita-ccce07.pages.epita.fr>. Redéployé par Arthur le même jour.
- [x] Déployer le mode d'emploi (1er décembre, par Arthur).
- [ ] **Déployer la création directe d'une tâche** : `git pull && docker compose up -d --build`, puis `T` sur le
      Tableau. Au premier essai réel, vérifier dans GitLab que la tâche a bien son jalon.
- [ ] **Passer le token du serveur au rôle Developer**, pour la relecture du registre : dans le projet du jeu,
      *Settings → Access tokens → Add new token*, rôle **Developer**, portée **`api`** ; le mettre dans
      `GITLAB_TOKEN` du `.env` du serveur ; `docker compose up -d` ; puis révoquer l'ancien token. L'onglet IA
      cesse alors d'afficher la tuile en grisé.
- [ ] **Déployer la version à neuf colonnes, puis fusionner la merge request !4 du repo du jeu** (issue #25), qui
      convertit son registre. Dans cet ordre. Le registre de la branche a été relu par le parseur de ce repo :
      cinq sessions, aucune ligne à corriger, cinq lignes à compléter par Arthur.
- [ ] **Déployer les commentaires** (`git pull && docker compose up -d --build`), puis écrire le premier vrai
      commentaire sur la tâche #11 du jeu et le regarder aussi dans GitLab.
- [ ] **Compléter le registre du jeu** : les lignes du 1er décembre attendent Arthur (onglet IA), une fois le
      registre converti.
- [ ] **Compléter le registre de ce repo** : la colonne de l'humain y dit « À compléter » sur les 13 lignes.
- [x] **Premières tâches du jeu importées** (1er décembre, par Arthur) : 20 tâches (7 pour la remise du CdST,
      1 pour sa validation, 12 pour la première soutenance), proposées par l'IA, acceptées par Arthur et importées
      par lui (*Work items → Actions → Import CSV*). Relues dans l'API : issues #5 à #24, toutes dans « À faire »
      avec leur domaine et leur jalon, sans personne dessus, auteur Arthur.
- [ ] Faire relire le mode d'emploi par les autres membres : c'est à eux qu'il s'adresse. Deux règles y sont
      écrites sans avoir été discutées en groupe : « une tâche, c'est quelque chose à produire, avec une fin
      qu'on peut vérifier », et « une réunion se planifie par un événement Discord, pas par une tâche ».
- [ ] Retirer au rôle du bot Discord *Gérer les webhooks* et *Gérer les salons*, accordés seulement pour la mise en
      place (*Paramètres du serveur → Rôles → Le surveillant*).

## Questions encore ouvertes

Les réponses par défaut de la session de cadrage sont appliquées. Restent à trancher :

| Question | Réponse appliquée par défaut |
|---|---|
| Peut-on créer un projet GitLab « bac à sable » pour essayer les écritures sans toucher au vrai tableau ? | Pas fait : la première écriture réelle sera la création des labels et des jalons, depuis le tableau de bord |
| Le bot publie-t-il toutes les notifications, l'intégration native de GitLab restant en secours ? | Le bot publie les événements de tâches dans `#tableau` ; l'intégration native garde le reste (merge requests, pipelines) jusqu'à la phase 3 |
| `/lier` : déclaration simple, ou confirmation par une connexion au tableau de bord ? | Déclaration simple, annoncée publiquement dans le salon |
| Le bouton « Je prends » de Discord apparaît-il aussi sous une nouvelle idée ? | Non : seulement sous une tâche « À faire » sans personne, comme dans le tableau de bord |

## Prochaine étape

1. **Déployer la création directe d'une tâche**, importer les premières tâches du jeu, puis faire lire le mode
   d'emploi au groupe.
2. Constater en réel ce qui reste de la mise en service des phases 2 et 3 (liste ci-dessus) : état du bot dans
   l'onglet Projet, premier récap, premières relances.
3. Démonstration au groupe : chaque membre se connecte avec son compte de l'école et relie son compte Discord.
4. Hors périmètre, prévu par l'architecture : la commande `/resume` (`docs/ARCHITECTURE.md` §10).

Tout ce que prévoyaient le cahier des charges et `docs/UX.md` est écrit, palette de commandes (`Ctrl/⌘ K`) et
raccourci `P` compris (1er décembre, vérifiés dans un navigateur contre le faux GitLab). Ce qui manque n'est plus
du code : la mise en service, l'essai réel du bot sur Discord, et la relecture par le groupe.
