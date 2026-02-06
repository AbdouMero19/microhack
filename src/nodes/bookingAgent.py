import json
from typing import Literal, List
from langgraph.types import Command
from langchain_core.messages import SystemMessage, ToolMessage
from src.state.AgentState import AgentState
from src.models.model import get_llm
from langchain_core.tools import tool
from typing import List, Optional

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
        needs_followup: Set to True if you are asking a question and need the user to reply (e.g., asking for a date). Set False if you are just giving information.
        missing_fields: If needs_followup is True, list the specific fields you are waiting for (e.g., ["date", "truck_plate"]).
    """
    # This function doesn't need to 'do' anything. 
    # It just returns its arguments so the Node can read them.
    return {
        "type": "communication",
        "message": message,
        "needs_followup": needs_followup,
        "missing_fields": missing_fields or []
    }

# --- 1. TOOLS ---

def get_bookings_by_user(user_id: str):
    """Mock: Returns a small list of bookings for the user."""
    return [
        {"booking_id": "BK-1001", "time": "09:00"},
        {"booking_id": "BK-1002", "time": "15:30"}
    ]

def check_availability(terminal: str, date: str, time: str):
    """Internal Helper: Checks slot status."""
    if time == "14:00": return "SLOT_FULL"
    return "SLOT_AVAILABLE"

def prepare_booking_form(date: str, time: str, truck_plate: str, terminal: str = "A"):
    """
    [CARRIER TOOL] Checks availability and triggers the UI form.
    """
    status = check_availability(terminal, date, time)
    if status == "SLOT_FULL":
        return json.dumps({
        "ui_action": None,
        "prefill": {}
    })
    
    return json.dumps({
        "ui_action": "OPEN_BOOKING_FORM",
        "prefill": {"date": date, "time": time, "plate": truck_plate, "terminal": terminal}
    })

def get_terminal_schedule(date: str = "TODAY", terminal_id: str = "ALL"):
    """
    [OPERATOR TOOL] Returns the density schedule for the terminal.
    Allows the operator to check 'Tomorrow' or specific dates.
    """
    # Mock Data
    return f"""
    --- SCHEDULE REPORT FOR {date} (Terminal {terminal_id}) ---
    08:00 - 10:00: Light Traffic (3 Bookings)
    10:00 - 12:00: Moderate (8 Bookings)
    14:00 - 16:00: **CRITICAL** (Full Capacity - 20/20 Bookings)
    16:00 - 18:00: Available
    """

# --- 2. THE NODE ---

def booking_agent_node(state: AgentState) -> Command[Literal["GUARDIAN"]]:
    print("📚 Booking Agent: Analyzing Request...")
    
    # A. Setup Context
    user_msg = state["messages"][-1].content
    user_id = state.get("user_id", "guest")
    user_role = state.get("user_role", "CARRIER") # Default to CARRIER
    
    tools_to_bind = []
    system_prompt = ""
    
    # B. BRANCHING LOGIC (The "Split Brain")
    
    if user_role == "OPERATOR":
        print("   👤 Mode: TERMINAL OPERATOR")
        
        # 1. Operators get the Schedule Tool (to check other days)
        tools_to_bind = [get_terminal_schedule, communicate_with_user]
        
        # 2. Operator Prompt
        # We inject TODAY's schedule immediately so simple questions are zero-shot.
        todays_data = get_terminal_schedule("TODAY")
        
        system_prompt = f"""
        You are the Terminal Operations Assistant.
        
        CURRENT STATUS (TODAY):
        {todays_data}
        
        YOUR ROLE:
        - Analyze schedule density for the Operator.
        - If they ask about a different date (e.g., "How does tomorrow look?"), use the `get_terminal_schedule` tool.
        - You CANNOT create bookings. You only monitor them.
        """
        
    else:
        print("   👤 Mode: CARRIER")
        
        # 1. Carriers get the Booking Form Tool
        tools_to_bind = [prepare_booking_form, communicate_with_user]
        
        # 2. Carrier Prompt (Read-Only List + Form Prep)
        bookings = get_bookings_by_user(user_id)
        b_list = "\n".join([f"- {b['booking_id']} @ {b['time']}" for b in bookings]) if bookings else "No active bookings."
        
        system_prompt = f"""
        You are the Booking Assistant for a Truck Carrier.
        
        YOUR BOOKINGS:
        {b_list}
        
        YOUR ROLE:
        1. Answer questions about the user's existing bookings.
        2. To Create a New Booking:
           - Ask for Date, Time, and Plate.
           - Call `prepare_booking_form` when ready.
        3. NO CANCELLATIONS allowed in chat.
        """

    # C. EXECUTION
    llm = get_llm(model_type="medium")
    llm_with_tools = llm.bind_tools(tools_to_bind)
    
    response = llm_with_tools.invoke([SystemMessage(content=system_prompt)] + state["messages"])
    
    # D. HANDLE TOOLS
    if response.tool_calls:
        tool_outputs = []
        ui_signal = None
        needs_followup = False
        
        for call in response.tool_calls:
            t_name = call["name"]
            
            # Execute the correct tool based on what was called
            if t_name == "prepare_booking_form":
                result = prepare_booking_form(**call["args"])
                parsed = json.loads(result)
                # Only set ui_signal if slot is actually available
                if parsed.get("ui_action") == "OPEN_BOOKING_FORM":
                    ui_signal = parsed
            elif t_name == "get_terminal_schedule":
                result = get_terminal_schedule(**call["args"])
            elif t_name == "communicate_with_user":
                result = communicate_with_user(**call["args"])
                needs_followup = call["args"]["needs_followup"]
                
            tool_outputs.append(ToolMessage(content=str(result), tool_call_id=call["id"], name=t_name))
            
        # Optimization: If it was the UI signal, return immediately
        if ui_signal:
             return Command(
                update={
                    "messages": [response] + tool_outputs,
                    "draft_response": "Slot available! I've opened the booking form below.",
                    "ui_payload": ui_signal,
                    "route_lock": None
                },
                goto="GUARDIAN"
            )
        
        if needs_followup:
            return Command(
                update={
                    "messages": [response] + tool_outputs,
                    "draft_response": result["message"],
                    "route_lock": "BOOKING"
                },
                goto="GUARDIAN"
            )
        
        # Otherwise, let LLM summarize the tool result (e.g., for the Operator)
        final_response = llm_with_tools.invoke(
            [SystemMessage(content=system_prompt)] + state["messages"] + [response] + tool_outputs
        )
        
        return Command(
            update={
                "messages": [response] + tool_outputs + [final_response],
                "draft_response": final_response.content,
                "route_lock": None
            },
            goto="GUARDIAN"
        )
    # no tool calls, just a direct answer
    return Command(
        update={
            "messages": [response],
            "draft_response": response.content,
            "route_lock": None
        },
        goto="GUARDIAN"
    )    
