import json
import os
import re
import sqlite3
import urllib.request
from typing import Any, Dict, List

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel

API_URL = "https://api.openai.com/v1/responses"
DB_PATH = os.getenv("SQLITE_PATH", "demo.sqlite")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

app = FastAPI(title="NL-to-SQL SQLite Demo")


class QueryRequest(BaseModel):
    """Request payload for the NL->SQL endpoint."""

    question: str


def _question_looks_unsafe(question: str) -> bool:
    """Block obviously destructive intents before calling the model."""

    lower = question.lower()
    blocked = ("pragma", "attach", "detach", "drop", "delete", "insert", "update", "alter", "create")
    return any(re.search(rf"\b{word}\b", lower) for word in blocked)


def _extract_output_text(payload: Any) -> str:
    """Read SQL text from the Responses API JSON payload."""

    if not isinstance(payload, dict):
        raise ValueError("LLM response was not a JSON object")

    txt = payload.get("output_text")
    if isinstance(txt, str) and txt.strip():
        return txt.strip()

    output = payload.get("output")
    if isinstance(output, list) and output:
        first = output[0]
        if isinstance(first, dict):
            content = first.get("content")
            if isinstance(content, list) and content:
                piece = content[0]
                if isinstance(piece, dict):
                    text_val = piece.get("text")
                    if isinstance(text_val, str) and text_val.strip():
                        return text_val.strip()

    raise ValueError("LLM response did not contain output text")


def _cleanup_sql(text: str) -> str:
    """Remove markdown fences and a single trailing ';' from model output."""

    s = text.strip()
    if s.startswith("```"):
        s = re.sub(r"^```[a-zA-Z]*\n?", "", s)
        s = re.sub(r"\n?```$", "", s).strip()
    # Allow a single trailing statement terminator from the model, but keep
    # rejecting any remaining semicolons in validation.
    s = re.sub(r";\s*$", "", s)
    return s


def _llm_generate_sql(question: str) -> str:
    """Call OpenAI Responses API and return cleaned SQL."""

    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("Missing OPENAI_API_KEY")

    prompt = (
        "You translate questions into SQLite SQL.\n\n"
        "Schema:\n"
        "salary_benchmarks(role, location, p25, p50, p75)\n\n"
        "Rules:\n"
        "- Output SQL only. No markdown. No explanations.\n"
        "- Only SELECT.\n"
        "- Only query salary_benchmarks.\n"
        "- Prefer exact matching via WHERE role LIKE '%...%' and location = 'London' when appropriate.\n"
        "- Always include LIMIT 50.\n\n"
        f"Question:\n{question}\n"
    )

    payload = {
        "model": OPENAI_MODEL,
        "input": [
            {
                "role": "user",
                "content": [{"type": "input_text", "text": prompt}],
            }
        ],
        "max_output_tokens": 200,
    }

    req = urllib.request.Request(
        API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )

    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.load(resp)

    return _cleanup_sql(_extract_output_text(data))


def _validate_and_normalize_sql(sql: str) -> str:
    """Apply lightweight SQL guardrails and enforce LIMIT 50."""

    s = sql.strip()
    lower = s.lower()

    if not lower.startswith("select"):
        raise ValueError("unsafe query: only SELECT on salary_benchmarks allowed")
    if ";" in s:
        raise ValueError("unsafe query: only SELECT on salary_benchmarks allowed")

    table_refs = re.findall(r"\b(?:from|join)\s+([a-zA-Z_][\w]*)", lower)
    if not table_refs:
        raise ValueError("unsafe query: only SELECT on salary_benchmarks allowed")
    if any(ref != "salary_benchmarks" for ref in table_refs):
        raise ValueError("unsafe query: only SELECT on salary_benchmarks allowed")

    if "limit" not in lower:
        s = s.rstrip() + " LIMIT 50"

    return s


def _run_sql(sql: str) -> List[Dict[str, Any]]:
    """Execute SQL against SQLite and return JSON-serializable rows."""

    if not os.path.exists(DB_PATH):
        raise RuntimeError(f"Database not found at {DB_PATH}. Run: python3 seed_db.py")

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.execute(sql)
        return [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()


@app.post("/query")
def query(req: QueryRequest):
    """End-to-end NL->SQL->SQLite path with minimal error shaping."""

    sql = ""
    try:
        if _question_looks_unsafe(req.question):
            raise ValueError("unsafe query: only SELECT on salary_benchmarks allowed")
        sql = _llm_generate_sql(req.question)
        sql = _validate_and_normalize_sql(sql)
        rows = _run_sql(sql)
        return {"question": req.question, "sql": sql, "rows": rows}
    except ValueError as exc:
        return JSONResponse(
            status_code=400,
            content={
                "question": req.question,
                "sql": sql,
                "error": str(exc),
            },
        )
    except Exception as exc:
        return JSONResponse(status_code=500, content={"error": str(exc)})
