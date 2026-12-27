import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import { chat } from "../api/devgraphApi";
import { extractMentions } from "../lib/mentions";

const SUGGESTIONS = [
  "Give me an overview of this codebase",
  "Which files do the most other files depend on?",
  "Where is error handling done?",
  "How would I add a new feature here?",
];

const clock = (t) =>
  new Date(t).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false });

const errorText = (err) => {
  const detail = err?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (err?.code === "ERR_NETWORK") return "Could not reach the backend on port 8000. Check that uvicorn is running.";
  if (err?.code === "ECONNABORTED") return "The assistant took too long to answer. Try a narrower question.";
  return "Something went wrong. Check the uvicorn terminal for details.";
};

export default function ChatPanel({ repoName, label, pending, onPendingHandled, onMentions }) {
  const shown = label || repoName;
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [thinking, setThinking] = useState(false);
  const bottomRef = useRef(null);
  const busy = useRef(false);
  const queue = useRef([]);
  const runRef = useRef(null);
  // What the model sees. Kept in a ref so a queued question always sees the latest answers.
  const history = useRef([]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, thinking]);

  const run = async (question) => {
    busy.current = true;
    history.current.push({ role: "user", content: question });
    setMessages((m) => [...m, { role: "user", text: question, at: Date.now() }]);
    setThinking(true);
    try {
      const res = await chat(repoName, [...history.current]); // a copy: the ref keeps changing
      const text = res.answer || "The assistant returned an empty answer.";
      history.current.push({ role: "assistant", content: text });
      setMessages((m) => [...m, { role: "assistant", text, steps: res.steps || [], at: Date.now() }]);
      onMentions?.(extractMentions(text));
    } catch (err) {
      history.current.pop(); // a failed question should not stay in the conversation
      setMessages((m) => [...m, { role: "assistant", text: errorText(err), bad: true, at: Date.now() }]);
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
                  Ask anything about <b>{shown}</b>. The assistant searches the graph, reads files and searches the text,
                  then answers with file and line references.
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
            {msg.steps?.length > 0 && (
              <details className="steps-log">
                <summary>
                  Looked at {msg.steps.length} {msg.steps.length === 1 ? "thing" : "things"} to answer this
                </summary>
                <ul>
                  {msg.steps.map((s, j) => (
                    <li key={j} className={s.ok ? "ok" : "fail"}>
                      {s.summary}
                      {!s.ok && <span className="step-note"> (did not work)</span>}
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </article>
        ))}

        {thinking && (
          <div className="thinking" role="status">
            Looking through the code<span className="caret" aria-hidden="true" />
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
