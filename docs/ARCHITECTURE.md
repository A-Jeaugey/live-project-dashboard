# Architecture

> Statut : architecture **validée par Arthur le 27 novembre 2026** et mise en œuvre pour la phase 1 (lecture
> seule). Les parties « actions », « bot » et « automatisations » décrivent la suite : elles ne sont pas écrites.
> Chaque choix est repris dans `docs/DECISIONS.md` avec son statut.

## 1. Vue d'ensemble

Un seul programme Python contient le serveur web, le bot Discord et les automatisations. Ils partagent le même
cache et le même bus d'événements, ce qui garantit que le dashboard et Discord affichent toujours la même chose.

```mermaid
flowchart LR
    subgraph GL["GitLab de l'école (source de vérité)"]
        API["API REST"]
        WH["Webhooks du projet"]
    end
    subgraph APP["Conteneur app (un seul processus Python)"]
        SYNC["Synchro + cache en mémoire"]
        BUS(("Bus d'événements"))
        WEB["Serveur web : API, SSE, pages"]
        BOT["Bot Discord"]
        AUTO["Automatisations"]
        ACT["Actions"]
        DB[("SQLite : état technique")]
    end
    NAV["Navigateurs des 5 membres"]
    DIS["Serveur Discord"]

    WH -- "signal, secret vérifié" --> SYNC
    SYNC -- "relecture" --> API
    SYNC --> BUS
    BUS --> WEB
    BUS --> BOT
    WEB -- "SSE" --> NAV
    BOT --> DIS
    NAV -- "action" --> WEB
    WEB --> ACT
    DIS -- "commande, bouton" --> BOT
    BOT --> ACT
    ACT -- "écriture" --> API
    ACT -- "relecture ciblée" --> SYNC
    AUTO --> BOT
    BOT --- DB
    AUTO --- DB
```

## 2. Stack proposée

| Brique | Choix | Pourquoi |
|---|---|---|
| Langage serveur | Python 3.12 ou plus | Langage du groupe et du jeu |
| Serveur web | FastAPI + Uvicorn | Asynchrone, donc compatible avec `discord.py` dans le même processus ; validation des données intégrée ; très documenté |
| Client GitLab | `httpx` avec un petit client maison | Une quinzaine de points d'API suffisent ; asynchrone ; facile à simuler dans les tests. Alternative : `python-gitlab`, plus lisible mais synchrone |
| Bot | `discord.py` 2 | Référence en Python ; commandes slash et boutons |
| Connexion | Authlib (OAuth 2 / OpenID Connect) | Évite d'écrire soi-même le protocole |
| Stockage | SQLite, module standard `sqlite3` | Un fichier, aucune base à administrer ; l'état à garder est minuscule |
| Planification | Boucle interne (une vérification par minute) + fonctions pures | Pas de dépendance ; les calculs de rappels se testent sans horloge |
| Frontend | React + TypeScript + Vite | Glisser-déposer, mises à jour instantanées et palette de commandes sont difficiles à bien faire sans vraie application côté navigateur |
| Styles | Tailwind CSS | Thème sombre et clair, responsive, sans feuille de styles à maintenir |
| Données côté navigateur | TanStack Query | Cache, rafraîchissement et mises à jour optimistes |
| Glisser-déposer | dnd-kit | Accessible au clavier |
| Temps réel navigateur | Server-Sent Events (SSE) | Sens unique serveur → navigateur, reconnexion automatique, plus simple que WebSocket |
| Tests | pytest + respx | respx simule les réponses de GitLab |
| Qualité | ruff | Formatage et lint en un outil |
| Dépendances Python | uv | Installation rapide et reproductible |
| Déploiement | Docker + `docker compose` | Une commande pour tout lancer |
| HTTPS | Tunnel Cloudflare | Aucun port ouvert à la maison ; voir section 9 |

