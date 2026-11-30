# Mise en place de Discord

Ce document couvre trois choses :

1. les salons à créer sur le serveur « Video Game Project » ;
2. les **notifications natives de GitLab** (aucun code, utilisables tout de suite) ;
3. le **bot** (phase 2) : mise en service, commandes, annonces ;
4. les **automatisations** (phase 3) : récap du lundi, rappels d'échéance, relances.

**Fait le 30 novembre 2026** (sections 1 et 2) : le bot « Le surveillant » a réorganisé le serveur par l'API, et
l'intégration GitLab publie dans `#tableau` et `#code`. Les salons du modèle Discord qui avaient un historique ont
été gardés, renommés et rangés ; seuls les salons vides ont été supprimés. Structure obtenue :

```
[Accueil]   #général · #ressources · #hors-sujet
[Projet]    #annonces-projet (lecture seule) · #tableau · #code
[Création]  #game-design · #3d-et-son
[Vocal]     Réunion · Atelier
```

Les étapes manuelles ci-dessous restent valables pour refaire la même chose sans le bot.

> Les libellés des menus Discord et GitLab changent parfois d'une version à l'autre. Si un intitulé diffère
> légèrement, cherche le plus proche.

## 1. Les salons

Créer une catégorie **Projet** avec trois salons textuels :

