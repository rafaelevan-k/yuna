"""
Perintah memori yang dijawab langsung oleh sistem (tanpa model):

    "panggil aku Dimas" / "namaku Dimas"           → ganti nama panggilan
    "ingat ya, aku alergi udang" / "catat bahwa…"   → simpan ingatan
    "lupakan soal udang"                            → hapus ingatan yang cocok
    "apa saja yang kamu ingat tentang aku?"         → daftar ingatan

"ingatkan …" (pengingat) sengaja tidak cocok di sini karena "ingat" harus berdiri sendiri.
"""
import re

from app.services import profile

_LEAD = r"^\s*(?:(?:hai|hei|halo|yuna|tolong|coba|please|pls|plis|oke|ok)[\s,]+)*"
_NAME = re.compile(
    _LEAD + r"(?:panggil\s+(?:aku|saya|gue|gw)(?:\s+dengan)?|nama\s+(?:panggilan\s*)?(?:ku|aku|saya)(?:\s+(?:adalah|itu))?"
    r"|namaku(?:\s+(?:adalah|itu))?|call\s+me|my\s+name\s+is)\s+(.+?)\s*[.!]*$",
    re.IGNORECASE,
)
_REMEMBER = re.compile(
    _LEAD + r"(?:ingat(?:lah)?|inget(?:in)?(?=\s+(?:ya|yah|bahwa|kalau|kalo|dong)\b)|inget|catat(?:lah)?|simpan|remember)"
    r"(?:\s+(?:ya|yah|yaa|dong|deh|baik-baik|baik2))?[\s,:]+(?:(?:bahwa|kalau|kalo|that)\s+)?(.+)$",
    re.IGNORECASE | re.DOTALL,
)
_FORGET = re.compile(
    _LEAD + r"(?:lupakan|lupain|hapus\s+ingatan(?:mu)?|forget)\s+(?:(?:bahwa|kalau|kalo|soal|tentang|yang|that|about)\s+)*(.+?)\s*[.!]*$",
    re.IGNORECASE,
)
_LIST = re.compile(
    r"\b(?:apa\s+(?:saja|aja)\s+yang\s+(?:kamu|km)\s+(?:ingat|inget|tahu|tau)"
    r"|(?:kamu|km)\s+(?:ingat|inget|tahu|tau)\s+apa\s+(?:saja\s+|aja\s+)?(?:tentang|soal)\s+(?:aku|saya)"
    r"|(?:lihat|tampilkan|daftar)\s+ingatan(?:mu)?)\b",
    re.IGNORECASE,
)
# "lupakan file itu" = ganti topik (intents.TOPIC_CHANGE_PATTERN), bukan menghapus ingatan
_NOT_A_FACT = re.compile(r"^(?:file|dokumen|itu|ini|aja|saja|deh)\b", re.IGNORECASE)
_NAME_TAIL = re.compile(r"(?:[\s,]+(?:aja|saja|ya|yah|yaa|dong|deh|sekarang|mulai sekarang|please|pls|yuna))+$", re.IGNORECASE)
_SELF = re.compile(r"^(?:aku|saya|gue|gw|gua)\b", re.IGNORECASE)


def _third_person(text: str) -> str:
    """'aku alergi udang' → 'Dimas alergi udang' supaya terbaca jelas di system prompt."""
    text = text.strip().rstrip(".!")
    return _SELF.sub(profile.who(), text, count=1)


def handle_memory_command(message: str) -> str | None:
    """Balasan untuk perintah memori, atau None kalau bukan perintah memori."""
    text = message.strip()
    if m := _NAME.match(text):
        try:
            name = profile.set_name(_NAME_TAIL.sub("", m.group(1)).strip(" \"',"))
        except profile.ProfileError as e:
            return f"{e} Coba sebut lagi ya."
        return f"Oke, mulai sekarang aku panggil kamu {name}! 😊"
    if _LIST.search(text):
        facts = profile.list_facts()
        if not facts:
            return f"Aku belum mencatat apa-apa tentang kamu, {profile.who()}. Bilang aja \"ingat ya, ...\"."
        return f"Yang aku ingat tentang kamu, {profile.who()}:\n" + "\n".join(f"- {f['text']}" for f in facts)
    if (m := _FORGET.match(text)) and not _NOT_A_FACT.match(m.group(1)):
        gone = profile.forget_matching(m.group(1))
        if not gone:
            return f"Hmm, aku nggak menemukan ingatan soal \"{m.group(1)}\", {profile.who()}."
        listed = "\n".join(f"- {f['text']}" for f in gone)
        return f"Oke, sudah aku lupakan:\n{listed}"
    if m := _REMEMBER.match(text):
        fact = m.group(1).strip()
        if len(fact) < 3:
            return None
        try:
            saved = profile.add_fact(_third_person(fact), source="chat")
        except profile.ProfileError:
            return None
        if saved is None:
            return f"Itu sudah aku ingat kok, {profile.who()}. 😉"
        return f"Siap, aku ingat: {saved['text']}."
    return None
