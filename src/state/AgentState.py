from typing import TypedDict, Annotated, List, Union
from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages
from typing import Dict

class AgentState(TypedDict):
    """
    Represents the memory of the agent workflow.
    """
    
    # --- CONVERSATION HISTORY ---
    # We use 'add_messages' so that when a node returns {"messages": [new_msg]},
    # it APPENDS to this list rather than deleting the old history.
    messages: Annotated[List[AnyMessage], add_messages]

    current_intent: Union[str, None]  # e.g., "booking", "capacity", "history", "chitchat"
    draft_response: Union[str, None]  # For Guardian to fill in and return to user
    
    # Clarification handling
    awaiting_clarification: bool
    clarification_type: Union[str, None]  # Which agent needs clarification
    previous_agent: Union[str, None]  # Which agent to return to after clarification
