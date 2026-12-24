# -*- coding: utf-8 -*-
"""
Переводчик с поддержкой всех описанных в задании подходов МП:

1. Прямой (direct)          — пословный / пословно-оборотный
2. С трансфером (transfer)  — анализ → трансфер структур → синтез
3. С языком-посредником (interlingua)
4. Основанный на знаниях (knowledge) — с экстралингвистическими знаниями ПрО
"""

import re
from collections import Counter, defaultdict
from typing import List, Tuple, Dict, Optional, Any

import nltk
from nltk import pos_tag, word_tokenize, sent_tokenize
from nltk.tree import Tree
from nltk import CFG, ChartParser

from dictionary import DictionaryDB

# ---------------------------------------------------------------------------
# Расшифровка тегов Penn Treebank
# ---------------------------------------------------------------------------
POS_DECODE = {
    "CC": "сочинительный союз",
    "CD": "числительное",
    "DT": "артикль / определитель",
    "EX": "there (экзистенциальное)",
    "FW": "иностранное слово",
    "IN": "предлог / подчинительный союз",
    "JJ": "прилагательное",
    "JJR": "прилагательное (сравнительная степень)",
    "JJS": "прилагательное (превосходная степень)",
    "LS": "маркер списка",
    "MD": "модальный глагол",
    "NN": "существительное (ед. число)",
    "NNS": "существительное (мн. число)",
    "NNP": "имя собственное (ед.)",
    "NNPS": "имя собственное (мн.)",
    "PDT": "предетерминатор",
    "POS": "притяжательное окончание",
    "PRP": "личное местоимение",
    "PRP$": "притяжательное местоимение",
    "RB": "наречие",
    "RBR": "наречие (сравнительная)",
    "RBS": "наречие (превосходная)",
    "RP": "частица",
    "SYM": "символ",
    "TO": "to (инфинитив)",
    "UH": "междометие",
    "VB": "глагол (базовая форма)",
    "VBD": "глагол (прошедшее время)",
    "VBG": "глагол (герундий / причастие наст.)",
    "VBN": "глагол (причастие прош.)",
    "VBP": "глагол (наст. вр., не 3л. ед.)",
    "VBZ": "глагол (наст. вр., 3л. ед.)",
    "WDT": "вопросительный определитель",
    "WP": "вопросительное местоимение",
    "WP$": "вопросительное притяжательное",
    "WRB": "вопросительное наречие",
    ".": "знак препинания",
    ",": "запятая",
    ":": "двоеточие / точка с запятой",
    "''": "кавычки",
    "``": "кавычки",
    "(": "скобка",
    ")": "скобка",
}

