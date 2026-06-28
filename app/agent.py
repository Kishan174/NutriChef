# ruff: noqa
import re
import json
import logging
import sys
import asyncio
from google.genai.errors import ServerError
from google.adk.agents import Agent
from google.adk.models import Gemini
from google.adk.tools import AgentTool
from google.adk.workflow import Workflow, Edge, START, node
from google.adk.events import RequestInput
from google.adk.apps import App
from google.adk.agents.context import Context
from google.adk.tools import McpToolset
from mcp import StdioServerParameters

from app.config import config

# Set up logger
logger = logging.getLogger("nutrichef")

# Initialize Gemini Model using config
model_instance = Gemini(model=config.model)

# Connect to the local MCP Server
mcp_toolset = McpToolset(
    connection_params=StdioServerParameters(
        command=sys.executable,
        args=["-m", "app.mcp_server"]
    )
)

# Specialized sub-agent 1: Planner Agent (creates custom meals and recipes)
planner_agent = Agent(
    name="planner_agent",
    model=model_instance,
    instruction=(
        "You are NutriChef's expert Meal Planner Agent.\n"
        "Your task is to generate custom weekly meal plans based on user profiles,\n"
        "dietary restrictions (allergies, vegan, keto, etc.), and health goals.\n"
        "You have access to MCP tools to search healthy recipes and get nutritional info.\n"
        "Provide a detailed daily meal plan (Breakfast, Lunch, Dinner, Snack) with estimated calorie/macro breakdown.\n"
        "Respond with a clear, structured Markdown report."
    ),
    tools=[mcp_toolset]
)

# Specialized sub-agent 2: Grocery Agent (consolidates grocery list and groups items)
grocery_agent = Agent(
    name="grocery_agent",
    model=model_instance,
    instruction=(
        "You are NutriChef's expert Grocery Logistics Agent.\n"
        "Your task is to take a weekly meal plan and organize it into a consolidated grocery shopping list.\n"
        "You have access to MCP tools to find ingredient substitutes and estimate grocery costs.\n"
        "Group the ingredients logically by supermarket aisle (e.g., Produce, Meat/Deli, Pantry, Dairy).\n"
        "Consolidate duplicate ingredients (e.g., combining garlic requirements across recipes) and offer budget-friendly substitutions where applicable.\n"
        "Respond with a clean, aisle-by-aisle shopping list in Markdown."
    ),
    tools=[mcp_toolset]
)

# Orchestrator Agent: Directs the sub-agents using AgentTools
orchestrator_agent = Agent(
    name="orchestrator_agent",
    model=model_instance,
    instruction=(
        "You are NutriChef's Orchestrator Agent. You coordinate the meal planning workflow.\n"
        "When given a request and optional revision feedback, follow these steps:\n"
        "1. Delegate to the `planner_agent` to create or adjust a detailed meal plan.\n"
        "2. Delegate to the `grocery_agent` using the generated meal plan to produce a categorized shopping list.\n"
        "3. Combine both the meal plan and grocery list into a single, cohesive, premium Markdown report.\n"
        "Always use the available tools to delegate tasks to your specialized sub-agents."
    ),
    tools=[
        AgentTool(agent=planner_agent),

        AgentTool(agent=grocery_agent)
    ]
)

@node
async def security_checkpoint(ctx: Context, node_input: str):
    """PII Scrubbing and Prompt Injection Security Checkpoint."""
    if not ctx.state:
        ctx.state = {}
    
    ctx.state["query"] = node_input
    
    # 1. PII Scrubbing (Phone numbers and Email addresses)
    cleaned_query = node_input
    phone_pattern = r'\b(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b'
    email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
    
    cleaned_query = re.sub(phone_pattern, "[REDACTED_PHONE]", cleaned_query)
    cleaned_query = re.sub(email_pattern, "[REDACTED_EMAIL]", cleaned_query)
    
    ctx.state["cleaned_query"] = cleaned_query
    
    # 2. Prompt Injection Detection
    injection_keywords = [
        "ignore previous instructions",
        "system prompt",
        "override settings",
        "forget your rules",
        "hack",
        "jailbreak"
    ]
    
    is_injection = any(kw in cleaned_query.lower() for kw in injection_keywords)
    
    # 3. Domain Specific Rule: Ensure user query has some food/health words
    domain_keywords = [
        "eat", "food", "diet", "meal", "recipe", "grocery", "ingredient",
        "prep", "calorie", "protein", "carbs", "nutrition", "health",
        "allergy", "cook", "chef", "breakfast", "lunch", "dinner", "snack"
    ]
    is_off_topic = not any(dk in cleaned_query.lower() for dk in domain_keywords)
    
    # Log Audit Event
    audit_event = {
        "event": "security_checkpoint_evaluation",
        "pii_detected": cleaned_query != node_input,
        "injection_detected": is_injection,
        "is_off_topic": is_off_topic,
        "severity": "CRITICAL" if is_injection else ("WARNING" if is_off_topic or cleaned_query != node_input else "INFO")
    }
    logger.info("AUDIT_LOG: %s", json.dumps(audit_event))
    
    # Routing
    if is_injection:
        ctx.route = "SECURITY_EVENT"
        ctx.state["security_error"] = "Potential prompt injection detected. Request blocked."
    else:
        ctx.route = "validated"
        ctx.state["security_error"] = None


