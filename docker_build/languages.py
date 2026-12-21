"""Languages offered in the UI: each one Amazon Translate supports *and* has an Amazon Polly
neural voice for, so every translation can be read aloud by a native speaker."""

from typing import NamedTuple


class Language(NamedTuple):
    name: str
    polly_code: str  # Polly LanguageCode for the voice
    voice: str       # Polly neural voice ID


# Keyed by Amazon Translate language code.
LANGUAGES: dict[str, Language] = {
    "ar": Language("Arabic", "ar-AE", "Hala"),
    "zh": Language("Chinese (Simplified)", "cmn-CN", "Zhiyu"),
    "cs": Language("Czech", "cs-CZ", "Jitka"),
    "da": Language("Danish", "da-DK", "Sofie"),
    "nl": Language("Dutch", "nl-NL", "Laura"),
    "en": Language("English", "en-US", "Joanna"),
    "fi": Language("Finnish", "fi-FI", "Suvi"),
    "fr": Language("French", "fr-FR", "Lea"),
    "de": Language("German", "de-DE", "Vicki"),
    "it": Language("Italian", "it-IT", "Bianca"),
    "ja": Language("Japanese", "ja-JP", "Kazuha"),
    "ko": Language("Korean", "ko-KR", "Seoyeon"),
    "no": Language("Norwegian", "nb-NO", "Ida"),
    "pl": Language("Polish", "pl-PL", "Ola"),
    "pt": Language("Portuguese (Brazil)", "pt-BR", "Camila"),
    "es": Language("Spanish", "es-ES", "Lucia"),
    "sv": Language("Swedish", "sv-SE", "Elin"),
    "tr": Language("Turkish", "tr-TR", "Burcu"),
}

# Amazon Translate can *read* far more languages than we can speak; auto-detect may return any
# of these, so the UI can still name the detected language.
DETECTABLE_NAMES = {code: lang.name for code, lang in LANGUAGES.items()} | {
    "bg": "Bulgarian", "el": "Greek", "he": "Hebrew", "hi": "Hindi", "hu": "Hungarian",
    "id": "Indonesian", "ro": "Romanian", "ru": "Russian", "th": "Thai", "uk": "Ukrainian",
    "vi": "Vietnamese", "zh-TW": "Chinese (Traditional)",
}
