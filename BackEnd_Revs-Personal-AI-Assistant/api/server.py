from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from ai_core.main_logic import yuna_stream
from fastapi import UploadFile, File, HTTPException
from fastapi.staticfiles import StaticFiles

# ========================================================
# MAGIC PATCH: Fix Coqui-TTS Compatibility with Transformers
# ========================================================
import sys
import transformers
try:
    import transformers.utils.import_utils as imp_utils
    if not hasattr(imp_utils, 'is_torch_greater_or_equal'):
        import torch
        from packaging import version
        def is_torch_greater_or_equal(v):
            return version.parse(torch.__version__) >= version.parse(v)
        imp_utils.is_torch_greater_or_equal = is_torch_greater_or_equal
    if not hasattr(transformers, 'pytorch_utils'):
        import torch
        class Dummy: pass
        transformers.pytorch_utils = Dummy()
        transformers.pytorch_utils.isin_mps_friendly = lambda x, y: torch.isin(x, y)
    
    # ========================================================
    # MASTER PATCH: TOTAL COMPATIBILITY FOR COQUI-TTS
    # ========================================================
    from transformers.generation import utils as gen_utils
    
    # 1. Matikan semua validasi
    gen_utils.GenerationMixin._validate_model_class = lambda *args, **kwargs: None
    gen_utils.GenerationMixin._validate_model_kwargs = lambda *args, **kwargs: None
    gen_utils.GenerationMixin._validate_generated_length = lambda *args, **kwargs: None
    
    # 2. Tambahkan fungsi prepare_inputs_for_generation yang hilang
    def patched_prepare_inputs(self, input_ids, **kwargs):
        return {"input_ids": input_ids, **kwargs}
    gen_utils.GenerationMixin.prepare_inputs_for_generation = patched_prepare_inputs
    
    # 3. Tambahkan fungsi update_model_kwargs untuk sinkronisasi data
    def patched_update(self, outputs, model_kwargs, **kwargs):
        return model_kwargs
    gen_utils.GenerationMixin._update_model_kwargs_for_generation = patched_update

    # 4. Bypass persiapan config dan paksa simpan ke self
    def patched_prepare_config(self, generation_config=None, **kwargs):
        from transformers.generation.configuration_utils import GenerationConfig
        if generation_config is None:
            generation_config = getattr(self, 'generation_config', None) or GenerationConfig()
        self.generation_config = generation_config
        
        # HANYA hapus yang benar-benar bikin error (ID tokens)
        # Sisanya (terutama gpt_cond_latent & speaker_embedding) WAJIB tetap ada!
        problematic_keys = ['bos_token_id', 'pad_token_id', 'eos_token_id', 'max_length']
        filtered_kwargs = {k: v for k, v in kwargs.items() if k not in problematic_keys}
        
        return generation_config, filtered_kwargs
    
    gen_utils.GenerationMixin._prepare_generation_config = patched_prepare_config
    # ========================================================

except Exception as e:
    print(f"[MASTER PATCH] Terjadi kendala teknis: {e}")
# ========================================================

from ai_core.tools.tts import generate_tts
import os
import re
from typing import Literal

from fastapi import Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ai_core.settings_store import SettingsError, public_settings, update_settings

app = FastAPI(title="Yuna AI API")

# ========================================================
# ORIGIN ALLOWLIST
# Tambah origin lain (mis. domain Vercel) lewat env, dipisah koma:
#   set YUNA_ALLOWED_ORIGINS=https://yuna-kamu.vercel.app
# ========================================================
DEFAULT_ORIGINS = [
    f"http://{host}:{port}"
    for host in ("localhost", "127.0.0.1")
    for port in (5173, 5174, 5175, 4173)
]
EXTRA_ORIGINS = [
    o.strip().rstrip("/")
    for o in os.environ.get("YUNA_ALLOWED_ORIGINS", "").split(",")
    if o.strip()
]
ALLOWED_ORIGINS = set(DEFAULT_ORIGINS + EXTRA_ORIGINS)


