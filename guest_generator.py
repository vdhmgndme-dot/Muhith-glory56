# -*- coding: utf-8 -*-
"""
MSG — Non-Active & Fast Guest Account Generator
Integrated from the MSG web system.
Default: 4 accounts, MSG prefix, Non-Active mode.
"""

import hmac
import hashlib
import requests
import string
import random
import json
import time
import os
import re
import sys
import uuid
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, Optional, List, Any, Tuple
from urllib.parse import quote

from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad
import urllib3

# Keep HTTPS certificate validation enabled for account and token traffic.

# ==================== CONFIG ====================
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
ACCOUNTS_FILE = os.path.join(CURRENT_DIR, "accounts.json")


class Config:
    ACCOUNTS_FILE = ACCOUNTS_FILE
    API_HEX_KEY = "2ee44819e9b4598845141067b281621874d0d5d7af9d8f7e00c1e54715b7d1e3"
    API_SECRET_KEY = "2ee44819e9b4598845141067b281621874d0d5d7af9d8f7e00c1e54715b7d1e3"

    AES_KEY = bytes([89, 103, 38, 116, 99, 37, 68, 69, 117, 104, 54, 37, 90, 99, 94, 56])
    AES_IV = bytes([54, 111, 121, 90, 68, 114, 50, 50, 69, 51, 121, 99, 104, 106, 77, 37])

    CLIENT_SECRET = "2ee44819e9b4598845141067b281621874d0d5d7af9d8f7e00c1e54715b7d1e3"
    APP_ID = 100067
    RELEASE_VER = "OB56"
    GAME_VERSION = "1.135.1"
    REMOTE_VERSION = "1.135.6"
    # The 1.135.1 release has multiple published build codes; override if the installed variant differs.
    GAME_VERSION_CODE = os.environ.get("MSG_FREEFIRE_GAME_VERSION_CODE", "2019121489")
    UNITY_VERSION = "2018.4.12f1"

    URL_GUEST_REGISTER = "https://100067.connect.garena.com/api/v2/oauth/guest:register"
    URL_TOKEN_GRANT = "https://100067.connect.garena.com/api/v2/oauth/guest/token:grant"
    URL_MAJOR_LOGIN = "https://loginbp.ppmainecoonghj.com/MajorLogin"
    URL_MAJOR_REGISTER = "https://loginbp.ppmainecoonghj.com/MajorRegister"
    URL_NEWBIE_CHOICE = "https://loginbp.ppmainecoonghj.com/ChooseNewbieChoice"
    URL_GETLOGIN_IND = "https://client.ind.freefiremobile.com/GetLoginData"

    REGION_LANG = {
        "BD": "bn", "IND": "hi", "PK": "ur", "SG": "en", "ID": "id",
        "ME": "ar", "CIS": "ru", "TH": "th", "EU": "en", "US": "en",
        "SAC": "es", "LK": "en", "VN": "vi", "BR": "pt", "NA": "en"
    }

    BRAND = "MSG"
    PASSWORD_PREFIX = "MSG"
    NICK_PREFIX = "MSG"


# Regional IP pools for authentic MajorLogin registration
REGIONAL_IPS = {
    "BD": ["103.145.210.140", "103.191.178.178", "103.191.179.228", "103.205.180.12", "103.108.144.50"],
    "IND": ["103.212.144.10", "49.36.128.45", "106.51.72.18", "117.211.89.20"],
    "ME": ["178.130.120.15", "82.167.12.33", "212.100.220.14"],
    "SG": ["103.252.112.5", "118.189.15.22", "165.225.112.44"],
    "ID": ["103.10.66.12", "180.252.88.19", "114.124.200.55"],
    "PK": ["110.37.224.15", "182.185.120.25"],
}

REGIONAL_AREAS = {
    "BD": [("Dhaka", "A"), ("Chittagong", "B"), ("Rajshahi", "C"), ("Sylhet", "E"), ("Khulna", "D")],
    "IND": [("Mumbai", "A"), ("Delhi", "B"), ("Bangalore", "C"), ("Kolkata", "D")],
    "ME": [("Riyadh", "A"), ("Dubai", "B"), ("Jeddah", "C"), ("Cairo", "D")],
    "SG": [("Singapore", "A")],
    "ID": [("Jakarta", "A"), ("Surabaya", "B"), ("Bandung", "C")],
    "PK": [("Karachi", "A"), ("Lahore", "B"), ("Islamabad", "C")],
}

DEVICES = [
    ("Asus ASUS_AI2501_B", "Android OS 12 / API-31 (SP1A.210812.016.C2)", "Adreno (TM) 640", "OpenGL ES 3.2"),
    ("Redmi Note 12 Pro", "Android OS 13 / API-33 (TP1A.220624.014)", "Adreno (TM) 618", "OpenGL ES 3.2"),
    ("Samsung SM-M135F", "Android OS 13 / API-33 (TP1A.220624.014)", "Mali-G68", "OpenGL ES 3.2"),
    ("Realme RMX3630", "Android OS 12 / API-31 (SP1A.210812.016)", "Adreno (TM) 610", "OpenGL ES 3.2"),
    ("Vivo V2149", "Android OS 13 / API-33 (TP1A.220624.014)", "Adreno (TM) 642L", "OpenGL ES 3.2"),
    ("OnePlus CPH2411", "Android OS 13 / API-33 (TP1A.220624.014)", "Adreno (TM) 730", "OpenGL ES 3.2"),
    ("Poco M4 Pro 5G", "Android OS 12 / API-31 (SP1A.210812.016)", "Mali-G57 MC2", "OpenGL ES 3.2"),
]

