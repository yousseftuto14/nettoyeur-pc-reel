# Youssef Tuto14 — PC (Windows)

Application de nettoyage et d'optimisation, signée **Youssef Tuto14 / YOU2SEF TU TO 14**.

Version **4.2.0**.

## Sécurité
- Whitelist stricte des chemins nettoyés.
- Jamais de fichiers système, Defender, antivirus ou pare-feu.
- Démarrage réversible, journal complet.
- L'application reste locale : seules les vérifications de mise à jour contactent GitHub Releases.

## Mises à jour
`youssef_tuto14/updater.py` interroge `https://api.github.com/repos/yousseftuto14/YoussefTuto14/releases/latest`.
Aucune installation sans accord : l'utilisateur voit les notes puis télécharge l'installateur, dont le SHA-256 est vérifié.

## Compiler
```
python -m pip install -r requirements.txt
python -m PyInstaller --noconfirm --clean --onedir --windowed --name YoussefTuto14 main.py
python -m PyInstaller --noconfirm --clean --onefile --windowed --uac-admin --name "Installateur Youssef Tuto14" --add-data "dist\YoussefTuto14;_app_payload" installer.py
```
Ou `build.bat`.
