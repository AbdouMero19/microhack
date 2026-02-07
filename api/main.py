import os
import sys
import uuid
from pathlib import Path
from contextlib import asynccontextmanager
from typing import Any, Dict, Optional

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
from langchain_core.messages import HumanMessage, AIMessage
from dotenv import load_dotenv, find_dotenv


project_root = Path(__file__).resolve().parents[1]
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from src.graph.graph import build_agent_graph , get_checkpointer
from src.utils.auth_tools import login_and_store_tokens
from src.utils.token_store import clear_tokens, load_tokens

load_dotenv(find_dotenv())

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Reset runtime tokens on server start
    clear_tokens()

    tokens = load_tokens()
    access_token = (tokens.get("API_ACCESS_TOKEN") or os.getenv("API_ACCESS_TOKEN", "")).strip()
    refresh_token = (tokens.get("API_REFRESH_TOKEN") or os.getenv("API_REFRESH_TOKEN", "")).strip()
    csrf_token = (tokens.get("API_CSRF_TOKEN") or os.getenv("API_CSRF_TOKEN", "")).strip()

    if not (access_token and refresh_token and csrf_token):
        admin_email = os.getenv("ADMIN_EMAIL", "admin@apcs-port.dz")
        admin_password = os.getenv("ADMIN_PASSWORD", "Admin@APCS2026!")
        ok = login_and_store_tokens(admin_email, admin_password)
        if not ok:
            print("Warning: Login failed. Requests may be unauthorized.")
    else:
        print("Using existing auth tokens from .env")

    app.state.graph = build_agent_graph(get_checkpointer())
    yield


app = FastAPI(title="Microhack Agentic AI API", lifespan=lifespan)


def _require_api_key(x_api_key: Optional[str]) -> None:
    expected = os.getenv("AGENT_API_KEY", "").strip()
    if not expected:
        raise HTTPException(status_code=500, detail="AGENT_API_KEY is not configured")
    if not x_api_key or x_api_key != expected:
        raise HTTPException(status_code=401, detail="Invalid API key")


class ChatRequest(BaseModel):
    message: str = Field(..., description="User input message")
    user_id: Optional[str] = Field(default="guest", description="User ID for agent state")
    user_role: Optional[str] = Field(default="CARRIER", description="CARRIER | OPERATOR | ADMIN")
    thread_id: Optional[str] = Field(default=None, description="Conversation thread id")


class ResponseBlock(BaseModel):
    type: str = Field(..., description="Block type: 'message' or 'table'")
    text: Optional[str] = Field(default=None, description="Text content (for 'message' blocks)")
    title: Optional[str] = Field(default=None, description="Table title (for 'table' blocks)")
    columns: Optional[list] = Field(default=None, description="Column headers (for 'table' blocks)")
    rows: Optional[list] = Field(default=None, description="Table rows (for 'table' blocks)")


class ChatResponse(BaseModel):
    message: str = Field(..., description="Raw message content (JSON string of blocks)")
    blocks: list[ResponseBlock] = Field(default=[], description="Structured response blocks for frontend rendering")
    thread_id: str
    ui_payload: Optional[Dict[str, Any]] = None
    route_lock: Optional[str] = None
    current_intent: Optional[str] = None
    language_detected: Optional[str] = None


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest, x_api_key: Optional[str] = Header(default=None)) -> ChatResponse:
    _require_api_key(x_api_key)

    thread_id = req.thread_id or str(uuid.uuid4())

    input_state = {
        "messages": [HumanMessage(content=req.message)],
        "user_id": req.user_id or "guest",
        "user_role": req.user_role or "CARRIER",
        "thread_id": thread_id,
    }

    result = app.state.graph.invoke(input_state, config={"configurable": {"thread_id": thread_id}})

    assistant_message = ""
    blocks = []
    if result.get("messages"):
        last_msg = result["messages"][-1]
        if isinstance(last_msg, AIMessage):
            assistant_message = last_msg.content
        else:
            assistant_message = str(last_msg)

        # Try to parse structured blocks from the message
        import json as _json
        try:
            parsed = _json.loads(assistant_message)
            if "blocks" in parsed and isinstance(parsed["blocks"], list):
                blocks = parsed["blocks"]
        except (_json.JSONDecodeError, TypeError):
            blocks = [{"type": "message", "text": assistant_message}]

    return ChatResponse(
        message=assistant_message,
        blocks=blocks,
        thread_id=thread_id,
        ui_payload=result.get("ui_payload"),
        route_lock=result.get("route_lock"),
        current_intent=result.get("current_intent"),
        language_detected=result.get("language_detected"),
    )
