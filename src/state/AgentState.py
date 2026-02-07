from typing import Any, Literal, TypedDict, Annotated, List, Union,Dict
from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

class AgentState(TypedDict):
    """
    Represents the memory of the agent workflow.
    """
    
    # --- CONVERSATION HISTORY ---
    # We use 'add_messages' so that when a node returns {"messages": [new_msg]},
    # it APPENDS to this list rather than deleting the old history.
    messages: Annotated[List[AnyMessage], add_messages]

    current_intent: Union[str, None]  # e.g., "booking", "capacity", "history", "chitchat"
    language_detected: Union[str, None]  # e.g., "en", "es", "fr"
    draft_response: Union[str, None]  # For Guardian to fill in and return to user
    
    # Clarification handling
    route_lock: Union[str, None]  # To lock routing to a specific agent
    
    # Multi-intent handling
    pending_intents: List[str]  # Queue of intents still to be processed (e.g., ["BOOKING"] after CAPACITY is done)
    
    user_id: Union[str, None]  # To track user-specific data (e.g., bookings)
    user_role: Literal["CARRIER", "OPERATOR", "ADMIN"]
    thread_id: Union[str, None]  # To group related interactions
    
    ui_payload: Dict[str, Any]  # For sending structured data to the frontend (e.g., booking form details)
