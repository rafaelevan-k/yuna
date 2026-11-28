# Revs Personal AI Assistant — Yuna (monorepo)

| Folder | Isi | Jalan di mana |
| --- | --- | --- |
| `BackEnd_Revs-Personal-AI-Assistant/` | FastAPI + Ollama + RAG + TTS | Lokal di PC (butuh Ollama & akses OS) |
| `FrontEnd_Revs-Personal-AI-Assistant/vue-app/` | UI Vue 3 + Vite | Lokal (`npm run dev`) atau Vercel |
| `Yuna-TTS-Service/` | (rencana) service TTS terpisah | Lokal |

## Menjalankan lokal

```powershell
# Backend
cd BackEnd_Revs-Personal-AI-Assistant
venv\Scripts\activate
python -m uvicorn api.server:app --host 127.0.0.1 --port 8000

# Frontend
cd FrontEnd_Revs-Personal-AI-Assistant\vue-app
npm install
npm run dev
```

## Deploy frontend ke Vercel

1. Import repo ini di Vercel.
2. **Root Directory**: `FrontEnd_Revs-Personal-AI-Assistant/vue-app` (framework: Vite).
3. Environment variable (opsional): `VITE_API_BASE=http://127.0.0.1:8000`.
4. Di PC, izinkan domain Vercel di backend sebelum menjalankannya:
   `$env:YUNA_ALLOWED_ORIGINS="https://<nama-app>.vercel.app"`

Backend **tidak** di-deploy ke Vercel: ia butuh Ollama, model lokal, dan akses ke
aplikasi/file di PC. Frontend di Vercel tetap memanggil backend di `127.0.0.1`
milik orang yang membukanya, jadi hanya berfungsi di PC yang menjalankan backend.

## Data yang tidak di-commit

`data/*.db` (riwayat chat), `api/uploads/`, `api/static/`, index RAG, dan sample
suara di `assets/voices/` — lihat `.gitignore`.