Alternative étudiée pour le frontend : pages rendues par le serveur avec HTMX. Avantage : presque tout reste en
Python. Inconvénient : le glisser-déposer, les mises à jour optimistes et la palette de commandes deviennent
laborieux. Elle reste possible si le groupe ne veut pas de TypeScript.

## 3. Organisation du code (cible)

```
app/
  core/          Logique pure, sans réseau : colonnes, calendrier, alertes, webhooks, modèles
  gitlab/        Client de l'API, synchro, cache, bus d'événements
  web/           Routes de l'API, connexion, SSE, en-têtes de sécurité, fichiers du frontend
  store/         SQLite
  actions/       Prendre, créer une idée, déplacer, mise en place : le seul chemin d'écriture
  bot/           Bot Discord : commandes slash, bouton « Je prends », annonces de #tableau
  automations/   Récap hebdomadaire, rappels d'échéance, relances : boucle et texte des messages
frontend/        Application React
config/          Réglages non secrets (calendrier, membres, labels, seuils)
dev/             Faux GitLab pour le développement
tests/
docs/
```

Règle : `core/` n'importe rien des autres dossiers et ne fait aucune entrée-sortie. C'est là que se trouvent les
règles à tester (colonnes, comptes à rebours, rappels, parseur).

## 4. Flux de données

### 4.1 Lecture : GitLab → dashboard et Discord

1. Au démarrage, la synchro lit tout le nécessaire dans l'API (issues, labels, jalons, membres, merge requests,
   pipelines, derniers commits, `AI_LOG.md`) et construit un **instantané** en mémoire.
2. Quand un webhook arrive, il est vérifié, puis traité comme un **signal** : « quelque chose a changé sur
   l'issue 12 ». La synchro relit l'élément concerné dans l'API. Le contenu du webhook n'est jamais copié tel quel
   dans le cache.
3. Sans webhooks, la synchro interroge l'API toutes les 30 secondes avec `updated_after` : 8 requêtes par
   passage, plus une par merge request ouverte, soit environ 16 requêtes par minute. Une relecture complète en
   demande une dizaine.
4. Dans tous les cas, une relecture complète a lieu toutes les 10 minutes pour corriger un éventuel signal perdu.
5. La synchro compare l'ancien et le nouvel instantané et publie les différences sur le bus : « issue créée »,
   « issue prise », « merge request ouverte », etc.
6. Le serveur web pousse ces événements aux navigateurs (SSE) ; le bot les transforme en messages Discord.

Conséquence : les notifications Discord et l'affichage du dashboard sortent du même calcul, que l'information
soit arrivée par webhook ou par interrogation.

### 4.2 Écriture : dashboard ou Discord → GitLab

1. L'utilisateur agit (bouton du dashboard, commande ou bouton Discord).
2. Le dashboard et le bot appellent **le même module `actions/`**. Il vérifie que la personne est membre, puis
   envoie **une** requête d'écriture à GitLab.
3. En cas de succès, l'élément est relu dans GitLab et l'instantané mis à jour ; tout le monde reçoit le
   changement par le flux de lecture.
4. En cas d'échec, rien n'est modifié localement et l'utilisateur reçoit un message en français.

Le dashboard affiche le changement tout de suite (mise à jour optimiste) et l'annule si GitLab refuse.

Tel que construit (phase 2) :

- **Ce qu'il faut écrire est calculé par des fonctions pures** (`app/core/planning.py`) : `plan_move` applique
  les règles de `docs/UX.md` §7.2 et rend au plus une modification d'issue ; `plan_leave` retire une personne
  sans toucher aux autres ; `parse_idea` sépare le titre du
  « #domaine » final ; `clean_done_when` et `task_description` préparent le critère de fin et la description
  d'une tâche créée directement ; `plan_edit` calcule le changement de domaine et d'échéance d'une issue ;
  `plan_setup` liste les labels et jalons manquants.
