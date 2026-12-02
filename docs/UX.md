# Expérience utilisateur

> Statut : parcours et écrans **validés par Arthur le 27 novembre 2026**, ajouts compris.
> L'apparence a été refaite plusieurs fois ; la direction actuelle, choisie par Arthur, est décrite en section 8.
> Les éléments marqués *(ajout proposé)* ne figuraient pas dans le cahier des charges ; ils ont été acceptés.

## 1. Idées directrices

1. **Une question par écran.** Chaque écran répond à une question que quelqu'un se pose vraiment :
   « où en est-on ? », « qu'est-ce que je prends ? », « de quoi parle-t-on lundi ? », « est-on prêts pour la
   soutenance ? ».
2. **Ce qui demande de l'attention remonte tout seul.** Personne ne devrait avoir à chercher une merge request
   oubliée ou une tâche qui dort : ces cas sont regroupés en haut de l'écran d'accueil.
3. **Les gestes fréquents en une action.** Noter une idée : une ligne et Entrée. Prendre une tâche : un clic.
4. **Discord pousse, le dashboard montre.** Discord apporte l'information là où le groupe discute déjà et permet
   les micro-actions. Le dashboard sert à voir l'ensemble, trier et préparer.
5. **Le vide est un état normal.** Pas de pipeline, pas de jalon, pas d'`AI_LOG.md` : chaque écran dit ce qui
   manque et comment y remédier, sans message d'erreur.

## 2. Navigation

Sept entrées, dans la barre du haut. Sur téléphone, la barre passe sous le logo et défile horizontalement ;
l'onglet courant y reste toujours visible.

| Entrée | Question | Contenu du cahier des charges couvert |
|---|---|---|
| **01 Aujourd'hui** | Où en est-on, et qu'est-ce qui m'attend ? | Compte à rebours, temps contre tâches, qui fait quoi, alertes, activité récente, version jouable |
| **02 Tableau** | Qu'est-ce que je prends ? | Tableau des tâches, filtres, actions |
| **03 Équipe** | Qui fait quoi ? | Qui travaille sur quoi, membres sans tâche, tâches dormantes |
| **04 Échéances** | Est-on prêts ? | Jalons, comptes à rebours, avancement, bilan à copier |
| **05 Projet** | Le dépôt est-il en bonne santé ? | Dernière version jouable, merge requests en attente, pipelines, journal complet, état de la synchro |
| **Transparence IA** (phase 3) | Comment utilise-t-on l'IA ? | Lecture d'`AI_LOG.md` et des commits `[IA]`, répartitions |
| **Guide** *(ajout demandé)* | Comment ça marche ? | Mode d'emploi du groupe : la vie d'une tâche, le tableau de bord, Discord, les branches et les merge requests |

Les cinq échéances à préparer sont numérotées **nuit 1 à nuit 5** (le projet s'appelle *5 Nights at EPITA* et il
reste exactement cinq échéances). Le nom complet de l'échéance reste toujours affiché à côté.

Deux vues sans entrée dans le menu, ouvertes depuis l'accueil, la palette de commandes ou un lien Discord :
**Point hebdo** *(ajout proposé)* et **détail d'une tâche**.

Dans toute l'interface, un indicateur « GitLab · à jour il y a N s » montre la fraîcheur des données. Si GitLab ne
répond plus, il devient « dernière synchro il y a N min » et les actions d'écriture sont désactivées.

## 3. Parcours principaux

### 3.1 Arriver le matin et voir où en est le projet

1. Ouvrir le dashboard : la session est encore valide, on arrive directement sur **Aujourd'hui**.
2. Lire, de haut en bas, sans cliquer :
   - le compte à rebours de la prochaine échéance et l'avancement de son jalon ;
   - la frise des cinq échéances ;
   - **Demande de l'attention** : merge requests en attente de relecture depuis plus de 48 h, tâches en cours
     sans activité depuis 14 jours, membres sans tâche en cours, tâches à trier ;
   - **À toi** : ses tâches en cours et les relectures qu'on attend de soi ;
   - **Depuis ta dernière visite** : ce qui a bougé depuis le dernier passage ;
   - **Qui fait quoi** et la **dernière version jouable**.