| Salon | Ce qui y arrive | Qui écrit |
|---|---|---|
| `#tableau` | Issues créées, prises, fermées, commentées. En phase 3 : rappel des tâches qui dorment | Le robot et les membres (pour réagir ou discuter d'une tâche) |
| `#code` | Merge requests, demandes de relecture, pipelines en échec. En phase 3 : relance des relectures après 48 h | Le robot et les membres |
| `#annonces-projet` | En phase 3 : récap du lundi et rappels d'échéance | Le robot seulement |

`#builds` n'est pas créé pour l'instant : le projet n'a pas de CI, le salon resterait vide. Le jour où un pipeline
existe, on le crée et on y déplace les notifications de pipeline (une case à changer, voir 2.3).

### Créer la catégorie et les salons

1. Clic droit dans la liste des salons → **Créer une catégorie** → nom : `Projet`.
2. Sur la catégorie, **+** → **Salon textuel**, trois fois : `tableau`, `code`, `annonces-projet`.
3. Pour `#annonces-projet` seulement, le passer en lecture seule pour les membres :
   **Modifier le salon → Permissions → @everyone** : refuser *Envoyer des messages*, laisser *Ajouter des
   réactions*. Puis, dans les mêmes permissions, ajouter le robot et lui **autoriser** *Voir le salon*, *Envoyer
   des messages*, *Intégrer des liens* et *Voir les anciens messages* : un refus posé sur @everyone au niveau d'un
   salon l'emporte sur les permissions générales du rôle du robot.

Recommandé : mettre `#annonces-projet` en notifications « Tous les messages » chez chaque membre, et laisser
`#tableau` et `#code` en « Mentions seulement ». Peu de messages dans le premier, donc personne ne le coupe.

## 2. Notifications natives de GitLab

GitLab sait publier dans Discord sans aucun programme, grâce à l'intégration **Discord Notifications**. Elle
sert de solution d'attente jusqu'à l'arrivée du bot, puis de secours.

Ses limites, à connaître :

- pas de bouton « Je prends » ;
- pas de mention des personnes (GitLab ne connaît pas vos comptes Discord) ;
- messages en anglais.

### 2.1 Créer un webhook Discord par salon

À faire deux fois, pour `#tableau` et pour `#code` :

1. **Modifier le salon** (roue dentée) → **Intégrations** → **Webhooks** → **Nouveau webhook**.
2. Lui donner un nom reconnaissable, par exemple `GitLab`.
3. **Copier l'URL du webhook**. Elle commence par `https://discord.com/api/webhooks/`.

Cette URL est un **secret** : quiconque la possède peut publier dans le salon. Ne pas la coller dans un salon,
une issue ou un commit. Si elle fuite, supprimer le webhook et en recréer un.

Il faut la permission *Gérer les webhooks* sur le serveur pour faire cette étape.

### 2.2 Activer l'intégration dans GitLab

Dans le projet du jeu, avec le rôle Maintainer ou Owner :

1. **Settings → Integrations → Discord Notifications**.
2. Cocher **Active**.
3. Champ **Webhook** principal : coller l'URL du webhook de `#tableau`.
4. Cocher les événements voulus. Chaque événement coché peut recevoir **sa propre URL** de webhook, qui remplace
   alors l'URL principale pour cet événement :

| Événement GitLab | À cocher | Salon (URL à mettre) |
|---|---|---|
| Issue (*Work item* sur les versions récentes) | Oui | `#tableau` |
| Confidential issue | Non | — |
| Note (commentaires) | Oui | `#tableau` |
| Confidential note | Non | — |
| Merge request | Oui | `#code` |
| Pipeline | Oui | `#code` |
| Push | Non (trop bavard) | — |
| Tag push | Au choix | `#code` |
| Wiki page, Deployment | Non | — |

5. Options des pipelines : cocher **Notify only broken pipelines**, pour n'être prévenu que des échecs.
6. **Branches for which notifications are to be sent** : *Default branch* suffit.
7. **Save changes**, puis **Test settings** : un message d'essai doit apparaître dans Discord.

Les commentaires d'une merge request passent par l'événement *Note* et arrivent donc dans `#tableau` avec ceux
des issues : l'intégration ne sait pas les séparer. Le bot, lui, les enverra dans `#code`.

### 2.3 En cas de problème

| Symptôme | Cause probable | Quoi faire |
|---|---|---|
| L'intégration n'apparaît pas dans la liste | Désactivée par l'administration de l'école | Ne rien forcer : le bot enverra ces notifications en phase 2 |
| « Test settings » échoue avec un message parlant d'URL bloquée | L'instance interdit les requêtes sortantes | Idem |
| L'URL est refusée à l'enregistrement | Ce n'est pas une URL `https://discord.com/api/webhooks/…` | Recopier l'URL depuis Discord |
| Rien n'arrive alors que le test passe | L'événement n'est pas coché, ou la branche n'est pas la branche par défaut | Revoir les cases de l'étape 4 et l'option de l'étape 6 |

Confirmé le 30 novembre 2026 : « Test settings » réussit et le message d'essai arrive dans `#tableau`.

## 3. Le bot (phase 2)

Le bot tourne dans le même processus que le tableau de bord. Il démarre dès que `DISCORD_BOT_TOKEN` est rempli
dans le `.env` du serveur ; vide, pas de bot. S'il ne peut pas démarrer, le tableau de bord continue sans lui et
la raison est dans les journaux (`docker compose logs app`).

**Déjà fait le 30 novembre 2026** : l'application « Le surveillant » existe (créée depuis le compte d'Arthur, *Public
Bot* décoché, *Server Members Intent* activé), son jeton est dans le `.env` du serveur (`DISCORD_BOT_TOKEN`) et
le bot est sur le serveur. Il a été invité avec, en plus des permissions ci-dessous, *Gérer les salons* et *Gérer
les webhooks*, le temps de créer la structure et les deux webhooks : ces deux droits sont à retirer de son rôle
(*Paramètres du serveur → Rôles → Le surveillant*).

**État au 30 novembre 2026** : le code du bot est écrit et testé sans Discord. Il n'a pas encore été connecté au
serveur ; la première mise en service dira ce qui reste à ajuster.

### Mise en service

1. Vérifier que `DISCORD_BOT_TOKEN` est rempli dans `.env`, puis `git pull && docker compose up -d --build`.
2. Onglet **Projet** du tableau de bord, tuile « Synchronisation » : « Bot Discord : connecté · Video Game
   Project », puis la liste des comptes reliés.
3. Dans Discord, taper `/` dans un salon : les six commandes du bot apparaissent. Si elles n'apparaissent pas,
   le bot a été invité sans la portée `applications.commands` (section 3.2).
4. Décocher dans GitLab les événements de tâches de l'intégration native (section 3.4).