- **`app/actions/`** relit l'issue dans GitLab avant de décider (jamais l'instantané, qui peut avoir quelques
  secondes de retard), envoie l'écriture, puis demande au synchroniseur de relire l'issue. Les écritures passent
  une par une : deux « Je prends » simultanés ne s'écrasent pas, le second s'ajoute au premier.
- **Routes** (`app/web/actions.py`) : `POST /api/issues/{iid}/take`, `/api/issues/{iid}/leave`,
  `/api/issues/{iid}/move`, `/api/issues/{iid}/edit`, `/api/issues/{iid}/comments`, `/api/ideas`, `/api/tasks`,
  `/api/ai-log/complete`, `/api/setup`. Session exigée, origine vérifiée. Erreurs au format `{detail, code}` ; codes et statuts dans
  `frontend/src/lib/types.ts`.
- **Droits du token** : lus au démarrage et à chaque relecture complète (`GET /personal_access_tokens/self`).
  Sans la portée `api`, ou après un refus 403 de GitLab, `capabilities.write` passe à faux dans l'instantané :
  l'interface retire les boutons et affiche la raison.
- **Labels absents** : une action qui a besoin d'un label de colonne inexistant est refusée (`setup_needed`).
  L'outil ne laisse jamais GitLab créer un label à la volée ; la tuile « Mise en place » les crée, après
  confirmation, avec leur couleur.
- **Trace** : chaque écriture est journalisée côté serveur (qui, quoi, quelle issue), sans aucun secret.

### 4.3 Bascule webhooks / interrogation

- Le serveur note la date du dernier webhook valide.
- Si l'interrogation détecte un changement qu'aucun webhook n'a annoncé, les webhooks sont considérés comme
  inopérants : l'interrogation passe à 30 secondes et l'écran « Projet » l'affiche.
- Dès qu'un webhook valide arrive, l'interrogation rapide s'arrête.

Le système fonctionne donc dès le premier lancement, avant même que le serveur soit joignable depuis l'école.

### 4.4 Automatisations (phase 3)

- **Quoi et quand** : fonctions pures de `app/core/reminders.py`. Elles reçoivent l'instantané, l'heure et la
  liste de ce qui est déjà parti, et rendent ce qui est dû. Aucune horloge cachée : tout se teste avec une date.
  - *Récap* : clé `recap:<année>-W<semaine>`, dû le jour et à partir de l'heure réglés, rattrapé le jour même
    seulement.
  - *Rappel d'échéance* : clé `deadline:<clé>:J-<seuil>`, dû le jour du seuil ou le lendemain ; le texte donne le
    nombre de jours réel. Deux seuils dus en même temps pour une échéance ne donnent qu'un message.
  - *Relances* : une vérification par jour (clé de passage `nudges:<date>`) ; une merge request ou une tâche n'est
    pas relancée plus souvent que le délai réglé.
  - Rien n'est dû si la dernière lecture réussie de GitLab a plus de 15 minutes.
- **Le texte** : `app/automations/messages.py`, indépendant de Discord.
- **La boucle** : `app/automations/runner.py`, un passage par minute, lancée seulement si le bot est configuré.
  Un envoi n'est noté dans `sent_reminders` qu'après le succès de Discord ; bot déconnecté ou salon introuvable :
  rien n'est noté, nouvel essai au passage suivant. Une erreur n'arrête ni la boucle ni le serveur.
- **Mentions** : seules les personnes dont le compte Discord est relié sont mentionnées, et le message n'autorise
  que ces identifiants (jamais @everyone ni un rôle).
- **État** : `Snapshot.automations` (activé ou non, raison, envois prévus, derniers envois), affiché dans
  l'onglet Projet.

### 4.5 Registre d'usage de l'IA (phase 3)

Le serveur lit `docs/ai/AI_LOG.md` et les 200 derniers commits de la branche par défaut du dépôt du jeu, à chaque
relecture complète et à chaque webhook de poussée, et garde le résultat en mémoire (`GET /api/ai-log`). Le
parseur (`app/core/ailog.py`) est pur : une ligne mal formée est signalée avec son numéro et sa raison sans
bloquer les autres. Les liens du registre ne sont suivis que s'ils pointent vers le dépôt ou vers une adresse
http(s). Si GitLab ne répond pas, la dernière lecture réussie reste affichée.

