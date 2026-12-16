---
name: mcp-builder
description: Design, implement, review or evaluate the Turbo EA Python MCP server. Use for specifications, plans and changes involving tools, resources, prompts, transport or APIs consumed by the server. Skip when simply calling an existing tool.
license: Apache-2.0 for the bundled Anthropic references. See both license files below.
---

# MCP Builder for Turbo EA

Follow the [project role assignment](../../../AGENTS.md#ai-assistant-guidelines) and [MCP conventions](../../../.claude/rules/mcp-server.md) in both Codex and Claude Code. They take precedence over the examples below. If a recommendation conflicts with an existing contract, explain the trade-off and propose the change separately.

## Choose a reference

- For tool design, consult [best practices](reference/mcp_best_practices.md). Check that a caller can choose the right tool, supply valid arguments, interpret the result and recover from errors. Preserve existing tool names, argument shapes, pagination and response formats.
- For implementation, consult the relevant sections of the [Python guide](reference/python_mcp_server.md). Use the SDK range in [pyproject.toml](../../../mcp-server/pyproject.toml) and the matching [Python SDK v1 documentation](https://github.com/modelcontextprotocol/python-sdk/tree/v1.x). Follow the existing [server registration](../../../mcp-server/turbo_ea_mcp/server.py) and HTTP client. Keep project authentication, session handling and write controls. Check the distinct rules for extension tools.
- For changes to a tool, add or update targeted [tests](../../../mcp-server/tests/). Cover the affected contract and relevant failure cases. Keep test data synthetic and isolated from the protected instance.
- For a requested usability evaluation, use the question and answer guidelines in the [evaluation guide](reference/evaluation.md) to design reproducible, read-only scenarios with synthetic fixtures. Choose the number and difficulty of scenarios to fit the task. The ten-question example is optional. Skip the execution and setup instructions. External model calls, installation commands and live service access require separate authorization. The upstream evaluation scripts are excluded.

## Additional references

Follow the phase matrix in the [MCP guidelines](../../../dev/MCP_GUIDELINES.md). For related tools, use [tool design](reference/tool-design.md) to explain when to choose each one. Keep the existing per-tool contracts. Treat catalog and deployment alternatives as proposals for separate review.

- For interactive input, read [elicitation](reference/elicitation.md). Check client support and offer a text fallback for ordinary choices. Ignore the Python example that asks for an API key. Never solicit passwords, tokens or API keys in forms, tool arguments or chat. Use the existing authentication flow.
- For progress, cancellation and client capabilities, consult [server capabilities](reference/server-capabilities.md).
- For reusable context or user-invoked workflows, see [resources and prompts](reference/resources-and-prompts.md).

These references include examples for other clients and frameworks. Use the project's `mcp.server.fastmcp` and the installed SDK contract. Do not copy standalone FastMCP 3.x imports or assume a Claude-specific feature is available in Codex.

## Source

The project entry point replaces both upstream workflows. Update the following sources independently and review compatibility before changing a revision.

- The Python, best practices and evaluation guides and [their license](LICENSE.txt) come from [Anthropic MCP Builder at ca45fc496a](https://github.com/anthropics/skills/tree/ca45fc496a3436251f191354091d557da31c15b5/skills/mcp-builder).
- The four additional references and [their license](LICENSE-build-mcp-server.txt) come from [Anthropic Build MCP Server at b00abee24e](https://github.com/anthropics/claude-plugins-official/tree/b00abee24ea2dd020f56fcb65e9fa3230522a3ec/plugins/mcp-server-dev/skills/build-mcp-server).
