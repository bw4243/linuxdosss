import logging
import os
import sys
import sqlite3
import subprocess
import threading
import json
import base64
from pathlib import Path
from typing import Dict, Optional, List, Tuple
import time as _time
import json as _json

import click

try:
    from .structured_logging import get_logger
    log = get_logger(__name__)
except Exception:
    log = logging.getLogger(__name__)

try:
    from .metrics import get_metrics_collector
    _metrics_available = True
except ImportError:
    _metrics_available = False


_cdp_launch_lock = threading.Lock()


def _is_chrome_running() -> bool:
    """Check whether any Chrome/Chromium process is currently running.

    Covers Chrome and Chromium variants across Windows / Linux / macOS.
    """
    chrome_process_names = (
        'chrome.exe',           # Windows
        'chrome',               # Linux (generic)
        'google-chrome',        # Linux (Debian/Ubuntu)
        'google-chrome-stable',
        'chromium',             # Linux (upstream)
        'chromium-browser',     # Linux (Debian/Ubuntu variant)
        'Google Chrome',        # macOS
    )
    try:
        import psutil
        for proc in psutil.process_iter(['name']):
            name = (proc.info.get('name') or '').lower()
            if any(marker.lower() in name for marker in chrome_process_names):
                return True
    except Exception:
        # Fallback path — platform-specific shell probes
        try:
            if sys.platform.startswith('win'):
                result = subprocess.run(
                    ['tasklist'], capture_output=True, text=True, timeout=5
                )
                haystack = result.stdout.lower()
                return any(marker.lower() in haystack for marker in chrome_process_names)
            # POSIX: pgrep returns 0 when at least one match exists
            for marker in ('chrome', 'chromium'):
                if subprocess.run(
                    ['pgrep', '-f', marker],
                    capture_output=True, timeout=5
                ).returncode == 0:
                    return True
        except Exception:
            pass
    return False


def _chrome_executable_candidates() -> List[Path]:
    """Return platform-aware Chrome/Chromium executable paths to probe.

    Ordered from most preferred to least. The caller picks the first one that
    exists on disk. Override via ``CHROME_EXECUTABLE`` (absolute path).
    """
    explicit = os.getenv('CHROME_EXECUTABLE')
    if explicit:
        return [Path(explicit)]

    if sys.platform.startswith('win'):
        return [
            Path(os.getenv('PROGRAMFILES', '')) / 'Google' / 'Chrome' / 'Application' / 'chrome.exe',
            Path(os.getenv('PROGRAMFILES(X86)', '')) / 'Google' / 'Chrome' / 'Application' / 'chrome.exe',
            Path(os.getenv('LOCALAPPDATA', '')) / 'Google' / 'Chrome' / 'Application' / 'chrome.exe',
        ]
    if sys.platform == 'darwin':
        return [
            Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'),
            Path('/Applications/Chromium.app/Contents/MacOS/Chromium'),
            Path.home() / 'Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
        ]
    # Linux and other POSIX
    return [
        Path('/usr/bin/google-chrome'),
        Path('/usr/bin/google-chrome-stable'),
        Path('/usr/bin/chromium-browser'),
        Path('/usr/bin/chromium'),
        Path('/snap/bin/chromium'),
        Path('/opt/google/chrome/chrome'),
    ]


def _find_chrome_paths() -> Optional[tuple[Path, Path]]:
    """Locate Chrome's Cookies database and Local State files.
    
    Returns (cookies_db_path, local_state_path) or None if not found.
    """
    explicit = os.getenv('CHROME_COOKIE_FILE')
    if explicit and Path(explicit).exists():
        parent_dir = Path(explicit).parent.parent.parent  # Network/Cookies -> User Data
        local_state = parent_dir / 'Local State'
        if local_state.exists():
            return Path(explicit), local_state

    # Prefer dedicated profile if configured via environment
    udir_env = os.getenv('CHROME_USER_DATA_DIR')
    prof_env = os.getenv('CHROME_PROFILE_DIR') or os.getenv('CHROME_PROFILE_NAME') or 'Default'
    if udir_env:
        try:
            udir = Path(udir_env).expanduser().resolve()
            cookies_file = udir / prof_env / 'Network' / 'Cookies'
            local_state = udir / 'Local State'
            if local_state.exists():
                return cookies_file, local_state
        except Exception:
            pass

    # Common Chrome paths on Windows
    base_paths = [
        Path(os.getenv('LOCALAPPDATA', '')) / 'Google' / 'Chrome' / 'User Data' / 'Default',
        Path(os.getenv('LOCALAPPDATA', '')) / 'Google' / 'Chrome' / 'User Data' / 'Profile 1',
        Path(os.getenv('APPDATA', '')) / 'Google' / 'Chrome' / 'User Data' / 'Default',
    ]

    for base in base_paths:
        cookies_file = base / 'Network' / 'Cookies'
        local_state = base.parent / 'Local State'
        if cookies_file.exists() and local_state.exists():
            return cookies_file, local_state
    
    return None


