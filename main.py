from typing import Dict, Any
import uuid
from langchain_core.messages import HumanMessage, AIMessage
from src.graph.graph import build_agent_graph


def build_initial_state(user_id: str, user_role: str, thread_id: str) -> Dict[str, Any]:
	return {
		"messages": [],
		"current_intent": None,
		"language_detected": "en",
		"draft_response": None,
		"route_lock": None,
		"user_id": user_id,
		"user_role": user_role,
		"thread_id": thread_id,
		"ui_payload": None,
	}


def run_cli() -> None:
	print("Port Logistics Assistant (type 'exit' to quit)")
	user_id = input("User ID (default: guest): ").strip() or "guest"
	user_role = input("Role (CARRIER/OPERATOR/ADMIN) [CARRIER]: ").strip().upper() or "CARRIER"
	existing_thread = input("Thread ID (leave blank for new): ").strip()
	thread_id = existing_thread or str(uuid.uuid4())

	if existing_thread:
		print(f"Resuming thread: {thread_id}")
	else:
		print(f"Starting new thread: {thread_id}")

	state = build_initial_state(user_id, user_role, thread_id)

	while True:
		user_text = input("\nYou: ").strip()
		if not user_text:
			continue
		if user_text.lower() in {"exit", "quit"}:
			print("Goodbye.")
			break

		input_state = {
			"messages": [HumanMessage(content=user_text)],
			"user_id": user_id,
			"user_role": user_role,
			"thread_id": thread_id,
		}
        
		result = build_agent_graph().invoke(input_state, config={"configurable": {"thread_id": thread_id}})

		if result.get("messages"):
			last_msg = result["messages"][-1]
			if isinstance(last_msg, AIMessage):
				print(f"Assistant: {last_msg.content}")
			else:
				print(f"Assistant: {last_msg}")

		if result.get("ui_payload"):
			print(f"[UI] {result['ui_payload']}")

		state.update(result)


if __name__ == "__main__":
	run_cli()
