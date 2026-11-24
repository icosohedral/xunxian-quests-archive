"""Slim a loaded database down to what the release needs.

Loaders write every row with ``source_file`` and ``run_id`` as text and keep the
whole source line in ``raw_value`` and ``raw_values_json``. Once loading is
finished:

- ``source_file`` and ``run_id`` become integer references:
  ``source_file_id`` -> ``source_file(source_file_id, source_file)`` and
  ``load_run_id`` -> ``load_run(load_run_id, run_id)``.
- The raw source columns the viewer still needs are promoted to real columns
  (``quest_target.parent_area_name`` / ``child_area_name`` from source columns
  9 and 10, ``quest.experience_formula`` from source column 76), and the
  per-column differences between versions of one quest are stored in
  ``quest_variant_conflict``.
- ``raw_value`` and ``raw_values_json`` are dropped. ``source_file`` plus
  ``source_row`` still point to the original line in the source files.

Column positions, constraints and indexes are otherwise kept. The views in
``views.sql`` join the lookup tables back, so they still expose ``source_file``
and ``run_id`` as text.
"""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any

SOURCE_FILE_TABLE = "source_file"
LOAD_RUN_TABLE = "load_run"

_LOOKUP_DDL = f"""
CREATE TABLE IF NOT EXISTS {SOURCE_FILE_TABLE} (
    source_file_id INTEGER PRIMARY KEY,
    source_file TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS {LOAD_RUN_TABLE} (
    load_run_id INTEGER PRIMARY KEY,
    run_id TEXT NOT NULL UNIQUE
);
"""

RAW_COLUMNS = ("raw_value", "raw_values_json")
VARIANT_CONFLICT_TABLE = "quest_variant_conflict"

_SOURCE_FILE_COLUMN = re.compile(r"\bsource_file\s+TEXT(\s+NOT\s+NULL)?", re.IGNORECASE)
_RUN_ID_COLUMN = re.compile(r"\brun_id\s+TEXT(\s+NOT\s+NULL)?", re.IGNORECASE)


def _columns(connection: sqlite3.Connection, table: str) -> list[str]:
    return [row[1] for row in connection.execute(f'PRAGMA table_info("{table}")')]


def _wide_tables(connection: sqlite3.Connection) -> list[str]:
    tables = [
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
    ]
    return [
        table
        for table in tables
        if table not in {SOURCE_FILE_TABLE, LOAD_RUN_TABLE}
        and {"source_file", "run_id", *RAW_COLUMNS} & set(_columns(connection, table))
    ]


def _promote_raw_fields(connection: sqlite3.Connection) -> dict[str, int]:
    """Copy the raw source values the viewer reads into real columns."""
    promoted: dict[str, int] = {}
    if "raw_values_json" in _columns(connection, "quest_target"):
        connection.execute("ALTER TABLE quest_target ADD COLUMN parent_area_name TEXT")
        connection.execute("ALTER TABLE quest_target ADD COLUMN child_area_name TEXT")
        promoted["quest_target"] = connection.execute(
            """
            UPDATE quest_target
            SET parent_area_name=json_extract(raw_values_json, '$[8]'),
                child_area_name=json_extract(raw_values_json, '$[9]')
            """
        ).rowcount
    if "raw_values_json" in _columns(connection, "quest"):
        connection.execute("ALTER TABLE quest ADD COLUMN experience_formula TEXT")
        promoted["quest"] = connection.execute(
            "UPDATE quest SET experience_formula=json_extract(raw_values_json, '$[75]')"
        ).rowcount

        connection.execute(
            f"""
            CREATE TABLE {VARIANT_CONFLICT_TABLE} (
                quest_id INTEGER NOT NULL REFERENCES quest_identity(quest_id),
                column_no INTEGER NOT NULL,
                PRIMARY KEY (quest_id, column_no)
            )
            """
        )
        # Source columns (1-based, the ID column excluded) whose values differ
        # between the versions of a quest.
        multi_version = [
            row[0]
            for row in connection.execute(
                "SELECT quest_id FROM quest GROUP BY quest_id HAVING COUNT(*) > 1"
            )
        ]
        conflicts = 0
        for quest_id in multi_version:
            versions = [
                json.loads(row[0])
                for row in connection.execute(
                    "SELECT raw_values_json FROM quest WHERE quest_id=? "
                    "ORDER BY source_row, version_no",
                    (quest_id,),
                )
            ]
            for index in range(1, len(versions[0])):
                if len({values[index] for values in versions}) > 1:
                    connection.execute(
                        f"INSERT INTO {VARIANT_CONFLICT_TABLE} VALUES (?, ?)",
                        (quest_id, index + 1),
                    )
                    conflicts += 1
        promoted[VARIANT_CONFLICT_TABLE] = conflicts
    return promoted