Le registre a neuf colonnes ; l'ancien format à huit colonnes, sans « Ce que l'IA a constaté », reste lu. C'est
l'en-tête du tableau qui fixe le nombre de colonnes de ses lignes (D-027). La colonne de la personne est
l'avant-dernière dans les deux formats.

L'outil n'écrit jamais ce fichier sur la branche principale. Il peut proposer, dans une merge request, ce qu'une
personne déclare avoir vérifié (D-026) : `replace_checked` remplace une seule cellule et rend le reste du fichier
au caractère près ; `Actions.complete_registry` fait le commit sur une branche `docs/registre-…` et ouvre la merge
request. Les propositions encore ouvertes sont relues dans ces branches (`proposals_from`) et affichées à côté de
la ligne concernée.

## 5. Authentification et autorisations

### 5.1 Connexion au dashboard (proposition)

1. Connexion par **OpenID Connect sur le GitLab de l'école**, avec la seule portée `openid` : le dashboard apprend
   qui est la personne, et n'obtient aucun droit sur ses dépôts.
2. Le serveur vérifie, avec son propre token de projet, que cette personne est **membre actif du projet du jeu**.
   La liste des personnes autorisées est donc celle de GitLab : retirer quelqu'un du projet lui retire l'accès.
3. La session est un cookie signé (`HttpOnly`, `Secure`, `SameSite=Lax`), valable 30 jours. L'appartenance au
   projet est revérifiée régulièrement.

Prérequis à vérifier par un membre : que l'instance autorise les utilisateurs à créer une application OAuth
(page `/-/user_settings/applications`). **Repli** si ce n'est pas le cas : connexion Discord limitée aux cinq
comptes connus.

### 5.2 Qui écrit dans GitLab ?

Toutes les écritures passent par le **token de projet** du serveur. Dans l'historique GitLab, l'auteur technique
est donc le robot du dashboard ; la personne réelle apparaît comme assignée, et les issues créées portent la
mention « Proposée par @utilisateur ».

Alternative écartée : demander à chaque membre la portée OAuth `api` pour écrire en son nom. L'historique serait
plus fidèle, mais le serveur stockerait cinq tokens donnant accès à **tous** les dépôts de chacun sur le GitLab de
l'école. Le risque est disproportionné pour un outil interne hébergé à la maison.

### 5.3 Discord

- Le bot n'agit que sur le serveur « Video Game Project » et que pour les cinq comptes liés. Une interaction
  venue d'un autre serveur ou d'un message privé est refusée ; les commandes ne sont enregistrées que sur ce
  serveur (aucune commande globale).
- Correspondance Discord ↔ GitLab : pré-remplie depuis la configuration (pseudos), identifiants numériques
  résolus par le bot au démarrage, `/lier` en secours. Seul le nom d'utilisateur Discord compte, jamais le nom
  d'affichage, que n'importe qui peut copier. Une personne ne peut se lier qu'à un compte GitLab encore libre de
  la liste.
- **Limite connue de `/lier`** : le lien repose sur la déclaration de la personne. Quelqu'un présent sur le
  serveur Discord sans être membre du projet pourrait se relier à un compte encore libre. Parade en place : la
  confirmation est publiée dans le salon, visible de tous. Parade plus stricte, non construite : confirmer le
  lien en se connectant au tableau de bord avec son compte de l'école.
- Le bot n'a pas accès au contenu des messages (intent non demandé) et publie toujours avec les mentions
  désactivées.
- Une panne du bot (jeton refusé, intent manquant, Discord injoignable) est journalisée et n'arrête jamais le
  serveur web.

### 5.4 Token GitLab du serveur

