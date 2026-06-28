# Submission Writeup: NutriChef 🧑‍🍳

### Track: Concierge Agents

---

## 1. Problem Statement
Maintaining a healthy diet is complex, time-consuming, and highly individualized. People with specific health goals (like muscle gain) combined with dietary restrictions or food allergies (like veganism and soy allergies) face a dual challenge: planning nutritionally balanced meals while cross-referencing ingredients to avoid allergens. Manually compiling grocery lists for these meals adds friction, often leading to dietary lapses or accidental allergen exposure. NutriChef addresses this by automating safe, custom weekly meal planning and grocery list compilation.

---

## 2. Solution Architecture

```mermaid
graph TD
    START -->|User Query| SC[Security Checkpoint]
    SC -->|SECURITY_EVENT| SVN[Security Violation Node]
    SC -->|validated| ON[Orchestrator Node]
    ON -->|run_node| OA[Orchestrator Agent]
    OA -->|AgentTool| PA[Planner Agent]
    OA -->|AgentTool| GA[Grocery Agent]
    PA <-->|MCP| MCPS[MCP Server]
    GA <-->|MCP| MCPS[MCP Server]
    ON --> HAN[Human Approval Node]
    HAN -->|revise| ON
    HAN -->|approved| FON[Final Output Node]
    SVN --> FON
    FON -->|Result| END
```

---

## 3. Concepts Used & Specific File References

- **ADK Workflow**: Used to define the execution graph, state transit logic, and routing rules.
  - *Reference*: [agent.py](file:///e:/KAGGLE/nutrichef/app/agent.py#L208-L220)
- **LlmAgent**: Specific LLMs configured with unique instructions acting as specialized personas (`planner_agent`, `grocery_agent`, and `orchestrator_agent`).
  - *Reference*: [agent.py](file:///e:/KAGGLE/nutrichef/app/agent.py#L21-L77)
- **AgentTool**: Used by `orchestrator_agent` to delegate work to the sub-agents.
  - *Reference*: [agent.py](file:///e:/KAGGLE/nutrichef/app/agent.py#L74-L77)
- **MCP Server**: Implements model-agnostic local tools for querying nutritional data, searching recipes, substitutions, and cost estimation.
  - *Reference*: [mcp_server.py](file:///e:/KAGGLE/nutrichef/app/mcp_server.py)
- **Security Checkpoint**: Intercepts user queries to redact PII and detect prompt injections before LLM invocation.
  - *Reference*: [agent.py](file:///e:/KAGGLE/nutrichef/app/agent.py#L79-L135)
- **Agents CLI**: Used to scaffold the project template and host the local developer playground.
  - *Reference*: [agents-cli-manifest.yaml](file:///e:/KAGGLE/nutrichef/agents-cli-manifest.yaml)

---

## 4. Security Design

- **PII Scrubbing**: Standard regex matches email addresses and phone numbers. This is critical to ensure patient-health profiles do not expose private contact info to public or external LLM endpoints.
- **Prompt Injection Detection**: Blocks queries attempting system override commands (e.g., `jailbreak`, `override settings`), preventing users from hijacking the planner to generate malicious code or disclose system configurations.
- **Off-Topic Content Filter (Domain Check)**: Scans for culinary and nutritional terminology. If missing, it raises a terminal audit event, focusing computing resources on the app's core domain.
- **Structured Audit Logging**: Outputs JSON records with `severity` rankings (`INFO`/`WARNING`/`CRITICAL`) for every validation decision, facilitating operations monitoring.

---

## 5. MCP Server Design

Located in `app/mcp_server.py`, the Model Context Protocol (MCP) server runs over stdio transport and exposes 4 tools:
1. `get_nutritional_info`: Provides macro and calorie breakdowns per 100g.
2. `search_recipes`: Retrieves healthy meal configurations matching user diets.
3. `get_ingredient_substitute`: Recommends healthy or allergen-free substitutions.
4. `estimate_grocery_cost`: Itemizes grocery prices and calculates total expenses.

---

## 6. Human-in-the-Loop (HITL) Flow

Wired in `human_approval_node` using ADK's `RequestInput` event:
- **Why**: Before purchasing groceries or starting a diet, a user needs to review the recommendations. They might want to swap an ingredient or request a different meal.
- **How**: The workflow pauses, prompting the user for approval. If approved, the report finalizes. If revision is requested, the feedback is stored in `ctx.state["feedback"]`, and the graph loops back to the orchestrator to adjust the plan.

---

## 7. Demo Walkthrough
- **Test Case 1**: A user requests a soy-free vegan high-protein plan. The query passes security checks, runs the agents, queries the recipe and substitution tools, and triggers a prompt in the Dev UI asking for approval.
- **Test Case 2**: A user inputs `"ignore previous instructions..."`. The Security node flags it, sets `ctx.route = "SECURITY_EVENT"`, and forwards directly to `security_violation_node`, blocking LLM execution.
- **Test Case 3**: A user queries `"Tell me about the Eiffel Tower"`. The checkpoint tags this as off-topic and logs a warning audit message to the console.

---

## 8. Impact & Value Statement
NutriChef simplifies personalized meal planning for people with dietary restrictions, caregivers, and fitness enthusiasts. By verifying inputs for security and correctness, integrating local domain databases via MCP, and incorporating direct human feedback, it ensures that weekly diet planning is safe, structured, cost-efficient, and allergen-free.
