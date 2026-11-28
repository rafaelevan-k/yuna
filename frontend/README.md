# Yuna Frontend (Vue 3 + Vite + Tailwind v4 + Motion + Lenis)

```
src/
├── App.vue              # layout utama
├── api/client.js        # semua panggilan ke backend (+ parser SSE streaming)
├── composables/         # useChat, useSettings, useSpeech, useTheme, useSmoothScroll (Lenis)
├── components/          # TopBar, ModeSwitch, WelcomeScreen, ChatMessage, ChatComposer, SettingsSheet
├── utils/               # markdown (marked + DOMPurify), time
└── assets/main.css      # token warna (tosca = Chat, kunyit = Coding), tipografi, gaya jawaban
```

```powershell
npm install
npm run dev        # http://localhost:5173
npm run lint       # ESLint (eslint-plugin-vue)
npm run format     # Prettier
npm run build
```

Alamat backend: `VITE_API_BASE` (lihat `.env.example`, default `http://127.0.0.1:8000`).
