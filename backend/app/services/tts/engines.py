"""
Metadata engine TTS (tanpa import berat, aman dipakai di mana saja).

- edge  : Microsoft Edge neural voices via edge-tts. Butuh internet,
          mendukung bahasa Indonesia, ringan (tanpa torch).
- coqui : Coqui YourTTS, clone suara dari assets/voices/sample_yuna.wav.
          Offline, tapi model ini hanya mendukung bahasa Inggris dan butuh
          paket coqui-tts + torch (lihat requirements-coqui.txt).
- aivis : AivisSpeech (bahasa Jepang, lokal, gratis). Jawaban diterjemahkan ke
          bahasa Jepang dulu, teks di layar tetap bahasa Indonesia. Daftar suara
          dibaca langsung dari aplikasi AivisSpeech (style id). Kalau aplikasinya
          tidak berjalan, otomatis kembali ke Edge TTS.
"""

TTS_ENGINES: dict[str, dict] = {
    "edge": {
        "label": "Edge TTS (online, Bahasa Indonesia)",
        "voices": ["id-ID-GadisNeural", "id-ID-ArdiNeural", "en-US-AvaMultilingualNeural"],
        "default_voice": "id-ID-GadisNeural",
        "note": "Butuh internet. Suara natural untuk bahasa Indonesia.",
        "ext": ".mp3",
    },
    "coqui": {
        "label": "Coqui YourTTS (offline, clone suara Yuna)",
        "voices": ["sample_yuna"],
        "default_voice": "sample_yuna",
        "note": "Offline & meniru suara sample, tapi hanya bahasa Inggris. Butuh coqui-tts.",
        "ext": ".wav",
    },
    "aivis": {
        "label": "AivisSpeech (suara Jepang, lokal)",
        "voices": [],  # dinamis: dibaca dari AivisSpeech Engine
        "default_voice": "",  # kosong = gaya suara pertama yang terpasang
        "note": "Gratis & offline. Jawaban dibacakan dalam bahasa Jepang (diterjemahkan model chat-mu), "
        "teks tetap bahasa Indonesia. Buka aplikasi AivisSpeech dulu; kalau tidak berjalan, pakai Edge TTS.",
        "ext": ".wav",
    },
}

DEFAULT_TTS = {"engine": "edge", "voice": TTS_ENGINES["edge"]["default_voice"]}
