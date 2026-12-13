"""Denial, bounds, consent and verification tests for the local runtime."""

import base64
import io

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from jarvis.engineering.arithmetic import examples, propose, verify_answer
from jarvis.providers.openvino_local import OpenVINOLocalProvider
from jarvis.router.ai_router import AIRouter
from jarvis.server.auth import AuthPrincipal, get_current_principal, local_owner_principal
from jarvis.server.routes import vision
from jarvis.vision.local_compare import compare_faces, decode_image
from jarvis.voice.wake_word import WakeWordDetector

CASES = "assert total(1, 0) == 1\nassert total(-5, 4) == -1"
GOOD = "def total(x,y):\n    return x + y\n"


def test_repair_preserves_comments_and_checks_competing_results():
    source = GOOD.replace("+", "*") + "# retain\n"
    candidate, count = propose(source, CASES)
    assert count == 2 and candidate == GOOD + "# retain\n"
    verify_answer(candidate.replace("    return", '    "Sum"\n    return'), CASES)
    with pytest.raises(ValueError):
        verify_answer(source, CASES)
    with pytest.raises(ValueError):
        propose(candidate, CASES)
    with pytest.raises(ValueError):
        propose(source, "assert total(1,0) == 1\nassert total(2,0) == 2")


@pytest.mark.parametrize(
    "source",
    [
        "def total(x,y): return run(x) + y",
        "def total(x,y): return x ** y",
        "def total(x,y): return x - y\nrun()",
        "@run\ndef total(x,y): return x - y",
        "def total(x,y):\n    assert x == 2\n    return x - y",
    ],
)
def test_repair_denies_unknown_code(source):
    with pytest.raises(ValueError):
        propose(source, CASES)
    with pytest.raises(ValueError):
        verify_answer(source, CASES)
    with pytest.raises(ValueError):
        examples(CASES + "\nassert total(3, side_effect()) == 3")


async def test_local_only_explicit_destination_is_enforced():
    router = AIRouter()
    with pytest.raises(PermissionError):
        await router.chat([], provider="openrouter", privacy_local_only=True)
    with pytest.raises(PermissionError):
        await anext(router.chat_stream([], provider="groq", privacy_local_only=True))


async def test_absent_model_fails_without_downloading(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENVINO_LLM_PATH", str(tmp_path))
    provider = OpenVINOLocalProvider()
    assert not (await provider.health_check()).available
    with pytest.raises(ConnectionError):
        await provider.chat([])
    assert not list(tmp_path.iterdir())
    monkeypatch.setenv("OPENVINO_LLM_TIMEOUT_SECONDS", "0")
    with pytest.raises(ValueError):
        OpenVINOLocalProvider()


async def test_wake_word_boundary_cooldown_and_stop():
    detector = WakeWordDetector(cooldown_seconds=60)
    received = []
    detector.on_wake(received.append)
    assert not await detector.accept_transcript("hey jarvis", show_window=False)
    detector._active = True
    assert not await detector.accept_transcript("Jarvisson", show_window=False)
    assert await detector.accept_transcript("HEY, Jarvis!", show_window=False)
    assert not await detector.accept_transcript("Hey Jarvis", show_window=False)
    detector.stop()
    assert received == ["hey, jarvis!"]
    assert not await detector.accept_transcript("Hey Jarvis", show_window=False)


def test_local_image_limits_and_consent_fail_closed(monkeypatch):
    with pytest.raises(PermissionError):
        compare_faces("", "", consent=False)
    with pytest.raises(ValueError):
        decode_image("not a base64 image")
    image = io.BytesIO()
    Image.new("L", (8193, 1)).save(image, format="PNG")
    with pytest.raises(ValueError):
        decode_image(base64.b64encode(image.getvalue()).decode())
    monkeypatch.delenv("JARVIS_YUNET_MODEL", raising=False)
    with pytest.raises(RuntimeError):
        compare_faces("", "", consent=True)


def test_non_owner_cannot_reach_host_vision():
    app = FastAPI()
    app.include_router(vision.router)
    app.dependency_overrides[get_current_principal] = lambda: AuthPrincipal(2, "user", "user", 1)
    with TestClient(app) as client:
        for operation in ("screenshot", "errors", "find", "face-comparison"):
            assert client.post("/vision/" + operation, json={}).status_code == 403
        assert client.get("/vision/uia-inspect").status_code == 403


def test_consent_and_locality(monkeypatch):
    app = FastAPI()
    app.include_router(vision.router)
    app.dependency_overrides[get_current_principal] = local_owner_principal
    payload = {"image1_b64": "eA==", "image2_b64": "eA==", "consent": True}
    route = "/vision/face-comparison"
    monkeypatch.delenv("JARVIS_YUNET_MODEL", raising=False)
    with TestClient(app) as client:
        assert client.post(route, json=payload).status_code == 403
    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        assert client.post(route, json=dict(payload, consent=False)).status_code == 403
        assert client.post(route, json=dict(payload, consent="yes")).status_code == 422
        assert client.post(route, json=payload).status_code == 503


def test_screen_analysis_waits_for_capture_approval(monkeypatch):
    approvals = []

    async def pending(request, capture, principal, *, analysis):
        approvals.append((request.url.path, analysis, capture.approval_id))
        return {"status": "awaiting_approval", "approval_id": "pending"}

    monkeypatch.setattr(vision, "capture_authorized", pending)
    app = FastAPI()
    app.include_router(vision.router)
    app.dependency_overrides[get_current_principal] = local_owner_principal
    with TestClient(app) as client:
        for op in ("screenshot", "errors", "find"):
            path = "/vision/" + op
            result = client.post(path, json={"approval_id": "check"})
            assert result.json()["status"] == "awaiting_approval"
            endpoint, analysis, token = approvals[-1]
            assert endpoint == analysis["operation"] == path and token == "check"
            assert analysis["provider"] and analysis["query"] and "model" in analysis
    assert len({entry[1]["query"] for entry in approvals}) == 3


def test_numeric_contract_declines_ambiguity_and_mixed_units():
    from jarvis.team.numeric_requests import numeric_request, unsupported_contact_fields

    assert numeric_request("Analytics Agent", "Change from -3 to -8") == (
        "Change",
        "calculator",
        {"expression": "(-8) - (-3)"},
    )
    for goal in ("Total 3 EUR and 4 USD", "Total 1 and 2 then send mail", "Total 3 and NaN"):
        assert numeric_request("Finance Agent", goal) is None
    assert numeric_request("Coding Agent", "Total 1 and 2") is None
    assert numeric_request("Finance Agent", "Total 2.05, 1.50") == (
        "Total",
        "calculator",
        {"expression": "2.05 + 1.50"},
    )
    assert numeric_request("Data Science Agent", "Median of 1, 5, 8") == (
        "median",
        "analyze_dataset",
        {"input": {"values": [1, 5, 8]}},
    )
    assert unsupported_contact_fields("Pat requests a demo.", "Pat, 123-444-5555")
    assert unsupported_contact_fields("Pat requests a demo.", "pat@example.invalid")
    assert not unsupported_contact_fields("Pat, pat@example.invalid.", "pat@example.invalid")
