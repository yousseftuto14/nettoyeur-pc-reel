# The Golden Clean 5.7.0 — notes locales (PC)

Mission PC uniquement. Aucune publication GitHub, aucun changement de profil
GitHub, de site github.io ni de `README.md` : l'instruction explicite de
l'utilisateur suspend la Règle 251 pour cette intervention. Aucun build
PyInstaller n'a été lancé.

## 1. Version

`5.6.0` → `5.7.0` dans `youssef_tuto14/config.py`, `version.py`,
`__init__.py`, `installer.py`, exemples de la Console Dev (`ex. 5.7.0`,
`placeholder_text="5.7.0"`), `USER_AGENT` de l'updater et assertions des
smoke tests existants.

Conservés volontairement (identifiants techniques, pas des numéros de build) :
`GPG_PUBLIC_KEY_URL` pointe sur l'asset réel `v5.6.0/TheGoldenClean-public-key.asc`
et les commentaires historiques « 5.6.0 » décrivent des fonctionnalités déjà
livrées. Aucun identifiant technique (namespace, dépôt, clé de registre,
empreinte GPG, chemins de données) n'a été modifié.

## 2. Ajouts livrés

### Favoris de nettoyage
- Nouveau module `youssef_tuto14/favorites.py` : clé `favorite_task_ids`,
  fichier atomique `%APPDATA%\The Golden Clean\favorite_tasks.json`, verrou
  interne, validation stricte des identifiants, repli sûr si le JSON est cassé.
- Étoile à côté de chaque tâche (section « Favoris » en haut, puis
  « Toutes les tâches ») et deux boutons qui ne touchent qu'aux favoris.
- La whitelist, les tâches `caution` et la liste des processus protégés ne sont
  pas modifiées : les favoris ne sont qu'une liste d'identifiants.

### Journal des permissions
- Nouveau module `youssef_tuto14/permission_log.py` : événements horodatés ISO
  8601, catégories UAC / USB / LAN / NOTIFICATION / IMPORT / SERVICE,
  écriture atomique, rotation à 400 entrées, exports TXT / JSON / CSV avec
  protection contre l'injection de formule CSV.
- Appelé uniquement sur des actions réelles : bouton d'élévation, lancement UAC
  d'une mise à jour, scan/énumération USB, serveur et pairs LAN, notifications
  Windows (`notifications.notify`), imports non signés acceptés ou refusés,
  activation du service de monitoring et du minuteur de session interne.
- Consultation dans Outils → « Journal des permissions ». Aucune télémétrie :
  aucun appel réseau, aucun export automatique.

### Mode dyslexie
- Réglage persistant `dyslexia_mode` (`settings.py`) et bascule dans À propos.
- Nouveau module `youssef_tuto14/dyslexia.py` : famille lisible choisie parmi
  les polices réellement installées (Consolas puis Segoe UI), taille de police
  inchangée, interlignage généreux, contraste doux désactivé dès que le contraste
  élevé est actif.
- La police est appliquée en place **aux seules zones de texte à hauteur fixe**
  (rapports, journaux, notes, aperçu dédié dans À propos) et le contraste doux
  aux couleurs de texte. Les libellés et boutons gardent leur police d'origine :
  changer leurs métriques décalerait tous les widgets suivants (mesure réelle :
  1096 widgets déplacés avec une bascule globale, 0 après limitation aux zones
  de texte). Aucun `_rebuild_ui()` après affichage. Les 4 thèmes et le RTL arabe
  partiel restent intacts.

### Comparateur de versions
- `updater.fetch_recent_releases()` lit les deux dernières releases stables via
  l'API GitHub déjà utilisée par l'updater (HTTPS, mêmes contrôles d'URL).
- Écran « Comparateur de versions » dans Console Dev, avec raccourci depuis
  À propos : tag, date, taille, SHA-256, notes et lien direct réels, ou état
  vide explicite si le réseau échoue. Récupération hors thread UI.

### Sons discrets
- Nouveau module `youssef_tuto14/sound.py` (`winsound.MessageBeep`, stdlib,
  aucun asset audio). Réglage persistant `sound_enabled`, sons de fin de scan,
  de fin de nettoyage et de mise à jour, silencieux en mode performance et
  dès que le réglage est désactivé.

## 3. Non-régression UI / mise à jour

- Resynchronisation des nouveaux réglages après import de préférences et pull
  LAN ; le pull resynchronise aussi la langue et le contraste élevé.
- Les smoke tests 5.4/5.6 ont été mis à jour pour la version 5.7.0 et une
  release factice v5.8.0 (la release v5.7.0 locale n'est plus « nouvelle »).
- `check_latest()` conserve ses garde-fous : stable uniquement, taille et
  SHA-256 obligatoires, HTTPS GitHub uniquement.

## 4. Validations

Commandes exécutées dans `C:\Users\youssef\Documents\netoiyage pc\YoussefTuto14` :

- `python -m compileall -q youssef_tuto14 installer.py main.py` → exit 0.
- `python smoke_5_4.py` → **181 vérifications, 0 échec** (non-régression 5.4/5.5,
  12 onglets × 4 thèmes, FR/AR, contraste élevé).
- `python smoke_5_6.py` → **62 vérifications, 0 échec** (signature GPG, fond photo,
  updater stable/taille/SHA, UI 12 onglets × 4 thèmes × FR/AR).
- `python smoke_5_7.py` → **89 vérifications, 0 échec** (5 fonctions, API factice,
  UI 12 onglets × 4 thèmes × FR/AR × contraste, géométrie stable, non-régression
  updater stable/taille/SHA-256). Aucun réseau réel ni fichier utilisateur réel.

## 5. Limites connues

- Tkinter n'expose pas l'espacement des caractères : l'écartement est obtenu
  par une police monospace large et par l'espacement des lignes.
- Pour garantir « aucun shift », la police lisible n'est pas appliquée aux
  libellés/boutons existants après affichage : seule la lecture dans les zones
  de texte à hauteur fixe change immédiatement.
- `winsound` n'existe que sous Windows ; ailleurs les sons sont silencieux
  sans erreur.
- Le comparateur n'affiche que des releases stables et n'invente aucun champ :
  une valeur absente de l'API est affichée comme « non fournie ».
- Le contraste doux est volontairement neutralisé par le contraste élevé.
