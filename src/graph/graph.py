import os
from pathlib import Path
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.postgres import PostgresSaver
from src.nodes.bookingAgent import booking_agent_node
from src.nodes.orchestrator import orchestrator_node
from src.nodes.guardianAgent import guardian_node   
from src.state.AgentState import AgentState
from src.nodes.capacityAgent import capacity_node
from dotenv import load_dotenv, find_dotenv
load_dotenv(find_dotenv())

def get_checkpointer():
    checkpointer = PostgresSaver(
    host=os.getenv("CHECKPOINT_DB_HOST", "localhost"),
    port=int(os.getenv("CHECKPOINT_DB_PORT", 5432)),
    database=os.getenv("CHECKPOINT_DB_NAME", "microhack"),
    user=os.getenv("CHECKPOINT_DB_USER", "postgres"),
    password=os.getenv("CHECKPOINT_DB_PASSWORD", "your_password")
)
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
