# -*- coding: utf-8 -*-
"""Анализ текста сочинения по литературе (вариант 7)."""

import re
from collections import Counter

WORD_RE = re.compile(r"[A-Za-zÄÖÜäöüßА-Яа-яЁё]+", re.UNICODE)

# Сокращения: точка внутри них НЕ заканчивает предложение
ABBREVIATIONS = ["z. B.", "d. h.", "u. a.", "bzw.", "usw.", "vgl.",
                 "Dr.", "Prof.", "Nr.", "ca.", "evtl.", "etc."]

# Маркеры стилистических приёмов (эвристики, немецкий + универсальные)
DEVICE_PATTERNS = [
    (r"\bwie\b[^.!?]{0,60}",              "Vergleich — сравнение с «wie»"),
    (r"\bals\s+ob\b[^.!?]{0,60}",         "Vergleich — сравнение с «als ob»"),
    (r"\bso\s+\w+\s+wie\b",               "Vergleich — конструкция «so … wie»"),
    (r"!+",                               "Ausruf / Emphase — восклицание"),
    (r"\?+",                              "Rhetorische Frage — вопрос"),
    (r"\b(?:sehr|äußerst|unglaublich|wunderbar|schrecklich|unendlich|ewig)\b",
                                          "Hyperbel / Verstärkung — гипербола"),
    (r"\b(?:Herz|Seele|Himmel|Sturm|Nacht|Licht|Schatten|Tod|Liebe)\b",
                                          "Symbolik / Bildsprache — образная лексика"),
    (r"\b(\w+)\b(?:\s+\1\b){1,}",         "Wiederholung — лексический повтор"),
    (r"([A-Za-zÄÖÜäöüß])\1{2,}",          "Lautmalerei — растяжка звука"),
]

STOPWORDS = set("""
der die das den dem des ein eine einen einem einer eines und oder aber doch sondern
denn weil dass wenn als wie so ich du er sie es wir ihr mich dich uns euch mir dir sich
mein meine dein deine sein seine ihr ihre unser euer ist sind war waren bin bist seid
habe hat hatte haben hatten wird werden wurde wurden kann könnte muss soll sollte will
wollte mag nicht kein keine nur schon auch noch sehr mehr viel viele man im in am an auf
aus bei bis durch für gegen hinter neben über unter von vor zu zum zur mit nach seit ohne
um hier da dort dann wann warum was wer wen wem wessen welche welcher welches ob bzw usw
etc ja nein
""".split())
STOPWORDS |= set("""
и в во не что он на я с со как а то все она так его но да ты к у же вы за бы по только
ее мне было вот от меня еще нет о из ему теперь когда даже ну ли если уже или ни быть
был него до вас опять уж вам там потом себя ничего ей может они тут где есть надо ней
для мы тебя их чем была сам без будто чего раз тоже себе под будет тогда кто этот того
потому этого какой совсем здесь этом один почти мой тем чтобы нее сейчас были куда
зачем всех никогда можно при наконец два об другой хоть после над больше тот через эти
нас про всего них какая много эту моя этой перед иногда лучше чуть том нельзя такой им
более всегда конечно всю между
""".split())
STOPWORDS |= set("""
the a an and or but if then than that this these those is are was were be been being am
do does did have has had will would can could should may might must not no nor of in on
at to for with from by as it its he she they we you i me my your his her their our
""".split())


def tokenize_words(text: str) -> list:
    """Слово = последовательность букв (учтены умлауты, ß, кириллица)."""
    return WORD_RE.findall(text)


def _protect_abbrev(text: str) -> str:
    for ab in ABBREVIATIONS:
        text = text.replace(ab, ab.replace(".", "\x00"))
    return text


def split_sentences(text: str) -> list:
    """Сегментация на предложения с сохранением конечной пунктуации."""
    protected = _protect_abbrev(text)
    chunks = re.findall(r"[^.!?…]+[.!?…]*", protected)
    out = []
    for c in chunks:
        s = c.replace("\x00", ".").strip()
        if s and WORD_RE.search(s):
            out.append(s)
    return out


def count_words(text: str) -> dict:
    words = tokenize_words(text)
    return {"word_count": len(words),
            "unique_words": len(set(w.lower() for w in words))}


def count_sentences(text: str) -> dict:
    return {"sentence_count": len(split_sentences(text))}


def find_devices(text: str) -> dict:
    found = []
    for pattern, name in DEVICE_PATTERNS:
        matches = [m.group(0).strip()
                   for m in re.finditer(pattern, text, flags=re.IGNORECASE | re.UNICODE)]
        if matches:
            found.append({"device": name, "count": len(matches), "examples": matches[:3]})
    return {"devices": found, "total_types": len(found)}


def summarize(text: str, max_sentences: int = 3) -> dict:
    sents = split_sentences(text)
    if not sents:
        return {"summary": "", "used_sentences": 0}
    chosen = sents if len(sents) <= max_sentences else sents[:max_sentences - 1] + [sents[-1]]
    return {"summary": " ".join(chosen), "used_sentences": len(chosen)}


def keywords(text: str, top_n: int = 8) -> dict:
    words = [w.lower() for w in tokenize_words(text)]
    freq = Counter(w for w in words if len(w) >= 3 and w not in STOPWORDS)
    return {"keywords": [{"word": w, "count": c} for w, c in freq.most_common(top_n)],
            "total_keywords": len(freq)}


def full_analyze(text: str) -> dict:
    words = tokenize_words(text)
    sents = split_sentences(text)
    wc = len(words)
    uniq = len(set(w.lower() for w in words))
    avg = round(sum(len(tokenize_words(s)) for s in sents) / len(sents), 1) if sents else 0.0
    ttr = round(uniq / wc * 100, 1) if wc else 0.0
    dev = find_devices(text)
    freq = Counter(w.lower() for w in words)
    return {
        "word_count": wc,
        "unique_words": uniq,
        "sentence_count": len(sents),
        "avg_sentence_length": avg,
        "lexical_diversity": ttr,
        "char_count": len(text),
        "device_types": dev["total_types"],
        "devices": dev["devices"],
        "top_words": [{"word": w, "count": c} for w, c in freq.most_common(8)],
        "keywords": keywords(text)["keywords"],
    }


OPERATION_IMPL = {
    "analyze": full_analyze,
    "count_words": count_words,
    "count_sentences": count_sentences,
    "find_devices": find_devices,
    "summarize": summarize,
    "keywords": keywords,
}


def run_operation(text: str, operation: str) -> dict:
    """Единая точка вызова выбранной пользователем операции."""
    if operation not in OPERATION_IMPL:
        raise KeyError(operation)
    return OPERATION_IMPL[operation](text)