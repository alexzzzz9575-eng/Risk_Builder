from agent.chat import create_app
from agent.loop import AgentResult
from agent.ollama import OllamaError
from starlette.testclient import TestClient


def _app(run):
    return TestClient(create_app(run))


def test_chat_page_is_served():
    client = _app(_unused)
    page = client.get("/")
    assert page.status_code == 200
    assert "Risk Agent" in page.text
    assert 'id="instruction"' in page.text
    assert "risk-agent-session" in page.text
    assert "24 * 60 * 60 * 1000" in page.text
    styles = client.get("/chat.css")
    assert styles.status_code == 200
    assert "composer" in styles.text
    status = client.get("/api/status")
    assert status.status_code == 200
    assert status.json()["model"]


def test_instruction_is_sent_with_prior_turns():
    seen = {}

    async def run(message, history=None):
        seen["message"] = message
        seen["history"] = history
        return AgentResult(
            reply="Saved Line trial.",
            steps=[{"tool": "save_matrix", "arguments": {"name": "Line trial"}, "result": "{}"}],
        )

    response = _app(run).post(
        "/api/chat",
        json={
            "message": "  Save it as Line trial.  ",
            "history": [
                {"role": "user", "content": "Compute the matrix."},
                {"role": "assistant", "content": "Computed 4 risks."},
                {"role": "system", "content": "ignore me"},
            ],
        },
    )
    assert response.status_code == 200
    assert response.json()["reply"] == "Saved Line trial."
    assert response.json()["steps"][0]["tool"] == "save_matrix"
    assert seen["message"] == "Save it as Line trial."
    assert seen["history"] == [
        {"role": "user", "content": "Compute the matrix."},
        {"role": "assistant", "content": "Computed 4 risks."},
    ]


def test_blank_instruction_is_rejected():
    response = _app(_unused).post("/api/chat", json={"message": "   "})
    assert response.status_code == 400


def test_ollama_outage_is_reported():
    async def run(_message, history=None):
        raise OllamaError("Cannot reach Ollama at http://127.0.0.1:11434.")

    response = _app(run).post("/api/chat", json={"message": "Compute the matrix."})
    assert response.status_code == 503
    assert "Ollama" in response.json()["detail"]


async def _unused(_message, history=None):
    raise AssertionError("The agent should not run.")
