from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter()

HTML_CONTENT = """
<!DOCTYPE html>
<html>
<head>
    <title>MandiBhav Web Chat Test</title>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <style>
        body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; max-width: 800px; margin: 0 auto; background: #efeae2; padding: 20px; }
        .header-bar { background: #075e54; color: white; padding: 15px 20px; border-radius: 10px 10px 0 0; display: flex; justify-content: space-between; align-items: center; }
        .header-bar h2 { margin: 0; font-size: 1.2rem; }
        #chatbox { background: #e5ddd5; padding: 20px; height: 60vh; overflow-y: auto; display: flex; flex-direction: column; gap: 10px; border-left: 1px solid #ccc; border-right: 1px solid #ccc; }
        .msg { padding: 8px 12px; border-radius: 7.5px; max-width: 85%; line-height: 1.5; font-size: 15px; position: relative; box-shadow: 0 1px 1px rgba(0,0,0,0.1); white-space: pre-wrap; word-wrap: break-word; }
        .msg.user { background: #dcf8c6; align-self: flex-end; border-top-right-radius: 0; }
        .msg.bot { background: #ffffff; align-self: flex-start; border-top-left-radius: 0; }
        .msg.thinking { opacity: 0.7; font-style: italic; }
        .controls { display: flex; gap: 10px; margin-top: 0; padding: 15px; background: #f0f0f0; border-radius: 0 0 10px 10px; border: 1px solid #ccc; border-top: none; }
        input[type="text"] { flex-grow: 1; padding: 12px 15px; border: none; border-radius: 20px; font-size: 15px; outline: none; }
        button { padding: 10px 20px; background: #00a884; color: white; border: none; border-radius: 20px; cursor: pointer; font-weight: bold; font-size: 15px; }
        button:hover { background: #008f6f; }
        button:disabled { background: #a5d6ca; cursor: not-allowed; }
        .phone-config { margin-bottom: 15px; background: white; padding: 10px; border-radius: 10px; display: flex; gap: 10px; align-items: center; box-shadow: 0 1px 2px rgba(0,0,0,0.1); }
        .phone-config input { border: 1px solid #ccc; border-radius: 5px; padding: 8px; flex-grow: 1; }
        .phone-config button { background: #666; border-radius: 5px; padding: 8px 15px; }
    </style>
</head>
<body>
    <div class="phone-config">
        <label><strong>Test Phone Number:</strong></label>
        <input type="text" id="phone" value="test_user_123">
        <button onclick="clearChat()">Clear Chat</button>
    </div>

    <div class="header-bar">
        <h2>MandiBhav AI Chat Simulator</h2>
        <span style="font-size: 0.9em; opacity: 0.8;">Same behavior as WhatsApp</span>
    </div>
    
    <div id="chatbox">
        <div class="msg bot">Hello! I am MandiBhav AI. You can test your WhatsApp functionality directly here. How can I help you today?</div>
    </div>
    
    <div class="controls">
        <input type="text" id="message" placeholder="Type a message (e.g. 'Tomato prices in UP')..." onkeypress="if(event.key === 'Enter') sendMessage()">
        <button onclick="sendMessage()" id="sendBtn">Send</button>
    </div>

    <script>
        const chatbox = document.getElementById("chatbox");
        const msgInput = document.getElementById("message");
        const phoneInput = document.getElementById("phone");
        const sendBtn = document.getElementById("sendBtn");

        function appendMessage(sender, text, isThinking = false) {
            const div = document.createElement("div");
            div.className = `msg ${sender} ${isThinking ? 'thinking' : ''}`;
            div.textContent = text;
            chatbox.appendChild(div);
            chatbox.scrollTop = chatbox.scrollHeight;
            return div;
        }

        function clearChat() {
            chatbox.innerHTML = '<div class="msg bot">Chat cleared. Ready for new messages.</div>';
        }

        async function sendMessage() {
            const text = msgInput.value.trim();
            const phone = phoneInput.value.trim();
            if (!text || !phone) return;

            appendMessage("user", text);
            msgInput.value = "";
            sendBtn.disabled = true;

            const thinkingDiv = appendMessage("bot", "Thinking... (fetching from backend)", true);

            try {
                // Call the exact same endpoint the Node.js WhatsApp bridge uses
                const res = await fetch("/api/messages/process", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ phone, text })
                });
                
                const data = await res.json();
                chatbox.removeChild(thinkingDiv);
                
                if (data && data.data && data.data.reply) {
                    appendMessage("bot", data.data.reply);
                } else {
                    appendMessage("bot", "Error: No reply from server or invalid format.");
                }
            } catch (err) {
                chatbox.removeChild(thinkingDiv);
                appendMessage("bot", `Error: ${err.message}`);
            } finally {
                sendBtn.disabled = false;
                msgInput.focus();
            }
        }
    </script>
</body>
</html>
"""

@router.get("")
def get_chat_interface():
    """Serves a simple HTML chat UI to test the bot without WhatsApp."""
    return HTMLResponse(content=HTML_CONTENT)
