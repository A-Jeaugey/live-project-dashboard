# État actuel

Dernière mise à jour : **30 novembre 2026**, après le déploiement.

## Où on en est

**La phase 1 (lecture seule) est en ligne sur le serveur d'Arthur.** Le déploiement a été fait par une session
Claude Code sur ce serveur, à partir de `docs/DEPLOIEMENT.md`. Arthur confirme le 30 novembre 2026 que le
tableau de bord est accessible et que « tout marche ».

Cette session n'a pas poussé de journal ni de mise à jour de ce fichier : le détail de ce qui a été vérifié en réel
(webhook reçu ou interrogation seule, signature HMAC essayée ou non, correctifs éventuels) n'est donc pas consigné
ici. À compléter.

Ce qui existe :

- **Interface** : Aujourd'hui (tuile de l'échéance avec anneaux temps / tâches, équipe, à toi, à surveiller,
  à venir, activité), Tableau, Équipe (une tuile par membre), Échéances, Projet, détail d'une tâche, écran de
  connexion. Utilisable sur téléphone. Apparence choisie par Arthur parmi trois maquettes (`docs/UX.md` §8).
- **Serveur** : lecture de GitLab (issues, labels, jalons, membres, merge requests, pipelines, commits,
  événements), cache en mémoire, interrogation périodique, réception des webhooks, flux temps réel, connexion
  par OpenID Connect réservée aux membres du projet.
- **Déploiement** : `Dockerfile`, `docker-compose.yml` avec tunnel Cloudflare, `.env.example` documenté.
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

## Ce qui reste à confirmer

D'après Arthur, l'image Docker, le tunnel et la connexion par le GitLab de l'école fonctionnent en réel (le tableau
de bord est en ligne et il s'y connecte). Restent à confirmer :

- **Les webhooks envoyés par le vrai GitLab** : onglet **Projet**, tuile « Synchronisation » ; « Webhook reçu »
  si oui, « aucun reçu » si le tableau de bord se contente d'interroger GitLab. La signature HMAC n'a été testée
  que contre la convention Standard Webhooks.
- **Le refus d'un compte qui n'est pas membre du projet**, avec un vrai compte de l'école.
- **Les avatars** : sur le vrai GitLab, ils pointent vers le site de photos de l'école. S'ils ne se chargent pas,
  l'initiale de la personne s'affiche à la place.

## Constats

1. **Le projet GitLab du jeu est toujours vide** (un commit, aucun label, aucun jalon, aucune issue). L'accueil
   affichera donc « Aucune tâche dans GitLab pour l'instant » et la liste de ce qu'il manque. Les labels et les jalons sont à créer à la main
   dans GitLab, ou attendront la phase 2, où l'outil proposera de le faire.
2. **Prendre une tâche ne laisse aucune trace dans le journal d'événements de GitLab.** Le fil d'activité ne
   montre donc que les ouvertures, fermetures, commentaires, merge requests et poussées. Le changement de colonne
   est quand même annoncé en direct par l'interface. Le bot aura besoin de la même détection côté serveur.
3. **Pendant la semaine d'une échéance**, le compte à rebours affiche « cette semaine » plutôt qu'un nombre.

## Décisions

Validées par Arthur le 27 novembre : React + TypeScript, connexion par le GitLab de l'école avec écritures par le
robot du projet, tunnel Cloudflare, les quatre ajouts proposés. Le reste de la proposition est appliqué par
défaut. Apparence : interface en tuiles sur fond graphite, choisie par Arthur (D-021). **En attente d'un avis** :
la numérotation des échéances en « nuits » (D-018). Les quatre autres membres ne se sont pas encore exprimés.
Détail : `docs/DECISIONS.md`.

## À faire par un membre

- [ ] Faire essayer le tableau de bord en ligne aux quatre autres membres.
- [x] Déployer sur le serveur d'Arthur (30 novembre 2026).
- [ ] Vérifier que le webhook GitLab arrive (onglet **Projet**, tuile « Synchronisation »).
- [ ] Créer les salons Discord et activer les notifications natives (`docs/DISCORD_SETUP.md`).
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

Démonstration de la phase 1 au groupe, en ligne. Après validation : **phase 2, les actions**. Le token du
serveur devra alors passer à la portée `api`.

1. Module d'écriture unique : prendre une tâche, créer une idée, changer de colonne ; création des labels et
   des jalons manquants après confirmation.
2. Les mêmes actions dans l'interface (glisser-déposer, touche `I`, bouton « Je prends »), vue « Point hebdo ».
3. Bot Discord : commandes, bouton « Je prends », notifications.
