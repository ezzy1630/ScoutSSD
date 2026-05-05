#!/usr/bin/env python3
"""One-time script to populate fact_ledger with student profile fields.

These fields are read by application_prep.build_canonical_fields()
to fill application form fields during the preparation pipeline.

Usage:
  STUDENT_NAME="Your Name" STUDENT_EMAIL="you@example.com" \
  STUDENT_SCHOOL="Your University" STUDENT_MAJOR="Your Major" \
  python populate_profile_fields.py
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "browser-use"))

from db import get_database_url

import psycopg2

db_url = get_database_url()
conn = psycopg2.connect(db_url)

STUDENT_NAME = os.getenv("STUDENT_NAME")
STUDENT_EMAIL = os.getenv("STUDENT_EMAIL")
STUDENT_SCHOOL = os.getenv("STUDENT_SCHOOL")
STUDENT_MAJOR = os.getenv("STUDENT_MAJOR")

missing = [v for v, n in [(STUDENT_NAME, "STUDENT_NAME"), (STUDENT_EMAIL, "STUDENT_EMAIL"),
                          (STUDENT_SCHOOL, "STUDENT_SCHOOL"), (STUDENT_MAJOR, "STUDENT_MAJOR")] if not v]

if missing:
    print(f"ERROR: Required environment variables not set: {', '.join(missing)}", file=sys.stderr)
    print("Usage: STUDENT_NAME='...' STUDENT_EMAIL='...' STUDENT_SCHOOL='...' STUDENT_MAJOR='...' python populate_profile_fields.py", file=sys.stderr)
    sys.exit(1)

PROFILE_FIELDS = [
    ("full_name", STUDENT_NAME, "identity", "student_profile"),
    ("first_name", STUDENT_NAME.split()[0], "identity", "student_profile"),
    ("last_name", STUDENT_NAME.split()[-1], "identity", "student_profile"),
    ("email", STUDENT_EMAIL, "identity", "student_profile"),
    ("school", STUDENT_SCHOOL, "identity", "student_profile"),
    ("university", STUDENT_SCHOOL, "identity", "student_profile"),
    ("college", STUDENT_SCHOOL, "identity", "student_profile"),
    ("major", STUDENT_MAJOR, "identity", "student_profile"),
    ("field_of_study", STUDENT_MAJOR, "identity", "student_profile"),
    ("preferred_name", STUDENT_NAME.split()[0], "identity", "student_profile"),
]

with conn.cursor() as cur:
    for key, value_text, category, source_path in PROFILE_FIELDS:
        cur.execute(
            """INSERT INTO fact_ledger (key, value_text, category, source_path, source_reference, confidence)
               VALUES (%s, %s, %s, %s, %s, 1.0)
               ON CONFLICT (key) DO UPDATE
               SET value_text = EXCLUDED.value_text,
                   category = EXCLUDED.category,
                   source_path = EXCLUDED.source_path,
                   source_reference = EXCLUDED.source_reference,
                   confidence = EXCLUDED.confidence,
                   updated_at = NOW()""",
            (key, value_text, category, source_path, "populate_profile_fields.py"),
        )
    conn.commit()

    cur.execute(
        "SELECT COUNT(*) FROM fact_ledger WHERE source_path = %s",
        ("student_profile",),
    )
    count = cur.fetchone()[0]
    print(f"Populated {count} profile fields in fact_ledger")

conn.close()
