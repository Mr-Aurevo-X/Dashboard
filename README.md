# Dashboard — Mr-Aurevo-X

Tableau de bord système léger (CPU, RAM, stockage, réseau, connexions), thème **Void Glow**.

### Onglet CPU

- Jauges utilisation (part noyau) et fréquence live, historique 60 s, pic / moyenne.
- Grille par cœur physique → threads logiques (charge + fréquence), distinction P / E sur CPU hybrides.
- Processus, threads, handles, commutations de contexte, interruptions, appels système, file d'attente, zone thermique ACPI si exposée.
- Spécifications : modèle, socket, fréquences base / max, caches L1–L3, jeux d'instructions, carte mère, BIOS.
- Top 12 des processus par CPU (mémoire, threads, handles).

### Onglet RAM

- Jauges mémoire utilisée et validée (commit), historique 60 s.
- Composition physique : utilisée / modifiée / en attente / libre / réservée matériel.
- Disponible, cache, pools paginé / non paginé, compression mémoire, pages/s, défauts de page/s.
- Barrettes (SMBIOS) : emplacement, capacité, type DDR, vitesse, marque, référence, rangs, tension. Alerte si le profil XMP / DOCP / EXPO semble désactivé.
- Fichiers d'échange (taille, utilisation, pic) et top 12 des processus par mémoire privée.

### Onglet Stockage

- Une jauge par volume (interne, amovible, réseau, optique) + jauge totale.
- Adaptatif : un volume branché / retiré apparaît ou disparaît automatiquement (notification).
- Seuils : bleu < 75 %, ambre ≥ 75 %, rouge ≥ 90 %.
- Lancement en administrateur (UAC) pour lire la température SMART des disques SATA ; NVMe aussi. Les boîtiers USB ne la transmettent généralement pas. Si l'UAC est refusé, l'app démarre quand même sans les T° SATA.
- Débit lecture / écriture live par volume (compteurs PDH, rafraîchi chaque seconde) ; l'anneau pulse pendant l'activité.
- Bus (NVMe / SATA / USB) et modèle du disque.
- Clic sur une carte = ouvre le lecteur dans l'Explorateur.

### Onglet Réseau

- Par adaptateur : jauges réception / envoi (échelle log jusqu'à la vitesse du lien), pic, courbe des 60 dernières secondes.
- Totaux reçus / envoyés (depuis le démarrage de l'adaptateur), vitesse du lien, IPv4, IPv6, MAC, type (Ethernet / Wi-Fi).
- Barre latérale : débit total, volume de la session, unité Mo/s ou Mb/s, option adaptateurs virtuels (VPN, Hyper-V…).
- Adaptatif : adaptateur ajouté, connecté ou déconnecté → notification.

### Onglet Connexions (mécaniques de K-9)

- Connexions TCP/UDP actives par programme (tables TCP/UDP de Windows) et débit par connexion via capture **Npcap** (en-têtes seulement, rien n'est stocké). Sans Npcap : liste disponible, débits absents.
- Pays et opérateur (ASN) via les bases **GeoLite2** embarquées (`data/geo`), services reconnus par port, noms d'hôtes par DNS inverse (désactivable).
- Top programmes / pays / services, tableau filtrable (TCP / UDP, recherche).
- Alertes : IP présente dans la liste noire, nouveau programme réseau, programme au-dessus d'un seuil (Mo/s, 0 = désactivé).
- Liste noire importable (`.txt`, une IP par ligne, `#` = commentaire), stockée dans `%LOCALAPPDATA%\Mr-Aurevo-X\Dashboard\blacklist.txt`.
- Bouton « Ouvrir K-9 » si `k9.exe` est trouvé (variable `K9_EXE` ou build release du dépôt K-9).

Aucune télémétrie ; seul le DNS inverse interroge le résolveur système. Seule dépendance : `pywebview` (tout le reste via ctypes : kernel32, ntdll, pdh, iphlpapi, wpcap).

Mode **PRIVÉ** (barre latérale, `Ctrl+Shift+H`) : masque IP, MAC et noms d'hôtes sur tous les onglets.

This product includes GeoLite2 data created by MaxMind, available from <https://www.maxmind.com>.

## Lancer

```bat
pip install -r requirements.txt
Lancer.bat
```

## Build

```bat
Build.cmd
```

→ `Dashboard.exe` (PyInstaller, fenêtré).
