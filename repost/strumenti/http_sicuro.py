#!/usr/bin/env python3
"""
REPOST AUTOSCOUT24 — Client HTTP/HTTPS resiliente su Windows

Esegue chiamate HTTP/HTTPS usando prima urllib standard di Python; in caso di
errore di verifica certificati SSL (comune su Windows quando OpenSSL non trova
la Root CA intermedia nello store di sistema), prova `certifi` (se presente)
e poi ripiega su `curl.exe` nativo di Windows (motore TLS Schannel), mantenendo
attiva la verifica dei certificati e senza esporre header/token su riga di comando.
"""
from email.message import Message
from email.parser import Parser
import io
import json
import os
from pathlib import Path
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

REPO_OWNER = "Ennesseauto"
REPO_NAME = "enneesseauto-vetrina"
CREATE_NO_WINDOW = 0x08000000 if sys.platform.startswith("win") else 0


def _e_errore_ssl(exc: BaseException) -> bool:
    """Restituisce True se l'eccezione (o una sua causa) e' legata a SSL/TLS."""
    visti: set[int] = set()
    coda: list[BaseException | object] = [exc]
    while coda:
        corr = coda.pop(0)
        if corr is None or id(corr) in visti:
            continue
        visti.add(id(corr))
        if isinstance(corr, ssl.SSLError):
            return True
        testo = str(corr)
        if "CERTIFICATE_VERIFY_FAILED" in testo or "unable to get issuer certificate" in testo or "[SSL:" in testo:
            return True
        for attr in ("reason", "__cause__", "__context__"):
            sub = getattr(corr, attr, None)
            if sub is not None:
                coda.append(sub)
    return False


def _trova_curl_windows() -> str | None:
    if not sys.platform.startswith("win"):
        return None
    sys_root = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    cand = sys_root / "System32" / "curl.exe"
    if cand.is_file():
        return str(cand)
    return shutil.which("curl.exe")


def _escape_curl(val: str) -> str:
    if "\r" in val or "\n" in val:
        raise ValueError("Carattere non valido nei parametri HTTP.")
    return val.replace("\\", "\\\\").replace('"', '\\"')


def _parsa_headers_curl(raw_hdrs: bytes) -> Message:
    testo = raw_hdrs.decode("latin-1", errors="replace")
    blocchi = [b.strip() for b in re.split(r"\r?\n\r?\n", testo) if b.strip()]
    blocco_http = ""
    for b in blocchi:
        if b.upper().startswith("HTTP/"):
            blocco_http = b
    if not blocco_http:
        return Message()
    righe = blocco_http.splitlines()
    corpo_hdr = "\n".join(righe[1:]) if len(righe) > 1 else ""
    return Parser().parsestr(corpo_hdr)


def _apri_con_urllib(
    url: str,
    method: str,
    headers: dict[str, str],
    data: bytes | None,
    timeout: float,
    proxy_url: str,
    cafile: str | None = None,
) -> tuple[int, Message, bytes]:
    handlers: list[urllib.request.BaseHandler] = []
    if proxy_url:
        handlers.append(urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url}))
    ctx = ssl.create_default_context(cafile=cafile) if cafile else ssl.create_default_context()
    handlers.append(urllib.request.HTTPSHandler(context=ctx))
    opener = urllib.request.build_opener(*handlers)
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    with opener.open(req, timeout=timeout) as resp:
        return int(getattr(resp, "status", 200)), resp.headers, resp.read()


