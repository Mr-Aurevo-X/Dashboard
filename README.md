# Dashboard — Mr-Aurevo-X

**v0.8.4** — Tableau de bord système léger (CPU, GPU, RAM, ventilateurs, stockage, réseau, connexions), thème **Void Glow**.

### Onglet CPU

- Jauges utilisation (part noyau), fréquence et température (Tctl/Tdie + CCD sur AMD, package sur Intel), historique 60 s (charge et température), pic / moyenne.
- Grille par cœur physique → threads logiques (charge, fréquence, température par cœur quand le CPU l'expose — les Ryzen n'ont que Tctl/CCD), distinction P / E sur CPU hybrides.
- Processus, threads, handles, commutations de contexte, interruptions, appels système, puissance package, tension cœur.
- Spécifications : modèle, socket, fréquences base / max, caches L1–L3, jeux d'instructions, carte mère, BIOS.
- Top 12 des processus par CPU (mémoire, threads, handles).

### Onglet RAM

- Jauges mémoire utilisée et validée (commit), historique 60 s.
- Composition physique : utilisée / modifiée / en attente / libre / réservée matériel.
- Disponible, cache, pools paginé / non paginé, compression mémoire, pages/s, défauts de page/s.
- Barrettes (SMBIOS) : emplacement, capacité, type DDR, vitesse, marque, référence, rangs, tension. Alerte si le profil XMP / DOCP / EXPO semble désactivé.
- Fichiers d'échange (taille, utilisation, pic) et top 12 des processus par mémoire privée.
- Température des barrettes si elles ont une sonde (SPD TS) ; sinon « sans capteur » (cas de la plupart des DDR4 grand public).

### Onglet GPU

- Jauges utilisation, température (+ hotspot), VRAM et puissance (ou fréquence si la carte ne mesure pas sa puissance), historique 60 s.
- Fréquence mémoire, contrôleur mémoire, ventilateur (tr/min + %), tension, température mémoire, débit PCIe ↓ / ↑, encodeur / décodeur vidéo, énergie consommée depuis l'ouverture (si le pilote l'expose).
- Moteurs (3D, copie, encodage / décodage vidéo), limiteurs de fréquence actifs (puissance, thermique, repos…) expliqués.
- Spécifications : VRAM, pilote, VBIOS, lien PCIe, fréquences max, limite de puissance, seuils thermiques.
- Processus utilisant le GPU (charge + VRAM dédiée).
- NVIDIA via NVML (`nvml.dll` du pilote), complété par LibreHardwareMonitor quand NVML n'a pas le compteur (point chaud, tension, ventilateur en tr/min, débit PCIe). AMD et Intel via LibreHardwareMonitor (température, charge, puissance, ventilateur, fréquences, mémoire quand la carte l'expose). Un compteur absent est grisé, pas une erreur.
- Plusieurs GPU (iGPU + carte dédiée) : sélecteur sous le titre. La carte dédiée est affichée en premier.
- Moteurs et processus via les compteurs Windows, rattachés à la carte choisie quand DXGI fournit son identifiant.
- Mode standard (`Lancer-standard.bat`) : NVML et les compteurs Windows restent disponibles. Si LibreHardwareMonitor ne lit rien sans administrateur, les jauges manquantes sont grisées et un bandeau renvoie vers `Lancer.bat`.

### Onglet Ventilateurs

- Une jauge par ventilateur (tr/min, échelle auto selon la commande PWM), commande en %, pic de session, historique 60 s.
- Ventilateurs carte mère (puce Super I/O) et carte graphique (mode 0 dB signalé). Prises vides masquées (option pour les afficher).
- Noms renommables (double-clic ou ✎, gardés localement).
- Toutes les sondes de température (processeur, carte graphique, carte mère) avec leur historique 60 s, et tensions (+12 V, +5 V, 3,3 V, pile CMOS…) avec écart au nominal. Les sondes génériques non fiables (PCH, VRM MOS, PCIe x1 sur NCT6687D) sont grisées.
- **Lecture seule** : le Dashboard ne modifie jamais la vitesse des ventilateurs.

### Onglet Stockage

