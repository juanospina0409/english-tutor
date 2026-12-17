"""Reference pronunciation (espeak-ng, US English) and a respelling a Spanish reader can
say out loud: "comfortable" -> "KAMF-te-bel" (stressed syllable in capitals)."""

import functools
import re

STRESS = "ˈ"
_MARKS = str.maketrans("", "", "ˈˌ")
_STRIP = str.maketrans("", "", "ˈˌː")
_WORD = re.compile(r"[a-z0-9']+")

VOWELS = {
    "ʌ": "a", "ɐ": "a", "ə": "e", "ɚ": "er", "ɜ": "er", "æ": "a", "ɑ": "a", "ɒ": "o",
    "ɔ": "o", "ɛ": "e", "e": "e", "ɪ": "i", "i": "i", "ᵻ": "i", "ʊ": "u", "u": "u",
    "o": "o", "a": "a", "aɪ": "ai", "aʊ": "au", "eɪ": "ei", "oʊ": "ou", "ɔɪ": "oi",
    "əl": "el", "ɑː": "aa", "ɔː": "oo", "iː": "ii", "uː": "uu", "ɜː": "er",
    "iə": "ia", "ɪə": "ia", "ɛə": "ea", "ʊə": "ua",
}  # fmt: skip
# Centring diphthongs espeak writes as one symbol and the recognizer as two (idea).
_SPLIT = {"iə": ["i", "ə"], "ɪə": ["ɪ", "ə"], "ɛə": ["ɛ", "ə"], "ʊə": ["ʊ", "ə"]}
CONSONANTS = {
    "θ": "th", "ð": "dh", "ʃ": "sh", "ʒ": "sh", "tʃ": "ch", "h": "j", "ŋ": "ng",
    "ɹ": "r", "ɾ": "r", "ɡ": "g", "j": "y", "ʔ": "",
}  # fmt: skip


def words_of(text: str) -> list[str]:
    """Words as the learner said them: lowercase, punctuation removed."""
    return _WORD.findall(text.lower().replace("’", "'"))


def normalize(phone: str) -> list[str]:
    """Comparable phonemes: no stress or length marks, r-coloured vowels and centring
    diphthongs split (ɪɹ -> ɪ ɹ, iə -> i ə)."""
    plain = phone.translate(_STRIP).replace("ᵻ", "ɪ")
    if plain in _SPLIT:
        return list(_SPLIT[plain])
    if len(plain) > 1 and plain.endswith("ɹ"):
        return [plain[:-1], "ɹ"]
    return [plain] if plain else []


def normalize_all(phones: list[str] | tuple[str, ...]) -> list[str]:
    return [p for phone in phones for p in normalize(phone)]


@functools.cache
def _backend():  # type: ignore[no-untyped-def]
    import espeakng_loader
    from phonemizer.backend import EspeakBackend
    from phonemizer.backend.espeak.wrapper import EspeakWrapper

    EspeakWrapper.set_library(espeakng_loader.get_library_path())
    EspeakWrapper.set_data_path(espeakng_loader.get_data_path())
    return EspeakBackend("en-us", with_stress=True)


@functools.lru_cache(maxsize=4096)
def phones_of(word: str) -> tuple[str, ...]:
    """Reference phonemes of one word, stress marks kept ("ˈʌ")."""
    from phonemizer.separator import Separator

    out = _backend().phonemize([word], separator=Separator(phone=" ", word="|"), strip=True)
    return tuple(out[0].replace("|", " ").split())


def ipa(phones: tuple[str, ...]) -> str:
    return "".join(phones)


def _sound(phone: str, nxt: str | None) -> tuple[str, bool]:
    """Spanish letters for one phoneme, and whether it is a vowel."""
    plain = phone.translate(_MARKS)
    rhotic = ""
    if len(plain) > 1 and plain.endswith("ɹ"):
        plain, rhotic = plain[:-1], "r"
    for key in (plain, plain.translate(_STRIP)):
        if key in VOWELS:
            return VOWELS[key] + rhotic, True
    if plain == "dʒ":
        return ("y" if nxt is not None and _sound(nxt, None)[1] else "ch"), False
    return CONSONANTS.get(plain, plain), False


def respell(phones: tuple[str, ...]) -> str:
    """Each vowel takes the consonant just before it; the other consonants close the
    previous syllable. Good enough to read aloud, not a dictionary syllabification."""
    syllables: list[list[str]] = []
    stressed: list[bool] = []
    cluster: list[str] = []
    for i, phone in enumerate(phones):
        letters, vowel = _sound(phone, phones[i + 1] if i + 1 < len(phones) else None)
        if not vowel:
            cluster.append(letters)
            continue
        if syllables and cluster:
            syllables[-1].extend(cluster[:-1])
            cluster = cluster[-1:]
        syllables.append([*cluster, letters])
        stressed.append(STRESS in phone)
        cluster = []
    if not syllables:
        return "".join(cluster)
    syllables[-1].extend(cluster)
    return "-".join(
        "".join(s).upper() if st else "".join(s) for s, st in zip(syllables, stressed, strict=True)
    )
