# Yuna

**A personal AI assistant that lives on your PC, knows your code, and talks back.**

Yuna is a self-hosted assistant with a personality. Ask her about anything in **Chat** mode, point
her at a project folder in **Coding** mode, attach a file, or let her read the answer out loud.
She can even walk around your desktop as a 3D character.

She runs on the AI model you choose, from Claude and GPT to DeepSeek or a local model through
Ollama, and everything she remembers stays on your own machine.

---

## Why Yuna

**Bring your own model.** Anthropic, OpenAI, DeepSeek, OpenRouter, Groq, Gemini and Mistral all
work out of the box, and so do local models through Ollama or LM Studio. Switch any time from
the settings panel.

**Your data stays home.** Chat history, attached files and API keys are stored on your PC, never
in someone else's cloud. The backend only answers the Yuna app itself, not other websites you
visit.

**Made for real work.** In Coding mode each session is tied to a project folder. Yuna indexes the
code and pulls the most relevant parts into every answer, so you can ask "where is the user
saved?" and get the actual file and line.

**Easy on your tokens.** Prompts are cached, long conversations are summarized automatically,
and a small ring above the message box shows exactly how much of the model's context is in use.

**More than text.** Yuna reads answers aloud in Indonesian, or in Japanese with the Indonesian
text kept on screen like anime subtitles. On the desktop she becomes a 3D companion who walks
along your taskbar and chats in a speech bubble.

## Features at a glance

| | |
| --- | --- |
| **Chat and Coding modes** | One model for both, each mode with its own session history |
| **Web search** | Recent news, prices and weather, with sources |
| **File reading** | Text, code, CSV, PDF, Excel and images, attached right to your message |
| **Project awareness** | Per-session project folders, picked from recent projects or a folder browser |
| **Google Calendar** | OAuth (your own Desktop client): events in the briefing, a heads-up before each event, "what's on tomorrow?" and adding events from chat |
| **Gmail inbox** | Read unread email over IMAP (read-only), summarise it, and draft threaded replies sent after approval; unread mail in the briefing |
| **Scheduled email** | Yuna drafts an email from chat, you approve it, and the backend sends it from your Gmail (SMTP + App Password) at the set time |
| **Telegram** | Your own bot sends reminders, upcoming events and important email to your phone when you are away from the PC, and you can chat with Yuna from the phone ([guide](docs/telegram.md)) |
| **Morning briefing** | Weather, today's reminders and headlines, read aloud by the desktop Yuna once each morning or on request |
| **Long-term memory** | Asks your nickname on first use and remembers what you tell her across all chats; view, edit or delete it in Settings |
| **Smart history** | Sessions grouped by date, auto-generated titles, rename and delete |
| **Auto compact** | Older messages are summarized so long chats stay fast and cheap |
| **Voice** | Edge TTS in Indonesian, or AivisSpeech in Japanese, both free |
| **Talk to her** | Hold a key and speak; Whisper turns it into text on your own PC |
| **Screen help** | "lihat layarku" (look at my screen) sends her a screenshot with your question |
| **PC actions** | "buka notepad" opens Notepad; apps come from a fixed allow-list |
| **Desktop companion** | A 3D Yuna that walks, waves, follows your cursor and talks with lip sync |

> The interface and Yuna's personality are in Indonesian. Menu names in this guide are shown in
> Indonesian with their meaning.

## How it is built

```
yuna/
├── backend/    Python, FastAPI   The brain: models, memory, files, projects, voice
├── frontend/   Vue 3, Vite       The web app you chat in, run locally or on Vercel
└── desktop/    Tauri, three.js   The optional 3D desktop companion
```

The backend runs on your PC at `http://127.0.0.1:8000`, because it needs to reach your files,
projects and apps. The web app and the desktop companion both talk to it.

## Getting started

You will need **Python 3.10 or newer** and **Node.js 20.19+ or 22.12+**. The commands are for
Windows PowerShell.

### 1. Start the backend

