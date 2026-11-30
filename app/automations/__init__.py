"""Automatisations (phase 3) : récap de la semaine, rappels d'échéance, relances.

- `app.core.reminders` décide ce qui est dû (fonctions pures) ;
- `app.automations.messages` écrit les messages (fonctions pures) ;
- `app.automations.runner` fait tourner la boucle et publie par le bot Discord.
"""
