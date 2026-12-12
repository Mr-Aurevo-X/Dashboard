Politique de confidentialité — Dashboard
Éditeur : Mr-Aurevo-X · Produit : Dashboard
Copyright (C) 2026 Mr-Aurevo-X

1. Collecte par l’éditeur : aucune
Mr-Aurevo-X n’a aucun serveur pour Dashboard et ne collecte aucune donnée personnelle. Pas de compte, pas d’analytique, pas de rapport de plantage, pas d’envoi d’usage. Les droits qui supposent un fichier chez l’éditeur ne s’appliquent pas : il n’y en a pas.

2. Ce qui reste sur le PC
Tout s’exécute en local (Python + WebView2). Les compteurs, les capteurs, la capture d’en-têtes Npcap et les recherches DB-IP (pays, ASN) ne quittent jamais le PC. La capture ne tourne que pendant que l’onglet Connexions est ouvert et rien n’en est enregistré.

Enregistré sur le disque :
- %LOCALAPPDATA%\Mr-Aurevo-X\user-settings.json : langue et case de vérification des mises à jour, partagé avec les autres apps Mr-Aurevo-X.
- Sans droits administrateur : %LOCALAPPDATA%\Mr-Aurevo-X\Dashboard contient la liste noire importée (blacklist.txt) et le dossier WebView2 (WebView2\).
- En administrateur, Dashboard n’écrit rien dans vos dossiers d’utilisateur. Il utilise %ProgramData%\Mr-Aurevo-X\Dashboard, dans des dossiers que seuls les administrateurs peuvent modifier : Data\<identifiant de votre compte Windows> contient la liste noire importée ainsi que la langue et la case de vérification choisies dans ce mode (elles passent avant user-settings.json, qu’il lit toujours) ; WebView2\<identifiant de votre compte Windows> est le dossier WebView2. Une liste noire importée par une version précédente y est copiée une fois.
Les dossiers WebView2 contiennent les fichiers de travail du moteur de la fenêtre ; il tourne en mode privé, aucune donnée de navigation n’y est gardée.
La fenêtre utilise WebView2 en mode privé : les réglages d’affichage (onglet, seuil, noms de ventilateurs, mode PRIVÉ) ne durent que jusqu’à sa fermeture.
Pour tout effacer : désinstaller Dashboard, puis supprimer le dossier Dashboard de %LOCALAPPDATA%\Mr-Aurevo-X, le dossier Dashboard de %ProgramData%\Mr-Aurevo-X (droits administrateur nécessaires) et user-settings.json si aucune autre app Mr-Aurevo-X ne s’en sert.

3. Connexions réseau
- « Vérifier les mises à jour » cochée (par défaut) : au démarrage, une requête HTTPS vers api.github.com pour la dernière release de https://github.com/Mr-Aurevo-X/Dashboard. GitHub (Microsoft) reçoit votre adresse IP ainsi que le nom et la version de l’app. Rien n’est téléchargé. Décochée : aucune requête.
- Onglet Connexions, option noms d’hôtes (activée par défaut, désactivable) : recherches DNS inverses des IP distantes via le serveur DNS de Windows.
- Au clic seulement : la page de release (github.com) et Discord (discord.com) s’ouvrent dans votre navigateur. Les dons crypto copient seulement une adresse dans le presse-papiers.
- Installeur seulement : si WebView2 manque, le programme d’amorçage Microsoft est téléchargé depuis go.microsoft.com ; si vous laissez la case PawnIO cochée, winget télécharge PawnIO depuis sa source officielle ; si Npcap manque et que vous répondez oui, npcap.com s’ouvre dans votre navigateur.
- Scripts du dépôt, quand vous les lancez : tools\download_lhm.bat télécharge LibreHardwareMonitor depuis github.com ; tools\download_geo.bat télécharge les bases DB-IP depuis download.db-ip.com. Dashboard lui-même ne fait aucun de ces appels.

4. Contact
GitHub : https://github.com/Mr-Aurevo-X/Dashboard (issues)
Discord (facultatif) : https://discord.com/users/406891052516114442
