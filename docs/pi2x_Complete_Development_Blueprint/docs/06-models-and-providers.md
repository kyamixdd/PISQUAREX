# 6. Model Runtime and Provider Independence

All model access passes through a normalized interface and router. Agents must not depend directly on provider SDKs.

## Proposed modules
`models/`: model manager, registry, catalog, selector, router, capabilities, benchmarks, fallback, health, token estimator, cost tracker, context manager and adapters for chat/completion/embeddings/tool calling.

`providers/`: base interface, registry, local adapters (Ollama, llama.cpp, vLLM, OpenAI-compatible endpoint), cloud adapters (OpenAI, Anthropic, Google, Mistral, OpenRouter) and custom endpoint.

Provider names are proposed adapters; exact support depends on API compatibility, licensing and maintenance.

## Router responsibilities
Match task capability; consider context length, tool calling, latency, local hardware, provider health, privacy/data egress and configured cost. Normalize responses and tool calls; track errors and provide controlled fallback.

## Local-first
Local inference must be first-class. Support local inference servers through adapters where feasible. A fully local profile should not require cloud credentials. Actual capability depends on hardware, quantization, context, concurrency and task complexity.

## Context and cost
Track usage where APIs expose it; label estimates where not. Retrieve relevant memory instead of injecting entire histories. Preserve evidence when summarizing context.

## Credentials
Load from environment variables or secure local credential store. Never commit keys or unnecessarily place them in prompts/logs.