def _get_chrome_master_key(local_state_path: Path) -> Optional[bytes]:
    """Extract and decrypt Chrome's master encryption key from Local State.
    
    Chrome 80+ uses AES-GCM encryption with a master key stored in Local State.
    The key is itself encrypted with DPAPI.
    """
    log.info("Attempting to extract Chrome master key from Local State", path=str(local_state_path))
    
    try:
        if not local_state_path.exists():
            log.warning("Local State file not found", path=str(local_state_path))
            return None
            
        with open(local_state_path, 'r', encoding='utf-8') as f:
            local_state = json.load(f)
        
        if 'os_crypt' not in local_state or 'encrypted_key' not in local_state['os_crypt']:
            log.warning("Local State does not contain encrypted_key (old Chrome version?)")
            return None
            
        encrypted_key_b64 = local_state['os_crypt']['encrypted_key']
        encrypted_key = base64.b64decode(encrypted_key_b64)
        
        log.debug("Encrypted key extracted from Local State", length=len(encrypted_key))
        
        # Remove DPAPI prefix (first 5 bytes = "DPAPI")
        if not encrypted_key.startswith(b'DPAPI'):
            log.warning("Encrypted key does not start with DPAPI prefix", prefix=encrypted_key[:5])
            return None
            
        encrypted_key = encrypted_key[5:]
        log.debug("DPAPI prefix removed", remaining_length=len(encrypted_key))
        
        # Decrypt with DPAPI
        try:
            import win32crypt  # type: ignore
            log.debug("Attempting DPAPI decryption with win32crypt")
            decrypted_key = win32crypt.CryptUnprotectData(encrypted_key, None, None, None, 0)[1]
            log.info("Chrome master key decrypted successfully via win32crypt", key_length=len(decrypted_key))
            return decrypted_key
        except ImportError:
            log.debug("win32crypt not available, falling back to ctypes")
            # Fallback to ctypes
            import ctypes
            from ctypes import windll, byref, create_string_buffer
            from ctypes.wintypes import DWORD

            class DATA_BLOB(ctypes.Structure):
                _fields_ = [('cbData', DWORD), ('pbData', ctypes.POINTER(ctypes.c_char))]

            p = create_string_buffer(encrypted_key, len(encrypted_key))
            blob_in = DATA_BLOB(len(encrypted_key), p)
            blob_out = DATA_BLOB()

            if windll.crypt32.CryptUnprotectData(
                byref(blob_in), None, None, None, None, 0, byref(blob_out)
            ):
                result = ctypes.string_at(blob_out.pbData, blob_out.cbData)
                windll.kernel32.LocalFree(blob_out.pbData)
                log.info("Chrome master key decrypted successfully via ctypes", key_length=len(result))
                return result
            else:
                log.error("ctypes DPAPI decryption failed (CryptUnprotectData returned False)")
                
    except Exception as e:
        log.error("Failed to extract Chrome master key", error=str(e), exc_info=True)
    
    return None


