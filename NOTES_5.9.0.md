# The Golden Clean 5.9.0 — notes locales (PC)

Mission PC uniquement, version **stable** (aucune bêta). Conformément à la
consigne explicite de l'utilisateur : **aucune publication**, aucun changement
de profil GitHub, de site github.io ni de `README.md` (la Règle 251 est suspendue
pour cette intervention), et **aucun build PyInstaller**.

## 1. Version

`5.8.0` → `5.9.0` dans `youssef_tuto14/config.py`, `version.py`, `__init__.py`,
`installer.py`, les exemples de la Console Dev (`ex. 5.9.0`,
`placeholder_text="5.9.0"`), `USER_AGENT` de l'updater (`/5.9`) et les assertions
des smoke tests 5.4, 5.6, 5.7 et 5.8. Les releases factices des smokes ont été
décalées (`v6.0.0` / `v5.9.0`) pour rester plus récentes que la version locale.
Les commentaires historiques décrivant des fonctions déjà livrées et les notes
des versions précédentes n'ont pas été réécrits.

Identifiants techniques conservés sans changement : espace de noms Python
`youssef_tuto14`, clés de réglages existantes (ajouts seulement), `GITHUB_REPO`,
IDs/canal de dépôt, empreinte GPG
`DE5E0B8823480D26ED4573B877432C7527C78345`, clé de registre `TheGoldenClean`,
chemins sous `%APPDATA%\The Golden Clean`, liste blanche et protections système.

## 2. Ajouts livrés

### 1. Bouton d'urgence

- Nouveau module `youssef_tuto14/emergency.py` : registre borné et thread-safe
  de callbacks d'arrêt, exceptions isolées et journalisées.
- Bouton **ARRÊT D'URGENCE** toujours visible dans la barre latérale, avec
  info-bulle, libellé d'accessibilité par le texte et zone de 44 px de haut.
  Un clic : annule les événements des scans (doublons, comparateur, carte
  thermique, arborescence, USB, benchmark, LAN, recherche), annule les timers
  `after()` non critiques (auto-nettoyage, vérification de mise à jour,
  debounce, surveillance dev, redimensionnement), désarme le minuteur de
  session, désactive les actions de nettoyage en attente et revient à
  l'accueil. Le bouton **RÉACTIVER LES ACTIONS** permet une reprise explicite.
- `cleaner.clean_tasks()` / `clean_task()` / `_delete_path()` acceptent un
  `stop_event` : l'arrêt se fait **entre deux éléments entiers**, jamais au
  milieu d'une suppression. Une opération interrompue est enregistrée dans
  `clean_history.json` avec la source `arrêt d'urgence (partiel)` ; le rapport
  de l'onglet NETTOYAGE et le journal disent explicitement combien d'éléments
  déjà supprimés sont irréversibles. Aucun thread n'est tué brutalement.

### 2. Historique des suggestions

- Nouveau module `youssef_tuto14/suggestion_history.py` :
  `%APPDATA%\The Golden Clean\suggestion_history.json`, **fichier distinct** de
  `clean_history.json`, verrou, écriture atomique, 400 entrées maximum,
  horodatage ISO local, événements `accepted` / `ignored` uniquement.
- Bouton **IGNORER CES SUGGESTIONS** dans NETTOYAGE ; « COCHER » journalise
  l'acceptation. Aucune décision n'est enregistrée automatiquement et aucun
  nettoyage n'est lancé par ce journal.
- Panneau dans OUTILS avec consultation, export **TXT / JSON / CSV** (cellules
  CSV dangereuses neutralisées) et purge manuelle après confirmation. Zéro
  télémétrie.

### 3. Mode hors ligne forcé

- Réglage persistant `offline_mode` (ajout aux clés existantes), bascule et
  état visible **ON/OFF** dans À propos.
- Nouveau module `youssef_tuto14/offline.py` : point de contrôle central.
  `updater.check_latest()`, `fetch_recent_releases()` et `download_release()`
  refusent tout appel avant création de requête ; la Console Dev
  (`_dev_http_json`, upload, publication) et la sync LAN manuelle sont
  également bloquées. Le démarrage ne programme plus de vérification réseau
  quand le mode est actif.
- Une vérification **explicitement demandée** depuis À propos affiche un
  avertissement clair puis autorise l'appel ; le mock du smoke compte exactement
  les appels (0 en automatique, 1 par demande explicite).

### 4. Carte des modules