3. Si quelque chose demande une action, un clic ouvre la tâche ou la merge request concernée.

Zéro clic pour l'état du projet, un clic pour agir.

### 3.2 Prendre une tâche

Depuis le dashboard :

1. Aller sur **Tableau** (ou touche `M` pour filtrer « mes tâches », filtres par domaine et jalon si besoin).
2. Cliquer **Je prends** sur une carte de la colonne « À faire ».
3. La carte passe immédiatement dans « En cours » avec son avatar ; GitLab est mis à jour (assignation et label).
   En cas d'échec, la carte revient à sa place avec un message clair.
4. *(ajout proposé)* Dans le détail de la tâche, le nom de branche conforme à la convention
   (`type/numéro-sujet`) est prêt à être copié.

Depuis Discord : cliquer **Je prends** sous la notification d'une nouvelle tâche, ou taper `/prends 12`.

Si la tâche est déjà prise par quelqu'un d'autre, on la **rejoint** : une tâche peut avoir plusieurs personnes,
et personne n'est retiré.

### 3.3 Noter une idée en quelques secondes

- **Dashboard** : touche `I` depuis n'importe quel écran (ou le champ « Noter une idée » de la barre du haut),
  taper la phrase, Entrée. L'idée apparaît en tête de la colonne « Idées ». Terminer par `#son` (ou un autre
  domaine) pose le label de domaine.
- **Téléphone** : bouton « Noter une idée » toujours visible en bas du tableau.
- **Discord** : `/idee <texte> [domaine]`, sans quitter la conversation ou le vocal.

Dans les trois cas, c'est une issue GitLab avec le label `Idée`, créée en moins de dix secondes.

### 3.3 bis Créer une tâche déjà décidée *(ajout demandé)*

Quand le groupe sait déjà qu'une chose est à faire, elle n'a pas à passer par la colonne des idées.

1. Touche `T` depuis n'importe quel écran (ou « ＋ » en tête de la colonne « À faire », ou la palette, ou la
   bascule « Idée / Tâche » de la saisie d'idée).
2. Le titre, puis, au choix : le domaine, l'échéance (parmi celles à venir dont le jalon existe dans GitLab) et
   « Fini quand… », le critère qui permettra de dire que c'est terminé.
3. Entrée. La tâche apparaît dans « À faire », sans personne dessus, avec son bouton « Je prends ».

Dans GitLab : une issue avec le label `À faire`, le label de domaine, le jalon de l'échéance, et une description
qui commence par « **Fini quand :** … », suivie de « Créée par @compte depuis le tableau de bord ».

Le domaine et l'échéance d'une tâche existante se changent dans son détail (deux listes), y compris pour une
idée notée en une ligne ou une tâche venue de Discord.

### 3.4 Préparer le point hebdomadaire

1. Le lundi matin, le bot poste le **récap hebdomadaire** dans `#annonces-projet`, avec un bouton vers la vue
   **Point hebdo**.
