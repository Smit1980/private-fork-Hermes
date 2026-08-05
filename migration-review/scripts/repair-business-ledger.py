from __future__ import annotations

import os
import sqlite3
from pathlib import Path


home = Path(os.environ["HERMES_HOME"])
db_path = home / "state.db"

with sqlite3.connect(db_path) as conn:
    rows = conn.execute(
        """SELECT obligation_id, chat_id, state, attempts, last_error
           FROM delivery_obligations
           WHERE chat_id=? AND state IN ('pending', 'attempting', 'failed')""",
        (os.environ["BUSINESS_TEST_CHAT_ID"],),
    ).fetchall()

    print(rows)

    if os.environ.get("ABANDON_FAILED_BUSINESS") == "1":
        conn.execute(
            """UPDATE delivery_obligations
               SET state='abandoned', updated_at=strftime('%s','now')
               WHERE chat_id=? AND state='failed'
                 AND last_error LIKE '%bot can%initiate conversation%'""",
            (os.environ["BUSINESS_TEST_CHAT_ID"],),
        )
        print(f"updated={conn.total_changes}")
