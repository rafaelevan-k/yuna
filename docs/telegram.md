# Panduan Telegram untuk Yuna

Dengan bot Telegram pribadi, Yuna bisa:

- **mengirim notifikasi ke HP**: pengingat, acara Google Calendar yang akan mulai, kabar email
  terjadwal (terkirim/gagal), dan email penting yang baru masuk;
- **diajak chat dari HP**, sama seperti di PC: tanya jadwal, buat pengingat, cek dan ringkas
  email, minta briefing pagi.

Semuanya gratis. Bot-nya milikmu sendiri, dan tokennya hanya disimpan di PC ini
(`backend/data/telegram.json`, tidak ikut ke git).

> **Syarat:** backend Yuna harus menyala dan PC terhubung ke internet. Kalau PC mati, Yuna tidak
> bisa mengirim notifikasi atau membalas chat. Pesan yang kamu kirim saat itu dibalas begitu
> backend menyala lagi (Telegram menyimpannya sampai 24 jam).

---

## 1. Buat bot di Telegram (sekali saja, ±2 menit)

1. Buka Telegram (di HP atau PC), cari **@BotFather** (centang biru), lalu tekan **Start**.
2. Kirim `/newbot`.
3. BotFather menanyakan **nama** bot. Isi bebas, misalnya `Yuna`.
4. Lalu **username**. Harus unik dan diakhiri `bot`, misalnya `YunaRevsBot` atau `yuna_revs_bot`.
5. BotFather membalas dengan **token**: deretan angka, titik dua, lalu sekitar 35 huruf dan angka
   acak, misalnya:

   ```
   <angka>:<kode-acak>      mis. 123456789:AAH... (jauh lebih panjang)
   ```

   **Jaga token ini seperti password.** Siapa pun yang memegangnya bisa mengendalikan bot-mu.

Opsional: kirim `/setuserpic` ke BotFather untuk memasang foto Yuna sebagai foto profil bot.

## 2. Simpan token di Yuna

1. Buka Yuna Desktop → klik kanan Yuna → **Pengaturan** → tab **Telegram**.
2. Tempel token di kolom **Token bot**, lalu tekan **Simpan**.
3. Yuna mengecek token ke Telegram. Kalau benar, nama bot-mu muncul (`Bot: @YunaRevsBot`).

## 3. Pasangkan HP

Langkah ini memastikan bot hanya melayani kamu. Siapa pun bisa menemukan bot Telegram lewat
pencarian, tapi orang lain yang mengirim pesan ke bot-mu akan diabaikan.

1. Di bagian **Pasangkan HP**, tekan **Buat link pemasangan**.
2. Pilih salah satu cara:
   - Tekan **Salin link**, kirim link itu ke HP (misalnya lewat *Saved Messages* Telegram), lalu
     buka di HP. Telegram akan membuka chat dengan bot-mu; tekan **Start**.
   - Atau buka chat bot-mu di HP dan kirim persis teks yang tertulis di layar, misalnya
     `/start Xk3...`.
3. Dalam beberapa detik, Pengaturan menampilkan **HP tersambung**, dan bot mengirim salam
   "HP ini sudah tersambung ke Yuna 🎉".

Link pemasangan berlaku **10 menit** dan **hanya bisa dipakai sekali**. Kalau kedaluwarsa,
buat link baru.

> Memasangkan dari Telegram Desktop atau Telegram Web juga boleh. Notifikasi tetap sampai ke HP
> karena yang dipasangkan adalah akun Telegram-mu, bukan perangkatnya.

## 4. Atur kapan notifikasi dikirim ke HP

Di **Kirim notifikasi ke HP**:

| Pilihan | Artinya |
|---|---|
| **Saat aku tidak di depan PC** (bawaan) | Dikirim ke HP kalau Yuna Desktop tidak menyala, atau keyboard/mouse tidak disentuh selama 5 menit. Kalau kamu sedang di depan PC, cukup Yuna Desktop yang mengucapkannya. |
| **Selalu** | Setiap notifikasi diucapkan Yuna Desktop **dan** dikirim ke HP. |
| **Jangan** | Tidak ada notifikasi ke HP. Chat dari HP tetap berfungsi. |

