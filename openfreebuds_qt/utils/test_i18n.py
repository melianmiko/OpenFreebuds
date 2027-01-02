import pytest

from openfreebuds_qt.utils.i18n import match_locale

AVAILABLE = ['de', 'en', 'es', 'pt-BR', 'ru', 'tr_TR', 'zh-CN']


@pytest.mark.parametrize("locale, expected", [
    ("zh_CN", "zh-CN"),
    ("pt_BR", "pt-BR"),
    ("tr_TR", "tr_TR"),
    ("de_AT", "de"),
    ("zh-CN", "zh-CN"),
    ("ja_JP", "en"),
])
def test_match_locale(locale, expected):
    assert match_locale(locale, AVAILABLE) == expected
