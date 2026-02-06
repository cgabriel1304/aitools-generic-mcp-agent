"""
MCP Agent - Chat interface connecting LM Studio (gemma-3b) with local MCP server.
"""

import asyncio
import json
from contextlib import asynccontextmanager
from typing import Any

from openai import OpenAI
from mcp import ClientSession, types
from mcp.client.streamable_http import streamable_http_client


# Configuration
LM_STUDIO_BASE_URL = "http://localhost:1234/v1"
LM_STUDIO_MODEL = "gemma-3b"  # Use the model identifier shown in LM Studio
MCP_SERVER_URL = "http://localhost:8000/mcp"  # MCP endpoint (try /mcp if root fails)
MAX_TOOL_ITERATIONS = 10  # Prevent infinite tool loops


def mcp_tools_to_openai_format(tools: list[types.Tool]) -> list[dict[str, Any]]:
    """Convert MCP tools to OpenAI function calling format."""
    openai_tools = []
    for tool in tools:
        openai_tools.append({
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description or f"Tool: {tool.name}",
                "parameters": tool.inputSchema if tool.inputSchema else {"type": "object", "properties": {}},
            },
        })
    return openai_tools


def format_tool_result(content: list[Any]) -> str:
    """Extract text from MCP CallToolResult content."""
    parts = []
    for item in content:
        if isinstance(item, types.TextContent):
            parts.append(item.text)
        elif hasattr(item, "text"):
            parts.append(str(item.text))
        else:
            parts.append(str(item))
    return "\n".join(parts) if parts else "Tool executed successfully."


class MCPAgent:
    """Agent that connects LM Studio with MCP tools."""

    def __init__(
        self,
        lm_studio_url: str = LM_STUDIO_BASE_URL,
        model: str = LM_STUDIO_MODEL,
        mcp_url: str = MCP_SERVER_URL,
        mcp_session: ClientSession | None = None,
    ):
        self.lm_client = OpenAI(base_url=lm_studio_url, api_key="lm-studio")
        self.model = model
        self.mcp_url = mcp_url
        self.mcp_session = mcp_session

    async def call_mcp_tool(self, name: str, arguments: dict[str, Any]) -> str:
        """Execute a tool on the MCP server."""
        if not self.mcp_session:
            raise RuntimeError("MCP not connected. Call connect_mcp() first.")
        result = await self.mcp_session.call_tool(name, arguments)
        return format_tool_result(result.content)

    async def chat(self, user_message: str, conversation_history: list[dict] | None = None) -> str:
        """
        Process a user message through the agent loop.
        Uses LM Studio for LLM and MCP for tool execution.
        """
        if not self.mcp_session:
            raise RuntimeError("MCP not connected. Call connect_mcp() first.")

        # Get MCP tools in OpenAI format
        tools_response = await self.mcp_session.list_tools()
        openai_tools = mcp_tools_to_openai_format(tools_response.tools)

        messages: list[dict[str, Any]] = conversation_history or []
        messages.append({"role": "user", "content": user_message})

        system_prompt = """You are a helpful assistant with access to tools from an MCP server.
When you need to use a tool, respond with the appropriate tool call.
After receiving tool results, synthesize them into a helpful response for the user.
If no tools are needed, respond directly to the user's question."""

        # Prepend system message if not in history
        if not messages or messages[0].get("role") != "system":
            messages.insert(0, {"role": "system", "content": system_prompt})

        for _ in range(MAX_TOOL_ITERATIONS):
            response = self.lm_client.chat.completions.create(
                model=self.model,
                messages=messages,
                tools=openai_tools if openai_tools else None,
                tool_choice="auto" if openai_tools else None,
                temperature=0.7,
                max_tokens=2048,
            )

            choice = response.choices[0]
            message = choice.message

            # No tool calls - we have the final response
            if not message.tool_calls:
                return message.content or ""

            # Execute tool calls and continue the loop
            messages.append({
                "role": "assistant",
                "content": message.content or "",
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                    }
                    for tc in message.tool_calls
                ],
            })

            for tc in message.tool_calls:
                try:
                    args = json.loads(tc.function.arguments) if tc.function.arguments else {}
                    result = await self.call_mcp_tool(tc.function.name, args)
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": result,
                    })
                except Exception as e:
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": f"Error: {str(e)}",
                    })

        return "Maximum tool iterations reached. Please try a simpler query."


@asynccontextmanager
async def mcp_session_context(mcp_url: str):
    """Context manager for MCP connection."""
    async with streamable_http_client(mcp_url) as (read_stream, write_stream, _):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            yield session


async def run_chat():
    """Run the interactive chat loop."""
    print("Connecting to MCP server at", MCP_SERVER_URL, "...")
    try:
        async with mcp_session_context(MCP_SERVER_URL) as session:
            tools_response = await session.list_tools()
            tool_names = [t.name for t in tools_response.tools]
            print(f"Connected! Available tools: {', '.join(tool_names) or 'none'}")
    except Exception as e:
        print(f"Failed to connect to MCP: {e}")
        print("Tip: Ensure your MCP server is running at http://localhost:8000")
        print("     If your MCP uses a different path, edit MCP_SERVER_URL in agent.py")
        return

    print("\nConnecting to LM Studio at", LM_STUDIO_BASE_URL, "...")
    print("Using model:", LM_STUDIO_MODEL)
    print("\n" + "=" * 50)
    print("MCP Agent Chat - Type your messages (or 'quit' to exit)")
    print("=" * 50)

    conversation: list[dict] = []

    async with mcp_session_context(MCP_SERVER_URL) as session:
        agent = MCPAgent(mcp_session=session)
        try:
            while True:
                try:
                    user_input = input("\nYou: ").strip()
                    if not user_input:
                        continue
                    if user_input.lower() in ("quit", "exit", "q"):
                        break

                    print("\nAgent: ", end="", flush=True)
                    response = await agent.chat(user_input, conversation)
                    print(response)

                    # Update conversation for context
                    conversation.append({"role": "user", "content": user_input})
                    conversation.append({"role": "assistant", "content": response})

                except EOFError:
                    print("\n")
                    break
                except KeyboardInterrupt:
                    print("\nInterrupted.")
                    break
                except Exception as e:
                    print(f"\nError: {e}")
        finally:
            print("\nDisconnected. Goodbye!")


if __name__ == "__main__":
    asyncio.run(run_chat())
