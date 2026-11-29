# Yuna — Revs Personal AI Assistant

Asisten AI pribadi dengan mode **Chat** dan **Coding**, memakai model cloud
(Anthropic, OpenAI, DeepSeek, OpenRouter, Groq, Gemini, Mistral) atau model
lokal (Ollama / LM Studio), plus web search, baca file, RAG kode project, dan TTS.

```
.
├── backend/    FastAPI (Python) — jalan lokal di PC
└── frontend/   Vue 3 + Vite + Tailwind — lokal atau Vercel
```

## Menjalankan lokal

**Backend** (Python 3.10+):

```powershell
cd backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Atau cukup jalankan `backend\start_yuna.bat`.

**Frontend** (Node 20.19+ / 22.12+):

```powershell
cd frontend
npm install
npm run dev
```

Buka http://localhost:5173, klik ⚙️, isi API key provider yang mau dipakai.

## Fitur & cara pakai

| Fitur | Cara pakai |
| --- | --- |
| Ganti model / provider | ⚙️ → Mode Chat / Mode Coding |
| Provider OpenAI-compatible lain | ⚙️ → chip provider → isi Base URL (atau pakai **Custom**) |
| Baca file | 📎 upload, lalu "jelaskan isi file ini" atau sebut nama filenya |
| Web search | Tanya hal terkini: "berita terbaru…", "harga…", "cuaca hari ini…" |
| RAG kode project | Mode Coding → chip project di atas kolom pesan → pilih project terakhir atau **Browse folder…** (dialog Windows, folder yang dipilih langsung dipakai). Tiap sesi punya project sendiri; sesi baru memakai project terakhir dan project terkunci setelah pesan pertama |
| Buka aplikasi / folder | "buka notepad", "buka D:\Kuliah" (aplikasi hanya dari whitelist) |
| Suara | 🔊 di bubble Yuna. Engine & suara di ⚙️ → Suara (TTS) |
| Suara Jepang | Install & buka [AivisSpeech](https://aivis-project.com/) (gratis, lokal), lalu ⚙️ → Suara → AivisSpeech. Jawaban diterjemahkan ke bahasa Jepang oleh model chat untuk dibacakan; teks tetap bahasa Indonesia. Kalau AivisSpeech tidak berjalan, otomatis pakai Edge TTS |

## Deploy frontend ke Vercel

1. Import repo ini di Vercel, **Root Directory**: `frontend` (framework: Vite).
2. Environment variable (opsional): `VITE_API_BASE=http://127.0.0.1:8000`.
3. Di PC, izinkan domain Vercel di backend: buat `backend/.env` berisi
   `YUNA_ALLOWED_ORIGINS=https://<nama-app>.vercel.app`.

Backend **tidak** di-deploy ke Vercel (butuh akses ke file/aplikasi di PC). Frontend
di Vercel memanggil backend di `127.0.0.1`, jadi hanya berfungsi di PC yang
menjalankan backend.

## Data yang tidak di-commit

Semua data runtime ada di `backend/data/` (riwayat chat, upload, `settings.json`
berisi API key, index RAG, audio TTS) dan sample suara di `backend/assets/voices/`.
Keduanya di-ignore git.
