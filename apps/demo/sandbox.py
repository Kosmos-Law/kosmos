"""A visitor's sandbox: one PostgreSQL database, cloned from the seeded
template when the visitor starts the demo and dropped when they have been
idle a while.

The whole of a request runs against the sandbox. Nothing routes queries:
the request's own connection (Django's "default", one per thread) is
pointed at the sandbox's database for the length of the request, so every
query, transaction and raw cursor in the application lands there without
knowing. Between requests the connection points back at the home database
(DB_NAME), which holds the schema and no data, and is closed.

What a sandbox is, outside PostgreSQL, is one small file in
DEMO_STATE_DIR/sandboxes: its name is the sandbox's id, its content the
address that started it, its modification time when it was last used.
Every worker process reads the same directory, so no table is needed, and
the template database is never connected to (PostgreSQL refuses to clone
a database that has a connection open).
"""

import fcntl
import os
import re
import secrets
import shutil
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import psycopg2
from django.conf import settings
from django.db import connection
from psycopg2 import sql

_ID = re.compile(r"^[0-9a-f]{16}$")
_local = threading.local()

# How stale a sandbox's last-used time may be before a request rewrites it.
_TOUCH_EVERY = 30
# A sandbox idle less than this is never evicted to make room for another.
_EVICT_AFTER = 120


class Busy(Exception):
    """Every sandbox is taken and none is idle enough to give up."""


def current():
    """The id of the sandbox this thread is serving, or None."""
    return getattr(_local, "sandbox", None)


def cache_key(key, key_prefix, version):
    """CACHES' KEY_FUNCTION in demo mode: the caches are per process, not
    per visitor, so every key carries its sandbox."""
    return f"{current() or '-'}:{key_prefix}:{version}:{key}"


def database_name(sandbox_id):
    return f"{settings.DEMO_SANDBOX_PREFIX}{sandbox_id}"


def media_root(sandbox_id):
    return Path(settings.MEDIA_ROOT) / "demo" / sandbox_id


def _directory():
    path = Path(settings.DEMO_STATE_DIR) / "sandboxes"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _file(sandbox_id):
    return _directory() / sandbox_id


@contextmanager
def _lock():
    """One process at a time creates, drops and counts."""
    with open(_directory().parent / "lock", "w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


@contextmanager
def maintenance():
    """A cursor on the server's maintenance database, outside any
    transaction: CREATE DATABASE and DROP DATABASE need both."""
    base = settings.DATABASES["default"]
    conn = psycopg2.connect(
        dbname="postgres",
        user=base["USER"],
        password=base["PASSWORD"],
        host=base["HOST"],
        port=base["PORT"],
    )
    conn.autocommit = True
    try:
        with conn.cursor() as cursor:
            yield cursor
    finally:
        conn.close()


def clone(cursor, name, template):
    cursor.execute(
        sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(
            sql.Identifier(name), sql.Identifier(template)
        )
    )


def drop_database(cursor, name):
    cursor.execute(
        sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
    )


def exists(sandbox_id):
    return bool(sandbox_id and _ID.match(sandbox_id) and _file(sandbox_id).exists())


def touch(sandbox_id):
    path = _file(sandbox_id)
    try:
        if time.time() - path.stat().st_mtime > _TOUCH_EVERY:
            os.utime(path)
    except FileNotFoundError:
        pass


def _all():
    """(id, started, last used, address) for every sandbox, oldest use
    first."""
    found = []
    for path in _directory().iterdir():
        if not _ID.match(path.name):
            continue
        try:
            started, _, address = path.read_text().partition(" ")
            found.append((path.name, float(started), path.stat().st_mtime, address))
        except (OSError, ValueError):
            continue
    return sorted(found, key=lambda row: row[2])


def count():
    return len(_all())


def _drop(cursor, sandbox_id):
    drop_database(cursor, database_name(sandbox_id))
    shutil.rmtree(media_root(sandbox_id), ignore_errors=True)
    _file(sandbox_id).unlink(missing_ok=True)


def drop(sandbox_id):
    if not (sandbox_id and _ID.match(sandbox_id)):
        return
    with _lock(), maintenance() as cursor:
        _drop(cursor, sandbox_id)


def _expired(now):
    idle = settings.DEMO_IDLE_MINUTES * 60
    oldest = settings.DEMO_MAX_AGE_HOURS * 3600
    return [
        sandbox_id
        for sandbox_id, started, used, _ in _all()
        if now - used > idle or now - started > oldest
    ]


def reap(everything=False):
    """Drop the sandboxes that have sat idle or lived too long (all of
    them with ``everything``), and any sandbox database that has lost its
    file. Returns how many went."""
    dropped = 0
    with _lock(), maintenance() as cursor:
        now = time.time()
        doomed = [row[0] for row in _all()] if everything else _expired(now)
        for sandbox_id in doomed:
            _drop(cursor, sandbox_id)
            dropped += 1
        kept = {database_name(row[0]) for row in _all()}
        cursor.execute(
            "SELECT datname FROM pg_database WHERE datname LIKE %s",
            [settings.DEMO_SANDBOX_PREFIX.replace("_", r"\_") + "%"],
        )
        for (name,) in cursor.fetchall():
            if name not in kept:
                drop_database(cursor, name)
                dropped += 1
    return dropped


def create(address):
    """Clone the template for a new visitor and return the sandbox's id.
    Raises Busy when there is no room, or this address has its share."""
    with _lock(), maintenance() as cursor:
        now = time.time()
        for sandbox_id in _expired(now):
            _drop(cursor, sandbox_id)
        rows = _all()
        mine = [row for row in rows if row[3] == address]
        if len(mine) >= settings.DEMO_MAX_PER_ADDRESS:
            # The visitor's own oldest goes: a cleared cookie, a second
            # browser. Someone holding several open at once loses one.
            _drop(cursor, mine[0][0])
            rows = _all()
        if len(rows) >= settings.DEMO_MAX_SANDBOXES:
            sandbox_id, _, used, _ = rows[0]
            if now - used < _EVICT_AFTER:
                raise Busy
            _drop(cursor, sandbox_id)
        sandbox_id = secrets.token_hex(8)
        clone(cursor, database_name(sandbox_id), settings.DEMO_TEMPLATE_DB)
        _file(sandbox_id).write_text(f"{now} {address}")
    return sandbox_id


def point_at(name):
    """Point this thread's connection at another database on the same
    server. The wrapper gets a settings dictionary of its own: the one it
    was made with is shared by every thread."""
    connection.close()
    connection.settings_dict = {**connection.settings_dict, "NAME": name}


@contextmanager
def using_database(name):
    """Run a block against the named database, then go home."""
    home = settings.DATABASES["default"]["NAME"]
    point_at(name)
    try:
        yield
    finally:
        point_at(home)


@contextmanager
def activated(sandbox_id):
    """Serve a request from a sandbox: its database, its media directory
    (apps/demo/storage.py) and its cache keys."""
    _local.sandbox = sandbox_id
    try:
        with using_database(database_name(sandbox_id)):
            yield
    finally:
        _local.sandbox = None
