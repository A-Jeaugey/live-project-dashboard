# État actuel

Dernière mise à jour : **30 novembre 2026**, après le déploiement sur le serveur.

## Où on en est

**La phase 1 (lecture seule) est en ligne** sur le serveur d'Arthur, à l'adresse
<https://dashboard.arthurjeaugey.com>, depuis le 30 novembre 2026. La connexion par le GitLab de l'école, les
webhooks (signature HMAC comprise) et le tunnel Cloudflare fonctionnent en réel. Le serveur Discord est organisé
et reçoit les notifications natives de GitLab. Il reste à montrer l'outil au groupe.

Ce qui existe :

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

## Ce qui n'a pas pu être vérifié

- **Un vrai événement de tâche** reçu par webhook puis affiché en direct : le projet n'a encore aucune issue, et
  GitLab refuse même d'envoyer le test *Issue events* dans ce cas. La première issue créée le montrera.
- **Les avatars** : sur le vrai GitLab, ils pointent vers le site de photos de l'école. S'ils ne se chargent pas,
  l'initiale de la personne s'affiche à la place.
- **La connexion des quatre autres membres**, et le refus d'un vrai compte extérieur au projet (vérifié seulement
  contre le faux GitLab).
- **Un vrai redémarrage du serveur.**

## Constats

1. **Le projet GitLab du jeu est toujours vide** (un commit, aucun label, aucun jalon, aucune issue). L'accueil
   affichera donc « Aucune tâche dans GitLab pour l'instant » et la liste de ce qu'il manque. Les labels et les jalons sont à créer à la main
   dans GitLab, ou attendront la phase 2, où l'outil proposera de le faire.
2. **Prendre une tâche ne laisse aucune trace dans le journal d'événements de GitLab.** Le fil d'activité ne
   montre donc que les ouvertures, fermetures, commentaires, merge requests et poussées. Le changement de colonne
   est quand même annoncé en direct par l'interface. Le bot aura besoin de la même détection côté serveur.
3. **Pendant la semaine d'une échéance**, le compte à rebours affiche « cette semaine » plutôt qu'un nombre.
4. **Sur l'instance de l'école, *Issues events* s'appelle *Work item events*** dans la configuration des webhooks
   (version récente de GitLab). L'application accepte les deux (`work_item` dans `app/web/hooks.py`).
5. **Tant qu'aucune issue n'existe, le test *Issue events* échoue côté GitLab** (« Ensure the project has
   issues ») sans rien envoyer. Le test *Push events* s'appuie sur le dernier commit et fonctionne.

## Décisions

Validées par Arthur le 27 novembre : React + TypeScript, connexion par le GitLab de l'école avec écritures par le
robot du projet, tunnel Cloudflare, les quatre ajouts proposés. Le reste de la proposition est appliqué par
défaut. Apparence : interface en tuiles sur fond graphite, choisie par Arthur (D-021). **En attente d'un avis** :
la numérotation des échéances en « nuits » (D-018). Les quatre autres membres ne se sont pas encore exprimés.
Détail : `docs/DECISIONS.md`.

## À faire par un membre

- [ ] Faire essayer le tableau de bord en ligne aux quatre autres membres : chacun se connecte sur
      <https://dashboard.arthurjeaugey.com> avec son compte de l'école.
- [x] Déployer sur le serveur d'Arthur (30 novembre, `docs/DEPLOIEMENT.md`).
- [x] Créer le webhook GitLab et cliquer « Test » (30 novembre, avec signature HMAC).
- [ ] Phase 2 : le token du projet devra passer à la portée `api`. Le token actuel (`read_api`) expire le
      31 août 2027.
- [x] Créer les salons Discord et activer les notifications natives (30 novembre, `docs/DISCORD_SETUP.md`).
- [ ] Retirer au rôle du bot Discord *Gérer les webhooks* et *Gérer les salons*, accordés seulement pour la mise en
      place (*Paramètres du serveur → Rôles → Le surveillant*).
- [ ] Créer dans GitLab les labels `Idée`, `À faire`, `En cours`, les sept labels de domaine et les jalons, ou
      attendre la phase 2.

## Questions encore ouvertes

Les réponses par défaut de la session de cadrage sont appliquées. Restent à trancher avant la phase 2 :

| Question | Réponse par défaut |
|---|---|
| Peut-on créer un projet GitLab « bac à sable » pour essayer les écritures sans toucher au vrai tableau ? | Souhaitable |
| Prendre une tâche déjà prise : remplacer la personne, ou refuser ? | Remplacer après confirmation |
| Le bot publie-t-il toutes les notifications, l'intégration native de GitLab restant en secours ? | Oui |

## Prochaine étape

Démonstration de la phase 1 au groupe sur <https://dashboard.arthurjeaugey.com> : chaque membre s'y connecte
avec son compte de l'école. Après validation : **phase 2, les actions**.

1. Module d'écriture unique : prendre une tâche, créer une idée, changer de colonne ; création des labels et
   des jalons manquants après confirmation.
2. Les mêmes actions dans l'interface (glisser-déposer, touche `I`, bouton « Je prends »), vue « Point hebdo ».
3. Bot Discord : commandes, bouton « Je prends », notifications.
