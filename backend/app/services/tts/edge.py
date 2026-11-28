from pathlib import Path
from typing import AsyncIterator


async def stream(text: str, voice: str) -> AsyncIterator[bytes]:
    """Potongan MP3 dari Edge TTS, dikirim segera setelah tersedia."""
    import edge_tts  # import saat dipakai saja

    async for chunk in edge_tts.Communicate(text, voice).stream():
        if chunk["type"] == "audio":
            yield chunk["data"]


async def synthesize(text: str, voice: str, output: Path) -> None:
    with open(output, "wb") as f:
        async for data in stream(text, voice):
            f.write(data)