2. La vue **Point hebdo** *(ajout proposé)* met sur un seul écran, dans l'ordre de la discussion :
   - **Fait cette semaine** ;
   - **En cours**, avec les blocages visibles (relecture en attente, tâche dormante) ;
   - **Prochaine échéance** et ce qu'il reste pour son jalon ;
   - **Idées à trier** : pour chaque idée, « On la fait » (passe en « À faire ») ou « Abandonner » (ferme
     l'issue). Ne rien faire laisse l'idée en idée ;
   - **Qui prend quoi** : les tâches « À faire » sans personne, et les membres disponibles.
3. *(ajout proposé)* **Copier le compte rendu** produit un résumé Markdown à coller dans `#général` ou dans le
   cahier de suivi.

Pourquoi une vue dédiée : sans elle, la personne qui partage son écran doit passer par quatre écrans et refaire
les mêmes filtres chaque lundi.

### 3.5 Préparer une soutenance

1. Aller sur **Échéances**, choisir la soutenance.
2. La page du jalon donne :
   - le compte à rebours et l'avancement (faites / en cours / à faire) ;
   - l'avancement **par domaine**, pour repérer un domaine en retard ;
   - **ce qu'il reste**, tâches en cours d'abord ;
   - **qui a fait quoi** (tâches fermées et en cours par personne) ;
   - **ce qu'on montrera** : la dernière version jouable ;
   - l'**usage de l'IA sur la période**, avec un lien vers la vue complète.
3. *(ajout proposé)* **Copier le bilan** produit un résumé Markdown réutilisable dans le rapport ou les diapositives.
4. Le jour de la soutenance, la vue **Transparence IA** se montre au jury depuis le compte d'un membre.

## 4. Écrans

La référence est l'application elle-même, lancée avec des données d'exemple (`README.md`), et les captures de
`docs/apercu/`.

### 4.1 Aujourd'hui

L'accueil est une grille de tuiles (« widgets ») :

- **Tuile de l'échéance** (la plus grande, presque noire) : nom de l'échéance, « semaine du … », pastille de
  verdict, et deux **anneaux** concentriques : l'extérieur montre la part du temps écoulée depuis l'échéance
  précédente, l'intérieur les tâches rendues du jalon (les tâches en cours en plus clair). À côté, le nombre de
  jours restants en très gros. En bas, un résumé d'une à trois phrases calculées, sans IA.
  Verdict selon l'écart entre temps et tâches : « en avance », « dans les temps », « un peu en retard » (plus de
  8 points), « en retard » (plus de 25 points).
- **Équipe** : une ligne par membre avec sa tâche en cours ou « rien en cours », et une pastille d'état
  (en cours, en relecture, relecture en retard, jours sans activité, tâches libres).
- **À toi** : ses tâches en cours, les relectures qu'on attend de soi, ses merge requests en attente.
- **À surveiller** : relectures en retard, tâches qui dorment, membres sans tâche, tâches à trier.
- **À venir** : les trois échéances suivantes en petites tuiles, avec leur compte à rebours et un mini-anneau
  d'avancement.
- **Activité** : les derniers événements depuis la dernière visite, une ligne chacun.
- **Version jouable**, avec un bouton **Jouer dans le navigateur** quand l'aperçu web du jeu est publié (son
  adresse se règle dans `config/projet.toml`, `[version_jouable] url_web`), et une tuile **Mise en place** s'il
  manque des labels ou des jalons dans GitLab.

### 4.2 Tableau

- Quatre colonnes : **Idées**, **À faire**, **En cours**, **Fait** (issues fermées depuis 14 jours, réglable).
- Fiche : numéro, titre, domaine (pastille de couleur **et** nom), personnes assignées, compte à rebours du jalon.
  Signaux : « à trier », « N j sans activité », état de la merge request liée.
- Filtres : personne, domaine, échéance, « mes tâches » (touche `M`). Les filtres sont dans l'URL : un lien filtré
  se partage.
- Actions (phase 2) :
  - **Je prends** sur les fiches « À faire » sans personne ;
  - **glisser une fiche** d'une colonne à l'autre, à la souris (au clavier et au doigt : depuis le détail) ;
  - **créer une tâche** directement dans « À faire » : touche `T`, ou « ＋ » en tête de la colonne « À faire »
    (parcours 3.3 bis) ;
  - **noter une idée** : bouton « ＋ Idée » en haut de chaque écran, « ＋ » en tête de la colonne Idées, ou touche
    `I` partout ; un « #domaine » à la fin du texte pose le domaine.
  Chaque action s'affiche tout de suite, puis est confirmée ou annulée selon la réponse de GitLab. Si le token du
  serveur ne peut pas écrire, un bandeau « Lecture seule » l'explique et les boutons disparaissent.
