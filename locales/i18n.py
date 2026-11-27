import json
from pathlib import Path
from typing import Any

# Qo'llab-quvvatlanadigan tillar ro'yxati
SUPPORTED_LANGUAGES = ("uz", "ru", "en")
DEFAULT_LANGUAGE = "uz"

_LOCALES_DIR = Path(__file__).parent
_TRANSLATIONS: dict[str, dict[str, str]] = {}


def _load_translations() -> None:
    """Barcha JSON tarjima fayllarini xotiraga yuklaydi."""
    for lang in SUPPORTED_LANGUAGES:
        file_path = _LOCALES_DIR / f"{lang}.json"
        if file_path.exists():
            with open(file_path, "r", encoding="utf-8") as f:
                _TRANSLATIONS[lang] = json.load(f)
        else:
            _TRANSLATIONS[lang] = {}


_load_translations()


def t(lang: str | None, key: str, **kwargs: Any) -> str:
    """
    Berilgan til va kalit bo'yicha tarjima matnini qaytaradi.
    Agar til yoki kalit topilmasa, standart (uz) tiliga murojaat qiladi.
    """
    selected_lang = lang if lang in _TRANSLATIONS else DEFAULT_LANGUAGE
    text = _TRANSLATIONS.get(selected_lang, {}).get(key)
    if text is None:
        text = _TRANSLATIONS.get(DEFAULT_LANGUAGE, {}).get(key, key)
    if kwargs:
        try:
            return text.format(**kwargs)
        except KeyError:
            return text
    return text