Si le bot est invité sur plusieurs serveurs, il faut lui dire lequel est celui du projet : `serveur_id` dans la
section `[discord]` de `config/projet.toml`. Les noms des salons se règlent au même endroit.

### Commandes

| Commande | Effet | Qui voit la réponse |
|---|---|---|
| `/idee texte [domaine]` | Crée une issue avec le label `Idée` (et le domaine). Un « #son » à la fin du texte marche aussi | Toi seul ; l'annonce de la nouvelle idée, elle, arrive dans `#tableau` |
| `/prends numero` | Te met sur la tâche et la passe « En cours ». Si quelqu'un l'a déjà, tu la rejoins : personne n'est retiré | Toi seul |
| `/taches [domaine] [personne]` | Les tâches en cours et à faire | Tout le salon |
| `/moi` | Tes tâches | Toi seul |
| `/issue numero` | La fiche d'une tâche, avec le bouton « Je prends » si elle est libre | Tout le salon |
| `/lier compte_gitlab` | Relie ton compte Discord à ton compte GitLab (secours, voir 3.5) | Tout le salon |

Les commandes qui écrivent (`/idee`, `/prends`, le bouton « Je prends ») demandent un compte relié. Le bot ne
répond que sur le serveur du projet.

### Annonces dans `#tableau`

Le bot compare deux lectures successives de GitLab et annonce : une tâche ou une idée créée, une tâche prise
(ou rejointe par quelqu'un de plus), rendue, fermée, rouverte. Peu importe d'où vient le changement (tableau de bord, Discord ou GitLab lui-même).

- Une nouvelle tâche « À faire » sans personne porte le bouton **Je prends**. Une nouvelle idée n'en a pas :
  elle doit d'abord être décidée.
- Les changements suivants **modifient le même message** (état, personne, bouton retiré) au lieu d'en publier un
  autre.
- Au-delà de huit annonces d'un coup (import, tri en masse), un seul message de synthèse est publié.
- Rien n'est annoncé au démarrage du bot : seuls les changements qu'il voit arriver le sont.
- Le bot ne mentionne personne.

Dans GitLab, ce que le bot écrit apparaît au nom du robot du token, pas de la personne.

### 3.1 Créer l'application Discord

1. Aller sur le portail développeur de Discord → **New Application** → nom au choix (par exemple `Le Surveillant`).
2. Onglet **Bot** → **Reset Token** → copier le jeton et le ranger dans le `.env` du serveur
   (`DISCORD_BOT_TOKEN`). Il ne sera plus affiché ensuite.
3. Toujours dans **Bot**, activer **Server Members Intent** : le bot s'en sert pour retrouver vos comptes à
   partir de vos pseudos, sans que vous ayez à copier vos identifiants numériques.
4. Laisser **Public Bot** décoché : seul le propriétaire de l'application doit pouvoir l'inviter.

### 3.2 L'inviter sur le serveur

Onglet **OAuth2 → URL Generator** :

- **Scopes** : `bot` et `applications.commands`.
- **Bot permissions** :

| Permission | Pourquoi |
|---|---|
| Voir les salons | Trouver les salons du projet |
| Envoyer des messages | Publier les notifications et les récaps |
| Intégrer des liens | Mettre en forme les messages |
| Voir les anciens messages | Mettre à jour un message déjà publié |

Ouvrir l'URL générée, choisir « Video Game Project », valider. Le bot n'a besoin ni des droits d'administrateur,
ni de *Mentionner @everyone*, ni de *Gérer les messages*.

### 3.3 Les salons

Les salons existent déjà (section 1, créés le 30 novembre 2026). Le bot ne crée, ne modifie et ne supprime aucun
salon : les permissions *Gérer les salons* et *Gérer les webhooks* ne lui servent plus et sont à retirer de son
rôle. Si le salon `#tableau` est introuvable, le bot répond aux commandes mais ne publie pas d'annonces, et le
dit dans les journaux.

### 3.4 Éviter les doublons

Le bot publie lui-même les événements de tâches dans `#tableau`. Il faut donc **décocher dans GitLab** les
événements de tâches de l'intégration native (*Settings → Integrations → Discord Notifications*, case *Issue* ou
*Work item*, section 2.2, étape 4), sinon chaque événement apparaîtra deux fois. Garder cochés les merge
requests et les pipelines : le bot ne les annonce pas (il relance seulement les relectures en retard, section 4).