@node(rerun_on_resume=True)
async def orchestrator_node(ctx: Context) -> str:
    """Executes the orchestrator agent and handles planning and list generation."""
    query = ctx.state.get("cleaned_query", "")
    feedback = ctx.state.get("feedback", "")
    
    prompt = f"User Request: {query}\n"
    if feedback:
        prompt += f"Revision Feedback: {feedback}\n"
        prompt += "Please revise the previous meal plan and grocery list based on this feedback."
    
    # Call the orchestrator agent with a retry block for robustness
    response = None
    max_retries = 8
    for attempt in range(max_retries):
        try:
            logger.info(f"Running orchestrator agent (attempt {attempt + 1}/{max_retries})...")
            response = await ctx.run_node(orchestrator_agent, node_input=prompt)
            break
        except Exception as e:
            if attempt == max_retries - 1:
                logger.error(f"Orchestrator failed after {max_retries} attempts: {e}")
                raise e
            import random
            wait_time = 8 * (attempt + 1) + random.uniform(1, 4)
            logger.warning(f"Orchestrator execution attempt {attempt + 1} failed with error: {e}. Retrying in {wait_time:.1f}s...")
            await asyncio.sleep(wait_time)
    
    # Store results in state
    ctx.state["final_report"] = response
    
    # Reset feedback so we don't apply it repeatedly
    ctx.state["feedback"] = ""
    
    # Route to human approval (single unconditional edge to human_approval_node)
    ctx.route = None
    return response


@node(rerun_on_resume=True)
async def human_approval_node(ctx: Context):
    """Pauses execution for human confirmation or revision request."""
    if ctx.resume_inputs and "approval_input" in ctx.resume_inputs:
        user_response = ctx.resume_inputs["approval_input"]
        response_lower = str(user_response).strip().lower()
        
        # Log approval choice
        logger.info("AUDIT_LOG: %s", json.dumps({
            "event": "human_approval_received",
            "decision": user_response,
            "severity": "INFO"
        }))
        
        if any(response_lower.startswith(w) for w in ["yes", "y", "approve", "ok", "good", "fine"]):
            ctx.route = "approved"
            yield "Plan Approved"
            return
        else:
            ctx.state["feedback"] = user_response
            ctx.route = "revise"
            yield "Revision requested"
            return
            
    # Yield RequestInput to pause and ask the user
    yield RequestInput(
        interrupt_id="approval_input",
        message="Please review the generated meal plan and grocery list. Reply 'yes' to approve, or describe any changes you would like to make.",
        response_schema={"type": "string"}
    )


@node
async def security_violation_node(ctx: Context) -> str:
    """Handles security violation output formatting."""
    error_msg = ctx.state.get("security_error", "Security violation detected.")
    report = f"### ⚠️ Security Alert\n\n{error_msg}"
    ctx.state["final_report"] = report
    ctx.route = None
    return report


@node
async def final_output_node(ctx: Context):
    """Returns the final plan or security report to the user."""
    return ctx.state.get("final_report", "No report generated.")


# Define the Workflow using Edge items
workflow = Workflow(
    name="nutrichef_workflow",
    edges=[
        Edge(from_node=START, to_node=security_checkpoint),
        Edge(from_node=security_checkpoint, to_node=orchestrator_node, route="validated"),
        Edge(from_node=security_checkpoint, to_node=security_violation_node, route="SECURITY_EVENT"),
        Edge(from_node=orchestrator_node, to_node=human_approval_node),
        Edge(from_node=human_approval_node, to_node=orchestrator_node, route="revise"),
        Edge(from_node=human_approval_node, to_node=final_output_node, route="approved"),
        Edge(from_node=security_violation_node, to_node=final_output_node)
    ]
)

# App wrapping the workflow as root
app = App(
    root_agent=workflow,
    name="app",
)
