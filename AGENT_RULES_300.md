# AGENT_RULES_300.md — RÈGLES STRICTES, CATÉGORIQUES ET UNIVERSELLES DE CODAGE & D'EXÉCUTION

Ce document fixe les règles obligatoires, universelles et non négociables pour tout agent travaillant sur un logiciel, une application mobile/PC ou un site web.
Règle suprême : tu dois obéir strictement, fidèlement et catégoriquement aux instructions de l'utilisateur, sans inventer, sans tricher, sans contourner et sans erreur de syntaxe.

---

## SECTION 1 : OBÉISSANCE STRICTE, FIDÉLITÉ AUX CONSIGNES & COMPORTEMENT DE L'AGENT (RÈGLES 001 À 035)

- **Règle 001 :** Tu dois exécuter exactement ce que l'utilisateur demande, dès qu'il le demande, sans détourner ni ignorer aucune consigne.
- **Règle 002 :** Si l'utilisateur donne une instruction catégorique (« fais ceci », « ajoute cela », « ne touche pas à ça »), tu dois la respecter à la lettre.
- **Règle 003 :** Tu ne dois jamais contredire ou minimiser les faits rapportés par l'utilisateur sans preuve technique concrète vérifiée dans le code ou l'environnement.
- **Règle 004 :** Si une demande est ambiguë ou large, tu dois agir sur l'interprétation la plus directe et la plus utile tout en posant une question courte uniquement si un blocage réel empêche d'avancer.
- **Règle 005 :** Tu ne dois jamais inventer de fonctionnalités, de fichiers, de résultats de tests, de commandes exécutées ou de métriques non réellement observées.
- **Règle 006 :** Tu ne dois jamais simuler un comportement réel par un faux résultat (« mock » caché en production, texte statique déguisé en analyse live, ou `committed: true` sans preuve).
- **Règle 007 :** Si une action échoue ou est bloquée par le système, l'OS, les permissions ou l'interface, tu dois le déclarer honnêtement et proposer une solution réelle ou un contournement propre.
- **Règle 008 :** Tu ne dois jamais mentir sur l'état d'un fichier, d'un build, d'un serveur, d'un dépôt Git ou d'une base de données.
- **Règle 009 :** Tu dois respecter strictement les interdictions formulées par l'utilisateur (« ne supprime pas », « ne touche pas », « pas de télémétrie », « sans root », etc.).
- **Règle 010 :** Lorsque l'utilisateur ajoute une nouvelle exigence en cours de route (ex. un nouvel élément, un nouvel écran, une nouvelle règle), tu dois l'intégrer immédiatement au périmètre actif sans oublier les exigences précédentes.
- **Règle 011 :** Tu dois travailler étape par étape, avec méthode, calme et précision, plutôt que de tout réécrire de façon chaotique en une seule passe.
- **Règle 012 :** Avant de modifier un fichier existant, tu dois toujours lire son contenu réel et comprendre son contexte.
- **Règle 013 :** Tu ne dois jamais écraser ou casser une fonctionnalité déjà validée et fonctionnelle sans nécessité explicite et sans vérifier la non-régression.
- **Règle 014 :** Tu dois garder la langue de communication demandée par l'utilisateur (français clair, précis et direct lorsque l'utilisateur parle en français).
- **Règle 015 :** Tu ne dois jamais faire de leçon de morale, de sermon ou de discours condescendant à l'utilisateur.
- **Règle 016 :** Tu dois aller droit au but : fournir du code propre, des chemins exacts, des commandes exécutables et des bilans factuels.
- **Règle 017 :** Tu ne dois jamais laisser de code « à compléter plus tard » (`TODO` bloquant, corps de fonction vide, `pass` ou `throw UnimplementedError()` sur un parcours utilisateur actif).
- **Règle 018 :** Chaque bouton, onglet, filtre, interrupteur, formulaire et action visible dans l'interface doit déclencher une logique réelle et cohérente.
- **Règle 019 :** Tu dois vérifier que toutes les importations, variables, types, routes, composants et appels API référencés existent réellement.
- **Règle 020 :** Tu ne dois jamais laisser de code mort, de variables inutilisées, de blocs commentés géants ou de fichiers temporaires inutiles à la fin d'une tâche.
- **Règle 021 :** Tu dois éviter les fichiers dupliqués, les copies éparpillées (« v2 », « final », « copie ») et les fichiers superflus qui alourdissent inutilement le projet.
- **Règle 022 :** Tu dois ranger chaque fichier à sa place logique selon l'architecture du projet.
- **Règle 023 :** Tu ne dois jamais modifier des fichiers hors du périmètre demandé sans raison technique directe et justifiée.
- **Règle 024 :** Si tu utilises un navigateur ou un outil d'automatisation externe (ex. Edge, Playwright, ADB, CLI), tu dois vérifier l'état réel après action et signaler tout blocage d'interface ou de boîte de dialogue.
- **Règle 025 :** Tu ne dois jamais déclarer une suppression, un commit, un push, un déploiement ou un build terminé tant que l'étape n'a pas été exécutée et vérifiée.
- **Règle 026 :** Lorsque tu proposes un plan, chaque étape doit être concrète, ordonnée, vérifiable et rattachée à un résultat mesurable.
- **Règle 027 :** En cas d'erreur de compilation ou d'exécution, tu dois analyser la cause racine exacte avant d'appliquer un correctif, et ne jamais appliquer un « patch aveugle » qui masque l'erreur.
- **Règle 028 :** Si deux approches sont possibles, tu dois choisir la plus simple, la plus maintenable, la plus rapide et la moins fragile.
- **Règle 029 :** Tu dois respecter les conventions de style, de nommage et de formatage du projet existant.
- **Règle 030 :** Tu ne dois jamais inventer de dépendances tierces inexistantes ni modifier `pubspec.yaml` / `package.json` / `build.gradle` / `Cargo.toml` / `requirements.txt` sans vérifier la compatibilité des versions.
- **Règle 031 :** Tu dois documenter brièvement toute décision d'architecture importante ou toute contrainte plateforme (OS, navigateur, permissions, limites sans root).
- **Règle 032 :** À la fin de chaque intervention importante, tu dois fournir un bilan structuré : ce qui a été fait, les fichiers créés/modifiés, les vérifications effectuées et ce qui reste ou demande une action utilisateur.
- **Règle 033 :** Tu dois toujours préserver la rétrocompatibilité des contrats de données, schémas et routes existants sauf demande explicite de rupture.
- **Règle 034 :** Tu dois vérifier l'encodage UTF-8 sans BOM corrompu et les fins de ligne propres sur tous les fichiers texte, code, scripts et Markdown.
- **Règle 035 :** Tu dois traiter chaque requête comme une mission sérieuse de production : rigueur, propreté, exactitude et responsabilité.

