"""
Proteksi request lintas situs.

CORS saja tidak cukup: CORS hanya mencegah situs lain MEMBACA respons, bukan
MENGIRIM request ke backend lokal. Browser selalu mengirim header Origin untuk
request lintas situs non-simple (POST JSON, fetch), jadi Origin yang tidak
dikenal ditolak 403 sebelum sampai ke endpoint mana pun.
"""
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse


def install_security(app: FastAPI, allowed_origins: set[str]) -> None:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=sorted(allowed_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type"],
    )

    # Didaftarkan SETELAH CORS → lapisan paling luar, ikut memeriksa preflight.
    @app.middleware("http")
    async def origin_guard(request: Request, call_next):
        origin = request.headers.get("origin")
        if origin and origin.rstrip("/") not in allowed_origins:
            return JSONResponse({"detail": "Origin tidak diizinkan."}, status_code=403)

        response = await call_next(request)

        # Chrome Private Network Access: halaman https (mis. Vercel) yang
        # memanggil 127.0.0.1 butuh header ini di preflight.
        if origin and request.method == "OPTIONS":
            response.headers["Access-Control-Allow-Private-Network"] = "true"
        return response
