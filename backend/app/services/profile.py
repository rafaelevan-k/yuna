"""
Memori jangka panjang Yuna tentang penggunanya (data/profile.json):

- name: nama panggilan yang diisi pengguna saat pertama kali memakai Yuna. Dipakai di persona,
  balasan sistem ("Siap, <nama>!"), ringkasan, dan subtitle desktop.
- facts: hal-hal yang Yuna ingat lintas sesi ("suka kopi hitam", "kuliah semester 5"). Masuk lewat
  perintah ("ingat ya, aku alergi udang"), dipelajari otomatis dari obrolan (lihat chat/learning.py,
  bisa dimatikan), atau ditulis sendiri di Pengaturan.
- auto_learn: apakah Yuna boleh mencatat fakta sendiri dari obrolan.
- city, news_topic: untuk briefing pagi (cuaca di kota itu, berita soal topik itu).

Semua tetap di komputer ini, sama seperti riwayat chat.
"""
import json
import os
import re
import threading
import uuid
from datetime import datetime

from app.core.config import get_settings

NAME_MAX = 30
CITY_MAX = 60
TOPIC_MAX = 60
FACT_MAX = 300
MAX_FACTS = 200
FALLBACK_NAME = "Kak"  # sebelum pengguna mengisi namanya
SOURCES = ("chat", "auto", "manual")
_NAME_OK = re.compile(r"^[^\W\d_](?:[\w .'\-]*[^\W_])?$", re.UNICODE)

_lock = threading.Lock()


class ProfileError(ValueError):
    pass


def _path():
    return get_settings().profile_path


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _read() -> dict:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    facts = [f for f in data.get("facts") or [] if isinstance(f, dict) and f.get("id") and f.get("text")]
    name = data.get("name") if isinstance(data.get("name"), str) else ""
    auto = data.get("auto_learn")
    text = lambda key: data.get(key) if isinstance(data.get(key), str) else ""  # noqa: E731
    return {
        "name": name,
        "facts": facts,
        "auto_learn": auto if isinstance(auto, bool) else True,
        "city": text("city"),
        "news_topic": text("news_topic"),
    }


def _write(data: dict) -> None:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


# ------------------------------------------------------------------ nama
def clean_name(raw: str | None) -> str:
    name = " ".join((raw or "").split()).strip(" .,'-")
    if not name:
        raise ProfileError("Nama panggilan wajib diisi.")
    if len(name) > NAME_MAX:
        raise ProfileError(f"Nama panggilan maksimal {NAME_MAX} karakter.")
    if not _NAME_OK.match(name):
        raise ProfileError("Nama panggilan hanya boleh berisi huruf, spasi, titik, tanda petik, atau tanda hubung.")
    return name


def get_name() -> str:
    """Nama panggilan tersimpan ("" kalau belum diisi)."""
    with _lock:
        return _read()["name"]


def who() -> str:
    """Cara Yuna memanggil penggunanya: nama panggilannya, atau "Kak" kalau belum diisi."""
    return get_name() or FALLBACK_NAME


def set_name(raw: str) -> str:
    name = clean_name(raw)
    with _lock:
        data = _read()
        data["name"] = name
        _write(data)
    return name


def name_words() -> set[str]:
    """Kata-kata nama (huruf kecil), untuk dibuang dari perintah seperti "buka notepad, Revs"."""
    return {w for w in re.findall(r"\w+", get_name().lower()) if len(w) > 1}


# ------------------------------------------------------------------ fakta
def clean_fact(raw: str | None) -> str:
    text = " ".join((raw or "").split()).strip(" -•*")
    if not text:
        raise ProfileError("Isi ingatannya kosong.")
    return text[:FACT_MAX]


def list_facts() -> list[dict]:
    with _lock:
        return _read()["facts"]


def _same(a: str, b: str) -> bool:
    norm = lambda s: re.sub(r"[^\w]+", " ", s.lower()).strip()  # noqa: E731
    return norm(a) == norm(b)


