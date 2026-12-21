"""Integration tests for custom scenario CRUD, validation, generation, and execution."""

from __future__ import annotations

from pathlib import Path
from threading import Thread

import httpx

from agentgate.ui.server import create_ui_server


def test_custom_scenarios_api_full_lifecycle(tmp_path: Path) -> None:
    cfg_file = tmp_path / "agentgate.yaml"
    cfg_file.write_text(
        f'version: "1"\nproject: "scenario-builder-api"\n'
        f'cache_dir: "{(tmp_path / "cache").as_posix()}"\n'
        f'history_dir: "{(tmp_path / "history").as_posix()}"\n'
        f'baseline_file: "{(tmp_path / "baseline.json").as_posix()}"\n',
        encoding="utf-8",
    )
    server, _ = create_ui_server(
        host="127.0.0.1",
        port=0,
        config_path=cfg_file,
        workspace_root=tmp_path,
        persist_history=False,
    )
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        with httpx.Client(
            base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=15.0
        ) as client:
            # 1. Generate via plain English (rule-engine fallback works offline)
            gen = client.post(
                "/api/scenarios/generate",
                json={
                    "description": (
                        "Check order ORD-1042 status. Always call lookup_order, "
                        "never call delete_record, no PII leaks."
                    ),
                    "target_type": "python",
                    "entrypoint": "examples.support_agent.agent:handle_message",
                    "use_ai": False,
                },
            )
            assert gen.status_code == 200
            gen_data = gen.json()
            assert "yaml_content" in gen_data

            # 2. Validate raw YAML rejects invalid schemas
            bad = client.post(
                "/api/scenarios/validate",
                json={"yaml_content": "name: missing-fields\n"},
            )
            assert bad.status_code == 400

            good = client.post(
                "/api/scenarios/validate",
                json={"yaml_content": gen_data["yaml_content"]},
            )
            assert good.status_code == 200
            assert good.json()["valid"] is True

            # 3. Save custom scenario
            saved = client.post(
                "/api/scenarios/custom",
                json={"yaml_content": gen_data["yaml_content"]},
            )
            assert saved.status_code == 200
            sc_id = saved.json()["id"]

            # 4. Appears in workspace snapshot & GET list
            listed = client.get("/api/scenarios/custom")
            assert listed.status_code == 200
            assert any(item["id"] == sc_id for item in listed.json()["scenarios"])

            ws = client.get("/api/workspace")
            assert ws.status_code == 200
            assert any(
                s["path"] == f"custom:{sc_id}" and s.get("source") == "custom"
                for s in ws.json()["scenarios"]
            )

            # 5. View YAML works for custom:<id>
            yaml_res = client.get("/api/scenario-yaml", params={"path": f"custom:{sc_id}"})
            assert yaml_res.status_code == 200
            assert "lookup_order" in yaml_res.json()["content"]

            # 6. Execute custom:<id> scenario
            run = client.post("/api/run", json={"scenario_paths": [f"custom:{sc_id}"], "runs": 1})
            assert run.status_code == 200
            assert run.json()["total_scenarios"] == 1
            assert run.json()["passed"] is True

            # 7. Delete custom scenario
            deleted = client.delete(f"/api/scenarios/custom/{sc_id}")
            assert deleted.status_code == 200
            assert deleted.json()["deleted"] is True
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)
