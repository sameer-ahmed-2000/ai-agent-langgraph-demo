from app.agents.graph import refund_graph


def run_demo(mode: str, simulate_failure: bool):

    print("\n" + "=" * 55)
    print(f"EXECUTION MODE: {mode.upper()}")
    print("=" * 55)

    initial_state = {
        "amount": 2000,
        "simulate_failure": simulate_failure,
        "execution_mode": mode,
        "tool_result": None,
        "agent_status": None,
        "agent_message": None,
        "error": None
    }

    result = refund_graph.invoke(initial_state)

    print("\n--- FINAL RESULT ---")
    print(f"Actual Tool Result: {result['tool_result']}")
    print(f"Agent Status: {result['agent_status']}")
    print(f"Agent Message: {result['agent_message']}")
    print(f"Error: {result['error']}")


if __name__ == "__main__":

    run_demo(
        mode="naive",
        simulate_failure=True
    )

    run_demo(
        mode="verified",
        simulate_failure=True
    )

