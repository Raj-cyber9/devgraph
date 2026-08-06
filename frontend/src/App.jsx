import { useState } from "react";
import ChatPanel from "./components/ChatPanel";
import GraphView from "./components/GraphView";
import { cloneRepo, buildGraph } from "./api/devgraphApi";
import "./App.css";

function App() {
  const [url, setUrl] = useState("");
  const [activeRepo, setActiveRepo] = useState(null);
  const [status, setStatus] = useState("idle");
  const [pendingQuestion, setPendingQuestion] = useState(null);

  const extractName = (u) => u.replace(/\/$/, "").split("/").pop();

  const handleAnalyze = async (e) => {
    e.preventDefault();
    if (!url.trim()) return;
    try {
      setStatus("cloning");
      await cloneRepo(url);
      setStatus("building");
      await buildGraph(url);
      setActiveRepo(extractName(url));
      setStatus("ready");
    } catch {
      setStatus("error");
    }
  };

  // Called when user clicks a node in the graph
  const handleNodeClick = (node) => {
    let question = "";
    if (node.type === "File") question = `What does ${node.label} do?`;
    else if (node.type === "Class") question = `What is the ${node.label} class responsible for?`;
    else if (node.type === "Function") question = `What does the ${node.label} function do?`;
    setPendingQuestion(question);
  };

  const statusText = {
    idle: null,
    cloning: "// cloning repository...",
    building: "// building knowledge graph...",
    ready: `// ${activeRepo} ready`,
    error: "// error — check backend terminal",
  };

  return (
    <div className="app">
      <header className="header">
        <div className="header-logo">Dev<span>Graph</span></div>
        <div className="header-tag">repository intelligence</div>
      </header>

      <div className="input-bar">
        <span className="input-prompt">&gt; analyze</span>
        <form onSubmit={handleAnalyze} style={{ flex: 1, display: "flex", gap: 12 }}>
          <input
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="https://github.com/user/repo"
            disabled={status === "cloning" || status === "building"}
          />
          <button
            type="submit"
            disabled={status === "cloning" || status === "building" || !url.trim()}
          >
            Run
          </button>
        </form>
        {statusText[status] && (
          <span className={`input-status ${status === "error" ? "input-error" : ""}`}>
            {statusText[status]}
          </span>
        )}
      </div>

      {activeRepo && (
        <div className="panels">
          <div className="panel">
            <div className="panel-header">
              <span className="panel-header-dot" />
              chat — {activeRepo}
            </div>
            <ChatPanel
              repoName={activeRepo}
              pendingQuestion={pendingQuestion}
              onPendingQuestionHandled={() => setPendingQuestion(null)}
            />
          </div>
          <div className="panel">
            <div className="panel-header">
              <span className="panel-header-dot" style={{ background: "#22c55e" }} />
              graph — {activeRepo}
            </div>
            <GraphView repoName={activeRepo} onNodeClick={handleNodeClick} />
          </div>
        </div>
      )}
    </div>
  );
}

export default App;