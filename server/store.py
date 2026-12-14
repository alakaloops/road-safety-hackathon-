"""SQLite store. Every record body is Fernet-encrypted at rest (NFR-05, ASVS)."""
import json
import sqlite3
import threading
from pathlib import Path

from cryptography.fernet import Fernet


def load_key(path):
    """Key lives in a file next to the DB. NOT done: move to a secret manager (PRD 9.1)."""
    p = Path(path)
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(Fernet.generate_key())
    return p.read_bytes()


class Store:
    def __init__(self, db_path=":memory:", key=None):
        self.db = sqlite3.connect(db_path, check_same_thread=False)
        self.lock = threading.RLock()
        self.fernet = Fernet(key or Fernet.generate_key())
        with self.lock:
            self.db.execute("CREATE TABLE IF NOT EXISTS records (tbl TEXT, id TEXT, data BLOB, PRIMARY KEY(tbl, id))")
            self.db.execute("CREATE TABLE IF NOT EXISTS nonces (nonce TEXT PRIMARY KEY, ts REAL)")
            self.db.commit()

    def put(self, tbl, id_, obj):
        blob = self.fernet.encrypt(json.dumps(obj).encode())
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO records VALUES (?,?,?)", (tbl, id_, blob))
            self.db.commit()

    def get(self, tbl, id_):
        with self.lock:
            row = self.db.execute("SELECT data FROM records WHERE tbl=? AND id=?", (tbl, id_)).fetchone()
        return json.loads(self.fernet.decrypt(row[0])) if row else None

    def all(self, tbl):
        with self.lock:
            rows = self.db.execute("SELECT data FROM records WHERE tbl=? ORDER BY rowid", (tbl,)).fetchall()
        return [json.loads(self.fernet.decrypt(r[0])) for r in rows]

    def delete(self, tbl, id_):
        with self.lock:
            self.db.execute("DELETE FROM records WHERE tbl=? AND id=?", (tbl, id_))
            self.db.commit()

    def append(self, tbl, obj):
        with self.lock:
            n = self.db.execute("SELECT COUNT(*) FROM records WHERE tbl=?", (tbl,)).fetchone()[0]
        self.put(tbl, "%09d" % n, obj)

    def use_nonce(self, nonce, ts):
        """Single-use nonces (replay protection). Returns False if already seen."""
        with self.lock:
            try:
                self.db.execute("INSERT INTO nonces VALUES (?,?)", (nonce, ts))
                self.db.commit()
                return True
            except sqlite3.IntegrityError:
                return False

    def purge_nonces(self, older_than_ts):
        with self.lock:
            n = self.db.execute("DELETE FROM nonces WHERE ts < ?", (older_than_ts,)).rowcount
            self.db.commit()
        return n
