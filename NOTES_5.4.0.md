# The Golden Clean 5.4.0 — notes locales (PC)

Document local : le `README.md` n'est PAS modifié. Version stable uniquement, zéro bêta, zéro télémétrie.
Identifiants techniques inchangés (`youssef_tuto14`, `CANAL`, clés de registre).

## Nouveautés

1. **Tableau de bord modulable** : les quatre cartes (processeur, mémoire, graphiques, réseau) se réorganisent par glisser-déposer, par flèches du clavier ou via les boutons « ▲ MONTER / ▼ DESCENDRE / RÉINITIALISER L'ORDRE ». Ordre persisté dans `settings.json` (`dashboard_order`) avec normalisation stricte : identifiants inconnus ignorés, doublons retirés, cartes manquantes réajoutées — aucune carte ne peut disparaître. Libellés alignés à droite en arabe (`i18n.anchor()` / `justify()`).
2. **Doublons flous** : nouveau mode « nom proche » (`duplicates.scan_fuzzy_duplicates`) fondé sur la normalisation minuscules/accents/espaces/ponctuation et `difflib.SequenceMatcher`. Score réel affiché, tailles réelles par chemin, progression et annulation. Le mode SHA-256 historique reste intact : les deux modes coexistent et ne s'écrasent pas. Aucune case n'est cochée automatiquement : l'utilisateur coche explicitement les fichiers à envoyer à la Corbeille, puis un résumé exact (chemins + octets) est confirmé. Whitelist et `utils.is_path_safe` conservées.
3. **Comparateur de dossiers** (Outils) : deux dossiers choisis, comparaison récursive en lecture seule ; hash SHA-256 uniquement pour les fichiers de même taille ; listes réelles « seulement à gauche », « seulement à droite », « différents », « identiques » ; progression, annulation, limites (5 000 fichiers par côté, 2 Guo de hachage), whitelist des racines (profil utilisateur ou lecteurs amovibles) et chemins sûrs. Aucune suppression depuis ce panneau.
4. **Minuteur de session** : 30 / 60 / 90 min ou durée personnalisée (1–1440 min), persistant. Compte à rebours visible dans la barre latérale. À la fin : notification Windows locale dans un thread séparé, journalisation, et simple proposition « nettoyer maintenant » (ouvre l'onglet Nettoyage) — aucune action automatique, aucune télémétrie.
5. **Interface statique au démarrage** : `withdraw()` avant toute construction, lecture de TOUS les réglages (thème, langue, échelle de texte, contraste, ordre du dashboard, minuteur) avant la création des widgets, géométrie et `minsize` fixés, `update_idletasks()`, puis `deiconify()` une seule fois. Canvas/animations/monitoring suspendus pendant ~620 ms ; aucun rebuild de thème après l'affichage. Redimensionnement normal conservé.

## Problèmes corrigés (analyse A → Z)

- Double définition de `_on_search_change` : la recherche globale était détournée vers le filtrage des processus. La version processus est renommée `_on_process_search_change` ; le debounce global utilise `_search_debounce_ms()`.
- Code mort dans `_toggle_low_ink` (deux retours dupliqués et inatteignables) supprimé.
- `updater._is_valid(installer, {})` retournait toujours `False` : la mise à jour automatique ne pouvait jamais lancer l'installateur. Les valeurs de référence fournies restent vérifiées strictement (taille + SHA-256).
- `storage.send_to_recycle_bin` n'échappait pas les apostrophes dans le script PowerShell (risque d'échec ou d'injection) et suivait les liens : littéral échappé, `is_symlink()` refusé.
- `apply_high_contrast(persist=False)` n'appliquait pas réellement la palette contrastée : `apply_theme` accepte désormais un surcharge `high_contrast`.
- Scan stockage et comparateur : élagage des liens/jonctions et des chemins non sûrs pendant `os.walk`.
- Export/import de préférences : resynchronisation complète des nouveaux réglages après import (dashboard, minuteur, contraste, langue, kiosque, échelle).
- Doublons dans `PROTECTED_PROCESS_NAMES` (`winlogon.exe`) retiré.

## Sécurité inchangée

Aucun accès à System32, Defender, antivirus ou pare-feu ; démarrage réversible ; suppression PC toujours via la Corbeille (`storage.send_to_recycle_bin`) ; journal complet ; mises à jour HTTPS + taille + SHA-256.