- **Détail d'une tâche** (panneau latéral) : « Je prends », « Je m'y mets aussi » si quelqu'un l'a déjà,
  « Me retirer » ou « Rendre la tâche » si j'y suis, « Rouvrir », « Marquer fait » (après confirmation),
  changement de colonne, rangée « Qui est dessus » (un clic ajoute ou retire un membre), puis domaine et échéance
  (deux listes, qui écrivent dans GitLab dès qu'on choisit), cases cochées, nom de branche à copier, merge
  requests, description et commentaires.
- **Commenter depuis le détail** *(ajout demandé)* : un champ sous les commentaires, `Ctrl`/`⌘` + `Entrée` ou
  « Commenter » pour envoyer, Markdown accepté. `Échap` dans un champ rempli ne ferme pas le détail. Dans GitLab,
  le commentaire est attribué au robot du token (D-009) : il commence donc par la signature « **Prénom**
  (`compte`), depuis le tableau de bord : », que le tableau de bord retire à l'affichage pour rendre le
  commentaire à la personne, avec la mention « depuis le tableau de bord ». La signature n'est crue que si
  l'auteur GitLab est un robot. Une ligne qui commence par « / » est désamorcée : sinon GitLab l'exécuterait
  comme une commande (`/close`…) au nom du robot.
- **Une tâche peut être à plusieurs.** Prendre une tâche déjà prise, c'est la rejoindre : personne n'est retiré.
  Retirer quelqu'un d'autre que soi demande une confirmation.

Règles de colonnes et de déplacement : voir section 7.

### 4.2 bis Point hebdo

Ouvert depuis « Point hebdo → » (accueil, tuile Équipe) et depuis le tableau. Dans l'ordre de la réunion :

- la prochaine échéance (anneaux, verdict, tâches restantes) ;
- **Fait depuis lundi** ;
- **En cours**, avec ce qui bloque (jours sans activité, relecture en retard) ;
- **Idées à trier** : « On la fait » (passe en « À faire ») ou « Abandonner » (ferme l'issue, après confirmation) ;
  ne rien faire laisse l'idée en idée ;
- **Qui prend quoi** : les tâches « À faire » sans personne, et un bouton par membre pour l'attribuer ;
- **Copier le compte rendu** : un résumé Markdown à coller dans Discord ou le rapport.

### 4.3 Équipe

- Une carte par membre : tâches en cours, merge requests ouvertes, relectures attendues, dernière activité.
- Les membres sans tâche en cours sont marqués « Disponible ».
- Liste des tâches en cours sans activité depuis plus de 14 jours.

### 4.4 Échéances

- Frise complète du calendrier officiel, échéances passées comprises.
- Pour chaque échéance : `J-N` jusqu'au lundi de la semaine, jalon GitLab associé, avancement.
- Si des labels ou des jalons manquent dans GitLab, la tuile « Mise en place » (accueil, échéances, projet) propose
  « Créer dans GitLab » : une confirmation liste exactement ce qui sera créé, et rien n'est créé sans elle.
- Page de jalon : voir parcours 3.5.

### 4.5 Projet

- **Dernière version jouable**. Règle configurable :
  - `pipeline` (défaut) : dernier pipeline réussi sur `main` ;
  - `tag` : dernier tag correspondant à un motif (par exemple `jouable-*`) ;
  - `commit` : dernier commit de `main`.
  S'il n'existe aucun pipeline, l'écran l'indique en clair et affiche le dernier commit de `main`.
- **Merge requests en attente de relecture**, avec leur ancienneté ; au-delà de 48 h, elles sont mises en avant.
- **Pipelines récents**, ou « Aucun pipeline pour l'instant ».
- **Fil d'activité** complet, filtrable par type.

### 4.6 Transparence IA

Onglet **IA**. Vue destinée au jury : sobre, lisible en projection, sans rien d'interactif à comprendre.

- Source : `docs/ai/AI_LOG.md` du repo du jeu et commits dont le titre contient `[IA]`. La page affiche le fichier
  tel qu'il est sur la branche principale. L'outil n'y écrit jamais directement : il peut seulement proposer,
  dans une merge request, ce qu'une personne déclare avoir vérifié (voir « À compléter par toi » ci-dessous).
- En tête : le nombre de sessions consignées, la période couverte, le nombre de personnes et de commits marqués.
- Répartition des sessions **par niveau** (N1 à N4, dans cet ordre), **par personne**, **par dossier** (premier
  dossier des fichiers cités, les six premiers puis « Autres dossiers ») et **dans le temps** (par semaine). Une
  session faite à deux compte pour chacune des deux personnes.
- **Tableau des sessions**, la plus récente en premier, avec un lien vers le journal de chaque session.
- Lignes mal formées : listées dans un encadré « N lignes à corriger », avec leur numéro et la raison. Elles ne
  sont pas comptées ; le reste s'affiche normalement.
- **Commits marqués `[IA]`** de la branche par défaut.
- Si le fichier n'existe pas encore : l'écran l'indique et rappelle le format attendu (les neuf colonnes, les
  quatre niveaux).
- Le détail d'une échéance (écran Échéances) rappelle l'usage de l'IA sur la période, avec un lien vers cette vue.
- **Deux colonnes, deux auteurs** *(décision D-027)* : « Ce que l'IA a constaté » est écrit par l'IA en fin de
  session (ce qu'elle a vu la personne décider, essayer ou faire corriger) ; « Ce que l'humain a vérifié ou
  modifié » n'est écrit que par la personne. Le tableau des sessions les montre côte à côte. Un registre encore à
  l'ancien format (huit colonnes, sans le constat de l'IA) reste lu : la colonne de l'IA n'est alors pas affichée.
- **À compléter par toi** *(ajout demandé, décision D-026)* : une tuile visible seulement par un membre qui a des
  lignes où la colonne « Ce que l'humain a vérifié ou modifié » est vide ou dit encore « à compléter ». Pour
  chacune : la date, ce que l'IA a fait, les fichiers, le journal, le constat de l'IA en lecture seule et
  étiqueté « écrit par l'IA », et un champ vide pour la personne (prérempli seulement si la cellule contient
  déjà autre chose qu'une mention d'attente, comme dans l'ancien format).
  « Envoyer en relecture » ne touche pas à la branche principale : le serveur fait un commit au nom de la
  personne sur une branche `docs/registre-prenom-nom` et ouvre une merge request, qu'un autre membre fusionne.
  Tant qu'elle est ouverte, la ligne est marquée « proposé » avec un lien ; une deuxième ligne complétée entre-temps
  s'ajoute à la même merge request. On ne complète que ses propres lignes. Le texte tient sur une ligne, sans
  barre verticale, en 600 caractères au plus. Si le token du serveur n'a pas le rôle Developer, la tuile
  s'affiche quand même, grisée, avec la raison.

Graphiques : une seule série par graphique, donc une seule couleur et pas de légende ; les valeurs sont écrites
en clair à côté des barres ; une infobulle (survol ou clavier) ajoute la part du total. Le tableau des sessions
donne tout le détail sans avoir à survoler quoi que ce soit.

### 4.6 bis Mode d'emploi

Onglet **Guide**, demandé par Arthur le 1er décembre 2026 : expliquer à un membre qui arrive comment marche
l'ensemble, sans lui faire lire quatre documents. Une seule page, avec un sommaire (à gauche sur ordinateur, en
pastilles qui défilent sur téléphone). Chaque section a une adresse qui se partage : `/guide#git`.

