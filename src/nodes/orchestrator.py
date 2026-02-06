from typing import Literal
from langgraph.types import Command
from langchain_core.messages import SystemMessage, HumanMessage
from src.state.AgentState import AgentState
from src.models.model import get_llm

def orchestrator_node(state: AgentState) -> Command[Literal["BOOKING", "CAPACITY", "HISTORY", "GUARDIAN"]]:
    """
    1. Analyzes the user's input to determine Intent.
    2. Routes to the specific specialist agent.
    3. Handles 'chitchat' by routing directly to Guardian with a pre-filled draft.
    4. If returning from clarification, routes back to the previous agent.
    """
    print("🧠 Orchestrator: Analyzing user intent...")
    
    # Check if we're returning from clarification
    if state.get("awaiting_clarification") and state.get("previous_agent"):
        previous_agent = state["previous_agent"]
        print(f"🔄 Returning to {previous_agent} agent after clarification...")
        
        # Clear clarification state and route back
        return Command(
            update={
                "awaiting_clarification": False,
                "clarification_type": None,
                "previous_agent": None
            },
            goto=previous_agent
        )
    
    # 1. Get the latest user message
    user_msg = state["messages"][-1].content
    
    # 2. Setup the Classifier LLM (Small model is fast & cheap)
    llm = get_llm(model_type="small")
    
    system_prompt = """
    You are the Router for a Port Logistics System.
    Analyze the user's input and classify it into EXACTLY one of these categories:
    
    - BOOKING: Creating, modifying, cancelling, or checking specific booking IDs.
    - CAPACITY: Checking terminal slots, saturation, or gate availability.
    - HISTORY: Asking about past logs, truck entry times, or audit trails.
    - CHITCHAT: Greetings, "thank you", or off-topic questions.
    
    Return ONLY the category name. Do not add punctuation.
    """
    
    # 3. Invoke LLM
    response = llm.invoke([
        SystemMessage(content=system_prompt),
        HumanMessage(content=user_msg)
    ])
    
    intent = response.content.strip().upper()
    print(f"👉 Intent Detected: {intent}")

    # 5. Routing Logic
    
    # CASE A: Booking Questions -> Booking Agent
    if "BOOKING" in intent:
        return Command(
            # We can optionally update state here if needed
            update={"current_intent": "booking"},
            goto="BOOKING"
        )
        
    # CASE B: Capacity/Slot Questions -> Capacity Agent
    elif "CAPACITY" in intent:
        return Command(
            update={"current_intent": "capacity"},
            goto="CAPACITY"
        )

    # CASE C: History/Logs -> History Agent
    elif "HISTORY" in intent:
        return Command(
            update={"current_intent": "history"},
            goto="HISTORY"
        )
        
    # CASE D: Greetings/Chitchat -> Skip Workers, Go to Guardian
    # We pre-fill the 'draft_response' so the Guardian just has to format it.
    else:
        print("   Direct routing to Guardian (Chitchat).")
        return Command(
            update={
                "draft_response": "Hello! I am the Port Logistics Assistant. I can help you with Bookings, Terminal Capacity, and Passage History. How can I assist you today?",
                "current_intent": "general"
            },
            goto="GUARDIAN"
        )