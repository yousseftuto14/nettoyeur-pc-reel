"""Traduction FR/AR de l'interface The Golden Clean.

Le français reste la langue par défaut. ``tr(texte_fr)`` retourne la traduction
arabe connue, sinon le texte français d'origine : aucune clé manquante ne
peut donc casser l'interface. La langue est persistée dans settings.json.

LIMITE HONNÊTE DU RTL : Tkinter/CustomTkinter ne gèrent pas le bidirectionnel
natif (shaping des lettres arabes, ordre visuel des chiffres, miroir complet
des conteneurs). Ce module aligne les libellés à droite quand le widget le
permet (``anchor()`` / ``justify()``) et traduit les textes visibles ciblés ;
il ne prétend PAS fournir un RTL intégral. Voir NOTES_5.3.0.md.
"""

from __future__ import annotations

from . import settings
from .utils import log

# La clé est le texte français réellement affiché par l'application.
TRANSLATIONS: dict[str, str] = {
    # Navigation
    "MONITORING": "المراقبة",
    "PROCESSUS": "العمليات",
    "NETTOYAGE": "التنظيف",
    "DÉMARRAGE": "بدء التشغيل",
    "STOCKAGE": "التخزين",
    "WIDGETS BUREAU": "أدوات سطح المكتب",
    "OUTILS": "الأدوات",
    "STATISTIQUES": "الإحصائيات",
    "JOURNAL": "السجل",
    "À PROPOS": "حول",
    "CONSOLE DEV": "وحدة المطور",
    # Titres d'onglets
    "Centre de contrôle": "مركز التحكم",
    "Processus & mémoire": "العمليات والذاكرة",
    "Nettoyage intégral": "تنظيف شامل",
    "Démarrage système": "بدء تشغيل النظام",
    "Analyse du stockage": "تحليل التخزين",
    "Widgets du bureau": "أدوات سطح المكتب",
    "Outils avancés": "أدوات متقدمة",
    "Statistiques · 30 jours": "إحصائيات · 30 يوماً",
    "Journal des opérations": "سجل العمليات",
    "Signature": "التوقيع",
    "Console dev · suivi & publication": "وحدة المطور · المتابعة والنشر",
    # En-tête et actions principales
    "RECHERCHE GLOBALE": "بحث عام",
    "● LIVE": "● مباشر",
    "QUITTER LE MODE KIOSQUE": "الخروج من وضع العرض",
    "SYSTÈME PROTÉGÉ  ·  aucun fichier Windows, antivirus ou pare-feu modifié":
        "نظام محمي · لا يتم تعديل أي ملف Windows أو مضاد فيروسات أو جدار حماية",
    "ACTUALISER": "تحديث",
    "NETTOYER LA SÉLECTION": "تنظيف المحدد",
    "SCANNER MON PROFIL": "فحص ملفي الشخصي",
    "CHOISIR UN DOSSIER": "اختيار مجلد",
    "ARRÊTER": "إيقاف",
    "OUVRIR": "فتح",
    "→ CORBEILLE": "→ سلة المحذوفات",
    "ANALYSER LE STOCKAGE": "تحليل التخزين",
    "ANALYSER LES DOUBLONS": "تحليل الملفات المكررة",
    "EXPORTER TXT": "تصدير TXT",
    "EXPORTER JSON": "تصدير JSON",
    "EXPORTER CSV": "تصدير CSV",
    "OUVRIR LE DOSSIER": "فتح المجلد",
    "TOUT AFFICHER": "عرض الكل",
    "APPLIQUER": "تطبيق",
    "APPLIQUER LES FILTRES": "تطبيق المرشحات",
    "RÉINITIALISER": "إعادة ضبط",
    "DÉMARRER LE BENCHMARK": "بدء القياس",
    "ANNULER": "إلغاء",
    "DÉMARRER LE SERVEUR": "بدء الخادم",
    "ARRÊTER LE SERVEUR": "إيقاف الخادم",
    "MODE PERFORMANCE": "وضع الأداء",
    "VÉRIFIER LES MISES À JOUR": "التحقق من التحديثات",
    # Réglages (À propos)
    "APPARENCE": "المظهر",
    "Or / Clair": "ذهبي / فاتح",
    "Or / Sombre": "ذهبي / داكن",
    "Bleu Nuit": "أزرق ليلي",
    "Custom": "مخصص",
    "TAILLE DU TEXTE": "حجم النص",
    "MODE KIOSKE": "وضع العرض",
    "MODE KIOSQUE : OFF  (clic = ON)": "وضع العرض : إيقاف (انقر للتشغيل)",
    "MODE KIOSQUE : ON  (clic = OFF)": "وضع العرض : تشغيل (انقر للإيقاف)",
    "RENDU": "العرض",
    "FAIBLE ENCRE": "حبر أقل",
    "FAIBLE ENCRE : ON  (clic = OFF)": "حبر أقل : تشغيل (انقر للإيقاف)",
    "FAIBLE ENCRE : OFF  (clic = ON)": "حبر أقل : إيقاف (انقر للتشغيل)",
    "CONTRASTE ÉLEVÉ": "تباين عالٍ",
    "CONTRASTE ÉLEVÉ : ON  (clic = OFF)": "تباين عالٍ : تشغيل (انقر للإيقاف)",
    "CONTRASTE ÉLEVÉ : OFF  (clic = ON)": "تباين عالٍ : إيقاف (انقر للتشغيل)",
    "LANGUE": "اللغة",
    "PRÉFÉRENCES": "التفضيلات",
    "EXPORTER LES RÉGLAGES": "تصدير الإعدادات",
    "IMPORTER LES RÉGLAGES": "استيراد الإعدادات",
    "ENGAGEMENTS": "الالتزامات",
    # Statistiques / camembert / calendrier / USB
    "CUMUL QUOTIDIEN": "التراكم اليومي",
    "RÉPARTITION PAR CATÉGORIE": "التوزيع حسب الفئة",
    "RÉPARTITION PAR JOUR": "التوزيع حسب اليوم",
    "OCTETS LIBÉRÉS PAR CATÉGORIE": "البايتات المحررة حسب الفئة",
    "Aucun nettoyage pour le moment": "لا توجد عمليات تنظيف حتى الآن",
    "Aucun nettoyage sur les 30 derniers jours": "لا توجد عمليات تنظيف خلال 30 يوماً",
    "CALENDRIER DU JOURNAL": "تقويم السجل",
    "MOIS COURANT": "الشهر الحالي",
    "MOIS PRÉCÉDENT": "الشهر السابق",
    "MOIS SUIVANT": "الشهر التالي",
    "Aucune activité ce jour": "لا يوجد نشاط في هذا اليوم",
    "LECTEURS AMOVIBLES (USB)": "الأقراص القابلة للإزالة (USB)",
    "DÉTECTER USB": "كشف USB",
    "SCANNER USB (LECTURE SEULE)": "فحص USB (للقراءة فقط)",
    "CORBEILLE USB": "سلة USB",
    "ENREGISTRER WHITELIST": "حفظ القائمة البيضاء",
    "ARRÊTER LE SCAN USB": "إيقاف فحص USB",
    "→ CORBEILLE (TOUS)": "→ سلة المحذوفات (الكل)",
    "Coche au moins une tâche.": "اختر مهمة واحدة على الأقل.",
    "GÉNÉRER RAPPORT HTML LOCAL": "إنشاء تقرير HTML محلي",
    "Aucun lecteur amovible détecté": "لم يتم العثور على قرص قابل للإزالة",
    # Dialogues / infobulles
    "Sélection": "التحديد",
    "Résultat": "النتيجة",
    "Scan": "فحص",
    "Occupé": "مشغول",
    "Affichage": "العرض",
    "Corbeille": "سلة المحذوفات",
    "Nettoyage ou analyse en cours : attends la fin de l'opération.":
        "التنظيف أو التحليل جارٍ : انتظر نهاية العملية.",
    "Sélectionne un élément dans la liste.": "اختر عنصراً من القائمة.",
    "Opération réversible.": "عملية قابلة للتراجع.",
    "Envoyer à la corbeille ?": "الإرسال إلى سلة المحذوفات؟",
    "Aucun lecteur amovible détecté.": "لم يتم العثور على قرص قابل للإزالة.",
    "Analyse en lecture seule : aucun fichier n'est modifié.":
        "فحص للقراءة فقط : لا يتم تعديل أي ملف.",
    "Jamais les disques fixes, System32 ni les outils de sécurité.":
        "لا يتم لمس الأقراص الثابتة أو System32 أو أدوات الحماية.",
    "Contraste renforcé : compatible avec tous les thèmes et le rendu plat.":
        "تباين عالٍ : متوافق مع جميع الثيمات والعرض المسطّح.",
    "Français par défaut. Le RTL natif n'est pas pris en charge par Tkinter.":
        "الفرنسية هي الافتراضية. Tkinter لا يدعم الاتجاه من اليمين إلى اليسار بشكل كامل.",
    # 5.4.0 — tableau de bord, doublons flous, comparateur, minuteur
    "TABLEAU DE BORD": "لوحة التحكم",
    "PROCESSEUR": "المعالج",
    "MÉMOIRE VIVE": "الذاكرة",
    "GRAPHIQUES": "الرسوميات",
    "RÉSEAU": "الشبكة",
    "RÉSEAU / WI-FI": "الشبكة / واي فاي",
    "▲ MONTER": "▲ أعلى",
    "▼ DESCENDRE": "▼ أسفل",
    "RÉINITIALISER L'ORDRE": "إعادة ترتيب الافتراضي",
    "ORDRE DES CARTES — GLISSER-DÉPOSER OU FLÈCHES": "ترتيب البطاقات — اسحب أو استخدم الأسهم",
    "Clique sur une carte puis utilise Monter / Descendre (clavier).":
        "انقر على بطاقة ثم استخدم أعلى / أسفل (لوحة المفاتيح).",
    "MODE DOUBLONS": "وضع التكرار",
    "HASH SHA-256": "تجزئة SHA-256",
    "NOM PROCHE (FLOU)": "اسم متقارب (غامض)",
    "SCORE": "الدرجة",
    "SEUIL DE SIMILARITÉ": "حد التشابه",
    "Aucune case n'est cochée automatiquement — choisis les fichiers à envoyer à la corbeille.":
        "لا يتم تحديد أي مربع تلقائياً — اختر الملفات المراد إرسالها إلى سلة المحذوفات.",
    "COMPARATEUR DE DOSSIERS (LECTURE SEULE)": "مقارنة المجلدات (للقراءة فقط)",
    "DOSSIER GAUCHE": "المجلد الأيسر",
    "DOSSIER DROIT": "المجلد الأيمن",
    "CHOISIR LE DOSSIER GAUCHE": "اختر المجلد الأيسر",
    "CHOISIR LE DOSSIER DROIT": "اختر المجلد الأيمن",
    "COMPARER": "قارن",
    "ARRÊTER LA COMPARAISON": "إيقاف المقارنة",
    "SEULEMENT À GAUCHE": "على اليسار فقط",
    "SEULEMENT À DROITE": "على اليمين فقط",
    "DIFFÉRENTS": "مختلفة",
    "IDENTIQUES": "متطابقة",
    "Comparaison récursive en lecture seule — aucune suppression depuis ce panneau.":
        "مقارنة متكررة للقراءة فقط — لا حذف من هذه اللوحة.",
    "MINUTEUR DE SESSION": "مؤقت الجلسة",
    "ACTIVER LE MINUTEUR": "تفعيل المؤقت",
    "PERSONNALISÉ": "مخصص",
    "RAPPEL : NETTOYER MAINTENANT": "تذكير: تنظيف الآن",
    "RÉARMER": "إعادة التشغيل",
    "NETTOYER MAINTENANT": "تنظيف الآن",
    "PLUS TARD": "لاحقاً",
    "Minuteur de session terminé.": "انتهت جلسة العمل.",
    "Aucune action automatique — que veux-tu faire ?":
        "لا يوجد إجراء تلقائي — ماذا تريد أن تفعل؟",
    "Sélectionne au moins un fichier.": "اختر ملفاً واحداً على الأقل.",
    "Sélectionne une carte dans le tableau de bord.": "اختر بطاقة من لوحة التحكم.",
    "TÉLÉMÉTRIE SYSTÈME  /  FLUX CONTINU": "قياسات النظام / تدفق مستمر",
    "MÉMOIRE": "الذاكرة",
    "GPU": "معالج الرسوميات",
    "CHEMIN (PREMIER FICHIER)": "المسار (الملف الأول)",
    "→ CORBEILLE (SÉLECTION)": "→ سلة المحذوفات (المحدد)",
    # 5.5.0 — corbeille intégrée, carte thermique, historique, arborescence
    "ARBORESCENCE": "شجرة المجلدات",
    "Arborescence · navigation sûre": "شجرة المجلدات · تصفح آمن",
    "CORBEILLE INTÉGRÉE": "سلة المحذوفات المدمجة",
    "ACTUALISER LA CORBEILLE": "تحديث سلة المحذوفات",
    "RESTAURER LA SÉLECTION": "استعادة المحدد",
    "VIDER LA CORBEILLE": "تفريغ سلة المحذوفات",
    "CARTE THERMIQUE DES DOSSIERS": "خريطة حرارية للمجلدات",
    "ANALYSER LA CARTE": "تحليل الخريطة",
    "HISTORIQUE DES RÉGLAGES": "سجل الإعدادات",
    "RÉPARTITION HORAIRE (24 H)": "التوزيع بالساعة (24 ساعة)",
    "RECHERCHE": "بحث",
    "CLÉ": "مفتاح",
    "ANCIENNE VALEUR": "القيمة القديمة",
    "NOUVELLE VALEUR": "القيمة الجديدة",
    "SOURCE": "المصدر",
    "RACINES SÛRES": "جذور آمنة",
    "REMONTER": "أعلى",
    "CALCULER LA TAILLE": "حساب الحجم",
    "Corbeille non lue.": "لم تقرأ سلة المحذوفات بعد.",
    "Indique un dossier racine.": "حدد مجلداً أساسياً.",
    "Aucune mesure en cours.": "لا يوجد قياس جارٍ.",
    "Aucun changement enregistré pour le moment.": "لا توجد تغييرات مسجلة حتى الآن.",
    "Aucun nettoyage enregistré : les 24 heures restent à zéro.":
        "لا توجد عمليات تنظيف مسجلة : تبقى الساعات الـ24 عند الصفر.",
    "Aucun dossier mesuré.\nChoisis une racine puis lance l'analyse.":
        "لم يتم قياس أي مجلد.\nاختر جذراً ثم ابدأ التحليل.",
    "Aucun nettoyage enregistré.\nLes 24 heures restent à zéro.":
        "لا توجد عمليات تنظيف مسجلة.\nتبقى الساعات الـ24 عند الصفر.",
    "Liste actualisée : vérifie son contenu puis clique à nouveau pour vider.":
        "تم تحديث القائمة : تحقق من محتواها ثم انقر مجدداً للتفريغ.",
    # 5.6.0 — signature GPG, fond photo, historique des mises à jour
    "SIGNATURE GPG DES RELEASES": "توقيع GPG للإصدارات",
    "FOND PHOTO LOCAL": "خلفية صورة محلية",
    "HISTORIQUE DES MISES À JOUR": "سجل التحديثات",
    "COMMANDES DE VÉRIFICATION": "أوامر التحقق",
    "CHOISIR UNE IMAGE": "اختيار صورة",
    "RETIRER L'IMAGE": "إزالة الصورة",
    "ACTUALISER L'HISTORIQUE": "تحديث السجل",
    "VOIR LA RELEASE": "عرض الإصدار",
    "Mise à jour disponible": "تحديث متاح",
    "Installer la mise à jour": "تثبيت التحديث",
    "Signature GPG": "توقيع GPG",
    "Aucune image de fond.": "لا توجد صورة خلفية.",
    # 5.7.0 — favoris, journal des permissions, dyslexie, sons, comparateur
    "FAVORIS": "المفضلة",
    "TOUT COCHER (FAVORIS)": "تحديد الكل (المفضلة)",
    "TOUT DÉCOCHER (FAVORIS)": "إلغاء الكل (المفضلة)",
    "JOURNAL DES PERMISSIONS": "سجل الأذونات",
    "MODE DYSLEXIE : ON  (clic = OFF)": "وضع عسر القراءة : تشغيل (انقر للإيقاف)",
    "MODE DYSLEXIE : OFF  (clic = ON)": "وضع عسر القراءة : إيقاف (انقر للتشغيل)",
    "SONS DISCRETS : ON  (clic = OFF)": "أصوات هادئة : تشغيل (انقر للإيقاف)",
    "SONS DISCRETS : OFF  (clic = ON)": "أصوات هادئة : إيقاف (انقر للتشغيل)",
    "COMPARATEUR DE VERSIONS": "مقارنة الإصدارات",
    "COMPARER LES VERSIONS": "مقارنة الإصدارات",
    "RELEASE 1": "الإصدار 1",
    "RELEASE 2": "الإصدار 2",
    "OUVRIR LE LIEN DIRECT": "فتح الرابط المباشر",
    # 5.8.0 — suggestions, densité, étiquettes, voix, assistant de mise à jour
    "SUGGESTIONS CONTEXTUELLES": "اقتراحات سياقية",
    "ACTUALISER LES SUGGESTIONS": "تحديث الاقتراحات",
    "MODE COMPACT": "وضع مضغوط",
    "MODE COMPACT : ON  (clic = OFF)": "وضع مضغوط : تشغيل (انقر للإيقاف)",
    "MODE COMPACT : OFF  (clic = ON)": "وضع مضغوط : إيقاف (انقر للتشغيل)",
    "PERSONNALISER LES ÉTIQUETTES": "تخصيص التسميات",
    "ÉCOUTER": "استمع",
    "ASSISTANT MISE À JOUR": "مساعد التحديث",
    "ACTUALISER LES RELEASES": "تحديث الإصدارات",
    "OUVRIR LES RELEASES GITHUB": "فتح إصدارات GitHub",
    "VOIR LA CLÉ PUBLIQUE": "عرض المفتاح العام",
    # 5.9.0 — urgence, suggestions journalisées, hors ligne, carte, réparation
    "ARRÊT D'URGENCE": "إيقاف الطوارئ",
    "RÉACTIVER LES ACTIONS": "إعادة تفعيل الإجراءات",
    "CARTE DES MODULES": "خريطة الوحدات",
    "HISTORIQUE DES SUGGESTIONS": "سجل الاقتراحات",
    "EXPORTER": "تصدير",
    "RÉPARATION LOCALE DES RÉGLAGES": "إصلاح الإعدادات محلياً",
    "ANALYSER": "تحليل",
    "MODE HORS LIGNE : ON  (clic = OFF)": "وضع عدم الاتصال : تشغيل (انقر للإيقاف)",
    "MODE HORS LIGNE : OFF  (clic = ON)": "وضع عدم الاتصال : إيقاف (انقر للتشغيل)",
}