- **En tête** : « Tout part d'une tâche dans GitLab », et le schéma du système (GitLab au centre ; le tableau de
  bord, Discord, le poste de chacun et l'aperçu web autour, avec ce qui circule entre eux).
- **Pour commencer** : quatre étapes ; celles que l'outil peut vérifier sont cochées toutes seules (compte Discord
  relié, tâche en cours).
- **La vie d'une tâche** : les quatre colonnes et ce qui fait passer de l'une à l'autre, puis six étapes, chacune
  avec le geste à faire (tableau de bord, Discord ou Git) et la fiche telle qu'elle apparaît à ce moment-là.
- **Où va quoi ?** : idée, tâche, commentaire, discussion, réunion. La règle : une tâche, c'est quelque chose à
  produire, avec une fin qu'on peut vérifier.
- **Le tableau de bord** : les écrans et la question à laquelle chacun répond, les raccourcis.
- **Discord** : ce qui arrive dans chaque salon et quand, une annonce du bot, les six commandes.
- **Branches, commits, merge requests** : le schéma d'une branche, le format des noms décortiqué, les commandes
  dans l'ordre, à copier.
- **Avec une IA** et **Essayer le jeu**.

Trois principes :

- **Les illustrations sont faites avec la vraie interface** (mêmes classes que les fiches, pastilles et boutons du
  tableau) : si l'apparence change, elles suivent. Elles sont inertes : rien n'y est cliquable.