# ---------------------------------------------------------------------------
# Базовая CFG для синтаксического анализа (используется в transfer и tree)
# ---------------------------------------------------------------------------
BASE_GRAMMAR_STR = """
S -> NP VP | NP VP PP | S CC S | NP VP CC VP
NP -> DT NN | DT JJ NN | DT NN NN | JJ NN | JJ NNS | NN | NNS | DT NNS | PRP | DT JJ NNS
NP -> NP PP | NP CC NP | DT NN PP | JJ NN PP | JJ NNS PP | DT JJ NN PP
VP -> VBZ NP | VBD NP | VBZ NP PP | VBD NP PP | VB NP | VBP NP | MD VP | VBZ ADJP | VBD ADJP
VP -> VBZ | VBD | VBP | VB | TO VP | VP CC VP | VP RB | VBZ PP | VBD PP | VBP PP
PP -> IN NP | TO NP
ADJP -> JJ | RB JJ | JJ CC JJ
DT -> "the" | "a" | "an" | "The" | "A" | "An" | "this" | "that" | "these" | "those" | "This" | "That"
NN -> "patient" | "doctor" | "fever" | "treatment" | "disease" | "symptom" | "pain" | "infection"
NN -> "art" | "artist" | "painting" | "sculpture" | "color" | "style" | "work" | "composition"
NN -> "hospital" | "clinic" | "medicine" | "diagnosis" | "therapy" | "result" | "study"
NN -> "heart" | "blood" | "brain" | "cell" | "system" | "body" | "condition"
NN -> "masterpiece" | "gallery" | "museum" | "portrait" | "landscape" | "technique"
NN -> "emotion" | "contrast" | "light" | "shadow" | "form" | "feeling" | "mood"
NNS -> "patients" | "doctors" | "symptoms" | "effects" | "results" | "studies" | "methods"
NNS -> "artists" | "paintings" | "sculptures" | "colors" | "works" | "figures" | "forms"
JJ -> "severe" | "mild" | "clinical" | "medical" | "chronic" | "acute" | "high" | "low"
JJ -> "beautiful" | "elegant" | "expressive" | "modern" | "classical" | "abstract" | "vivid"
JJ -> "significant" | "important" | "common" | "rare" | "new" | "old" | "positive" | "negative"
JJ -> "deep" | "bold" | "dramatic" | "abnormal" | "vivid"
VBZ -> "has" | "is" | "shows" | "includes" | "causes" | "represents" | "expresses" | "conveys" | "needs"
VBD -> "examined" | "diagnosed" | "treated" | "found" | "showed" | "painted" | "created" | "exhibited"
VBP -> "have" | "are" | "show" | "include" | "need"
VB -> "be" | "have" | "treat" | "examine" | "diagnose" | "create" | "paint" | "need" | "cause"
MD -> "can" | "may" | "must" | "will" | "should"
IN -> "with" | "of" | "in" | "on" | "for" | "by" | "from" | "about" | "during" | "after" | "before" | "through"
RB -> "very" | "also" | "only" | "carefully" | "significantly" | "highly"
PRP -> "it" | "he" | "she" | "they" | "we" | "you"
CC -> "and" | "or" | "but" | "And" | "Or" | "But"
TO -> "to" | "To"
"""

# ---------------------------------------------------------------------------
# Знания предметной области (для knowledge-based MT)
# ---------------------------------------------------------------------------
DOMAIN_KNOWLEDGE = {
    # Медицина: концепт → связанные понятия и предпочтительные переводы
    "medicine": {
        "concepts": {
            "patient": {"ru": "пациент", "related": ["doctor", "hospital", "treatment", "symptom"], "type": "person"},
            "doctor": {"ru": "врач", "related": ["patient", "diagnosis", "treatment"], "type": "person"},
            "fever": {"ru": "лихорадка", "related": ["symptom", "infection", "disease"], "type": "symptom"},
            "infection": {"ru": "инфекция", "related": ["bacteria", "virus", "treatment"], "type": "disease"},
            "inflammation": {"ru": "воспаление", "related": ["chronic", "acute", "pain"], "type": "process"},
            "therapy": {"ru": "терапия", "related": ["treatment", "patient", "result"], "type": "process"},
            "diagnosis": {"ru": "диагноз", "related": ["doctor", "symptom", "disease"], "type": "process"},
            "cell": {"ru": "клетка", "related": ["tissue", "organ", "growth"], "type": "entity"},
            "chronic": {"ru": "хронический", "related": ["disease", "inflammation", "condition"], "type": "attribute"},
            "treatment": {"ru": "лечение", "related": ["therapy", "doctor", "patient"], "type": "process"},
            "symptom": {"ru": "симптом", "related": ["patient", "disease", "fever"], "type": "entity"},
            "disease": {"ru": "болезнь", "related": ["infection", "treatment", "chronic"], "type": "entity"},
        },
        "relations": [
            ("patient", "HAS", "symptom"),
            ("doctor", "PERFORMS", "diagnosis"),
            ("therapy", "TREATS", "disease"),
            ("infection", "CAUSES", "inflammation"),
            ("chronic", "MODIFIES", "disease"),
        ],
    },
    # Искусство
    "art": {
        "concepts": {
            "painting": {"ru": "картина", "related": ["artist", "color", "composition", "style"], "type": "artwork"},
            "sculpture": {"ru": "скульптура", "related": ["artist", "form", "material"], "type": "artwork"},
            "artist": {"ru": "художник", "related": ["painting", "sculpture", "style"], "type": "person"},
            "masterpiece": {"ru": "шедевр", "related": ["artist", "painting", "gallery"], "type": "artwork"},
            "composition": {"ru": "композиция", "related": ["painting", "balance", "harmony"], "type": "attribute"},
            "color": {"ru": "цвет", "related": ["painting", "vivid", "palette"], "type": "attribute"},
            "style": {"ru": "стиль", "related": ["modern", "classical", "artist"], "type": "attribute"},
            "emotion": {"ru": "эмоция", "related": ["expresses", "feeling", "mood"], "type": "abstract"},
            "gallery": {"ru": "галерея", "related": ["museum", "painting", "exhibition"], "type": "place"},
            "museum": {"ru": "музей", "related": ["gallery", "collection", "art"], "type": "place"},
        },
        "relations": [
            ("artist", "CREATES", "painting"),
            ("artist", "CREATES", "sculpture"),
            ("painting", "EXPRESSES", "emotion"),
            ("sculpture", "HAS", "form"),
            ("composition", "USES", "color"),
        ],
    },
}


