"""Main Admin operations: support ticket workflow, integration monitoring and health history.

Adds only new tables and nullable columns, so existing rows and code paths are unaffected.
Integration credentials entered from the admin console are stored encrypted in the existing
system_settings table (key prefix 'credential:'), so no table is needed for them.
"""

from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade():
    for column in (
        "description TEXT",
        "assigned_to INTEGER REFERENCES users(id)",
        "updated_at TIMESTAMP",
        "resolved_at TIMESTAMP",
        "closed_at TIMESTAMP",
    ):
        op.execute(f"ALTER TABLE support_tickets ADD COLUMN IF NOT EXISTS {column}")
    op.execute("CREATE INDEX IF NOT EXISTS idx_support_tickets_status ON support_tickets (status, id)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_support_tickets_user ON support_tickets (user_id)")

    op.execute("""CREATE TABLE IF NOT EXISTS ticket_messages (
        id SERIAL PRIMARY KEY,
        ticket_id INTEGER NOT NULL REFERENCES support_tickets(id) ON DELETE CASCADE,
        author_id INTEGER REFERENCES users(id),
        author_name TEXT NOT NULL,
        author_role TEXT NOT NULL,
        body TEXT NOT NULL,
        is_internal BOOLEAN NOT NULL DEFAULT FALSE,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
    op.execute("CREATE INDEX IF NOT EXISTS idx_ticket_messages_ticket ON ticket_messages (ticket_id, id)")

    op.execute("""CREATE TABLE IF NOT EXISTS integration_events (
        id SERIAL PRIMARY KEY,
        connector TEXT NOT NULL,
        source TEXT NOT NULL,
        ok BOOLEAN NOT NULL,
        latency_ms INTEGER,
        status_code INTEGER,
        error TEXT,
        detail_json TEXT DEFAULT '{}',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
    op.execute("CREATE INDEX IF NOT EXISTS idx_integration_events_connector ON integration_events (connector, id)")

    op.execute("""CREATE TABLE IF NOT EXISTS health_snapshots (
        id SERIAL PRIMARY KEY,
        overall TEXT NOT NULL,
        components_json TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
    op.execute("CREATE INDEX IF NOT EXISTS idx_health_snapshots_created ON health_snapshots (created_at)")


def downgrade():
    raise RuntimeError("Downgrading would delete ticket conversations and monitoring history.")
