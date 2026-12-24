# -*- coding: utf-8 -*-
"""
Лабораторная работа: автоматизированная система распознавания и анализа речи.
Вариант 7 — немецкий язык, сочинения по литературе.

С микрофона поступает ТЕКСТ сочинения, операция ВЫБИРАЕТСЯ в интерфейсе.

Запуск (Windows):
    python -m venv venv
    venv\\Scripts\\activate
    pip install flask
    python app.py
Открыть в Chrome/Edge: http://127.0.0.1:5000
"""

from flask import Flask, render_template, request, jsonify
from config import (SECRET_KEY, LANGUAGES, DEFAULT_LANG, DOMAIN, OPERATIONS,
                    DEFAULT_OPERATION, AUTO_ANALYZE, SILENCE_MS, MAX_TEXT_CHARS)
from analyzer import run_operation

app = Flask(__name__)
app.secret_key = SECRET_KEY
app.config["MAX_CONTENT_LENGTH"] = 256 * 1024
try:
    app.json.ensure_ascii = False
except AttributeError:
    app.config["JSON_AS_ASCII"] = False


def build_message(operation: str, d: dict) -> str:
    """Текст уведомления пользователя о происходящем."""
    if operation == "analyze":
        return (f"Анализ завершён: {d['word_count']} слов, {d['sentence_count']} предложений, "
                f"{d['unique_words']} уникальных словоформ, типов приёмов: {d['device_types']}.")
    if operation == "count_words":
        return f"Слов: {d['word_count']} (уникальных: {d['unique_words']})."
    if operation == "count_sentences":
        return f"Предложений: {d['sentence_count']}."
    if operation == "find_devices":
        return (f"Найдено типов стилистических приёмов: {d['total_types']}."
                if d["total_types"] else "Стилистические приёмы не обнаружены.")
    if operation == "summarize":
        return f"Резюме построено из {d['used_sentences']} предложений."
    if operation == "keywords":
        return f"Ключевых слов: {d['total_keywords']}. Показаны топ-{len(d['keywords'])}."
    return "Готово."


@app.route("/")
def index():
    ops = [{"key": k, "title": v["title"], "hint": v["hint"]} for k, v in OPERATIONS.items()]
    return render_template("index.html",
                           languages=LANGUAGES, default_lang=DEFAULT_LANG, domain=DOMAIN,
                           operations=ops, default_operation=DEFAULT_OPERATION,
                           auto_analyze=AUTO_ANALYZE, silence_ms=SILENCE_MS,
                           max_chars=MAX_TEXT_CHARS)


@app.route("/api/analyze", methods=["POST"])
def analyze():
    """Выполнить ВЫБРАННУЮ операцию над распознанным с микрофона текстом."""
    payload = request.get_json(silent=True) or {}
    text = (payload.get("text") or "").strip()
    operation = payload.get("operation") or DEFAULT_OPERATION
    lang = payload.get("lang") or DEFAULT_LANG
    if lang not in LANGUAGES:
        lang = DEFAULT_LANG

    result = {"ok": False, "operation": operation, "lang": lang,
              "message": "", "data": None, "notify_type": "warn"}

    if operation not in OPERATIONS:
        result["message"] = f"Неизвестная операция: {operation}"
        result["notify_type"] = "error"
        return jsonify(result), 400

    if not text:
        result["message"] = "Текст пуст. Продиктуйте сочинение в микрофон."
        return jsonify(result)

    if len(text) > MAX_TEXT_CHARS:
        result["message"] = f"Текст слишком длинный (лимит {MAX_TEXT_CHARS} символов)."
        result["notify_type"] = "error"
        return jsonify(result), 413

    data = run_operation(text, operation)
    return jsonify({
        "ok": True,
        "operation": operation,
        "title": OPERATIONS[operation]["title"],
        "lang": lang,
        "message": build_message(operation, data),
        "data": data,
        "notify_type": "ok",
    })


@app.errorhandler(413)
def too_large(_):
    return jsonify({"ok": False, "message": "Запрос слишком большой",
                    "notify_type": "error"}), 413


if __name__ == "__main__":
    print("Лабораторная: анализ речи. Вариант 7 (Deutsch / Literatur)")
    print("Открой http://127.0.0.1:5000 в Chrome или Edge")
    app.run(host="127.0.0.1", port=5000, debug=True)