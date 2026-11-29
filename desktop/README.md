# Yuna Desktop

Yuna versi 3D yang hidup di desktop (Tauri v2 + three.js + three-vrm). Dia berjalan di atas
taskbar, mengikuti kursor dengan kepala dan matanya, bisa di-drag, dan kalau diklik muncul
gelembung chat. Gelembung itu memakai backend Yuna yang sama (model, persona, riwayat), lalu
jawabannya dibacakan dengan lip sync.

## Yang perlu disiapkan

1. **Backend Yuna jalan** di `http://127.0.0.1:8000` (lihat README utama).
2. **Model 3D**: salin `Yuna.vrm` hasil ekspor Blender ke `desktop/public/Yuna.vrm`.
   File ini tidak ikut di-commit. Ganti file ini kapan saja kalau modelnya diperbarui.
3. **Toolchain** (sekali saja): Rust (`rustup`) dan komponen C++ Visual Studio
   (MSVC v143 + Windows SDK). Di komputer Revs, Rust terpasang di `E:\rust`.

## Menjalankan

```powershell
cd desktop
npm install
npx tauri dev      # mode pengembangan (reload otomatis)
npx tauri build    # installer .exe di src-tauri/target/release/bundle/nsis/
```

`npm run dev` saja membuka tampilan di browser biasa (tanpa jendela transparan / tembus
klik), cocok untuk mengatur animasi. Di mode dev, `window.__yuna` berisi `brain`, `avatar`,
`chat`, dan `voice` untuk dicoba dari devtools.

## Cara kerja

| File | Isi |
| --- | --- |
| `src-tauri/src/lib.rs` | Jendela transparan seukuran area kerja layar, selalu di atas, tembus klik, ikon tray (sembunyikan, buka web app, keluar) |
| `src/desktop.js` | Posisi kursor di seluruh layar dan mengatur kapan jendela menangkap klik |
| `src/brain.js` | State machine perilaku: idle, jalan, di-drag, jatuh, mendarat |
| `src/avatar.js` | Memuat VRM, animasi procedural (jalan, idle, melambai, menggantung), ekspresi, kedip, kepala/mata mengikuti kursor |
| `src/voice.js` | Memutar suara TTS dan menghitung bentuk mulut dari spektrum audio |
| `src/chat.js` | Gelembung chat (streaming jawaban, suara, obrolan baru) |

Klik hanya ditangkap kalau kursor ada di atas piksel tubuh Yuna (bukan kotak transparan di
sekitarnya) atau di atas gelembung chat. Selebihnya klik tembus ke aplikasi di belakangnya.