def _load_from_browser_cookie3(domain: str) -> Dict[str, str]:
    """Load cookies using browser_cookie3 library (Method 1)."""
    try:
        import browser_cookie3  # type: ignore
    except ImportError:
        log.debug("browser_cookie3 not installed")
        return {}

    cookies: Dict[str, str] = {}
    jars = []

    explicit_cookie = os.getenv('CHROME_COOKIE_FILE')

    # Try Chrome
    try:
        if explicit_cookie and os.path.exists(explicit_cookie):
            jars.append(browser_cookie3.chrome(cookie_file=explicit_cookie, domain_name=domain))
        else:
            jars.append(browser_cookie3.chrome(domain_name=domain))
    except Exception as e:
        log.debug("browser_cookie3.chrome failed", error=str(e))

    # Try Edge
    try:
        jars.append(browser_cookie3.edge(domain_name=domain))
    except Exception as e:
        log.debug("browser_cookie3.edge failed", error=str(e))

    # Extract cookies
    for cj in jars:
        for c in cj:
            d = (getattr(c, 'domain', '') or '')
            if (d.endswith(domain) or d == domain or d == f'.{domain}') and c.name and c.value:
                cookies[c.name] = c.value

    # Record metrics if cookies were successfully retrieved
    if cookies and _metrics_available:
        try:
            collector = get_metrics_collector()
            collector.record_cookie_refresh(success=True, source="browser_cookie3")
        except Exception:
            pass

    return cookies


def _decrypt_chrome_cookie_aes(encrypted_value: bytes, master_key: bytes) -> Optional[str]:
    """Decrypt Chrome cookie using AES-GCM (Chrome 80+).
    
    Format: version (3 bytes) + nonce (12 bytes) + ciphertext + auth_tag (16 bytes)
    Supports v10, v11, v20 and other version prefixes.
    """
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        
        # Check version prefix (must start with 'v' and be 3 bytes)
        if len(encrypted_value) < 15:  # Minimum: 3 (version) + 12 (nonce)
            log.debug("Encrypted value too short for AES-GCM", length=len(encrypted_value))
            return None
            
        version_prefix = encrypted_value[:3]
        if not version_prefix.startswith(b'v'):
            log.debug("Cookie does not use version-prefixed encryption", prefix=version_prefix)
            return None
        
        version_str = version_prefix.decode('utf-8', errors='ignore')
        log.debug("Attempting AES-GCM decryption", version=version_str, encrypted_len=len(encrypted_value))
        
        # Extract components
        nonce = encrypted_value[3:3+12]
        ciphertext = encrypted_value[3+12:]
        
        log.debug("AES-GCM components extracted", nonce_len=len(nonce), ciphertext_len=len(ciphertext))
        
        # Decrypt with AES-GCM
        aesgcm = AESGCM(master_key)
        decrypted = aesgcm.decrypt(nonce, ciphertext, None)
        result = decrypted.decode('utf-8', errors='ignore')
        
        log.info("AES-GCM decryption successful", version=version_str, result_length=len(result))
        return result
        
    except Exception as e:
        log.warning("AES-GCM decryption failed", error=str(e), error_type=type(e).__name__)
        return None


def _decrypt_chrome_cookie_windows(encrypted_value: bytes, master_key: Optional[bytes] = None) -> Optional[str]:
    """Decrypt Chrome cookie using appropriate method based on encryption version.
    
    Chrome <80: DPAPI directly on encrypted_value
    Chrome 80+: AES-GCM with master_key from Local State
    """
    # Log the encryption prefix for debugging
    prefix = encrypted_value[:3] if len(encrypted_value) >= 3 else encrypted_value
    log.debug("Cookie encryption detected", prefix=prefix, has_master_key=bool(master_key), length=len(encrypted_value))
    
    # Try AES-GCM first (Chrome 80+)
    # Support v10, v11, v20 and any other vXX prefix
    if master_key and len(encrypted_value) > 3 and encrypted_value[0:1] == b'v':
        log.debug("Cookie uses version-prefixed encryption, attempting AES-GCM", prefix=prefix)
        result = _decrypt_chrome_cookie_aes(encrypted_value, master_key)
        if result:
            return result
        log.warning("AES-GCM decryption returned None, falling back to DPAPI", prefix=prefix)
    else:
        reason = "no master key" if not master_key else "not version-prefixed"
        log.debug("Skipping AES-GCM decryption", reason=reason, prefix=prefix)
    
    # Fallback to DPAPI (old Chrome or no master key)
    try:
        import win32crypt  # type: ignore
        decrypted = win32crypt.CryptUnprotectData(encrypted_value, None, None, None, 0)
        return decrypted[1].decode('utf-8', errors='ignore')
    except ImportError:
        log.debug("win32crypt not available, trying ctypes fallback")
        # Fallback: ctypes-based DPAPI
        try:
            import ctypes
            from ctypes import windll, byref, create_string_buffer
            from ctypes.wintypes import DWORD

            class DATA_BLOB(ctypes.Structure):
                _fields_ = [('cbData', DWORD), ('pbData', ctypes.POINTER(ctypes.c_char))]

            p = create_string_buffer(encrypted_value, len(encrypted_value))
            blob_in = DATA_BLOB(len(encrypted_value), p)
            blob_out = DATA_BLOB()

            if windll.crypt32.CryptUnprotectData(
                byref(blob_in), None, None, None, None, 0, byref(blob_out)
            ):
                result = ctypes.string_at(blob_out.pbData, blob_out.cbData)
                windll.kernel32.LocalFree(blob_out.pbData)
                return result.decode('utf-8', errors='ignore')
        except Exception as e:
            log.debug("ctypes DPAPI fallback failed", error=str(e))
    except Exception as e:
        log.debug("DPAPI decryption failed", error=str(e))
    return None


