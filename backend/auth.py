"""
Autenticación ligera por PIN con 2 roles (Admin y Socio), cookies HttpOnly firmadas (HMAC-SHA256)
y protección contra fuerza bruta por IP.

Variables de entorno (Render / Nube):
- `ESTUDIO_PIN_ADMIN`: PIN de administrador (ve costo real y edita Configurar Costos).
- `ESTUDIO_PIN_SOCIO`: PIN de socio/vendedor (diseña, genera .3MF y cotiza sin ver costo real).
- `ESTUDIO_SECRET`: Clave secreta para firmar cookies de sesión.

Si no se configura ningún PIN (uso 100% local en `127.0.0.1`), entra directo como `admin`.
"""

import hashlib
import hmac
from http.cookies import SimpleCookie
import os
import secrets
import threading
import time
from typing import Optional

COOKIE_NAME = "estudio3d_sesion"
SESSION_TTL_SEC = 60 * 60 * 24 * 7  # 7 días

_SECRET_FALLBACK = secrets.token_hex(32)
_LOCK_INTENTOS = threading.Lock()
_INTENTOS_FALLIDOS: dict[str, list[float]] = {}
MAX_INTENTOS_MINUTO = 10


def _secret_bytes() -> bytes:
    return (os.environ.get("ESTUDIO_SECRET") or _SECRET_FALLBACK).encode("utf-8")


def obtener_pins_configurados() -> tuple[str, str]:
    pin_admin = (os.environ.get("ESTUDIO_PIN_ADMIN") or "").strip()
    pin_socio = (os.environ.get("ESTUDIO_PIN_SOCIO") or "").strip()
    return pin_admin, pin_socio


def auth_habilitada() -> bool:
    pin_admin, pin_socio = obtener_pins_configurados()
    return bool(pin_admin or pin_socio)


def _firmar_token(rol: str, expira_ts: int) -> str:
    payload = f"{rol}|{expira_ts}"
    sig = hmac.new(_secret_bytes(), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}|{sig}"


def verificar_token(token: str) -> Optional[str]:
    try:
        partes = token.split("|")
        if len(partes) != 3:
            return None
        rol, exp_s, sig = partes
        if rol not in ("admin", "socio"):
            return None
        exp = int(exp_s)
        if exp < int(time.time()):
            return None
        esperada = hmac.new(_secret_bytes(), f"{rol}|{exp}".encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, esperada):
            return None
        return rol
    except Exception:
        return None


def rol_desde_headers(headers) -> Optional[str]:
    if not auth_habilitada():
        return "admin"
    raw_cookie = headers.get("Cookie")
    if not raw_cookie:
        return None
    jar = SimpleCookie()
    try:
        jar.load(raw_cookie)
    except Exception:
        return None
    morsel = jar.get(COOKIE_NAME)
    if not morsel:
        return None
    return verificar_token(morsel.value)


def autenticar_pin(pin_recibido: str, ip_cliente: str) -> tuple[Optional[str], Optional[str], Optional[str]]:
    """
    Devuelve `(rol, header_set_cookie, error_msg)`.
    """
    ahora = time.time()
    with _LOCK_INTENTOS:
        recientes = [t for t in _INTENTOS_FALLIDOS.get(ip_cliente, []) if ahora - t < 60.0]
        _INTENTOS_FALLIDOS[ip_cliente] = recientes
        if len(recientes) >= MAX_INTENTOS_MINUTO:
            return None, None, "Demasiados intentos. Espera 1 minuto y vuelve a intentar."

    pin = (pin_recibido or "").strip()
    pin_admin, pin_socio = obtener_pins_configurados()

    rol: Optional[str] = None
    if pin_admin and hmac.compare_digest(pin, pin_admin):
        rol = "admin"
    elif pin_socio and hmac.compare_digest(pin, pin_socio):
        rol = "socio"

    if rol is None:
        with _LOCK_INTENTOS:
            _INTENTOS_FALLIDOS.setdefault(ip_cliente, []).append(ahora)
        return None, None, "PIN incorrecto."

    expira = int(ahora) + SESSION_TTL_SEC
    token = _firmar_token(rol, expira)
    es_https = bool(os.environ.get("RENDER") or os.environ.get("ESTUDIO_COOKIE_SECURE") == "1")
    secure_flag = "; Secure" if es_https else ""
    set_cookie = f"{COOKIE_NAME}={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={SESSION_TTL_SEC}{secure_flag}"
    return rol, set_cookie, None


def cookie_cierre_sesion() -> str:
    return f"{COOKIE_NAME}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"


def filtrar_economia_por_rol(economia: dict, rol: str) -> dict:
    """Oculta el costo real interno si el usuario tiene rol `socio`."""
    copia = dict(economia)
    if rol != "admin":
        copia["costo_real_unit"] = None
    return copia
