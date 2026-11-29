# Plan de release — Nettoyeur PC Réel 5.7.1 (correctif doublons)

## Objectif
Publier une version qui intègre le correctif du gel de l'outil « Analyser les fichiers doublants », déjà présent dans les sources `youssef_tuto14/duplicates.py` et `youssef_tuto14/app.py` (commit local, non encore compilé).

## Étapes à réaliser dans l'environnement de build de l'utilisateur
1. Récupérer `main` : `git pull`.
2. Vérifier les correctifs : `MAX_HASH_FILES`, `MAX_SCAN_SECONDS`, `MAX_FUZZY_COMPARISONS` dans `duplicates.py` ; `apply_progress` dans `app.py`.
3. Lancer les tests : `python -m py_compile youssef_tuto14/duplicates.py youssef_tuto14/app.py`.
4. Compiler l'installateur : `build.bat` (ou la commande PyInstaller habituelle).
5. Créer la release GitHub `v5.7.1` sur `nettoyeur-pc-reel` avec l'asset `TheGoldenClean-Setup-5.7.1.exe`.
6. Mettre à jour le site, le README du profil et le changelog avec la nouvelle version (règle 251).

## Notes
- Le .exe n'a pas pu être reconstruit depuis cet environnement : seule la source est corrigée et vérifiée en ligne.
- Les noms d'assets historiques restent inchangés pour ne pas casser les liens existants.
- Ne jamais supprimer la release `v2.2.22-b107` de `the-black-beast`.