USER_AGENTS = [
    f"GarenaMSDK/4.0.44(Redmi Note 12 Pro;Android 13;bn;BD;app {Config.GAME_VERSION} {Config.GAME_VERSION_CODE};)",
    f"GarenaMSDK/4.0.44(Samsung SM-M135F;Android 13;bn;BD;app {Config.GAME_VERSION} {Config.GAME_VERSION_CODE};)",
    f"GarenaMSDK/4.0.44(Realme RMX3630;Android 12;bn;BD;app {Config.GAME_VERSION} {Config.GAME_VERSION_CODE};)",
    f"GarenaMSDK/4.0.44(Vivo V2149;Android 13;en;BD;app {Config.GAME_VERSION} {Config.GAME_VERSION_CODE};)",
    f"GarenaMSDK/4.0.44(OnePlus CPH2411;Android 13;en;BD;app {Config.GAME_VERSION} {Config.GAME_VERSION_CODE};)",
]

FIELD_22 = bytes.fromhex(
    "47475245010101006d020000b260ee08e1f86b4c57f9c70f86bba26ed5d1436bcf52e142db3249d905eded757764991ca31a8373cdd26eab"
    "91b80f3f1f6f262f4f10b895d7b6937ddba30a27197453890e9da49373f736c679b8254e2f8e1623e91084a5fdd5374fe478ff99e010834553fddeb"
    "0bec4018d142e49df9bb236675b67e852f92a43586f7a7d4d0d7a197a1d4da32714dab4d069ad53214e2c33b3877420a12459738c4c619cbd815fa8"
    "78bbd104776bb3e1ac7818d5397b04a666ac57f682763ff2df31bc2f846ddc7904f3dce1bda0c4b01f9698e9166f98c84f92640abe3f6317834a42e"
    "5c12573b46842c1a6ea8fe6ca9c006dca48a2087e1f983dfb5692771e4a0b15b337ad669b1d08b40862b176bace5331b49a767375b1a8469012aa70"
    "a67b55fe71b72478201d0b3ac7269c064c960361e92ee7ba8a42cc6b582bf9b965fb388fa9172ad44c4b073ac23c02080a6bcd106b691ffdf4c7cf7"
    "1e42f2063fcf196e9bddc5e85be1fe5048eb1b31b460efbb46d76195eef9904c4cba326f2e17ff51fec17dd965aa06dadd4ab07d6966e4a7c38e8af"
    "d66dfde56c872bb87516a8f7313c797e4d80e5ad4a5f7afad95c1e0449254adae052e71a3fb98399f93ab30848e0d23252dd45e6fd41bc5fa7303df"
    "b846a8fd713a0032a0b0ae96dfba1bbe41d20abd8099e2cb7fccc329d25bd153029139ef05d090a5093ea557693c0a8d491395b8a23ca844b3887dd"
    "5dfc29ac06f4b9be87883a793211b973465e2644c4f5de02b8ab01571401203fc2740423826858cc6da0194c195d27aac4ec4b9d23d506c1501d064"
    "40aca3fc180926d75d4a004d3dff21eb4ea1e8c86e6c9627248eff953e1d192d5c8efc006a7e512388ef2ebdb72ee3ad42d719f28e8f994e12ebf4c"
    "79f2ffe3abd7408ccd2236a7b89b2606247a732c10c4"
)
KEYSTREAM = bytes([0x30,0x30,0x30,0x32,0x30,0x31,0x37,0x30,0x30,0x30,0x30,0x30,0x32,0x30,0x31,0x37,0x30,0x30,0x30,0x30,0x30,0x32,0x30,0x31,0x37,0x30,0x30,0x30,0x30,0x30,0x32,0x30])

_VERSION_CONFIG_CACHE: Dict[str, Tuple[str, str, str, str, str]] = {}
_VERCFG_SIGN_CACHE: Dict[str, str] = {}
DEFAULT_VERCFG_SIGN = "1.ca0297f5195a4bdf"


def now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def encode_varint(n: int) -> bytes:
    if n < 0:
        return b""
    res = bytearray()
    while True:
        towrite = n & 0x7F
        n >>= 7
        if n:
            res.append(towrite | 0x80)
        else:
            res.append(towrite)
            break
    return bytes(res)


def decode_varint(data: bytes, offset: int) -> Tuple[Optional[int], int]:
    result = 0
    shift = 0
    while offset < len(data):
        b = data[offset]
        offset += 1
        result |= (b & 0x7F) << shift
        if not (b & 0x80):
            return result, offset
        shift += 7
        if shift > 64:
            return None, offset
    return None, offset


def decode_protobuf_dict(data: bytes) -> dict:
    result: Dict[str, Any] = {}
    offset = 0
    while offset < len(data):
        tag, offset = decode_varint(data, offset)
        if tag is None:
            break
        wire_type = tag & 0x07
        field_num = str(tag >> 3)
        if wire_type == 0:
            val, offset = decode_varint(data, offset)
            result[field_num] = {"type": "int", "data": val}
        elif wire_type == 2:
            length, offset = decode_varint(data, offset)
            if length is None or offset + length > len(data):
                break
            val_bytes = data[offset:offset + length]
            offset += length
            try:
                result[field_num] = {"type": "str", "data": val_bytes.decode("utf-8")}
            except Exception:
                result[field_num] = {"type": "bytes", "data": val_bytes}
        else:
            break
    return result