def _load_from_chrome_direct(domain: str) -> Dict[str, str]:
    """Load cookies by directly reading Chrome's SQLite database (Method 2)."""
    import tempfile
    import shutil

    paths = _find_chrome_paths()
    if not paths:
        log.warning("Chrome cookie database or Local State not found")
        return {}
    
    cookie_db, local_state_path = paths
    log.info("Found Chrome paths", cookie_db=str(cookie_db), local_state=str(local_state_path))
    
    # Get master key for AES-GCM decryption
    master_key = _get_chrome_master_key(local_state_path)
    if not master_key:
        log.warning("Failed to extract Chrome master key, will try DPAPI fallback for each cookie")
    else:
        log.info("Chrome master key obtained successfully, will use AES-GCM decryption")

    cookies: Dict[str, str] = {}

    # Copy to temp location (Chrome may have it locked)
    with tempfile.NamedTemporaryFile(delete=False, suffix='.db') as tmp:
        tmp_path = tmp.name

    try:
        shutil.copy2(cookie_db, tmp_path)
        conn = sqlite3.connect(tmp_path)
        cursor = conn.cursor()

        # Query cookies for domain
        cursor.execute(
            "SELECT name, encrypted_value, value, host_key FROM cookies WHERE host_key LIKE ?",
            (f'%{domain}',)
        )

        for name, encrypted_value, value, host_key in cursor.fetchall():
            if not name:
                continue

            # Try encrypted value first
            if encrypted_value:
                decrypted = _decrypt_chrome_cookie_windows(encrypted_value, master_key)
                if decrypted:
                    cookies[name] = decrypted
                    continue

            # Fallback to plain value
            if value:
                cookies[name] = value

        conn.close()
        log.info("Direct Chrome SQLite read successful", cookie_count=len(cookies))
        
        # Record metrics if cookies were successfully retrieved
        if cookies and _metrics_available:
            try:
                collector = get_metrics_collector()
                collector.record_cookie_refresh(success=True, source="sqlite")
            except Exception:
                pass

    except Exception as e:
        log.debug("Direct Chrome SQLite read failed", error=str(e), traceback=True)
    finally:
        try:
            os.unlink(tmp_path)
        except Exception:
            pass

    return cookies


def _load_from_browser(domain: str) -> Dict[str, str]:
    """Load cookies for a domain using multiple fallback methods.

    Method 1: browser_cookie3 (easiest, but may fail on Windows)
    Method 2: Direct SQLite read + DPAPI decryption
    Method 3: Prompt user to close Chrome and retry

    Returns a dict of cookie name -> value.
    """
    # Method 1: browser_cookie3
    log.info("Attempting cookie extraction via browser_cookie3...")
    cookies = _load_from_browser_cookie3(domain)
    if cookies:
        log.info("Successfully extracted cookies via browser_cookie3", count=len(cookies))
        return cookies

    # Method 2: Direct SQLite read
    log.info("browser_cookie3 failed, trying direct SQLite read...")
    cookies = _load_from_chrome_direct(domain)
    if cookies:
        log.info("Successfully extracted cookies via direct read", count=len(cookies))
        return cookies

    # Method 3: DevTools (CDP) fallback - read cookies via running Chrome
    try:
        cdp_cookies = _load_from_cdp(domain)
        if cdp_cookies:
            log.info("Successfully extracted cookies via CDP", count=len(cdp_cookies))
            return cdp_cookies
    except Exception as e:
        log.debug("CDP fallback failed", error=str(e))

    # Method 4: Check if Chrome is running and prompt
    if _is_chrome_running():
        log.warning(
            "Cookie extraction failed. Chrome is currently running, which may lock the cookie database. "
            "Please close Chrome and try again, or use manual import: python cookie_import.py --site linuxdo"
        )
    else:
        log.warning(
            "Cookie extraction failed. Please ensure Chrome cookies exist for %s, or use manual import: "
            "python cookie_import.py --site linuxdo", domain
        )

    return {}


