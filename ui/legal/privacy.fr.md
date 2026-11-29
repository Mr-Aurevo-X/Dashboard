Politique de confidentialité — Dashboard
Éditeur : Mr-Aurevo-X · Produit : Dashboard
Copyright © 2026 Mr-Aurevo-X. Tous droits réservés.

1. Collecte par l’éditeur : aucune
Mr-Aurevo-X ne collecte pas de données personnelles sur ses serveurs. Pas de compte, pas d’analytique, pas de télémétrie de plantage, pas d’envoi d’usage en arrière-plan.

Sans fichier côté éditeur, les droits d’accès ou d’effacement qui supposent un traitement chez Mr-Aurevo-X ne s’appliquent pas. Vous pouvez désinstaller Dashboard et supprimer les dossiers indiqués dans À propos.

2. Ce qui reste sur la machine
L’exécution est locale (Python + WebView2). Les compteurs, la capture d’en-têtes Npcap et les bases GeoLite2 (pays, ASN) ne quittent pas le PC. La capture ne démarre qu’avec l’onglet Connexions et rien n’est enregistré depuis elle.

Données Dashboard : %LOCALAPPDATA%\Mr-Aurevo-X\Dashboard (liste noire, chemin K-9, clé MaxMind si vous en avez créé une pour le script de rafraîchissement des bases). Préférences partagées avec les autres apps Mr-Aurevo-X : %LOCALAPPDATA%\Mr-Aurevo-X\user-settings.json (langue, case de vérif des mises à jour). La fenêtre garde aussi quelques réglages locaux (onglet, seuil, noms de ventilateurs).

3. Réseau (ce n’est pas de la télémétrie éditeur)
- Case « Vérifier les mises à jour » cochée : une lecture de la dernière release https://github.com/Mr-Aurevo-X/Dashboard-Releases au démarrage. Pas de téléchargement. Case décochée : cet appel n’a pas lieu. La case est partagée avec les autres apps qui utilisent le même fichier de préférences.
- Onglet Connexions, option noms d’hôtes : le résolveur DNS du système. La question part vers le DNS que Windows utilise, pas vers un serveur Mr-Aurevo-X.
- Script tools\download_geo.bat, lancé par vous : envoie la clé MaxMind à MaxMind pour remplacer les bases déjà présentes. Dashboard lui-même ne fait pas cet appel.
- Discord : ouvre le site Discord. Dons crypto : copie de l’adresse dans le presse-papiers, sans navigation.

4. Soutien
Un clic Discord quitte l’app (politique de Discord). Les dons crypto restent une copie locale.

5. Contact
GitHub : https://github.com/Mr-Aurevo-X
Discord (facultatif) : https://discord.com/users/406891052516114442
