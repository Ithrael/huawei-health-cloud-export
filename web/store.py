"""MySQL account storage and short, fenced transactions for the public Web service."""
from contextlib import contextmanager
import hashlib
import hmac
import json
import os
from pathlib import Path
import queue
import secrets
import ssl
import threading
import time

from service import WebError


def digest(value):
    return hashlib.sha256(value.encode()).digest()


def production_store():
    import pymysql

    password = Path(os.environ['HH_DB_PASSWORD_FILE']).read_text().rstrip('\r\n')
    encryption_key = bytes.fromhex(Path(os.environ['HH_SESSION_KEY_FILE']).read_text().strip())
    if not password or len(encryption_key) != 32:
        raise ValueError('Missing database password or invalid session encryption key')
    socket_path = os.environ.get('HH_DB_SOCKET')
    settings = dict(user=os.environ['HH_DB_USER'], password=password, database=os.environ['HH_DB_NAME'],
                    cursorclass=pymysql.cursors.DictCursor, charset='utf8mb4', binary_prefix=True,
                    connect_timeout=4, read_timeout=5, write_timeout=5, autocommit=False,
                    init_command='SET SESSION innodb_lock_wait_timeout = 3')
    if socket_path:
        settings.update(unix_socket=socket_path)
    else:
        settings.update(host=os.environ['HH_DB_HOST'], port=int(os.environ.get('HH_DB_PORT', '3306')))
        tls = os.environ.get('HH_DB_TLS', 'required')
        if tls == 'disabled':
            settings['ssl_disabled'] = True
        elif tls == 'required':
            context = ssl.create_default_context(cafile=os.environ.get('HH_DB_CA_FILE'))
            context.minimum_version = ssl.TLSVersion.TLSv1_2
            settings['ssl'] = context
        else:
            raise ValueError('HH_DB_TLS must be required or disabled')

    pool_size = int(os.environ.get('HH_DB_POOL', '12'))
    if not 1 <= pool_size <= 64:
        raise ValueError('HH_DB_POOL must be 1–64')
    return MySQLStore(lambda: pymysql.connect(**settings), encryption_key, pool_size=pool_size)


