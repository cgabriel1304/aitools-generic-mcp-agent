"""
Web server for MCP Agent chat interface.
"""

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from agent import MCPAgent, MCP_SERVER_URL, mcp_session_context

# Use port 8080 to avoid conflict with MCP server on 8000
SERVER_PORT = 8080
BASE_URL = f"http://localhost:{SERVER_PORT}"

# Global agent session - reused across requests
_mcp_session = None
_agent = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage MCP connection for the app lifetime."""
    global _mcp_session, _agent
    async with mcp_session_context(MCP_SERVER_URL) as session:
        _mcp_session = session
        _agent = MCPAgent(mcp_session=session)
        yield
    _mcp_session = None
    _agent = None


app = FastAPI(title="MCP Agent Chat", lifespan=lifespan)


class ChatRequest(BaseModel):
    message: str


class ChatResponse(BaseModel):
    response: str


@app.get("/", response_class=HTMLResponse)
async def index():
    """Serve the chat UI."""
    return HTML_CONTENT


@app.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    """Process a chat message."""
    if _agent is None:
        raise HTTPException(status_code=503, detail="Agent not initialized")
    try:
        response = await _agent.chat(req.message)
        return ChatResponse(response=response)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


HTML_CONTENT = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>MCP Agent Chat</title>
    <style>
        * { box-sizing: border-box; }
        body {
            font-family: system-ui, -apple-system, sans-serif;
            max-width: 720px;
            margin: 0 auto;
            padding: 1.5rem;
            background: #0f0f12;
            color: #e4e4e7;
            min-height: 100vh;
        }
        h1 { font-size: 1.25rem; margin-bottom: 1.5rem; color: #a1a1aa; }
        #messages {
            display: flex;
            flex-direction: column;
            gap: 1rem;
            margin-bottom: 1.5rem;
            max-height: 60vh;
            overflow-y: auto;
        }
        .msg { padding: 0.75rem 1rem; border-radius: 0.5rem; max-width: 85%; }
        .user { background: #27272a; align-self: flex-end; }
        .agent { background: #18181b; align-self: flex-start; border: 1px solid #27272a; }
        .error { background: #7f1d1d; color: #fecaca; }
        form { display: flex; gap: 0.5rem; }
        input {
            flex: 1;
            padding: 0.75rem 1rem;
            border-radius: 0.5rem;
            border: 1px solid #3f3f46;
            background: #18181b;
            color: #e4e4e7;
            font-size: 1rem;
        }
        input:focus { outline: none; border-color: #71717a; }
        button {
            padding: 0.75rem 1.25rem;
            border-radius: 0.5rem;
            border: none;
            background: #3b82f6;
            color: white;
            font-weight: 500;
            cursor: pointer;
        }
        button:hover { background: #2563eb; }
        button:disabled { opacity: 0.5; cursor: not-allowed; }
        .loading { color: #71717a; font-style: italic; }
    </style>
</head>
<body>
    <h1>MCP Agent Chat</h1>
    <div id="messages"></div>
    <form id="form">
        <input type="text" id="input" placeholder="Type a message..." autocomplete="off" />
        <button type="submit" id="submit">Send</button>
    </form>

    <script>
        const messages = document.getElementById('messages');
        const form = document.getElementById('form');
        const input = document.getElementById('input');
        const submit = document.getElementById('submit');

        function addMsg(role, text, isError = false) {
            const div = document.createElement('div');
            div.className = 'msg ' + role + (isError ? ' error' : '');
            div.textContent = text;
            messages.appendChild(div);
            messages.scrollTop = messages.scrollHeight;
        }

        form.addEventListener('submit', async (e) => {
            e.preventDefault();
            const text = input.value.trim();
            if (!text) return;

            input.value = '';
            submit.disabled = true;
            addMsg('user', text);

            const loading = document.createElement('div');
            loading.className = 'msg agent loading';
            loading.textContent = 'Thinking...';
            messages.appendChild(loading);
            messages.scrollTop = messages.scrollHeight;

            try {
                const res = await fetch('/chat', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ message: text })
                });
                loading.remove();
                const data = await res.json();
                if (res.ok) {
                    addMsg('agent', data.response);
                } else {
                    addMsg('agent', data.detail || 'Error', true);
                }
            } catch (err) {
                loading.remove();
                addMsg('agent', err.message || 'Network error', true);
            }
            submit.disabled = false;
        });
    </script>
</body>
</html>
"""