- **Project access token**, portée **`api`** : c'est le minimum qui permette de créer ou modifier issues,
  labels et jalons (`read_api` : lecture seule). Rôle **Reporter** pour les tâches ; rôle **Developer** pour
  proposer une relecture du registre de l'IA (décision D-026), ce qui demande de créer une branche et une merge
  request. Le serveur lit son rôle dans la fiche du projet et n'affiche que ce qu'il peut faire.
- **Ce que le rôle Developer permet, et ce que le code s'interdit** : le token peut alors pousser sur toute
  branche non protégée du dépôt du jeu. Le code, lui, ne modifie qu'un fichier (le registre), qu'une cellule par
  ligne, sur une branche `docs/registre-…`, et jamais la branche principale, que GitLab protège de toute façon.
- Le webhook du projet est créé une fois à la main par un Owner : le token n'a pas besoin du rôle Maintainer.
- Expiration : obligatoire (un an au maximum par défaut dans GitLab ; la limite propre à l'instance n'a pas été
  vérifiée). Un rappel de renouvellement sera affiché avant l'échéance.

## 6. Données conservées par l'outil

Aucune donnée de tâche. Seulement de l'état technique, dans un fichier SQLite :

| Table | Contenu | Pourquoi |
|---|---|---|
| `discord_links` | identifiant Discord ↔ nom d'utilisateur GitLab, et origine du lien (pseudo ou `/lier`) | `/prends`, `/idee`, `/moi` |
| `sent_reminders` | clé du rappel, type, libellé, salon, date d'envoi | Ne pas renvoyer un rappel après un redémarrage ; afficher les derniers envois |
| `discord_messages` | issue ↔ message Discord de `#tableau` | Mettre à jour un message au lieu d'en publier un autre |
| `kv` | réglages d'exécution (date du dernier webhook, etc.) | Diagnostic |

Si ce fichier est perdu, rien d'important ne l'est : les liaisons se reconstruisent et les tâches sont dans GitLab.

Configuration non secrète (versionnée) : `config/` contient le calendrier officiel, les membres, les noms de
labels, les seuils et les horaires. Secrets : `.env`, jamais versionné.

## 7. Sécurité

- Secrets uniquement dans `.env` côté serveur ; rien dans le frontend ni dans les logs.
- Webhooks GitLab : vérification du secret `X-Gitlab-Token` par comparaison à temps constant et, puisque
  l'instance est en version 19, de la signature HMAC (`webhook-signature`, avec contrôle de l'horodatage contre
  le rejeu). Si les deux sont configurés, les deux doivent être valides ; si aucun ne l'est, tout webhook est
  refusé. Les doublons sont écartés grâce à l'en-tête `Idempotency-Key`. La signature HMAC a été écrite d'après
  la convention Standard Webhooks ; elle reste à confirmer avec un vrai webhook de l'instance.
- Toute route de l'API exige une session valide ; toute requête qui modifie quelque chose doit en plus venir de
  l'origine du tableau de bord (en-tête `Origin`).
- En-têtes de sécurité sur chaque réponse, dont une politique de contenu (CSP) qui n'autorise que les scripts
  servis par l'application.
- Après connexion, le retour ne se fait que vers une page du tableau de bord, jamais vers une autre adresse.
- Le conteneur tourne sans privilèges ; seul le reverse proxy est exposé.
- Le bot ignore tout autre serveur Discord et tout compte non lié.

## 8. Tests

Tests unitaires sur la logique pure, exigés par le cahier des charges :

