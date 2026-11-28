import os
from TTS.api import TTS
import torch
import torchaudio
import traceback

# Otomatis setuju dengan lisensi Coqui (CPML) agar tidak muncul prompt di terminal
os.environ["COQUI_TOS_AGREED"] = "1"

# Base directory
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Path untuk menyimpan hasil audio
AUDIO_OUTPUT = os.path.join(BASE_DIR, "..", "api", "static", "tts_output.wav")
SAMPLE_VOICE = os.path.join(BASE_DIR, "..", "assets", "voices", "sample_yuna.wav")
CLEAN_SAMPLE = os.path.join(BASE_DIR, "..", "assets", "voices", "clean_sample.wav")

# Global variable untuk menyimpan model agar tidak reload terus-menerus
tts_model = None

def normalize_audio(input_path, output_path):
    """Menstandarkan format audio agar cocok dengan XTTS (Mono, 22050Hz)"""
    try:
        waveform, sample_rate = torchaudio.load(input_path)
        # Convert ke mono jika stereo
        if waveform.shape[0] > 1:
            waveform = torch.mean(waveform, dim=0, keepdim=True)
        # Resample ke 22050Hz
        if sample_rate != 22050:
            resampler = torchaudio.transforms.Resample(sample_rate, 22050)
            waveform = resampler(waveform)
        torchaudio.save(output_path, waveform, 22050)
        return True
    except Exception as e:
        print(f"[TTS] Gagal normalisasi audio: {e}")
        return False

def clean_text_for_tts(text: str):
    import re
    text = re.sub(r'[^\w\s\.\!\?\-,]', '', text)
    return text

def generate_tts(text: str, output_path: str = AUDIO_OUTPUT):
    try:
        text = clean_text_for_tts(text)
        print(f"[TTS] Memproses teks: {text[:50]}...")
        
        if os.path.exists(output_path):
            os.remove(output_path)
            
        if not os.path.exists(SAMPLE_VOICE):
            return f"Error: File sample audio tidak ditemukan di {SAMPLE_VOICE}"
            
        # Normalisasi sample suara dulu
        print("[TTS] Menstandarkan format sample suara...")
        if not normalize_audio(SAMPLE_VOICE, CLEAN_SAMPLE):
            print("[TTS] Menggunakan sample asli karena normalisasi gagal.")
            current_sample = SAMPLE_VOICE
        else:
            current_sample = CLEAN_SAMPLE

        global tts_model
        if tts_model is None:
            print("[TTS] Loading YourTTS model (Stable VITS Mode)...")
            # Model YourTTS jauh lebih stabil di Windows dibanding XTTS v2
            tts_model = TTS("tts_models/multilingual/multi-dataset/your_tts").to("cpu")
            print("[TTS] Model loaded successfully!")
        
        tts_model.tts_to_file(
            text=text,
            speaker_wav=current_sample,
            language="en",
            file_path=output_path
        )
        
        if os.path.exists(output_path):
            print(f"[TTS] Berhasil membuat audio: {output_path}")
        return output_path
    except Exception as e:
        error_msg = f"Error TTS: {str(e)}\n{traceback.format_exc()}"
        print(f"[TTS] FATAL ERROR: {error_msg}")
        return error_msg