- Une jauge par volume (interne, amovible, réseau, optique) + jauge totale.
- Adaptatif : un volume branché / retiré apparaît ou disparaît automatiquement (notification).
- Seuils : bleu < 75 %, ambre ≥ 75 %, rouge ≥ 90 %.
- Lancement en administrateur (UAC) pour lire la température SMART des disques SATA ; NVMe aussi. Les boîtiers USB ne la transmettent généralement pas. Si l'UAC est refusé, ou si on lance `Lancer-standard.bat` / `Dashboard.exe --standard`, l'app démarre sans élévation : un badge **STANDARD** s'affiche, et les lectures qui exigent l'admin (T° SATA, ventilateurs carte mère, couper une connexion) manquent ou échouent proprement. `Lancer.bat` reste le mode administrateur.
- Débit lecture / écriture live par volume (compteurs PDH, rafraîchi chaque seconde) ; l'anneau pulse pendant l'activité.
- Bus (NVMe / SATA / USB) et modèle du disque.
- Clic sur une carte = ouvre le lecteur dans l'Explorateur.
- Santé SMART : badge Bon / Attention / Critique, vie restante et volume écrit (SSD), heures de fonctionnement, secteurs réalloués et en attente (HDD). NVMe via le journal SMART, SATA via SMART READ, USB si le boîtier laisse passer la commande. Lecture admin.

### Onglet Batterie

