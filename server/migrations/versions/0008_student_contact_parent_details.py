"""Add student address, phone, parent phone, and parent email to student_profiles."""

from alembic import op

revision = "0008"
down_revision = "0007"


def upgrade():
    for col in (
        "address TEXT",
        "phone TEXT",
        "parent_phone TEXT",
        "parent_email TEXT",
    ):
        op.execute(f"ALTER TABLE student_profiles ADD COLUMN IF NOT EXISTS {col}")


def downgrade():
    raise RuntimeError("Downgrading would remove student contact and parent columns.")