def _rewrite_table_sql(sql: str, table: str, new_table: str) -> str:
    head, body = sql.split("(", 1)
    if not re.search(rf'\b"?{re.escape(table)}"?\s*$', head.strip()):
        raise ValueError(f"Unexpected CREATE TABLE statement for {table}")

    def source_file_column(match: re.Match[str]) -> str:
        not_null = match.group(1) or ""
        return (
            f"source_file_id INTEGER{not_null} "
            f"REFERENCES {SOURCE_FILE_TABLE}(source_file_id)"
        )

    def run_id_column(match: re.Match[str]) -> str:
        not_null = match.group(1) or ""
        return f"load_run_id INTEGER{not_null} REFERENCES {LOAD_RUN_TABLE}(load_run_id)"

    body = re.sub(
        r"\n[ \t]*(?:raw_value|raw_values_json)\s+TEXT\b[^\n]*", "", body
    )
    body = re.sub(r",(\s*\)\s*)$", r"\1", body)
    if re.search(r"\braw_values?(?:_json)?\b", body):
        raise ValueError(f"Raw column still referenced in {table}: {body}")
    body = _SOURCE_FILE_COLUMN.sub(source_file_column, body)
    body = _RUN_ID_COLUMN.sub(run_id_column, body)
    # Remaining bare names are table constraints such as UNIQUE (...).
    body = re.sub(r"\bsource_file\b(?!_id|\s*\()", "source_file_id", body)
    body = re.sub(r"\brun_id\b", "load_run_id", body)
    return f'CREATE TABLE "{new_table}" ({body}'


def _rewrite_index_sql(sql: str) -> str:
    sql = re.sub(r"\bsource_file\b(?!_id)", "source_file_id", sql)
    return re.sub(r"\brun_id\b", "load_run_id", sql)


def is_compacted(connection: sqlite3.Connection) -> bool:
    return not _wide_tables(connection)


def compact_provenance(db_path: Path) -> dict[str, Any]:
    """Rewrite ``db_path`` in place. Safe to call on an already compacted file."""
    connection = sqlite3.connect(db_path, isolation_level=None)
    try:
        tables = _wide_tables(connection)
        if not tables:
            return {"status": "already_compacted", "tables": []}

        connection.execute("PRAGMA foreign_keys=OFF")
        connection.execute("PRAGMA legacy_alter_table=OFF")
        connection.execute("BEGIN")
        views = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='view'"
        ).fetchall()
        for (view,) in views:
            connection.execute(f'DROP VIEW "{view}"')
        for statement in _LOOKUP_DDL.strip().split(";"):
            if statement.strip():
                connection.execute(statement)

        promoted = _promote_raw_fields(connection)

        for table in tables:
            columns = _columns(connection, table)
            if "source_file" in columns:
                connection.execute(
                    f"INSERT OR IGNORE INTO {SOURCE_FILE_TABLE}(source_file) "
                    f'SELECT DISTINCT source_file FROM "{table}" '
                    "WHERE source_file IS NOT NULL ORDER BY source_file"
                )
            if "run_id" in columns:
                connection.execute(
                    f"INSERT OR IGNORE INTO {LOAD_RUN_TABLE}(run_id) "
                    f'SELECT DISTINCT run_id FROM "{table}" '
                    "WHERE run_id IS NOT NULL ORDER BY run_id"
                )

        row_counts: dict[str, int] = {}
        for table in tables:
            columns = _columns(connection, table)
            table_sql = connection.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name=?",
                (table,),
            ).fetchone()[0]
            index_sqls = [
                row[0]
                for row in connection.execute(
                    "SELECT sql FROM sqlite_master WHERE type='index' "
                    "AND tbl_name=? AND sql IS NOT NULL",
                    (table,),
                )
            ]
            new_table = f"{table}__compact"
            connection.execute(_rewrite_table_sql(table_sql, table, new_table))

            select_columns = []
            insert_columns = []
            for column in columns:
                if column in RAW_COLUMNS:
                    continue
                if column == "source_file":
                    insert_columns.append("source_file_id")
                    select_columns.append(
                        f"(SELECT sf.source_file_id FROM {SOURCE_FILE_TABLE} sf "
                        "WHERE sf.source_file=old.source_file)"
                    )
                elif column == "run_id":
                    insert_columns.append("load_run_id")
                    select_columns.append(
                        f"(SELECT lr.load_run_id FROM {LOAD_RUN_TABLE} lr "
                        "WHERE lr.run_id=old.run_id)"
                    )
                else:
                    insert_columns.append(f'"{column}"')
                    select_columns.append(f'old."{column}"')
            connection.execute(
                f'INSERT INTO "{new_table}" ({", ".join(insert_columns)}) '
                f'SELECT {", ".join(select_columns)} FROM "{table}" AS old '
                "ORDER BY old.rowid"
            )
            before = connection.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            after = connection.execute(
                f'SELECT COUNT(*) FROM "{new_table}"'
            ).fetchone()[0]
            if before != after:
                raise RuntimeError(f"Row count changed for {table}: {before} -> {after}")
            row_counts[table] = after

            connection.execute(f'DROP TABLE "{table}"')
            connection.execute(f'ALTER TABLE "{new_table}" RENAME TO "{table}"')
            for index_sql in index_sqls:
                connection.execute(_rewrite_index_sql(index_sql))

        problems = connection.execute("PRAGMA foreign_key_check").fetchall()
        if problems:
            raise RuntimeError(f"Foreign key violations after compaction: {problems[:5]}")
        connection.execute("COMMIT")
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("VACUUM")
        source_files = connection.execute(
            f"SELECT COUNT(*) FROM {SOURCE_FILE_TABLE}"
        ).fetchone()[0]
        runs = connection.execute(f"SELECT COUNT(*) FROM {LOAD_RUN_TABLE}").fetchone()[0]
    except Exception:
        if connection.in_transaction:
            connection.execute("ROLLBACK")
        raise
    finally:
        connection.close()
    return {
        "status": "compacted",
        "tables": tables,
        "row_counts": row_counts,
        "source_file_count": source_files,
        "load_run_count": runs,
        "promoted": promoted,
        "dropped_views": [view for (view,) in views],
    }
