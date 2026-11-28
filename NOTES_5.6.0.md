# The Golden Clean 5.6.0 — notes locales (PC)

Document local : **`README.md` n'est PAS modifié**, site github.io non touché, aucune publication GitHub, aucun build.
Version **stable uniquement**, zéro bêta, zéro télémétrie. Identifiants techniques inchangés (`youssef_tuto14`, `yousseftuto14/the-golden-clean`, clé de registre `TheGoldenClean`, canaux).

## 1. Version

`5.5.0` → `5.6.0` dans `youssef_tuto14/config.py`, `version.py`, `__init__.py`, `installer.py`, exemples de la Console Dev (`ex. 5.6.0`, `placeholder_text="5.6.0"`) et assertions des smoke tests. Les commentaires historiques « 5.5.0 » décrivant des fonctionnalités déjà livrées sont conservés tels quels.

## 2. Signature GPG des releases (ajout demandé)

- Nouveau module `youssef_tuto14/release_signing.py` : détection de `gpg`/`gpg.exe` (PATH puis `ProgramFiles\Git\usr\bin`, sans chemin utilisateur codé en dur), homedir **dédié** `%APPDATA%\The Golden Clean\gpg-signing`, `sign_asset(path) -> <asset>.asc`, `fingerprint()`, `public_key_armored()`, `verification_hint()`.
- **Aucune clé n'est générée par l'application** : la clé privée reste entre les mains de Youssef. Aucun secret n'est affiché ni journalisé.
- Constantes publiques dans `config.py` : `GPG_FINGERPRINT = DE5E0B8823480D26ED4573B877432C7527C78345` (ed25519, UID `The Golden Clean Release <releases@users.noreply.github.com>`) et `GPG_PUBLIC_KEY_URL` (asset `TheGoldenClean-public-key.asc` de la release v5.6.0).
- Console Dev : carte « SIGNATURE GPG (RELEASES) » avec empreinte, URL de la clé, état de détection de GnuPG et bouton **SIGNER L'ASSET** (fichier choisi, `.exe/.apk/.msi/.zip`, confirmation si le `.asc` existe, log sans secret).
- À propos : section « SIGNATURE GPG DES RELEASES » avec empreinte, UID, état GnuPG, boutons « VOIR LA CLÉ PUBLIQUE », « COPIER L'EMPREINTE » et « COMMANDES DE VÉRIFICATION ».
- Publication Console Dev : les fichiers `<asset>.asc` et `TheGoldenClean-public-key.asc` réellement présents à côté de l'artefact sont uploadés ; s'ils sont absents, c'est journalisé explicitement (rien n'est inventé).
- **Limite honnête** : la vérification automatique de l'updater reste **taille + SHA-256 sur HTTPS**. Une vérification GPG complète exige GnuPG chez l'utilisateur et l'import de la clé publique. L'interface l'affiche clairement. Aucune dépendance externe ajoutée.

## 3. Historique des versions / mises à jour (ajout demandé)

- Section « HISTORIQUE DES MISES À JOUR » dans À propos : date, version, taille réelle, SHA-256, chemin complet du fichier, état (`Téléchargé`, `Installation lancée`, `Fichier présent (non vérifié)`) et actions « ACTUALISER L'HISTORIQUE », « OUVRIR LE DOSSIER », « VOIR LA RELEASE » (lien GitHub uniquement).
- Sources réelles uniquement : registre local `%APPDATA%\The Golden Clean\updates\history.json` (écritures atomiques), fichiers `.exe` réellement présents dans `updates`, lignes réelles du journal. Fusion par chemin résolu : **aucun double comptage**. État vide explicite : « Aucune mise à jour téléchargée : le dossier updates et le journal ne contiennent aucune entrée. »
- Lecture/hachage hors thread UI ; bouton « VOIR LA RELEASE » désactivé si aucune URL GitHub réelle n'est associée à la ligne.

## 4. Thème photo (ajout demandé)

- Réglage persistant `photo_background` dans `settings.py` : image locale uniquement (PNG/JPEG/BMP/GIF/WebP), 12 Mo maximum, `is_path_safe`, chemin résolu ; une image distante, absente ou invalide redevient `""`.
- Fond appliqué sur un Canvas créé **avant** la barre latérale et le contenu (donc toujours derrière), sans modifier la géométrie, sans reconstruction après affichage. Aperçu CTkImage dans À propos avec « CHOISIR UNE IMAGE » / « RETIRER L'IMAGE ».
- Helper `theme.image_luminance()` / `theme.photo_text_color()` : luminance moyenne sur vignette 32×32 avec Pillow **si disponible**, repli `tkinter.PhotoImage`, sinon `None` (aucune couleur inventée). Texte sombre sur image claire, clair sur image sombre. Les 4 thèmes et le contraste élevé restent intacts ; les gardes existantes (nettoyage/scan) sont appliquées.

## 5. Analyse A → Z — erreurs réelles corrigées

