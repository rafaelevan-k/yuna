"""
Anggaran token per request supaya prompt selalu muat di context window model.

Token dihitung dengan perkiraan (≈3 karakter per token) — sengaja sedikit
berlebihan untuk teks Indonesia & kode, supaya aman tanpa tokenizer tiap provider.
"""
import math
from dataclasses import dataclass

CHARS_PER_TOKEN = 3
SAFETY_MARGIN = 512        # untuk format pesan, role, dsb.
MIN_HISTORY_TOKENS = 0
MAX_TURN_CONTEXT_SHARE = 0.6  # konteks giliran (file/RAG/web) maksimal 60% sisa ruang


def estimate_tokens(text: str) -> int:
    return math.ceil(len(text) / CHARS_PER_TOKEN) if text else 0


def truncate_to_tokens(text: str, max_tokens: int) -> str:
    """Potong teks supaya muat, dengan penanda yang jelas untuk model."""
    if estimate_tokens(text) <= max_tokens:
        return text
    keep = max(0, max_tokens * CHARS_PER_TOKEN - 120)
    return text[:keep] + "\n[... dipotong supaya muat di batas konteks model ...]\n"


def output_reserve(kind: str, mode: str, context_tokens: int) -> int:
    """Ruang yang disisakan untuk jawaban model."""
    if kind == "anthropic":
        wanted = 64_000 if mode == "coding" else 16_000
    else:
        wanted = 8_000 if mode == "coding" else 4_000
    return min(wanted, context_tokens // 4)


@dataclass
class Budget:
    context_tokens: int
    reserve: int
    system_tokens: int
    message_tokens: int
    history_cap: int  # batas biaya riwayat dari konfigurasi

    @property
    def available(self) -> int:
        """Sisa ruang setelah jawaban, system prompt, dan pesan user dihitung."""
        used = self.reserve + self.system_tokens + self.message_tokens + SAFETY_MARGIN
        return max(0, self.context_tokens - used)

    @property
    def turn_context_tokens(self) -> int:
        return int(self.available * MAX_TURN_CONTEXT_SHARE)

    def history_tokens(self, turn_context_used: int) -> int:
        return max(MIN_HISTORY_TOKENS, min(self.history_cap, self.available - turn_context_used))


def fit_history(history: list[dict], max_tokens: int) -> list[dict]:
    """Ambil pesan terbaru sebanyak yang muat; pesan lama dibuang lebih dulu."""
    kept: list[dict] = []
    total = 0
    for m in reversed(history):
        cost = estimate_tokens(m["content"]) + 8
        if total + cost > max_tokens:
            break
        kept.append(m)
        total += cost
    kept.reverse()
    return kept
