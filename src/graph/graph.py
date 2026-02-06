import os
import sqlite3
from pathlib import Path
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.sqlite import SqliteSaver
from src.nodes.bookingAgent import booking_agent_node
from src.nodes.orchestrator import orchestrator_node
from src.nodes.guardianAgent import guardian_node   
from src.state.AgentState import AgentState
from src.nodes.capacityAgent import capacity_node

# 1️⃣ Define checkpoint before building the graph
checkpoint_path = os.getenv("CHECKPOINT_DB_PATH", "src/db/checkpoints.sqlite")
Path(os.path.dirname(checkpoint_path) or ".").mkdir(parents=True, exist_ok=True)

def get_checkpointer():
    # SqliteSaver expects a sqlite3.Connection, not a path string.
    conn = sqlite3.connect(checkpoint_path, check_same_thread=False)
    checkpointer = SqliteSaver(conn)
    return checkpointer

def build_agent_graph(checkpointer) -> StateGraph[AgentState]:
    """
    Constructs the agent workflow graph:
    
    START -> Orchestrator -> [Booking | Capacity | Guardian] -> Guardian -> END
    """
    graph = StateGraph(AgentState)
    
    # Add nodes
    graph.add_node("ORCHESTRATOR", orchestrator_node)
    graph.add_node("BOOKING", booking_agent_node)
    graph.add_node("CAPACITY", capacity_node)
    graph.add_node("GUARDIAN", guardian_node)
    
    # Connect nodes
    graph.add_edge(START, "ORCHESTRATOR")
    
    # Compile graph with proper checkpointer
    return graph.compile(checkpointer=checkpointer)

# 2️⃣ Build and compile the graph
graph = build_agent_graph(get_checkpointer())