1. **Mises à jour sans consentement** : `_finish_startup` lançait automatiquement téléchargement **et installation UAC**. Désormais : accord explicite avant téléchargement, second accord avant UAC ; refus = simple journalisation, fichier téléchargé conservé avec son état réel.
2. **`check_latest()` trop permissif** : tag non stable accepté, premier `.exe` quelconque choisi, taille/SHA-256 optionnels, erreurs de parsing non interceptées. Désormais : tag `v?X.Y.Z` strict, draft/pré-release/bêta refusés, asset exact ou `.exe` unique, taille `0 < n <= 300 Mo`, SHA-256 64 hex, URL HTTPS sur hôte GitHub, `html_url` vérifié, JSON invalide journalisé.
3. **`download_release()` — traversée de chemin** : le nom d'asset venant du JSON distant pouvait contenir `..` et écrire hors de `updates`. Nom assaini (`_safe_asset_name`), `.exe` uniquement, symlink refusé, `Content-Length` contrôlé, flux borné à la taille annoncée, statut HTTP vérifié, `.part` supprimé en cas d'erreur, `replace()` atomique.
4. **`launch_installer()` exécutait n'importe quel fichier existant** (`_is_valid(path, {})`) : exige maintenant un `.exe` confiné dans `updates`, non symbolique, avec taille **et** SHA-256 enregistrés à l'historique (ou fournis), puis enregistre l'état « Installation lancée » seulement si `ShellExecuteW` réussit (UAC refusé = état inchangé).
5. **Verrou anti-doublon** : `update_check_busy` + bouton désactivé pendant la vérification ; `update_busy` pendant le téléchargement/lancement ; workers protégés contre `after()` sur fenêtre détruite.
6. **Threads UI** : suppression des appels `winfo_exists()` depuis les threads (erreur `main thread is not in main loop` observée) ; `git status/diff` et hachage des artefacts de la Console Dev déportés en arrière-plan avec verrous anti-recouvrement ; surveillance 2 s arrêtée dès qu'on quitte l'onglet Dev (timer fantôme supprimé).
7. **Callback Tk réel en erreur** : `ModernList` pouvait recevoir un `<Configure>`/`<Leave>` sans argument pendant une reconstruction ; les lambdas de `modernui.py` acceptent désormais `_event=None`. Avertissement CustomTkinter sur l'aperçu corrigé via `CTkImage`.
8. **Écritures non atomiques** : `settings.save()`, `startup._save_state()`, `version_history.record_current_version()` et l'historique des mises à jour passent par un fichier temporaire puis `replace()`.
9. **`storage.collect_folder_tree()`** : `TREE_MAX_FILES` était appliqué **par dossier** au lieu du total ; limite désormais globale avec signalement `truncated`.
10. **`cleaner.estimate_size()`** : les enfants des dossiers n'étaient pas filtrés par `is_path_safe()` ni par les liens ; mêmes garde-fous que la suppression appliqués à l'estimation.
11. **`installer.py`** : apostrophes échappées dans les scripts PowerShell des raccourcis, échec d'enregistrement Windows non plus silencieux, résultat de désinstallation exact (au lieu de toujours `True`), `stop_running_app()` protégé, compteur de raccourcis affiché.
12. **Code mort** : `_CACHE` et variable `reverse` inutilisés supprimés dans `processes.py`.

## 6. Validations effectuées

- `python -m compileall -q youssef_tuto14 installer.py main.py` → **exit 0**.
- `python smoke_5_4.py` → **181 vérifications, 0 échec** (12 onglets, 4 thèmes, FR/AR, contraste élevé, positions stables, non-régression 5.4/5.5).
- `python smoke_5_6.py` → **62 vérifications, 0 échec** : constantes 5.6.0, GPG (détection, empreinte, refus de mauvais assets, aucune clé privée générée), photo (validation, luminance noire/blanche, contraste), updater avec **faux JSON en mémoire** (stable acceptée ; draft/pré-release/bêta/SHA manquant/HTTP refusés ; traversée refusée ; téléchargement atomique ; historique ; lancement UAC simulé ; hors dossier refusé ; pas de double comptage), UI (widgets 5.6.0, fond appliqué/retiré, thèmes, FR/AR).
- `gpg.exe` détecté à `C:\Program Files\Git\usr\bin\gpg.exe`. Aucune clé générée, aucun secret manipulé, aucun réseau réel, aucun build, aucune publication.

## 7. Limites honnêtes

- La vérification GPG **n'est pas automatique** : elle nécessite GnuPG installé chez l'utilisateur, l'import de la clé publique et `gpg --verify`. L'application affiche cette limite en toutes lettres.
- La clé et ses signatures `.asc` sont produites par Youssef lors de la publication ; ce code ne les fabrique pas.
- Le fond photo dépend du backend : sans Pillow, les formats non pris en charge par `tkinter.PhotoImage` (JPEG selon la version de Tk) sont refusés proprement et le réglage est retiré.
- Le RTL arabe reste partiel (Tkinter ne gère pas le bidirectionnel natif) : seuls les libellés sont alignés à droite.
- Ce dépôt est **PC uniquement** : aucun fichier APK modifié ici. Aucun test réseau réel ni build PyInstaller n'a été effectué, conformément à la consigne.

## 8. Règle 251

La vérification/publication GitHub et le site github.io **ne sont pas traités dans cette mission** : instruction explicite de l'utilisateur (« Ne publie rien sur GitHub, ne modifie PAS README.md, ne touche pas au site github.io »), qui prévaut sur la Règle 251 pour cette intervention. À faire manuellement lors de la publication v5.6.0.
