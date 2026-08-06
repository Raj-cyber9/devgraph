import { useState, useRef, useEffect } from "react";
import ReactMarkdown from "react-markdown";
import { askQuestion } from "../api/devgraphApi";

export default function ChatPanel({ repoName, pendingQuestion, onPendingQuestionHandled }) {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [thinking, setThinking] = useState(false);
  const bottomRef = useRef(null);

  // ✅ NEW — when a node is clicked in the graph, auto-send the question
  useEffect(() => {
    if (!pendingQuestion) return;
    onPendingQuestionHandled();
    sendQuestion(pendingQuestion);
  }, [pendingQuestion]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, thinking]);

  // Extract send logic into a reusable function
  const sendQuestion = async (question) => {
    setMessages((m) => [...m, { role: "user", text: question }]);
    setThinking(true);

    try {
      const res = await askQuestion(repoName, question);
      setMessages((m) => [...m, { role: "assistant", text: res.answer }]);
    } catch {
      setMessages((m) => [...m, { role: "assistant", text: "// error reaching backend" }]);
    } finally {
      setThinking(false);
    }
  };

  const send = async (e) => {
    e.preventDefault();
    const q = input.trim();
    if (!q || thinking) return;
    setInput("");
    await sendQuestion(q);
  };

  // ... rest of the component stays the same

  return (
    <>
      <div className="chat-messages">
        {messages.length === 0 && (
          <div className="chat-empty">
            <p>// ready to answer questions about {repoName}</p>
            <p>// try: "how does routing work?"</p>
            <p>// try: "what does the Flask class depend on?"</p>
            <p>// try: "which files handle requests?"</p>
          </div>
        )}

        {messages.map((msg, i) => (
          <div key={i} className={`chat-msg ${msg.role}`}>
            <div className="chat-msg-label">
              {msg.role === "user" ? "> you" : "// devgraph"}
            </div>
            <div className="chat-msg-body">
              {msg.role === "assistant"
                ? <ReactMarkdown>{msg.text}</ReactMarkdown>
                : msg.text}
            </div>
          </div>
        ))}

        {thinking && (
          <div className="chat-thinking">// thinking...</div>
        )}

        <div ref={bottomRef} />
      </div>

      <form className="chat-input-row" onSubmit={send}>
        <span>&gt;</span>
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="ask anything about this codebase..."
          disabled={thinking}
        />
        <button type="submit" disabled={thinking || !input.trim()}>Send</button>
      </form>
    </>
  );
}