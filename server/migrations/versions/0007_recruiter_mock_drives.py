"""Recruiter Mock Drive workflow: assignment, approval/scheduling, paragraph questions, and scoring."""

from alembic import op

revision = "0007"
down_revision = "0006"


def upgrade():
    for col in (
        "recruiter_id INTEGER",
        "assigned_recruiter_id INTEGER",
        "approval_status TEXT DEFAULT 'approved'",
        "scheduled_time TEXT DEFAULT '10:00 AM'",
        "duration_minutes INTEGER DEFAULT 60",
        "paragraph_questions_json TEXT DEFAULT '[]'",
        "created_by_role TEXT DEFAULT 'tnp_officer'",
    ):
        op.execute(f"ALTER TABLE mock_drives ADD COLUMN IF NOT EXISTS {col}")

    for col in (
        "paragraph_score INTEGER DEFAULT 0",
        "paragraph_total INTEGER DEFAULT 0",
        "paragraph_answers_json TEXT DEFAULT '[]'",
    ):
        op.execute(f"ALTER TABLE mock_attempts ADD COLUMN IF NOT EXISTS {col}")


def downgrade():
    raise RuntimeError("Downgrading would remove recruiter mock drive columns.")
