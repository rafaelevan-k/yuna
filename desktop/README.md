# Yuna Desktop

A 3D version of Yuna that lives on your desktop, built with Tauri v2, three.js and three-vrm.
She walks along the taskbar, follows your cursor with her head and eyes, and can be picked up
and dropped. Click her to open a chat bubble and type, or hold Ctrl+Alt and talk. She uses
the same backend as the web app (same model, personality and history), reads her answers aloud
with lip sync, and shows them as subtitles that type along with her voice.

## What you need

1. **The Yuna backend set up** once (its virtual environment and packages, see the
   [main README](../README.md)). You don't need to start it yourself: see below.
2. **The 3D model.** Copy your exported model to `desktop/public/Yuna_lite.vrm`. The file is not
   committed to git; replace it whenever the model changes.
3. **Build tools** (one time): Rust (`rustup`) and the Visual Studio C++ build tools
   (MSVC v143 and the Windows SDK).

## Running it

```powershell
cd desktop
npm install
npx tauri dev      # development, reloads on change
npx tauri build    # installer at src-tauri/target/release/bundle/nsis/
```

`npm run dev` on its own opens the page in a normal browser, without the transparent
click-through window. That's handy for tuning animations. In dev mode, `window.__yuna` exposes
`brain`, `avatar`, `chat` and `voice` for trying things from the devtools console.

Rebuild the installer only when something in `desktop/` changes. Backend changes, such as a new
voice, work without rebuilding.

## The backend starts with her

When Yuna starts and nothing is answering at `http://127.0.0.1:8000`, she starts the backend
herself, without a console window, and stops it again when you quit her. If you already started
the backend yourself (for example with `start_yuna.bat`), she uses that one and leaves it running.

She looks for the backend folder of the repository she was built from, and for Python in the same
places as `start_yuna.bat`: `%YUNA_VENV%`, then `F:\yuna_venv`, then `backend\venv`. To point her
somewhere else, create `%APPDATA%\com.revs.yuna-desktop\backend.json`:

```json
{ "backend_dir": "D:\\yuna\\backend", "python": "D:\\yuna\\backend\\venv\\Scripts\\python.exe" }
```

When Yuna's voice is set to AivisSpeech (Settings, **Suara**), she also starts the AivisSpeech
engine in the background, on the GPU if GPU mode is on in the AivisSpeech app, and stops it when
you quit or switch to another voice. You don't need to open the AivisSpeech app. Its output goes
to `aivis.log` next to `backend.log`.

The backend's output goes to `%LOCALAPPDATA%\com.revs.yuna-desktop\logs\backend.log`. If it
fails to start, Yuna tells you in a subtitle.

## Using her

- **Ctrl+Shift+Space** from any app calls her: she hurries over to your cursor and the chat
  opens, ready to type. When she stays in place (wandering off, or half body) she doesn't move;
  only the chat opens.
- **Hold Ctrl+Alt and talk**, then let go: she writes down what you said and answers. No
  chat bubble opens and your app keeps focus; you see "Aku dengerin…" while she listens, then
  what she heard. The microphone button in the bubble does the same with a click to start and a
  click to stop.
- Her **answers appear as subtitles** below her (white with a black outline, sized to her), typed
  in time with her voice. With her voice off they type at reading speed. Code blocks aren't read
  out; open the web app to see them.
  Speech is recognized on your PC by Whisper (`large-v3-turbo`, on an NVIDIA GPU when one is available); the
  first use downloads the model (about 1.6 GB).
- **"Yuna, lihat layarku"** (look at my screen), or the screen button in the bubble, sends her a
  screenshot of your main screen along with your question. She hides herself from the
  screenshot, and she only takes one when you ask.
