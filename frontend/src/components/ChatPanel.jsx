import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import { askQuestion } from "../api/devgraphApi";
import { extractMentions } from "../lib/mentions";

const SUGGESTIONS = [
  "How does routing work?",
  "What does this repo depend on?",
  "Where is error handling done?",
];

const clock = (t) =>
  new Date(t).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false });

export default function ChatPanel({ repoName, label, pending, onPendingHandled, onMentions }) {
  const shown = label || repoName;
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [thinking, setThinking] = useState(false);
  const bottomRef = useRef(null);
  const busy = useRef(false);
  const queue = useRef([]);
  const runRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, thinking]);

  const run = async (question) => {
    busy.current = true;
    setMessages((m) => [...m, { role: "user", text: question, at: Date.now() }]);
    setThinking(true);
    try {
      const res = await askQuestion(repoName, question);
      const text = res.answer || "The backend returned an empty answer.";
      setMessages((m) => [...m, { role: "assistant", text, intent: res.intent_detected, at: Date.now() }]);
      onMentions?.(extractMentions(text));
    } catch (err) {
      const why =
        err.code === "ERR_NETWORK"
          ? "Could not reach the backend on port 8000. Check that uvicorn is running."
          : "The backend returned an error. Check the uvicorn terminal for details.";
      setMessages((m) => [...m, { role: "assistant", text: why, bad: true, at: Date.now() }]);
    } finally {
      busy.current = false;
      setThinking(false);
      const next = queue.current.shift();
      if (next) runRef.current(next);
    }
  };
  runRef.current = run;

  const ask = (question) => {
    if (!repoName || !question.trim()) return;
    if (busy.current) queue.current.push(question);
    else run(question);
  };

  // A node was clicked in the graph.
  useEffect(() => {
    if (!pending) return;
    ask(pending.text);
    onPendingHandled?.();
  }, [pending]);

  const submit = (e) => {
    e.preventDefault();
    const q = input.trim();
    if (!q) return;
    setInput("");
    ask(q);
  };

  return (
    <div className="chat">
      <div className="chat-log" aria-live="polite">
        {messages.length === 0 && (
          <div className="chat-empty">
            {repoName ? (
              <>
                <p>
                  Ask anything about <b>{shown}</b>. Answers come from the knowledge graph, so they name real files,
                  classes and functions.
                </p>
                <p>You can also click a node in the graph and the question is asked for you.</p>
                <div className="chips">
                  {SUGGESTIONS.map((s) => (
                    <button key={s} type="button" className="chip" onClick={() => ask(s)}>
                      {s}
                    </button>
                  ))}
                </div>
              </>
            ) : (
              <>
                <p>No repository loaded yet.</p>
                <p>Paste a GitHub URL in the command bar above and press Run. When the graph is ready, you can ask questions here.</p>
              </>
            )}
          </div>
        )}

        {messages.map((msg, i) => (
          <article key={i} className={`msg ${msg.role} ${msg.bad ? "bad" : ""}`}>
            <header className="msg-head">
              <span className="msg-time">{clock(msg.at)}</span>
              <span className="msg-who">{msg.role === "user" ? "you" : "devgraph"}</span>
              {msg.intent && <span className="tag">{msg.intent.replace(/_/g, " ")}</span>}
            </header>
            <div className="msg-body">
              {msg.role === "assistant" ? (
                <ReactMarkdown components={{ a: (p) => <a {...p} target="_blank" rel="noreferrer" /> }}>
                  {msg.text}
                </ReactMarkdown>
              ) : (
                msg.text
              )}
            </div>
          </article>
        ))}

        {thinking && (
          <div className="thinking" role="status">
            Reading the graph<span className="caret" aria-hidden="true" />
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      <form className="chat-form" onSubmit={submit}>
        <span className="chat-prompt" aria-hidden="true">&gt;</span>
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder={repoName ? `Ask about ${shown}` : "Load a repository first"}
          disabled={!repoName}
          aria-label="Question about the repository"
        />
        <button type="submit" className="btn small" disabled={!repoName || !input.trim()}>
          Send
        </button>
      </form>
    </div>
  );
}