_LISTENERS: list = []


def current_language() -> str:
    """Langue persistée, toujours ``fr`` ou ``ar``."""
    return settings.get_language()


def is_rtl() -> bool:
    return current_language() == "ar"


def tr(text) -> str:
    """Traduit un texte français connu ; sinon retourne le texte tel quel."""
    source = str(text)
    if not is_rtl():
        return source
    return TRANSLATIONS.get(source, source)


def anchor(french_fallback: str = "w") -> str:
    """Ancrage des libellés : à droite en arabe, sinon comportement d'origine."""
    return "e" if is_rtl() else french_fallback


def justify(french_fallback: str = "left") -> str:
    """Alignement des textes multilignes : droite en arabe."""
    return "right" if is_rtl() else french_fallback


def register_listener(callback) -> None:
    """Appelé après un changement de langue (reconstruction différée)."""
    if callback not in _LISTENERS:
        _LISTENERS.append(callback)


def set_language(lang: str) -> str:
    """Persiste la langue puis notifie l'interface."""
    value = settings.set_language(lang)
    log(f"Langue de l'interface : {value}.")
    for callback in list(_LISTENERS):
        try:
            callback(value)
        except Exception as exc:
            log(f"Notification de langue : {exc}", "WARNING")
    return value


def attach_tooltip(widget, text_fr: str) -> None:
    """Infobulle simple et réversible, traduite au moment de l'affichage."""
    holder = getattr(widget, "_tgc_tooltip_holder", None)
    if holder is not None:
        # Même widget, nouveau contenu (ex. case du calendrier) : on met à
        # jour le texte sans empiler les bindings.
        holder["text"] = text_fr
        return
    holder = {"text": text_fr, "window": None}
    setattr(widget, "_tgc_tooltip_holder", holder)

    def hide(_event=None) -> None:
        window = holder.get("window")
        if window is not None:
            try:
                window.destroy()  # type: ignore[attr-defined]
            except Exception:
                pass
            holder["window"] = None

    def show(_event=None) -> None:
        if (
            holder.get("window") is not None
            or not str(holder.get("text", "")).strip()
            or not widget.winfo_exists()
        ):
            return
        try:
            import tkinter as tk

            window = tk.Toplevel(widget.winfo_toplevel())
            window.wm_overrideredirect(True)
            window.attributes("-topmost", True)
            text = tr(holder["text"])
            label = tk.Label(
                window, text=text, justify=justify(),
                background="#FFFFFF" if not settings.get_high_contrast() else "#000000",
                foreground="#000000" if not settings.get_high_contrast() else "#FFFFFF",
                font=("Segoe UI", 9), padx=6, pady=3,
            )
            label.pack()
            window.update_idletasks()
            x = widget.winfo_rootx() + 12
            y = widget.winfo_rooty() + widget.winfo_height() + 4
            window.wm_geometry(f"+{x}+{y}")
            holder["window"] = window
        except Exception:
            hide()

    widget.bind("<Enter>", show, add="+")
    widget.bind("<Leave>", hide, add="+")