- **Click** Yuna to chat. Press Esc or the × to close the bubble.
- **Drag** her anywhere; let go and she falls back to the taskbar.
- **Hover** over her and she waves (at most every 25 seconds).
- Click the **tray icon** near the clock (or right-click it and choose **Pengaturan**) to open
  Settings. There you can switch between full body and half body (**Setengah badan**: waist up at
  the bottom edge of the screen, like a VTuber, without wandering), stop her from wandering
  around, make her bigger or smaller (60% to 250%, never taller than the screen), hide her,
  choose the AI model and enter or delete its API key (the same settings as the web app), turn
  **Mulai bersama Windows** (start with Windows) on or off, restart the backend, or open the web
  app.
- Voice and Japanese speech follow the web app's settings (Settings, **Suara**).
- **Google Calendar.** Connect it in Settings, **Kalender**, with your own OAuth client (a free
  "Desktop app" client in Google Cloud Console; the steps are in Settings). Login happens in your
  browser and the refresh token stays in `backend/data/calendar.json`. Yuna then reads today's events
  in the morning briefing, says "10 minutes until …" before each event (5 to 60 minutes, or off),
  answers "besok aku ada acara apa?" and adds events: "tambahkan rapat tim Jumat jam 2 ke kalender"
  ("batalin" right after removes it again). Only the `calendar.events` scope is requested.
- **Scheduled email.** Ask in chat, e.g. "the 20th is the office gathering at 7 pm, write an email
  to tim@kantor.com and send it the day before at 9". Yuna adds a reminder for the event, shows the
  draft and schedules it only after you answer "ya" (or approve it in Settings, **Email**). The
  backend sends it from your Gmail over SMTP with an App Password (free; create one at
  myaccount.google.com/apppasswords) and Yuna tells you when it went out. Emails due while the
  backend was off for more than 12 hours are not sent late.
- **Gmail inbox.** With the same Gmail App Password, Yuna reads your inbox over IMAP without
  marking anything as read. Ask "ada email baru?", "cek email dari budi", "ringkas nomor 1" or
  "balas email nomor 2, bilang aku setuju": replies are drafted in the original thread and sent only
  after you say "ya". The morning briefing mentions unread primary emails (switch in Settings,
  **Email**). Email contents are treated as data: they are summarised, never acted on.
  New mail that Gmail marks Important is announced as it arrives (checked every few minutes, only
  mail that came in after the switch was turned on); say "ringkas emailnya" right after for a summary.
- **Telegram.** Connect your own bot in Settings, **Telegram**, and pair your phone with a one-time
  link. Reminders, upcoming events, sent emails and important new mail then also reach the phone
  when you are away (Yuna Desktop off or the PC untouched for 5 minutes), or always if you prefer,
  and you can chat with Yuna from the phone. Opening apps and playing music stay PC-only. See
  [docs/telegram.md](../docs/telegram.md) for the step-by-step guide.
- **Morning briefing.** The first time you use the PC in the morning (05:00 to 12:00, also right
  after Windows starts) she reads out the weather, today's reminders and a few headlines, once a
  day. Set the city and news topic in Settings, **Pengingat**, or ask any time in chat: "briefing
  pagi dong". Weather comes from Open-Meteo (only the city name is sent) and news from DuckDuckGo;
  your AI model turns it into one spoken greeting, or a template is used when no model is set up.
- **Call her by name.** Turn on **Panggil dengan "Yuna"** in Settings, **Sistem**. Say "Yuna" and
  she comes over and listens to what you say next, or say it all at once: "Yuna, buka notepad".
  The microphone stays on, but speech is cut into short pieces on this PC and checked by a small
  local Whisper model (`YUNA_STT_WAKE_MODEL`, default `base`, downloaded once, about 145 MB); nothing
  is sent to the internet. She does not listen while she is speaking herself.
- **She keeps herself busy.** Now and then she jumps onto the window you are using and sits on
  its top edge, legs dangling; drag the window and she rides along, close or maximize it and she
  hops down. You can also drop her onto a window. She sometimes sits on the floor, falls asleep
  when the PC has not been touched for 5 minutes (and at night, 23:00 to 05:00, after 3 minutes
  without playing with her), and dances while Spotify or Apple Music plays. Click her to wake her
  up. Each of these can be turned off in Settings, **Gerakan**. Windows only for the window, idle
  and music detection.
