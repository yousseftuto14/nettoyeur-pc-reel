# The Golden Clean 5.8.0 — notes locales (PC)

Mission PC uniquement, version **stable** (aucune bêta). Aucune publication
GitHub, aucun changement de profil GitHub, de site github.io ni de `README.md` :
l'instruction explicite de l'utilisateur suspend la Règle 251 pour cette
intervention. Aucun build PyInstaller n'a été lancé.

## 1. Version

`5.7.0` → `5.8.0` dans `youssef_tuto14/config.py`, `version.py`,
`__init__.py`, `installer.py`, exemples de la Console Dev (`ex. 5.8.0`,
`placeholder_text="5.8.0"`), `USER_AGENT` de l'updater (`/5.8`) et assertions
des smoke tests existants (5.4, 5.6, 5.7). Les releases factices des smokes
ont été décalées (`v5.9.0` / `v5.8.0`) pour rester plus récentes que la version
locale. Les commentaires historiques « 5.7.0 » et `NOTES_5.7.0.md` décrivant
des fonctions déjà livrées n'ont pas été réécrits.

Conservés sans changement : espace de noms Python `youssef_tuto14`, clés de
réglages existantes (ajouts seulement), `GITHUB_REPO`, IDs/canal GitHub,
empreinte et URL de clé publique GPG, clé de registre `TheGoldenClean`, chemins
sous `%APPDATA%\The Golden Clean`, liste blanche et protections système.

## 2. Ajouts livrés

### 1. Nettoyage contextuel

