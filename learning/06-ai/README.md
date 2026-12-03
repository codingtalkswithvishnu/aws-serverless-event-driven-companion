# Optional AI and bounded tools

Local parser and authorization checks require no model call:

```bash
uv run --frozen pytest -q tests/test_ai.py tests/test_agent_tools.py
```

`careflow/ai.py` requests a synthetic administrative summary through Bedrock
Converse. It requires a supported model or inference-profile identifier in
BEDROCK_MODEL_ID, an explicitly chosen Region, active credentials and the applicable
inference permissions. Select the actual identifier from the current Bedrock/Nova
documentation and your account's supported access; no fictitious default is used.

```bash
uv run --frozen python -m careflow.ai
```

The call incurs applicable inference charges. Output must be JSON containing only
summary and requiresReview=true. Passing this parser is not proof of factual
accuracy. A real asynchronous draft service also needs a versioned job identity,
approved data use, input revision checks, quota control, output retention,
current-version presentation, task evaluation and a human decision boundary.

`careflow/agent_tools.py` supplies only get_referral_status and get_review_policy.
Authenticated tenant is trusted context, not model-selected arguments. Unknown
tools and tenant arguments are refused. No booking or write tool exists. Tests
prove these bounded local decisions, not a live model's tool selection.

Bedrock/Nova inference, SageMaker hosting, HealthLake subscription integration and
AgentCore hosting are distinct capabilities. The repository supplies a live-call
adapter but does not provision endpoints, knowledge bases, memory, gateways or
AgentCore Runtime. Treat those as extensions with separately tested identity,
privacy, policy, model-quality, cost and cleanup requirements.
