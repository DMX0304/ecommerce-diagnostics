"""服务端访问验证和单实例调用配额。"""
import hmac
import os
import sqlite3
import time
from pathlib import Path

DB_PATH = Path(os.environ.get('DIAGNOSTIC_LIMIT_DB', '/tmp/ecommerce_diagnostic_limits.sqlite3' if os.name != 'nt' else os.path.join(os.environ.get('TEMP', '.'), 'ecommerce_diagnostic_limits.sqlite3')))
WINDOW_SECONDS = 24 * 60 * 60
MAX_DAILY_REQUESTS = 20
ATTEMPT_WINDOW = 15 * 60
MAX_ATTEMPTS = 10

def authorize_and_reserve(access_code, db_path=None, now=None):
    """先检查配置，再验证访问码并原子预留调用次数；错误时默认拒绝。"""
    expected = os.environ.get('DIAGNOSTIC_ACCESS_CODE', '')
    key = os.environ.get('DEEPSEEK_API_KEY', '')
    if not expected or not key or len(expected) != 4 or not expected.isascii() or not expected.isdigit():
        return False, 'AI 功能尚未安全配置，请使用规则报告。'
    now = time.time() if now is None else now
    try:
        with sqlite3.connect(str(db_path or DB_PATH), timeout=5, isolation_level=None) as conn:
            conn.execute('CREATE TABLE IF NOT EXISTS events (kind TEXT NOT NULL, happened REAL NOT NULL)')
            conn.execute('BEGIN IMMEDIATE')
            conn.execute('DELETE FROM events WHERE happened < ?', (now - WINDOW_SECONDS,))
            recent = conn.execute("SELECT COUNT(*) FROM events WHERE kind='attempt' AND happened >= ?", (now - ATTEMPT_WINDOW,)).fetchone()[0]
            if recent >= MAX_ATTEMPTS:
                conn.commit()
                return False, '尝试次数过多，请稍后再试。'
            valid = hmac.compare_digest(str(access_code).encode('utf-8'), expected.encode('utf-8'))
            if not valid:
                conn.execute("INSERT INTO events VALUES ('attempt', ?)", (now,))
                conn.commit()
                return False, '访问码不正确。'
            used = conn.execute("SELECT COUNT(*) FROM events WHERE kind='request' AND happened >= ?", (now - WINDOW_SECONDS,)).fetchone()[0]
            if used >= MAX_DAILY_REQUESTS:
                conn.commit()
                return False, 'AI 调用次数已达上限，请稍后再试。'
            conn.execute("INSERT INTO events VALUES ('request', ?)", (now,))
            conn.commit()
            return True, ''
    except sqlite3.Error:
        return False, '无法验证访问权限，请稍后再试。'
