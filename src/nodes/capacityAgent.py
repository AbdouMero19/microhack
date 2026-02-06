from typing import Optional, List , Literal
from langgraph.types import Command
from langchain_core.messages import SystemMessage, ToolMessage
from langchain_core.tools import tool
from src.models.model import get_llm


@tool
def communicate_with_user(
    message: str, 
    needs_followup: bool, 
    missing_fields: Optional[List[str]] = None
):
    """
    Use this tool to send a message to the user.
    
    Args:
        message: The text response to show the user.
        needs_followup: Set to True if you need the user to clarify (e.g., which terminal). Set False if just giving info.
        missing_fields: If needs_followup is True, list what you need (e.g., ["terminal_id"]).
    """
    return {
        "type": "communication",
        "message": message,
        "needs_followup": needs_followup,
        "missing_fields": missing_fields or []
    }

# --- 1. THE SUMMARY FUNCTION (Context) ---
def get_capacity_summary():
    """
    Fast snapshot of the whole port. 
    Injected into System Prompt.
    """
    return {
        "A": "CRITICAL (98%)", 
        "B": "NORMAL (40%)",
        "C": "WARNING (85%)"
    }

# --- 2. THE DETAIL TOOL (Action) ---
def get_terminal_details(terminal_id: str):
    """
    Fetches deep analytics for ONE specific terminal.
    Call this ONLY if the user asks for specific details or explanation.
    """
    # Mock Database Logic
    details_db = {
        "A": {
            "queue_trucks": 24,
            "wait_time": "2 hours",
            "alert": "Gantry Crane Breakdown",
            "recommendation": "Reroute to Terminal B"
        },
        "B": {
            "queue_trucks": 0,
            "wait_time": "0 min",
            "alert": "None",
            "recommendation": "Open for business"
        }
    }
    # Return details or error if ID not found
    terminal_id = terminal_id.upper()
    return str(details_db.get(terminal_id, "No data available."))

# --- 3. THE NODE LOGIC ---
def capacity_node(state) -> Command[Literal["GUARDIAN"]]:
    print("🏗️ Capacity Agent: Scanning Dashboard...")
    
    # A. Inject Summary (The Map)
    summary_data = get_capacity_summary()
    
    # B. Setup LLM & Tools
    llm = get_llm(model_type="large")
    llm_with_tools = llm.bind_tools([get_terminal_details, communicate_with_user])
    
    data_legend = """
    DATA LEGEND & RULES:
    - Saturation > 90% (CRITICAL): Heavy delays. Users should avoid this terminal.
    - Saturation 80-90% (WARNING): Potential delays.
    - Saturation < 50% (NORMAL): Operations are smooth.
    """
    
    system_msg = f"""
    You are the Capacity Analyst.
    Data Legend:
    {data_legend}
    
    PORT DASHBOARD (Overview):
    {summary_data}
    
    INSTRUCTIONS:
    1. If the user asks for a general update, use the Dashboard above.
    2. If the user asks "Why is it busy?" or "What is the wait time?", YOU MUST call 'get_terminal_details' for that specific terminal.
    3. Do not guess wait times. Fetch them.
    """
    
    # C. First LLM Call (Think & Decide)
    messages = state["messages"]
    ai_msg = llm_with_tools.invoke([SystemMessage(content=system_msg)] + messages)
    
    # D. Tool Execution Loop
    if ai_msg.tool_calls:
        print(f"   🔍 Agent needs details. Zooming in...")
        tool_outputs = []
        
        needs_followup = False
        
        for tool_call in ai_msg.tool_calls:
            t_name = tool_call["name"]
            
            if t_name == "get_terminal_details":
                t_id = tool_call["args"].get("terminal_id")
                print(f"      Fetching deep data for Terminal {t_id}...")
                result = get_terminal_details(terminal_id=t_id)
            elif t_name == "communicate_with_user":
                result = communicate_with_user(**tool_call["args"])
                needs_followup = tool_call["args"].get("needs_followup", False)
            else:
                result = "Unknown tool"
            
            tool_outputs.append(ToolMessage(
                content=str(result),
                tool_call_id=tool_call["id"],
                name=tool_call["name"]
            ))

        # If agent needs clarification from user, skip second LLM call
        if needs_followup:
            return Command(
                update={
                    "messages": [ai_msg] + tool_outputs,
                    "draft_response": result["message"],
                    "route_lock": "CAPACITY"
                },
                goto="GUARDIAN"
            )
        
        # E. Second LLM Call (Synthesize with Deep Data)
        final_response = llm_with_tools.invoke(
             [SystemMessage(content=system_msg)] + messages + [ai_msg] + tool_outputs
        )
        
        return Command(
            update={
                "messages": [ai_msg] + tool_outputs + [final_response],
                "draft_response": final_response.content
            },
            goto="GUARDIAN"
        )

    # Fallback (User just asked for general status, no tool needed)
    return Command(
        update={
            "messages": [ai_msg],
            "draft_response": ai_msg.content
        },
        goto="GUARDIAN"
    )