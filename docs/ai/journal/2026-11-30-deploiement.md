# Journal — 30 novembre 2026 — Déploiement de la phase 1

- **Humain :** Arthur
- **Outil :** Claude Code, session ouverte sur le serveur d'Arthur
- **Niveau :** N3 (opérations et documentation faites par l'IA ; secrets, réglages GitLab, Cloudflare et Discord
  faits par Arthur dans leurs interfaces)

## Demande

Cloner le repo et suivre `docs/DEPLOIEMENT.md` pour mettre la phase 1 en ligne sur le serveur : reconnaissance
d'abord, sans rien modifier, puis demander le sous-domaine et les secrets au moment où ils deviennent nécessaires.

## Reconnaissance

- Docker, Docker Compose, git et l'espace disque sont disponibles. Le groupe `docker` n'était pas actif dans le
  shell de la session : les commandes Docker sont passées par `sg docker`, sans sudo.
- Le port 8000 est déjà occupé par un autre service de la machine : le tableau de bord publie sur `127.0.0.1:8010`
  (`APP_PORT`).
- Deux tunnels Cloudflare existent déjà, chacun au service d'un autre projet : l'un géré par systemd en root, et
  l'autre lancé à la main, qui ne survit pas à un redémarrage. Arthur a choisi un **tunnel dédié**, le cas prévu
  par le `docker-compose.yml` : aucun fichier du repo ni aucun autre service n'a eu à changer.
- Le domaine personnel est bien géré par Cloudflare. Sous-domaine choisi par Arthur : `dashboard.arthurjeaugey.com`.

## Ce qui a été fait

1. Clone dans `~/apps/live-project-dashboard`, sur la branche par défaut.
2. `.env` créé depuis `.env.example`, en mode 600, ignoré par Git. `SESSION_SECRET` et `GITLAB_WEBHOOK_SECRET`
   générés sur le serveur, sans être affichés. Arthur a écrit lui-même le token du projet, les identifiants OAuth
   et le jeton du tunnel dans `.env` ; la session n'a vérifié que leur forme (longueur, préfixe, décodage).
3. Image construite avec le `Dockerfile` du repo tel quel, puis `docker compose up -d --build`.
4. Vérifications locales et publiques, connexion par Arthur, puis création du webhook par Arthur et test.
5. Signature HMAC : *Signing token* généré dans GitLab par Arthur et ajouté à `.env`, `app` recréé, nouveau test.
6. Discord : voir la section dédiée plus bas.
7. Documentation : `docs/ETAT_ACTUEL.md`, ce journal, `docs/ai/AI_LOG.md`, `README.md` (état, routes de
   l'interface Cloudflare récente, renommage *Work item events*, astuce du test, commandes d'exploitation),
   `.env.example` (renommage *Work item events*, `DISCORD_BOT_TOKEN`), `docs/DISCORD_SETUP.md`.

Aucune écriture n'a été faite sur le projet GitLab par script ou par l'API : seules des requêtes de lecture ont
servi à vérifier le token. Le webhook a été créé par Arthur dans l'interface. Aucun autre service de la machine
n'a été touché.

## Vérifications

Détaillées dans `docs/ETAT_ACTUEL.md`, section « En réel, sur le serveur ». En bref : l'image se construit,
`app` est *healthy*, le token lit le projet sans 401 ni 403, le tunnel sert le site en HTTPS, la connexion
OpenID Connect fonctionne, le flux temps réel s'ouvre, et le webhook est reçu avec le *Secret token* puis avec la
signature HMAC. Les webhooks forgés sont refusés (403).

## Surprises

- **Les tests de GitLab sur un projet vide.** *Test → Issue events* échoue avec « Ensure the project has issues » :
  GitLab construit son exemple à partir d'une vraie issue et n'envoie rien. *Push events* fonctionne.
- **Le renommage de GitLab.** Sur l'instance, *Issues events* s'appelle désormais *Work item events*. Le code
  accepte déjà `work_item`.
- **L'interface Cloudflare récente.** Le nom d'hôte public s'ajoute par *Add route → Published application*, et la
  commande d'installation affichée contient le jeton (la partie qui commence par `eyJ`).

## Discord (étape 8)

Arthur a demandé que la session crée elle-même la structure du serveur Discord. Sans accès direct à Discord, la
session est passée par le bot prévu pour la phase 2 :

1. Arthur a créé l'application « Le surveillant » (*Public Bot* décoché, *Server Members Intent* activé) et écrit
   son jeton dans `.env` (`DISCORD_BOT_TOKEN`, désormais documenté dans `.env.example`). Une première application,
   créée par erreur depuis un autre compte Discord, a été supprimée puis recréée depuis le bon compte.
2. Invitation avec un lien aux permissions limitées : celles prévues au §3.2, plus *Gérer les salons* et *Gérer les
   webhooks* pour la mise en place.
3. Arthur voulait d'abord supprimer les salons du modèle Discord. Ils contenaient en fait 17 messages de quatre
   membres, illisibles par le bot faute d'intent *Message Content*. Arthur a choisi de **réorganiser sans perte** :
   salons avec historique gardés, renommés et rangés ; seuls les salons vides supprimés, après une revérification
   juste avant chaque suppression. Il a aussi choisi d'ajouter une catégorie *Création*.
4. Simulation affichée, puis application, puis vérification : historique intact, permissions de
   `#annonces-projet` correctes, webhooks « GitLab » créés sur `#tableau` et `#code`. Leurs URL ont transité par un
   fichier en mode 600 lu par Arthur dans son terminal, puis supprimé.
5. Arthur a configuré l'intégration *Discord Notifications* dans GitLab ; « Test settings » réussit et le message
   arrive dans `#tableau`.

Correction de `docs/DISCORD_SETUP.md` : un refus posé sur @everyone au niveau d'un salon l'emporte sur les
permissions du rôle du bot ; le bot reçoit donc une autorisation propre à `#annonces-projet`.

Reste à faire par Arthur : retirer *Gérer les webhooks* et *Gérer les salons* du rôle du bot.

## Limites

- Aucun vrai événement de tâche n'a encore été reçu : le projet du jeu n'a pas d'issue.
- La reprise après un redémarrage de la machine repose sur `restart: unless-stopped` et sur Docker activé au
  démarrage ; elle n'a pas été éprouvée.
- Le serveur n'a pas d'accès en écriture à GitHub : le commit de cette session a été poussé par Arthur.
- Pendant le déploiement, une autre session a poussé une mise à jour provisoire de `docs/ETAT_ACTUEL.md` (« phase 1
  en ligne », détail « à compléter »). Le commit de cette session a été rebasé dessus : sa version détaillée
  remplace la version provisoire, dont la tâche « faire essayer aux quatre autres membres » a été reprise.

## Suite

Démonstration au groupe sur <https://dashboard.arthurjeaugey.com>, connexion de chaque membre, puis phase 2.
