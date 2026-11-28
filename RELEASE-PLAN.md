# Plan de release — v5.5.1 (correctif doublons)

## Objectif

Publier une nouvelle version de **Nettoyeur PC Réel** qui embarque le correctif du gel de l'analyse des fichiers doublons.

## Correctifs déjà dans les sources (`main`)

- `youssef_tuto14/duplicates.py` (commit vérifié) :
  - limites `MAX_HASH_FILES = 20000`, `MAX_SCAN_SECONDS = 90`, `MAX_FUZZY_COMPARISONS = 300000` ;
  - progression envoyée aussi pendant le hachage SHA-256 ;
  - annulation et expiration respectées, avec message honnête si l'analyse est tronquée.
- `youssef_tuto14/app.py` (commit vérifié) :
  - fonction `apply_progress()` sécurisée (try/except + `self._alive()`) ;
  - la progression est transmise au scan par hachage ;
  - callbacks `after` protégés.

## À faire dans ton environnement de build Windows

1. Récupérer `main` (les deux correctifs sont déjà poussés).
2. Mettre `VERSION = "5.5.1"` dans `youssef_tuto14/config.py`.
3. Lancer ton script de build existant (`build.bat`) pour produire `TheGoldenClean-Setup-5.5.1.exe`.
4. Créer la release GitHub `v5.5.1` sur `nettoyeur-pc-reel` et joindre l'exécutable.
5. Appliquer la règle 251 : mettre à jour site (5.5.1), README profil, README PC, changelog, descriptions, statut, sitemap, puis test global.

## Notes de release suggérées

> Correctif : l'analyse des fichiers doublons ne gèle plus. La progression est affichée pendant le hachage, l'analyse respecte l'annulation et s'arrête après 90 secondes avec un message clair. Les comparaisons floues sont plafonnées pour éviter les blocages sur les gros disques.

## Vérification après publication

- [ ] Release `v5.5.1` contient bien `TheGoldenClean-Setup-5.5.1.exe`.
- [ ] Taille et SHA-256 cohérents avec la page release.
- [ ] Site, README, changelog et descriptions affichent 5.5.1.
- [ ] `check-links.mjs` → aucune erreur interne.