def _ensure_websocket_client() -> None:
    try:
        import websocket  # noqa: F401
    except Exception:
        try:
            import subprocess, sys
            subprocess.check_call([sys.executable, "-m", "pip", "install", "websocket-client>=1.6.0"], shell=False)
        except Exception as e:
            raise RuntimeError(f"Failed to install websocket-client: {e}")


def _cdp_connect(ws_url: str):
    _ensure_websocket_client()
    import websocket
    return websocket.create_connection(ws_url, timeout=10)


def _cdp_request(ws, method: str, params: Optional[dict] = None, session_id: Optional[str] = None, msg_id: int = 1) -> Tuple[int, dict]:
    """Send a CDP request and return (msg_id, response_dict)."""
    payload = {"id": msg_id, "method": method}
    if params:
        payload["params"] = params
    if session_id:
        payload["sessionId"] = session_id
    ws.send(_json.dumps(payload))
    # Wait for corresponding response id
    while True:
        resp_txt = ws.recv()
        resp = _json.loads(resp_txt)
        if resp.get("id") == msg_id:
            return msg_id, resp
        # ignore events


def _find_running_cdp(ws_host: str = "127.0.0.1", ws_port: int = 9222) -> Optional[str]:
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://{ws_host}:{ws_port}/json/version", timeout=2) as r:
            data = _json.loads(r.read().decode("utf-8", errors="ignore"))
            return data.get("webSocketDebuggerUrl")
    except Exception:
        return None


def _launch_chrome_with_cdp(user_data_dir: Optional[Path], profile_dir: Optional[str] = None) -> bool:
    """Launch Chrome/Chromium with remote debugging enabled.

    Platform-aware: probes Windows / Linux / macOS install paths (override via
    ``CHROME_EXECUTABLE``). Refuses to spawn a second instance against the
    default live profile, but allows it when ``user_data_dir`` points at a
    dedicated profile tree (the documented CHROME_USER_DATA_DIR workaround).
    Returns True on successful spawn, False otherwise with diagnostics logged.
    """
    # SingletonLock only matters when we try to reuse the live profile. A
    # dedicated CHROME_USER_DATA_DIR is explicitly the safe workaround for
    # running a second DevTools-enabled instance alongside the user's normal
    # browser session.
    dedicated_profile = user_data_dir is not None
    if _is_chrome_running() and not dedicated_profile:
        log.warning(
            "Chrome is already running; refusing to launch a second instance. "
            "Close it (or set CHROME_USER_DATA_DIR to a dedicated profile) and retry.",
            platform=sys.platform,
        )
        return False
    if _is_chrome_running() and dedicated_profile:
        log.info(
            "Chrome is already running, but launching a dedicated CDP instance via CHROME_USER_DATA_DIR",
            platform=sys.platform,
            user_data_dir=str(user_data_dir),
        )

    candidates = _chrome_executable_candidates()
    exe = next((str(p) for p in candidates if p.exists()), None)
    if not exe:
        log.warning(
            "Chrome executable not found for CDP launch",
            platform=sys.platform,
            tried=[str(p) for p in candidates],
        )
        return False

    # Use a different default port when a dedicated user-data-dir is configured to avoid collisions
    default_port = '9223' if os.getenv('CHROME_USER_DATA_DIR') else '9222'
    debug_port = int(os.getenv('CHROME_REMOTE_DEBUGGING_PORT', default_port))
    args = [
        exe,
        f"--remote-debugging-port={debug_port}",
        f"--remote-allow-origins=http://127.0.0.1:{debug_port}",
    ]
    if user_data_dir and user_data_dir.exists():
        args.append(f"--user-data-dir={str(user_data_dir)}")
    # Prefer configured profile
    profile = profile_dir or os.getenv('CHROME_PROFILE_DIR') or os.getenv('CHROME_PROFILE_NAME') or 'Default'
    args.append(f"--profile-directory={profile}")
    try:
        subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        _time.sleep(2.0)
        log.info("Launched Chrome for CDP", executable=exe, port=debug_port, platform=sys.platform)
        return True
    except Exception as e:
        log.warning("Failed to launch Chrome for CDP",
                    executable=exe, platform=sys.platform, error=str(e))
        return False


