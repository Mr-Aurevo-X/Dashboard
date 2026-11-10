# Dashboard — Mr-Aurevo-X

Tableau de bord léger des volumes de stockage, thème **Void Glow**.

- Une jauge par volume (interne, amovible, réseau, optique) + jauge totale.
- Adaptatif : un volume branché / retiré apparaît ou disparaît automatiquement (notification).
- Seuils : bleu < 75 %, ambre ≥ 75 %, rouge ≥ 90 %.
- Clic sur une carte = ouvre le lecteur dans l'Explorateur.
- 100 % local, aucune connexion réseau. Seule dépendance : `pywebview` (disques lus via kernel32).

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
