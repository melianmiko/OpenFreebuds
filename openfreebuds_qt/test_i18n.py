import pytest
from PyQt6.QtCore import QCoreApplication, QLibraryInfo, QTranslator

from openfreebuds_qt.constants import I18N_PATH
from openfreebuds_qt.utils.i18n import list_qtbase_locales, resolve_locale

SUPPORTED = ["de", "en", "es", "pt-BR", "ru", "tr_TR", "zh-CN"]
QT_TRANSLATIONS_PATH = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)


@pytest.mark.parametrize(("system_locale", "expected"), [
    ("zh_CN", "zh-CN"),
    ("zh-Hans-CN", "zh-CN"),
    ("de_DE", "de"),
    ("de_AT", "de"),
    ("es_ES", "es"),
    ("es_MX", "es"),
    ("pt_BR", "pt-BR"),
    ("pt_PT", "pt-BR"),
    ("ru_RU", "ru"),
    ("tr_TR", "tr_TR"),
    ("en_US", "en"),
    ("en_GB", "en"),
    ("fr_FR", "en"),
])
def test_system_locale_resolution(system_locale, expected):
    assert resolve_locale(system_locale, SUPPORTED) == expected


@pytest.mark.parametrize(("app_locale", "qt_locale"), [
    ("de", "de"),
    ("en", "en"),
    ("es", "es"),
    ("pt-BR", "pt_BR"),
    ("ru", "ru"),
    ("tr_TR", "tr"),
    ("zh-CN", "zh_CN"),
])
def test_qtbase_locale_uses_qt_file_names(app_locale, qt_locale):
    available = list_qtbase_locales(QT_TRANSLATIONS_PATH)
    assert qt_locale in available
    assert resolve_locale(app_locale, available) == qt_locale


def test_qtbase_translates_standard_text_control_menu():
    app = QCoreApplication.instance() or QCoreApplication([])
    available = list_qtbase_locales(QT_TRANSLATIONS_PATH)
    qt_locale = resolve_locale("zh-CN", available)
    translator = QTranslator()
    assert translator.load(f"qtbase_{qt_locale}", QT_TRANSLATIONS_PATH)
    app.installTranslator(translator)
    try:
        translated = translator.translate("QWidgetTextControl", "Copy &Link Location")
        assert translated
        assert "链接" in translated
        assert translator.translate("QWidgetTextControl", "Select All") == "全选"
    finally:
        app.removeTranslator(translator)


@pytest.mark.parametrize("locale", SUPPORTED)
def test_show_welcome_button_strings_are_translated(locale):
    expected = {
        "de": "Willkommensbildschirm anzeigen",
        "en": "Show welcome screen",
        "es": "Mostrar pantalla de bienvenida",
        "pt-BR": "Mostrar tela de boas-vindas",
        "ru": "Показать экран приветствия",
        "tr_TR": "Karşılama ekranını göster",
        "zh-CN": "显示欢迎界面",
    }

    app = QCoreApplication.instance() or QCoreApplication([])
    translator = QTranslator()
    assert translator.load(str(I18N_PATH / f"{locale}.qm"))
    app.installTranslator(translator)
    try:
        assert translator.translate("OfbQtUiSettingsModule", "Show welcome screen") == expected[locale]
    finally:
        app.removeTranslator(translator)