def ensure_nltk_data():
    """Подтянуть необходимые данные NLTK при первом запуске."""
    for resource in (
        "tokenizers/punkt",
        "tokenizers/punkt_tab",
        "taggers/averaged_perceptron_tagger_eng",
        "taggers/averaged_perceptron_tagger",
    ):
        try:
            nltk.data.find(resource)
        except LookupError:
            name = resource.split("/")[-1]
            nltk.download(name, quiet=True)


# ---------------------------------------------------------------------------
# Основной класс переводчика
# ---------------------------------------------------------------------------
class MachineTranslator:
    """
    Словарный переводчик с поддержкой четырёх парадигм МП.
    """

    MODES = {
        "direct": "Прямой (пословный)",
        "transfer": "С трансфером",
        "interlingua": "С языком-посредником",
        "knowledge": "Основанный на знаниях",
    }

    def __init__(self, db: DictionaryDB):
        self.db = db
        ensure_nltk_data()

    # ------------------------------------------------------------------
    # Общие вспомогательные методы
    # ------------------------------------------------------------------
    def _lookup(self, word: str) -> Tuple[Optional[str], Optional[str]]:
        """Возвращает (ru, pos_tag) или (None, None)."""
        return self.db.get_translation(word)

    def _translate_token(self, token: str, pos: str = None) -> Tuple[str, bool]:
        """Прямой перевод одного токена. Возвращает (результат, найден_ли)."""
        pure = re.sub(r"[^\w'-]", "", token)
        punct = token[len(pure):] if pure else token
        if not pure:
            return token, False

        ru, tag = self._lookup(pure)
        if ru is not None:
            self.db.increment_freq(pure)
            if ru == "":          # артикли the/a/an — пропускаем
                return "", True
            return ru + punct, True
        return token, False

    def _collect_stats(self, tokens, tagged):
        """Собирает частотный список и статистику."""
        word_info = []
        for token, pos in tagged:
            if re.match(r"[\w'-]+", token):
                ru, ok = self._translate_token(token, pos)
                word_info.append((token.lower(), ru if ok else "—", pos, 1))

        freq = Counter(t.lower() for t in tokens if re.match(r"[\w'-]+", t))
        unique_info = {}
        for orig, ru, pos, _ in word_info:
            if orig not in unique_info:
                unique_info[orig] = (ru, pos, freq[orig])
            else:
                unique_info[orig] = (unique_info[orig][0], unique_info[orig][1], freq[orig])

        sorted_list = sorted(
            [(w, info[0], info[1], info[2]) for w, info in unique_info.items()],
            key=lambda x: (-x[3], x[0])
        )
        total_words = sum(1 for t in tokens if re.match(r"[\w'-]+", t))
        return sorted_list, total_words

    def _clean_output(self, tokens: List[str]) -> str:
        text = " ".join(t for t in tokens if t)
        text = re.sub(r"\s+([.,;:!?])", r"\1", text)
        text = re.sub(r"\s+", " ", text).strip()
        return text

    # ------------------------------------------------------------------
    # 1. ПРЯМОЙ ПЕРЕВОД (direct)
    # ------------------------------------------------------------------
    def translate_direct(self, text: str):
        """Пословный / пословно-оборотный перевод."""
        if not text.strip():
            return "", 0, 0, [], []

        tokens = word_tokenize(text)
        tagged = pos_tag(tokens)

        translated_tokens = []
        translated_count = 0

        for token, pos in tagged:
            ru, ok = self._translate_token(token, pos)
            if ok:
                translated_count += 1
            translated_tokens.append(ru if ok else token)

        sorted_list, total_words = self._collect_stats(tokens, tagged)
        translation = self._clean_output(translated_tokens)
        sentences = sent_tokenize(text)
        self.db.commit()
        return translation, total_words, translated_count, sorted_list, sentences

    # ------------------------------------------------------------------
    # 2. ПЕРЕВОД С ТРАНСФЕРОМ (transfer)
    # ------------------------------------------------------------------
    def translate_transfer(self, text: str):
        """
        Анализ → трансфер структур → синтез.
        1. Синтаксический анализ исходного предложения (CFG).
        2. Применение правил трансфера (порядок слов, предложные конструкции).
        3. Генерация целевого текста с учётом русской структуры.
        """
        if not text.strip():
            return "", 0, 0, [], []

        sentences = sent_tokenize(text)
        all_translated = []
        all_tokens = []
        all_tagged = []
        translated_count = 0
        total_words = 0

        for sent in sentences:
            tokens = word_tokenize(sent)
            tagged = pos_tag(tokens)
            all_tokens.extend(tokens)
            all_tagged.extend(tagged)

            # Применение правил трансфера
            transferred = self._apply_transfer_rules(tagged)
            all_translated.extend(transferred)

            for token, pos in tagged:
                if re.match(r"[\w'-]+", token):
                    total_words += 1
                    ru, ok = self._translate_token(token, pos)
                    if ok:
                        translated_count += 1

        sorted_list, _ = self._collect_stats(all_tokens, all_tagged)
        translation = self._clean_output(all_translated)
        self.db.commit()
        return translation, total_words, translated_count, sorted_list, sentences

    def _apply_transfer_rules(self, tagged: List[Tuple[str, str]]) -> List[str]:
        """
        Правила трансфера EN → RU:
        - Артикли опускаются
        - of + NP → просто перевод NP (упрощённый родительный)
        - be / is / are + Adj → «является» + Adj
        - Порядок SVO сохраняется
        """
        result = []
        i = 0
        n = len(tagged)

        while i < n:
            token, pos = tagged[i]
            pure = re.sub(r"[^\w'-]", "", token).lower()

            # 1. Артикли → пропускаем
            if pos == "DT" and pure in ("the", "a", "an"):
                i += 1
                continue

            # 2. of + NP  →  пропускаем "of"
            if pos == "IN" and pure == "of" and i + 1 < n:
                i += 1
                continue

            # 3. be / is / are + Adj → «является» + Adj
            if pos in ("VBZ", "VBP", "VBD") and pure in ("is", "are", "was", "were", "be"):
                if i + 1 < n and tagged[i + 1][1].startswith("JJ"):
                    ru_be, _ = self._lookup("is")
                    result.append(ru_be or "является")
                    i += 1
                    continue
                else:
                    ru, ok = self._translate_token(token, pos)
                    result.append(ru if ok else token)
                    i += 1
                    continue

            # 4. Обычный перевод
            ru, ok = self._translate_token(token, pos)
            result.append(ru if ok else token)
            i += 1

        return result

    # ------------------------------------------------------------------
    # 3. ПЕРЕВОД ЧЕРЕЗ ЯЗЫК-ПОСРЕДНИК (interlingua)
    # ------------------------------------------------------------------
    def translate_interlingua(self, text: str):
        """
        Анализ → интерлингва (язык-посредник) → синтез.
        Интерлингва представлена как список пропозиций:
        {pred: действие/отношение, args: [аргументы], mods: [модификаторы]}
        """
        if not text.strip():
            return "", 0, 0, [], []

        sentences = sent_tokenize(text)
        all_translated = []
        all_tokens = []
        all_tagged = []
        translated_count = 0
        total_words = 0

        for sent in sentences:
            tokens = word_tokenize(sent)
            tagged = pos_tag(tokens)
            all_tokens.extend(tokens)
            all_tagged.extend(tagged)

            # Анализ → интерлингва
            interlingua = self._to_interlingua(tagged)
            # Синтез из интерлингвы
            generated = self._from_interlingua(interlingua)
            all_translated.extend(generated)

            for token, pos in tagged:
                if re.match(r"[\w'-]+", token):
                    total_words += 1
                    _, ok = self._translate_token(token, pos)
                    if ok:
                        translated_count += 1

        sorted_list, _ = self._collect_stats(all_tokens, all_tagged)
        translation = self._clean_output(all_translated)
        self.db.commit()
        return translation, total_words, translated_count, sorted_list, sentences

    def _to_interlingua(self, tagged: List[Tuple[str, str]]) -> List[Dict[str, Any]]:
        """
        Упрощённый семантический анализ → список пропозиций.
        Ищем базовую структуру: Agent – Predicate – Patient + Modifiers.
        """
        props = []
        current = {"pred": None, "args": [], "mods": []}

        for token, pos in tagged:
            pure = re.sub(r"[^\w'-]", "", token).lower()
            if not pure or pos in ("DT", "."):
                continue

            if pos.startswith("VB") or pos == "MD":
                if current["pred"] is not None:
                    props.append(current)
                    current = {"pred": None, "args": [], "mods": []}
                current["pred"] = pure
            elif pos.startswith("NN") or pos == "PRP":
                current["args"].append(pure)
            elif pos.startswith("JJ") or pos.startswith("RB"):
                current["mods"].append(pure)
            elif pos == "IN":
                current["mods"].append(f"prep:{pure}")

        if current["pred"] or current["args"]:
            props.append(current)
        return props

    def _from_interlingua(self, interlingua: List[Dict[str, Any]]) -> List[str]:
        """Синтез русского текста из интерлингвы."""
        result = []
        for prop in interlingua:
            # Модификаторы перед аргументами
            for mod in prop.get("mods", []):
                if mod.startswith("prep:"):
                    continue
                ru, ok = self._lookup(mod)
                if ok and ru:
                    result.append(ru)

            # Аргументы (агенс / пациенс)
            for arg in prop.get("args", []):
                ru, ok = self._lookup(arg)
                if ok and ru:
                    result.append(ru)
                else:
                    result.append(arg)

            # Предикат
            pred = prop.get("pred")
            if pred:
                ru, ok = self._lookup(pred)
                if ok and ru:
                    result.append(ru)
                else:
                    result.append(pred)

        return result

    # ------------------------------------------------------------------
    # 4. ПЕРЕВОД, ОСНОВАННЫЙ НА ЗНАНИЯХ (knowledge-based)
    # ------------------------------------------------------------------
    def translate_knowledge(self, text: str):
        """
        Использует экстралингвистические знания предметной области
        (концептуальная сеть медицины и искусства) для выбора
        предпочтительных переводов и разрешения неоднозначностей.
        """
        if not text.strip():
            return "", 0, 0, [], []

        tokens = word_tokenize(text)
        tagged = pos_tag(tokens)

        # Определяем доминирующую предметную область
        domain = self._detect_domain(tagged)

        translated_tokens = []
        translated_count = 0

        for token, pos in tagged:
            pure = re.sub(r"[^\w'-]", "", token)
            punct = token[len(pure):] if pure else ""
            if not pure:
                translated_tokens.append(token)
                continue

            # Сначала пробуем знания ПрО
            ru = self._knowledge_lookup(pure.lower(), domain)
            if ru is not None:
                self.db.increment_freq(pure)
                if ru == "":
                    translated_tokens.append("")
                else:
                    translated_tokens.append(ru + punct)
                translated_count += 1
                continue

            # Fallback на обычный словарь
            ru, ok = self._translate_token(token, pos)
            if ok:
                translated_count += 1
                translated_tokens.append(ru)
            else:
                translated_tokens.append(token)

        sorted_list, total_words = self._collect_stats(tokens, tagged)
        translation = self._clean_output(translated_tokens)
        sentences = sent_tokenize(text)
        self.db.commit()
        return translation, total_words, translated_count, sorted_list, sentences

    def _detect_domain(self, tagged: List[Tuple[str, str]]) -> str:
        """Определяет доминирующую предметную область по ключевым словам."""
        scores = {"medicine": 0, "art": 0}
        for token, _ in tagged:
            pure = re.sub(r"[^\w'-]", "", token).lower()
            for domain, data in DOMAIN_KNOWLEDGE.items():
                if pure in data["concepts"]:
                    scores[domain] += 2
                for concept in data["concepts"].values():
                    if pure in concept.get("related", []):
                        scores[domain] += 1
        if scores["medicine"] == 0 and scores["art"] == 0:
            return "medicine"  # по умолчанию (вариант 7)
        return max(scores, key=scores.get)

    def _knowledge_lookup(self, word: str, domain: str) -> Optional[str]:
        """Ищет перевод с использованием знаний ПрО."""
        data = DOMAIN_KNOWLEDGE.get(domain, {})
        concepts = data.get("concepts", {})
        if word in concepts:
            return concepts[word]["ru"]
        return None

    # ------------------------------------------------------------------
    # Единая точка входа
    # ------------------------------------------------------------------
    def translate_text(self, text: str, mode: str = "direct"):
        """
        Выполняет перевод выбранным методом.
        mode ∈ {"direct", "transfer", "interlingua", "knowledge"}
        """
        mode = mode if mode in self.MODES else "direct"
        if mode == "direct":
            return self.translate_direct(text)
        elif mode == "transfer":
            return self.translate_transfer(text)
        elif mode == "interlingua":
            return self.translate_interlingua(text)
        elif mode == "knowledge":
            return self.translate_knowledge(text)
        return self.translate_direct(text)

    # ------------------------------------------------------------------
    # Синтаксическое дерево (общее для всех режимов)
    # ------------------------------------------------------------------
    def build_parse_tree(self, sentence: str):
        tokens = word_tokenize(sentence)
        clean = [t for t in tokens if re.match(r"[\w'-]+", t)]
        if not clean:
            return None, "Пустое предложение"

        grammar_str = BASE_GRAMMAR_STR
        tagged = pos_tag(clean)
        # Добавляем в грамматику ВСЕ встретившиеся слова по их POS-тегам,
        # включая союзы (CC), частицу to (TO) и прочие служебные слова.
        extra_rules = defaultdict(set)
        tag_to_nt = {
            "CC": "CC", "TO": "TO", "IN": "IN", "DT": "DT", "MD": "MD",
            "PRP": "PRP", "PRP$": "PRP", "RB": "RB", "RBR": "RB", "RBS": "RB",
            "JJ": "JJ", "JJR": "JJ", "JJS": "JJ",
            "NN": "NN", "NNS": "NNS", "NNP": "NN", "NNPS": "NNS",
            "VB": "VB", "VBD": "VBD", "VBG": "VB", "VBN": "VB",
            "VBP": "VBP", "VBZ": "VBZ",
            "CD": "NN", "WDT": "DT", "WP": "PRP", "WRB": "RB",
        }
        for w, tag in tagged:
            nt = tag_to_nt.get(tag)
            if nt is None:
                # неизвестный тег — кладём как существительное, чтобы не ломать разбор
                nt = "NN"
            extra_rules[nt].add(f'"{w}"')

        # Гарантируем наличие нетерминалов CC и TO в грамматике
        if "CC" not in grammar_str:
            grammar_str += '\nCC -> "and" | "or" | "but"'
        if "TO" not in grammar_str:
            grammar_str += '\nTO -> "to"'

        for nonterm, terminals in extra_rules.items():
            if terminals:
                grammar_str += f'\n{nonterm} -> {" | ".join(sorted(terminals))}'

        try:
            grammar = CFG.fromstring(grammar_str)
            parser = ChartParser(grammar)
            trees = list(parser.parse(clean))
            if trees:
                return trees[0].pformat(margin=80), None
            # Полный разбор не удался — тихое приближённое дерево без «ошибки»
            return self._fallback_tree(tagged), "Полный разбор не удался — показано приближённое дерево по частям речи"
        except Exception as e:
            # Любая ошибка грамматики/парсера → fallback, без пугающего traceback-текста
            return self._fallback_tree(tagged), "Полный разбор не удался — показано приближённое дерево по частям речи"

    def _fallback_tree(self, tagged):
        children = [Tree(tag, [w]) for w, tag in tagged]
        return Tree("S", children).pformat(margin=80)