"""Offline database restore. Validates SQLite integrity and required schema."""
import os, sqlite3, shutil, sys
from datetime import datetime
from pathlib import Path
from app import app

if len(sys.argv)!=2:
    print('Usage: python restore_backup.py FULL_PATH_TO_BACKUP.sqlite3');sys.exit(2)
source=Path(sys.argv[1]).resolve()
target=Path(app.config['DATABASE']).resolve()
if not source.is_file() or source==target:
    print('Invalid backup filename.');sys.exit(2)
try:
    con=sqlite3.connect(f'file:{source.as_posix()}?mode=ro',uri=True)
    good=con.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
    tables={r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    con.close()
    if not good or not {'assets','employees','assignments','users','maintenance','vendors'}.issubset(tables):
        raise ValueError('Backup integrity/schema validation failed.')
    # Do not restore into a live server. Windows locks can prevent overwrite; stop server first.
    guard=target.with_suffix('.pre_restore_'+datetime.now().strftime('%Y%m%d_%H%M%S')+'.sqlite3')
    live=sqlite3.connect(target); copy=sqlite3.connect(guard)
    try:live.backup(copy)
    finally:copy.close();live.close()
    for suffix in ('-wal','-shm'):
        if target.with_name(target.name+suffix).exists():
            raise RuntimeError('SQLite WAL/SHM files are present. Stop IIMT, then retry. Preserved safety backup: '+str(guard))
    shutil.copy2(source,target)
    print('RESTORED. Previous live database safety copy:',guard)
except Exception as e:
    print('RESTORE FAILED:',e);sys.exit(1)