@pytest.mark.parametrize("locale", SUPPORTED)
def test_system_notification_strings_are_translated(locale):
    expected = {
        "de": ("Sturz-Erinnerung", "Reinigungserinnerung"),
        "en": ("Drop reminder", "Cleaning reminder"),
        "es": ("Recordatorio de caída", "Recordatorio de limpieza"),
        "pt-BR": ("Lembrete de queda", "Lembrete de limpeza"),
        "ru": ("Напоминание о падении", "Напоминание о чистке"),
        "tr_TR": ("Düşme hatırlatıcısı", "Temizlik hatırlatıcısı"),
        "zh-CN": ("掉落提醒", "清洁提醒"),
    }

    app = QCoreApplication.instance() or QCoreApplication([])
    translator = QTranslator()
    assert translator.load(str(I18N_PATH / f"{locale}.qm"))
    app.installTranslator(translator)
    try:
        assert translator.translate(
            "OfbQtSystemNotificationService", "Drop reminder") == expected[locale][0]
        assert translator.translate(
            "OfbQtSystemNotificationService", "Cleaning reminder") == expected[locale][1]
        cleaning_body = translator.translate(
            "OfbQtSystemNotificationService",
            "The charging contacts of your {0} may be dirty. "
            "Please clean the charging case and the earbud contacts.",
        )
        drop_body = translator.translate(
            "OfbQtSystemNotificationService",
            "Your {0} earbuds may have fallen. Please check whether they are lost.",
        )
        assert "{0}" in cleaning_body
        assert "{0}" in drop_body
        if locale != "en":
            assert cleaning_body != (
                "The charging contacts of your {0} may be dirty. "
                "Please clean the charging case and the earbud contacts."
            )
    finally:
        app.removeTranslator(translator)


@pytest.mark.parametrize("locale", SUPPORTED)
def test_tone_import_and_drop_alert_strings_are_translated(locale):
    expected = {
        "de": ("ZIP importieren", "Sturz-Warnung", "Importiert: {0}, übersprungen: {1}, fehlgeschlagen: {2}."),
        "en": ("Import ZIP", "Drop alert", "Imported {0}, skipped {1}, failed {2}."),
        "es": ("Importar ZIP", "Alerta de caída", "Importados: {0}, omitidos: {1}, fallidos: {2}."),
        "pt-BR": ("Importar ZIP", "Alerta de queda", "Importados: {0}, ignorados: {1}, falharam: {2}."),
        "ru": ("Импортировать ZIP", "Оповещение о падении", "Импортировано: {0}, пропущено: {1}, ошибок: {2}."),
        "tr_TR": ("ZIP içe aktar", "Düşme uyarısı", "İçe aktarılan: {0}, atlanan: {1}, başarısız: {2}."),
        "zh-CN": ("导入 ZIP", "掉落提示", "已导入 {0} 个，跳过 {1} 个，失败 {2} 个。"),
    }

    app = QCoreApplication.instance() or QCoreApplication([])
    translator = QTranslator()
    assert translator.load(str(I18N_PATH / f"{locale}.qm"))
    app.installTranslator(translator)
    try:
        assert translator.translate("OfbQtDeviceOtherSettingsModule", "Import ZIP") == expected[locale][0]
        assert translator.translate("OfbQtDeviceOtherSettingsModule", "Drop alert") == expected[locale][1]
        assert translator.translate(
            "OfbQtDeviceOtherSettingsModule",
            "Imported {0}, skipped {1}, failed {2}.",
        ) == expected[locale][2]
    finally:
        app.removeTranslator(translator)


@pytest.mark.parametrize("locale", SUPPORTED)
def test_left_right_auto_strings_are_translated(locale):
    expected = {
        "de": ("Links-rechts-Automatik aktivieren",
               "Die Ohrhörer sind austauschbar. Setze sie ein und neige den Kopf leicht, "
               "um die Kanäle automatisch zu korrigieren."),
        "en": ("Enable left-right auto-switch",
               "The earbuds are interchangeable. After putting them in, dip your head "
               "slightly to auto-correct the channels."),
        "es": ("Activar cambio automático izquierda-derecha",
               "Los auriculares son intercambiables. Después de ponértelos, inclina "
               "ligeramente la cabeza para corregir automáticamente los canales."),
        "pt-BR": ("Ativar troca automática esquerda-direita",
                  "Os fones são intercambiáveis. Depois de colocá-los, incline levemente "
                  "a cabeça para corrigir os canais automaticamente."),
        "ru": ("Включить автоопределение левого/правого наушника",
               "Наушники взаимозаменяемы. После надевания слегка наклоните голову, "
               "чтобы автоматически исправить каналы."),
        "tr_TR": ("Sol-sağ otomatik geçişi etkinleştir",
                  "Kulaklıklar birbirinin yerine kullanılabilir. Takdıktan sonra "
                  "kanalların otomatik düzeltilmesi için başınızı hafifçe eğin."),
        "zh-CN": ("开启左右耳自适应",
                  "耳机不分左右，可随意佩戴。佩戴后微点头，耳机会自动校正声道。"),
    }

    app = QCoreApplication.instance() or QCoreApplication([])
    translator = QTranslator()
    assert translator.load(str(I18N_PATH / f"{locale}.qm"))
    app.installTranslator(translator)
    try:
        assert translator.translate(
            "OfbQtDeviceOtherSettingsModule", "Enable left-right auto-switch") == expected[locale][0]
        assert translator.translate(
            "OfbQtDeviceOtherSettingsModule",
            "The earbuds are interchangeable. After putting them in, dip your head "
            "slightly to auto-correct the channels.",
        ) == expected[locale][1]
    finally:
        app.removeTranslator(translator)


