"""
Login Google (OAuth 2.0 untuk aplikasi desktop, PKCE + redirect loopback).

1. start() membuka server kecil di 127.0.0.1 (port acak) dan halaman login Google di browser.
2. Google mengarahkan browser kembali ke server itu dengan kode; kode ditukar dengan token.
3. Refresh token disimpan di data/calendar.json; access token hanya di memori.
Pengguna membuat OAuth client sendiri ("Desktop app") di Google Cloud Console, jadi tidak ada
pihak ketiga di antara Yuna dan Google.
"""
import base64
import hashlib
import html
import logging
import secrets
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

from app.services.gcal import store
from app.services.gcal.store import CalendarError

logger = logging.getLogger(__name__)

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
SCOPE = "https://www.googleapis.com/auth/calendar.events"
LOGIN_TIMEOUT_S = 5 * 60
TIMEOUT = 15

_status = {"state": "idle", "error": ""}  # idle | waiting | connected | error
_status_lock = threading.Lock()
_token = {"value": "", "expires": 0.0}
_token_lock = threading.Lock()
_server: HTTPServer | None = None


def status() -> dict:
    with _status_lock:
        return dict(_status)


def _set_status(state: str, error: str = "") -> None:
    with _status_lock:
        _status.update(state=state, error=error)


def _token_request(data: dict) -> dict:
    """POST ke endpoint token Google. Dipisah supaya bisa diganti di test."""
    res = httpx.post(TOKEN_URL, data=data, timeout=TIMEOUT)
    body = res.json() if res.headers.get("content-type", "").startswith("application/json") else {}
    if res.status_code != 200:
        err = body.get("error", "")
        if err == "invalid_grant":
            raise CalendarError("Izin Google Calendar sudah tidak berlaku. Sambungkan lagi di Pengaturan → Kalender.")
        if err in ("invalid_client", "unauthorized_client"):
            raise CalendarError("Client ID atau client secret ditolak Google. Cek lagi di Pengaturan → Kalender.")
        raise CalendarError(f"Google menolak permintaan token ({res.status_code}).")
    return body


def _revoke(token: str) -> None:
    """Cabut token di Google (diganti di test)."""
    httpx.post(REVOKE_URL, data={"token": token}, timeout=TIMEOUT)


def _pkce() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def auth_url(client_id: str, redirect_uri: str, state: str, challenge: str) -> str:
    return AUTH_URL + "?" + urlencode({
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": SCOPE,
        "access_type": "offline",
        "prompt": "consent",  # selalu minta refresh token baru
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    })


_PAGE = """<!doctype html><html lang="id"><meta charset="utf-8"><title>Yuna</title>
<body style="font-family:system-ui,sans-serif;background:#f7f1e8;color:#2b2b2b;display:grid;place-items:center;height:100vh;margin:0">
<div style="text-align:center;max-width:420px"><h1 style="font-weight:600">{title}</h1><p>{text}</p></div></body></html>"""


def finish_login(code: str, redirect_uri: str, verifier: str) -> None:
    """Tukar kode dengan token, simpan refresh token, dan catat akun yang tersambung."""
    data = store.get()
    tokens = _token_request({
        "code": code,
        "client_id": data["client_id"],
        "client_secret": data["client_secret"],
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
        "code_verifier": verifier,
    })
    if not tokens.get("refresh_token"):
        raise CalendarError("Google tidak memberi refresh token. Coba sambungkan lagi.")
    store.update(refresh_token=tokens["refresh_token"], account="")
    _remember_access(tokens)
    from app.services.gcal import api  # api → oauth

    try:
        store.update(account=api.account_email())
    except CalendarError as e:
        logger.warning("Akun Google Calendar tidak terbaca: %s", e)


