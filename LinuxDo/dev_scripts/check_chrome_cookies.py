import os
import sqlite3
import shutil
import tempfile
from glob import glob


def check_db(path: str, domain: str = "linux.do") -> int:
    if not os.path.exists(path):
        print(f"DB missing: {path}")
        return 0
    tmp = tempfile.mktemp(suffix=".db")
    try:
        try:
            shutil.copy2(path, tmp)
        except PermissionError:
            print(f"LOCKED (close Chrome): {path}")
            return 0
        except OSError as e:
            print(f"SKIP ({e.__class__.__name__}): {path}")
            return 0

        con = sqlite3.connect(tmp)
        try:
            cur = con.cursor()
            cur.execute("select count(*) from cookies where host_key like ?", (f"%{domain}",))
            cnt = cur.fetchone()[0]
            print(f"{cnt} rows in {path}")
            if cnt:
                for row in cur.execute(
                    "select name, host_key, length(value), length(encrypted_value) from cookies where host_key like ? limit 10",
                    (f"%{domain}",),
                ):
                    print(" ", row)
            return cnt
        finally:
            con.close()
    finally:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except Exception:
            pass


def main():
    chrome_base = os.path.expandvars(r"%LOCALAPPDATA%\\Google\\Chrome\\User Data")
    edge_base = os.path.expandvars(r"%LOCALAPPDATA%\\Microsoft\\Edge\\User Data")
    candidates = []
    for base in [chrome_base, edge_base]:
        for prof in ["Default", "Profile 1", "Profile 2", "Profile 3", "Profile 4"]:
            candidates.append(os.path.join(base, prof, "Network", "Cookies"))
        # also glob everything under each base
        candidates.extend(glob(os.path.join(base, "*", "Network", "Cookies")))
    seen = set()
    total = 0
    for p in candidates:
        if p in seen:
            continue
        seen.add(p)
        total += check_db(p)
    if total == 0:
        print("No linux.do cookies found in any Chrome profile.")


if __name__ == "__main__":
    main()