@pytest.mark.parametrize("locale", SUPPORTED)
def test_quiet_environment_volume_strings_are_translated(locale):
    expected = {
        "de": ("Lautstärke in ruhiger Umgebung",
               "Lautstärke in ruhiger Umgebung verringern",
               "Verringert die Anruf- und Medienlautstärke in ruhiger Umgebung automatisch "
               "anhand des Umgebungsgeräuschs."),
        "en": ("Quiet environment volume",
               "Reduce volume in quiet environments",
               "Lowers call and media volume automatically in quiet environments, "
               "based on the ambient noise level."),
        "es": ("Volumen en entornos silenciosos",
               "Reducir el volumen en entornos silenciosos",
               "Reduce automáticamente el volumen de llamadas y multimedia en entornos "
               "silenciosos según el nivel de ruido ambiental."),
        "pt-BR": ("Volume em ambientes silenciosos",
                  "Reduzir o volume em ambientes silenciosos",
                  "Reduz automaticamente o volume de chamadas e mídia em ambientes "
                  "silenciosos, com base no nível de ruído ambiente."),
        "ru": ("Громкость в тихой обстановке",
               "Уменьшать громкость в тихой обстановке",
               "Автоматически уменьшает громкость вызовов и мультимедиа в тихой обстановке "
               "с учётом уровня окружающего шума."),
        "tr_TR": ("Sessiz ortam ses düzeyi",
                  "Sessiz ortamlarda ses düzeyini azalt",
                  "Sessiz ortamlarda ortam gürültüsüne göre arama ve medya ses düzeyini "
                  "otomatik olarak azaltır."),
        "zh-CN": ("安静环境音量",
                  "安静环境减小音量",
                  "在安静环境中通话和播放媒体时，根据环境噪声自动减小音量。"),
    }

    app = QCoreApplication.instance() or QCoreApplication([])
    translator = QTranslator()
    assert translator.load(str(I18N_PATH / f"{locale}.qm"))
    app.installTranslator(translator)
    try:
        assert translator.translate(
            "OfbQtDeviceOtherSettingsModule", "Quiet environment volume") == expected[locale][0]
        assert translator.translate(
            "OfbQtDeviceOtherSettingsModule", "Reduce volume in quiet environments") == expected[locale][1]
        assert translator.translate(
            "OfbQtDeviceOtherSettingsModule",
            "Lowers call and media volume automatically in quiet environments, "
            "based on the ambient noise level.",
        ) == expected[locale][2]
    finally:
        app.removeTranslator(translator)


