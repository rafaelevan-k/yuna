from pathlib import Path


async def synthesize(text: str, voice: str, output: Path) -> None:
    import edge_tts  # import saat dipakai saja

    await edge_tts.Communicate(text, voice).save(str(output))
