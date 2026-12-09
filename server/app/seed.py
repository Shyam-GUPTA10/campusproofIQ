import json
import os
import bcrypt

from .db import init_db, query, query_one
from .services.audit import log_audit


def _hash_pw(pw: str) -> str:
    return bcrypt.hashpw(pw.encode("utf-8"), bcrypt.gensalt(rounds=8)).decode("utf-8")


def seed_if_empty() -> dict:
    init_db()
    existing = query_one("SELECT COUNT(*) AS cnt FROM universities")
    if int((existing or {}).get("cnt") or 0) > 0:
        return {"seeded": False}

    demo_password = os.getenv("DEMO_ACCOUNT_PASSWORD", "").strip()
    if len(demo_password) < 16:
        raise RuntimeError("Set DEMO_ACCOUNT_PASSWORD to a unique value of at least 16 characters before seeding demo data.")

    print("[Seed] Populating CampusProof IQ with 2 colleges, 8 roles, and rich placement data...")

    univ_row = query_one(
        "INSERT INTO universities (name, code, location, policies_json) VALUES ($1,$2,$3,$4) RETURNING id",
        [
            "Example Technical University",
            "ETU",
            "Example City",
            json.dumps(
                {
                    "defaultTaxonomy": "ESCO + O*NET + NSQF v2.4",
                    "skillExpiryDays": 365,
                    "dpdpRetentionDays": 1095,
                    "fairnessThresholdRatio": 0.8,
                }
            ),
        ],
    )
    university_id = univ_row["id"]

    vppcoe_id = query_one(
        "INSERT INTO colleges (university_id, name, code, city, tier, branding_json, policies_json, status) VALUES ($1,$2,$3,$4,$5,$6,$7,$8) RETURNING id",
        [
            university_id,
            "Example College A",
            "EXAMPLE-A",
            "Example City",
            "Tier-1",
            json.dumps({"primaryColor": "#F05A28", "motto": "Evidence-Verified Excellence"}),
            json.dumps({"requireMentorForPrivateRepos": True, "allowNonRepoProofs": True, "retentionDays": 1095}),
            "active",
        ],
    )["id"]

    spit_id = query_one(
        "INSERT INTO colleges (university_id, name, code, city, tier, branding_json, policies_json, status) VALUES ($1,$2,$3,$4,$5,$6,$7,$8) RETURNING id",
        [
            university_id,
            "Example College B",
            "EXAMPLE-B",
            "Example City",
            "Tier-1",
            json.dumps({"primaryColor": "#1F7A4D", "motto": "Skill Graph & Career Outcomes"}),
            json.dumps({"requireMentorForPrivateRepos": True, "allowNonRepoProofs": True, "retentionDays": 1095}),
            "active",
        ],
    )["id"]

    for name, code, hod in [
        ("Computer Science & Engineering", "CSE", "Department Head A"),
        ("Information Technology", "IT", "Department Head B"),
        ("AI & Data Science", "AIDS", "Department Head C"),
        ("Electronics & Telecom", "EXTC", "Department Head D"),
    ]:
        query("INSERT INTO departments (college_id, name, code, hod_name) VALUES ($1,$2,$3,$4)", [vppcoe_id, name, code, hod])

    for name, code, hod in [
        ("Computer Engineering", "CSE", "Department Head E"),
        ("Information Technology", "IT", "Department Head F"),
        ("Electronics & Computer", "ECE", "Department Head G"),
    ]:
        query("INSERT INTO departments (college_id, name, code, hod_name) VALUES ($1,$2,$3,$4)", [spit_id, name, code, hod])

    def create_user(college_id=None, department=None, role="student", name="", email="", password="", mfa=False):
        r = query_one(
            """INSERT INTO users (college_id, university_id, department, role, name, email, password_hash, status, mfa_enabled)
               VALUES ($1,$2,$3,$4,$5,$6,$7,'active',$8) RETURNING id""",
            [college_id, university_id, department, role, name, email, _hash_pw(password), mfa],
        )
        return r["id"]

    create_user(None, None, "main_admin", "Demo Main Administrator", "main-admin@example.test", demo_password, True)
    create_user(None, None, "university_admin", "Demo University Administrator", "university-admin@example.test", demo_password, True)
    vpp_college_admin_id = create_user(vppcoe_id, None, "college_admin", "Demo College Administrator A", "college-admin-a@example.test", demo_password, True)
    create_user(spit_id, None, "college_admin", "Demo College Administrator B", "college-admin-b@example.test", demo_password, True)
    vpp_tnp_id = create_user(vppcoe_id, "T&P Cell", "tnp_officer", "Demo Placement Officer A", "placement-officer-a@example.test", demo_password, True)
    create_user(spit_id, "T&P Cell", "tnp_officer", "Demo Placement Officer B", "placement-officer-b@example.test", demo_password, True)
    create_user(vppcoe_id, "CSE", "dept_coordinator", "Demo Department Coordinator", "coordinator@example.test", demo_password, False)
    vpp_mentor_id = create_user(vppcoe_id, "CSE", "mentor", "Demo Mentor", "mentor@example.test", demo_password, False)
    vpp_recruiter_id = create_user(vppcoe_id, "Talent Acquisition", "recruiter", "Demo Recruiter", "recruiter@example.test", demo_password, False)

    vpp_students = [
        ("Demo Student 01", "student01@example.test", "DEMO-CSE-01", "CSE", 8.6, 0, "expressjs", "https://github.com/expressjs/express", 215, "interviewing", "", 0, 84, "Unspecified", "Unspecified", ["Backend Developer", "Full Stack Engineer"], [("Node.js", "Verified", "GitHub Repo + Assessment", 92, "ESCO-ICT-2512", False), ("TypeScript", "Verified", "GitHub Repo", 88, "ESCO-ICT-2514", False), ("Python", "Verified", "GitHub + Certificate", 85, "ESCO-ICT-2511", False), ("SQL", "Expired", "Lab Assessment (14 mo ago)", 62, "ESCO-ICT-2521", True), ("Docker", "Claimed", "Self-declared", 40, "ESCO-ICT-2519", False), ("React", "Evidence-linked", "Portfolio Project", 78, "ESCO-ICT-2513", False)]),
        ("Demo Student 02", "student02@example.test", "DEMO-CSE-02", "CSE", 9.1, 0, "pallets", "https://github.com/pallets/flask", 310, "placed", "CloudScale Systems", 14.5, 93, "Unspecified", "Unspecified", ["Cloud Backend Engineer", "ML Engineer"], [("Python", "Verified", "GitHub Repo + Viva", 95, "ESCO-ICT-2511", False), ("SQL", "Verified", "Machine Test 19/20", 91, "ESCO-ICT-2521", False), ("Docker", "Verified", "DevOps Lab + GitHub", 89, "ESCO-ICT-2519", False), ("Kubernetes", "Evidence-linked", "Cloud Certification", 80, "ESCO-ICT-2520", False)]),
        ("Demo Student 03", "student03@example.test", "DEMO-IT-03", "IT", 8.2, 0, "axios", "https://github.com/axios/axios", 180, "placed", "FinTech Labs", 11.2, 86, "Unspecified", "Unspecified", ["Full Stack Engineer"], [("JavaScript", "Verified", "GitHub Repo", 90, "ESCO-ICT-2513", False), ("React", "Verified", "Capstone Project", 87, "ESCO-ICT-2513", False), ("PostgreSQL", "Verified", "Mentor Attestation", 82, "ESCO-ICT-2521", False)]),
        ("Demo Student 04", "student04@example.test", "DEMO-AI-04", "AIDS", 8.9, 0, "scikit-learn", "https://github.com/fastapi/fastapi", 195, "placed", "DataPulse AI", 13.0, 89, "Unspecified", "Unspecified", ["AI / ML Engineer", "Data Engineer"], [("Python", "Verified", "GitHub + Competition", 94, "ESCO-ICT-2511", False), ("Machine Learning", "Verified", "Hackathon Winner", 88, "ESCO-ICT-2518", False), ("SQL", "Verified", "Assessment", 85, "ESCO-ICT-2521", False)]),
        ("Demo Student 05", "student05@example.test", "DEMO-CSE-05", "CSE", 7.1, 1, "demo-student-05", "https://github.com/expressjs/express", 64, "unplaced", "", 0, 54, "Unspecified", "Unspecified", ["Backend Developer"], [("Java", "Evidence-linked", "Lab Assignment", 68, "ESCO-ICT-2512", False), ("SQL", "Claimed", "Self-declared", 42, "ESCO-ICT-2521", False), ("Spring Boot", "Expired", "Old Coursework", 50, "ESCO-ICT-2512", True)]),
        ("Demo Student 06", "student06@example.test", "DEMO-IT-06", "IT", 8.4, 0, "demo-student-06", "https://github.com/vitejs/vite", 142, "interviewing", "", 0, 79, "Unspecified", "Unspecified", ["Frontend Developer", "Full Stack Engineer"], [("React", "Verified", "GitHub Repo", 89, "ESCO-ICT-2513", False), ("TypeScript", "Verified", "Mentor Viva", 84, "ESCO-ICT-2514", False), ("SQL", "Observed", "Mock Test", 68, "ESCO-ICT-2521", False)]),
        ("Demo Student 07", "student07@example.test", "DEMO-ET-07", "EXTC", 7.4, 0, "demo-student-07", "https://github.com/pallets/flask", 88, "unplaced", "", 0, 61, "Unspecified", "Unspecified", ["Embedded Systems", "Backend Developer"], [("C++", "Verified", "Embedded Lab", 82, "ESCO-ICT-2511", False), ("Python", "Evidence-linked", "IoT Project", 74, "ESCO-ICT-2511", False), ("Docker", "Claimed", "Self-declared", 35, "ESCO-ICT-2519", False)]),
        ("Demo Student 08", "student08@example.test", "DEMO-AI-08", "AIDS", 8.7, 0, "demo-student-08", "https://github.com/fastapi/fastapi", 165, "placed", "QuantAnalytics", 10.5, 87, "Unspecified", "Unspecified", ["Data Analyst", "ML Engineer"], [("Python", "Verified", "GitHub + Certificate", 90, "ESCO-ICT-2511", False), ("SQL", "Verified", "Mock Drive 18/20", 88, "ESCO-ICT-2521", False), ("PowerBI", "Verified", "Capstone Report", 85, "ESCO-ICT-2522", False)]),
        ("Demo Student 09", "student09@example.test", "DEMO-CSE-09", "CSE", 7.8, 0, "demo-student-09", "https://github.com/axios/axios", 112, "unplaced", "", 0, 67, "Unspecified", "Unspecified", ["Backend Developer"], [("Node.js", "Evidence-linked", "GitHub Repo", 76, "ESCO-ICT-2512", False), ("MongoDB", "Verified", "Project Viva", 80, "ESCO-ICT-2521", False), ("Docker", "Claimed", "Self-declared", 40, "ESCO-ICT-2519", False)]),
        ("Demo Student 10", "student10@example.test", "DEMO-IT-10", "IT", 8.5, 0, "demo-student-10", "https://github.com/expressjs/express", 190, "placed", "TechCorp Global", 12.0, 88, "Unspecified", "Unspecified", ["Full Stack Engineer"], [("React", "Verified", "GitHub Repo", 91, "ESCO-ICT-2513", False), ("Node.js", "Verified", "Assessment", 87, "ESCO-ICT-2512", False), ("SQL", "Verified", "Mock Drive", 84, "ESCO-ICT-2521", False)]),
    ]
    spit_students = [
        ("Demo Student 11", "student11@example.test", "DEMO-CSE-11", "CSE", 9.3, 0, "demo-student-11", "https://github.com/vitejs/vite", 340, "placed", "CloudScale Systems", 18.0, 95, "Unspecified", "Unspecified", ["SDE-1", "Distributed Systems"], [("Go", "Verified", "GitHub + Assessment", 94, "ESCO-ICT-2511", False), ("Docker", "Verified", "Open Source PR", 92, "ESCO-ICT-2519", False), ("SQL", "Verified", "Mock Drive", 90, "ESCO-ICT-2521", False)]),
        ("Demo Student 12", "student12@example.test", "DEMO-IT-12", "IT", 8.8, 0, "demo-student-12", "https://github.com/fastapi/fastapi", 250, "placed", "FinTech Labs", 15.0, 90, "Unspecified", "Unspecified", ["Backend Developer"], [("Python", "Verified", "GitHub Repo", 91, "ESCO-ICT-2511", False), ("PostgreSQL", "Verified", "Assessment", 88, "ESCO-ICT-2521", False)]),
        ("Demo Student 13", "student13@example.test", "DEMO-CSE-13", "CSE", 8.6, 0, "demo-student-13", "https://github.com/expressjs/express", 220, "placed", "TechCorp Global", 14.0, 88, "Unspecified", "Unspecified", ["Full Stack Engineer"], [("TypeScript", "Verified", "GitHub", 89, "ESCO-ICT-2514", False), ("React", "Verified", "Project Viva", 86, "ESCO-ICT-2513", False)]),
        ("Demo Student 14", "student14@example.test", "DEMO-EC-14", "ECE", 8.1, 0, "demo-student-14", "https://github.com/pallets/flask", 145, "placed", "EdgeSilicon", 11.5, 83, "Unspecified", "Unspecified", ["Embedded AI Engineer"], [("C++", "Verified", "Lab + GitHub", 87, "ESCO-ICT-2511", False), ("Python", "Verified", "Certificate", 82, "ESCO-ICT-2511", False)]),
        ("Demo Student 15", "student15@example.test", "DEMO-IT-15", "IT", 7.5, 0, "demo-student-15", "https://github.com/axios/axios", 95, "unplaced", "", 0, 65, "Unspecified", "Unspecified", ["Backend Developer"], [("Node.js", "Evidence-linked", "Project", 72, "ESCO-ICT-2512", False), ("SQL", "Claimed", "Self-declared", 45, "ESCO-ICT-2521", False)]),
        ("Demo Student 16", "student16@example.test", "DEMO-CSE-16", "CSE", 8.9, 0, "demo-student-16", "https://github.com/fastapi/fastapi", 270, "placed", "DataPulse AI", 16.0, 91, "Unspecified", "Unspecified", ["AI Engineer"], [("Python", "Verified", "GitHub + Viva", 93, "ESCO-ICT-2511", False), ("Docker", "Verified", "Lab", 85, "ESCO-ICT-2519", False)]),
        ("Demo Student 17", "student17@example.test", "DEMO-EC-17", "ECE", 7.2, 1, "demo-student-17", "https://github.com/pallets/flask", 75, "unplaced", "", 0, 58, "Unspecified", "Unspecified", ["Software Engineer"], [("Python", "Observed", "Lab", 64, "ESCO-ICT-2511", False), ("SQL", "Expired", "Old Course", 48, "ESCO-ICT-2521", True)]),
        ("Demo Student 18", "student18@example.test", "DEMO-IT-18", "IT", 8.4, 0, "demo-student-18", "https://github.com/vitejs/vite", 175, "placed", "TechCorp Global", 12.5, 86, "Unspecified", "Unspecified", ["Frontend Engineer"], [("React", "Verified", "GitHub Repo", 90, "ESCO-ICT-2513", False), ("TypeScript", "Verified", "Assessment", 85, "ESCO-ICT-2514", False)]),
    ]

    inserted = {}
    for cid, s_list in [(vppcoe_id, vpp_students), (spit_id, spit_students)]:
        for s in s_list:
            name, email, roll, branch, cgpa, backlogs, gh, repo_url, lc, status, company, pkg, readiness, gender, cat, roles, skills = s
            uid = create_user(cid, branch, "student", name, email, demo_password, False)
            sp = query_one(
                """INSERT INTO student_profiles
                   (user_id, college_id, roll_no, branch, batch_year, cgpa, backlogs, target_roles_json,
                    github_username, github_project_url, github_connected, leetcode_username, leetcode_solved,
                    placement_status, placed_company, placed_package_lpa, readiness_score, profile_completeness,
                    gender, category, resume_text)
                   VALUES ($1,$2,$3,$4,'2026',$5,$6,$7,$8,$9,TRUE,$10,$11,$12,$13,$14,$15,88,$16,$17,$18)
                   RETURNING id""",
                [uid, cid, roll, branch, cgpa, backlogs, json.dumps(roles), gh, repo_url, gh, lc, status, company, pkg, readiness, gender, cat, f"{name} — {branch} Undergraduate (CGPA {cgpa}). Target: {', '.join(roles)}. GitHub: {repo_url}. LeetCode Solved: {lc}."],
            )
            sid = sp["id"]
            inserted[email] = {"studentId": sid, "userId": uid}

            for sk_name, st_state, src, conf, tax, is_exp in skills:
                expl = (
                    f"Verified with {conf}% confidence via {src}." if st_state == "Verified"
                    else "Proof is older than 12 months and needs fresh verification." if st_state == "Expired"
                    else "Self-declared by student; awaiting code or assessment proof." if st_state == "Claimed"
                    else "Linked to submitted project/assessment evidence."
                )
                query(
                    """INSERT INTO skills
                       (student_id, college_id, name, taxonomy_code, state, source, confidence, evidence_summary, explanation, verified_by, verified_at, expires_at)
                       VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12)""",
                    [sid, cid, sk_name, tax, st_state, src, conf, f"Linked to {src} ({repo_url})", expl, "T&P Verification Engine" if st_state == "Verified" else None, "2026-09-15" if st_state == "Verified" else None, "2025-10-01" if is_exp else "2027-09-15"],
                )

            query(
                """INSERT INTO evidence_items
                   (student_id, college_id, type, title, source_url, linked_skills_json, status, ai_suggestion, verified_by, security_scan_status)
                   VALUES ($1,$2,'github_repo',$3,$4,$5,$6,$7,$8,'Passed (0 secrets leaked)')""",
                [sid, cid, f"{name.split(' ')[0]}'s Production Repository", repo_url, json.dumps([x[0] for x in skills[:3]]), "Verified" if readiness > 70 else "Pending", f"AI Profiler recommends VERIFY (Confidence {readiness}%): Consistent commits on main branch.", "Demo Placement Officer A" if readiness > 70 else None],
            )
            query(
                """INSERT INTO evidence_items
                   (student_id, college_id, type, title, source_url, qr_code_ref, linked_skills_json, status, ai_suggestion)
                   VALUES ($1,$2,'certificate',$3,$4,$5,$6,'Pending','QR issuer signature valid; awaiting T&P officer confirmation.')""",
                [sid, cid, f"{roles[0]} Specialization Certificate", "https://credentials.example.test/verify/cert-2026", f"QR-ETU-{sid}-2026", json.dumps([skills[0][0]])],
            )

    rahul = inserted.get("student01@example.test")
    rohan = inserted.get("student05@example.test")
    ishita = inserted.get("student06@example.test")

    if rahul:
        for sk, title, desc, tt, due, st in [
            ("SQL", "Window Functions & Query Optimization Set (15 Queries)", "Complete 15 advanced SQL joins, CTEs, and indexing exercises.", "practice", "2026-12-18", "pending"),
            ("SQL", "Build Normalized E-Commerce Ledger Mini-Project", "Design a 3NF PostgreSQL schema with transaction locks and push to GitHub.", "mini_project", "2026-12-22", "pending"),
            ("Docker", "Containerize Node.js + Postgres API with Multi-Stage Dockerfile", "Publish Dockerfile & compose YAML to earn Verified Docker competency.", "mini_project", "2026-12-28", "submitted"),
        ]:
            query(
                "INSERT INTO learning_tasks (student_id, college_id, skill_name, title, description, task_type, due_date, status, submission_url) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9)",
                [rahul["studentId"], vppcoe_id, sk, title, desc, tt, due, st, "https://github.com/expressjs/express" if st == "submitted" else None],
            )

    apt = [
        {"q": "If a SQL query joins two tables of 10k rows without an index, what is the worst-case scan complexity?", "options": ["O(1)", "O(log N)", "O(N * M)", "O(N + M)"], "ans": 2, "topic": "SQL"},
        {"q": "Which HTTP status code indicates a request conflicts with the current state of the server?", "options": ["400", "403", "409", "422"], "ans": 2, "topic": "Backend APIs"},
        {"q": "In a B+ Tree index, where are actual data record pointers stored?", "options": ["Root node only", "Internal nodes", "Leaf nodes only", "Hash buckets"], "ans": 2, "topic": "SQL"},
        {"q": "What is the time complexity of finding shortest path in an unweighted graph using BFS?", "options": ["O(V + E)", "O(V^2)", "O(E log V)", "O(V log V)"], "ans": 0, "topic": "DSA"},
        {"q": "Which isolation level prevents dirty reads and non-repeatable reads in PostgreSQL?", "options": ["Read Uncommitted", "Read Committed", "Repeatable Read", "None"], "ans": 2, "topic": "SQL"},
    ]
    mach = [
        {"id": 1, "title": "Top 2 Salaries Per Department (SQL)", "marks": 10, "prompt": "Write a PostgreSQL query using DENSE_RANK() to return the top 2 highest-paid employees per department.", "starter": "SELECT dept_id, emp_name, salary FROM (\n  -- your window function here\n) t WHERE rnk <= 2;"},
        {"id": 2, "title": "Rate Limiter Sliding Window", "marks": 10, "prompt": "Implement allowRequest(userId, timestampSec) permitting max 5 requests per 60 seconds.", "starter": "def allow_request(user_id, ts):\n    return True"},
    ]
    inter = [
        "Explain how connection pooling improves PostgreSQL throughput under high concurrency.",
        "Walk through a bug you solved in your GitHub project and how you verified the fix.",
        "How would you design an auditable eligibility engine without black-box scoring?",
    ]

    md1_id = query_one(
        "INSERT INTO mock_drives (college_id, title, target_role, aptitude_questions_json, machine_questions_json, interview_questions_json, created_by) VALUES ($1,$2,$3,$4,$5,$6,$7) RETURNING id",
        [vppcoe_id, "Backend Developer Readiness Mock Drive #4", "Backend Developer", json.dumps(apt), json.dumps(mach), json.dumps(inter), vpp_tnp_id],
    )["id"]
    query(
        "INSERT INTO mock_drives (college_id, title, target_role, aptitude_questions_json, machine_questions_json, interview_questions_json, created_by) VALUES ($1,$2,$3,$4,$5,$6,$7)",
        [vppcoe_id, "Full Stack & Cloud Mock Drive #2", "Full Stack Engineer", json.dumps(apt), json.dumps(mach), json.dumps(inter), vpp_tnp_id],
    )

    if rahul:
        query(
            """INSERT INTO mock_attempts (mock_drive_id, student_id, college_id, target_role, aptitude_score, aptitude_total, machine_score, machine_total, interview_score, interview_total, status, weak_topics_json, reason_codes_json, feedback)
               VALUES ($1,$2,$3,'Backend Developer',21,30,12,20,14,20,'Completed',$4,$5,$6)""",
            [md1_id, rahul["studentId"], vppcoe_id, json.dumps(["SQL Joins & Indexing", "Problem Solving Edge Cases"]), json.dumps(["APT-SQL-04: Missed B+ Tree & Isolation Qs"]), "Strong API fundamentals; weak in SQL indexing."],
        )

    pol1_id = query_one(
        "INSERT INTO eligibility_policies (college_id, name, version, min_cgpa, max_backlogs, allowed_branches_json, min_verified_skills, min_mock_score, created_by) VALUES ($1,$2,'v2.1',7.5,0,$3,2,40,$4) RETURNING id",
        [vppcoe_id, "Tier-1 Product Engineering Policy", json.dumps(["CSE", "IT", "AIDS"]), vpp_tnp_id],
    )["id"]
    pol2_id = query_one(
        "INSERT INTO eligibility_policies (college_id, name, version, min_cgpa, max_backlogs, allowed_branches_json, min_verified_skills, min_mock_score, created_by) VALUES ($1,$2,'v1.4',6.8,1,$3,1,30,$4) RETURNING id",
        [vppcoe_id, "Core & Associate Developer Policy", json.dumps(["CSE", "IT", "AIDS", "EXTC"]), vpp_tnp_id],
    )["id"]

    d1_id = query_one(
        "INSERT INTO drives (college_id, recruiter_id, company_name, role_title, drive_date, room, package_lpa, location, status, must_have_skills_json, preferred_skills_json, eligibility_policy_id, jd_version) VALUES ($1,$2,'TechCorp Global','Backend Developer','2026-12-12','Auditorium A (Slot 10:00 AM)',12.5,'Mumbai / Hybrid','approved',$3,$4,$5,'JD-TC-v2.0') RETURNING id",
        [vppcoe_id, vpp_recruiter_id, json.dumps(["Node.js", "SQL"]), json.dumps(["TypeScript", "Docker"]), pol1_id],
    )["id"]
    d2_id = query_one(
        "INSERT INTO drives (college_id, recruiter_id, company_name, role_title, drive_date, room, package_lpa, location, status, must_have_skills_json, preferred_skills_json, eligibility_policy_id, jd_version) VALUES ($1,$2,'CloudScale Systems','Cloud Platform Associate','2026-12-16','Seminar Hall 2 (Slot 2:00 PM)',14.5,'Bengaluru','approved',$3,$4,$5,'JD-CS-v1.2') RETURNING id",
        [vppcoe_id, vpp_recruiter_id, json.dumps(["Python", "Docker"]), json.dumps(["Kubernetes", "SQL"]), pol1_id],
    )["id"]
    d3_id = query_one(
        "INSERT INTO drives (college_id, recruiter_id, company_name, role_title, drive_date, room, package_lpa, location, status, must_have_skills_json, preferred_skills_json, eligibility_policy_id, jd_version) VALUES ($1,$2,'FinTech Labs','Junior Full Stack Engineer','2026-12-08','Lab 304 (Completed / Recent Interview)',11.0,'Mumbai','approved',$3,$4,$5,'JD-FT-v1.0') RETURNING id",
        [vppcoe_id, vpp_recruiter_id, json.dumps(["React", "Node.js"]), json.dumps(["SQL"]), pol2_id],
    )["id"]
    query(
        "INSERT INTO drives (college_id, recruiter_id, company_name, role_title, drive_date, room, package_lpa, location, status, must_have_skills_json, preferred_skills_json, jd_version) VALUES ($1,$2,'CloudScale Systems','SDE-1 Distributed Systems','2026-12-14','Example College B Main Hall',18.0,'Bengaluru','approved',$3,$4,'JD-EXAMPLE-B-v1.0')",
        [spit_id, vpp_recruiter_id, json.dumps(["Go", "Docker", "SQL"]), json.dumps(["Kubernetes"])],
    )

    if rahul:
        query(
            "INSERT INTO drive_applications (drive_id, student_id, college_id, eligible, rule_results_json, policy_version, stage, interview_slot, interview_feedback) VALUES ($1,$2,$3,TRUE,$4,'v2.1','Interviewing','2026-12-12 10:30 AM — Panel 2','Strong Node.js architecture; SQL indexing round scheduled.')",
            [d1_id, rahul["studentId"], vppcoe_id, json.dumps([{"rule": "CGPA >= 7.5", "actual": "8.6", "passed": True}])],
        )
        query(
            "INSERT INTO drive_applications (drive_id, student_id, college_id, eligible, rule_results_json, policy_version, stage, interview_feedback) VALUES ($1,$2,$3,FALSE,$4,'v2.1','Registered','Blocked on Expired SQL & Unverified Docker proof')",
            [d2_id, rahul["studentId"], vppcoe_id, json.dumps([{"rule": "Must-Have: Docker (Verified)", "actual": "Claimed", "passed": False}])],
        )
        query(
            "INSERT INTO drive_applications (drive_id, student_id, college_id, eligible, rule_results_json, policy_version, stage, interview_slot, interview_feedback) VALUES ($1,$2,$3,TRUE,$4,'v1.4','Shortlisted','2026-12-08 02:15 PM — Panel 1','Cleared Technical Round 1.')",
            [d3_id, rahul["studentId"], vppcoe_id, json.dumps([{"rule": "CGPA >= 6.8", "actual": "8.6", "passed": True}])],
        )
        query(
            "INSERT INTO appeals (student_id, college_id, drive_id, decision_ref, reason, supporting_evidence_url, status, deadline) VALUES ($1,$2,$3,'ELIG-CS-2026-09','Submitted Docker repo; requesting re-evaluation.','https://github.com/expressjs/express','open','2026-12-14')",
            [rahul["studentId"], vppcoe_id, d2_id],
        )
        query(
            "INSERT INTO ai_approvals (college_id, student_id, suggestion_type, title, ai_suggestion, evidence_summary, confidence, impact_summary, status) VALUES ($1,$2,'skill_verification','Verify Docker Competency via Multi-Stage Repo','Approve Docker as Verified','Student submitted Dockerfile in Learning Path.',86,'Unlocks CloudScale Systems (14.5 LPA)','pending')",
            [vppcoe_id, rahul["studentId"]],
        )
        query(
            "INSERT INTO mentor_requests (student_id, mentor_id, college_id, request_type, title, artifact_url, status, scheduled_at) VALUES ($1,$2,$3,'attestation','Attest Backend Express API Contribution','https://github.com/expressjs/express','pending','2026-12-10 04:00 PM')",
            [rahul["studentId"], vpp_mentor_id, vppcoe_id],
        )
        query(
            "INSERT INTO recruiter_shortlists (recruiter_id, student_id, college_id, drive_id, match_reasons_json, status, notes) VALUES ($1,$2,$3,$4,$5,'shortlisted','Matched Node.js + TypeScript')",
            [vpp_recruiter_id, rahul["studentId"], vppcoe_id, d1_id, json.dumps(["Node.js Verified (92%)", "TypeScript Verified (88%)"])],
        )
        query(
            "INSERT INTO notifications (user_id, college_id, title, message, category) VALUES ($1,$2,'SQL Proof Expired','Your SQL lab proof is over 12 months old.','warning')",
            [rahul["userId"], vppcoe_id],
        )

    if ishita:
        query(
            "INSERT INTO drive_applications (drive_id, student_id, college_id, eligible, rule_results_json, policy_version, stage, interview_slot, interview_feedback) VALUES ($1,$2,$3,TRUE,$4,'v1.4','Interviewing','2026-12-08 03:00 PM — Panel 1','Excellent React & TypeScript live coding.')",
            [d3_id, ishita["studentId"], vppcoe_id, json.dumps([{"rule": "CGPA >= 6.8", "actual": "8.4", "passed": True}])],
        )
    if rohan:
        query(
            "INSERT INTO ai_approvals (college_id, student_id, suggestion_type, title, ai_suggestion, evidence_summary, confidence, impact_summary, status) VALUES ($1,$2,'support_flag','Flag Demo Student 05 for Pre-Placement Mentor Support','Assign Mentor + SQL Workshop','Readiness 54%, 1 backlog.',81,'Advisory support nudge','pending')",
            [vppcoe_id, rohan["studentId"]],
        )

    query(
        "INSERT INTO bulk_mails (college_id, sender_id, template_name, subject, body, segment, recipient_count, status, sandbox_mode) VALUES ($1,$2,'Recruiter Drive Invitation 2026','Invitation: Example College A Hiring Season 2026-27','Explore verified skill graphs for Class of 2026.','Approved Recruiters (18 companies)',18,'sent',TRUE)",
        [vppcoe_id, vpp_tnp_id],
    )
    query(
        "INSERT INTO support_tickets (college_id, user_id, subject, category, priority, status, metadata_json) VALUES ($1,$2,'Configure GitHub App Webhook','Integrations','Medium','open',$3)",
        [vppcoe_id, vpp_college_admin_id, json.dumps({"tenantCode": "EXAMPLE-A"})],
    )
    log_audit("ELIGIBILITY_POLICY_PUBLISHED", college_id=vppcoe_id, university_id=university_id, actor_id=vpp_tnp_id, actor_name="Demo Placement Officer A", actor_role="tnp_officer", target_type="eligibility_policy", target_id=str(pol1_id), policy_version="v2.1")

    print("[Seed] CampusProof IQ database seeded successfully.")
    return {"seeded": True}