def create_proto(fields: Dict[Any, Any]) -> bytes:
    buf = bytearray()
    for fn in sorted(int(k) for k in fields.keys()):
        value = fields[fn] if fn in fields else fields.get(str(fn))
        if value is None:
            continue
        if isinstance(value, bool):
            buf.extend(encode_varint((fn << 3) | 0))
            buf.extend(encode_varint(int(value)))
        elif isinstance(value, int):
            buf.extend(encode_varint((fn << 3) | 0))
            buf.extend(encode_varint(value))
        elif isinstance(value, str):
            enc = value.encode("utf-8")
            buf.extend(encode_varint((fn << 3) | 2))
            buf.extend(encode_varint(len(enc)))
            buf.extend(enc)
        elif isinstance(value, (bytes, bytearray)):
            buf.extend(encode_varint((fn << 3) | 2))
            buf.extend(encode_varint(len(value)))
            buf.extend(value)
        elif isinstance(value, dict):
            sub = create_proto(value)
            buf.extend(encode_varint((fn << 3) | 2))
            buf.extend(encode_varint(len(sub)))
            buf.extend(sub)
    return bytes(buf)

_FIELD_102_BYTES = create_proto({8: 3602980918476556118})
DEVICES_FILE = os.path.join(CURRENT_DIR, "devices.json")

def _save_device_entry(uid_key: str, device_id: str, client_ip: str, dev_tuple: Optional[Tuple[str, str, str, str]] = None) -> None:
    model, sys_sw, gpu_r, gpu_v = dev_tuple or random.choice(DEVICES)
    brand = model.split()[0] if model else "Xiaomi"
    try:
        devs = {}
        if os.path.exists(DEVICES_FILE):
            with open(DEVICES_FILE, "r", encoding="utf-8") as f:
                d = json.load(f)
                if isinstance(d, dict):
                    devs = d
        devs[str(uid_key)] = {
            "unique_device_id": device_id,
            "client_ip": client_ip,
            "brand": brand,
            "model": model,
            "gpu_renderer": gpu_r,
            "gpu_version": gpu_v,
            "system_software": sys_sw,
        }
        tmp = DEVICES_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(devs, f, indent=2)
        os.replace(tmp, DEVICES_FILE)
    except Exception:
        pass


def generate_random_name(prefix: str = "MSG") -> str:
    # Keep generated nicknames short and prevent control/format characters.
    clean_pfx = re.sub(r"[^A-Za-z0-9_]", "", str(prefix or "MSG").strip())[:12] or "MSG"
    sup = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
    suffix = "".join(str(random.randint(0, 9)) for _ in range(7)).translate(sup)
    return f"{clean_pfx}{suffix}"


def generate_password() -> str:
    return hashlib.sha256((str(uuid.uuid4()) + str(time.time())).encode()).hexdigest().upper()


def fetch_version_config(region: str = "BD", session: Optional[requests.Session] = None) -> Tuple[str, str, str, str, str]:
    reg = region.upper()
    if reg in _VERSION_CONFIG_CACHE:
        return _VERSION_CONFIG_CACHE[reg]

    app_version = Config.GAME_VERSION
    lang = Config.REGION_LANG.get(reg, "en")
    url = (
        f"https://version.ggwhitehawk.com/live/ver.php?version={app_version}"
        f"&lang={lang}&device=android&channel=android&appstore=googleplay"
        f"&region={reg}&whitelist_version=1.3.0&whitelist_sp_version=1.0.0"
    )
    s = session or requests.Session()
    res = (Config.RELEASE_VER, Config.REMOTE_VERSION, "https://loginbp.ppmainecoonghj.com/", "https://ffmconnect.ppmainecoonghj.com", app_version)
    try:
        r = s.get(url, timeout=5, verify=True)
        if r.status_code == 200:
            j = r.json()
            server_url = j.get("server_url") or "https://loginbp.ppmainecoonghj.com/"
            remote_version = j.get("remote_version") or Config.REMOTE_VERSION
            latest_release = j.get("latest_release_version") or Config.RELEASE_VER
            gops = [u.strip() for u in j.get("gop_url", "").split(";") if u.strip()]
            gop_1 = gops[0] if gops else "https://ffmconnect.ppmainecoonghj.com"
            if j.get("vercfg_sign"):
                _VERCFG_SIGN_CACHE[reg] = str(j["vercfg_sign"])
            res = (latest_release, remote_version, server_url, gop_1, app_version)
    except Exception:
        pass

    _VERSION_CONFIG_CACHE[reg] = res
    return res