- Nouveau module `youssef_tuto14/module_map.py` : exactement les 34 tâches de
  `cleaner.get_tasks()`, identifiants techniques inchangés.
- Vue grille dans OUTILS : recherche instantanée, filtres (Tous, Favoris,
  Activées, Désactivées, Étiquetées), clic sur une carte → détails. L'état
  affiché vient de vraies sources : favoris, étiquettes personnalisées, cases
  cochées de l'interface et dernier résultat lu dans le journal local.
  Sans « Début/Fin nettoyage » lisible, le statut reste `non précisé` / `inconnu`.
- La grille utilise un Canvas à hauteur fixe pour ne pas faire grandir le
  panneau défilant parent ni provoquer de recalcul infini lors d'un rebuild.

### 5. Réparation locale

- Nouveau module `youssef_tuto14/settings_repair.py` : contrôle au démarrage
  (lecture seule + journalisation, aucune restauration automatique) et bouton
  **ANALYSER** dans OUTILS pour `settings.json`, `profiles.json`,
  `widgets.json`, `protected_apps.json` et `task_labels.json`.
- Restauration uniquement depuis une copie locale **datée** validée
  (`backups/preferences/...` ou `backups/settings_repair/...`), confirmation
  explicite, sauvegarde de l'état courant avant écriture, écriture atomique,
  journalisation. Un réglage valide n'est jamais écrasé ; `clean_history.json`
  et tout autre historique ne sont jamais touchés. Les copies de réparation
  sont bornées à 20 dossiers.

## 3. Sécurité inchangée

Whitelist stricte et exclusions, aucun System32/Defender/antivirus/pare-feu,
démarrage réversible, suppressions via la Corbeille, journal complet, mises à
jour HTTPS + taille + SHA-256 + écriture atomique + consentement explicite,
zéro télémétrie. La carte des modules et l'historique des suggestions sont
lecture locale ou décisions explicites ; ils ne lancent aucun nettoyage seuls.

## 4. Validations

Commandes exécutées dans `C:\Users\youssef\Documents\netoiyage pc\YoussefTuto14` :

- `python -m compileall -q youssef_tuto14 installer.py main.py` → exit 0.
- `python smoke_5_4.py` → **181 vérifications, 0 échec**.
- `python smoke_5_6.py` → **62 vérifications, 0 échec**.
- `python smoke_5_7.py` → **89 vérifications, 0 échec**.
- `python smoke_5_8.py` → **167 vérifications, 0 échec**.
- `python smoke_5_9.py` → **176 vérifications, 0 échec** : version/identifiants,
  arrêt d'urgence pendant nettoyage actif avec partiel irréversible, annulation
  de scans et timers puis relance, historique des suggestions (export TXT/JSON/CSV,
  purge, injection CSV neutralisée), mock réseau à zéro appel en mode hors ligne
  puis appel explicite autorisé et averti, carte des 34 modules (filtres/recherche/
  détails), réparation de deux fichiers corrompus avec sauvegarde préalable,
  UI 12 onglets × 4 thèmes × FR/AR × contraste × densité compacte.

## 5. Limites honnêtes

- L'arrêt d'urgence est **coopératif** : il agit entre deux fichiers entiers.
  Ce qui a déjà été supprimé avant le clic reste irréversible ; l'application
  le dit dans le journal et dans l'interface, sans prétendre restaurer ces
  fichiers. Aucun thread n'est terminé de force.
- Le mode hors ligne bloque les appels initiés par l'application. Un clic
  utilisateur sur un lien externe (`webbrowser`) ouvre toujours le navigateur :
  ce n'est pas un appel réseau automatique de l'application. La vérification
  GPG reste manuelle, comme dans les versions précédentes.
- La carte des modules n'invente aucun résultat : un journal absent ou tronqué
  donne `non précisé` / `inconnu`, jamais « succès » supposé.
- La réparation ne peut restaurer que depuis une copie datée locale existante
  et validée ; sans sauvegarde, elle refuse et n'écrit rien. Elle ne répare pas
  les fichiers de l'historique de nettoyage, volontairement hors périmètre.
- Le projet n'étant pas un dépôt Git, aucun `git status` n'a été produit ; le
  contrôle de périmètre a été fait par inventaire des fichiers. Conformément à
  la consigne, site GitHub, profil, `README.md` et build PyInstaller n'ont pas
  été touchés : une vérification séparée par le coordinateur reste nécessaire
  pour la présence publique (Règle 251).
