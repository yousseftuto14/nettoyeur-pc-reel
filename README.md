# 🛡️ YOUSSEF TUTO14 — YOU2SEF TU TO 14 · BUILD 4.5.0

Application **officielle installable** de monitoring, nettoyage et optimisation Windows.
Interface "Aurore" (mauve profond / vert menthe / cyan), moteur de télémétrie séparé,
**33 modules de nettoyage**, analyse du stockage, widgets bureau persistants et outils avancés.

Mise à jour automatique **stable uniquement** : téléchargement atomique, vérification
taille + SHA-256, verrou anti-doublon, notification Windows installer prête.

> 📱 Version Android ensuite — on commence par le PC.

## ⬇️ INSTALLATION

1. Ouvre `C:\Users\youssef\Documents\netoiyage pc\YoussefTuto14`
2. **Double-clique sur `Installateur Youssef Tuto14.exe`**
3. Accepte l'élévation UAC ( obligatoire pour Program Files )
4. Clique sur **INSTALLER**

L'installateur :
- installe dans `C:\Program Files\Youssef Tuto14`,
- crée les raccourcis **Bureau** et **menu Démarrer**,
- ajoute l'entrée dans **Paramètres → Applications** avec *Désinstaller*,
- embarque son propre `Uninstall.exe` (désinstallation toujours disponible),
- lance l'application.

## ⚡ Fluidité

- Pendant le redimensionnement / plein écran, **tous les canvas sont suspendus** : Windows
  déplace les pixels via DWM/GPU, l'application ne redessine plus rien → zéro saccade.
- Les redessins sont regroupés (debounce) et le moniteur tourne dans un thread dédié.
- Jauges animées par interpolation, listes scrollables dessinées à la main.
- Aucun widget Windows natif daté (`ttk.Treeview` supprimé).

## 🎨 Les 9 espaces

| # | Espace | Contenu |
|---|---|---|
| 01 | MONITORING | CPU / RAM / GPU / Réseau / Disque en direct + actions rapides |
| 02 | PROCESSUS | Barres CPU/RAM live, recherche, tri, fermeture sûre, applis protégées |
| 03 | NETTOYAGE | 33 modules, estimation, tout nettoyer, auto-nettoyage au démarrage |
| 04 | DÉMARRAGE | Désactivation réversible + restauration |
| 05 | STOCKAGE | Disques, I/O disque en direct, scan des gros fichiers et dossiers lourds |
| 06 | WIDGETS BUREAU | Création de widgets flottants always-on-top, persistés |
| 07 | OUTILS | Doublons SHA-256 → Corbeille, export journal TXT/JSON/CSV, historique des versions |
| 08 | JOURNAL | Traçabilité complète |
| 09 | À PROPOS | Signature Youssef Tuto14 |

## 🧩 Nouveautés du build 4

- **Stockage** : scan annulable en arrière-plan du profil ou d'un dossier choisi,
  top 150 gros fichiers, top 40 dossiers, envoi à la corbeille (réversible).
- **Widgets bureau v2** : deux interfaces (*COMPACT* barres / *DASHBOARD* courbes),
  plein écran transparent aux clics, verrouillage, mode invisible, redimensionnement
  par la poignée ◢, opacité, menu contextuel clic-droit et barre de contrôle flottante.
  Presets *CPU + RAM*, *TOUT* et *PLEIN ÉCRAN*. Restaurés au démarrage.
- **Démarrage** : correction du bug de désactivation (clé de sauvegarde créée automatiquement).
- **Fluidité** : la liste des processus lit le snapshot du thread au lieu de rescanner
  le CPU dans l'interface, recherche avec débounce 180 ms, canvas allégés.
- **Mode performance** : ferme les apps > 100 Mo + vide le cache DNS en un clic.
- **Rapport système** : export texte complet sur le Bureau.
- **Auto-nettoyage au démarrage** (une fois par jour, caches sûrs uniquement).
- Palette "Aurore" mauve/vert/cyan, plus claire et plus lisible.

## 🧹 33 modules de nettoyage

Quotidien, performance, réseau, confidentialité, navigateurs, graphiques
(DirectX/NVIDIA/AMD/Steam), applications (Discord/Spotify/Teams/VS Code),
développeur (npm/pip/NuGet/Gradle/Maven/Yarn/pnpm/Android), Windows (CBS/DISM/P2P).

## 🔒 Sécurité

Whitelist stricte + garde-fou `System32` / `WinSxS` / Defender, processus système et
sécurité protégés, applis protégées jamais fermées, fichiers verrouillés ignorés,
démarrage réversible, suppression vers la corbeille, journal complet.

## 📁 Fichiers

```
YoussefTuto14/
├── Installateur Youssef Tuto14.exe   ← À double-cliquer
├── build.bat                         ← Recompilation complète
├── lancer.bat
├── installer.py                      ← Program Files + UAC + désinstallation
├── main.py
└── youssef_tuto14/
    ├── app.py / modernui.py          Interface + fluidité
    ├── monitor.py / storage.py       Threads de télémétrie et de scan
    ├── desktop_widgets.py            Widgets bureau persistants
    ├── cleaner.py                    33 tâches sûres
    ├── processes.py / protection.py / startup.py / settings.py
    ├── gpu.py / network.py
    └── config.py / utils.py / version.py
```

## 👤 Auteur

**Youssef Tuto14** — *YOU2SEF TU TO 14* · Build 4.1.0
"Fluide. Propre. Sécurisé."
