#!/usr/bin/python3
"""Writes dualsense/mic_words.json: what microphone buttons are called in every language Chrome is translated to.

    tools/build_mic_words.py [cache folder]

Nothing is translated by hand. Sources: Chromium's own translations (BSD-3-Clause), Unicode CLDR's names of the microphone
emoji (Unicode-3.0) and Wikidata's names for the human voice (CC0). Run it again to refresh the file; ds5 itself never goes online."""
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from html import unescape

LANGUAGES = """af am ar as az be bg bn bs ca cs cy da de el es es-419 et eu fa fi fil fr fr-CA gl gu hi hr hu hy id is it
iw ja ka kk km kn ko ky lo lt lv mk ml mn mr ms my ne nl no or pa pl pt-BR pt-PT ro ru si sk sl sq sr sr-Latn sv sw ta te
th tr uk ur uz vi zh-CN zh-HK zh-TW zu""".split()
CLDR_NAME = {"iw": "he", "fil": "fil", "es-419": "es_419", "fr-CA": "fr_CA", "pt-BR": "pt", "pt-PT": "pt_PT",
             "sr-Latn": "sr_Latn", "zh-CN": "zh", "zh-HK": "zh_Hant_HK", "zh-TW": "zh_Hant"}
CHROMIUM = "https://raw.githubusercontent.com/chromium/chromium/main/"
XTB = ("chrome/app/resources/generated_resources_{}.xtb", "components/strings/components_strings_{}.xtb")
CLDR = "https://raw.githubusercontent.com/unicode-org/cldr/main/common/annotations/{}.xml"
WIKIDATA_VOICE = "https://www.wikidata.org/wiki/Special:EntityData/Q7390.json"
WIKIDATA_NAME = {"iw": "he", "no": "nb", "fil": "tl", "zh-CN": "zh-hans", "zh-TW": "zh-hant", "zh-HK": "zh-hk", "pt-BR": "pt-br",
                 "sr-Latn": "sr-el"}

ENGLISH = {
    "voice_search": ["Search by voice", "Voice search"],
    "search": ["Search"],
    "voice": ["Voice", "Speech"],
    "speak": ["Speak now", "Speech recognition"],
    "mic": ["Microphone", "Mute microphone", "Unmute microphone"],
    "not_it": ["Settings", "Options", "Device", "Help", "Learn more", "Allow", "Block", "Blocked", "Permissions",
               "Select", "Choose", "Read aloud"],
}


def message_id(english):
    """Chromium's id of a message: grit's fingerprint of the English text."""
    return str(int(hashlib.md5(english.encode()).hexdigest()[:16], 16) & 0x7FFFFFFFFFFFFFFF)


def fetch(url, tries=8):
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "ds5-build"}), timeout=60) as answer:
                return answer.read()
        except urllib.error.HTTPError as error:
            if error.code != 429 or attempt == tries - 1:
                raise
            time.sleep(10 * (attempt + 1))          # GitHub limits anonymous downloads


def download(url, cache):
    path = os.path.join(cache, hashlib.md5(url.encode()).hexdigest())
    if not os.path.exists(path):
        with open(path + ".part", "wb") as file:
            file.write(fetch(url))
        os.replace(path + ".part", path)
    with open(path, encoding="utf-8") as file:
        return file.read()


def chromium_words(language, cache):
    text = "".join(download(CHROMIUM + path.format(language), cache) for path in XTB)
    messages = dict(re.findall(r'<translation id="(\d+)">([^<]*)</translation>', text))
    return {kind: [unescape(messages[message_id(e)]) for e in english if message_id(e) in messages]
            for kind, english in ENGLISH.items()}


def emoji_word(language, cache):
    text = download(CLDR.format(CLDR_NAME.get(language, language)), cache)
    return re.findall(r'cp="🎤" type="tts">([^<]+)<', text)


def tidy(word):
    return re.sub("[\u200b\u200c\u200d\u00ad]", "", word).strip(" .…!:").casefold()


def words(language, cache):
    found = chromium_words(language, cache)
    found["mic"] += emoji_word(language, cache)
    labels = json.loads(download(WIKIDATA_VOICE, cache))["entities"]["Q7390"]["labels"]
    name = WIKIDATA_NAME.get(language, language.split("-")[0])
    found["voice"] += [labels[name]["value"]] if name in labels else []
    return {kind: sorted({tidy(w) for w in values if "↑" not in w}) for kind, values in found.items()}


def main():
    cache = sys.argv[1] if len(sys.argv) > 1 else "/tmp/ds5-mic-words"
    os.makedirs(cache, exist_ok=True)
    download(WIKIDATA_VOICE, cache)         # shared by every language: not twice at once
    with ThreadPoolExecutor(2) as pool:
        table = dict(zip(LANGUAGES, pool.map(lambda language: words(language, cache), LANGUAGES)))
    table["en"] = {kind: sorted(w.casefold() for w in english) for kind, english in ENGLISH.items()}
    target = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dualsense", "mic_words.json")
    with open(target, "w", encoding="utf-8") as file:
        json.dump(table, file, ensure_ascii=False, indent=1, sort_keys=True)
        file.write("\n")


if __name__ == "__main__":
    main()
