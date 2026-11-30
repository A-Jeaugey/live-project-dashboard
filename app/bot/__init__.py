"""Bot Discord du projet.

- `notifications` : ce qu'il faut annoncer dans `#tableau` et sous quelle forme (fonctions pures) ;
- `accounts` : correspondance entre comptes Discord et comptes GitLab (fonctions pures) ;
- `service` : les commandes, sans dépendre de Discord (testables) ;
- `runner` : le branchement sur discord.py, démarré par l'application si DISCORD_BOT_TOKEN est rempli.

Le bot n'écrit dans GitLab qu'à travers `app.actions`, comme le tableau de bord.
"""
