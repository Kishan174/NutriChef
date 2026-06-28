.PHONY: install playground run test dashboard

install:
	uv sync

playground:
	adk web app --host 127.0.0.1 --port 18081 --allow_origins http://127.0.0.1:18000 --allow_origins http://localhost:18000 --reload_agents

run:
	uvicorn app.agent_runtime_app:agent_runtime --host 127.0.0.1 --port 8080

test:
	pytest tests/

dashboard:
	python -m http.server 18000 --directory frontend