async def origin_guard(request: Request, call_next):
    """
    Tolak request dari halaman web lain. CORS saja tidak cukup: CORS hanya
    mencegah situs lain MEMBACA respons, bukan MENGIRIM request ke localhost.
    Browser selalu mengirim header Origin untuk POST lintas situs, jadi kalau
    Origin ada dan bukan milik kita → 403.
    """
    origin = request.headers.get("origin")
    if origin and origin.rstrip("/") not in ALLOWED_ORIGINS:
        return JSONResponse({"detail": "Origin tidak diizinkan."}, status_code=403)

    response = await call_next(request)

    # Chrome Private Network Access: halaman https (mis. Vercel) yang memanggil
    # 127.0.0.1 butuh header ini di preflight.
    if origin and request.method == "OPTIONS":
        response.headers["Access-Control-Allow-Private-Network"] = "true"
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=sorted(ALLOWED_ORIGINS),
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
# Didaftarkan SETELAH CORS → jadi lapisan paling luar, ikut memeriksa preflight.
app.middleware("http")(origin_guard)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=8000)
    mode: Literal["chat", "coding"] = "chat"
    session_id: str = Field("default", max_length=100, pattern=r"^[A-Za-z0-9_\-]+$")


@app.post("/chat/stream")
def chat_stream(req: ChatRequest):
    return StreamingResponse(
        yuna_stream(req.message, req.mode, req.session_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        }
    )

# ========================================================
# SETTINGS: provider, model, API key (key disimpan lokal di data/settings.json)
# ========================================================
PROVIDER_ID = r"^[a-z0-9_]{1,40}$"


class ModeSettings(BaseModel):
    provider: str | None = Field(None, pattern=PROVIDER_ID)
    model: str | None = Field(None, max_length=150, pattern=r"^[A-Za-z0-9._:\-/@]*$")


class ProviderSettings(BaseModel):
    api_key: str | None = Field(None, max_length=500)
    base_url: str | None = Field(None, max_length=300)


class SettingsPatch(BaseModel):
    chat: ModeSettings | None = None
    coding: ModeSettings | None = None
    providers: dict[str, ProviderSettings] = Field(default_factory=dict, max_length=20)
    clear_keys: list[str] = Field(default_factory=list, max_length=20)


@app.get("/settings")
def read_settings():
    return public_settings()


@app.post("/settings")
def write_settings(patch: SettingsPatch):
    try:
        return update_settings(patch.model_dump(exclude_none=True))
    except SettingsError as e:
        raise HTTPException(status_code=400, detail=str(e))


BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UPLOAD_DIR = os.path.join(BASE_DIR, "api", "uploads")
STATIC_DIR = os.path.join(BASE_DIR, "api", "static")
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(STATIC_DIR, exist_ok=True)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

@app.post("/tts")
async def text_to_speech(data: dict):
    text = data.get("text")
    if not text:
        raise HTTPException(status_code=400, detail="Text is required")
    file_path = generate_tts(text)
    if file_path.startswith("Error"):
        raise HTTPException(status_code=500, detail=file_path)
    return {"audio_url": f"http://localhost:8000/static/tts_output.wav?t={os.path.getmtime(file_path)}"}

ALLOWED_UPLOAD_EXTENSIONS = {
    ".txt", ".md", ".csv", ".json", ".js", ".py", ".php", ".html", ".css",
    ".vue", ".pdf", ".xlsx", ".png", ".jpg", ".jpeg", ".webp",
}
MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # 20 MB


def safe_filename(raw: str | None) -> str:
    """Buang path (../, C:\\), karakter aneh, dan batasi panjang nama."""
    name = os.path.basename((raw or "").replace("\\", "/"))
    stem, ext = os.path.splitext(name)
    stem = re.sub(r"[^\w\- ]", "_", stem).strip(" ._") or "upload"
    return f"{stem[:100]}{ext.lower()}"


def unique_path(directory: str, filename: str) -> str:
    stem, ext = os.path.splitext(filename)
    candidate, n = filename, 1
    while os.path.exists(os.path.join(directory, candidate)):
        candidate = f"{stem} ({n}){ext}"
        n += 1
    return os.path.join(directory, candidate)


@app.post("/upload")
async def upload_file(file: UploadFile = File(...)):
    filename = safe_filename(file.filename)
    ext = os.path.splitext(filename)[1]
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Tipe file '{ext or '?'}' tidak didukung.")

    file_path = unique_path(UPLOAD_DIR, filename)
    # Pastikan tetap di dalam UPLOAD_DIR (defense in depth)
    if os.path.dirname(os.path.abspath(file_path)) != os.path.abspath(UPLOAD_DIR):
        raise HTTPException(status_code=400, detail="Nama file tidak valid.")

    size = 0
    try:
        with open(file_path, "wb") as f:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    raise HTTPException(status_code=413, detail="File terlalu besar (maks 20 MB).")
                f.write(chunk)
    except HTTPException:
        os.remove(file_path)
        raise

    return {"filename": os.path.basename(file_path)}