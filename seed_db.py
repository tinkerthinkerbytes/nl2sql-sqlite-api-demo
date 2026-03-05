import os
import sqlite3

DB_PATH = os.getenv("SQLITE_PATH", "demo.sqlite")

SEED_ROWS = [
    ("VP Risk Manager", "London", 120000, 150000, 190000),
    ("Risk Manager", "London", 80000, 100000, 130000),
    ("Compliance Officer", "London", 60000, 75000, 95000),
    ("Quant Analyst", "London", 90000, 120000, 160000),
    ("Data Scientist", "London", 70000, 90000, 120000),
    ("Software Engineer", "London", 65000, 85000, 110000),
    ("Product Manager", "London", 75000, 95000, 125000),
    ("VP Risk Manager", "New York", 140000, 175000, 220000),
    ("Risk Manager", "New York", 95000, 120000, 155000),
    ("Product Manager", "Berlin", 60000, 75000, 95000),
]


def main() -> None:
    """Recreate the demo table and insert deterministic seed data."""

    conn = sqlite3.connect(DB_PATH)
    try:
        cur = conn.cursor()
        cur.execute("DROP TABLE IF EXISTS salary_benchmarks")
        cur.execute(
            """
            CREATE TABLE salary_benchmarks (
              role TEXT NOT NULL,
              location TEXT NOT NULL,
              p25 INTEGER NOT NULL,
              p50 INTEGER NOT NULL,
              p75 INTEGER NOT NULL
            )
            """
        )
        cur.executemany(
            "INSERT INTO salary_benchmarks (role, location, p25, p50, p75) VALUES (?, ?, ?, ?, ?)",
            SEED_ROWS,
        )
        conn.commit()
        print(f"Seeded {len(SEED_ROWS)} rows into {DB_PATH}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
