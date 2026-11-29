# Yuna Desktop

A 3D version of Yuna that lives on your desktop, built with Tauri v2, three.js and three-vrm.
She walks along the taskbar, follows your cursor with her head and eyes, and can be picked up
and dropped. Click her to open a chat bubble: it uses the same backend as the web app (same
model, personality and history), and she reads her answers aloud with lip sync.

## What you need

1. **The Yuna backend running** at `http://127.0.0.1:8000` (see the [main README](../README.md)).
2. **The 3D model.** Copy your exported `Yuna.vrm` to `desktop/public/Yuna.vrm`. The file is not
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

## Using her

- **Click** Yuna to chat. Press Esc or the × to close the bubble.
- **Drag** her anywhere; let go and she falls back to the taskbar.
- **Hover** over her and she waves (at most every 25 seconds).
- The **tray icon** near the clock can hide her, open the web app, or quit.
- Voice and Japanese speech follow the web app's settings (Settings, **Suara**).

## How it works

| File | Role |
| --- | --- |
| `src-tauri/src/lib.rs` | A transparent, always-on-top window covering the screen's work area, click-through by default, plus the tray menu |
| `src/desktop.js` | Reads the cursor position anywhere on screen and decides when the window should catch clicks |
| `src/brain.js` | Behavior state machine: idle, walk, drag, fall, land |
| `src/avatar.js` | Loads the VRM and animates it procedurally (walk, idle, wave, dangle), plus expressions, blinking and head/eye tracking |
| `src/voice.js` | Plays speech from the backend and turns its audio spectrum into mouth shapes |
| `src/chat.js` | The chat bubble: streamed answers, voice toggle, new conversation |

Clicks are only caught when the cursor is over Yuna's visible pixels (not the empty box around
her) or over the chat bubble. Everywhere else, clicks go through to the apps behind her.