- Nouveau module `youssef_tuto14/suggestions.py` : lit l'heure locale,
  `shutil.disk_usage()` du volume de l'application, `clean_history.json`
  (dernier nettoyage, nombre d'opérations à cette heure) et
  `favorite_tasks.json`. Les suggestions pointent vers des tâches réelles de
  `cleaner.get_tasks()` ; le texte affiché commence toujours par « Suggestion
  basée sur … » et cite la donnée utilisée.
- Aucun chiffre n'est fabriqué : espace libre/total, horodatage et compteurs
  proviennent des API réelles ; un champ absent est affiché comme « aucun » ou
  « non fourni ». Le module n'appelle **jamais** `clean_task()` et ne coche
  aucune case.
- Panneau « Suggestions contextuelles » dans NETTOYAGE, avec boutons
  « Actualiser » et « Cocher (sélection seulement) ». Le nettoyage reste
  déclenché uniquement par le bouton explicite existant et sa confirmation.

### 2. Mode compact

- Réglage persistant `compact_mode` (`settings.py`) et bascule dans À propos.
- Nouveau module `youssef_tuto14/compact.py` : hauteur des grands boutons
  resserrée (plancher à 30 px), coins moins arrondis, grands titres réduits de
  2 points (plancher à 14). Les petits boutons, les polices de lecture et les
  zones de texte ne sont pas touchés.
- Application **en place** sur les widgets existants, sans `destroy()`, sans
  `_rebuild_ui()` et sans déplacement des conteneurs ; réappliquée seulement
  après une reconstruction déjà décidée par un thème ou une langue. Vérifié
  avec les 4 thèmes, FR/AR, contraste élevé et mode dyslexie.

### 3. Étiquettes personnalisées

- Nouveau module `youssef_tuto14/task_labels.py` :
  `%APPDATA%\The Golden Clean\task_labels.json`, verrou `threading.Lock`,
  écriture atomique temporaire + remplacement, repli sûr si le JSON est cassé.
- Clés acceptées : identifiant de tâche connu ou `category:<catégorie>` dans un
  espace séparé. Validation stricte : 60 caractères maximum, caractères
  contrôlés (pas de balise, chemin ou séparateur), couleur `#RRGGBB` uniquement,
  100 clés maximum.
- Boîte de dialogue « Personnaliser les étiquettes » dans NETTOYAGE : choix de
  la tâche/catégorie, nom, couleur, aperçu, enregistrer / réinitialiser / fermer.
  Seul l'affichage change : identifiants techniques, chemins, whitelist et
  moteur de nettoyage sont intacts.
- `preferences_io.py` inclut désormais `task_labels.json` dans l'export/import
  signé (avec sauvegarde préalable et confirmation existante).

### 4. Commandes vocales

- Nouveau module `youssef_tuto14/voice.py` : sur Windows uniquement,
  `Add-Type -AssemblyName System.Speech` depuis un script PowerShell **fixe**
  (aucune entrée utilisateur interpolée), moteur `fr-*` privilégié si installé.
- Bouton « ÉCOUTER » en push-to-talk : un clic = une phrase, délai maximal et
  fermeture du processus ; aucune écoute continue. Si System.Speech ou un
  moteur vocal manque, le bouton est désactivé avec un message explicite.
- Parseur FR borné : « analyser », « nettoyer le cache », « lister les tâches »,
  « arrêter ». Toute commande de nettoyage affiche un résumé exact (noms réels
  des tâches, aucun chiffre estimé) et demande une confirmation avant action.
  Aucun son n'est envoyé en ligne, aucune télémétrie.

### 5. Assistant mise à jour

- Nouveau guide dans À propos : HTTPS GitHub, stable uniquement, taille et
  SHA-256 vérifiés automatiquement avant téléchargement puis avant lancement,
  consentements explicites, élévation UAC annulable.
- **Vérification GPG automatique : NON.** Le guide l'écrit explicitement et
  renvoie vers la clé publique et les commandes `gpg --verify` existantes.
- Les deux dernières releases sont lues par `updater.fetch_recent_releases()`
  hors thread UI (file + lecture sur le thread UI), avec tag, date, taille,
  SHA-256 et notes réels ; état vide explicite si le réseau échoue. Boutons
  « Actualiser les releases », « Ouvrir les releases GitHub » et « Voir la clé
  publique ».

## 3. Sécurité inchangée

Whitelist stricte et exclusions, aucun System32/Defender/antivirus/pare-feu,
démarrage réversible, suppressions via Corbeille, journal complet, mises à jour
HTTPS + taille + SHA-256 + écriture atomique, consentement explicite avant
téléchargement et installation, zéro télémétrie. Les suggestions et la voix ne
lancent jamais de nettoyage sans sélection/confirmation explicite.

## 4. Validations

Commandes exécutées dans `C:\Users\youssef\Documents\netoiyage pc\YoussefTuto14` :

- `python -m compileall -q youssef_tuto14 installer.py main.py` → exit 0.
- `python smoke_5_4.py` → **181 vérifications, 0 échec**.
- `python smoke_5_6.py` → **62 vérifications, 0 échec** (signature GPG, fond
  photo, updater stable/taille/SHA-256, 12 onglets × 4 thèmes × FR/AR).
- `python smoke_5_7.py` → **89 vérifications, 0 échec** (favoris, permissions,
  dyslexie, comparateur, sons, non-régression updater).
- `python -u smoke_5_8.py` → **167 vérifications, 0 échec** : version 5.8.0,
  suggestions factuelles sans action, compact sans déplacement de frame,
  étiquettes validées/atomiques, voix (parseur, refus/accord), assistant MAJ
  (données réelles + état vide + liens), updater stable uniquement avec taille
  et SHA-256, UI 12 onglets × 4 thèmes × FR/AR × contraste × densité compacte.

## 5. Limites honnêtes

- La densité compacte resserre les boutons et grands titres ; elle ne
  réorganise pas les grilles ni les cartes (pour garantir l'absence de
  décalage). Les cibles restent à 30 px minimum.
- La qualité de la reconnaissance vocale dépend du moteur System.Speech
  installé et de sa langue ; le script ne promet pas une précision FR parfaite.
  « Arrêter » met fin à l'écoute en cours : il n'interrompt pas un nettoyage
  déjà lancé, qui reste arrêtable uniquement par l'interface existante.
- L'assistant affiche les données fournies par l'API GitHub ; il ne vérifie pas
  les signatures GPG automatiquement et ne prétend pas le faire.
- Conformément à la consigne, le site GitHub, le profil, `README.md` et le build
  PyInstaller n'ont pas été touchés : une vérification séparée par le
  coordinateur reste nécessaire pour la présence publique (Règle 251).
