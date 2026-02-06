from typing import Literal
from langgraph.types import Command
from langchain_core.messages import AIMessage
from src.state.AgentState import AgentState


def clarification_node(state: AgentState) -> Command[Literal["GUARDIAN"]]:
    """
    Handles cases where we need more information from the user.
    Generates a clarifying question based on the context.
    """
    
    print("❓ Clarification Node: Requesting more information...")
    
    clarification_type = state.get("clarification_type", "")
    
    if clarification_type == "booking_selection":
        # Extract booking info from the last AI message that contains booking data
        bookings_info = ""
        for msg in reversed(state["messages"]):
            if isinstance(msg, AIMessage) and "multiple bookings" in msg.content.lower():
                # Extract the bookings list from the AI message
                bookings_info = msg.content
                break
        
        if not bookings_info:
            # Fallback message if we can't find booking info
            draft_response = "I found multiple bookings under your account. Please provide the specific Booking ID you want to check."
        else:
            # Use the bookings info from the message
            draft_response = f"""I found multiple bookings under your account. Please specify which booking you're asking about by providing the Booking ID.

{bookings_info}

You can reply with the specific Booking ID you want to check."""
    
    elif clarification_type == "missing_user_id":
        draft_response = "I couldn't identify your account. Please provide your user ID or booking ID."
    
    else:
        draft_response = "I need more information to help you. Could you please provide more details?"
    
    print(f"📝 Clarification Request: {draft_response}")
    
    return Command(
        update={
            "draft_response": draft_response,
            "awaiting_clarification": True
        },
        goto="GUARDIAN"
    )