@pytest.mark.parametrize("locale", SUPPORTED)
def test_cervical_health_strings_are_translated(locale):
    expected = {
        "de": ("Zervikale Gesundheit (experimentell)",
               "Haltungsüberwachung aktivieren",
               "Empfangene Datenframes: 0",
               "Empfangene Datenframes: {}",
               "Experimentell. Fragt die Haltungskommandos der Brille ab und protokolliert "
               "Rohdatenframes; Winkelwerte werden noch nicht dekodiert."),
        "en": ("Cervical health (experimental)",
               "Enable posture monitoring",
               "Frames received: 0",
               "Frames received: {}",
               "Experimental. Probes the glasses' posture commands and records raw frames "
               "in the log; decoded angles are not available yet."),
        "es": ("Salud cervical (experimental)",
               "Activar el seguimiento de la postura",
               "Tramas recibidas: 0",
               "Tramas recibidas: {}",
               "Experimental. Consulta los comandos de postura de las gafas y registra las "
               "tramas sin procesar; aún no se decodifican los ángulos."),
        "pt-BR": ("Saúde cervical (experimental)",
                  "Ativar monitoramento de postura",
                  "Quadros recebidos: 0",
                  "Quadros recebidos: {}",
                  "Experimental. Consulta os comandos de postura dos óculos e registra quadros "
                  "brutos; os ângulos ainda não são decodificados."),
        "ru": ("Здоровье шеи (экспериментально)",
               "Включить контроль осанки",
               "Получено кадров: 0",
               "Получено кадров: {}",
               "Экспериментально. Запрашивает команды осанки очков и записывает необработанные "
               "кадры в журнал; углы пока не декодируются."),
        "tr_TR": ("Boyun sağlığı (deneysel)",
                  "Duruş izlemeyi etkinleştir",
                  "Alınan kare sayısı: 0",
                  "Alınan kare sayısı: {}",
                  "Deneysel. Gözlüğün duruş komutlarını sorgular ve ham kareleri günlüğe "
                  "kaydeder; açılar henüz çözümlenmiyor."),
        "zh-CN": ("颈椎健康（实验性）",
                  "开启姿态监测",
                  "已接收数据帧：0",
                  "已接收数据帧：{}",
                  "实验性功能。将探测眼镜的姿态指令并把原始数据帧写入日志，暂未解码角度数据。"),
    }

    app = QCoreApplication.instance() or QCoreApplication([])
    translator = QTranslator()
    assert translator.load(str(I18N_PATH / f"{locale}.qm"))
    app.installTranslator(translator)
    try:
        for source, text in zip(
            ("Cervical health (experimental)",
             "Enable posture monitoring",
             "Frames received: 0",
             "Frames received: {}",
             "Experimental. Probes the glasses' posture commands and records raw frames "
             "in the log; decoded angles are not available yet."),
            expected[locale],
        ):
            assert translator.translate("OfbQtDeviceOtherSettingsModule", source) == text
    finally:
        app.removeTranslator(translator)


@pytest.mark.parametrize("locale", SUPPORTED)
def test_pro_5_gesture_strings_are_translated(locale):
    expected = {
        "de": ("Einmal zusammendrücken", "Zusammengedrückt halten",
               "Anruf annehmen/beenden", "Anruf ablehnen", "Geräuschkontrolle"),
        "en": ("Pinch once", "Pinch & hold", "Answer/end call", "Reject call", "Noise control"),
        "es": ("Pellizcar una vez", "Pellizcar y mantener",
               "Responder/finalizar llamada", "Rechazar llamada", "Control de ruido"),
        "pt-BR": ("Apertar uma vez", "Apertar e manter",
                  "Atender/encerrar chamada", "Rejeitar chamada", "Controle de ruído"),
        "ru": ("Сжатие один раз", "Сжатие и удержание",
               "Ответ на вызов/завершение вызова", "Отклонение вызова", "Контроль уровня шума"),
        "tr_TR": ("Bir kez sıkıştır", "Sıkıştır ve basılı tut",
                  "Arama yanıtla/sonlandır", "Arama reddet", "Gürültü kontrolü"),
        "zh-CN": ("按捏一下", "捏住", "接听/挂断电话", "拒接来电", "噪声控制"),
    }

    app = QCoreApplication.instance() or QCoreApplication([])
    translator = QTranslator()
    assert translator.load(str(I18N_PATH / f"{locale}.qm"))
    app.installTranslator(translator)
    try:
        sources = ("Pinch once", "Pinch & hold", "Answer/end call", "Reject call", "Noise control")
        for source, translation in zip(sources, expected[locale]):
            assert translator.translate("OfbQtGesturesModule", source) == translation

        labels = (
            "Pinch once",
            "Pinch once in call",
            "Pinch twice",
            "Pinch twice in call",
            "Pinch three times",
            "Pinch & hold",
        )
        for source in labels:
            translation = translator.translate("OfbQtGesturesModule", source)
            assert translation
            if locale != "en":
                assert translation != source
    finally:
        app.removeTranslator(translator)


