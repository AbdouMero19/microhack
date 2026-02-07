import os
import uuid
from langchain_core.messages import HumanMessage, AIMessage
from src.graph.graph import build_agent_graph , get_checkpointer
from src.utils.auth_tools import login_and_store_tokens
from src.utils.token_store import clear_tokens, load_tokens


def run_cli() -> None:
    # -------------------------------
    # Authentication bootstrap
    # -------------------------------
    admin_email = os.getenv("ADMIN_EMAIL", "admin@apcs-port.dz")
    admin_password = os.getenv("ADMIN_PASSWORD", "Admin@APCS2026!")

    # Reset runtime tokens on CLI start
    clear_tokens()
    tokens = load_tokens()
    access_token = (tokens.get("API_ACCESS_TOKEN") or os.getenv("API_ACCESS_TOKEN", "")).strip()
    refresh_token = (tokens.get("API_REFRESH_TOKEN") or os.getenv("API_REFRESH_TOKEN", "")).strip()
    csrf_token = (tokens.get("API_CSRF_TOKEN") or os.getenv("API_CSRF_TOKEN", "")).strip()

    if not (access_token and refresh_token and csrf_token):
        ok = login_and_store_tokens(admin_email, admin_password)
        if not ok:
            print("⚠️  Warning: Login failed. Requests may be unauthorized.")
    else:
        print("🔐 Using existing auth tokens from runtime store")

    # -------------------------------
    # CLI startup
    # -------------------------------
    print("🚢 Port Logistics Assistant (type 'exit' to quit)")

    user_id = "714bb2f3-fd4c-49f6-b583-932f35854a2c"
    user_role = "CARRIER"

    existing_thread = input("Thread ID (leave blank for new): ").strip()
    thread_id = existing_thread or str(uuid.uuid4())

    if existing_thread:
        print(f"🔁 Resuming thread: {thread_id}")
    else:
        print(f"🆕 Starting new thread: {thread_id}")

    # -------------------------------
    # Build & compile graph ONCE
    # -------------------------------
    graph = build_agent_graph(get_checkpointer())

    # -------------------------------
    # Conversation loop
    # -------------------------------
    while True:
        user_text = input("\nYou: ").strip()

        if not user_text:
            continue

        if user_text.lower() in {"exit", "quit"}:
            print("👋 Goodbye.")
            break

        # Invoke graph with ONLY the new message
        result = graph.invoke(
            {
                "messages": [HumanMessage(content=user_text)],
                "user_id": user_id,
                "user_role": user_role,
                "thread_id": thread_id,
            },
            config={
                "configurable": {
                    "thread_id": thread_id
                }
            },
        )

        # Print assistant response
        if result.get("messages"):
            last_msg = result["messages"][-1]
            if isinstance(last_msg, AIMessage):
                import json as _json
                try:
                    parsed = _json.loads(last_msg.content)
                    if "blocks" in parsed:
                        for block in parsed["blocks"]:
                            if block["type"] == "message":
                                # Strip HTML tags for CLI display
                                import re
                                text = re.sub(r'<[^>]+>', '', block["text"]).replace('&amp;', '&')
                                print(f"Assistant: {text}")
                            elif block["type"] == "table":
                                print(f"\n  📊 {block.get('title', 'Data')}")
                                cols = block.get("columns", [])
                                print(f"  {' | '.join(cols)}")
                                print(f"  {'-' * (sum(len(c) + 3 for c in cols))}")
                                for row in block.get("rows", []):
                                    print(f"  {' | '.join(str(v) for v in row)}")
                                print()
                    else:
                        print(f"Assistant: {last_msg.content}")
                except (_json.JSONDecodeError, TypeError):
                    print(f"Assistant: {last_msg.content}")

        # Optional UI payload (forms, actions, etc.)
        if result.get("ui_payload"):
            print(f"[UI] {result['ui_payload']}")


if __name__ == "__main__":
    run_cli()