Tekan **Kirim pesan uji** untuk memastikan semuanya tersambung.

Notifikasi yang dikirim:

- ⏰ **Pengingat**, misalnya "Waktunya minum obat!"
- 📅 **Acara Google Calendar** yang akan mulai (sesuai pilihan "Ingatkan sebelum acara" di tab Kalender)
- ✉️ **Email terjadwal** yang sudah terkirim, gagal, atau terlewat
- 📬 **Email penting baru** (kalau "Kabari email penting yang baru masuk" menyala di tab Email)

## 5. Chat dengan Yuna dari HP

Kirim pesan biasa ke bot-mu. Contoh:

| Kamu kirim | Yuna melakukan |
|---|---|
| `besok aku ada acara apa?` | Membacakan jadwal dari Google Calendar |
| `ingatkan aku beli susu jam 5 sore` | Membuat pengingat (muncul di PC dan HP) |
| `ada email baru?` lalu `ringkas nomor 1` | Mendaftar dan meringkas email |
| `ringkas emailnya` | Meringkas email penting yang barusan dikabarkan ke HP |
| `balas emailnya, bilang aku datang` lalu `ya` | Menyiapkan balasan, dan mengirimnya setelah kamu setujui |
| `briefing pagi dong` | Cuaca, jadwal, email, dan berita hari ini |
| `/help` | Daftar contoh perintah |

Chat dari HP punya riwayat sendiri (sesi **telegram**, terlihat juga di web app). Ingatan jangka
panjang tentang kamu tetap sama dengan di PC.

**Yang hanya bisa dari PC:** membuka aplikasi, memutar musik, membaca layar, dan mode Coding.
Ini disengaja, supaya pesan dari HP tidak bisa menggerakkan PC-mu.

## 6. Melepas atau mengganti

- **Lepaskan HP**: HP berhenti menerima notifikasi dan chat-nya diabaikan. Token bot tetap
  tersimpan, jadi kamu bisa memasangkan HP lain.
- **Hapus bot**: token dan HP dihapus dari PC ini. Untuk menghapus bot-nya sepenuhnya, kirim
  `/deletebot` ke @BotFather.
- **Token bocor?** Kirim `/revoke` ke @BotFather untuk membuat token baru, lalu simpan token baru
  itu di Pengaturan. Setelah mengganti token, pasangkan HP lagi.

## Pemecahan masalah

| Masalah | Coba ini |
|---|---|
| "Token bot tidak valid" | Pastikan yang ditempel token lengkap dari BotFather (angka, titik dua, lalu ±35 karakter), tanpa spasi atau teks lain. |
| "Token bot ditolak Telegram" | Token salah atau sudah di-`/revoke`. Ambil ulang dari @BotFather (`/mybots` → pilih bot → *API Token*). |
| "Telegram tidak bisa dihubungi" | Cek internet PC. Beberapa jaringan kantor/kampus memblokir Telegram. |
| Status tidak berubah jadi "HP tersambung" | Pastikan kamu menekan **Start** di chat bot, dan link belum lewat 10 menit. Buat link baru lalu coba lagi. |
| Notifikasi tidak masuk ke HP | Cek pilihan **Kirim notifikasi ke HP**. Dengan "Saat aku tidak di depan PC", notifikasi tidak dikirim selama kamu masih memakai PC. Coba **Kirim pesan uji**. |
| Bot tidak membalas chat | Backend harus menyala. Kalau Yuna membalas bahwa model AI belum diatur, isi di Pengaturan → Otak AI. |
| Notifikasi telat sedikit | Normal: Yuna mengecek pengingat dan acara tiap beberapa detik sampai 1 menit, dan email tiap ±2 menit. |

## Privasi

- Token bot, ID chat HP-mu, dan pengaturannya hanya disimpan di `backend/data/telegram.json`.
- Isi notifikasi dan chat lewat server Telegram, seperti pesan Telegram biasa. Jangan pakai
  fitur ini kalau kamu tidak ingin isi email atau jadwal melewati Telegram; pilih **Jangan** di
  **Kirim notifikasi ke HP** dan jangan chat dari HP.
- Yuna tidak pernah mengirim token bot ke tempat lain selain `api.telegram.org`.