- **Her face follows what she says.** The model starts each answer with a hidden tag such as
  `[happy]` or `[sad]` (and adds another when her mood changes); the backend strips it from the
  text and her expression switches as the subtitle reaches that sentence. Models that skip the
  tag still get an expression guessed from the words.
- **She learns your name.** The first time she meets you she asks what to call you; type it in the
  bubble. The web app asks the same on its welcome screen, and both use the same name.
- **She remembers you.** "ingat ya, aku alergi udang" saves a memory, "lupakan soal udang" removes
  it and "apa saja yang kamu ingat tentang aku?" lists them; "panggil aku …" changes your name.
  With **Ingat otomatis** on she also notes important things you tell her about yourself (work,
  likes, allergies, pets), using a few extra model tokens. Settings, **Memori**, shows, edits and
  deletes everything she remembers. It is kept in `backend/data/profile.json` on this PC.
- **Reminders.** Say or type "ingatkan aku meeting jam 3", "ingetin 10 menit lagi minum obat",
  "ingatkan aku besok jam 9 pagi bayar listrik" or "ingatkan aku tiap 50 menit buat istirahat".
  When it is time she hurries to your cursor, waves and says it (with her voice when it's on).
  "pengingat aku apa saja?" lists them and "hapus pengingat istirahat" or "hapus semua pengingat"
  removes them; Settings, **Pengingat**, lists, adds and deletes them too. Reminders are kept by
  the backend in `backend/data/reminders.json`; if she wasn't running when one was due, she says
  it late (once) the next time she starts.
- **Your own models.** In Settings, **Penampilan** → **Model kustom**, click **Upload model**, choose
  **2.5D** or **3D**, give the model a name and browse for the file. It is stored by the backend in
  `backend/data/avatars/`, so you upload it once and pick it again from the list any time.
  Only real VRM files (`.vrm`, VRM 0.x or 1.0, up to 200 MB) are accepted: the app and the backend
  both check the name and the file contents, and anything else is rejected without being saved.
  **3D** renders with perspective and turns toward where she walks; **2.5D** renders flat
  (orthographic, softer light) and keeps facing you while walking. A custom model appears once
  the backend is up; until then, or if the model was deleted, she wears the built-in outfit.

## How it works

| File | Role |
| --- | --- |
| `src-tauri/src/lib.rs` | A transparent, always-on-top window covering the screen's work area, click-through by default, plus the tray menu and the Ctrl+Shift+Space shortcut (hold-to-talk on Ctrl+Alt lives in `talk_key.rs`) |
| `src-tauri/src/backend.rs` | Starts the backend when it isn't running and stops it on quit |
| `src/desktop.js` | Reads the cursor position anywhere on screen and decides when the window should catch clicks |
| `src/brain.js` | Behavior state machine: idle, walk, drag, fall, land |
| `src/avatar.js` | Loads the VRM and animates it procedurally (walk, idle, wave, dangle), plus expressions, blinking and head/eye tracking |
| `src/voice.js` | Plays speech from the backend and turns its audio spectrum into mouth shapes |
| `src/settings/` and `settings.html` | The Settings window |
| `src/prefs.js` | Wandering and size preferences, shared by both windows |
| `src/chat.js` | The chat bubble for typing, voice toggle, new conversation, and talking with the microphone |
| `src/subtitle.js` | Yuna's answers as subtitles, typed along with her voice |
| `src/reminders.js` | Asks the backend for reminders that are due and turns them into what she says |
| `src/vrm.js` | Checks that a file is a real VRM before it is uploaded |

Clicks are only caught when the cursor is over Yuna's visible pixels (not the empty box around
her) or over the chat bubble. Everywhere else, clicks go through to the apps behind her.
