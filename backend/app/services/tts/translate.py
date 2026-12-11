"""
Terjemahan jawaban Yuna ke bahasa Jepang lisan, khusus untuk suara.
Teks di layar tetap bahasa Indonesia (seperti anime dengan subtitle).
Memakai model yang sama dengan chat.
"""
from app.services.llm import complete
from app.services.profile import who
from app.services.settings_store import get_model_config

SYSTEM = """Kamu penerjemah dialog untuk karakter anime bernama Yuna.
Terjemahkan teks bahasa Indonesia dari Yuna ke bahasa Jepang lisan yang natural:
santai, akrab, ceria, sedikit jahil (gaya bicara perempuan muda ke teman dekatnya).
Yuna memanggil lawan bicaranya "{nama}" (tulis namanya dalam katakana).

Aturan:
- Output HANYA teks Jepang yang akan diucapkan. Tanpa romaji, tanpa catatan, tanpa tanda kutip.
- Pakai kana/kanji yang mudah dibaca mesin TTS. Istilah asing ditulis katakana.
- Jangan menambah atau membuang isi. Kalimat panjang boleh dipecah supaya enak diucapkan.
- Emoji dan simbol dibuang."""


def to_japanese(text: str) -> str:
    cfg = get_model_config()
    # Teks Jepang biasanya lebih pendek dalam karakter; beri ruang token secukupnya
    result = complete(cfg["provider"], cfg["model"], SYSTEM.replace("{nama}", who()), text, max_tokens=min(8000, 400 + len(text) * 2))
    return result.strip().strip('"「」')
