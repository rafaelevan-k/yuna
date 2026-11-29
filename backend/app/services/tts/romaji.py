"""
Label suara AivisSpeech dalam huruf latin, hanya untuk tampilan di Settings.
Yang dikirim ke AivisSpeech tetap style id (angka), jadi label ini tidak
memengaruhi sintesis suara sama sekali.

- Gaya suara yang umum diterjemahkan ke bahasa Indonesia (からかい → Jahil).
- Kana lain diubah ke romaji (まお → Mao, コハク → Kohaku).
- Teks yang tidak bisa diubah (mis. kanji yang tidak dikenal) dibiarkan apa adanya.
"""

# Nama gaya suara yang sering dipakai model AivisSpeech / Style-Bert-VITS2
STYLE_NAMES = {
    "ノーマル": "Normal",
    "ふつー": "Biasa",
    "ふつう": "Biasa",
    "あまあま": "Manja",
    "おちつき": "Tenang",
    "からかい": "Jahil",
    "せつなめ": "Sendu",
    "ねむたい": "Mengantuk",
    "ささやき": "Berbisik",
    "上機嫌": "Ceria",
    "楽しい": "Senang",
    "喜び": "Senang",
    "怒り": "Marah",
    "悲しみ": "Sedih",
    "悲しい": "Sedih",
    "テンション高め": "Bersemangat",
    "落ち着き": "Tenang",
    "照れ": "Malu-malu",
    "囁き": "Berbisik",
    "クール": "Cool",
}

_BASE = {
    "ア": "a", "イ": "i", "ウ": "u", "エ": "e", "オ": "o",
    "カ": "ka", "キ": "ki", "ク": "ku", "ケ": "ke", "コ": "ko",
    "ガ": "ga", "ギ": "gi", "グ": "gu", "ゲ": "ge", "ゴ": "go",
    "サ": "sa", "シ": "shi", "ス": "su", "セ": "se", "ソ": "so",
    "ザ": "za", "ジ": "ji", "ズ": "zu", "ゼ": "ze", "ゾ": "zo",
    "タ": "ta", "チ": "chi", "ツ": "tsu", "テ": "te", "ト": "to",
    "ダ": "da", "ヂ": "ji", "ヅ": "zu", "デ": "de", "ド": "do",
    "ナ": "na", "ニ": "ni", "ヌ": "nu", "ネ": "ne", "ノ": "no",
    "ハ": "ha", "ヒ": "hi", "フ": "fu", "ヘ": "he", "ホ": "ho",
    "バ": "ba", "ビ": "bi", "ブ": "bu", "ベ": "be", "ボ": "bo",
    "パ": "pa", "ピ": "pi", "プ": "pu", "ペ": "pe", "ポ": "po",
    "マ": "ma", "ミ": "mi", "ム": "mu", "メ": "me", "モ": "mo",
    "ヤ": "ya", "ユ": "yu", "ヨ": "yo",
    "ラ": "ra", "リ": "ri", "ル": "ru", "レ": "re", "ロ": "ro",
    "ワ": "wa", "ヲ": "o", "ン": "n", "ヴ": "vu",
    "ァ": "a", "ィ": "i", "ゥ": "u", "ェ": "e", "ォ": "o",
}
_SMALL_Y = {"ャ": "a", "ュ": "u", "ョ": "o"}
_SMALL_VOWEL = {"ァ": "a", "ィ": "i", "ゥ": "u", "ェ": "e", "ォ": "o"}


def _to_katakana(text: str) -> str:
    # Hiragana (U+3041–3096) → katakana (+0x60)
    return "".join(chr(ord(c) + 0x60) if "ぁ" <= c <= "ゖ" else c for c in text)


def to_romaji(text: str) -> str | None:
    """Kana → romaji. None kalau ada karakter yang bukan kana (mis. kanji)."""
    kana = _to_katakana(text)
    out: list[str] = []
    double_next = False
    i = 0
    while i < len(kana):
        c = kana[i]
        nxt = kana[i + 1] if i + 1 < len(kana) else ""
        if c == "ッ":  # konsonan berikutnya digandakan
            double_next = True
            i += 1
            continue
        if c == "ー":  # vokal panjang: cukup tidak ditulis ulang
            i += 1
            continue
        if c in (" ", "　", "・"):
            out.append(" ")
            i += 1
            continue
        base = _BASE.get(c)
        if base is None:
            return None
        if nxt in _SMALL_Y and c not in "ァィゥェォ":  # キャ → kya, シャ → sha
            stem = base[:-1]
            syl = (stem if stem in ("sh", "ch", "j") else stem + "y") + _SMALL_Y[nxt]
            i += 2
        elif nxt in _SMALL_VOWEL and c not in "ァィゥェォ":  # ティ → ti, ファ → fa
            syl = base[:-1] + _SMALL_VOWEL[nxt]
            i += 2
        else:
            syl = base
            i += 1
        if double_next:
            syl = ("t" if syl.startswith("ch") else syl[0]) + syl
            double_next = False
        out.append(syl)
    return "".join(out).strip()


def _readable(text: str) -> str:
    romaji = to_romaji(text)
    return romaji.title() if romaji else text


def voice_label(speaker: str, style: str) -> str:
    """'まお', 'からかい' → 'Mao – Jahil'."""
    return f"{_readable(speaker)} – {STYLE_NAMES.get(style) or _readable(style)}"