def _apri_con_curl_windows(
    url: str,
    method: str,
    headers: dict[str, str],
    data: bytes | None,
    timeout: float,
    proxy_url: str,
) -> tuple[int, Message, bytes]:
    curl_exe = _trova_curl_windows()
    if not curl_exe:
        raise FileNotFoundError("curl.exe non disponibile su questo sistema.")

    with tempfile.TemporaryDirectory(prefix="ees_http_") as tmp_dir:
        tmp = Path(tmp_dir)
        cfg_path = tmp / "cfg.txt"
        hdr_path = tmp / "hdr.txt"
        out_path = tmp / "out.bin"

        righe_cfg = [f'request = "{_escape_curl(method)}"']
        if method.upper() == "HEAD":
            righe_cfg.append("nobody")
        if proxy_url:
            righe_cfg.append(f'proxy = "{_escape_curl(proxy_url)}"')
        for k, v in headers.items():
            righe_cfg.append(f'header = "{_escape_curl(k)}: {_escape_curl(v)}"')
        if data is not None:
            body_path = tmp / "body.bin"
            body_path.write_bytes(data)
            righe_cfg.append(f'data-binary = "@{_escape_curl(body_path.as_posix())}"')
        cfg_path.write_text("\n".join(righe_cfg) + "\n", encoding="utf-8")

        timeout_sec = str(max(1, int(round(float(timeout)))))
        cmd = [
            curl_exe,
            "-sS",
            "-L",
            "--max-time",
            timeout_sec,
            "-K",
            str(cfg_path),
            "-D",
            str(hdr_path),
            "-o",
            str(out_path),
            "-w",
            "%{http_code}",
            url,
        ]
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=max(5.0, float(timeout) + 5.0),
            creationflags=CREATE_NO_WINDOW,
        )
        if res.returncode == 35:
            err_tmp = (res.stderr or "").lower()
            if "revocation" in err_tmp or "0x80092012" in err_tmp or "0x80092013" in err_tmp:
                res = subprocess.run(
                    [cmd[0], "--ssl-no-revoke", *cmd[1:]],
                    capture_output=True,
                    text=True,
                    timeout=max(5.0, float(timeout) + 5.0),
                    creationflags=CREATE_NO_WINDOW,
                )
        if res.returncode != 0:
            err = (res.stderr or "").strip() or f"curl.exe terminato con codice {res.returncode}"
            raise urllib.error.URLError(err)

        codice_txt = (res.stdout or "").strip()
        try:
            stato = int(codice_txt[-3:]) if codice_txt else 0
        except ValueError:
            stato = 0

        corpo = out_path.read_bytes() if out_path.exists() else b""
        hdr_msg = _parsa_headers_curl(hdr_path.read_bytes()) if hdr_path.exists() else Message()
        if stato >= 400 or stato == 0:
            codice_err = stato if stato > 0 else 502
            raise urllib.error.HTTPError(
                url,
                codice_err,
                f"HTTP Error {codice_err}",
                hdr_msg,
                io.BytesIO(corpo),
            )
        return stato, hdr_msg, corpo


def apri_url(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    data: bytes | None = None,
    timeout: float = 25,
    proxy_url: str = "",
) -> tuple[int, Message, bytes]:
    """Esegue una richiesta HTTP/HTTPS con fallback SSL sicuro (certifi -> Windows curl Schannel)."""
    hdrs = dict(headers or {})
    try:
        return _apri_con_urllib(url, method, hdrs, data, timeout, proxy_url)
    except urllib.error.HTTPError:
        raise
    except Exception as exc:
        if not url.lower().startswith("https://") or not _e_errore_ssl(exc):
            raise

        try:
            import certifi  # type: ignore

            return _apri_con_urllib(url, method, hdrs, data, timeout, proxy_url, cafile=certifi.where())
        except urllib.error.HTTPError:
            raise
        except Exception as exc_certifi:
            if not _e_errore_ssl(exc_certifi) and not isinstance(exc_certifi, ImportError):
                pass

        if _trova_curl_windows():
            return _apri_con_curl_windows(url, method, hdrs, data, timeout, proxy_url)
        raise exc


def verifica_token_github(
    token: str,
    user_agent: str = "EnneEsseAuto-Setup",
    timeout: float = 10,
) -> tuple[bool, str]:
    """Verifica che il token GitHub sia valido e abbia il permesso push sul repository."""
    tok = (token or "").strip()
    if not tok:
        return False, "Token vuoto."

    url = f"https://api.github.com/repos/{REPO_OWNER}/{REPO_NAME}"
    headers = {
        "Authorization": f"Bearer {tok}",
        "Accept": "application/vnd.github+json",
        "User-Agent": user_agent,
    }
    try:
        _, _, raw = apri_url(url, headers=headers, timeout=timeout)
        d = json.loads(raw.decode("utf-8"))
        perms = d.get("permissions") or {}
        if not perms.get("push"):
            return (
                False,
                "Il token e' valido ma NON ha il permesso di scrittura ('repo' / 'Contents: Read and write').",
            )
        return True, "Token GitHub verificato con successo (lettura e scrittura attive)!"
    except urllib.error.HTTPError as e:
        if e.code == 401:
            return (
                False,
                "GitHub ha rifiutato il codice (Errore 401: Non autorizzato).\n\n"
                "Assicurati di aver incollato il Token generato da GitHub (inizia con 'ghp_' o 'github_pat_')\n"
                "e NON la password del tuo account GitHub!",
            )
        return False, f"Errore HTTP GitHub: {e.code}"
    except Exception as e:
        return False, f"Errore di rete: {e}"