def test_first_run_dialog_strings_are_translated():
    app = QCoreApplication.instance() or QCoreApplication([])
    translator = QTranslator()
    assert translator.load(str(I18N_PATH / "zh-CN.qm"))
    app.installTranslator(translator)
    try:
        assert translator.translate("OfbQtFirstRunDialog", "Welcome") == "欢迎"
        assert translator.translate("OfbQtFirstRunDialog", "Get started") == "开始使用"
    finally:
        app.removeTranslator(translator)


def test_internal_freeclip_codename_is_not_user_visible():
    from openfreebuds_qt.app.module.device_colors import translate_model_name
    from openfreebuds_qt.app.module.device_info import _device_title

    assert translate_model_name("Dove") == "HUAWEI FreeClip"
    assert translate_model_name("DOVE") == "HUAWEI FreeClip"
    assert translate_model_name("HUAWEI FreeClip") == "HUAWEI FreeClip"
    assert _device_title({"field_2": "Dove (00014B)"}) == "HUAWEI FreeClip"
    assert _device_title({"field_2": "HUAWEI FreeClip (00014B)"}) == "HUAWEI FreeClip"


def test_battery_logger_strings_are_translated():
    app = QCoreApplication.instance() or QCoreApplication([])
    translator = QTranslator()
    assert translator.load(str(I18N_PATH / "zh-CN.qm"))
    app.installTranslator(translator)
    try:
        assert translator.translate("OfbQtMainWindow", "Battery logger") == "电量记录"
        assert translator.translate("OfbQtBatteryLoggerModule", "Recording controls") == "记录控制"
        assert translator.translate("OfbQtBatteryLoggerModule", "Start recording") == "开始记录"
        assert translator.translate("OfbQtBatteryLoggerModule", "Export CSV") == "导出 CSV"
        assert translator.translate("OfbQtBatteryLoggerModule", "Charging case") == "充电盒"
        assert translator.translate("OfbQtBatteryLoggerModule", "Battery curve") == "电量曲线"
        assert translator.translate(
            "OfbQtBatteryLoggerModule", "Recording | device disconnected - logging 0%"
        ) == "记录中 | 设备已断开，正在记录 0%"
        assert translator.translate(
            "OfbQtBatteryChart", "No data yet. Start recording to draw a curve."
        ) == "暂无数据。开始记录后将绘制曲线。"
        assert translator.translate(
            "OfbQtBatteryLoggerModule", "Recording is large; consider exporting and clearing."
        ) == "记录较大，建议导出 CSV 后清空。"
    finally:
        app.removeTranslator(translator)


def test_device_filter_strings_are_translated():
    app = QCoreApplication.instance() or QCoreApplication([])
    translator = QTranslator()
    assert translator.load(str(I18N_PATH / "zh-CN.qm"))
    app.installTranslator(translator)
    try:
        assert translator.translate(
            "OfbQtDeviceSelectModule", "Show unsupported"
        ) == "显示可能不支持的设备"
        assert translator.translate(
            "OfbQtDeviceSelectModule",
            "Also show all other paired Bluetooth devices that may not be supported.",
        ) == "同时显示其他可能不受支持的已配对蓝牙设备。"
        assert translator.translate(
            "OfbQtDeviceSelectModule",
            "List below shows compatible Huawei devices paired with your device. "
            "Enable the checkbox to list all other paired Bluetooth devices.",
        ) == "以下列表显示与您的设备配对的兼容华为设备。勾选「显示可能不支持的设备」可列出其他已配对蓝牙设备。"
    finally:
        app.removeTranslator(translator)
