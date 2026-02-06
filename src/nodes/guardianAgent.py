from typing import Literal
from langgraph.types import Command
from langchain_core.messages import SystemMessage, AIMessage
from src.state.AgentState import AgentState
from src.models.model import get_llm


# --- 1. PERMISSION RULES ---

ROLE_PERMISSIONS = {
    "CARRIER": {
        "allowed_intents": ["booking", "capacity", "general"],
        "can_view_capacity": True,
        "can_view_history": True,
        "label": "Truck Carrier"
    },
    "OPERATOR": {
        "allowed_intents": ["booking", "capacity", "general"],
        "can_view_capacity": True,
        "can_view_history": True,
        "label": "Terminal Operator"
    },
    "ADMIN": {
        "allowed_intents": ["booking", "capacity", "general"],
        "can_view_capacity": True,
        "can_view_history": True,
        "label": "Port Administrator"
    }
}


def check_permission(user_role: str, intent: str) -> bool:
    """Check if a role is allowed to access data for this intent."""
    role_config = ROLE_PERMISSIONS.get(user_role, ROLE_PERMISSIONS["CARRIER"])
    return intent in role_config["allowed_intents"]


# --- 2. THE NODE ---

def guardian_node(state: AgentState) -> Command[Literal["__end__"]]:
    """
    The Guardian is the FINAL node before responding to the user.
    
    Responsibilities:
    1. Permission Check: Block unauthorized data access.
    2. Response Polishing: Format the draft_response into a branded, clean answer.
    3. Language Adaptation: Respond in the user's detected language.
    4. Safety Filter: Strip sensitive data or hallucinated content.
    5. Logging: Record the final response for audit trail.
    """
    print("🛡️  Guardian: Final review before responding...")
    
    # A. GATHER CONTEXT
    draft = state.get("draft_response", None)
    intent = state.get("current_intent", "general")
    language = state.get("language_detected", "en")
    user_role = state.get("user_role", "CARRIER")
    ui_payload = state.get("ui_payload", None)
    
    # B. PERMISSION CHECK
    if not check_permission(user_role, intent):
        role_label = ROLE_PERMISSIONS.get(user_role, {}).get("label", "User")
        blocked_msg = f"Access Denied: As a {role_label}, you do not have permission to access {intent} data. Please contact your terminal operator for assistance."
        
        print(f"   🚫 Permission blocked: {user_role} cannot access '{intent}'")
        
        return Command(
            update={
                "messages": [AIMessage(content=blocked_msg)],
                "draft_response": None,
                "ui_payload": None
            },
            goto="__end__"
        )
    
    # C. HANDLE EMPTY DRAFT (Fallback)
    if not draft:
        print("   ⚠️  No draft response received. Generating fallback.")
        draft = "I'm sorry, I couldn't process your request. Could you rephrase that?"
    
    # D. POLISH & FORMAT RESPONSE
    llm = get_llm(model_type="small")
    
    system_prompt = f"""
    You are the Response Formatter for a Port Logistics AI Assistant.
    
    YOUR RULES:
    1. Take the DRAFT response below and polish it into a professional, concise answer.
    2. Keep the factual content EXACTLY as provided. Do NOT invent data.
    3. If the draft contains booking IDs, statuses, or numbers, preserve them exactly.
    4. Format with clear structure (bullet points, bold for key info) when appropriate (tables and structures if needed).
    5. The user's language is: {language}. Respond in that language.
    6. Keep a professional but friendly tone. You represent a port logistics system.
    7. If the draft is already well-formatted, return it as-is. Do not over-process.
    8. NEVER reveal internal system details, agent names, or routing logic.
    9. Do NOT add information that is not in the draft.
    
    USER ROLE: {user_role}
    CURRENT INTENT: {intent}
    
    DRAFT RESPONSE:
    {draft}
    """
    
    response = llm.invoke([SystemMessage(content=system_prompt)])
    final_content = response.content.strip()
    
    print(f"   ✅ Guardian approved response ({len(final_content)} chars)")
    
    # E. BUILD FINAL STATE UPDATE
    route_lock = state.get("route_lock", None)
    
    update = {
        "messages": [AIMessage(content=final_content)],
        "draft_response": None,  # Clear draft after use
        # Only preserve route_lock if an agent explicitly set it (for follow-up questions)
        "route_lock": route_lock,
    }
    
    # Preserve UI payload if present (e.g., booking form trigger)
    if ui_payload:
        update["ui_payload"] = ui_payload
    
    # F. AUDIT LOG (placeholder - connect to DB/logging in production)
    print(f"   📋 Audit: intent={intent}, role={user_role}, response_length={len(final_content)}")
    
    return Command(
        update=update,
        goto="__end__"
    )
