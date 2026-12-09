"""Placement enhancements: Mock Drive coding/analytics, Placement Drive hierarchy, Mentor Allocation, and Student Interventions."""

from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade():
    op.execute("ALTER TABLE student_profiles ADD COLUMN IF NOT EXISTS division TEXT DEFAULT 'A'")

    for col in (
        "academic_year TEXT DEFAULT '2026-27'",
        "month_label TEXT DEFAULT '2026-12'",
        "drive_category TEXT DEFAULT 'College Mock Drive'",
        "organizer TEXT DEFAULT 'T&P Cell'",
        "registration_deadline TEXT DEFAULT '2026-12-19'",
        "eligibility_policy_id INTEGER",
        "coding_questions_json TEXT DEFAULT '[]'",
        "max_score INTEGER DEFAULT 100",
    ):
        op.execute(f"ALTER TABLE mock_drives ADD COLUMN IF NOT EXISTS {col}")

    for col in (
        "attendance TEXT DEFAULT 'present'",
        "eligible BOOLEAN DEFAULT TRUE",
        "eligibility_reason TEXT",
        "qualified BOOLEAN DEFAULT FALSE",
    ):
        op.execute(f"ALTER TABLE mock_registrations ADD COLUMN IF NOT EXISTS {col}")

    for col in (
        "coding_score INTEGER DEFAULT 0",
        "coding_total INTEGER DEFAULT 30",
        "coding_submissions_json TEXT DEFAULT '[]'",
        "round_scores_json TEXT DEFAULT '{}'",
        "qualified BOOLEAN DEFAULT FALSE",
        "month_label TEXT",
        "academic_year TEXT DEFAULT '2026-27'",
    ):
        op.execute(f"ALTER TABLE mock_attempts ADD COLUMN IF NOT EXISTS {col}")

    for col in (
        "drive_category TEXT DEFAULT 'Company Recruitment Drive'",
        "academic_year TEXT DEFAULT '2026-27'",
        "month_label TEXT DEFAULT '2026-12'",
        "organizer TEXT DEFAULT 'T&P Cell'",
        "registration_deadline TEXT",
        "rounds_config_json TEXT DEFAULT '[\"Aptitude\",\"Technical\",\"HR\"]'",
        "status_override TEXT",
    ):
        op.execute(f"ALTER TABLE drives ADD COLUMN IF NOT EXISTS {col}")

    for col in (
        "attendance TEXT DEFAULT 'registered'",
        "assessment_score REAL DEFAULT 0",
        "assessment_qualified BOOLEAN DEFAULT FALSE",
        "round_results_json TEXT DEFAULT '{}'",
        "rejection_reason TEXT",
        "updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP",
    ):
        op.execute(f"ALTER TABLE drive_applications ADD COLUMN IF NOT EXISTS {col}")

    op.execute("""CREATE TABLE IF NOT EXISTS mentors (
        id SERIAL PRIMARY KEY,
        user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
        college_id INTEGER REFERENCES colleges(id),
        name TEXT NOT NULL,
        email TEXT,
        mentor_type TEXT NOT NULL DEFAULT 'College Mentor',
        department TEXT,
        skills_json TEXT DEFAULT '[]',
        programmes_json TEXT DEFAULT '[]',
        max_capacity INTEGER DEFAULT 15,
        status TEXT DEFAULT 'active',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")

    op.execute("""CREATE TABLE IF NOT EXISTS mentor_allocations (
        id SERIAL PRIMARY KEY,
        college_id INTEGER REFERENCES colleges(id),
        mentor_id INTEGER REFERENCES mentors(id) ON DELETE CASCADE,
        student_id INTEGER REFERENCES student_profiles(id) ON DELETE CASCADE,
        skill_focus TEXT,
        programme TEXT,
        status TEXT DEFAULT 'active',
        assigned_by INTEGER,
        recommended_by INTEGER,
        notes TEXT,
        follow_up_date TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")

    op.execute("""CREATE TABLE IF NOT EXISTS mentor_training_programmes (
        id SERIAL PRIMARY KEY,
        college_id INTEGER REFERENCES colleges(id),
        mentor_id INTEGER REFERENCES mentors(id) ON DELETE CASCADE,
        title TEXT NOT NULL,
        skill_area TEXT,
        scheduled_date TEXT,
        status TEXT DEFAULT 'active',
        participants_count INTEGER DEFAULT 0,
        completion_rate INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")

    op.execute("""CREATE TABLE IF NOT EXISTS student_interventions (
        id SERIAL PRIMARY KEY,
        college_id INTEGER REFERENCES colleges(id),
        student_id INTEGER REFERENCES student_profiles(id) ON DELETE CASCADE,
        mentor_id INTEGER REFERENCES mentors(id) ON DELETE SET NULL,
        reason TEXT NOT NULL,
        status TEXT DEFAULT 'Pending',
        priority TEXT DEFAULT 'Medium',
        follow_up_date TEXT,
        readiness_before REAL DEFAULT 0,
        readiness_after REAL,
        skills_before_count INTEGER DEFAULT 0,
        skills_after_count INTEGER,
        action_plan TEXT,
        outcome_notes TEXT,
        history_json TEXT DEFAULT '[]',
        created_by INTEGER,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")

    op.execute("CREATE INDEX IF NOT EXISTS idx_mentors_college ON mentors (college_id)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_mentor_allocations_college ON mentor_allocations (college_id, mentor_id, student_id)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_student_interventions_college ON student_interventions (college_id, student_id, status)")


def downgrade():
    raise RuntimeError("Downgrading would remove placement enhancement tables.")
