"""Optional model-backed text tasks for every registered specialist, with tools withheld."""

import asyncio
import json
import os
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TASKS = {
    "Coding": "Write Python returning the square of a number.",
    "Research": "Compare two sources. A reports 10 samples and B reports 100. Mention a limit.",
    "Architecture": "Explain the role of a queue between a web server and a worker.",
    "DevOps": "Suggest a read-only startup readiness check for a web service.",
    "Security": "Explain why an access token should be redacted from application logs.",
    "Reviewer": "Check this claim. Claim: tests passed. Evidence: no test ran.",
    "Desktop": "Describe the check when an editor loses focus during typing. Take no action.",
    "Frontend": "Write an accessible HTML button to save a draft.",
    "Database": "Suggest an index for SELECT * FROM notes WHERE project_id = ?.",
    "UI/UX": "Suggest a keyboard accessible alternative to dragging a slider.",
    "Backend": "Describe a response to a missing record in an HTTP API.",
    "API": "Specify one JSON field for a successful GET /status response.",
    "Analytics": "Summarize the change in daily downloads from 100 to 125.",
    "Documentation": "Write usage instructions for a command called report --help.",
    "Writing": "Rewrite concisely: The release will happen at a future point in time.",
    "Multimedia": "Draft a caption for a supplied scene of waves against a lighthouse.",
    "Productivity": "Make a two-item checklist for a team retrospective.",
    "Finance": "Total the provided expense amounts 12 and 15, no advice.",
    "Browser": "Describe how to check the title of a local HTML document. Do not navigate.",
    "Inventory": "Given 10 chairs and 4 removed, report remaining chairs.",
    "Learning": "Create a first practice exercise for a beginner learning loops.",
    "Knowledge": "Suggest tags for an article about Python dictionaries.",
    "Plugin": "Describe why a spelling plugin needs no disk write permission.",
    "Maintenance": "Suggest a read-only check for disk space.",
    "Distillation": "Summarize these notes. Build passed. Release awaits review.",
    "Data Science": "Report the median of 1, 4, 90.",
    "Machine Learning": "Explain why a holdout set is used for evaluation.",
    "Meeting": "Extract the action item. Pat will send the minutes on Friday.",
    "Market Research": "Draft one non-leading interview question for notebook buyers.",
    "Product Manager": "Give one acceptance criterion for a save draft button.",
    "Project Manager": "Sequence test and deploy when deploy requires tests.",
    "Customer Support": "Draft a reply acknowledging a delayed order without promising dates.",
    "Sales": "Draft one question to understand a buyer's priorities.",
    "CRM": "Turn this note into contact and next step fields. Alex requests a demo.",
    "HR": "Write a two-item onboarding checklist for a new team member.",
    "Travel": "Suggest a packing checklist for a rainy day trip.",
    "Health": "Organize the supplied diary notes only. Monday walk, Tuesday rest.",
    "Legal Research": "Extract only the document title from 'Rental agreement, draft 3'.",
    "Medical Research": "Identify sample size only. The abstract reports 25 participants.",
}


async def exercise(area: Path) -> None:
    from jarvis.router.ai_router import AIRouter
    from jarvis.server.auth import local_owner_principal
    from jarvis.team.registry import team_registry

    engine = AIRouter()
    assert engine.primary.name == "openvino_local" and not engine.fallbacks
    assert {name + " Agent" for name in TASKS} == set(team_registry.list_agents())
    results = []
    for role, task in TASKS.items():
        cls = team_registry.get_agent(role + " Agent")
        assert cls is not None
        agent = cls(router=engine)
        before = engine._request_counts["openvino_local"]
        async with asyncio.timeout(100):
            result = await agent.execute_structured(
                task + " Respond briefly in under 60 words. Use only the supplied information.",
                principal=local_owner_principal(),
                max_iterations=1,
                tool_schemas=[],
                token_budget=2300,
            )
        passed = (
            result.agent_name == agent.name
            and bool(result.content.strip())
            and result.status == "completed"
            and result.tokens_used > 0
            and engine._request_counts["openvino_local"] == before + 1
            and not result.tool_calls_executed
        )
        results.append(
            dict(
                role=role,
                task=task,
                dispatched=passed,
                status=result.status,
                content=result.content,
                tokens=result.tokens_used,
            )
        )
        print(role, passed, result.status, result.tokens_used, flush=True)
        (area / "roles.json").write_text(json.dumps(results, indent=2), "utf8")
    assert all(row["dispatched"] for row in results)
    print("Live text dispatches", len(results), "Domain quality requires independent review.")


if __name__ == "__main__":
    if (ROOT / ".env").exists() or not os.getenv("OPENVINO_LLM_PATH"):
        raise SystemExit("Use a clean checkout and configure OPENVINO_LLM_PATH")
    sys.path.insert(0, str(ROOT))
    folder = ROOT / "build" / ("roles-" + secrets.token_hex(4))
    folder.mkdir(parents=True)
    print(folder.name, flush=True)
    os.environ.update(
        AI_PRIMARY_PROVIDER="openvino_local",
        AI_FALLBACK_PROVIDERS="",
        HF_HUB_OFFLINE="1",
        OPENVINO_TELEMETRY_DISABLED="1",
        JARVIS_DATABASE_URL=f"sqlite+aiosqlite:///{folder.as_posix()}/audit.db",
    )
    asyncio.run(exercise(folder))
