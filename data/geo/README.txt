GeoLite2-Country.mmdb et GeoLite2-ASN.mmdb sont fournis ici.
Dashboard.exe les embarque avec le dossier data.

Rafraîchissement facultatif (écrase ces deux fichiers) : tools\download_geo.bat
Clé MaxMind : variable d'environnement MAXMIND_LICENSE_KEY,
ou fichier tools\maxmind.key (ignoré par git),
ou %LOCALAPPDATA%\Mr-Aurevo-X\Dashboard\maxmind.key
Modèle sans secret : tools\maxmind.key.example
Identifiant de compte facultatif : MAXMIND_ACCOUNT_ID
(avec lui, la clé n'est pas mise dans l'URL).
Ne pas committer la clé.

Sans ces fichiers, Dashboard démarre. L'onglet Connexions fonctionne ;
le pays et l'ASN restent indisponibles.

This product includes GeoLite Data created by MaxMind, available from https://www.maxmind.com.
https://www.maxmind.com/en/geolite/eula
