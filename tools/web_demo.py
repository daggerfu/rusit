#!/usr/bin/env python3
"""Веб-демо (Flask) для тестирования перевода RU -> RUSIT."""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from flask import Flask, jsonify, render_template_string, request

# чтобы запускать из корня репозитория
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

app = Flask(__name__)
TRANSLATOR = None
TOKENIZER = None
MODEL_INFO = {}


HTML = r"""<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>RU → RUSIT демо</title>
  <style>
    :root { --bg:#f6f7fb; --card:#fff; --text:#1f2937; --muted:#6b7280; --accent:#2563eb; --border:#dbe1ea; }
    body { margin:0; font:16px/1.4 system-ui,-apple-system,Segoe UI,Roboto,sans-serif; background:var(--bg); color:var(--text); }
    .wrap { max-width:980px; margin:32px auto; padding:0 16px; }
    .card { background:var(--card); border:1px solid var(--border); border-radius:12px; padding:20px; box-shadow:0 1px 2px rgba(0,0,0,.04); }
    h1 { margin:0 0 6px; font-size:28px; }
    p.sub { margin:0 0 18px; color:var(--muted); }
    .grid { display:grid; grid-template-columns:1fr 1fr; gap:16px; }
    label { display:block; font-weight:600; margin-bottom:6px; }
    textarea { width:100%; min-height:180px; box-sizing:border-box; padding:12px; border:1px solid var(--border); border-radius:8px; font:15px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace; resize:vertical; }
    textarea[readonly] { background:#fafafa; }
    .row { display:flex; gap:12px; align-items:center; margin-top:14px; flex-wrap:wrap; }
    button { background:var(--accent); color:#fff; border:0; border-radius:8px; padding:10px 18px; font-size:15px; cursor:pointer; }
    button:disabled { opacity:.6; cursor:wait; }
    .meta { color:var(--muted); font-size:14px; }
    select,input[type=number] { padding:8px; border:1px solid var(--border); border-radius:8px; }
    .err { color:#b91c1c; margin-top:10px; white-space:pre-wrap; }
    @media (max-width: 800px) { .grid { grid-template-columns:1fr; } }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="card">
      <h1>RU → RUSIT</h1>
      <p class="sub">Демо перевода. Модель: <code>{{ model_name }}</code> ({{ backend }}).</p>
      <div class="grid">
        <div>
          <label for="src">Русский текст</label>
          <textarea id="src" placeholder="Введите предложение по-русски...">Я прочитал новую книгу моего друга.</textarea>
        </div>
        <div>
          <label for="dst">RUSIT</label>
          <textarea id="dst" readonly placeholder="Здесь появится перевод..."></textarea>
        </div>
      </div>
      <div class="row">
        <button id="btn">Перевести</button>
        <label>Beam
          <input id="beam" type="number" min="1" max="8" value="4" style="width:70px">
        </label>
        <span class="meta" id="meta"></span>
      </div>
      <div class="err" id="err"></div>
    </div>
  </div>
<script>
const src = document.getElementById('src');
const dst = document.getElementById('dst');
const btn = document.getElementById('btn');
const meta = document.getElementById('meta');
const err = document.getElementById('err');
const beam = document.getElementById('beam');

async function translate() {
  const text = src.value.trim();
  if (!text) { dst.value = ''; return; }
  btn.disabled = true; err.textContent = ''; meta.textContent = 'Перевод...';
  try {
    const r = await fetch('/api/translate', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({text, beam_size: Number(beam.value || 4)})
    });
    const data = await r.json();
    if (!r.ok) throw new Error(data.error || r.statusText);
    dst.value = data.translation;
    meta.textContent = `${data.ms.toFixed(1)} мс`;
  } catch (e) {
    err.textContent = String(e.message || e);
    meta.textContent = '';
  } finally {
    btn.disabled = false;
  }
}
btn.addEventListener('click', translate);
src.addEventListener('keydown', (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') translate();
});
</script>
</body>
</html>"""


def translate_ct2(text: str, beam_size: int = 4, max_len: int = 128) -> str:
    src = TOKENIZER.convert_ids_to_tokens(TOKENIZER.encode(text))
    res = TRANSLATOR.translate_batch([src], beam_size=beam_size, max_decoding_length=max_len)
    return TOKENIZER.decode(
        TOKENIZER.convert_tokens_to_ids(res[0].hypotheses[0]),
        skip_special_tokens=True,
    )


def translate_rule(text: str, beam_size: int = 4, max_len: int = 128) -> str:
    # beam_size/max_len не используются, сигнатура единая
    return TRANSLATOR.translate(text, preserve_punctuation=True)


@app.get("/")
def index():
    return render_template_string(
        HTML,
        model_name=MODEL_INFO.get("model_name", ""),
        backend=MODEL_INFO.get("backend", ""),
    )


@app.post("/api/translate")
def api_translate():
    data = request.get_json(force=True, silent=True) or {}
    text = (data.get("text") or "").strip()
    if not text:
        return jsonify({"error": "Пустой текст"}), 400
    beam_size = int(data.get("beam_size") or 4)
    beam_size = max(1, min(8, beam_size))
    t0 = time.perf_counter()
    try:
        translation = MODEL_INFO["translate_fn"](text, beam_size=beam_size)
    except Exception as e:
        return jsonify({"error": f"Ошибка перевода: {e}"}), 500
    ms = (time.perf_counter() - t0) * 1000
    return jsonify({"translation": translation, "ms": ms})


def main() -> None:
    global TRANSLATOR, TOKENIZER
    ap = argparse.ArgumentParser(description="Веб-демо RU->RUSIT (Flask)")
    ap.add_argument("--model", default="models/rusit-ru-marian-ct2-int8",
                    help="Путь к CT2-модели или 'rule' для rule-based переводчика")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=7860)
    ap.add_argument("--threads", type=int, default=4, help="intra_threads для CTranslate2")
    ap.add_argument("--beam-size", type=int, default=4, help="beam по умолчанию в UI")
    args = ap.parse_args()

    if args.model == "rule":
        from rusit import RusitTranslator
        TRANSLATOR = RusitTranslator(use_spacy=False)
        MODEL_INFO["model_name"] = "rule-based (RusitTranslator)"
        MODEL_INFO["backend"] = "Python/pymorphy3"
        MODEL_INFO["translate_fn"] = translate_rule
    else:
        import ctranslate2
        import transformers

        model_dir = args.model
        TOKENIZER = transformers.AutoTokenizer.from_pretrained(model_dir)
        TRANSLATOR = ctranslate2.Translator(
            model_dir, device="cpu", compute_type="int8",
            intra_threads=args.threads, inter_threads=1,
        )
        MODEL_INFO["model_name"] = model_dir
        MODEL_INFO["backend"] = "CTranslate2 int8, CPU"
        MODEL_INFO["translate_fn"] = translate_ct2

    print(f"Модель: {MODEL_INFO['model_name']}")
    print(f"Бэкенд: {MODEL_INFO['backend']}")
    print(f"Открыть: http://{args.host}:{args.port}")
    app.run(host=args.host, port=args.port, debug=False)


if __name__ == "__main__":
    main()
