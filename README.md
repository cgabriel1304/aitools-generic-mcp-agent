# MCP Agent

A Python chat agent that connects **LM Studio** (running gemma-3b) with a local **MCP server**, providing a conversational interface to query your MCP tools.

## Prerequisites

- **LM Studio** running with gemma-3b (or similar) loaded on port 1234
- **MCP server** running at http://localhost:8000
- Python 3.10+

## Setup

1. **Install dependencies:**

```bash
pip install -r requirements.txt
```

2. **Ensure LM Studio is running:**
   - Open LM Studio
   - Load the gemma-3b model
   - Start the local server (Settings → Local Server → port 1234)

3. **Ensure your MCP server is running** at http://localhost:8000

## Configuration

Edit the constants at the top of `agent.py` if needed:

| Constant | Default | Description |
|----------|---------|-------------|
| `LM_STUDIO_BASE_URL` | `http://localhost:1234/v1` | LM Studio API base URL |
| `LM_STUDIO_MODEL` | `gemma-3b` | Model identifier (use the name shown in LM Studio) |
| `MCP_SERVER_URL` | `http://localhost:8000/mcp` | MCP server URL |

**MCP path note:** If your MCP server is mounted at the root (e.g. `http://localhost:8000`), change `MCP_SERVER_URL` to `http://localhost:8000` or the correct path (e.g. `http://localhost:8000/mcp` for FastMCP).

## Usage

Run the chat interface:

```bash
python agent.py
```

Then type your messages. The agent will:
1. Send your message to the LM Studio model
2. Use MCP tools when the model decides they're needed
3. Return a response based on tool results and model output

Type `quit`, `exit`, or `q` to exit.

## How It Works

- **LM Studio** provides the LLM (OpenAI-compatible API) for reasoning and deciding when to call tools
- **MCP** provides the tools (functions) the agent can execute
- The agent converts MCP tools to OpenAI function-calling format and runs an agentic loop: user message → LLM → tool calls → MCP execution → LLM synthesis → response

## Troubleshooting

- **"Failed to connect to MCP"**: Ensure your MCP server is running and the URL/path is correct
- **"Connection refused" to LM Studio**: Start the local server in LM Studio (port 1234)
- **Model not found**: Use the exact model identifier shown in LM Studio (e.g. `gemma-3-4b-it` or `gemma-3b`)
