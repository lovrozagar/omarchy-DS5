"""Is this a microphone button? Judged by its label, in the 80 languages of mic_words.json (tools/build_mic_words.py).

A label says "voice search" when it has a word for voice and a word for search of the same language, in any form and
order: "Pretražujte glasom" and "Pretraživanje po glasu" are the same. Words are compared by their stems, because
languages bend them. Scripts written without spaces (Chinese, Japanese, Thai ...) are compared as plain text."""
import json
import os
import re
import unicodedata
from functools import cache

MAX_LENGTH, MAX_WORDS = 60, 8   # longer is a sentence, not a button
STEM = 4                        # letters two forms of a word must share at least
KINDS = ("voice search", "dictate", "mic", "speak")     # best first

_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mic_words.json")
_NO_SPACES = re.compile(r"[\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")
_WORD = re.compile(r"[\w\u0900-\u0eff\u1000-\u109f\u1780-\u17ff]+")   # Asian vowel signs are part of the word
_BRANDS = re.compile(r"micro(?:soft|blog|-)\w*|マイクロ(?!フォン|ホン)\w*|마이크로(?!폰)\w*", re.IGNORECASE)

# English says it in more ways than the translations cover.
_DICTATE = re.compile(r"\b(dictat(e|ion)|diktira\w*|diktier\w*|spracheingabe|sprachsuche|voice (input|typing|mode)|speech to text"
                      r"|start (voice|recording|listening)|use (your )?(voice|microphone))\b")
_MIC = re.compile(r"^mic\b|\b(mute|unmute|your|the|my|on|off|use|open|start|stop|toggle|enable|disable) mic\b")
_NOT_IT = re.compile(r"\b(settings?|options|devices?|volume|close|dismiss|voice ?mail|voice channel|voice messages?"
                     r"|text to speech|permission\w*)\b")


class Language:
    def __init__(self, words):
        self.mic, self.speak, self.not_it = words["mic"], words["speak"], words["not_it"]
        search, said = ({w for phrase in words[kind] for w in _parts(phrase)} for kind in ("search", "voice_search"))
        voice = {w for phrase in words["voice"] for w in _parts(phrase)}
        self.voice = {w for w in voice if not any(_same_word(w, m) for m in self.mic)}
        self.search = search | {w for w in said if len(w) > STEM and not any(_related(w, v) for v in self.voice)}
        self.phrases = words["voice_search"]

        everything = [part for phrase in self.mic | self.speak | self.phrases | self.voice for part in _parts(phrase)]
        self._starts = {part[:3] for part in everything}
        self._unspaced = {part for part in everything if _NO_SPACES.search(part)}

    def may_say(self, text, words):
        """Cheap: most labels share not even a word's start with this language."""
        return any(word[:3] in self._starts for word in words) or any(part in text for part in self._unspaced)

    def kind(self, text, words):
        if any(_says(phrase, text, words) for phrase in self.phrases) or self._voice_search(text, words):
            return "voice search"
        if any(_says(phrase, text, words) for phrase in self.mic):
            return "mic"
        return "speak" if any(_says(phrase, text, words) for phrase in self.speak) else None

    def _voice_search(self, text, words):
        voice = {w for w in words if any(_related(w, v) for v in self.voice)}
        if voice and any(_related(w, s) for w in words for s in self.search if w not in voice):
            return True
        return any(_NO_SPACES.search(v) and v in text for v in self.voice) and \
            any(_NO_SPACES.search(s) and s in text for s in self.search)


def label_rank(label):
    """0 is the best match; None is not a microphone button."""
    text = _plain(_BRANDS.sub(" ", label or ""))
    words = _WORD.findall(text)
    if not words or len(text) > MAX_LENGTH or len(words) > MAX_WORDS:
        return None
    kinds = {language.kind(text, words) for language in _languages() if language.may_say(text, words)}
    if _DICTATE.search(text):
        kinds.add("dictate")
    if _MIC.search(text):
        kinds.add("mic")
    kinds.discard(None)
    return None if not kinds or is_other_button(label) else min(KINDS.index(kind) for kind in kinds)


def is_other_button(label):
    """"Microphone settings", "Allow microphone": about the microphone, but not its button."""
    text = _plain(label or "")
    words = f" {' '.join(_WORD.findall(text))} "
    return bool(_NOT_IT.search(text)) or any(_contains(phrase, text, words)
                                             for language in _languages() for phrase in language.not_it)


def _contains(phrase, text, spaced_words):
    return phrase in text if _NO_SPACES.search(phrase) else f" {phrase} " in spaced_words


def _says(phrase, text, words):
    """Every word of the phrase is there in some form, whatever the order."""
    if _NO_SPACES.search(phrase):
        return phrase in text
    return all(any(_same_word(part, word) for word in words) for part in _parts(phrase))


def _parts(phrase):
    """The words that carry the meaning: "po" and "by" don't."""
    if _NO_SPACES.search(phrase):
        return [phrase]
    parts = _WORD.findall(phrase)
    long = [part for part in parts if len(part) > 2]
    return long if len(long) > 1 else parts


@cache
def _same_word(one, other):
    """Two forms of a word share all but the ending. Short words have to be the same."""
    if one == other:
        return True
    shared = len(os.path.commonprefix((one, other)))
    return shared >= STEM and max(len(one), len(other)) - shared <= max(2, len(other) // 3)


@cache
def _related(one, other):
    """Looser: same root. Only safe where two such words have to come together."""
    shared = len(os.path.commonprefix((one, other)))
    return one == other or shared >= STEM and shared * 2 >= max(len(one), len(other)) or \
        shared >= 3 and shared in (len(one), len(other)) and abs(len(one) - len(other)) <= 3


def _plain(text):
    """Lower case, without Latin, Greek and Cyrillic accents and invisible characters."""
    letters = unicodedata.normalize("NFKD", text.casefold())
    kept = (c for c in letters if not "\u0300" <= c <= "\u036f" and unicodedata.category(c) != "Cf")
    return " ".join(unicodedata.normalize("NFC", "".join(kept)).split())


@cache
def _languages():
    with open(_FILE, encoding="utf-8") as file:
        table = json.load(file)
    return [Language({kind: {_plain(phrase) for phrase in phrases} for kind, phrases in words.items()})
            for words in table.values()]
