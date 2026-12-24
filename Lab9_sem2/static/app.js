/* Диктовка текста с микрофона (Web Speech API) + выполнение выбранной операции */
(function () {
  const $ = (id) => document.getElementById(id);
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;

  const langEl = $("lang"), opEl = $("operation"), autoEl = $("auto-run");
  const btnMic = $("btn-mic"), btnStop = $("btn-stop"), btnRun = $("btn-run"), btnClear = $("btn-clear");
  const statusEl = $("status"), interimEl = $("interim"), textEl = $("text");
  const msgEl = $("result-message"), cardsEl = $("cards"), extraEl = $("extra"), jsonEl = $("result-data");
  const toastEl = $("toast"), logEl = $("log"), charEl = $("char-count"), hintEl = $("op-hint");

  let rec = null, listening = false, running = false, busy = false, silenceTimer = null;

  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  function log(text, type) {
    const li = document.createElement("li");
    li.className = type || "info";
    li.textContent = new Date().toLocaleTimeString() + " — " + text;
    logEl.prepend(li);
    while (logEl.children.length > 40) logEl.removeChild(logEl.lastChild);
  }
  function toast(text, type) {
    toastEl.textContent = text;
    toastEl.className = "toast " + (type || "info");
    clearTimeout(toast._t);
    toast._t = setTimeout(() => toastEl.classList.add("hidden"), 4000);
  }
  const setStatus = (t) => { statusEl.textContent = t; };
  const updateCount = () => { charEl.textContent = textEl.value.length; };
  const opTitle = (k) => (window.APP.operations.find((o) => o.key === k) || {}).title || k;

  function updateHint() {
    const op = window.APP.operations.find((o) => o.key === opEl.value);
    hintEl.textContent = op ? op.hint : "";
  }

  function appendText(t) {
    t = t.trim();
    if (!t) return;
    const cur = textEl.value;
    const sep = cur && !/\s$/.test(cur) ? " " : "";
    textEl.value = (cur + sep + t).slice(0, window.APP.maxChars);
    updateCount();
  }

  function safeStart() { try { rec.start(); } catch (e) { /* уже запущен */ } }

  function build() {
    const r = new SR();
    r.lang = langEl.value;
    r.continuous = true;      // диктовка длинного текста
    r.interimResults = true;  // промежуточный результат для отклика
    r.maxAlternatives = 1;

    r.onstart = () => {
      running = true;
      btnMic.disabled = true; btnStop.disabled = false;
      btnMic.classList.add("listening");
      setStatus("Слушаю… читайте сочинение вслух.");
      log("Микрофон включён, язык " + r.lang, "ok");
    };

    r.onresult = (e) => {
      let interim = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const res = e.results[i], t = res[0].transcript;
        if (res.isFinal) { appendText(t); log("Распознано: «" + t.trim() + "»", "ok"); }
        else interim += t;
      }
      interimEl.textContent = interim || "—";
      if (autoEl.checked) scheduleAutoRun();
    };

    r.onerror = (e) => {
      const map = {
        "not-allowed": "Нет доступа к микрофону. Разрешите его в браузере.",
        "service-not-allowed": "Сервис распознавания запрещён браузером.",
        "no-speech": "Речь не обнаружена.",
        "audio-capture": "Микрофон не найден (проверьте аудиоустройство).",
        "network": "Ошибка сети: облачное распознавание требует интернета.",
        "aborted": "Распознавание прервано.",
      };
      const m = map[e.error] || ("Ошибка распознавания: " + e.error);
      setStatus(m); log(m, e.error === "no-speech" ? "warn" : "error");
      if (["not-allowed", "service-not-allowed", "audio-capture", "network"].includes(e.error)) {
        toast(m, "error"); stopListening();
      }
    };

    r.onend = () => {
      running = false;
      if (listening) { setTimeout(() => { if (listening) safeStart(); }, 200); }
      else {
        btnMic.disabled = false; btnStop.disabled = true;
        btnMic.classList.remove("listening");
        setStatus("Диктовка остановлена.");
      }
    };
    return r;
  }

  function startListening() {
    if (!SR) { toast("Web Speech API не поддерживается. Нужен Chrome или Edge.", "error"); return; }
    if (!rec) rec = build();
    rec.lang = langEl.value;
    listening = true;
    safeStart();
  }

  function stopListening() {
    listening = false;
    clearTimeout(silenceTimer);
    if (rec && running) { try { rec.stop(); } catch (e) {} }
    btnMic.disabled = false; btnStop.disabled = true;
    btnMic.classList.remove("listening");
  }

  // Автоматическая реакция на речевой сигнал: пауза -> выбранная операция
  function scheduleAutoRun() {
    clearTimeout(silenceTimer);
    silenceTimer = setTimeout(() => {
      if (textEl.value.trim()) {
        log("Пауза в речи → автоматический запуск операции", "info");
        runOperation(true);
      }
    }, window.APP.silenceMs);
  }

  async function runOperation(auto) {
    const text = textEl.value.trim();
    if (!text) { toast("Текст пуст — продиктуйте сочинение", "warn"); setStatus("Нет текста для анализа."); return; }
    if (busy) return;
    busy = true;
    const op = opEl.value;
    setStatus("Выполняется: " + opTitle(op) + "…");
    try {
      const resp = await fetch("/api/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text, operation: op, lang: langEl.value, auto: !!auto }),
      });
      render(await resp.json());
    } catch (e) {
      toast("Ошибка связи с сервером", "error"); log("Сервер недоступен", "error");
    } finally { busy = false; }
  }

  const LABELS = {
    word_count: "Слов", unique_words: "Уникальных", sentence_count: "Предложений",
    avg_sentence_length: "Ср. длина предл.", lexical_diversity: "Лекс. разнообразие, %",
    char_count: "Символов", device_types: "Типов приёмов", total_types: "Типов приёмов",
    used_sentences: "Предложений в резюме", total_keywords: "Ключевых слов",
  };

  function render(d) {
    msgEl.textContent = d.message || "—";
    toast(d.message || "", d.notify_type || "info");
    log(d.message || "Ответ получен", d.notify_type || "info");
    jsonEl.textContent = JSON.stringify(d.data || d, null, 2);
    cardsEl.innerHTML = ""; extraEl.innerHTML = "";
    if (!d.ok || !d.data) { setStatus("Операция не выполнена"); return; }

    const data = d.data;
    Object.keys(LABELS).forEach((k) => {
      if (data[k] !== undefined) {
        cardsEl.insertAdjacentHTML("beforeend",
          `<div class="card"><b>${esc(data[k])}</b><span>${esc(LABELS[k])}</span></div>`);
      }
    });
    if (data.summary) {
      extraEl.insertAdjacentHTML("beforeend", `<blockquote>${esc(data.summary)}</blockquote>`);
    }
    if (data.devices && data.devices.length) {
      const rows = data.devices.map((x) =>
        `<li><b>${esc(x.device)}</b> — ${x.count} шт.<br><i>${esc(x.examples.join(" | "))}</i></li>`).join("");
      extraEl.insertAdjacentHTML("beforeend", `<ul class="devices">${rows}</ul>`);
    }
    ["keywords", "top_words"].forEach((k) => {
      if (data[k] && data[k].length) {
        const chips = data[k].map((x) => `<span class="chip">${esc(x.word)} · ${x.count}</span>`).join("");
        extraEl.insertAdjacentHTML("beforeend", `<div class="chips">${chips}</div>`);
      }
    });
    setStatus("Готово: " + (d.title || opTitle(d.operation)));
  }

  btnMic.addEventListener("click", startListening);
  btnStop.addEventListener("click", () => {
    stopListening();
    log("Диктовка остановлена пользователем", "info");
    if (autoEl.checked && textEl.value.trim()) runOperation(true);
  });
  btnRun.addEventListener("click", () => runOperation(false));
  btnClear.addEventListener("click", () => {
    textEl.value = ""; interimEl.textContent = "—"; updateCount();
    msgEl.textContent = "—"; cardsEl.innerHTML = ""; extraEl.innerHTML = ""; jsonEl.textContent = "—";
    setStatus("Очищено. Начните диктовку."); log("Буфер текста очищен", "info");
  });
  opEl.addEventListener("change", () => { updateHint(); log("Выбрана операция: " + opTitle(opEl.value), "info"); });
  langEl.addEventListener("change", () => {
    if (rec) { rec.lang = langEl.value; if (listening) { try { rec.abort(); } catch (e) {} } }
    log("Язык ЕЯ изменён на " + langEl.value, "info");
    setStatus("Язык распознавания: " + langEl.options[langEl.selectedIndex].text);
  });
  textEl.addEventListener("input", updateCount);

  updateHint(); updateCount(); log("Система готова к работе", "ok");
  if (!SR) {
    btnMic.disabled = true;
    setStatus("Web Speech API не поддерживается. Откройте в Chrome или Edge.");
  }
})();