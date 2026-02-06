from typing import Literal
from langgraph.types import Command
from langchain_core.messages import SystemMessage, HumanMessage
from src.state.AgentState import AgentState
from src.models.model import get_llm
from src.utils.booking_queries import get_bookings_by_user, get_booking_by_id


def booking_agent_node(state: AgentState) -> Command[Literal["GUARDIAN", "CLARIFICATION"]]:
    """
    Handles all booking-related queries.
    Routes to CLARIFICATION if user has multiple bookings and didn't specify which one.
    Forwards to GUARDIAN with a draft response for finalization.
    """

    print("📚 Booking Agent: Processing booking-related query...")
    
    user_msg = state["messages"][-1].content
    user_id = state.get("user_id", None)
    
    # Check if user is asking about booking status without specifying ID
    needs_clarification_keywords = ["my booking", "is it confirmed", "booking status", "validated"]
    is_vague_query = any(kw in user_msg.lower() for kw in needs_clarification_keywords)
    
    # If vague query and we have user_id, check their bookings
    if is_vague_query and user_id:
        user_bookings = get_bookings_by_user(user_id)
        
        if len(user_bookings) > 1:
            # Multiple bookings - add them to messages and request clarification
            booking_list = "\n".join([
                f"  • Booking ID: {b['booking_id']} - Status: {b['status']} - Date: {b.get('created_at', 'N/A')}"
                for b in user_bookings
            ])
            
            return Command(
                update={
                    "awaiting_clarification": True,
                    "clarification_type": "booking_selection",
                    "previous_agent": "BOOKING",
                    "messages": [HumanMessage(content=f"Found multiple bookings:\n{booking_list}")]
                },
                goto="CLARIFICATION"
            )
        elif len(user_bookings) == 1:
            # Single booking - proceed with it
            booking = user_bookings[0]
            draft_response = f"Your booking (ID: {booking['booking_id']}) status is: {booking['status']}."
            return Command(
                update={"draft_response": draft_response},
                goto="GUARDIAN"
            )
        else:
            # No bookings found
            draft_response = "You don't have any bookings in our system."
            return Command(
                update={"draft_response": draft_response},
                goto="GUARDIAN"
            )
    
    # For specific queries, use LLM
    llm = get_llm(model_type="medium")
    
    system_prompt = """
    You are a Booking Specialist for a Port Logistics System.
    Analyze the user's query and provide a helpful response about their booking.
    If you need specific information like a booking ID, ask for it.
    """
    
    response = llm.invoke([
        SystemMessage(content=system_prompt),
        HumanMessage(content=user_msg)
    ])
    
    draft_response = response.content.strip()
    print(f"📝 Draft Response from Booking Agent: {draft_response}")

    return Command(
        update={"draft_response": draft_response},
        goto="GUARDIAN"
    )