- **Ce qui se règle n'est pas écrit en dur** : seuils, horaires, noms des salons, labels, branche par défaut et
  adresse de l'aperçu viennent de l'instantané, donc de `config/projet.toml`. La page ne peut pas dire autre
  chose que ce que fait l'outil.
- **La référence reste le `CONTRIBUTING.md` du repo du jeu**, vers lequel la page renvoie. Si une règle du groupe
  change, elle change là-bas d'abord, puis ici (`frontend/src/pages/Guide.tsx`).

### 4.7 Téléphone

- Barre de navigation en bas, zones tactiles d'au moins 44 px.
- Tableau : une colonne à la fois, onglets en haut pour passer de l'une à l'autre. Pas de glisser-déposer : le
  changement de colonne se fait depuis le détail de la tâche.
- Les listes « Aujourd'hui » s'empilent sur une colonne.

## 5. Dashboard ou Discord ?

| Geste | Dashboard | Discord | Pourquoi |
|---|---|---|---|
| Voir l'état du projet | Aujourd'hui | Récap du lundi | Le dashboard pour le détail, Discord pour ne rien rater |
| Noter une idée | `I` + Entrée | `/idee` | L'idée vient souvent en pleine discussion : il faut pouvoir la noter sur place |
| Créer une tâche décidée | `T` | — | Demande de choisir une échéance et un critère de fin : mieux avec un formulaire qu'en une ligne |
| Changer le domaine ou l'échéance | Détail de la tâche | — | Rare, et mieux avec la tâche sous les yeux |
| Commenter une tâche | Détail de la tâche | — | La conversation libre reste dans les salons ; un commentaire concerne une tâche précise |
| Prendre une tâche, ou la rejoindre | Je prends / Je m'y mets aussi | Bouton ou `/prends` | La notification arrive dans Discord, le bouton évite de changer d'outil |
| Se retirer d'une tâche | Détail de la tâche | — | Rare, et mieux avec la tâche sous les yeux |
| Voir ses tâches | « Mes tâches » | `/moi` | |
| Voir une tâche | Détail | `/issue` | |
| Voir le tableau | Tableau | `/taches` | Sur Discord : une liste compacte, pas un vrai tableau |
| Changer de colonne | Glisser ou détail | — | Geste visuel, plus sûr avec le tableau sous les yeux |
| Trier les idées, répartir | Point hebdo | — | Demande une vue d'ensemble |
| Préparer une soutenance | Échéances | — | Idem |
| Être prévenu | — | Notifications et rappels | Discord est déjà ouvert, le dashboard non |

### Salons

| Salon | Contenu | Volume attendu |
|---|---|---|
| `#tableau` | Issues créées, prises, rendues, fermées, rouvertes (bot, phase 2) ; rappel des tâches dormantes (phase 3) | Moyen |
| `#code` | Merge requests, demandes de relecture, relances après 48 h, pipelines en échec | Moyen |
| `#annonces-projet` | Récap du lundi, rappels d'échéance | Faible, pour que personne ne le mette en sourdine |
| `#builds` | Pipelines | **À créer seulement quand une CI existera** : aujourd'hui le salon resterait vide |

