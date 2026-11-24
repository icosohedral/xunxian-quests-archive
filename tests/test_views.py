from __future__ import annotations

import sqlite3
from pathlib import Path

from questdb.compact import compact_provenance


ROOT = Path(__file__).parents[1]
SCHEMA = ROOT / "src" / "questdb" / "schema.sql"
VIEWS = ROOT / "src" / "questdb" / "views.sql"


def build_database(tmp_path: Path) -> sqlite3.Connection:
    """Create the schema, compact provenance as a build does, then add views."""
    path = tmp_path / "quest.db"
    connection = sqlite3.connect(path)
    connection.executescript(SCHEMA.read_text(encoding="utf-8"))
    connection.close()
    compact_provenance(path)
    connection = sqlite3.connect(path)
    connection.executescript(VIEWS.read_text(encoding="utf-8"))
    return connection


def test_expected_views_exist(tmp_path: Path) -> None:
    connection = build_database(tmp_path)
    views = {
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='view'"
        )
    }
    assert {
        "quest_full",
        "quest_text_detail",
        "quest_npc_detail",
        "quest_reward_detail",
        "quest_relation_detail",
        "quest_location_detail",
    } <= views


def test_quest_full_preserves_versions(tmp_path: Path) -> None:
    connection = build_database(tmp_path)
    connection.execute("INSERT INTO source_file VALUES (1, 'f')")
    connection.execute("INSERT INTO load_run VALUES (1, 't')")
    connection.execute("INSERT INTO quest_identity VALUES (11257, 2, 1)")
    connection.execute(
        "INSERT INTO quest_category VALUES (1181, '任务关闭', NULL, NULL, NULL, 1)"
    )
    sql = (
        "INSERT INTO quest (quest_id,version_no,conflict_flag,quest_name,category_id,"
        "source_file_id,source_row,load_run_id) "
        "VALUES (11257,?,1,?,1181,1,?,1)"
    )
    connection.execute(sql, (1, "孟浪多疑10", 6211))
    connection.execute(sql, (2, "孟浪多疑11", 6212))
    rows = connection.execute(
        "SELECT version_no,quest_name FROM quest_full WHERE quest_id=11257 ORDER BY version_no"
    ).fetchall()
    assert rows == [(1, "孟浪多疑10"), (2, "孟浪多疑11")]
    provenance = connection.execute(
        "SELECT DISTINCT source_file, run_id FROM quest_full WHERE quest_id=11257"
    ).fetchall()
    assert provenance == [("f", "t")]
    columns = {row[1] for row in connection.execute("PRAGMA table_info(quest)")}
    assert not {"raw_value", "raw_values_json", "source_file", "run_id"} & columns
    assert {"experience_formula", "source_file_id", "load_run_id"} <= columns


def test_views_do_not_pack_multivalue_rows_into_strings() -> None:
    sql = VIEWS.read_text(encoding="utf-8").lower()
    assert "group_concat" not in sql
