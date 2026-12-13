"""Representative unit and integration verification for specialist agents."""

from __future__ import annotations

import pytest

from jarvis.team import team_registry
from jarvis.tools.builtin.domain_workflow_tools import (
    DataScienceTool,
    MachineLearningTool,
    MeetingTool,
    get_domain_workflow_tools,
)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("name", "role_code"),
    [
        ("Data Science Agent", "A37"),
        ("Machine Learning Agent", "A38"),
        ("Meeting Agent", "A41"),
        ("Market Research Agent", "A54"),
        ("Product Manager Agent", "A39"),
        ("Project Manager Agent", "A40"),
        ("Customer Support Agent", "A46"),
        ("Sales Agent", "A47"),
        ("CRM Agent", "A48"),
        ("HR Agent", "A49"),
        ("Travel Agent", "A52"),
        ("Health Agent", "A29"),
        ("Legal Research Agent", "A50"),
        ("Medical Research Agent", "A51"),
    ],
)
async def test_specialist_registration_contract(name: str, role_code: str) -> None:
    agent_class = team_registry.get_agent(name)
    assert agent_class is not None
    definition = agent_class().get_definition()
    assert definition.agent_id == f"spec_{name.lower().replace(' ', '_').replace('/', '_')}"
    assert definition.capabilities
    assert definition.allowed_tools
    assert definition.timeout_s > 0
    assert definition.token_budget > 0
    assert definition.supports_cancellation is True
    assert definition.input_schema["required"] == ["task"]
    assert definition.output_schema["required"] == ["content", "status"]
    role = team_registry.resolve_role(role_code)
    assert role is not None
    assert role["mapped_to"] == name


@pytest.mark.asyncio
async def test_data_science_tool_returns_verified_statistics() -> None:
    result = await DataScienceTool().execute(input={"values": [1, 2, 3, 4, 5]})
    assert result.success
    assert result.output["result"]["mean"] == 3.0
    assert result.output["result"]["median"] == 3.0
    assert result.output["result"]["count"] == 5


@pytest.mark.asyncio
async def test_ml_tool_calculates_confusion_metrics() -> None:
    result = await MachineLearningTool().execute(
        input={"labels": [1, 1, 0, 0], "predictions": [1, 0, 0, 1]}
    )
    assert result.success
    assert result.output["result"]["accuracy"] == 0.5
    assert result.output["result"]["confusion_matrix"] == {"tp": 1, "fp": 1, "tn": 1, "fn": 1}


@pytest.mark.asyncio
async def test_meeting_tool_structures_notes() -> None:
    result = await MeetingTool().execute(
        input={"notes": "Decision: ship Friday\nAction: owner to test\nAny blockers?"}
    )
    assert result.success
    assert result.output["result"]["decisions"] == ["Decision: ship Friday"]
    assert result.output["result"]["action_items"] == ["Action: owner to test"]
    assert result.output["result"]["open_questions"] == ["Any blockers?"]


@pytest.mark.asyncio
async def test_domain_tool_validation_and_unique_tools() -> None:
    tools = get_domain_workflow_tools("health", "travel")
    assert [tool.name for tool in tools] == ["build_wellness_plan", "draft_travel_itinerary"]
    assert len({tool.name for tool in tools}) == 2

    invalid = await DataScienceTool().execute(input={"values": []})
    assert invalid.success is False
    assert "Invalid analyze_dataset payload" in (invalid.error or "")