### 3.5 Correspondance des comptes

Pré-remplie dans `config/projet.toml` :

| Prénom | GitLab | Discord |
|---|---|---|
| Arthur | `arthur.jeaugey` | `para_bellum._` |
| Théo | `theo.wu` | `layxq` |
| Samuel | `samuel.mopty` | `doc_bob` |
| Louis | `louis.landanger` | `heisenberg4576` |
| Eliott | `eliott.damagnez` | `this_is_some1` |

Au démarrage, le bot retrouve chaque membre par son **nom d'utilisateur** Discord (pas le nom d'affichage) et
note la correspondance. Si quelqu'un change de pseudo, il met à jour ce fichier ou utilise `/lier`.

`/lier` propose la liste des comptes GitLab du projet. Un compte déjà relié à quelqu'un d'autre ne peut pas être
repris. Le lien repose sur la bonne foi : la confirmation est donc publiée dans le salon, à la vue de tous, pour
qu'une erreur se remarque. Un lien fait par erreur se corrige en supprimant la ligne correspondante de la table
`discord_links` du fichier SQLite du serveur, puis en redémarrant l'application.

## 4. Les automatisations (phase 3)

Elles tournent avec le bot : pas de jeton, pas d'automatisations. Rien d'autre à installer. Le bot doit pouvoir
**écrire dans `#tableau`, `#code` et `#annonces-projet`**.

| Quoi | Quand | Où | Qui est mentionné |
|---|---|---|---|
| **Récap de la semaine** : fait depuis sept jours, en cours avec ce qui bloque, prochaine échéance, idées à trier, tâches à prendre, membres sans tâche ; bouton vers le point hebdo | Le lundi à 9 h | `#annonces-projet` | Personne |
| **Rappel d'échéance** : avancement du jalon, tâches restantes ; bouton vers l'échéance | À J-30, J-14, J-7 et J-1, à 9 h | `#annonces-projet` | Personne |
| **Relance de relecture** : merge requests qui attendent depuis plus de 48 h | Une fois par jour à 10 h, au plus tous les 2 jours pour une même merge request | `#code` | Les relecteurs qui n'ont pas approuvé, ou l'auteur s'il n'y a aucun relecteur |
| **Relance de tâche qui dort** : tâches « En cours » sans activité depuis 14 jours | Une fois par jour à 10 h, au plus tous les 7 jours pour une même tâche | `#tableau` | Les personnes sur la tâche |

À savoir :

- Les heures sont celles de Paris et se règlent, comme les seuils, dans la section `[automatisations]` de
  `config/projet.toml`. Après une modification : reconstruire et relancer (`docker compose up -d --build`).
- Une personne n'est mentionnée que si son compte Discord est relié (section 3.5) ; sinon son prénom est écrit en
  toutes lettres. Aucun message ne mentionne @everyone ni un rôle.
- **Après une panne** : un récap manqué est rattrapé le jour même seulement ; un rappel d'échéance manqué est
  rattrapé le lendemain (le texte dit alors « J-6 » et non « J-7 »), jamais plus tard.
- **Au premier lancement**, le bot publie donc tout de suite ce qui est dû ce jour-là.
- Rien ne part si le tableau de bord n'a pas réussi à lire GitLab depuis 15 minutes : mieux vaut un rappel en
  retard qu'un rappel faux.
- L'onglet **Projet** du tableau de bord, tuile « Automatisations », montre ce qui est prévu, les derniers envois,
  et la raison si quelque chose ne part pas (bot déconnecté, salon introuvable, droit d'écriture manquant).
- Pour voir les messages sans rien envoyer, sur un poste de développement : `make dev-apercu QUAND=2026-11-30T10:05`.

