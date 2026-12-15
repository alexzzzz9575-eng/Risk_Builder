import asyncio
import json

from agent.loop import run_loop, tool_calls_from_message


def _tool(name):
    return {
        "type": "function",
        "function": {"name": name, "description": name, "parameters": {"type": "object", "properties": {}}},
    }


def test_native_tool_call_is_executed_and_the_final_reply_is_kept():
    seen = []

    def chat(messages, tools):
        seen.append((messages[-1]["role"], [tool["function"]["name"] for tool in tools]))
        if len(seen) == 1:
            return {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "function": {
                            "name": "create_sod_level",
                            "arguments": {"kind": "severity", "rank": 1, "name": "Minor"},
                        }
                    }
                ],
            }
        assert messages[-1]["role"] == "tool"
        assert messages[-1]["tool_name"] == "create_sod_level"
        assert json.loads(messages[-1]["content"])["created"]["name"] == "Minor"
        return {"role": "assistant", "content": "Created severity 1 Minor."}

    async def invoke(name, arguments):
        assert name == "create_sod_level"
        assert arguments["rank"] == 1
        return json.dumps({"created": {"name": "Minor"}})

    result = asyncio.run(
        run_loop(
            "Add a minor severity.",
            [_tool("create_sod_level")],
            invoke,
            chat,
        )
    )
    assert result.reply == "Created severity 1 Minor."
    assert result.steps[0]["tool"] == "create_sod_level"


def test_json_instruction_is_executed_when_the_model_has_no_tool_call():
    calls = []

    def chat(messages, _tools):
        if not calls:
            return {
                "role": "assistant",
                "content": '{"tool": "compute_matrix", "arguments": {}}',
            }
        return {"role": "assistant", "content": "Computed 4 risks."}

    async def invoke(name, arguments):
        calls.append((name, arguments))
        return json.dumps({"risk_count": 4})

    result = asyncio.run(run_loop("Compute it.", [_tool("compute_matrix")], invoke, chat))
    assert calls == [("compute_matrix", {})]
    assert result.reply == "Computed 4 risks."


def test_string_arguments_and_a_plain_reply():
    message = {
        "role": "assistant",
        "content": "Nothing to do.",
        "tool_calls": [{"function": {"name": "save_matrix", "arguments": '{"name": "Line trial"}'}}],
    }
    assert tool_calls_from_message(message) == [("save_matrix", {"name": "Line trial"})]
    assert tool_calls_from_message({"role": "assistant", "content": "Done."}) == []


def test_prior_turns_are_included_before_the_new_instruction():
    def chat(messages, _tools):
        assert [item["role"] for item in messages] == ["system", "user", "assistant", "user"]
        assert messages[1]["content"] == "Create a severity level."
        assert messages[2]["content"] == "Created severity 1 Minor."
        assert messages[3]["content"] == "Now compute it."
        return {"role": "assistant", "content": "Computed."}

    async def invoke(_name, _arguments):
        raise AssertionError("No tool should run.")

    result = asyncio.run(
        run_loop(
            "Now compute it.",
            [_tool("compute_matrix")],
            invoke,
            chat,
            history=[
                {"role": "user", "content": "Create a severity level."},
                {"role": "assistant", "content": "Created severity 1 Minor."},
            ],
        )
    )
    assert result.reply == "Computed."


def test_loop_stops_after_the_step_limit():
    def chat(_messages, _tools):
        return {
            "role": "assistant",
            "content": "",
            "tool_calls": [{"function": {"name": "list_assessments", "arguments": {}}}],
        }

    async def invoke(_name, _arguments):
        return "{}"

    result = asyncio.run(
        run_loop("Keep going.", [_tool("list_assessments")], invoke, chat, max_steps=2)
    )
    assert len(result.steps) == 2
    assert result.reply.startswith("Stopped after the maximum number of backend calls.")