- Affiché seulement si une batterie est présente.
- Jauges charge et santé (capacité actuelle / capacité d'usine), historique de charge 60 s.
- Puissance, autonomie restante, tension, cycles, technologie.

### Onglet Réseau

- Par adaptateur : jauges réception / envoi (échelle log jusqu'à la vitesse du lien), pic, courbe des 60 dernières secondes.
- Totaux reçus / envoyés (depuis le démarrage de l'adaptateur), vitesse du lien, IPv4, IPv6, MAC, type (Ethernet / Wi-Fi).
- Barre latérale : débit total, volume de la session, unité Mo/s ou Mb/s, option adaptateurs virtuels (VPN, Hyper-V…).
- Adaptatif : adaptateur ajouté, connecté ou déconnecté → notification.

### Onglet Connexions (mécaniques de K-9)

- Connexions TCP/UDP actives par programme (tables TCP/UDP de Windows) et débit par connexion via capture **Npcap** (en-têtes seulement, rien n'est stocké). La capture démarre à l'ouverture de l'onglet et s'arrête quand on le quitte ou quand la fenêtre est masquée. Sans Npcap : liste disponible, débits absents.
- Pays et opérateur (ASN) via les bases **GeoLite2** embarquées (`data/geo`, incluses dans l'exe). Sans elles, l'onglet reste utilisable : pays et ASN vides. Services reconnus par port, noms d'hôtes par DNS inverse (désactivable).
- Top programmes / pays / services, tableau filtrable (TCP / UDP, recherche).
- Alertes : IP présente dans la liste noire, nouveau programme réseau, programme au-dessus d'un seuil (Mo/s, 0 = désactivé).
- Liste noire importable (`.txt`, une IP par ligne, `#` = commentaire), stockée dans `%LOCALAPPDATA%\Mr-Aurevo-X\Dashboard\blacklist.txt`.
- Bouton « Ouvrir K-9 » si `k9.exe` est trouvé. Chemin : variable `K9_EXE`, ou une ligne dans `%LOCALAPPDATA%\Mr-Aurevo-X\Dashboard\k9.path` (`#` = commentaire). Sinon le bouton reste masqué.

### Carte BlackBox (barre latérale)

- Si l'enregistreur de vol **BlackBox** est présent : enregistrement en cours ou non, dernier incident et nombre de rapports, dernières températures relevées.
- Lecture seule de deux petits fichiers écrits par BlackBox : `%ProgramData%\BlackBox\etat.json` (son service, toutes les 10 s) et `%LOCALAPPDATA%\Mr-Aurevo-X\blackbox.json` (emplacement de l'app). Sa base n'est jamais ouverte, rien n'est envoyé à BlackBox.
- « Ouvrir BlackBox » lance `BlackBox.exe` sans les droits administrateur du Dashboard. Sans BlackBox installé, la carte l'indique et le bouton reste inactif.

Aucune télémétrie. Le sélecteur FR | EN est dans la barre latérale (et dans À propos) : il change toute l’interface et enregistre la langue partagée des apps Mr-Aurevo-X. Au démarrage, si la case « Vérifier les mises à jour » est cochée, Dashboard lit la dernière release GitHub (`Mr-Aurevo-X/Dashboard-Releases`) et affiche un bandeau s’il existe une version plus récente. Rien n’est téléchargé. La case est partagée avec les autres apps (`user-settings.json`). Le DNS inverse de l’onglet Connexions, quand il est activé, interroge le résolveur système. Dépendance Python : `pywebview` (tout le reste via ctypes : kernel32, ntdll, pdh, iphlpapi, wpcap, nvml).

Capteurs matériels (températures CPU / carte mère, ventilateurs, tensions) : **LibreHardwareMonitorLib 0.9.6** (MPL-2.0) chargée via pythonnet depuis `bin/`, pilote signé **PawnIO** requis (installé avec LibreHardwareMonitor / FanControl). Récupérer les DLL : `tools\download_lhm.bat` (SHA-256 de chaque DLL, revérifié à chaque lancement du script, y compris si `bin\` existe déjà). Le Dashboard revérifie aussi ces empreintes avant de charger la bibliothèque : une DLL modifiée ou en trop dans `bin\` désactive les capteurs au lieu de s'exécuter en administrateur. Sans elles, ces sections indiquent simplement « capteurs indisponibles ».

Mode **PRIVÉ** (barre latérale, `Ctrl+Shift+H`) : masque IP, MAC et noms d'hôtes sur tous les onglets.

This product includes GeoLite Data created by MaxMind, available from <https://www.maxmind.com>.

Licence du code : **PolyForm Noncommercial 1.0.0** (`LICENSE`). Composants tiers : `NOTICE`. Rafraîchissement facultatif des bases déjà présentes dans `data\geo` : `tools\download_geo.bat` (écrase ces fichiers). Clé MaxMind : `MAXMIND_LICENSE_KEY`, ou `tools\maxmind.key` / `%LOCALAPPDATA%\Mr-Aurevo-X\Dashboard\maxmind.key` (jamais commité). Identifiant de compte facultatif : `MAXMIND_ACCOUNT_ID` (la clé ne passe pas dans l'URL).

## Exe (autre PC)

Release publique : [Dashboard-Releases v0.8.4](https://github.com/Mr-Aurevo-X/Dashboard-Releases/releases/tag/v0.8.4) : `Dashboard-Setup-0.8.4.exe` (recommandé) ou `Dashboard.zip` (portable).  
Nouveau en v0.8.4 : installeur Windows, onglet **Batterie** corrigé sur PC portable (la batterie n'était jamais détectée).  
Prérequis machine (WebView2, PawnIO, Npcap) : voir ce README / `INSTALL.txt` partie A.

Installeur : `Dashboard-Setup-<version>.exe` installe dans `Program Files` (UAC), crée le raccourci du menu Démarrer et un désinstalleur. Il gère les prérequis :
- **WebView2** : détecté ; s'il manque, le programme d'installation officiel de Microsoft est téléchargé et lancé.
- **PawnIO** : détecté ; s'il manque, une case cochée propose `winget install namazso.PawnIO` (paquet officiel, rien n'est embarqué : l'installeur signé de PawnIO n'a pas de droit de redistribution). Sans winget, un message renvoie vers https://pawnio.eu. Jamais installé en mode silencieux.
- **Npcap** : non redistribuable (licence). Seulement détecté ; s'il manque, un message explique que seuls les débits de l'onglet Connexions en dépendent et propose d'ouvrir https://npcap.com.

`Dashboard.exe` n'utilise que l'interface (`ui\`) et les DLL (`bin\`) qu'il embarque : des dossiers posés à côté de l'exe sont ignorés (depuis v0.8.3). Les liens web (release, soutien) s'ouvrent dans le navigateur sans les droits administrateur.

## Lancer (dev)

```bat
pip install -r requirements.txt
tools\download_lhm.bat
Lancer.bat
```

`Lancer.bat` lance `Dashboard.exe` seulement s'il est au moins aussi récent que les sources `host\` et `ui\`. Un fichier Python, HTML, JS ou CSS plus récent relance l'interpréteur. Sans Python, l'exe reste le repli.

Mode standard (sans UAC) : `Lancer-standard.bat`, ou `Dashboard.exe --standard`. Ce lanceur reprend le même choix exe / Python.

`tools\download_geo.bat` est facultatif : il écrase les bases GeoLite2 de `data\geo`.

Guide détaillé : `INSTALL.txt`.

## Build

```bat
tools\download_lhm.bat
Build.cmd
```

→ `Dashboard.exe` (PyInstaller, fenêtré). Le dossier `data` (bases GeoLite2 comprises) est embarqué. `LICENSE` et `NOTICE` sont copiés dans `dist\`. Pour embarquer une copie plus récente : `tools\download_geo.bat` avant `Build.cmd`.

Installeur : `Build.cmd setup` → en plus `dist\Dashboard-Setup-<version>.exe` (Inno Setup 6 ≥ 6.3, kit commun `installer-kit`). Réglages propres à l'app : `installer\installer.json` (AppId permanent, ne jamais le changer) et `installer\dashboard-prereqs.iss` (PawnIO, Npcap). `app.iss`, `prereq-webview2.iss` et `Build-Installer.ps1` sont synchronisés depuis `installer-kit` : ne pas les modifier ici.

Test silencieux (élevé) : `dist\Dashboard-Setup-<version>.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR="C:\Temp\Dashboard-test" /LOG="C:\Temp\Dashboard-setup.log"`, puis `C:\Temp\Dashboard-test\unins000.exe /VERYSILENT`.
