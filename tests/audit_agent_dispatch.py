"""Explicit audit census. Run separately from regular CI with pytest tests/audit_agent_dispatch.py."""

import inspect as reflection
import json
import os
from pathlib import Path

from test_unified_intelligence import inspect, run_chat, task, transport
from test_unified_intelligence import runtime as runtime_fixture

from jarvis.database.core import Base
from jarvis.router.ai_router import PROVIDER_REGISTRY
from jarvis.server.app import create_app
from jarvis.team.registry import team_registry
from jarvis.tools.base import Tool

runtime = runtime_fixture


def location(obj):
    path = Path(reflection.getsourcefile(obj)).resolve().relative_to(Path.cwd()).as_posix()
    return path + ":" + str(reflection.getsourcelines(obj)[1])


async def test_audit_dispatch(runtime):
    brain, script, url = runtime
    agents = {}
    tools = {}
    for toolname in brain.tools.list_names():
        obj = brain.tools.get(toolname)
        tools[toolname] = [
            location(type(obj)),
            location(type(obj).execute),
            type(obj).__name__,
            obj.metadata.category.value,
            obj.risk_level.value,
            obj.metadata.side_effects,
            type(obj).verify is not Tool.verify,
        ]
    result = {
        "agents": agents,
        "tools": tools,
        "roles": team_registry.list_logical_roles(),
        "plugins": brain._plugin_manager._loaded_plugins,
        "providers": list(PROVIDER_REGISTRY),
        "loaded": list(brain.router._providers),
        "tables": sorted(Base.metadata.tables),
        "primary": brain.router._primary_name,
    }
    app = create_app()
    schema = app.openapi()
    result["paths"] = {path: sorted(methods) for path, methods in schema["paths"].items()}
    async with transport() as client:
        for agent in team_registry.list_definitions():
            name = agent["name"]
            goal = "Analyze repository structure and review your findings for " + name
            script.plans[goal] = [task(0, name)]
            start = len(script.agent_calls)
            response = await run_chat(client, goal)
            plan = response["plan"]
            trace = await inspect(client, plan["id"])
            routed = [
                h["protocol"] for h in trace["artifacts"] if h["protocol"]["recipient"] == name
            ]
            called = any(a[0] == name for a in script.agent_calls[start:])
            complete = any(
                e["type"] == "agent.completed" and e["data"].get("agent_id") == name
                for e in trace["events"]
            )
            agents[name] = {
                "id": agent["agent_id"],
                "declared": agent["allowed_tools"],
                "source": location(team_registry.get_agent(name)),
                "permitted": routed[0]["permissions"] if routed else [],
                "ok": bool(called and complete and routed and plan["status"] == "completed"),
                "called": called,
                "status": plan["status"],
            }
        spawn_before = len(script.agent_calls)
        r = await client.post(
            "/api/agents/spawn", json={"task": "Simple greeting", "name": "Coding Agent"}
        )
        result["spawn"] = [
            r.status_code,
            r.json().get("success"),
            len(script.agent_calls) - spawn_before,
        ]
        r = await client.get("/api/agents/stats")
        result["stats"] = r.json()
        r = await client.get("/api/tools")
        result["tool_api_count"] = r.json()["count"]
        result["effective"] = {t["name"]: t["effective_risk_level"] for t in r.json()["tools"]}
    if path := os.environ.get("JARVIS_AUDIT_OUTPUT"):
        Path(path).write_text(json.dumps(result, indent=2), encoding="utf8")
    assert agents and all(agent["ok"] for agent in agents.values())
    assert len(result["roles"]) == 57
    assert result["tool_api_count"] == len(tools)
    assert result["spawn"] == [200, True, 1]