- parseur d'`AI_LOG.md` : lignes valides, lignes mal formées signalées, fichier absent ;
- correspondance labels → colonnes, cas incohérents compris ;
- comptes à rebours et rappels (J-30, J-14, J-7, J-1, redémarrage, changement d'heure, fuseau Europe/Paris) ;
- vérification des webhooks (secret, signature, rejeu).

Tests du client GitLab et des actions avec des réponses simulées. Aucun test n'écrit sur le vrai projet.

## 9. Hébergement et exposition

`docker compose up -d` lance deux conteneurs : `app` (serveur et interface compilée) et `cloudflared`, le
**tunnel Cloudflare** retenu pour l'exposition. Le domaine doit être géré par Cloudflare ; le jeton du tunnel va
dans `.env` ; le nom d'hôte public du tunnel pointe vers `http://app:8000`. Aucun port n'est ouvert sur la box et
l'adresse IP de la maison reste cachée.

Le conteneur `app` tourne sans privilèges (utilisateur dédié, système de fichiers en lecture seule, aucune
capacité Linux) et n'est joignable depuis la machine que sur `127.0.0.1`. Seul le dossier de données est
inscriptible.

Alternatives écartées, toujours possibles en retirant le service `cloudflared` : Caddy avec les ports 80 et 443
redirigés depuis la box, ou un reverse proxy déjà en place pointé vers le port local de `app`.

GitLab doit pouvoir joindre `https://<sous-domaine>/hooks/gitlab`. Si l'école bloque les
requêtes sortantes de son GitLab, l'interrogation périodique prend le relais sans rien changer d'autre.

## 10. Extension prévue : `/resume`

Hors périmètre pour l'instant. L'architecture la permet sans refonte : une commande du bot lirait l'instantané en
mémoire et `docs/ETAT_ACTUEL.md` (déjà accessibles par le module `gitlab/`), les enverrait à l'API Claude depuis
un nouveau module `integrations/`, et publierait la réponse. La clé d'API rejoindrait les autres secrets.

## 11. Contraintes de l'instance GitLab

Vérifications du 27 novembre 2026.

| Point | Constat | Comment |
|---|---|---|
| Version | GitLab **19.5.8-ee** | API `/version` |
| API depuis Internet | Joignable (REST et GraphQL) | Testé depuis une machine hors de l'école |
| Connexion des comptes | LDAP, Forge ID, Kerberos : pas de mot de passe utilisable par un programme, tout passe par des tokens | Page de connexion |
| Fournisseur OAuth / OpenID Connect | Actif ; code d'autorisation avec PKCE ; portées `openid`, `profile`, `email`, `read_user`, `api` | `/.well-known/openid-configuration` |
| Création d'une application OAuth par un utilisateur | **Non vérifié** : dépend d'un réglage administrateur | À vérifier sur `/-/user_settings/applications` |
| Project access tokens | Autorisés | Un token a été créé sur le projet |
| CI sur l'instance | Active pour les projets du groupe `forge` | Pipelines visibles sur des projets publics |
| Runners pour le projet du jeu | **Non vérifié** ; la CI est activée dans les réglages du projet, mais aucun pipeline n'a jamais tourné | À vérifier dans *Settings → CI/CD → Runners* |
| Webhooks du projet | **Non vérifié** (rôle Maintainer requis) ; la fonction existe dans cette version | À vérifier dans *Settings → Webhooks* |
| Requêtes sortantes vers Internet | **Non vérifié** : un administrateur peut les restreindre | Se teste avec le bouton « Test » d'un webhook |
| Intégration « Discord Notifications » | **Non vérifiée** (rôle Maintainer requis) ; dans cette version elle accepte une URL de webhook par type d'événement, et seulement des URL `https://discord.com/api/webhooks/…` | À vérifier dans *Settings → Integrations* |
| Limite de débit | 360 requêtes par minute sans authentification ; limite authentifiée inconnue. Le besoin est d'environ 16 requêtes par minute sans webhooks, presque rien avec | En-têtes de réponse |

État du projet du jeu au 27 novembre 2026 : privé, cinq membres Owner, un seul commit (README par défaut),
**aucun label, aucun jalon, aucune issue, aucune merge request, aucun pipeline, pas de dossier `docs/`**.
L'organisation décrite dans le cahier des charges reste à créer dans GitLab ; le dashboard doit donc proposer la
création des labels et des jalons, et bien gérer les écrans vides.