_REAL_CLIENT_PROFILE = {
    8:  "Android OS 15 / API-35 (AP3A.240617.008/T.R4T2.24e2a71-650ec)",
    9:  "Handheld",
    10: "airtel now cirkle",
    12: 1666,
    13: 750,
    14: "360",
    15: "ARM64 FP ASIMD AES | 2000 | 8",
    16: 7723,
    17: "Mali-G52 MC2",
    18: "OpenGL ES 3.2 v1.r49p1-03bet0.19498e0ae1d5dac223383c39a2e58f04",
    24: "Handheld",
    25: "realme RMX3710",
    26: "BD",
    41: "airtel now cirkle",
    57: "7428b253defc164018c604a1ebbfebdf",
    60: 225554,
    61: 155321,
    62: 733,
    63: 673,
    64: 155845,
    65: 225554,
    66: 155845,
    67: 225554,
    74: "/data/app/ln8dFa29BUuPBtG4A-WwXQ==/com.dts.freefireth-tXx7bnxvKbykwJzwnEHs2Q==/lib/arm64",
    77: "b8e0cd5e295eee42f5860d3c86e483dd|/data/app/ln8dFa29BUuPBtG4A-WwXQ==/com.dts.freefireth-tXx7bnxvKbykwJzwnEHs2Q==/base.apk",
    90: "Mymensingh",
    91: "H",
    94: "KqsHT+PFj/2sTPjf+unI9C5rnnStUzOFVqOADw9TI8tgL2bTnmzrBM/dEzyqy4BtAVua+w9mgLRIMrjXa67/qXm0pz5uQWsxC6sd8Um7OmMNHRmy",
    96: '{"cur_rate":[60,45,90],"support_etc2":false}',
    104: 52972,
    105: 1,
    106: "https://dl-bs.ggpolarbear.com/live/ABHotUpdates/|https://core-bs.ggpolarbear.com/live/ABHotUpdates/|ac2c27398b1d5d95a4b6b6e04fa94066",
    107: "1.7808b26c4b1c200c",
}

def build_login_and_data_payloads(
    access_token: str, open_id: str, platform: Any, game_version: str,
    lang_code: str = "en", region: str = "BD", client_ip: Optional[str] = None,
    device_id: Optional[str] = None, device_profile: Optional[Dict[str, Any]] = None
) -> Tuple[bytes, bytes]:
    device_id = device_id or f"Google|{uuid.uuid4()}"
    plat_str = str(platform)
    plat_int = int(platform) if str(platform).isdigit() else 4
    now_str_val = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    reg_upper = region.upper()
    if not client_ip or client_ip == "direct":
        ip_pool = REGIONAL_IPS.get(reg_upper, REGIONAL_IPS["BD"])
        client_ip = random.choice(ip_pool)

    major_login = dict(_REAL_CLIENT_PROFILE)
    area_city, area_state = random.choice(REGIONAL_AREAS.get(reg_upper, REGIONAL_AREAS["BD"]))
    major_login[90] = area_city
    major_login[91] = area_state
    major_login[107] = _VERCFG_SIGN_CACHE.get(reg_upper, DEFAULT_VERCFG_SIGN)
    if isinstance(device_profile, dict):
        if device_profile.get("system_software"): major_login[8] = str(device_profile["system_software"])
        if device_profile.get("gpu_renderer"): major_login[17] = str(device_profile["gpu_renderer"])
        if device_profile.get("gpu_version"): major_login[18] = str(device_profile["gpu_version"])
        if device_profile.get("model"): major_login[25] = str(device_profile["model"])
    major_login.update({
        3:   now_str_val,
        4:   "free fire",
        5:   1 if plat_str in ("1", "4") else plat_int,
        7:   str(game_version),
        11:  "WIFI",
        19:  device_id,
        20:  client_ip,
        21:  lang_code,
        22:  str(open_id),
        23:  plat_str,
        29:  str(access_token),
        30:  1,
        42:  "WIFI",
        73:  2,
        76:  1,
        78:  3,
        79:  2,
        81:  "64",
        83:  Config.GAME_VERSION_CODE,
        85:  3,
        86:  "OpenGLES2",
        87:  8191,
        88:  plat_int,
        92:  9754,
        93:  "android",
        95:  111207,
        97:  1,
        98:  1,
        99:  plat_str,
        100: plat_str,
        102: bytes.fromhex("4455414f055f5f0336"),
    })

    get_login_data = dict(major_login)
    get_login_data[99] = "0"
    get_login_data[103] = 1

    cipher1 = AES.new(Config.AES_KEY, AES.MODE_CBC, Config.AES_IV)
    enc_ml = cipher1.encrypt(pad(create_proto(major_login), AES.block_size))

    cipher2 = AES.new(Config.AES_KEY, AES.MODE_CBC, Config.AES_IV)
    enc_ld = cipher2.encrypt(pad(create_proto(get_login_data), AES.block_size))

    return enc_ml, enc_ld


