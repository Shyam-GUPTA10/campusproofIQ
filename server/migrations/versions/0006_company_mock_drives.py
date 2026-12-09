"""Company Recruiter Mock Drive: optional CGPA / 12th marks eligibility, requirement PDF, and proctoring red-flagging."""

from alembic import op

revision = "0006"
down_revision = "0005"


def upgrade():
    op.execute("ALTER TABLE student_profiles ADD COLUMN IF NOT EXISTS twelfth_pct REAL DEFAULT 78.0")
    for col in (
        "company_name TEXT",
        "min_cgpa REAL",
        "min_twelfth_pct REAL",
        "requirement_pdf_url TEXT",
        "requirement_text TEXT",
    ):
        op.execute(f"ALTER TABLE mock_drives ADD COLUMN IF NOT EXISTS {col}")
    for col in (
        "proctoring_status TEXT DEFAULT 'CLEAN'",
        "esc_count INTEGER DEFAULT 0",
    ):
        op.execute(f"ALTER TABLE mock_attempts ADD COLUMN IF NOT EXISTS {col}")


def downgrade():
    raise RuntimeError("Downgrading would remove company recruiter mock drive columns.")
