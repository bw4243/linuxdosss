import json
import os
from pathlib import Path
from typing import Dict, Any, Optional
import logging

from .config import cfg

try:
    from .structured_logging import get_logger
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)


class CookieManager:
    """Manage cookies for maintaining login sessions."""
    
    def __init__(self):
        self.cookie_file = Path(cfg.user_data_dir) / "cookies.json"
        self.cookie_file.parent.mkdir(parents=True, exist_ok=True)
    
    def save_cookies(self, cookies: Dict[str, Any]) -> None:
        """Save cookies to file."""
        try:
            with open(self.cookie_file, 'w', encoding='utf-8') as f:
                json.dump(cookies, f, indent=2, ensure_ascii=False)
            log.info(f"Cookies saved to {self.cookie_file}")
        except Exception as e:
            log.error(f"Failed to save cookies: {e}")
    
    def load_cookies(self) -> Dict[str, Any]:
        """Load cookies from file."""
        try:
            if self.cookie_file.exists():
                with open(self.cookie_file, 'r', encoding='utf-8') as f:
                    cookies = json.load(f)
                log.debug(f"Loaded {len(cookies)} cookies from {self.cookie_file}")
                return cookies
        except Exception as e:
            log.warning(f"Failed to load cookies: {e}")
        
        return {}
    
    def clear_cookies(self) -> None:
        """Clear saved cookies."""
        try:
            if self.cookie_file.exists():
                self.cookie_file.unlink()
                log.info("Cookies cleared")
        except Exception as e:
            log.error(f"Failed to clear cookies: {e}")
    
    def import_cookies_from_browser(self, browser_cookies: str) -> None:
        """Import cookies from browser export format."""
        try:
            # Try to parse as JSON first
            if browser_cookies.strip().startswith('{') or browser_cookies.strip().startswith('['):
                cookies_data = json.loads(browser_cookies)
                
                # Convert to our format if needed
                if isinstance(cookies_data, list):
                    # Netscape/Chrome format
                    cookies = {}
                    for cookie in cookies_data:
                        if isinstance(cookie, dict):
                            name = cookie.get('name') or cookie.get('Name')
                            value = cookie.get('value') or cookie.get('Value')
                            if name and value:
                                cookies[name] = value
                else:
                    cookies = cookies_data
                    
                self.save_cookies(cookies)
                log.info(f"Imported {len(cookies)} cookies from browser")
                
            else:
                # Try to parse as Netscape format
                cookies = {}
                for line in browser_cookies.strip().split('\n'):
                    if line.startswith('#') or not line.strip():
                        continue
                    parts = line.split('\t')
                    if len(parts) >= 7:
                        name = parts[5]
                        value = parts[6]
                        cookies[name] = value
                
                if cookies:
                    self.save_cookies(cookies)
                    log.info(f"Imported {len(cookies)} cookies from Netscape format")
                else:
                    log.error("No valid cookies found in the provided data")
                    
        except Exception as e:
            log.error(f"Failed to import cookies: {e}")
    
    def export_cookies_for_browser(self) -> Optional[str]:
        """Export cookies in a format suitable for browser import."""
        try:
            cookies = self.load_cookies()
            if not cookies:
                return None
                
            # Export as JSON format
            return json.dumps(cookies, indent=2, ensure_ascii=False)
            
        except Exception as e:
            log.error(f"Failed to export cookies: {e}")
            return None
    
    def get_cookie_summary(self) -> Dict[str, Any]:
        """Get a summary of current cookies."""
        cookies = self.load_cookies()
        
        summary = {
            'total_cookies': len(cookies),
            'has_auth_cookies': False,
            'cookie_names': list(cookies.keys()),
            'file_exists': self.cookie_file.exists(),
            'file_path': str(self.cookie_file)
        }
        
        # Check for common authentication cookies
        auth_cookies = ['_t', 'discourse_logged_in', '__discourse_proxy', 'session', 'auth_token']
        summary['has_auth_cookies'] = any(cookie in cookies for cookie in auth_cookies)
        
        return summary