# The Golden Clean 5.3.0 — notes locales (PC)

Document local : le `README.md` du dépôt n'est PAS modifié. Version stable uniquement, aucune bêta, zéro télémétrie.

## Nouveautés

1. **Camembert des octets libérés** (onglet Statistiques) : donut dessiné sur Canvas, données lues uniquement dans `clean_history.json` via `clean_history.category_breakdown()`. La catégorie est déduite de `source = tache:<id>` exactement comme pour les statistiques 30 jours. Légende avec libellé, octets formatés et pourcentage calculé sur les octets attribués. État vide honnête : « Aucun nettoyage pour le moment ». Les opérations groupées non attribuables sont signalées, jamais réparties artificiellement.
2. **Calendrier du journal** (onglet Journal) : vue mois navigable (précédent / mois courant / suivant), total par jour, clic sur un jour affichant les entrées détaillées. Sources réelles : horodatages de `clean_history.json` et lignes du journal local. Aucune date ni aucun chiffre factice.
3. **Scan USB / lecteurs amovibles** (onglet Stockage) : détection Windows `DRIVE_REMOVABLE` via `GetDriveTypeW` (jamais les disques fixes/système), scan en lecture seule, annulable, mises à jour progressives, whitelist utilisateur stricte (extensions + noms de dossier), gardes `config.FORBIDDEN_PATH_PARTS` / `utils.is_path_safe`, aucun lien réparse point suivi. Résumé exact (fichiers + octets) affiché avant confirmation. Aucune suppression directe : tout passe par `storage.send_to_recycle_bin` et est journalisé.
4. **Mode contraste élevé** (À propos) : réglage persistant `high_contrast`, palettes dédiées pour Clair / Sombre / Nuit / Personnalisé, appliqué à l'app, aux canvas `modernui.py` et aux widgets bureau. Bascule refusée pendant nettoyage/scan, reconstruction différée comme pour le thème.
5. **Interface arabe** : `i18n.py` avec dictionnaire FR/AR et `tr()`, réglage persistant `language` (`fr` défaut, `ar`). Navigation, boutons principaux, dialogues ciblés et infobulles traduits ; libellés alignés à droite quand le widget le permet.

### Limite RTL assumée

Tkinter / CustomTkinter ne gèrent **pas** le RTL natif : shaping des lettres arabes, ordre visuel des chiffres et inversion complète des conteneurs ne sont pas garantis. L'interface arabe fournit des traductions et un alignement à droite des libellés lorsque c'est possible ; elle n'est pas un RTL intégral. Le français reste le défaut et aucun comportement n'est modifié en français.

## Sécurité inchangée

Aucun accès à System32, Defender, antivirus ou pare-feu ; démarrage réversible ; suppression PC toujours via la Corbeille ; journal complet ; mises à jour HTTPS + taille + SHA-256. Identifiants techniques inchangés (`youssef_tuto14`, clés de registre, `CANAL`).
