"""Export labeled watch eval feedback into regression fixture shape."""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path
from typing import Any


def export_fixture(db_path: str, rule_name: str, output_path: Path) -> dict[str, Any]:
    """Export labeled eval feedback for explicit maintainer fixture sync."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT o.id, o.title, o.stage, o.disposition, o.rule_name, o.rule_hash,
                   f.label, f.note
              FROM watch_eval_observations o
              JOIN watch_eval_feedback f ON f.observation_id = o.id
             WHERE COALESCE(o.rule_name, ?) = ?
                OR o.stage = 'unmatched_sample'
          ORDER BY o.created_at ASC, o.id ASC
            """,
            (rule_name, rule_name),
        ).fetchall()
    finally:
        conn.close()

    samples: dict[str, list[dict[str, Any]]] = {
        "relevant": [],
        "irrelevant_no_keyword_match": [],
        "llm_rejected_keyword_hits": [],
    }
    for row in rows:
        sample = {
            "observation_id": int(row["id"]),
            "title": row["title"],
            "stage": row["stage"],
            "disposition": row["disposition"],
            "reason": row["note"] or f"exported feedback label={row['label']}",
        }
        if row["stage"] == "llm_rejected":
            sample["expected_final_label"] = row["label"]
            samples["llm_rejected_keyword_hits"].append(sample)
        elif row["label"] == "relevant":
            samples["relevant"].append(sample)
        else:
            samples["irrelevant_no_keyword_match"].append(sample)

    payload = {
        "version": 1,
        "description": f"Exported watch eval feedback for {rule_name}.",
        "rule_name": rule_name,
        "samples": samples,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return payload


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    parser.add_argument("--rule", default="ai")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    export_fixture(args.db, args.rule, Path(args.out))


if __name__ == "__main__":
    main()
