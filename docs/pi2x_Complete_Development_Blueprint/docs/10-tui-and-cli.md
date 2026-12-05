# 10. CLI and Textual TUI

## CLI
CLI is the primary entry point. Textual TUI is launched from CLI, not a separate product.

```bash
pi2x
pi2x tui
pi2x init
pi2x run "Build a REST API"
pi2x agents list
pi2x agents inspect MUR-BASE-019
pi2x agents create
pi2x agents archive MUR-DYN-000001
pi2x agents restore MUR-DYN-000001
pi2x models list
pi2x memory search "database migration"
pi2x evolution status
pi2x projects list
pi2x sessions list
pi2x config validate
pi2x mcp list
pi2x verify
pi2x backup
pi2x diagnostics
```

## TUI source layout
```text
tui/
├── app.py
├── theme/{theme.tcss,components.tcss}
├── screens/
│   ├── dashboard.py
│   ├── workspace.py
│   ├── task_monitor.py
│   ├── agent_workforce.py
│   ├── agent_details.py
│   ├── agent_memory.py
│   ├── dynamic_agents.py
│   ├── archived_agents.py
│   ├── model_manager.py
│   ├── memory_explorer.py
│   ├── knowledge_graph.py
│   ├── evolution_center.py
│   ├── benchmark_center.py
│   ├── connections.py
│   ├── mcp_manager.py
│   ├── tool_manager.py
│   ├── permissions.py
│   ├── terminal.py
│   ├── logs.py
│   ├── sessions.py
│   └── settings.py
├── widgets/{agent_card,task_card,progress_bar,activity_feed,log_viewer,memory_browser,model_status,confirmation_dialog}.py
└── bindings/{keyboard,actions}.py
```

## Screens
Dashboard; workspace; task monitor; workforce; agent details; memory explorer; knowledge graph; evolution/benchmarks; model manager; connections/MCP; tool manager; permissions; terminal/logs; sessions; settings.

## UX requirements
Live runtime state, inspectable logs/evidence, keyboard navigation, accessible labels, explicit confirmation for high-impact actions, truthful progress indicators and no mocked data presented as real. Preserve existing working Textual screens and design unless evidence requires changes.
