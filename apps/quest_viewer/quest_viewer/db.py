from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


REQUIRED_VIEWS = {
    "quest_full",
    "quest_text_detail",
    "quest_npc_detail",
    "quest_reward_detail",
    "quest_relation_detail",
    "quest_location_detail",
}

REQUIRED_TABLES = {
    "character_call_profile",
    "character_call_variant",
}


class ProvenanceRow:
    """A ``sqlite3.Row`` stand-in that shows provenance ids as their text values.

    The release database stores ``source_file_id`` and ``load_run_id`` and keeps
    the text in the ``source_file`` and ``load_run`` lookup tables. Rows that
    carry either id are returned with ``source_file`` / ``run_id`` in the same
    position, so callers see the same keys and values as before.
    """

    __slots__ = ("_keys", "_values", "_index")

    def __init__(self, keys: tuple[str, ...], values: tuple[object, ...]) -> None:
        self._keys = keys
        self._values = values
        self._index = {key: position for position, key in enumerate(keys)}

    def keys(self) -> list[str]:
        return list(self._keys)

    def __getitem__(self, key: int | str | slice) -> object:
        if isinstance(key, str):
            return self._values[self._index[key]]
        return self._values[key]

    def __iter__(self) -> Iterator[object]:
        return iter(self._values)

    def __len__(self) -> int:
        return len(self._values)

    def __eq__(self, other: object) -> bool:
        if isinstance(other, ProvenanceRow):
            return self._keys == other._keys and self._values == other._values
        return NotImplemented

    def __hash__(self) -> int:
        return hash((self._keys, self._values))

    def __repr__(self) -> str:
        return f"ProvenanceRow({dict(zip(self._keys, self._values))!r})"


_PROVENANCE_COLUMNS = {
    "source_file_id": ("source_file", "source_file"),
    "load_run_id": ("run_id", "load_run"),
}


def _provenance_lookups(connection: sqlite3.Connection) -> dict[str, dict[int, str]]:
    tables = {
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name IN ('source_file', 'load_run')"
        )
    }
    lookups: dict[str, dict[int, str]] = {}
    if "source_file" in tables:
        lookups["source_file_id"] = dict(
            connection.execute("SELECT source_file_id, source_file FROM source_file")
        )
    if "load_run" in tables:
        lookups["load_run_id"] = dict(
            connection.execute("SELECT load_run_id, run_id FROM load_run")
        )
    return lookups


def _provenance_row_factory(lookups: dict[str, dict[int, str]]):
    def factory(cursor: sqlite3.Cursor, row: tuple[object, ...]) -> object:
        names = tuple(column[0] for column in cursor.description)
        if not any(name in lookups for name in names):
            return sqlite3.Row(cursor, row)
        keys = []
        values = []
        for name, value in zip(names, row):
            if name in lookups:
                keys.append(_PROVENANCE_COLUMNS[name][0])
                values.append(lookups[name].get(value) if value is not None else None)
            else:
                keys.append(name)
                values.append(value)
        return ProvenanceRow(tuple(keys), tuple(values))

    return factory


def connect_readonly(database_path: Path) -> sqlite3.Connection:
    if not database_path.is_file():
        raise FileNotFoundError(f"任务数据库不存在：{database_path}")
    connection = sqlite3.connect(
        f"file:{database_path.as_posix()}?mode=ro",
        uri=True,
        check_same_thread=False,
    )
    connection.execute("PRAGMA query_only=ON")
    connection.row_factory = _provenance_row_factory(_provenance_lookups(connection))
    connection.execute("PRAGMA foreign_keys=ON")
    return connection


@contextmanager
def readonly_connection(database_path: Path) -> Iterator[sqlite3.Connection]:
    connection = connect_readonly(database_path)
    try:
        yield connection
    finally:
        connection.close()


def database_health(database_path: Path) -> dict[str, object]:
    with readonly_connection(database_path) as connection:
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        views = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='view'"
            )
        }
        missing_views = sorted(REQUIRED_VIEWS - views)
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        missing_tables = sorted(REQUIRED_TABLES - tables)
        quest_count = connection.execute(
            "SELECT COUNT(DISTINCT quest_id) FROM quest"
        ).fetchone()[0]
    return {
        "status": (
            "ok"
            if integrity == "ok" and not missing_views and not missing_tables
            else "failed"
        ),
        "mode": "read-only",
        "integrity": integrity,
        "missing_views": missing_views,
        "missing_tables": missing_tables,
        "quest_count": quest_count,
        "database": database_path.name,
    }
