#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Dalily lookup engine — extracted from the user's Telegram bot code
(workspace/user/files/app.py). Telegram parts removed; this module only
does the number/name searches against the Dalily-style PHP backends.

Modes:
  - "number": search by phone number (national part + dial code)
  - "name":   search by name, paged with offset
"""

from __future__ import annotations

import base64
import json
import re
import sys
import time

try:
    import requests
except ImportError:  # pragma: no cover
    print("Run first: pip install -r requirements.txt", file=sys.stderr)
    raise

APP_TAG = "alward_kailgnumberbook"

SERVICES = {
    "YE": {
        "number": ("https://newdalily.com/number99/", "zico123456122313"),
        "name": ("https://newdalily.com/number99/", "zico123456122313"),
    },
    "SA": {
        "number": ("https://saudi.a4best.com/kas_api113141/", "seeed23456122313"),
        "name": ("https://saudi2.a4best.com/number_scriptnew12223/", "werdd23456122313"),
    },
    "OM": {
        "number": ("https://a4best.com/omennumber/", "jaber23456122313"),
        "name": ("https://a4best.com/omennumber/", "jaber23456122313"),
    },
    "DEFAULT": {
        "number": ("https://b3tops.com/numbersscen2111113/", "jaber23456122313"),
        "name": ("https://b3tops.com/numbersscen2111113/", "jaber23456122313"),
    },
}

PATHS = {
    "YE": {"number": "searchnumberdapp2.php", "name": "searchnameyemenyyy.php"},
    "SA": {"number": "searchnumberkasapppsz20old.php", "name": "searchnamesuidiiz20v2.php"},
    "OM": {"number": "searchnumberallnewss12.php", "name": "searchnameallappnewss2.php"},
    "DEFAULT": {"number": "searchnumberallnew10.php", "name": "searchnameallapp.php"},
}

DIAL_TO_ISO = {
    "966": "SA", "967": "YE", "968": "OM", "971": "AE", "965": "KW", "974": "QA",
    "973": "BH", "962": "JO", "964": "IQ", "961": "LB", "963": "SY", "970": "PS",
    "20": "EG", "212": "MA", "213": "DZ", "216": "TN", "218": "LY", "249": "SD",
    "222": "MR", "91": "IN", "92": "PK", "90": "TR", "1": "US", "44": "GB",
}

COUNTRY_NAMES = {
    "SA": "السعودية", "YE": "اليمن", "OM": "عُمان", "AE": "الإمارات",
    "KW": "الكويت", "QA": "قطر", "BH": "البحرين", "JO": "الأردن",
    "IQ": "العراق", "SY": "سوريا", "LB": "لبنان", "PS": "فلسطين",
    "EG": "مصر", "MA": "المغرب", "DZ": "الجزائر", "TN": "تونس",
    "LY": "ليبيا", "SD": "السودان", "MR": "موريتانيا", "TR": "تركيا",
    "IN": "الهند", "PK": "باكستان", "US": "أمريكا", "GB": "بريطانيا",
}

USER_AGENT = "Dalvik/2.1.0 (Linux; U; Android 13; SM-A536B Build/TP1A.220624.014)"

FALLBACK_AGENTS = [
    "Dalvik/2.1.0 (Linux; U; Android 12; SM-G991B Build/SP1A.210812.016)",
    "Mozilla/5.0 (Linux; Android 13; SM-A536B) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36",
]

_BACKEND = None
try:
    from Crypto.Cipher import AES as _AES
    _BACKEND = "pycryptodome"
except Exception:
    try:
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        _BACKEND = "cryptography"
    except Exception:
        _BACKEND = None

try:
    import phonenumbers as _pn
except Exception:
    _pn = None

try:
    from curl_cffi import requests as _curl_requests
except Exception:
    _curl_requests = None

PAGE_SIZE = 40
REQUEST_TIMEOUT = 60

SESSION = requests.Session()


def _pad(data: bytes) -> bytes:
    n = 16 - (len(data) % 16)
    return data + bytes([n]) * n


def _unpad(data: bytes) -> bytes:
    n = data[-1]
    if n < 1 or n > 16 or data[-n:] != bytes([n]) * n:
        raise ValueError("bad padding")
    return data[:-n]


def encrypt_value(value: str, key: str) -> str:
    if _BACKEND is None:
        raise RuntimeError("No crypto library. Run: pip install pycryptodome")
    key_b = key.encode("utf-8")
    iv = key[:16].encode("utf-8")
    raw = _pad(value.encode("utf-8"))
    if _BACKEND == "pycryptodome":
        out = _AES.new(key_b, _AES.MODE_CBC, iv).encrypt(raw)
    else:
        enc = Cipher(algorithms.AES(key_b), modes.CBC(iv)).encryptor()
        out = enc.update(raw) + enc.finalize()
    return base64.b64encode(out).decode("ascii")


def decrypt_value(cipher_b64: str, key: str) -> str:
    key_b = key.encode("utf-8")
    iv = key[:16].encode("utf-8")
    raw = base64.b64decode(cipher_b64)
    if _BACKEND == "pycryptodome":
        out = _AES.new(key_b, _AES.MODE_CBC, iv).decrypt(raw)
    else:
        dec = Cipher(algorithms.AES(key_b), modes.CBC(iv)).decryptor()
        out = dec.update(raw) + dec.finalize()
    return _unpad(out).decode("utf-8", errors="replace")


def pick_service(dial_code: str) -> str:
    if dial_code == "967":
        return "YE"
    if dial_code == "966":
        return "SA"
    if dial_code == "968":
        return "OM"
    return "DEFAULT"


def build_url(mode: str, value: str, dial_code: str, iso2: str,
              offset: int = 0, host_override: str | None = None) -> str:
    service = pick_service(dial_code)
    base, key = SERVICES[service][mode]
    if host_override:
        base = host_override if host_override.endswith("/") else host_override + "/"
    path = PATHS[service][mode]
    enc = encrypt_value(value, key)

    if mode == "number":
        url = f"{base}{path}?number={enc}"
        if service == "OM":
            url += "&ccs=968&code=OM"
        elif service == "DEFAULT":
            url += f"&ccs={dial_code}&code={iso2}"
        url += f"&app={APP_TAG}"
        return url

    url = f"{base}{path}?name={enc}&offset={offset}"
    url += f"&app={APP_TAG}"
    return url


def normalize_number(raw: str, country: str | None):
    text = raw.strip()
    cc_hint = "".join(ch for ch in (country or "") if ch.isdigit())

    if _pn is not None:
        candidate = None
        digits = "".join(ch for ch in text if ch.isdigit())
        if text.startswith("+"):
            candidate = "+" + digits
        elif text.startswith("00"):
            candidate = "+" + digits[2:]
        elif cc_hint:
            candidate = "+" + digits.lstrip("0")
        if candidate:
            try:
                num = _pn.parse(candidate, None)
                if _pn.is_valid_number(num):
                    dial = str(num.country_code)
                    national = str(num.national_number)
                    return national, dial, DIAL_TO_ISO.get(dial, "")
            except Exception:
                pass

    digits = "".join(ch for ch in text if ch.isdigit())
    dial = cc_hint
    body = digits
    international = text.startswith("+") or text.startswith("00")
    if text.startswith("00"):
        body = digits[2:]
    if international:
        dial = ""
        for length in (3, 2, 1):
            if body[:length] in DIAL_TO_ISO:
                dial = body[:length]
                break
        if dial:
            body = body[len(dial):]
    national = body.lstrip("0")
    if not dial:
        dial = cc_hint
    return national, dial, DIAL_TO_ISO.get(dial, "")


_AR_DIACRITICS = re.compile(r"[\u064B-\u0652\u0670\u0640]")


def clean_name(name: str, hide_words: set[str] | None = None) -> str:
    if not name:
        return ""
    tokens = re.split(r"\s+", name.strip())
    out = []
    for token in tokens:
        key = _AR_DIACRITICS.sub("", token)
        key = (key.replace("\u0623", "\u0627").replace("\u0625", "\u0627")
                  .replace("\u0622", "\u0627").replace("\u0649", "\u0627")
                  .lower().strip())
        if hide_words and key in hide_words:
            out.append(" " * len(token))
        else:
            out.append(token)
    return " ".join(out).strip()


class LookupError(Exception):
    pass


def _title(html: str) -> str:
    match = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
    if match:
        return re.sub(r"\s+", " ", match.group(1)).strip()[:120]
    return ""


def fetch(url: str, timeout: int = 60, user_agent: str | None = None,
          debug: bool = False) -> str:
    agents = [user_agent] if user_agent else [USER_AGENT] + FALLBACK_AGENTS
    last_error = ""

    for ua in agents:
        headers = {
            "User-Agent": ua,
            "Accept": "*/*",
            "Accept-Language": "ar,en;q=0.9",
            "Connection": "keep-alive",
        }
        if debug:
            print(f"  [net] User-Agent: {ua}", file=sys.stderr)
        try:
            resp = SESSION.get(url, headers=headers, timeout=timeout)
        except Exception as exc:
            raise LookupError(
                f"Server did not answer within {timeout}s ({type(exc).__name__}).")

        if resp.status_code == 200:
            return resp.content.decode("utf-8", errors="replace")

        body = resp.text or ""
        title = _title(body)
        if resp.status_code in (403, 503):
            last_error = f"HTTP {resp.status_code} — {title or body[:120].strip()}"
            continue
        raise LookupError(f"HTTP {resp.status_code}: {title or body[:200]}")

    if _curl_requests is not None:
        if debug:
            print("  [net] curl_cffi (impersonate=chrome)", file=sys.stderr)
        try:
            resp = _curl_requests.get(url, impersonate="chrome", timeout=timeout)
            if resp.status_code == 200:
                return resp.content.decode("utf-8", errors="replace")
            last_error = f"HTTP {resp.status_code} — {_title(resp.text)}"
        except Exception as exc:
            last_error = f"curl_cffi: {exc}"

    raise LookupError(f"Server blocks the request: {last_error}")


def _loads_lenient(text: str):
    text = (text or "").strip()
    if not text:
        raise ValueError("empty")
    try:
        return json.loads(text)
    except Exception:
        pass
    import ast
    try:
        value = ast.literal_eval(text)
        if isinstance(value, (dict, list, str)):
            return value
    except Exception:
        pass
    raise ValueError("unparseable")


def parse_response(text: str):
    raw = (text or "").strip()
    if not raw:
        raise LookupError("Empty response from server")

    try:
        data = _loads_lenient(raw)
    except ValueError:
        first, last = raw.find("["), raw.rfind("]")
        if first != -1 and last > first:
            try:
                data = {"info": json.loads(raw[first:last + 1])}
            except Exception:
                raise LookupError(f"Could not read response: {raw[:200]}")
        else:
            raise LookupError(f"Could not read response: {raw[:200]}")

    info = None
    if isinstance(data, dict):
        lowered = {str(k).lower(): v for k, v in data.items()}
        info = lowered.get("info")
    elif isinstance(data, list):
        info = data
    if info is None:
        raise LookupError(f"No info field in response: {raw[:200]}")

    if isinstance(info, str):
        info = info.strip()
        if not info:
            return []
        try:
            info = _loads_lenient(info)
        except ValueError:
            raise LookupError(f"info field unreadable: {info[:200]}")

    if isinstance(info, dict):
        info = [info]
    if not isinstance(info, list):
        return []
    return [row for row in info if isinstance(row, dict)]


def get_field(row: dict, *names):
    lowered = {str(k).lower(): v for k, v in row.items()}
    for name in names:
        if name.lower() in lowered:
            return lowered[name.lower()]
    return None


def full_number(number: str, dial_hint: str = ""):
    raw = "".join(ch for ch in str(number or "") if ch.isdigit() or ch == "+")
    if not raw:
        return "", ""

    if raw.startswith("+"):
        raw = raw[1:]
        for length in (3, 2, 1):
            if raw[:length] in DIAL_TO_ISO:
                return "+" + raw, DIAL_TO_ISO[raw[:length]]
        return "+" + raw, ""

    if raw.startswith("00"):
        body = raw[2:]
        for length in (3, 2, 1):
            if body[:length] in DIAL_TO_ISO:
                return "+" + body, DIAL_TO_ISO[body[:length]]
        return "+" + body, ""

    if dial_hint and raw.startswith(dial_hint):
        return "+" + raw, DIAL_TO_ISO.get(dial_hint, "")

    if raw.startswith("0"):
        national = raw.lstrip("0")
        return ("+" + dial_hint + national if dial_hint else national,
                DIAL_TO_ISO.get(dial_hint, ""))

    if len(raw) >= 11:
        for length in (3, 2, 1):
            if raw[:length] in DIAL_TO_ISO:
                return "+" + raw, DIAL_TO_ISO[raw[:length]]

    return ("+" + dial_hint + raw if dial_hint else raw,
            DIAL_TO_ISO.get(dial_hint, ""))


def country_label(iso2: str, dial_hint: str = "") -> str:
    if not iso2:
        iso2 = DIAL_TO_ISO.get(dial_hint, "")
    if not iso2:
        return "غير محددة"
    return COUNTRY_NAMES.get(iso2, iso2)


def group_results(rows, dial: str):
    entries: list[dict] = []
    seen = set()

    for row in rows:
        name = clean_name(str(get_field(row, "name", "Name") or "").strip())
        if not name:
            continue
        raw_number = get_field(row, "number", "Number", "phone", "Phone",
                               "mobile", "Mobile", "msisdn")
        raw_number = "" if raw_number is None else str(raw_number).strip()
        number, iso = full_number(raw_number, dial) if raw_number else ("", "")
        country = country_label(iso, dial)

        key = (name, number)
        if key in seen:
            continue
        seen.add(key)
        entries.append({"number": number, "country": country, "names": [name]})

    return entries


def run_search(mode: str, value: str, dial: str, iso2: str, offset: int = 0):
    url = build_url(mode, value, dial, iso2, offset=offset)
    text = fetch(url, timeout=REQUEST_TIMEOUT)
    rows = parse_response(text)
    entries = group_results(rows, dial)
    has_more = len(rows) >= PAGE_SIZE
    return entries, has_more, len(rows)


# ---- API-friendly wrappers ----

def search_number(number_raw: str, country: str | None = None):
    """Search by number. country is the dial code, e.g. '967' (default)."""
    dial_hint = "".join(ch for ch in (country or "967") if ch.isdigit()) or "967"
    value, dial, iso2 = normalize_number(number_raw, dial_hint)
    dial = dial or dial_hint
    iso2 = iso2 or DIAL_TO_ISO.get(dial, "")
    if not value:
        raise LookupError("Invalid number")
    entries, has_more, total = run_search("number", value, dial, iso2)
    return {
        "number": f"+{dial}{value}",
        "country": dial,
        "country_name": country_label(iso2, dial),
        "entries": entries,
        "has_more": has_more,
        "total": total,
    }


def search_name(name: str, country: str | None = None, offset: int = 0):
    """Search by name. country is the dial code, e.g. '967' (default)."""
    dial = "".join(ch for ch in (country or "967") if ch.isdigit()) or "967"
    name = (name or "").strip()
    if not name:
        raise LookupError("Name required")
    iso2 = DIAL_TO_ISO.get(dial, "")
    entries, has_more, total = run_search("name", name, dial, iso2, offset=offset)
    return {
        "name": name,
        "country": dial,
        "country_name": country_label(iso2, dial),
        "offset": offset,
        "entries": entries,
        "has_more": has_more,
        "total": total,
    }