def _load_from_cdp(domain: str) -> Dict[str, str]:
    """Load cookies via Chrome DevTools Protocol from a running Chrome.

    Tries to connect to localhost:9222, or launches Chrome with that port when Chrome is not running.
    """
    ws_host = os.getenv('CHROME_REMOTE_DEBUGGING_HOST', '127.0.0.1')
    default_port = '9223' if os.getenv('CHROME_USER_DATA_DIR') else '9222'
    ws_port = int(os.getenv('CHROME_REMOTE_DEBUGGING_PORT', default_port))

    # Serialize the endpoint discovery + launch path so concurrent daemon
    # workers don't all decide "CDP is missing" and race into duplicate
    # Chrome launches. Only one caller performs the launch/wait sequence; the
    # next waiter re-checks the endpoint after the lock is released.
    with _cdp_launch_lock:
        # Try to connect first; if unavailable, start a dedicated instance (can run alongside Default)
        ws_url = _find_running_cdp(ws_host, ws_port)
        if not ws_url:
            log.info("CDP endpoint not found, attempting to launch Chrome", host=ws_host, port=ws_port)
            udir_env = os.getenv('CHROME_USER_DATA_DIR')
            prof_env = os.getenv('CHROME_PROFILE_DIR') or os.getenv('CHROME_PROFILE_NAME')
            user_data_dir = Path(udir_env).expanduser().resolve() if udir_env else None
            if user_data_dir and not user_data_dir.exists():
                try:
                    user_data_dir.mkdir(parents=True, exist_ok=True)
                except Exception:
                    pass
            launched = _launch_chrome_with_cdp(user_data_dir, profile_dir=prof_env)
            if not launched:
                log.error("Failed to launch Chrome with CDP. Please check Chrome installation.")
                _print_cdp_troubleshooting("chrome_not_launched")
                return {}

            # Wait for DevTools endpoint to come up
            for _ in range(40):  # ~20s
                ws_url = _find_running_cdp(ws_host, ws_port)
                if ws_url:
                    break
                _time.sleep(0.5)

        if not ws_url:
            log.error("CDP endpoint unavailable after launch attempt", host=ws_host, port=ws_port)
            _print_cdp_troubleshooting("endpoint_unavailable", ws_host, ws_port)
            return {}

    try:
        ws = _cdp_connect(ws_url)
    except Exception as e:
        log.error("Failed to connect to CDP WebSocket", error=str(e), ws_url=ws_url)
        _print_cdp_troubleshooting("connection_refused", ws_host, ws_port)
        return {}
    
    try:
        # Create a target on linux.do
        _, resp1 = _cdp_request(ws, 'Target.createTarget', { 'url': f'https://{domain}/' }, msg_id=1)
        target_id = resp1.get('result', {}).get('targetId')
        if not target_id:
            log.error("Failed to create CDP target", response=resp1)
            return {}
        
        # Attach session
        _, resp2 = _cdp_request(ws, 'Target.attachToTarget', { 'targetId': target_id, 'flatten': True }, msg_id=2)
        session_id = resp2.get('result', {}).get('sessionId')
        if not session_id:
            log.error("Failed to attach to CDP target", response=resp2)
            return {}
        
        # Enable Network domain
        _cdp_request(ws, 'Network.enable', {}, session_id=session_id, msg_id=3)
        cookies: Dict[str, str] = {}
        
        # Poll a few times to allow CF/Turnstile to issue cookies
        for i in range(20):  # ~10s
            # Prefer Storage.getCookies (returns all browser cookies)
            items: List[dict] = []
            try:
                _, rstore = _cdp_request(ws, 'Storage.getCookies', {}, session_id=session_id, msg_id=4)
                items = rstore.get('result', {}).get('cookies', []) or []
            except Exception:
                pass
            if not items:
                # Fallback to Network.getCookies for the URL
                try:
                    _, resp3 = _cdp_request(ws, 'Network.getCookies', { 'urls': [f'https://{domain}/'] }, session_id=session_id, msg_id=5)
                    items = resp3.get('result', {}).get('cookies', []) or []
                except Exception:
                    items = []

            cookies.clear()
            for c in items:
                d = (c.get('domain', '') or '').lstrip('.')
                n = c.get('name')
                v = c.get('value')
                if n and v and (d == domain or d.endswith(domain)):
                    cookies[n] = v
            
            # If we got critical cookies, stop early
            if cookies.get('_t') or cookies.get('cf_clearance'):
                log.info("Retrieved critical cookies via CDP", cookies=list(cookies.keys()), iteration=i+1)
                break
            _time.sleep(0.5)
        
        # Diagnose cookie retrieval results
        if not cookies:
            log.warning("No cookies retrieved via CDP after polling")
            _print_cdp_troubleshooting("no_cookies")
            
            # Record failed attempt
            if _metrics_available:
                try:
                    collector = get_metrics_collector()
                    collector.record_cookie_refresh(success=False, source="cdp")
                except Exception:
                    pass
        elif not cookies.get('_t') and not cookies.get('cf_clearance'):
            log.warning("Retrieved cookies but missing critical ones (_t or cf_clearance)", cookies=list(cookies.keys()))
            _print_cdp_troubleshooting("no_cookies")
            
            # Partial success
            if _metrics_available:
                try:
                    collector = get_metrics_collector()
                    collector.record_cookie_refresh(success=False, source="cdp")
                except Exception:
                    pass
        else:
            # Success - record metrics
            if _metrics_available:
                try:
                    collector = get_metrics_collector()
                    collector.record_cookie_refresh(success=True, source="cdp")
                except Exception:
                    pass
        
        # Clean up: close target
        try:
            _cdp_request(ws, 'Target.closeTarget', { 'targetId': target_id }, msg_id=5)
        except Exception:
            pass
        
        return cookies
    finally:
        try:
            ws.close()
        except Exception:
            pass