def add_fact(text: str, source: str = "manual") -> dict | None:
    """Simpan satu ingatan. None kalau sudah ada yang sama persis."""
    text = clean_fact(text)
    with _lock:
        data = _read()
        if any(_same(f["text"], text) for f in data["facts"]):
            return None
        fact = {"id": uuid.uuid4().hex, "text": text, "source": source if source in SOURCES else "manual",
                "created_at": _now()}
        # Paling lama dibuang duluan kalau penuh (ingatan manual dipertahankan)
        facts = data["facts"]
        while len(facts) >= MAX_FACTS:
            oldest = next((f for f in facts if f.get("source") != "manual"), facts[0])
            facts.remove(oldest)
        data["facts"] = [*facts, fact]
        _write(data)
        return fact


def update_fact(fact_id: str, text: str) -> dict | None:
    text = clean_fact(text)
    with _lock:
        data = _read()
        for f in data["facts"]:
            if f["id"] == fact_id:
                f.update(text=text, source="manual")
                _write(data)
                return f
    return None


def delete_fact(fact_id: str) -> bool:
    with _lock:
        data = _read()
        rest = [f for f in data["facts"] if f["id"] != fact_id]
        if len(rest) == len(data["facts"]):
            return False
        data["facts"] = rest
        _write(data)
        return True


def forget_matching(hint: str) -> list[dict]:
    """Hapus ingatan yang memuat kata-kata hint. Return yang dihapus."""
    words = [w for w in re.findall(r"\w+", hint.lower()) if len(w) > 2]
    if not words:
        return []
    with _lock:
        data = _read()
        gone = [f for f in data["facts"] if all(w in f["text"].lower() for w in words)]
        if gone:
            data["facts"] = [f for f in data["facts"] if f not in gone]
            _write(data)
        return gone


# ------------------------------------------------------------------ lain-lain
def auto_learn_enabled() -> bool:
    with _lock:
        return _read()["auto_learn"]


def set_auto_learn(enabled: bool) -> None:
    with _lock:
        data = _read()
        data["auto_learn"] = bool(enabled)
        _write(data)


def _clean_short(raw: str | None, limit: int, label: str) -> str:
    value = " ".join((raw or "").split())
    if len(value) > limit:
        raise ProfileError(f"{label} maksimal {limit} karakter.")
    if value and not re.fullmatch(r"[\w .,'()\-]+", value):
        raise ProfileError(f"{label} hanya boleh berisi huruf, angka, spasi, dan tanda baca sederhana.")
    return value


def set_briefing(city: str | None = None, news_topic: str | None = None) -> None:
    """Kota untuk cuaca dan topik berita briefing pagi ("" = tidak dipakai / berita umum)."""
    with _lock:
        data = _read()
        if city is not None:
            data["city"] = _clean_short(city, CITY_MAX, "Nama kota")
        if news_topic is not None:
            data["news_topic"] = _clean_short(news_topic, TOPIC_MAX, "Topik berita")
        _write(data)


def public_profile() -> dict:
    with _lock:
        return _read()


def prompt_section() -> str:
    """Bagian system prompt: siapa penggunanya dan apa yang Yuna ingat tentang dia."""
    data = public_profile()
    name = data["name"] or FALLBACK_NAME
    lines = [f"=== TENTANG {name.upper()} ==="]
    if data["name"]:
        lines.append(f"Nama panggilan penggunamu: {data['name']}. Panggil dia begitu.")
    else:
        lines.append(f'Penggunamu belum memberi tahu namanya. Panggil dia "{FALLBACK_NAME}".')
    if data["facts"]:
        lines.append(
            "Hal yang kamu ingat dari obrolan sebelumnya (pakai kalau relevan, jangan diungkit semuanya "
            "tanpa alasan, dan jangan sebut bahwa ini dari daftar):"
        )
        lines += [f"- {f['text']}" for f in data["facts"]]
    return "\n".join(lines)
