# État actuel

Dernière mise à jour : **30 novembre 2026**, après l'écriture de la phase 2.

## Où on en est

**La phase 1 (lecture seule) est en ligne** sur le serveur d'Arthur, à l'adresse
<https://dashboard.arthurjeaugey.com>, depuis le 30 novembre 2026. La connexion par le GitLab de l'école, les
webhooks (signature HMAC comprise) et le tunnel Cloudflare fonctionnent en réel. Le serveur Discord est organisé
et reçoit les notifications natives de GitLab.

**La phase 2 (actions et bot Discord) est écrite et poussée, pas encore déployée.** Les actions du tableau de
bord sont vérifiées de bout en bout dans un navigateur, contre le faux GitLab. Le bot Discord est testé sans
Discord : il n'a encore jamais été connecté à un vrai serveur. Aucune écriture n'a été faite sur le vrai projet
GitLab. Pour la mettre en service : voir « À faire par un membre ».

Ce que la phase 2 ajoute :

- **Actions du tableau de bord** : « Je prends », glisser une fiche d'une colonne à l'autre, noter une idée
  (touche `I`), prendre / rejoindre / se retirer / fermer / rouvrir / attribuer depuis le détail d'une tâche, vue
  « Point hebdo », création des labels et jalons manquants après confirmation (`docs/UX.md` §4.2 et §4.2 bis).
- **Écriture dans GitLab** : un seul module (`app/actions/`), partagé par le tableau de bord et le bot ; une
  écriture par action, puis relecture de l'issue dans GitLab. Si le token du serveur ne peut pas écrire,
  l'interface passe en lecture seule et l'explique.
- **Bot Discord** (`app/bot/`) : `/idee`, `/prends`, `/taches`, `/moi`, `/issue`, `/lier`, annonces dans
  `#tableau` avec bouton « Je prends » (`docs/DISCORD_SETUP.md` §3).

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

Captures : `docs/apercu/`. Elles montrent des données d'exemple.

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

## Ce qui n'a pas pu être vérifié

- **Le bot sur un vrai serveur Discord** : connexion, enregistrement des commandes, annonces dans `#tableau`,
  bouton « Je prends ». Rien de cela n'a tourné contre Discord.
- **Les écritures sur le vrai GitLab.** Deux points reposent sur la documentation de GitLab et non sur un essai :
  désassigner une issue avec `assignee_ids: [0]`, et la réponse exacte à la création d'un jalon qui existe déjà.
  **Plusieurs personnes sur une même issue** : la fiche du projet montre les champs de l'édition payante de
  GitLab, qui le permet, mais aucune issue n'a encore été assignée à deux personnes en vrai. Si l'instance le
  refusait, GitLab ne garderait qu'une personne et le tableau de bord afficherait ce que GitLab a gardé.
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
- [ ] **Mettre la phase 2 en service** sur le serveur :
  1. créer un nouveau token d'accès du projet, rôle Reporter, portée **`api`** (GitLab ne permet pas de changer
     la portée d'un token existant), le mettre dans `GITLAB_TOKEN`, révoquer l'ancien ;
  2. `git pull && docker compose up -d --build` ;
  3. onglet **Projet** du tableau de bord : « Écriture : autorisée » et « Bot Discord : connecté », avec la liste
     des comptes reliés ; un compte qui manque se relie avec `/lier` ;
  4. accueil du tableau de bord, tuile « Mise en place » → **Créer dans GitLab** (labels et jalons) : ce sera la
     première écriture sur le vrai projet ;
  5. **fait le 30 novembre par Arthur** : dans GitLab, intégration *Discord Notifications*, les événements de
     tâches sont décochés (*A work item is created, closed, or reopened*, et sa variante *confidential*), pour ne
     pas avoir chaque annonce en double dans `#tableau`. Conséquence : tant que le bot n'est pas en service, plus
     rien n'annonce les nouvelles tâches dans Discord.
- [x] Créer les salons Discord et activer les notifications natives (30 novembre, `docs/DISCORD_SETUP.md`).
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

1. **Mise en service de la phase 2** par Arthur (liste ci-dessus), puis essai réel : créer les labels et jalons,
   noter une idée, la prendre depuis Discord, vérifier l'annonce dans `#tableau`.
2. Démonstration au groupe : chaque membre se connecte avec son compte de l'école et relie son compte Discord.
3. Restent de la phase 2 d'après `docs/UX.md` §6 : la palette de commandes (`Ctrl/⌘ K`) et le raccourci `P`,
   pas commencés.
4. **Phase 3** : récap du lundi, rappels d'échéance, relances de relecture et de tâches qui dorment, vue
   « Transparence IA ».