def _chrome_not_launched_troubleshooting() -> List[str]:
    """Platform-specific guidance for the chrome_not_launched failure path."""
    header = [
        "❌ Failed to launch Chrome with DevTools support.",
        "",
        "Possible causes:",
        "  1. Chrome/Chromium not installed or not in standard paths",
        "  2. Chrome is already running (can't spawn a second instance on same profile)",
        "  3. Insufficient permissions to launch Chrome",
        "",
    ]
    if sys.platform.startswith('win'):
        steps = [
            "Next steps (Windows):",
            "  • Verify install: C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
            "  • Close all Chrome windows, then retry",
            "  • Or set CHROME_EXECUTABLE=<path to chrome.exe>",
            "  • Try manually: chrome.exe --remote-debugging-port=9222",
        ]
    elif sys.platform == 'darwin':
        steps = [
            "Next steps (macOS):",
            "  • Verify install: /Applications/Google Chrome.app",
            "  • Quit Chrome (⌘Q), then retry",
            "  • Or set CHROME_EXECUTABLE=/Applications/Google\\ Chrome.app/Contents/MacOS/Google\\ Chrome",
        ]
    else:
        steps = [
            "Next steps (Linux):",
            "  • Install: `sudo apt install google-chrome-stable` (or chromium-browser)",
            "  • Close existing Chrome, then retry",
            "  • Or set CHROME_EXECUTABLE=/usr/bin/google-chrome",
            "  • Alternative: run on a host with Chrome and sync cookies from there",
        ]
    steps.append("  • Alternative: manual cookie import via cookie_import.py")
    return header + steps