class GarenaClient:
    def __init__(self, session: Optional[requests.Session] = None):
        self.session = session or requests.Session()
        self.last_error = "No upstream response"

    def register_account(self, password: str, gop_url: str, app_version: str, retries: int = 3, release_version: Optional[str] = None) -> Optional[int]:
        url = Config.URL_GUEST_REGISTER
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": random.choice(USER_AGENTS),
            "X-GA-SV": str(int(time.time())),
            "ReleaseVersion": release_version or Config.RELEASE_VER,
        }
        body = {
            "password": password,
            "app_id": Config.APP_ID,
            "client_type": 2,
            "source": 2,
        }
        data_str = json.dumps(body, separators=(",", ":"))
        sig = hmac.new(Config.API_SECRET_KEY.encode(), data_str.encode(), hashlib.sha256).hexdigest()
        headers["Authorization"] = f"Signature {sig}"

        for _ in range(retries):
            try:
                resp = self.session.post(url, headers=headers, data=data_str, verify=True, timeout=6)
                if resp.status_code == 200:
                    rj = resp.json()
                    uid = rj.get("data", {}).get("uid") or rj.get("uid")
                    if uid:
                        return int(uid)
                    self.last_error = "registration response did not include a UID"
                else:
                    self.last_error = f"registration HTTP {resp.status_code}"
            except Exception as exc:
                self.last_error = f"registration network/TLS error ({type(exc).__name__})"
                time.sleep(0.1)
        return None

    def grant_token(self, uid: int, password: str, gop_url: str, app_version: str, retries: int = 3, release_version: Optional[str] = None) -> Optional[Dict[str, Any]]:
        url = Config.URL_TOKEN_GRANT
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": random.choice(USER_AGENTS),
            "X-GA-SV": str(int(time.time())),
            "ReleaseVersion": release_version or Config.RELEASE_VER,
        }
        body = {
            "uid": uid,
            "password": password,
            "client_id": Config.APP_ID,
            "client_secret": Config.CLIENT_SECRET,
            "client_type": 2,
            "response_type": "token",
        }
        for _ in range(retries):
            try:
                resp = self.session.post(url, headers=headers, json=body, verify=True, timeout=6)
                if resp.status_code == 200:
                    rj = resp.json()
                    data = rj.get("data", {})
                    if "open_id" in data and "access_token" in data:
                        return data
                    self.last_error = "token response missing required fields"
                else:
                    self.last_error = f"token grant HTTP {resp.status_code}"
            except Exception as exc:
                self.last_error = f"token grant network/TLS error ({type(exc).__name__})"
                time.sleep(0.1)
        return None

    def major_register(self, release_v: str, access_token: str, open_id: str, name: str, game_version: str, login_url: str, lang: str = "en") -> bool:
        url = f"{login_url.rstrip('/')}/MajorRegister"
        field14 = bytes(ord(c) ^ KEYSTREAM[i % 32] for i, c in enumerate(open_id))
        fields = {
            1: name,
            2: access_token,
            3: open_id,
            5: 102000007,
            6: 4,
            7: 1,
            13: 1,
            14: field14,
            15: lang,
            16: 2,
            20: game_version,
            21: 1,
            22: FIELD_22,
        }
        proto = create_proto(fields)
        cipher = AES.new(Config.AES_KEY, AES.MODE_CBC, Config.AES_IV)
        payload = cipher.encrypt(pad(proto, AES.block_size))

        hdrs = {
            "Accept": "*/*",
            "Accept-Encoding": "deflate, gzip",
            "Authorization": "Bearer ",
            "Content-Type": "application/x-www-form-urlencoded",
            "ReleaseVersion": str(release_v),
            "User-Agent": f"UnityPlayer/{Config.UNITY_VERSION} (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
            "X-GA": "v1 1",
            "X-GA-SV": str(int(time.time())),
            "X-Unity-Version": Config.UNITY_VERSION,
        }
        for _ in range(2):
            try:
                resp = self.session.post(url, headers=hdrs, data=payload, verify=True, timeout=8)
                if resp.status_code == 200:
                    return True
                self.last_error = f"major register HTTP {resp.status_code}"
            except Exception as exc:
                self.last_error = f"major register network/TLS error ({type(exc).__name__})"
                time.sleep(0.1)
        return False

    def major_login(self, payload: bytes, login_url: str, release_version: str, retries: int = 3) -> Optional[Dict[str, Any]]:
        url = f"{login_url.rstrip('/')}/MajorLogin"
        hdrs = {
            "Host": "loginbp.ppmainecoonghj.com",
            "Accept": "*/*",
            "Accept-Encoding": "deflate, gzip",
            "Authorization": "Bearer ",
            "Content-Type": "application/x-www-form-urlencoded",
            "ReleaseVersion": release_version,
            "User-Agent": f"UnityPlayer/{Config.UNITY_VERSION} (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
            "X-GA": "v1 1",
            "X-GA-SV": str(int(time.time())),
            "X-Unity-Version": Config.UNITY_VERSION,
        }
        for _ in range(retries):
            try:
                resp = self.session.post(url, headers=hdrs, data=payload, verify=True, timeout=8)
                if resp.status_code != 200:
                    self.last_error = f"major login HTTP {resp.status_code}"
                    continue
                if len(resp.content) < 40:
                    self.last_error = "major login HTTP 200 with a short response"
                    continue
                if b"Protection Bypass" in resp.content or b"account banned" in resp.content.lower():
                    return None
                best = None
                best_score = -1
                best_off = 0
                for offset in [0, 64, 48, 32, 80, 16, 128, 8, 96, 60, 56, 40, 24, 20, 12, 4]:
                    if offset >= len(resp.content):
                        continue
                    cb = resp.content[offset:]
                    cand = decode_protobuf_dict(cb)
                    if not cand:
                        continue
                    keys = set(cand.keys())
                    has_jwt = ("8" in keys) or (8 in keys)
                    has_url = ("10" in keys) or (10 in keys)
                    score = len(cand) + (100 if has_jwt else 0) + (50 if has_url else 0)
                    if score > best_score:
                        best = cand
                        best_score = score
                        best_off = offset
                    if has_jwt and has_url:
                        break
                if best and (("8" in best) or (8 in best)):
                    best["__RAW_HEX__"] = resp.content.hex()
                    best["__OFFSET__"] = best_off
                    return best
                self.last_error = "major login response could not be decoded"
            except Exception as exc:
                self.last_error = f"major login network/TLS error ({type(exc).__name__})"
                time.sleep(0.05)
        return None

    def choose_region(self, region: str, jwt_token: str, login_url: str, release_version: str) -> bool:
        region_code = region.upper()
        url = f"{login_url.rstrip('/')}/ChooseRegion"
        proto = create_proto({1: region_code})
        cipher = AES.new(Config.AES_KEY, AES.MODE_CBC, Config.AES_IV)
        payload = cipher.encrypt(pad(proto, AES.block_size))
        hdrs = {
            "Accept-Encoding": "gzip",
            "Authorization": f"Bearer {jwt_token}",
            "Connection": "Keep-Alive",
            "Content-Type": "application/x-www-form-urlencoded",
            "ReleaseVersion": release_version,
            "User-Agent": f"UnityPlayer/{Config.UNITY_VERSION} (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
            "X-GA": "v1 1",
            "X-GA-SV": str(int(time.time())),
            "X-Unity-Version": Config.UNITY_VERSION,
        }
        try:
            r = self.session.post(url, data=payload, headers=hdrs, verify=True, timeout=6)
            return r.status_code == 200
        except Exception:
            return False

    def choose_newbie_choice(self, access_token: str, jwt_token: str, login_url: str, release_version: str) -> bool:
        auth_token = jwt_token or access_token
        proto = create_proto({1: 1, 2: 1, 3: 1})
        cipher = AES.new(Config.AES_KEY, AES.MODE_CBC, Config.AES_IV)
        payload = cipher.encrypt(pad(proto, AES.block_size))
        url = f"{login_url.rstrip('/')}/ChooseNewbieChoice"
        hdrs = {
            "User-Agent": f"UnityPlayer/{Config.UNITY_VERSION} (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
            "Accept": "*/*",
            "Accept-Encoding": "deflate, gzip",
            "Authorization": f"Bearer {auth_token}",
            "X-GA": "v1 1",
            "X-GA-SV": str(int(time.time())),
            "ReleaseVersion": str(release_version),
            "Content-Type": "application/x-www-form-urlencoded",
            "X-Unity-Version": Config.UNITY_VERSION,
        }
        try:
            r = self.session.post(url, headers=hdrs, data=payload, verify=True, timeout=6)
            return r.status_code == 200
        except Exception:
            return False

    def get_login_data(self, payload: bytes, jwt_token: str, server_url: str, release_version: str) -> Optional[Dict[str, Any]]:
        url = f"{server_url.rstrip('/')}/GetLoginData"
        hdrs = {
            "Accept": "*/*",
            "Accept-Encoding": "deflate, gzip",
            "Authorization": f"Bearer {jwt_token}",
            "Content-Type": "application/x-www-form-urlencoded",
            "ReleaseVersion": str(release_version),
            "User-Agent": f"UnityPlayer/{Config.UNITY_VERSION} (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
            "X-GA": "v1 1",
            "X-GA-SV": str(int(time.time())),
            "X-Unity-Version": Config.UNITY_VERSION,
            "X-EP-Counter": "1",
        }
        try:
            resp = self.session.post(url, headers=hdrs, data=payload, verify=True, timeout=10)
            if resp.status_code != 200 or len(resp.content) < 50:
                return None
            for off in [0, 64, 48, 32, 16, 8, 4]:
                if off >= len(resp.content):
                    continue
                cand = decode_protobuf_dict(resp.content[off:])
                if cand and ("6" in cand or 6 in cand or "7" in cand or 7 in cand):
                    return cand
            return None
        except Exception:
            return None


