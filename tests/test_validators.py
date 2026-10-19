from __future__ import annotations

from pathlib import Path

from game_ai_sdd.validators import _editor_refs, topo_order, validate_tasks


def test_validate_tasks_reports_coverage_and_cycles() -> None:
    tasks = [
        {
            "id": "T001",
            "story": "US1",
            "covers": ["AC-1.1"],
            "files": ["Assets/Game/A.cs"],
            "depends_on": ["T002"],
        },
        {
            "id": "T002",
            "story": None,
            "covers": [],
            "files": ["Assets/Game/B.cs"],
            "depends_on": ["T001"],
        },
    ]
    problems = validate_tasks(
        tasks,
        "### US1\n- AC-1.1 ok\n- AC-1.2 missing\n### US2\n- AC-2.1 missing",
    )
    assert any("依赖存在环" in problem for problem in problems)
    assert any("AC-1.2" in problem and "AC-2.1" in problem for problem in problems)
    assert any("US2" in problem for problem in problems)


def test_topo_order_preserves_dependencies() -> None:
    tasks = [
        {"id": "T003", "depends_on": ["T001"]},
        {"id": "T001", "depends_on": []},
        {"id": "T002", "depends_on": ["T001"]},
    ]
    assert [task["id"] for task in topo_order(tasks)] == ["T001", "T003", "T002"]


def test_editor_refs_do_not_mix_legacy_and_modular_assemblies(
    tmp_path: Path,
) -> None:
    (tmp_path / "UnityEditor.CoreModule.dll").touch()
    (tmp_path / "UnityEditor.dll").touch()
    refs = _editor_refs(tmp_path)
    assert str(tmp_path / "UnityEditor.CoreModule.dll") in refs
    assert str(tmp_path / "UnityEditor.dll") not in refs
