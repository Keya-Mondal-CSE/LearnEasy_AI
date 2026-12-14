const statusBox = document.getElementById("status");
const resultPanel = document.getElementById("resultPanel");
const resultText = document.getElementById("resultText");
const resultTitle = document.getElementById("resultTitle");

function preferences() {
  return {
    level: document.getElementById("level").value,
    language: document.getElementById("language").value
  };
}
function showStatus(message, isError=false) {
  statusBox.textContent = message;
  statusBox.className = isError ? "status error-text" : "status";
}
function renderText(target, text) {
  target.textContent = text;
}
document.querySelectorAll(".action-btn").forEach(button => {
  button.addEventListener("click", async () => {
    const oldText = button.textContent;
    button.disabled = true;
    button.textContent = "Working...";
    showStatus("IBM Granite is preparing your result. Please wait...");
    try {
      const response = await fetch("/api/ai", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({...preferences(), action: button.dataset.action})
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Something went wrong.");
      resultTitle.textContent = data.title;
      renderText(resultText, data.answer);
      resultPanel.hidden = false;
      resultPanel.scrollIntoView({behavior: "smooth", block: "start"});
      showStatus("Your result is ready.");
    } catch (error) {
      showStatus(error.message, true);
    } finally {
      button.disabled = false;
      button.textContent = oldText;
    }
  });
});
document.getElementById("copyResult").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(resultText.textContent);
    showStatus("Result copied to clipboard.");
  } catch {
    showStatus("Could not copy automatically. Select the result and copy it.", true);
  }
});
document.getElementById("chatForm").addEventListener("submit", async event => {
  event.preventDefault();
  const input = document.getElementById("question");
  const question = input.value.trim();
  if (!question) return;
  const log = document.getElementById("chatLog");
  const userBubble = document.createElement("div");
  userBubble.className = "chat-bubble user";
  userBubble.textContent = question;
  log.appendChild(userBubble);
  input.value = "";
  const waiting = document.createElement("div");
  waiting.className = "chat-bubble assistant";
  waiting.textContent = "Thinking...";
  log.appendChild(waiting);
  log.scrollTop = log.scrollHeight;
  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({...preferences(), question})
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Something went wrong.");
    waiting.textContent = data.answer;
  } catch (error) {
    waiting.textContent = "Error: " + error.message;
  }
  log.scrollTop = log.scrollHeight;
});
