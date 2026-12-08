"""启动项目自带的嵌入式 PostgreSQL（pgserver）。

用法:
    .venv/bin/python scripts/start_db.py
保持前台运行；Ctrl+C 不会删除数据目录（cleanup_mode=None）。
"""
import pathlib
import time

import pgserver

PGDATA = pathlib.Path(__file__).resolve().parent.parent / "pgdata"

server = pgserver.get_server(PGDATA, cleanup_mode=None)
print("PostgreSQL is running.")
print("URI:", server.get_uri())
print("PID:", server.get_pid())
print("Press Ctrl+C to detach (the server keeps running).")
try:
    while True:
        time.sleep(3600)
except KeyboardInterrupt:
    print("\nDetached. Stop it with:")
    print("  .venv/lib/python3.12/site-packages/pgserver/pginstall/bin/pg_ctl -D pgdata stop")
