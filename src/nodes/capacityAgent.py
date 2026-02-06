from langgraph.types import Command
from langchain_core.messages import SystemMessage, ToolMessage
from src.models.model import get_llm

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
def capacity_node(state) -> Command:
    print("🏗️ Capacity Agent: Scanning Dashboard...")
    
    # A. Inject Summary (The Map)
    summary_data = get_capacity_summary()
    
    # B. Setup LLM & Tools
    llm = get_llm(model_type="large")
    llm_with_tools = llm.bind_tools([get_terminal_details])
    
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
        
        for tool_call in ai_msg.tool_calls:
            # executing tool...
            t_id = tool_call["args"].get("terminal_id")
            print(f"      Fetching deep data for Terminal {t_id}...")
            
            result = get_terminal_details(terminal_id=t_id)
            
            tool_outputs.append(ToolMessage(
                content=result,
                tool_call_id=tool_call["id"],
                name=tool_call["name"]
            ))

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