class MySQLStore:
    def __init__(self, connect, key, pool_size=12):
        import pymysql
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        self.mysql = pymysql
        self.connect = connect
        self.key = key
        self.cipher = AESGCM(key)
        self.slots = threading.BoundedSemaphore(pool_size)
        self.pool = queue.LifoQueue()

    @contextmanager
    def transaction(self):
        if not self.slots.acquire(timeout=1):
            raise WebError(503, 'database_busy')
        connection = None
        try:
            try:
                connection = self.pool.get_nowait()
            except queue.Empty:
                connection = self.connect()
            else:
                try:
                    connection.ping(reconnect=False)
                except self.mysql.MySQLError:
                    if connection.open:
                        connection.close()
                    connection = self.connect()
            with connection.cursor() as cursor:
                yield cursor
            connection.commit()
        except self.mysql.MySQLError:
            if connection and connection.open:
                connection.close()
            raise WebError(503, 'database_unavailable') from None
        except BaseException:
            if connection and connection.open:
                try:
                    connection.rollback()
                except self.mysql.MySQLError:
                    connection.close()
                else:
                    self.pool.put_nowait(connection)
            raise
        else:
            self.pool.put_nowait(connection)
        finally:
            self.slots.release()

    def migrate(self):
        schema = Path(__file__).with_name('schema.sql').read_text()
        with self.transaction() as db:
            for statement in schema.split(';'):
                if statement.strip():
                    db.execute(statement)

    def check(self):
        with self.transaction() as db:
            db.execute('SELECT phone, renew_at, session_ciphertext FROM hh_accounts LIMIT 0')
            db.execute('SELECT subject_hash FROM hh_rate_limits LIMIT 0')

    def encrypt(self, phone, session):
        nonce = secrets.token_bytes(12)
        return nonce + self.cipher.encrypt(nonce, json.dumps(session).encode(), phone.encode())

    def decrypt(self, phone, blob):
        from cryptography.exceptions import InvalidTag

        try:
            return json.loads(self.cipher.decrypt(blob[:12], blob[12:], phone.encode()))
        except (InvalidTag, ValueError):
            raise WebError(503, 'session_unavailable') from None

    def schedule(self, phone, session):
        expires = int(session['accessTokenExpireTime']) // 1000
        # Stagger renewals across accounts that obtained tokens around the same time.
        return expires, max(int(time.time()) + 60, expires - 120 - digest(phone)[0])

    def bind(self, phone, session, key):
        owner = digest(str(session['uid']))
        ciphertext = self.encrypt(phone, session)
        expires, renew_at = self.schedule(phone, session)
        with self.transaction() as db:
            db.execute('INSERT INTO hh_accounts (phone, owner_hash, api_key_hash, session_ciphertext, '
                       'expires_at, renew_at) VALUES (%s,%s,%s,%s,%s,%s) '
                       'ON DUPLICATE KEY UPDATE phone=hh_accounts.phone',
                       (phone, owner, digest(key), ciphertext, expires, renew_at))
            if db.rowcount == 1:
                return
            db.execute('SELECT owner_hash, lease_until > UNIX_TIMESTAMP() AS busy '
                       'FROM hh_accounts WHERE phone=%s FOR UPDATE', (phone,))
            existing = db.fetchone()
            if not existing or existing['owner_hash'] != owner:
                raise WebError(409, 'account_mismatch')
            if existing['busy']:
                raise WebError(503, 'account_busy')
            db.execute("UPDATE hh_accounts SET api_key_hash=%s, session_ciphertext=%s, expires_at=%s, "
                       "renew_at=%s, renewal='ready', lease_token=NULL, lease_until=NULL WHERE phone=%s",
                       (digest(key), ciphertext, expires, renew_at, phone))

    @contextmanager
    def lease(self, phone=None, *, key=None):
        token = secrets.token_bytes(16)
        where, parameter = ('api_key_hash', digest(key)) if key else ('phone', phone)
        with self.transaction() as db:
            # Column names are fixed above. Locking reads use the writer on read/write endpoints.
            db.execute(f'SELECT phone, session_ciphertext, renewal, renew_at, '
                       f'lease_until > UNIX_TIMESTAMP() AS busy, UNIX_TIMESTAMP() AS now '
                       f'FROM hh_accounts WHERE {where}=%s FOR UPDATE', (parameter,))
            row = db.fetchone()
            if not row:
                raise WebError(401 if key else 404, 'invalid_api_key' if key else 'account_not_found')
            if phone and row['phone'] != phone:
                raise WebError(404, 'account_not_found')
            if row['busy']:
                raise WebError(503, 'account_busy')
            db.execute('UPDATE hh_accounts SET lease_token=%s, lease_until=UNIX_TIMESTAMP()+360 '
                       'WHERE phone=%s', (token, row['phone']))
        try:
            yield row, token
        finally:
            with self.transaction() as db:
                db.execute('UPDATE hh_accounts SET lease_token=NULL, lease_until=NULL '
                           'WHERE phone=%s AND lease_token=%s', (row['phone'], token))

    def save(self, phone, token, session):
        ciphertext = self.encrypt(phone, session)
        expires, renew = self.schedule(phone, session)
        with self.transaction() as db:
            db.execute("UPDATE hh_accounts SET session_ciphertext=%s, expires_at=%s, renew_at=%s, renewal='ready' "
                       'WHERE phone=%s AND lease_token=%s AND lease_until>UNIX_TIMESTAMP()',
                       (ciphertext, expires, renew, phone, token))
            if db.rowcount != 1:
                raise WebError(503, 'account_busy')

    def defer(self, phone, token, delay):
        with self.transaction() as db:
            db.execute('UPDATE hh_accounts SET renewal=%s, renew_at=%s WHERE phone=%s '
                       'AND lease_token=%s AND lease_until>UNIX_TIMESTAMP()',
                       ('retrying' if delay else 'reauth_required', int(time.time()) + delay if delay else None,
                        phone, token))

    def due(self):
        with self.transaction() as db:
            db.execute('SELECT phone FROM hh_accounts WHERE renew_at<=UNIX_TIMESTAMP() '
                       'AND (lease_until IS NULL OR lease_until<=UNIX_TIMESTAMP()) ORDER BY renew_at LIMIT 12')
            return [row['phone'] for row in db.fetchall()]

    def limit(self, subject, seconds, hits):
        subject_hash = hmac.digest(self.key, b'rate:' + subject.encode(), 'sha256')
        with self.transaction() as db:
            db.execute('INSERT INTO hh_rate_limits (subject_hash, window_end, hits) '
                       'VALUES (%s, UNIX_TIMESTAMP()+%s, 1) ON DUPLICATE KEY UPDATE '
                       'hits=IF(window_end<=UNIX_TIMESTAMP(), 1, LEAST(hits+1, 65535)), '
                       'window_end=IF(window_end<=UNIX_TIMESTAMP(), UNIX_TIMESTAMP()+%s, window_end)',
                       (subject_hash, seconds, seconds))
            db.execute('SELECT hits FROM hh_rate_limits WHERE subject_hash=%s FOR UPDATE', (subject_hash,))
            allowed = db.fetchone()['hits'] <= hits
        if not allowed:
            raise WebError(429, 'rate_limited')

    def prune_limits(self):
        with self.transaction() as db:
            db.execute('DELETE FROM hh_rate_limits WHERE window_end<UNIX_TIMESTAMP() LIMIT 1000')
