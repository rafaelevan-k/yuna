# Yuna Backend (FastAPI)

## Struktur

```
app/
├── main.py              # create_app(): middleware, router, static media
├── core/
│   ├── config.py        # Settings (pydantic-settings, env YUNA_*), semua path
│   └── security.py      # CORS + origin guard (blok request dari situs lain)
├── api/routes/          # HTTP layer tipis: chat, files, settings, tts, rag
├── schemas/             # model request/response Pydantic
└── services/            # logika bisnis
    ├── chat/            # orchestrator (alur pesan), intents, context, prompts
    ├── llm/             # presets provider + adapter Anthropic / OpenAI-compatible
    ├── rag/             # BM25 code search: indexer, retriever
    ├── tts/             # engine edge (default) & coqui (opsional)
    ├── system_actions/  # buka aplikasi (whitelist) / file / folder
    ├── files.py         # upload & baca file
    ├── memory.py        # riwayat chat (SQLite)
    ├── settings_store.py# provider, model, API key, TTS (data/settings.json)
    └── web_search.py
tests/                   # pytest
data/                    # runtime, di-ignore git
```

## Perintah

```powershell
pip install -r requirements-dev.txt      # dependency + pytest
python -m uvicorn app.main:app --reload  # dev server
python -m pytest                         # test (tanpa internet)
python -m pytest -m network              # test yang memanggil API asli
python -m app.services.rag.indexer "E:\Project\App"   # index project via CLI
```

Engine TTS **coqui** (offline, clone suara) butuh `pip install -r requirements-coqui.txt`
dan file `assets/voices/sample_yuna.wav`. Default-nya **edge** (online, bahasa Indonesia).

Konfigurasi lewat env / `backend/.env` — lihat `.env.example`.
Dokumentasi API interaktif: http://127.0.0.1:8000/docs