def _save_account_record(data: Dict[str, Any], output_filename: Optional[str] = None):
    filename = os.path.abspath(output_filename or Config.ACCOUNTS_FILE)
    folder = os.path.dirname(filename)
    os.makedirs(folder, exist_ok=True)
    existing = []
    if os.path.exists(filename):
        try:
            with open(filename, "r", encoding="utf-8") as f:
                content = json.load(f)
            if isinstance(content, list):
                existing = content
        except (OSError, json.JSONDecodeError):
            existing = []
    if any(str(acc.get("uid")) == str(data.get("uid")) for acc in existing if isinstance(acc, dict)):
        return
    existing.append(data)
    import tempfile
    fd, temp_name = tempfile.mkstemp(prefix=".accounts-", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(existing, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(temp_name, 0o600)
        os.replace(temp_name, filename)
        os.chmod(filename, 0o600)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


class AccountGenerator:
    last_error = "No generation attempt has run"

    @classmethod
    def create_one(
        cls,
        region: str = "BD",
        prefix: str = "MSG",
        session: Optional[requests.Session] = None,
        custom_password: Optional[str] = None,
        output_filename: Optional[str] = None,
        active_mode: bool = True,
    ) -> Optional[Dict[str, Any]]:
        """
        Creates one Free Fire Guest account.
        Defaults to Active mode (active_mode=True) for full OB56 in-game initialization.
        """
        region = str(region or "BD").strip().upper()
        if region not in Config.REGION_LANG:
            return None
        prefix = re.sub(r"[^A-Za-z0-9_]", "", str(prefix or "MSG").strip())[:12] or "MSG"
        api = GarenaClient(session)

        def _gd(rj, k):
            if not rj:
                return None
            v = rj.get(str(k))
            if isinstance(v, dict) and "data" in v:
                return v["data"]
            if k in rj and not isinstance(rj[k], dict):
                return rj[k]
            if isinstance(v, dict):
                return v.get("data")
            return None

        release_v, game_version, login_url, gop_url, app_version = fetch_version_config(region, api.session)
        lang = Config.REGION_LANG.get(region.upper(), "en")

        _stage = "guest registration"
        for _attempt in range(3):
            try:
                password = custom_password or generate_password()

                # 1. Guest Registration
                _stage = "guest registration"
                uid = api.register_account(password, gop_url, app_version, release_version=release_v)
                if not uid:
                    cls.last_error = api.last_error
                    continue

                # 2. Token Grant
                _stage = "token grant"
                tok = api.grant_token(uid, password, gop_url, app_version, release_version=release_v)
                if not tok:
                    cls.last_error = api.last_error
                    continue

                open_id = tok["open_id"]
                access_token = tok["access_token"]
                platform = tok.get("platform", 4)
                client_ip = random.choice(REGIONAL_IPS.get(region.upper(), REGIONAL_IPS["BD"]))
                device_id = f"Google|{uuid.uuid4()}"
                dev_tuple = random.choice(DEVICES)
                dev_prof = {
                    "model": dev_tuple[0],
                    "system_software": dev_tuple[1],
                    "gpu_renderer": dev_tuple[2],
                    "gpu_version": dev_tuple[3],
                }
                _save_device_entry(uid, device_id, client_ip, dev_tuple=dev_tuple)
                _save_device_entry(open_id, device_id, client_ip, dev_tuple=dev_tuple)

                # 3. Payloads & MajorRegister
                major_payload, login_payload = build_login_and_data_payloads(
                    access_token, open_id, platform, game_version, lang, region, client_ip, device_id=device_id, device_profile=dev_prof
                )

                nick = generate_random_name(prefix)
                _stage = "major register"
                mreg_ok = api.major_register(release_v, access_token, open_id, nick, game_version, login_url, lang)
                if not mreg_ok:
                    cls.last_error = api.last_error
                    continue

                # 4. MajorLogin
                res_json = None
                _stage = "major login"
                for _login_att in range(3):
                    mp, lp = build_login_and_data_payloads(
                        access_token, open_id, platform, game_version, lang, region, client_ip, device_id=device_id, device_profile=dev_prof
                    )
                    res_json = api.major_login(mp, login_url, release_v)
                    if res_json and (("8" in res_json) or (8 in res_json)):
                        major_payload = mp
                        login_payload = lp
                        break
                    time.sleep(0.05)

                if not res_json:
                    cls.last_error = api.last_error
                    continue

                jwt_token = _gd(res_json, 8)
                server_url_raw = _gd(res_json, 10)
                account_id = _gd(res_json, 1)

                if not jwt_token:
                    cls.last_error = "major login response missing token"
                    continue

                # Region selection if server_url not yet returned
                if not server_url_raw:
                    api.choose_region(region, jwt_token, login_url, release_v)
                    time.sleep(0.05)
                    for _login_att2 in range(3):
                        mp2, lp2 = build_login_and_data_payloads(
                            access_token, open_id, platform, game_version, lang, region, client_ip, device_id=device_id, device_profile=dev_prof
                        )
                        res_json2 = api.major_login(mp2, login_url, release_v)
                        if res_json2 and (("10" in res_json2) or (10 in res_json2)):
                            res_json = res_json2
                            login_payload = lp2
                            break
                        time.sleep(0.05)

                    jwt_token = _gd(res_json, 8) or jwt_token
                    server_url_raw = _gd(res_json, 10)
                    account_id = _gd(res_json, 1) or account_id

                if not server_url_raw:
                    cls.last_error = "major login did not provide a game server URL"
                    continue

                server_time = _gd(res_json, 21)
                aes_ak = _gd(res_json, 22)
                iv_i = _gd(res_json, 23)
                if "__RAW_HEX__" in res_json and "__OFFSET__" in res_json:
                    try:
                        _raw = bytes.fromhex(res_json["__RAW_HEX__"])[int(res_json["__OFFSET__"]):]
                        _off = 0
                        _rf = {}
                        while _off < len(_raw):
                            _tag, _off = decode_varint(_raw, _off)
                            if _tag is None: break
                            _fn, _wt = _tag >> 3, _tag & 7
                            if _wt == 0: _, _off = decode_varint(_raw, _off)
                            elif _wt == 2:
                                _ln, _off = decode_varint(_raw, _off)
                                if _ln is None or _off + _ln > len(_raw): break
                                _rf[_fn] = _raw[_off:_off + _ln]; _off += _ln
                            elif _wt == 1: _off += 8
                            elif _wt == 5: _off += 4
                            else: break
                        if isinstance(_rf.get(22), (bytes, bytearray)) and len(_rf[22]) == 16:
                            aes_ak = _rf[22]
                        if isinstance(_rf.get(23), (bytes, bytearray)) and len(_rf[23]) == 16:
                            iv_i = _rf[23]
                    except Exception:
                        pass
                ak_hex = (aes_ak.hex() if isinstance(aes_ak, (bytes, bytearray)) else (str(aes_ak).encode("latin1").hex() if isinstance(aes_ak, str) and len(aes_ak) == 16 else (str(aes_ak) if aes_ak else "")))
                iv_hex = (iv_i.hex() if isinstance(iv_i, (bytes, bytearray)) else (str(iv_i).encode("latin1").hex() if isinstance(iv_i, str) and len(iv_i) == 16 else (str(iv_i) if iv_i else "")))
                st_val = int(server_time) if (server_time and str(server_time).isdigit()) else int(time.time())

                level = 1
                exp = 0
                func_addrs = "202.81.106.94:39699"
                info_addrs = "202.81.106.13:39801"

                if active_mode:
                    # In-Game Activation Handshake (GetLoginData)
                    try:
                        ld_data = api.get_login_data(login_payload, jwt_token, server_url_raw, release_v)
                        if ld_data:
                            def _gf(f, d=None):
                                v = ld_data.get(str(f), {}).get("data")
                                return v if v is not None else d
                            level = int(_gf(6, 2) or 2)
                            exp = int(_gf(7, 48) or 48)
                            nick = _gf(4, nick) or nick
                            func_addrs = _gf(14, func_addrs) or func_addrs
                            info_addrs = _gf(32, info_addrs) or info_addrs
                            acc_id_ld = _gf(1)
                            if acc_id_ld:
                                account_id = acc_id_ld
                        else:
                            level = 2
                            exp = 48
                    except Exception:
                        level = 2
                        exp = 48

                    # Newbie Choice Handshake
                    try:
                        api.choose_newbie_choice(access_token, jwt_token, login_url, release_v)
                    except Exception:
                        pass

                    record = {
                        "uid": str(uid),
                        "password": password,
                        "account_id": str(account_id or ""),
                        "name": nick,
                        "region": region.upper(),
                        "date_created": now_str(),
                        "jwt_token": jwt_token,
                        "server_url": server_url_raw,
                        "functional_addrs": func_addrs,
                        "informational_addrs": info_addrs,
                        "access_token": access_token,
                        "server_time": st_val,
                        "aes_ak": ak_hex,
                        "iv_i": iv_hex,
                        "activation": True,
                        "activated": True,
                        "status": "ACTIVE",
                        "password_source": "custom" if custom_password else "generated",
                        "level": level,
                        "exp": exp,
                        "bio": None,
                        "bio_status": False,
                    }
                else:
                    record = {
                        "uid": str(uid),
                        "password": password,
                        "account_id": str(account_id or ""),
                        "name": nick,
                        "region": region.upper(),
                        "date_created": now_str(),
                        "jwt_token": jwt_token,
                        "server_url": server_url_raw,
                        "functional_addrs": "202.81.106.94:39699",
                        "informational_addrs": "202.81.106.13:39801",
                        "access_token": access_token,
                        "server_time": st_val,
                        "aes_ak": ak_hex,
                        "iv_i": iv_hex,
                        "activation": False,
                        "activated": False,
                        "status": "NON-ACTIVE",
                        "password_source": "custom" if custom_password else "generated",
                        "level": 1,
                        "exp": 0,
                        "bio": None,
                        "bio_status": False,
                    }

                _save_account_record(record, output_filename)
                return record

            except Exception as exc:
                cls.last_error = f"{_stage}: unexpected {type(exc).__name__}"
                print(f"[MSG generator] attempt failed ({cls.last_error})")
                time.sleep(0.1)

        return None

    @classmethod
    def generate_batch(
        cls,
        count: int = 4,
        region: str = "BD",
        prefix: str = "MSG",
        active_mode: bool = True,
        callback=None,
    ) -> List[Dict[str, Any]]:
        """
        Generate multiple accounts (Default: 4 accounts, MSG prefix, Active mode).
        """
        if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= 4:
            raise ValueError("count must be an integer from 1 to 4")
        region = str(region or "BD").strip().upper()
        if region not in Config.REGION_LANG:
            raise ValueError("unsupported region")
        prefix = re.sub(r"[^A-Za-z0-9_]", "", str(prefix or "MSG").strip())[:12] or "MSG"
        results: List[Dict[str, Any]] = []
        if callback:
            mode_label = "Active" if active_mode else "Non-Active"
            callback(f"🚀 Initializing MSG {mode_label} Guest Generation ({count} accounts, Region: {region})...")

        for idx in range(1, count + 1):
            if callback:
                callback(f"⌛ [Account {idx}/{count}] Generating guest credentials ({prefix}_)...")
            acc = cls.create_one(region=region, prefix=prefix, active_mode=active_mode)
            if acc:
                results.append(acc)
                if callback:
                    callback(f"✅ [Account {idx}/{count}] Created: {acc.get('name')} | UID: {acc.get('uid')} | Status: {acc.get('status')}")
            else:
                if callback:
                    callback(f"⚠️ [Account {idx}/{count}] Generation failed, retrying...")
                retry_acc = cls.create_one(region=region, prefix=prefix, active_mode=active_mode)
                if retry_acc:
                    results.append(retry_acc)
                    if callback:
                        callback(f"✅ [Account {idx}/{count}] Created: {retry_acc.get('name')} | UID: {retry_acc.get('uid')}")
                elif callback:
                    callback(f"❌ [Account {idx}/{count}] Failed: {cls.last_error}")

        if callback:
            callback(f"🎉 Generated {len(results)}/{count} MSG accounts successfully.")
        return results


if __name__ == "__main__":
    print("=" * 60)
    print("  MSG — GUEST ACCOUNT GENERATOR")
    print("=" * 60)
    def _print_cb(msg):
        print(f"[*] {msg}")
    res = AccountGenerator.generate_batch(count=4, region="BD", prefix="MSG", callback=_print_cb)
    print(f"\nCompleted! Generated {len(res)} accounts.")
    for r in res:
        print(f"UID: {r['uid']} | Password: {r['password']} | Name: {r['name']}")