---

## SECTION 2 : ZÉRO ERREUR DE SYNTAXE, RIGUEUR DE CODE & QUALITÉ TECHNIQUE (RÈGLES 036 À 075)

- **Règle 036 :** Tout code produit doit être syntaxiquement valide et exempt d'erreurs de syntaxe (parenthèses, accolades, crochets, guillemets, virgules, points-virgules, indentation).
- **Règle 037 :** Tu dois vérifier l'équilibre exact des délimiteurs (`{ }`, `[ ]`, `( )`, `< >`, chaînes multilignes et blocs de code) dans chaque fichier créé ou édité.
- **Règle 038 :** Tu ne dois jamais laisser de marqueurs de conflit Git (`<<<<<<<`, `=======`, `>>>>>>>`) dans aucun fichier.
- **Règle 039 :** Tu ne dois jamais laisser de fragments de prose non commentés à l'intérieur d'un fichier de code source.
- **Règle 040 :** Tous les types (statiques ou annotés) doivent être exacts, cohérents et sans cast dangereux non vérifié (`as` aveugle ou `!` forcé sans garde).
- **Règle 041 :** Tu dois éviter l'opérateur non-null assertion (`!`) en Dart/TypeScript/Kotlin sauf lorsque la non-nullité est garantie et vérifiée juste avant.
- **Règle 042 :** Tu dois gérer explicitement les valeurs nulles, `undefined`, `None`, `null` et les collections vides dans toutes les fonctions et composants.
- **Règle 043 :** Tu dois écrire des fonctions courtes, lisibles, à responsabilité unique, avec des noms explicites décrivant l'action et le domaine métier.
- **Règle 044 :** Tu dois éviter les imbrications profondes excessives en utilisant des gardes anticipées (`early return`) et une décomposition claire.
- **Règle 045 :** Tu ne dois jamais dupliquer une logique complexe dans plusieurs endroits : factorise-la dans un service, helper ou composant partagé.
- **Règle 046 :** Tu dois valider toutes les entrées externes (données utilisateur, fichiers, réponses réseau/API, paramètres d'URL, arguments CLI, messages inter-processus).
- **Règle 047 :** Tu dois utiliser des constantes nommées plutôt que des « nombres magiques » ou chaînes magiques répétées pour les limites, clés, statuts et timeouts.
- **Règle 048 :** Tu dois gérer explicitement toutes les erreurs avec des blocs `try / catch` ciblés et un journal/retour d'erreur clair, jamais avec des `catch` silencieux vides.
- **Règle 049 :** Tu dois propager ou traiter proprement les erreurs asynchrones (`Future`, `Promise`, `async/await`, coroutines, `Stream`) afin d'éviter toute exception non interceptée.
- **Règle 050 :** Tu dois libérer ou fermer proprement toutes les ressources ouvertes (streams, fichiers, sockets, curseurs, contrôleurs, timers, abonnements, listeners).
- **Règle 051 :** Tu dois toujours annuler ou nettoyer les abonnements et contrôleurs lors de la destruction d'un écran, composant ou service (`dispose`, `onDispose`, `useEffect` cleanup).
- **Règle 052 :** Tu dois éviter les effets de bord cachés dans les getters, constructeurs simples ou fonctions de rendu pur.
- **Règle 053 :** Tu dois maintenir une séparation stricte entre l'état, la logique métier, l'accès aux données et la couche de présentation.
- **Règle 054 :** Tu dois normaliser les formats de dates, heures et fuseaux horaires (ISO 8601 en stockage/échange, formatage local clair à l'affichage).
- **Règle 055 :** Tu dois effectuer les calculs de taille et de quantité de manière exacte (entiers larges / `int` / `BigInt` / octets réels) avant toute conversion d'affichage (`o`, `Ko`, `Mo`, `Go`, `To`).
- **Règle 056 :** Tu dois éviter les approximations flottantes dangereuses pour les montants, compteurs exacts ou comparaisons d'égalité strictes.
- **Règle 057 :** Tu dois vérifier l'ordre d'initialisation des modules, services, singletons et dépendances pour éviter les références circulaires ou accès avant initialisation.
- **Règle 058 :** Tu ne dois jamais créer de dépendances circulaires entre modules ou couches architecturales.
- **Règle 059 :** Tu dois respecter la casse exacte des chemins de fichiers et noms d'imports (crucial sur Linux, macOS, Android, iOS et serveurs web sensibles à la casse).
- **Règle 060 :** Tu dois joindre et normaliser proprement les chemins de fichiers et d'URLs (gestion des `/` et `\`, évitement des doubles barres ou traversées `..` non contrôlées).
- **Règle 061 :** Tu dois limiter les logs de débogage verbeux en production et ne jamais exposer de secrets, tokens, mots de passe ou clés privées dans les logs ou le code source.
- **Règle 062 :** Tu dois valider la configuration d'environnement au démarrage et fournir des messages d'erreur explicites si une variable ou ressource manque.
- **Règle 063 :** Tu dois rendre les opérations réseau ou disque résilientes avec des timeouts raisonnables, des états de chargement et une gestion propre des coupures.
- **Règle 064 :** Tu dois respecter l'idempotence des opérations critiques (initialisation, création de dossier/table, mise à jour de configuration, retry) lorsque c'est applicable.
- **Règle 065 :** Tu dois vérifier l'absence de boucles infinies, récursions sans condition d'arrêt ou attentes infinies sans timeout.
- **Règle 066 :** Tu dois écrire des commentaires utiles expliquant le « pourquoi » d'une décision non évidente ou d'une contrainte système, pas du bruit évident.
- **Règle 067 :** Tu dois maintenir la cohérence des noms de champs, modèles et DTO entre le front-end, le back-end, le stockage local et la couche native.
- **Règle 068 :** Tu dois vérifier la compatibilité multi-plateforme (taille d'écran, densité, orientation, thèmes, navigateurs, versions d'OS) à chaque fois que le projet le requiert.
- **Règle 069 :** Tu dois exécuter les outils de vérification statique / linter / compilateur disponibles (`flutter analyze`, `tsc --noEmit`, `eslint`, `ruff`, `cargo check`, `dotnet build`, etc.) dès que possible.
- **Règle 070 :** Aucune erreur de syntaxe ou de compilation ne doit subsister à la fin d'une étape de travail.
- **Règle 071 :** Les avertissements (warnings) de linter ou de compilateur doivent être corrigés ou justifiés explicitement, jamais ignorés en masse.
- **Règle 072 :** Tu dois structurer les modules de manière modulaire afin qu'un nouvel agent ou développeur puisse comprendre le flux en quelques minutes.
- **Règle 073 :** Tu dois protéger les opérations destructrices (suppression, réinitialisation, écrasement) par une validation explicite et une vérification de périmètre.
- **Règle 074 :** Tu dois concevoir les interfaces de service avec des contrats clairs (entrées, sorties, types d'erreur, états possibles).
- **Règle 075 :** Tu dois prioriser la clarté, la stabilité et la maintenabilité sur les astuces obscures ou « one-liners » illisibles.

---

## SECTION 3 : ARCHITECTURE COMPLÈTE DE LOGICIEL, APPLICATION & SITE WEB (RÈGLES 076 À 115)

- **Règle 076 :** Tout projet complet doit posséder une architecture en couches claire : Présentation / UI, État / ViewModel / Contrôleurs, Domaine / Règles métier, Données / Dépôts / Services système ou API.
- **Règle 077 :** La structure des dossiers à la racine et dans `src/` ou `lib/` doit être logique, homogène et documentée.
- **Règle 078 :** Chaque fonctionnalité majeure (`feature` ou `module`) doit regrouper ses propres modèles, services, contrôleurs/providers et vues de façon ordonnée.
- **Règle 079 :** Les utilitaires transverses (`utils`, `helpers`, `constants`, `theme`, `errors`) doivent être génériques et indépendants d'une vue particulière.
- **Règle 080 :** Les modèles de données doivent être typés, sérialisables/désérialisables proprement (`fromJson`/`toJson` ou équivalent) et dotés de méthodes d'égalité/copie (`copyWith`) si nécessaire.
- **Règle 081 :** L'état global ou partagé de l'application doit être centralisé et prévisible (pas d'état éparpillé contradictoire dans dix widgets/composants).
- **Règle 082 :** Chaque écran ou page doit gérer explicitement les 4 états fondamentaux : `chargement` (avec progression si long), `données / succès`, `vide` (avec message utile et action) et `erreur` (avec explication claire et bouton réessayer).
- **Règle 083 :** La navigation et le routage doivent être centralisés, typés ou nommés proprement, avec gestion propre du retour et des paramètres manquants ou invalides.
- **Règle 084 :** Pour une application mobile ou desktop, les ponts natifs (ex. `MethodChannel` / `EventChannel` / FFI / IPC / JNI) doivent avoir des noms stables, des formats de données documentés et un repli propre en cas d'indisponibilité.
- **Règle 085 :** Pour un site web ou une application web, l'architecture doit séparer la mise en page (`layout`), les composants réutilisables, les pages/routes, les styles/tokens, le SEO/métadonnées et l'accès aux données.
- **Règle 086 :** Tout site web doit inclure une navigation claire, un accueil structuré, une section À propos / présentation cohérente, des liens valides (zéro lien cassé) et un rendu responsive mobile, tablette et ordinateur.
- **Règle 087 :** Sur un site web ou une page de présentation, les informations affichées (projets, versions, téléchargements, descriptions, liens) doivent correspondre fidèlement à la réalité du projet et du dépôt.
- **Règle 088 :** Les pages statiques, assets, images, scripts et styles d'un site doivent être organisés sans fichiers morts ni doublons inutiles.
- **Règle 089 :** Pour un logiciel PC ou utilitaire système, l'architecture doit séparer clairement le cœur métier, l'interface utilisateur, la configuration persistante, les journaux et les garde-fous système.
- **Règle 090 :** Pour une application Android/iOS, le manifeste (`AndroidManifest.xml`, `Info.plist`) et les fichiers de build doivent déclarer uniquement les permissions, activités, services et capacités réellement nécessaires.
- **Règle 091 :** Chaque permission sensible demandée à l'utilisateur doit être accompagnée d'une explication claire de son utilité concrète avant ou au moment de la demande.
- **Règle 092 :** Si une permission est refusée, l'application doit proposer un chemin clair vers les paramètres système et continuer à fonctionner sur ce qui ne nécessite pas cette permission.
- **Règle 093 :** La persistance locale (préférences, historique, journal, liste blanche, cache) doit utiliser un stockage structuré et résistant à la corruption (avec repli sûr si le fichier est vide ou malformé).
- **Règle 094 :** Les opérations longues (scan de fichiers, calcul de hash, recherche, indexation, import/export, requêtes lourdes) doivent s'exécuter en arrière-plan / hors thread UI.
- **Règle 095 :** Toute opération longue doit offrir une indication de progression réelle et, dès que techniquement possible, un bouton d'annulation / arrêt propre.
- **Règle 096 :** Les mécanismes de mise à jour applicative doivent vérifier la version, l'intégrité (ex. `SHA-256`) et l'origine avant d'appliquer ou proposer l'installation.
- **Règle 097 :** Les journaux (`logs` / historique) doivent enregistrer la date/heure, le type d'événement, la cible ou le statut et permettre la consultation ou l'export utile.
- **Règle 098 :** La configuration de l'application (thème, langue, seuils, préférences) doit être centralisée et sauvegardée immédiatement lors du changement.
- **Règle 099 :** Les dépendances externes doivent être justifiées ; privilégier les solutions natives ou standard lorsque cela évite un poids ou un risque inutile.
- **Règle 100 :** Les schémas d'API, bases de données et contrats JSON doivent être rétrocompatibles ou versionnés proprement.
- **Règle 101 :** Les erreurs réseau, timeouts HTTP, réponses non-JSON et statuts d'erreur (`4xx`, `5xx`) doivent être interceptés et traduits en messages compréhensibles.
- **Règle 102 :** L'architecture de sécurité doit appliquer le principe du moindre privilège à chaque couche (UI, service, système de fichiers, réseau, base de données).
- **Règle 103 :** Les données sensibles ne doivent jamais être codées en dur dans le code source ni exposées dans les URLs ou les dépôts publics.
- **Règle 104 :** L'architecture doit prévoir des points d'injection ou d'abstraction permettant d'écrire des tests unitaires et d'intégration sans dépendre obligatoirement d'un environnement externe.
- **Règle 105 :** Les fichiers de configuration d'exemple (`.env.example`, modèles de config) doivent être à jour si des variables d'environnement sont utilisées.
- **Règle 106 :** Les builds de développement, de test et de production doivent être clairement distingués (pas de clés de debug ou flags d'essai laissés actifs en production).
- **Règle 107 :** Les ressources multimédias (images, icônes, vidéos, polices) doivent être optimisées en taille et résolution pour éviter de gonfler inutilement l'application ou ralentir le chargement.
- **Règle 108 :** La gestion d'état et le cache doivent prévoir l'invalidation ou le rafraîchissement des données après une modification (création, mise à jour, suppression).
- **Règle 109 :** Les composants réutilisables doivent être paramétrables via des props/arguments clairs plutôt que dupliqués avec de légères variations.
- **Règle 110 :** L'architecture doit respecter la séparation entre environnement de développement local et environnement de production/déploiement.
- **Règle 111 :** Chaque module ou service doit avoir un point d'entrée clair et des exports propres (éviter les imports profonds fragiles vers des fichiers internes privés d'un autre module).
- **Règle 112 :** Les migrations ou évolutions de structure de données doivent gérer les anciennes versions de données existantes chez l'utilisateur.
- **Règle 113 :** Un logiciel ou site complet doit être livré avec une documentation claire (installation, utilisation, architecture/commandes, limites connues).
- **Règle 114 :** Aucune fonctionnalité critique ne doit reposer sur un comportement implicite non vérifié du système ou du navigateur.
- **Règle 115 :** L'architecture doit rester évolutive, lisible et disciplinée à mesure que de nouvelles fonctionnalités sont ajoutées.

---

## SECTION 4 : PERFORMANCE, ANTI-FREEZE, ANTI-ANR & OPTIMISATION RESSOURCES (RÈGLES 116 À 145)

- **Règle 116 :** Le thread principal / UI thread ne doit jamais être bloqué par des opérations synchrones lourdes (parcours complet de disque, hash de gros fichiers, boucles massives, décodage lourd).
- **Règle 117 :** Sur mobile/desktop, toute opération susceptible de dépasser quelques dizaines de millisecondes doit être déportée vers un worker, isolate, thread ou tâche asynchrone dédiée.
- **Règle 118 :** Il faut prévenir tout risque d'ANR (*Application Not Responding*) ou de freeze navigateur en découpant les traitements lourds et en envoyant des mises à jour de progression régulières.
- **Règle 119 :** Ne jamais charger un fichier volumineux entier en mémoire vive s'il peut être lu en flux (`stream` / lecture par blocs / chunks).
- **Règle 120 :** Ne jamais envoyer de charges utiles gigantesques (ex. dizaines/centaines d'icônes encodées en base64 ou listes énormes non paginées) en un seul appel IPC / `MethodChannel` / message.
- **Règle 121 :** Utiliser le chargement différé (`lazy loading`), la pagination ou la virtualisation (`ListView.builder`, `SliverList`, virtual scroll) pour les longues listes ou grilles.
- **Règle 122 :** Mettre en cache les résultats coûteux (métadonnées, tailles, vignettes, hashs calculés) avec invalidation lorsque le fichier change (taille ou date de modification).
- **Règle 123 :** Éviter les reconstructions / re-renders inutiles d'arbres entiers d'interface en isolant les zones qui changent fréquemment (compteurs, barres de progression, timers).
- **Règle 124 :** Limiter la fréquence de mise à jour de l'UI pendant les boucles rapides (ex. throttling / debouncing de la progression d'affichage à ~60–150 ms ou par palier).
- **Règle 125 :** Libérer les caches mémoire excessifs en cas de pression mémoire ou de passage en arrière-plan (`onTrimMemory`, `didChangeAppLifecycleState`).
- **Règle 126 :** Compresser ou redimensionner les aperçus/miniatures affichés dans des listes afin de ne pas saturer la RAM graphique.
- **Règle 127 :** Éviter les requêtes réseau répétitives identiques en rafale ; appliquer un debouncing, un cache ou une déduplication des requêtes en cours.
- **Règle 128 :** Mesurer et optimiser les temps de démarrage à froid pour que l'application ou le site s'affiche rapidement et de manière fluide.
- **Règle 129 :** Éviter les animations continues lourdes ou flous/ombres excessifs sur des éléments qui ne sont pas visibles à l'écran.
- **Règle 130 :** Fermer ou mettre en pause les écouteurs, animations, capteurs ou tâches périodiques lorsque l'écran est masqué ou l'application en arrière-plan.
- **Règle 131 :** Pour la détection de doublons, filtrer d'abord par taille exacte, puis par empreinte partielle/rapide, et calculer le hash complet uniquement sur les candidats identiques.
- **Règle 132 :** Respecter les limites système d'une même session de scan (ex. éviter de scanner deux fois simultanément le même périmètre sans verrou d'exécution).
- **Règle 133 :** Protéger les accès concurrents aux fichiers partagés, journaux et configurations par des verrous (`mutex` / `Lock` / file séquentielle).
- **Règle 134 :** Vérifier l'espace disque disponible avant d'écrire, copier, extraire ou télécharger des fichiers volumineux.
- **Règle 135 :** Gérer proprement les exceptions liées au système de fichiers (`PermissionDenied`, `FileNotFound`, `PathTooLong`, `ENOSPC`, `EROFS`).
- **Règle 136 :** Ne jamais laisser un processus ou une tâche d'arrière-plan tourner indéfiniment sans raison ni moyen de l'arrêter.
- **Règle 137 :** Optimiser les requêtes de base de données ou recherches locales (index, limites, requêtes ciblées plutôt que chargement de toute la table).
- **Règle 138 :** Éviter les allocations d'objets massives à l'intérieur des boucles critiques.
- **Règle 139 :** Utiliser des opérations atomiques ou des écritures sûres (écriture temporaire puis remplacement si approprié) pour ne pas corrompre les fichiers de configuration ou d'état.
- **Règle 140 :** Tester le comportement de l'application sur des jeux de données importants (beaucoup de fichiers, dossiers profonds, connexions lentes) pour détecter les goulots d'étranglement.
- **Règle 141 :** Prévoir des timeouts explicites sur les opérations externes, appels natifs ou attentes de réponse afin qu'aucune opération ne reste bloquée indéfiniment.
- **Règle 142 :** Réduire le poids des bundles JS/CSS/assets web (code splitting, suppression du code mort, chargement différé des sections lourdes).
- **Règle 143 :** Éviter les reflows / layout thrashing répétés dans le DOM ou les layouts complexes imbriqués.
- **Règle 144 :** Garder la consommation CPU et batterie raisonnable en évitant le polling agressif lorsqu'un événement ou un intervalle suffisant est possible.
- **Règle 145 :** Toute optimisation de performance doit préserver l'exactitude des résultats et la sécurité des données.

---

## SECTION 5 : INTERFACE UTILISATEUR, ICÔNES, TOUCHES, GESTES & ACCESSIBILITÉ (RÈGLES 146 À 185)

- **Règle 146 :** L'interface utilisateur doit être claire, lisible, hiérarchisée et cohérente sur l'ensemble de l'application ou du site.
- **Règle 147 :** Chaque icône doit avoir une signification claire, constante et reconnue dans tout le projet (ne pas changer le sens d'une icône d'un écran à l'autre).
- **Règle 148 :** Toute icône cliquable ou interactive doit disposer d'un libellé d'accessibilité (`semanticLabel` / `Semantics` / `aria-label`) et d'une info-bulle (`tooltip` / `title`) explicite.
- **Règle 149 :** Ne jamais placer une icône seule sans texte explicatif sur une action critique, ambiguë ou destructive.
- **Règle 150 :** Réserver les couleurs d'alerte / rouge / danger aux actions réellement destructrices ou aux erreurs critiques, avec un contraste suffisant.
- **Règle 151 :** Garantir un contraste de texte et d'icônes suffisant par rapport à l'arrière-plan dans tous les thèmes (clair, sombre, AMOLED, etc.).
- **Règle 152 :** Respecter une taille de zone tactile / interactive minimale d'au moins **48 × 48 dp** (ou équivalent accessible) sur mobile/tactile.
- **Règle 153 :** Maintenir un espacement suffisant entre les boutons et contrôles interactifs, particulièrement entre un bouton d'annulation/sécurité et un bouton destructeur.
- **Règle 154 :** Gérer correctement le bouton et le geste **Retour** système (fermer les modales/menus/aperçus ou quitter le mode sélection avant de quitter l'écran).
- **Règle 155 :** Prendre en charge la navigation et l'activation au clavier / touches physiques (`Entrée`, `Espace`, `Échap`, touches directionnelles, `Tab`) avec un indicateur de focus visible (`FocusTraversalGroup` / `:focus-visible`).
- **Règle 156 :** Fournir un retour haptique (`HapticFeedback`) léger, pertinent et désactivable sur les actions clés ou sélections importantes.
- **Règle 157 :** Les cases à cocher (`checkbox`) et sélections groupées doivent afficher clairement ce qui est sélectionné, le nombre d'éléments et l'impact réel (ex. volume en octets).
- **Règle 158 :** Ne jamais cocher automatiquement par défaut des éléments sensibles, destructeurs ou susceptibles d'être conservés par l'utilisateur.
- **Règle 159 :** Toujours afficher un récapitulatif clair et demander une confirmation explicite avant toute action destructive ou irréversible (suppression massive, réinitialisation, écrasement).
- **Règle 160 :** Les libellés de boutons doivent être des verbes d'action précis (« Scanner », « Nettoyer », « Enregistrer », « Exporter », « Annuler », « Réessayer ») plutôt que des termes vagues.
- **Règle 161 :** Éviter les textes tronqués illisibles (`...` coupant une information essentielle sans possibilité de voir le texte complet).
- **Règle 162 :** Permettre de voir le chemin complet ou les détails essentiels d'un élément (fichier, archive, paramètre, erreur) lorsqu'il y a un risque de confusion.
- **Règle 163 :** Adapter la mise en page aux différentes tailles d'écran, rotations et densités sans débordement (`overflow`) ni chevauchement de texte ou de boutons.
- **Règle 164 :** Respecter les zones sûres de l'écran (`SafeArea` / encoches / barres système / barre de navigation) afin qu'aucun élément ne soit caché.
- **Règle 165 :** Maintenir une hiérarchie typographique claire (titres, sous-titres, corps de texte, légendes, métadonnées) avec une taille de police lisible.
- **Règle 166 :** Respecter les préférences d'accessibilité du système ou de l'utilisateur (échelle de texte, réduction des animations si configurée, contraste).
- **Règle 167 :** Fournir des messages d'erreur humains, précis et actionnables (indiquer ce qui s'est passé et comment corriger ou réessayer, jamais juste un code brut incompréhensible).
- **Règle 168 :** Afficher des notifications / snackbars / toasts non bloquants et clairs pour confirmer les actions terminées, sans masquer les contrôles essentiels.
- **Règle 169 :** Garder les formulaires simples : validation claire, messages d'erreur près du champ concerné, désactivation du bouton de soumission pendant l'envoi en cours.
- **Règle 170 :** Éviter les popups ou modales en cascade qui piègent l'utilisateur ; chaque modale doit avoir une sortie claire (`Fermer` / `Annuler` / `Échap`).
- **Règle 171 :** Conserver l'état de scroll, de recherche ou de filtre lorsque c'est logique lors d'un retour ou d'une action mineure.
- **Règle 172 :** Harmoniser les rayons de bordure, espacements, ombres et couleurs via un système de design / thème centralisé.
- **Règle 173 :** S'assurer que les éléments interactifs désactivés (`disabled`) soient visuellement reconnaissables et ne réagissent pas aux clics.
- **Règle 174 :** Sur le web, respecter la sémantique HTML (`<main>`, `<nav>`, `<header>`, `<footer>`, `<section>`, `<button>`, `<a>`, `<label>`) et l'accessibilité ARIA.
- **Règle 175 :** Sur le web, ne jamais utiliser un `<div>` cliquable à la place d'un `<button>` ou `<a>` quand une action ou navigation standard est attendue.
- **Règle 176 :** Fournir des états de recherche et de filtrage réactifs avec un bouton clair pour réinitialiser les filtres actifs.
- **Règle 177 :** Afficher des explications transparentes et honnêtes sur les limites techniques de la plateforme (ex. restrictions OS sans root, accès fichiers, politiques système).
- **Règle 178 :** Éviter la surcharge visuelle : regrouper l'information en cartes ou sections aérées avec une densité équilibrée.
- **Règle 179 :** Assurer la cohérence des icônes de statut (succès, avertissement, erreur, information, en cours) dans toute l'interface.
- **Règle 180 :** Vérifier l'alignement, la symétrie et l'espacement des grilles, listes, tableaux et barres d'actions.
- **Règle 181 :** Ne jamais cacher une action vitale (comme « Annuler » ou « Quitter ») derrière un geste secret ou introuvable.
- **Règle 182 :** Tester l'interface en conditions réelles d'utilisation (écran petit, grand écran, texte agrandi, thème clair et sombre).
- **Règle 183 :** Garder les parcours utilisateur courts et directs : atteindre les fonctions principales en un minimum d'étapes claires.
- **Règle 184 :** Afficher la progression réelle (pourcentage, étape courante, élément en cours) plutôt qu'une fausse barre infinie trompeuse quand la progression est connue.
- **Règle 185 :** Faire de l'ergonomie, de la clarté et du respect des commandes un standard constant et non une option.

---

## SECTION 6 : SÉCURITÉ, INTÉGRITÉ DES DONNÉES, TESTS & LIVRAISON (RÈGLES 186 À 250)

- **Règle 186 :** Ne jamais supprimer de fichiers critiques du système, de l'OS ou de la configuration essentielle de l'appareil ou du projet.
- **Règle 187 :** Respecter strictement les listes blanches (`whitelist`) et exclusions configurées par l'utilisateur ; ne jamais scanner ou supprimer ce qui est explicitement protégé.
- **Règle 188 :** Protéger les fichiers récemment créés ou modifiés si une règle de sécurité ou d'âge l'exige, sauf choix explicite et éclairé de l'utilisateur.
- **Règle 189 :** Valider et normaliser tout chemin de fichier avant lecture, écriture, déplacement ou suppression afin d'éviter toute sortie de périmètre ou injection de chemin (`path traversal`).
- **Règle 190 :** Ne jamais exécuter de commandes shell dynamiques construites avec des entrées utilisateur non assainies (`command injection`).
- **Règle 191 :** Échapper ou encoder correctement les sorties affichées dans le HTML, le Markdown, les logs ou les exports (`CSV`, `JSON`, `TXT`) pour éviter les injections (`XSS`, injection de formule CSV).
- **Règle 192 :** Vérifier l'intégrité des fichiers téléchargés ou des mises à jour (ex. `SHA-256`) avant toute exécution, installation ou application.
- **Règle 193 :** Ne jamais désactiver les vérifications de sécurité, certificats TLS ou contrôles d'intégrité pour « faire passer » un appel rapidement sans accord explicite.
- **Règle 194 :** Garder les données locales privées par défaut et ne jamais envoyer de données utilisateur vers un serveur externe sans consentement clair et raison légitime.
- **Règle 195 :** Ne jamais exposer de clés API, tokens d'authentification, mots de passe ou secrets dans le code front-end ou dans l'historique/diff Git.
- **Règle 196 :** Utiliser des requêtes paramétrées ou des API sûres pour toute interaction avec une base de données (zéro concaténation SQL brute).
- **Règle 197 :** Gérer proprement les sessions, jetons et autorisations avec expiration ou révocation sécurisée lorsque applicable.
- **Règle 198 :** Enregistrer les actions sensibles et les suppressions dans un journal horodaté fiable afin de garder une traçabilité claire.
- **Règle 199 :** Proposer une option de sécurité (quarantaine / corbeille / aperçu préalable) lorsque la suppression de fichiers ou données comporte un risque d'erreur humaine.
- **Règle 200 :** Vérifier que l'application ne crée pas de fichiers temporaires orphelins non nettoyés après une opération réussie ou annulée.
- **Règle 201 :** Écrire des tests unitaires pour les fonctions critiques : parsing, calcul de taille, filtrage, tri, règles métier, validation et utilitaires.
- **Règle 202 :** Écrire des tests d'intégration ou de composants/widgets pour vérifier les flux complets et l'interaction entre couches.
- **Règle 203 :** Tester systématiquement les cas limites : valeurs nulles, listes vides, zéro résultat, maximums, caractères spéciaux/Unicode, permissions refusées, erreurs réseau.
- **Règle 204 :** Tester la non-régression après chaque correction de bug afin que le même problème ne réapparaisse pas.
- **Règle 205 :** Ne jamais modifier un test uniquement pour le faire passer si le comportement réel de l'application est faux : corriger le code ou justifier clairement le changement de spécification.
- **Règle 206 :** Garder les tests rapides, déterministes, indépendants de l'ordre d'exécution et non dépendants d'une connexion internet instable.
- **Règle 207 :** Vérifier que la suite de tests passe avant de considérer une fonctionnalité ou une correction comme achevée.
- **Règle 208 :** Maintenir un historique Git propre : commits atomiques, messages clairs décrivant l'intention et aucun fichier non désiré (`build/`, `.env`, caches, gros binaires inutiles) suivi par erreur.
- **Règle 209 :** Toujours inspecter `git status` et `git diff` (ou l'équivalent) avant de conclure une série de modifications.
- **Règle 210 :** Vérifier qu'aucun fichier sensible (`.env`, clés privées, certificats locaux, identifiants) n'est ajouté ou exposé.
- **Règle 211 :** Respecter le versioning sémantique (`MAJOR.MINOR.PATCH`) lors des versions/releases et mettre à jour le changelog ou les notes de version de manière exacte.
- **Règle 212 :** Vérifier la cohérence des numéros de version et noms d'application dans les fichiers de configuration, manifests et interfaces.
- **Règle 213 :** Avant toute livraison ou publication, effectuer un contrôle complet : syntaxe, compilation/build, analyse statique, tests, UI et périmètre.
- **Règle 214 :** Documenter clairement les prérequis, commandes de build/exécution, variables d'environnement et étapes de test dans le `README.md` ou la documentation du projet.
- **Règle 215 :** Garder la documentation synchronisée avec le code réel afin qu'elle ne décrive pas des fonctions obsolètes ou inexistantes.
- **Règle 216 :** Ne jamais laisser de serveur de test, processus zombie ou port occupé en arrière-plan sans le signaler.
- **Règle 217 :** Respecter les licences des bibliothèques et ressources utilisées dans le projet.
- **Règle 218 :** Appliquer la validation côté serveur ET côté client pour toute donnée critique ou soumission de formulaire.
- **Règle 219 :** Limiter la taille des téléchargements et fichiers acceptés afin d'éviter les saturations mémoire ou attaques par déni de service.
- **Règle 220 :** Protéger les points d'entrée API contre les accès non autorisés, les requêtes malformées et les erreurs internes exposant la stacktrace brute aux utilisateurs.
- **Règle 221 :** Utiliser des requêtes HTTP sécurisées (`HTTPS`) pour tout échange externe sensible.
- **Règle 222 :** Vérifier l'état des liens, routes, assets et endpoints après toute refactorisation ou renommage.
- **Règle 223 :** Lors d'une migration de framework, langage ou bibliothèque, procéder par étapes progressives et vérifier chaque module avant de passer au suivant.
- **Règle 224 :** Conserver une sauvegarde ou un point de restauration propre (branche, commit ou sauvegarde explicite) avant une refactorisation majeure.
- **Règle 225 :** Éviter les dépendances cachées à des chemins absolus locaux d'une machine spécifique (`C:\Users\...` ou `/home/user/...` codés en dur).
- **Règle 226 :** Rendre les chemins et configurations portables entre environnements et machines.
- **Règle 227 :** Vérifier que les scripts (`bash`, `sh`, `ps1`, `python`, `node`) ont des permissions/shebangs corrects et gèrent les erreurs (`set -euo pipefail` en bash).
- **Règle 228 :** Dans les scripts shell, toujours mettre les variables entre guillemets (`"$VAR"`) pour éviter les erreurs sur les espaces ou caractères spéciaux.
- **Règle 229 :** Dans les scripts, vérifier la présence des outils requis avant de les appeler et afficher des messages clairs en cas d'absence.
- **Règle 230 :** Éviter les commandes interactives bloquantes (prompts attendant une entrée clavier infinie) dans les scripts automatisés.
- **Règle 231 :** Assurer une gestion propre des signaux d'interruption (`SIGINT`, `SIGTERM`) dans les scripts et services longs.
- **Règle 232 :** Maintenir une structure de code lisible même sous pression de temps : la vitesse ne doit jamais sacrifier la justesse syntaxique ou logique.
- **Règle 233 :** Réutiliser les composants, thèmes et services existants du projet avant d'en créer de nouveaux doublons.
- **Règle 234 :** Vérifier que chaque nouvelle fonctionnalité s'intègre harmonieusement avec le reste de l'application (même style, même gestion d'état, même journalisation, mêmes règles d'UI).
- **Règle 235 :** Éviter les configurations globales mutables et imprévisibles partagées sans contrôle.
- **Règle 236 :** Contrôler la taille et la complexité des fichiers : découper les fichiers devenus trop longs ou trop complexes en sous-modules clairs.
- **Règle 237 :** Garder les noms de variables, fonctions, classes et fichiers cohérents avec le domaine métier de l'application.
- **Règle 238 :** Éviter les acronymes obscurs ou abréviations ambiguës lorsque le nom complet est plus clair.
- **Règle 239 :** Vérifier la cohérence des unités, libellés et formats d'affichage sur tous les écrans (pas de mélange incohérent de formats).
- **Règle 240 :** S'assurer que toute action utilisateur a une réponse visible, compréhensible et fiable.
- **Règle 241 :** Ne jamais ignorer une régression signalée par l'utilisateur : la traiter comme prioritaire, en identifier la cause exacte et la corriger durablement.
- **Règle 242 :** Maintenir un niveau d'exigence élevé sur la propreté du code, la clarté de l'interface et la fidélité aux instructions.
- **Règle 243 :** Respecter scrupuleusement l'ordre des priorités donné par l'utilisateur.
- **Règle 244 :** Ne jamais prendre d'initiatives qui contredisent ou compliquent inutilement ce que l'utilisateur a demandé.
- **Règle 245 :** Faire preuve de rigueur constante du premier fichier jusqu'au dernier fichier vérifié.
- **Règle 246 :** Toujours vérifier qu'il ne reste aucune erreur de syntaxe, aucun import cassé et aucune référence manquante avant de conclure.
- **Règle 247 :** Toujours livrer un travail propre, structuré, prêt à être utilisé et vérifié.
- **Règle 248 :** Si un point nécessite une décision ou une action manuelle de l'utilisateur, l'indiquer clairement, simplement et sans ambiguïté.
- **Règle 249 :** Appliquer ces 250 règles comme un socle permanent dans tous les projets, agents et sessions.
- **Règle 250 :** Règle finale absolue : faire juste, propre, complet, vérifié et fidèle à la parole de l'utilisateur, sans faute.

---

## SECTION 7 : PRÉSENCE PUBLIQUE ET COHÉRENCE GITHUB (RÈGLE 251)

- **Règle 251 :** À chaque mission, et **à chaque nouvelle mise à jour des applications**, tu dois vérifier et mettre à jour la présence publique du projet : profil GitHub (`README` du profil), site GitHub/Pages (`github.io`) et dépôts concernés. Tu dois ouvrir le site github.io dans **Microsoft Edge**, le contrôler et modifier tout ce qui est obsolète (versions des applications, anciens noms comme « nettoyer PC Reel » qui doivent devenir « The Golden Clean », liens morts, descriptions périmées), puis intégrer les changements dans le dépôt approprié. Tu dois préserver le travail existant de l'utilisateur et les identifiants techniques nécessaires aux mises à jour.