### Comportement des notifications *(à valider)*

- **Un message par tâche, mis à jour** : la notification « nouvelle tâche » est modifiée quand la tâche est prise
  ou fermée, plutôt que de publier un message de plus.
- **Regroupement** : plusieurs changements rapprochés sur la même tâche donnent un seul message.
- **Pipelines** : seuls les échecs sur `main` et le retour à la normale sont annoncés.
- **Mentions** : une personne n'est mentionnée que si on attend quelque chose d'elle (relecture, tâche dormante).

Tel que construit en phase 3 : récap du lundi et rappels d'échéance dans `#annonces-projet`, sans mention ;
relances quotidiennes groupées (un message par salon) dans `#code` et `#tableau`, qui mentionnent seulement les
personnes dont on attend quelque chose. Les merge requests et les pipelines restent annoncés par l'intégration
native de GitLab. Détail : `docs/DISCORD_SETUP.md` §4.

Tel que construit en phase 2 : le message d'une tâche est bien modifié au fil de sa vie ; le bouton « Je prends »
n'apparaît que sous une tâche « À faire » sans personne ; au-delà de huit annonces d'un coup, un seul message de
synthèse ; le bot ne mentionne encore personne. Détail : `docs/DISCORD_SETUP.md` §3.

## 6. Raccourcis et automatismes

