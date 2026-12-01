# Tableau de bord — 5 Nights at EPITA

Outil interne du groupe : un **dashboard web** (et bientôt un **bot Discord**) qui donne une vue commune et
vivante du projet *5 Nights at EPITA*, jeu d'horreur 3D en Python / Panda3D, projet annuel de 1re année à
EPITA Lyon.

Les tâches vivent dans GitLab (`arthur.jeaugey/5-nights-at-epita` sur `https://gitlab.cri.epita.fr/`). L'outil
ne garde jamais sa propre version des tâches : il lit GitLab et, à partir de la phase 2, y écrira.

L'accueil répond à trois questions sans cliquer : combien de temps reste-t-il, avance-t-on aussi vite que le
temps passe (deux anneaux : temps écoulé et tâches rendues), et qui fait quoi.

![Écran d'accueil](docs/apercu/aujourdhui.jpg)

Autres captures : [tableau](docs/apercu/tableau.jpg), [détail d'une tâche](docs/apercu/detail.jpg),
[point hebdo](docs/apercu/point-hebdo.jpg), [équipe](docs/apercu/equipe.jpg),
[échéances](docs/apercu/echeances.jpg), [transparence IA](docs/apercu/ia.jpg), [projet](docs/apercu/projet.jpg),
[palette de commandes](docs/apercu/palette.jpg), [nouvelle tâche](docs/apercu/nouvelle-tache.jpg),
[mode d'emploi](docs/apercu/guide.jpg),
[téléphone](docs/apercu/telephone.jpg). Les tâches visibles sur ces images sont des **données d'exemple**.

Pour savoir comment le groupe s'en sert (la vie d'une tâche, Discord, les branches et les merge requests) :
l'onglet **Guide** de l'outil.

## État

**Phase 1 (lecture seule) en ligne — 30 novembre 2026**, sur <https://dashboard.arthurjeaugey.com> (connexion
réservée aux membres du projet). Tableau, équipe, échéances, santé du projet, détail d'une tâche, mise à jour en
direct, connexion par le GitLab de l'école. Connexion, webhooks et tunnel vérifiés en réel.

**Phase 2 (actions et bot Discord) en ligne depuis le 1er décembre 2026.** Prendre une tâche, glisser une fiche,
noter une idée, créer une tâche avec son échéance, point hebdo, création des labels et jalons manquants ; bot
Discord avec `/idee`, `/prends`, `/taches`, `/moi`, `/issue`, `/lier`. Vérifiée contre un faux GitLab ; ce qui reste à constater en réel est
listé dans [`docs/ETAT_ACTUEL.md`](docs/ETAT_ACTUEL.md).

**Phase 3 (automatisations et transparence IA) en ligne depuis le 1er décembre 2026.** Récap du lundi, rappels
d'échéance (J-30, J-14, J-7, J-1), relances de relecture et de tâches qui dorment ; onglet « IA » qui lit le
registre d'usage de l'IA du dépôt du jeu. Le bon fonctionnement du bot sur le vrai Discord reste à constater.

**Mode d'emploi** (onglet « Guide ») : écrit le 1er décembre 2026, à déployer.

## Essayer sur son ordinateur

Il faut Python 3.13, [uv](https://docs.astral.sh/uv/) et Node 22.

```bash
make install
```

Puis trois terminaux :

```bash
make dev-gitlab
```

```bash
make dev-app
```

```bash
make dev-front
```

Ouvrir <http://127.0.0.1:5173>. La page de connexion mène à un **faux GitLab** local qui propose de choisir l'un
des cinq membres (ou un intrus, pour voir le refus). Rien ne touche au vrai GitLab.

Pour voir la mise à jour en direct, modifier une tâche dans le faux GitLab pendant que la page est ouverte :

```bash
curl -X POST 'http://127.0.0.1:8001/_dev/issues/12?webhook=1' -H 'Content-Type: application/json' -d '{"labels":["En cours","gameplay"],"assignees":["louis.landanger"],"par":"louis.landanger"}'
```

`GET http://127.0.0.1:8001/_dev` liste les autres manipulations possibles ; `POST /_dev/reset` remet les
données d'origine.

Pour travailler seulement sur l'interface, sans Python :

```bash
cd frontend && npm run dev:mock
```

## Tests

```bash
make test
```

```bash
make lint
```

```bash
cd frontend && npm run build
```

Les tests n'appellent jamais le vrai GitLab : ses réponses sont simulées.

## Installer sur le serveur

Prérequis : Docker, un domaine géré par Cloudflare, le rôle Maintainer ou Owner sur le projet du jeu.

1. **Token du projet.** Dans le projet du jeu : *Settings → Access tokens*. Portée **`api`**, expiration au
   choix. Rôle **Developer** pour tout avoir ; avec **Reporter**, tout marche sauf la relecture du registre de
   l'IA depuis l'onglet « IA », qui demande de créer une branche et une merge request.
2. **Application OAuth**, pour la connexion des membres. Avatar → *Edit profile → Applications → Add new
   application*. Redirect URI : `https://<sous-domaine>/auth/callback`. Cocher *Confidential*, et la seule portée
   `openid`.
3. **Tunnel Cloudflare.** *Zero Trust → Networks → Tunnels* : créer un tunnel de type `cloudflared`, lui donner
   un nom d'hôte public (le sous-domaine choisi) qui pointe vers `http://app:8000`, copier son jeton. Dans
   l'interface récente, le nom d'hôte s'ajoute par *Add route → Published application*, et le jeton est la partie
   de la commande d'installation qui commence par `eyJ` (ne pas lancer cette commande : le compose s'en charge).
4. **Configuration.** Copier `.env.example` vers `.env` et le remplir. Chaque variable y est expliquée.
5. **Lancement.**

   ```bash
   docker compose up -d
   ```

6. **Webhook GitLab** (facultatif mais recommandé : sans lui, l'outil interroge GitLab toutes les 30 secondes).
   *Settings → Webhooks* : URL `https://<sous-domaine>/hooks/gitlab`, le secret choisi dans `.env`, événements
   *Issues, Merge requests, Comments, Pipelines, Push, Tag push, Milestones*. Sur les versions récentes de
   GitLab, *Issues events* s'appelle *Work item events*. Cliquer **Test** : tant que le projet n'a aucune issue,
   le test des issues échoue côté GitLab (« Ensure the project has issues ») sans rien envoyer ; tester alors
   avec *Push events*.
7. **Vérifier.** Se connecter, ouvrir l'onglet **Projet** : la rubrique *Synchronisation* indique si GitLab répond
   et si des webhooks arrivent.

Les réglages non secrets (calendrier, membres, noms des labels, seuils) sont dans
[`config/projet.toml`](config/projet.toml) ; après modification, `docker compose restart app`.

Au quotidien, depuis le dossier d'installation :

| Besoin | Commande |
|---|---|
| Relancer | `docker compose up -d` |
| Suivre les logs | `docker compose logs -f app` |
| Mettre à jour | `git pull && docker compose up -d --build` |
| Prendre en compte un `.env` modifié | `docker compose up -d --force-recreate app` |

Discord : voir [`docs/DISCORD_SETUP.md`](docs/DISCORD_SETUP.md).

## Documentation

| Fichier | Contenu |
|---|---|
| [`docs/ETAT_ACTUEL.md`](docs/ETAT_ACTUEL.md) | Où on en est, ce qui reste à vérifier, prochaine étape |
| [`docs/UX.md`](docs/UX.md) | Parcours, écrans, règles du tableau, apparence |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Stack, flux de données, connexion, hébergement, contraintes de l'instance GitLab |
| [`docs/DECISIONS.md`](docs/DECISIONS.md) | Décisions et leur statut |
| [`docs/DEPLOIEMENT.md`](docs/DEPLOIEMENT.md) | Déploiement pas à pas sur le serveur, et ce qu'il reste à vérifier en réel |
| [`docs/DISCORD_SETUP.md`](docs/DISCORD_SETUP.md) | Salons, notifications natives de GitLab, préparation du bot |
| [`AGENTS.md`](AGENTS.md) | Règles pour les IA qui travaillent sur ce repo |
| [`docs/ai/AI_LOG.md`](docs/ai/AI_LOG.md), [`docs/ai/journal/`](docs/ai/journal/) | Registre et journaux de l'usage de l'IA |

## Organisation du code

```
app/core/      Règles pures et testées : colonnes, calendrier, alertes, webhooks, plan d'une action
app/gitlab/    Client de l'API GitLab, synchro, cache en mémoire
app/actions/   Le seul chemin d'écriture vers GitLab (tableau de bord et bot)
app/bot/       Bot Discord : commandes, bouton « Je prends », annonces
app/automations/  Récap du lundi, rappels d'échéance, relances
app/web/       Routes, connexion, flux temps réel, en-têtes de sécurité
app/store/     SQLite (état technique seulement)
frontend/      Interface React + TypeScript
config/        Réglages non secrets
dev/           Faux GitLab pour le développement
tests/
```

## Phases

1. **Lecture seule** — en ligne, à valider par le groupe.
2. **Actions** : prendre une tâche, créer une idée, changer de colonne, point hebdo ; bot Discord — écrite,
   à déployer.
3. **Automatisations et transparence IA** : récap hebdomadaire, rappels, vue « Transparence IA » — écrite,
   à déployer.
