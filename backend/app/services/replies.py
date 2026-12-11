"""Jawaban langsung (tanpa model) yang punya versi lisan lebih pendek dari teksnya."""


class Reply(str):
    """
    Teks jawaban lengkap (disimpan di riwayat, tampil di web app), plus `spoken`: versi singkat
    yang diucapkan dan ditampilkan Yuna Desktop. Contoh: draf email lengkap vs. ringkasannya.
    """

    spoken: str | None

    def __new__(cls, text: str, spoken: str | None = None):
        reply = super().__new__(cls, text)
        reply.spoken = spoken
        return reply