| Raccourci | Effet |
|---|---|
| `I` | Noter une idée (en place) |
| `T` | Créer une tâche dans « À faire », avec son domaine, son échéance et son critère de fin (en place) |
| `M` | Filtrer « mes tâches » (en place) |
| `Échap` | Fermer le panneau de détail, la saisie d'idée ou une confirmation (en place) |
| `Ctrl K` / `⌘ K` | Palette : chercher une tâche par numéro (« 12 », « #12 ») ou par mots du titre, sans se soucier des accents ; aller à un écran ; noter une idée ; voir ses tâches. `Entrée` ouvre, `Ctrl`/`⌘` + `Entrée` prend la tâche choisie, `Échap` ferme. Aussi ouverte par la loupe de la barre du haut (en place) |
| `P` | Prendre la tâche sélectionnée : celle dont le détail est ouvert, sinon la fiche qui a le focus clavier. Si quelqu'un l'a déjà, on la rejoint (en place) |

Automatismes :

- Passer une carte en « En cours » assigne la personne qui la déplace si la tâche n'a personne.
- Remettre une carte en « À faire » retire l'assignation.
- `#domaine` à la fin d'une idée pose le label de domaine.
- Les filtres sont conservés dans l'URL.
- Les liens des messages Discord ouvrent directement la tâche dans le dashboard.
- Le bot retrouve seul les identifiants Discord numériques à partir des pseudos connus ; `/lier` ne sert qu'en cas
  de changement de pseudo.
- Le dashboard peut s'installer sur l'écran d'accueil du téléphone (menu du navigateur → « Ajouter à l'écran
  d'accueil »).

## 7. Règles du tableau

### 7.1 Colonne d'une issue

La première règle qui s'applique gagne :

1. issue fermée → **Fait** ;
2. label `En cours` → **En cours** ;
3. label `À faire` → **À faire** ;
4. label `Idée` → **Idées** ;
5. aucun de ces labels → **Idées**, avec la marque « À trier ».

Cas signalés, jamais corrigés en silence :

- plusieurs labels de colonne sur la même issue ;
- `En cours` sans personne assignée ;
- `À faire` avec une personne assignée.

Chaque signalement propose une correction en un clic.

### 7.2 Déplacements

Chaque déplacement est **une seule** requête GitLab sur l'issue.

| Vers | Effet dans GitLab |
|---|---|
| Idées | label `Idée`, retrait de `À faire` et `En cours`, retrait de l'assignation |
| À faire | label `À faire`, retrait de `Idée` et `En cours`, retrait de l'assignation |
| En cours | label `En cours`, retrait de `Idée` et `À faire`, assignation de la personne qui déplace s'il n'y a personne ; les personnes déjà assignées restent |
| Fait | fermeture de l'issue, après confirmation (la voie normale reste la merge request avec `Closes #n`) |
| Depuis Fait | réouverture, puis labels de la colonne d'arrivée |

**Créer une tâche** est une seule requête : l'issue naît avec son label de colonne (`À faire`, ou `Idée`), son
label de domaine, son jalon et sa description. **Changer le domaine ou l'échéance** est une seule requête aussi :
le domaine choisi remplace les labels de domaine que porte l'issue, sans toucher à sa colonne ni à ses autres
labels ; « Aucune » retire le jalon.

**Je prends** équivaut à « vers En cours » en s'ajoutant aux personnes assignées. Une tâche peut avoir
plusieurs personnes : prendre une tâche déjà prise ne retire personne.

**Se retirer** (ou retirer quelqu'un) enlève cette seule personne. Si c'était la dernière d'une tâche « En cours »,
la tâche repart dans « À faire » dans la même requête : une tâche en cours a toujours quelqu'un.

Plusieurs personnes sur une même issue demandent une édition payante de GitLab : c'est le cas de l'instance de
l'école (vérifié en lecture le 30 novembre 2026).

## 8. Apparence : des tuiles sur fond graphite

Choisie par Arthur le 27 novembre 2026 parmi trois maquettes (« produit sombre », « clair épuré », « tuiles »),
avec une consigne : les tuiles, mais pas sur fond blanc.

- **Fond graphite, tuiles un ton au-dessus**, coins très arrondis (22 px), sans bordure ni ombre. Ni blanc
  éclatant, ni noir pur.
- **Une tuile vedette presque noire** pour l'échéance, avec ses anneaux temps / tâches.
- **Des widgets plutôt que des listes nues** : anneaux, mini-anneaux, petites tuiles de dates, compteurs, pastilles
  d'état arrondies.
- **Couleurs porteuses de sens seulement** : citron pour ce qui avance vers l'échéance, bleu pour « en cours »,
  vert pour « fait », ambre pour ce qui traîne, rouge pour ce qui presse.
- **Navigation en pastilles** (contrôle segmenté) en haut de l'écran ; sur téléphone, elle passe sous le logo et
  défile horizontalement.
- **Typographie** : Geist pour le texte et les grands chiffres, Geist Mono pour ce qui se compte ou s'horodate.
  Les polices sont servies par l'application elle-même.
- **Membres** : pastilles rondes pastel à l'initiale, une teinte stable par personne. Pas de photo : celles de
  l'école ne se chargent pas hors de son réseau.
- **Mouvement utile seulement** : voyant de synchronisation, liseré qui s'allume sur ce qui vient de changer, et un
  message « en direct » quand quelque chose se passe dans GitLab.

Contraste suffisant, zones tactiles d'au moins 32 px pour les filtres et 40 px pour les boutons, aucune
information portée par la couleur seule, animations coupées si le système le demande.

### Ce qui a été essayé puis abandonné

1. Maquette initiale, sombre à cartes arrondies : rejetée, trop générique.
2. « Le carnet » (copie d'élève annotée au stylo rouge, papier crème) : construite puis rejetée, même reproche.
3. Le **plan de l'étage** en accueil : construit puis retiré, jugé bizarre et inutile.
4. Le style **« terminal »** (noir, vert fluo, libellés en capitales espacées, sections numérotées, bandes de
   chantier) : rejeté, jugé ni moderne ni original. C'est en effet un style que les générateurs d'interface
   produisent en série.

Leçon retenue : montrer plusieurs directions en images et laisser choisir, plutôt que d'en construire une seule
à l'aveugle.