def start(open_browser: bool = True) -> str:
    """Mulai login. Return URL login Google (juga dibuka di browser)."""
    global _server
    data = store.get()
    if not data["client_id"] or not data["client_secret"]:
        raise CalendarError("Isi Client ID dan client secret dulu.")
    stop()
    verifier, challenge = _pkce()
    state = secrets.token_urlsafe(24)
    done = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # jangan menulis kode OAuth ke log
            pass

        def do_GET(self):  # noqa: N802
            query = parse_qs(urlparse(self.path).query)
            if urlparse(self.path).path != "/" or "state" not in query:
                self.send_error(404)
                return
            if query.get("state", [""])[0] != state:
                self._page(400, "Login tidak cocok", "Permintaan ini bukan dari Yuna. Ulangi dari Pengaturan → Kalender.")
                return
            if "error" in query:
                _set_status("error", "Login Google dibatalkan." if query["error"][0] == "access_denied" else "Login Google gagal.")
                self._page(200, "Tidak jadi tersambung", "Kamu bisa menutup tab ini dan mencoba lagi dari Pengaturan Yuna.")
            else:
                try:
                    finish_login(query.get("code", [""])[0], redirect_uri, verifier)
                    _set_status("connected")
                    self._page(200, "Google Calendar tersambung!", "Kamu bisa menutup tab ini dan kembali ke Yuna.")
                except (CalendarError, httpx.HTTPError) as e:
                    _set_status("error", str(e))
                    self._page(200, "Gagal menyambungkan", html.escape(str(e)))
            done.set()

        def _page(self, code: int, title: str, text: str):
            body = _PAGE.format(title=html.escape(title), text=text).encode()
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = HTTPServer(("127.0.0.1", 0), Handler)
    redirect_uri = f"http://127.0.0.1:{server.server_address[1]}"
    _server = server

    def serve():
        server.timeout = 1
        deadline = time.monotonic() + LOGIN_TIMEOUT_S
        while not done.is_set() and time.monotonic() < deadline and _server is server:
            server.handle_request()
        server.server_close()
        if not done.is_set() and _server is server:
            _set_status("error", "Waktu login habis. Coba sambungkan lagi.")

    _set_status("waiting")
    threading.Thread(target=serve, name="yuna-gcal-login", daemon=True).start()
    url = auth_url(data["client_id"], redirect_uri, state, challenge)
    if open_browser:
        try:
            webbrowser.open(url)
        except Exception:  # tombol "Buka halaman login" di Pengaturan tetap bisa dipakai
            logger.warning("Browser tidak bisa dibuka untuk login Google")
    return url


def stop() -> None:
    """Hentikan login yang sedang menunggu (server loopback-nya menutup sendiri)."""
    global _server
    _server = None


def _remember_access(tokens: dict) -> None:
    with _token_lock:
        _token["value"] = tokens.get("access_token", "")
        _token["expires"] = time.monotonic() + int(tokens.get("expires_in", 3600)) - 60


def access_token(force_refresh: bool = False) -> str:
    """Access token yang masih berlaku; diperbarui pakai refresh token kalau perlu."""
    with _token_lock:
        if not force_refresh and _token["value"] and time.monotonic() < _token["expires"]:
            return _token["value"]
    data = store.get()
    if not (data["refresh_token"] and data["client_id"]):
        raise CalendarError("Google Calendar belum tersambung. Sambungkan di Pengaturan → Kalender.")
    try:
        tokens = _token_request({
            "client_id": data["client_id"],
            "client_secret": data["client_secret"],
            "refresh_token": data["refresh_token"],
            "grant_type": "refresh_token",
        })
    except CalendarError as e:
        if "tidak berlaku" in str(e):
            store.update(refresh_token="")  # perlu login ulang
        raise
    except httpx.HTTPError:
        raise CalendarError("Google tidak bisa dihubungi. Cek koneksi internet.")
    _remember_access(tokens)
    return _token["value"]


def disconnect() -> None:
    """Cabut izin di Google (kalau bisa) dan hapus token dari komputer ini."""
    data = store.get()
    if data["refresh_token"]:
        try:
            _revoke(data["refresh_token"])
        except httpx.HTTPError:
            logger.info("Pencabutan token Google gagal; token tetap dihapus dari komputer ini")
    store.update(refresh_token="", account="", notified={})
    with _token_lock:
        _token.update(value="", expires=0.0)
    _set_status("idle")
