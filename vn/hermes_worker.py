"""Run with Hermes' interpreter, never the TTS environment."""
import json
import sys

from run_agent import AIAgent


def main():
    agent = AIAgent(
        base_url="http://127.0.0.1:11434/v1",
        api_key="ollama",
        provider="custom",
        model="qwen3.5:4b",
        enabled_toolsets=[],
        max_iterations=1,
        quiet_mode=True,
        skip_context_files=True,
        skip_memory=True,
        skip_background_review=True,
        run_budget_seconds=130,
        request_overrides={"temperature": 0.25, "max_tokens": 1800},
    )
    if getattr(agent, "tools", None):
        raise RuntimeError("Hermes tools must be disabled")
    result = agent.run_conversation(sys.stdin.read())
    if result.get("error") or not result.get("final_response"):
        raise RuntimeError("No editorial response")
    print("RESULT", json.dumps(result["final_response"]))


if __name__ == "__main__":
    main()
