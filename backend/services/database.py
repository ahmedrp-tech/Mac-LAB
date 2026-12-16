"""SQLite storage for local accounts and immutable terminal run snapshots."""
from contextlib import contextmanager
import json
import sqlite3
import zlib
from pathlib import Path

MIGRATIONS = (
    (
        'CREATE TABLE users (id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE, name TEXT NOT NULL, salt BLOB NOT NULL, password BLOB NOT NULL)',
        'CREATE TABLE sessions (digest TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, expires INTEGER NOT NULL)',
        'CREATE INDEX session_expiry ON sessions(expires)',
        'CREATE TABLE experiments (id TEXT PRIMARY KEY, owner TEXT NOT NULL, status TEXT NOT NULL, snapshot BLOB NOT NULL, saved INTEGER NOT NULL)',
        'CREATE INDEX experiment_owner ON experiments(owner, saved DESC)',
        'CREATE TABLE configurations (id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, name TEXT NOT NULL, config TEXT NOT NULL, UNIQUE(owner, name))',
    ),
    (
        'ALTER TABLE experiments ADD COLUMN chunked INTEGER NOT NULL DEFAULT 0',
        '''CREATE TABLE experiment_frames (run_id TEXT NOT NULL REFERENCES experiments(id) ON DELETE CASCADE,
            controller TEXT NOT NULL, start INTEGER NOT NULL, frame_blob BLOB NOT NULL,
            PRIMARY KEY(run_id,controller,start))''',
    ),
)
FRAME_CHUNK=250


def pack(value):
    return zlib.compress(json.dumps(value,allow_nan=False,separators=(',',':')).encode(),3)


class Database:
    def __init__(self, path: Path):
        self.path = path

    @contextmanager
    def connection(self, *, streamed=False):
        db = sqlite3.connect(self.path, timeout=10, check_same_thread=not streamed)
        db.row_factory = sqlite3.Row
        try:
            db.execute('PRAGMA foreign_keys = ON')
            with db:
                yield db
        finally:
            db.close()

    def migrate(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.execute('PRAGMA journal_mode = WAL')
            db.execute('BEGIN IMMEDIATE')
            version = db.execute('PRAGMA user_version').fetchone()[0]
            if version > len(MIGRATIONS):
                raise RuntimeError('The database was created by a newer MAC LAB build.')
            for index, statements in enumerate(MIGRATIONS[version:], start=version + 1):
                for statement in statements:
                    db.execute(statement)
                db.execute(f'PRAGMA user_version = {index}')

    def save_run(self, owner, status, result, documents):
        metadata={key:{name:value for name,value in doc.items() if name!='frames'} for key,doc in documents.items()}
        payload=pack([result,metadata])
        with self.connection() as db:
            db.execute('''INSERT INTO experiments(id,owner,status,snapshot,saved,chunked) VALUES (?,?,?,?,unixepoch(),1)
                ON CONFLICT(id) DO UPDATE SET status=excluded.status,snapshot=excluded.snapshot,saved=excluded.saved,chunked=1
                WHERE owner=excluded.owner''',(status['id'],owner,json.dumps(status,allow_nan=False),payload))
            db.execute('DELETE FROM experiment_frames WHERE run_id=?',(status['id'],))
            db.executemany('INSERT INTO experiment_frames VALUES (?,?,?,?)',(
                (status['id'],key,offset,pack(doc['frames'][offset:offset+FRAME_CHUNK]))
                for key,doc in documents.items() for offset in range(0,len(doc['frames']),FRAME_CHUNK)))

    def saved_runs(self, owner):
        with self.connection() as db:
            return [json.loads(row[0]) for row in db.execute(
                'SELECT status FROM experiments WHERE owner=? ORDER BY saved DESC, rowid DESC', (owner,))]

    def load_run(self, owner, run_id):
        with self.connection() as db:
            row = db.execute('SELECT status,snapshot,chunked FROM experiments WHERE owner=? AND id=?', (owner, run_id)).fetchone()
        return (json.loads(row['status']), *json.loads(zlib.decompress(row['snapshot'])),row['chunked']) if row else None

    def frames(self,owner,run_id,controller,start,end):
        if start>=end: return []
        first=start//FRAME_CHUNK*FRAME_CHUNK
        with self.connection() as db:
            chunks=db.execute('''SELECT frame_blob FROM experiment_frames JOIN experiments ON experiments.id=run_id
                WHERE owner=? AND run_id=? AND controller=? AND start>=? AND start<? ORDER BY start''',
                (owner,run_id,controller,first,end)).fetchall()
        frames=[item for row in chunks for item in json.loads(zlib.decompress(row[0]))]
        return frames[start-first:end-first]

    def export_frames(self,owner,run_id,controller):
        # StreamingResponse may resume the iterator on a different worker thread.
        with self.connection(streamed=True) as db:
            db.execute('BEGIN')
            for row in db.execute('''SELECT frame_blob FROM experiment_frames JOIN experiments ON experiments.id=run_id
                    WHERE owner=? AND run_id=? AND controller=? ORDER BY start''',(owner,run_id,controller)):
                yield from json.loads(zlib.decompress(row[0]))

    def clear_guest_archives(self,owner=None):
        with self.connection() as db:
            if owner: db.execute('DELETE FROM experiments WHERE owner=?',(owner,))
            else: db.execute("DELETE FROM experiments WHERE owner LIKE 'guest:%'")

    def delete_run(self, owner, run_id):
        with self.connection() as db:
            return db.execute('DELETE FROM experiments WHERE owner=? AND id=?', (owner, run_id)).rowcount > 0
