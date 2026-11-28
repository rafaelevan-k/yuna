# Yuna Frontend (Vue 3 + Vite + Tailwind v4)

```
src/
├── App.vue              # layout utama
├── api/client.js        # semua panggilan ke backend (+ parser SSE streaming)
├── composables/         # useChat, useSettings, useSpeech, useTheme
├── components/          # AppHeader, ChatMessage, ChatComposer, SettingsPanel, WelcomeScreen
├── utils/               # markdown (marked + DOMPurify), time
└── assets/main.css      # style global & variabel tema
```

```powershell
npm install
npm run dev        # http://localhost:5173
npm run lint       # ESLint (eslint-plugin-vue)
npm run format     # Prettier
npm run build
```

Alamat backend: `VITE_API_BASE` (lihat `.env.example`, default `http://127.0.0.1:8000`).
