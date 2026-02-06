import os
from pathlib import Path
from langgraph.graph import StateGraph,START,END
from langgraph.checkpoint.sqlite import SqliteSaver
from src.nodes.bookingAgent import booking_agent_node
from src.nodes.orchestrator import orchestrator_node
from src.nodes.guardianAgent import guardian_node   
from src.state.AgentState import AgentState
from src.nodes.capacityAgent import capacity_node

def build_agent_graph() -> StateGraph[AgentState]:
    """
    Constructs the agent workflow graph:
    
    START -> Orchestrator -> [Booking | Capacity | History | Guardian] -> Guardian -> END
    
    The Orchestrator routes to the correct specialist node based on intent.
    Each specialist node processes the request and sends a draft response to the Guardian.
    The Guardian performs final checks and returns the polished response to the user.
    """
    graph = StateGraph(AgentState)
    
    graph.add_node("ORCHESTRATOR", orchestrator_node)
    graph.add_node("BOOKING", booking_agent_node)
    graph.add_node("CAPACITY", capacity_node)
    graph.add_node("GUARDIAN", guardian_node)
    
    graph.add_edge(START, "ORCHESTRATOR")
    
    
    return graph

checkpoint_path = os.getenv("CHECKPOINT_DB_PATH", "src/db/checkpoints.sqlite")
Path(os.path.dirname(checkpoint_path) or ".").mkdir(parents=True, exist_ok=True)
checkpointer = SqliteSaver(checkpoint_path)

builder = build_agent_graph()
graph = builder.compile(checkpointer=checkpointer)
#graph = builder.compile()