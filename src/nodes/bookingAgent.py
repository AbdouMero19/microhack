import json
from typing import Literal, List
from langgraph.types import Command
from langchain_core.messages import SystemMessage, ToolMessage
from src.state.AgentState import AgentState
from src.models.model import get_llm
from src.prompts.bookingPrompts import get_system_prompt
from src.utils.booking_tools import (
    communicate_with_user,
    get_bookings_by_user,
    prepare_booking_form,
    get_terminal_schedule,
)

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
        
        system_prompt = get_system_prompt(user_role, "", todays_data)
        
    else:
        print("   👤 Mode: CARRIER")
        
        # 1. Carriers get the Booking Form Tool
        tools_to_bind = [prepare_booking_form, communicate_with_user,get_bookings_by_user]
        
        # # 2. Carrier Prompt (Read-Only List + Form Prep)
        # bookings = get_bookings_by_user(user_id)
        # max_items = 10
        # total = len(bookings)
        # visible = bookings[:max_items]
        # b_list = "\n".join([f"- {b['booking_id']} @ {b['time']}" for b in visible]) if visible else "No active bookings."
        # if total > max_items:
        #     b_list += f"\n...and {total - max_items} more. Ask for more details if needed."
        
        system_prompt = get_system_prompt(user_role, "", "")

    # C. EXECUTION
    llm = get_llm(model_type="large")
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
            elif t_name == "get_bookings_by_user":
                args = call["args"]
                args["user_id"] = state.get("user_id", "guest")
                args["user_role"] = state.get("user_role", "CARRIER")
                result = get_bookings_by_user.invoke(args)
                    
                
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
