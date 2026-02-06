from typing import Literal
from langgraph.types import Command
from langchain_core.messages import SystemMessage, ToolMessage
from src.models.model import get_llm
from src.prompts.capacityPrompts import get_system_prompt
from src.utils.capacity_tools import (
    communicate_with_user,
    get_capacity_summary,
    get_terminal_details,
)

# --- 3. THE NODE LOGIC ---
def capacity_node(state) -> Command[Literal["GUARDIAN"]]:
    print("🏗️ Capacity Agent: Scanning Dashboard...")
    
    # A. Inject Summary (The Map)
    summary_data = get_capacity_summary()
    
    # B. Setup LLM & Tools
    llm = get_llm(model_type="large")
    llm_with_tools = llm.bind_tools([get_terminal_details, communicate_with_user])
    
    system_msg = get_system_prompt(summary_data)
    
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