```powershell
cd backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

After the first setup, `backend\start_yuna.bat` starts it in one step.

### 2. Start the web app

In a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

### 3. Choose a model

Open http://localhost:5173 and click the settings button (**Pengaturan**) in the top right.
Pick a provider and a model, paste the API key and save. That's it: say hi to Yuna.

Local models through Ollama or LM Studio don't need a key. Saved keys stay on your PC and are
only ever shown masked.

## Everyday use

| You want to | Here's how |
| --- | --- |
| Switch models | Settings, **Model** section. The same model is used in Chat and Coding. |
| Use another OpenAI-compatible service | Settings, pick the provider and set its **Base URL**, or choose **Custom**. |
| Replace an API key | Settings, press **Hapus** (delete) next to the saved key, then paste the new one. |
| Ask about a document | Attach it with the paperclip button and ask your question. |
| Get up-to-date information | Just ask, for example "berita teknologi hari ini?" (today's tech news). |
| Work on a code project | Switch to **Coding**, click the project chip above the message box, then choose a recent project or **Browse folder...**. New sessions start with your last project, and a session's project locks after your first message. |
| Open an app or a folder | "buka notepad" or "buka D:\Kuliah" (*buka* means open). |
| Listen to an answer | Press **Dengarkan** (listen) under any reply. |
| Hear Yuna speak Japanese | Install and open [AivisSpeech](https://aivis-project.com/), a free local voice engine. Then go to Settings, **Suara** (voice), choose AivisSpeech and a voice. The desktop companion starts the AivisSpeech engine for you; otherwise keep the AivisSpeech app open. If the engine isn't running, Yuna falls back to Edge TTS. |
| Show Yuna your screen | Ask "lihat layarku, ini error apa?" (look at my screen, what is this error?). She gets a screenshot of your main screen, only when you ask. Needs a model that can read images. |
| Check context usage | Hover the small ring above the message box. |
| Go back to an old conversation | Open the sidebar. Rename or delete sessions from there too. |

## Meet Yuna on your desktop

The desktop companion is a transparent window that only catches clicks on Yuna herself, so it
never gets in the way. Press Ctrl+Shift+Space from any app and she hurries over to your cursor
with the chat open, or click her, drag her anywhere and watch her fall back to the taskbar, or
hover over her to get a wave. She starts the backend for you, and can start with Windows too.
Setup and build steps are in
[desktop/README.md](desktop/README.md).

## Configuration

The defaults work for most setups. To change something, copy `backend/.env.example` to
`backend/.env` and edit it.

| Variable | Purpose | Default |
| --- | --- | --- |
| `YUNA_ALLOWED_ORIGINS` | Extra addresses allowed to call the backend, comma-separated (for example your Vercel URL) | none |
| `YUNA_DATA_DIR` | Where history, uploads, settings and indexes are stored | `backend/data` |
| `YUNA_MAX_UPLOAD_MB` | Largest file you can attach | `20` |
| `YUNA_AIVIS_URL` | Address of the AivisSpeech engine | `http://127.0.0.1:10101` |
| `YUNA_STT_MODEL` | Whisper model for speech-to-text: `tiny`, `base`, `small`, `medium`, `large-v3` or `large-v3-turbo` | `large-v3-turbo` |
| `YUNA_STT_WAKE_MODEL` | Small Whisper model that listens for "Yuna" when the desktop wake word is on | `base` |
| `YUNA_MAIL_SCHEDULER` | Send approved scheduled emails from the backend | `true` |
| `YUNA_SMTP_HOST` / `YUNA_SMTP_PORT` | SMTP server (SSL) for scheduled email | `smtp.gmail.com` / `465` |
| `YUNA_IMAP_HOST` / `YUNA_IMAP_PORT` | IMAP server (SSL) for reading the inbox | `imap.gmail.com` / `993` |
| `YUNA_STT_LANGUAGE` | Language you speak, or empty to detect it | `id` |
| `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `DEEPSEEK_API_KEY`, ... | Provide keys through the environment instead of the settings panel | none |

If your backend runs somewhere other than `http://127.0.0.1:8000`, set `VITE_API_BASE` for the
web app (see `frontend/.env.example`).

## Hosting the web app on Vercel

The web app can live on Vercel while the backend stays on your PC. The hosted page then works on
the computer that runs the backend.

1. Import this repository in Vercel and set **Root Directory** to `frontend` (framework: Vite).
2. Optionally set `VITE_API_BASE=http://127.0.0.1:8000`.
3. Allow the Vercel address on your PC by adding it to `backend/.env`:
   `YUNA_ALLOWED_ORIGINS=https://<your-app>.vercel.app`

## Development

```powershell
# Backend tests
cd backend
pip install -r requirements-dev.txt
python -m pytest

# Web app: lint, tests and a production build
cd frontend
npm run lint
npm test
npm run build
```

Every push to `main` and every pull request runs the backend tests on Python 3.10 and 3.12,
plus the web app's lint, tests and build, on GitHub Actions.

## Privacy

Everything Yuna keeps is stored in `backend/data/` on your PC: chat history, attached files,
`settings.json` with your API keys, project indexes and cached speech. Voice samples live in
`backend/assets/voices/`. Both folders are ignored by git, so they are never committed or
pushed. With the Telegram bot connected, its notifications and chats pass through Telegram's
servers like any Telegram message.
