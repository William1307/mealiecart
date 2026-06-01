"""SQLite run-history persistence."""

from __future__ import annotations


async def test_create_and_get_run(db_ready):
    run_id = await db_ready.create_run("leclerc", status="RUNNING")
    run = await db_ready.get_run(run_id)
    assert run is not None
    assert run["store_id"] == "leclerc"
    assert run["status"] == "RUNNING"
    assert run["finished_at"] is None
    assert run["logs"] == []


async def test_terminal_status_stamps_finished_at(db_ready):
    run_id = await db_ready.create_run("leclerc")
    await db_ready.update_run(run_id, status="DONE")
    run = await db_ready.get_run(run_id)
    assert run["status"] == "DONE"
    assert run["finished_at"] is not None


async def test_non_terminal_status_does_not_stamp_finished_at(db_ready):
    run_id = await db_ready.create_run("leclerc")
    await db_ready.update_run(run_id, status="AWAITING_REVIEW")
    run = await db_ready.get_run(run_id)
    assert run["finished_at"] is None


async def test_recipes_list_is_json_roundtripped(db_ready):
    run_id = await db_ready.create_run("leclerc")
    await db_ready.update_run(run_id, recipes=["Soupe", "Gratin"])
    run = await db_ready.get_run(run_id)
    assert run["recipes"] == ["Soupe", "Gratin"]


async def test_add_log_attaches_to_run(db_ready):
    run_id = await db_ready.create_run("leclerc")
    await db_ready.add_log(run_id, "INFO", "started", "2026-06-01T00:00:00+00:00")
    await db_ready.add_log(run_id, "OK", "done", "2026-06-01T00:00:01+00:00")
    run = await db_ready.get_run(run_id)
    assert [l["message"] for l in run["logs"]] == ["started", "done"]
    assert run["logs"][0]["level"] == "INFO"


async def test_list_runs_newest_first(db_ready):
    first = await db_ready.create_run("leclerc")
    second = await db_ready.create_run("carrefour")
    runs = await db_ready.list_runs(limit=10)
    ids = [r["id"] for r in runs]
    # Newest (higher id) must come before older.
    assert ids.index(second) < ids.index(first)


async def test_get_missing_run_returns_none(db_ready):
    assert await db_ready.get_run(999_999) is None
