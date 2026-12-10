"""Safe online SQLite backup & integrity-check utility for DARBI."""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT_DIR / "darbi_server" / "darbi.db"
DEFAULT_OUT_DIR = ROOT_DIR / "backups"


def create_verified_backup(db_path: Path, out_dir: Path, keep: int = 14) -> Path:
    if not db_path.is_file():
        raise FileNotFoundError(f"Source database does not exist: {db_path}")

    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    dest = out_dir / f"{db_path.stem}_{ts}.sqlite-backup"

    src_conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=15.0)
    dst_conn = sqlite3.connect(str(dest), timeout=15.0)
    try:
        src_conn.backup(dst_conn, pages=256)
        dst_conn.commit()
    finally:
        dst_conn.close()
        src_conn.close()

    verify_conn = sqlite3.connect(str(dest), timeout=15.0)
    try:
        res = verify_conn.execute("PRAGMA integrity_check").fetchone()
        if not res or res[0] != "ok":
            raise RuntimeError(f"Backup integrity check failed for {dest}: {res}")
        fk = verify_conn.execute("PRAGMA foreign_key_check").fetchall()
        if fk:
            raise RuntimeError(f"Backup foreign-key check failed for {dest}: {len(fk)} violations")
    finally:
        verify_conn.close()

    try:
        dest.chmod(0o600)
    except OSError:
        pass
    if keep > 0:
        existing = sorted(
            out_dir.glob(f"{db_path.stem}_*.sqlite-backup"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for stale in existing[keep:]:
            try:
                stale.unlink()
            except OSError:
                pass

    return dest


def main() -> int:
    parser = argparse.ArgumentParser(description="DARBI SQLite online backup & verification tool")
    parser.add_argument("--db", default=os.environ.get("DARBI_DB_PATH") or str(DEFAULT_DB), help="Path to source SQLite DB")
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR), help="Directory to store backups")
    parser.add_argument("--keep", type=int, default=14, help="Number of recent backups to retain (0 disables pruning)")
    args = parser.parse_args()

    backup_file = create_verified_backup(Path(args.db).resolve(), Path(args.out_dir).resolve(), keep=max(0, args.keep))
    size_bytes = backup_file.stat().st_size
    print(f"Verified backup created: {backup_file} ({size_bytes} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