def _print_cdp_troubleshooting(reason: str, host: str = "127.0.0.1", port: int = 9222) -> None:
    """Print detailed troubleshooting steps based on CDP failure reason."""
    messages = {
        "chrome_not_launched": _chrome_not_launched_troubleshooting(),
        "endpoint_unavailable": [
            f"❌ CDP endpoint unavailable at {host}:{port}",
            "",
            "Possible causes:",
            "  1. Chrome didn't start DevTools on the specified port",
            "  2. Port is already in use by another process",
            "  3. Firewall blocking localhost connections",
            "  4. Chrome crashed during startup",
            "",
            "Next steps:",
            f"  • Check if port {port} is available: netstat -ano | findstr :{port}",
            f"  • Try different port: set CHROME_REMOTE_DEBUGGING_PORT={port + 1}",
            "  • Check Chrome is running: tasklist | findstr chrome",
            f"  • Test endpoint: curl http://{host}:{port}/json/version",
            "  • Check Chrome logs in: %LOCALAPPDATA%\\Google\\Chrome\\User Data\\chrome_debug.log",
        ],
        "no_cookies": [
            "⚠️ Connected to Chrome but no cookies retrieved",
            "",
            "Possible causes:",
            "  1. Not logged in to the target site",
            "  2. Cookies not yet set (Cloudflare challenge not completed)",
            "  3. Only retrieved g_state but missing _t/cf_clearance",
            "",
            "Next steps:",
            "  • Open Chrome and log in to linux.do manually",
            "  • Complete any Cloudflare challenges (click 'I am human')",
            "  • Wait 5-10 seconds for cookies to be set",
            "  • Run sync command again: python -m linuxdo.cli cookie sync-local-chrome",
        ],
        "connection_refused": [
            "❌ Connection refused when connecting to CDP endpoint",
            "",
            "Possible causes:",
            "  1. Chrome DevTools not enabled on the port",
            "  2. Origin restriction (--remote-allow-origins not set)",
            "  3. Different Chrome profile running",
            "",
            "Next steps:",
            "  • Close ALL Chrome windows completely",
            "  • Launch Chrome with: chrome.exe --remote-debugging-port=9222 --remote-allow-origins=*",
            "  • Or set CHROME_USER_DATA_DIR to use dedicated profile",
        ],
    }
    
    lines = messages.get(reason, [f"CDP operation failed: {reason}"])
    log.warning("\n".join(lines))

    # Also print to console for CLI visibility
    click.echo("\n" + "\n".join(lines) + "\n")


def _close_chrome() -> bool:
    """Attempt to gracefully close Chrome processes on Windows.
    
    Returns True if Chrome was running and closed successfully.
    """
    if not _is_chrome_running():
        return False
    
    log.info("Attempting to close Chrome processes...")
    try:
        import psutil
        closed = False
        for proc in psutil.process_iter(['name', 'pid']):
            if 'chrome.exe' in proc.info.get('name', '').lower():
                try:
                    proc.terminate()
                    closed = True
                except Exception as e:
                    log.debug("Failed to terminate Chrome process", pid=proc.info['pid'], error=str(e))
        
        if closed:
            import time
            time.sleep(2)  # Wait for processes to terminate
            log.info("Chrome closed successfully")
            return True
    except ImportError:
        # Fallback: taskkill on Windows
        try:
            result = subprocess.run(
                ['taskkill', '/F', '/IM', 'chrome.exe'],
                capture_output=True,
                text=True,
                timeout=10
            )
            if result.returncode == 0:
                import time
                time.sleep(2)
                log.info("Chrome closed via taskkill")
                return True
        except Exception as e:
            log.debug("taskkill fallback failed", error=str(e))
    
    return False


def sync_linuxdo_cookies(force_close_chrome: bool = False) -> Dict[str, str]:
    """Sync linux.do cookies from local Chrome/Edge into our cookie store.

    Args:
        force_close_chrome: If True, automatically close Chrome before extraction.

    Returns cookie dict that was imported. Intended for developer machines.
    """
    from .cookie_manager import CookieManager

    target_domain = 'linux.do'
    
    # If force close requested, try to close Chrome first
    if force_close_chrome and _is_chrome_running():
        log.info("Force close requested, closing Chrome...")
        _close_chrome()
    
    cookies = _load_from_browser(target_domain)
    if not cookies:
        log.warning("No cookies found for linux.do in local browser profile")
        return {}

    # Keep only important cookies if present
    important = ['_t', '_forum_session', 'cf_clearance']
    selected = {k: v for k, v in cookies.items() if k in important}
    if not selected:
        # Fallback to everything we got
        selected = cookies

    cm = CookieManager()
    # Merge with existing cookies to preserve others
    current = cm.load_cookies()
    current.update(selected)
    cm.save_cookies(current)

    log.info("Synced cookies from local browser", imported=list(selected.keys()))
    return selected
