import json
from typing import Literal
from langgraph.types import Command
from langchain_core.messages import SystemMessage, HumanMessage
from src.state.AgentState import AgentState
from src.models.model import get_llm


def classify_intent_and_language(user_msg: str, history_str: str, active_route: str) -> dict:
    """
    Uses the small LLM to classify intent AND detect language in a single call.
    Returns {"intent": "BOOKING", "language": "en"}
    """
    llm = get_llm(model_type="small")
    
    system_prompt = f"""
    You are the Router for a Port Logistics System.
    You must return a JSON object with exactly two keys: "intent" and "language".
    
    --- CONVERSATION CONTEXT ---
    The user was last speaking with: **{active_route}**
    
    RECENT HISTORY:
    {history_str}
    
    --- INSTRUCTIONS ---
    Analyze the RECENT HISTORY and the last User Input.
    
    1. **FOLLOW-UP CHECK:** If the user's input makes sense as a direct reply to the AI's last question in the history, return **{active_route}** as intent.
       - Example: AI="What date?" -> User="Tomorrow" => intent = "BOOKING"
       
    2. **NEW INTENT:** If the user ignores the question or changes the topic, classify as a new intent.
       
    INTENT CATEGORIES: [BOOKING, CAPACITY, HISTORY, CHITCHAT]
    
    LANGUAGE: Detect the language of the user's input. Use ISO 639-1 codes (e.g., "en", "fr", "es", "ar").
    
    Return ONLY valid JSON: {{"intent": "CATEGORY", "language": "xx"}}
    """
    
    response = llm.invoke([
        SystemMessage(content=system_prompt),
        HumanMessage(content=user_msg)
    ])
    
    raw = response.content.strip()
    
    # Parse the JSON response
    try:
        parsed = json.loads(raw)
        return {
            "intent": parsed.get("intent", "CHITCHAT").strip().upper(),
            "language": parsed.get("language", "en").strip().lower()
        }
    except json.JSONDecodeError:
        # Fallback: treat the whole response as an intent (backward compat)
        return {
            "intent": raw.upper(),
            "language": "en"
        }

def orchestrator_node(state: AgentState) -> Command[Literal["BOOKING", "CAPACITY", "GUARDIAN"]]:
    """
    1. Analyzes the user's input to determine Intent.
    2. Routes to the specific specialist agent.
    3. Handles 'chitchat' by routing directly to Guardian with a pre-filled draft.
    4. If returning from clarification, routes back to the previous agent.
    """
    print("🧠 Orchestrator: Analyzing user intent...")
    
    active_route = state.get("route_lock", "NONE")
    
    # 1. Get the latest user message + recent history
    recent_messages = state["messages"][-5:] 
    history_str = "\n".join([f"{m.type.upper()}: {m.content}" for m in recent_messages])
    user_msg = state["messages"][-1].content
    
    # 2. Classify intent AND detect language in one LLM call
    classification = classify_intent_and_language(user_msg, history_str, active_route)
    
    intent = classification["intent"]
    language = classification["language"]
    print(f"👉 Intent Detected: {intent} | Language: {language}")

    # 4. Routing Logic
    
    # CASE A: Booking Questions -> Booking Agent
    if "BOOKING" in intent:
        return Command(
            update={"current_intent": "booking", "language_detected": language},
            goto="BOOKING"
        )
        
    # CASE B: Capacity/Slot Questions -> Capacity Agent
    elif "CAPACITY" in intent:
        return Command(
            update={"current_intent": "capacity", "language_detected": language},
            goto="CAPACITY"
        )

    # # CASE C: History/Logs -> History Agent
    # elif "HISTORY" in intent:
    #     return Command(
    #         update={"current_intent": "history", "language_detected": language},
    #         goto="HISTORY"
    #     )
        
    # CASE D: Greetings/Chitchat -> Skip Workers, Go to Guardian
    # We pre-fill the 'draft_response' so the Guardian just has to format it.
    else:
        print("   Direct routing to Guardian (Chitchat).")
        return Command(
            update={
                "draft_response": "Hello! I am the Port Logistics Assistant. I can help you with Bookings, Terminal Capacity, and Passage History. How can I assist you today?",
                "current_intent": "general",
                "language_detected": language
            },
            goto="GUARDIAN"
        )