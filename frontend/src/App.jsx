import { useCallback, useState } from "react";
import Window from "./components/Window";
import CommandBar from "./components/CommandBar";
import ChatPanel from "./components/ChatPanel";
import GraphView from "./components/GraphView";
import StatusBar from "./components/StatusBar";
import { cloneRepo, buildGraph } from "./api/devgraphApi";
import "./App.css";

const questionFor = (node) => {
  if (node.type === "File") return `What does ${node.label} do?`;
  if (node.type === "Class") return `What is the ${node.label} class responsible for?`;
  return `What does the ${node.label} function do?`;
};

const readCrt = () => {
  try {
    return localStorage.getItem("devgraph-scanlines") !== "off";
  } catch {
    return true;
  }
};

export default function App() {
  const [url, setUrl] = useState("");
  const [repo, setRepo] = useState(null); // backend id, e.g. "pallets__flask"
  const [label, setLabel] = useState(null); // what to show people, e.g. "pallets/flask"
  const [languages, setLanguages] = useState(null);
  const [stage, setStage] = useState("idle"); // idle | cloning | building | ready | error
  const [error, setError] = useState("");
  const [pending, setPending] = useState(null);
  const [mentions, setMentions] = useState([]);
  const [hover, setHover] = useState(null);
  const [stats, setStats] = useState(null);
  const [fx, setFx] = useState(() =>
    window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ? "off" : "magnet"
  );
  const [crt, setCrt] = useState(readCrt);

  const analyze = async (e) => {
    e.preventDefault();
    const target = url.trim();
    if (!target || stage === "cloning" || stage === "building") return;
    setError("");
    try {
      setStage("cloning");
      await cloneRepo(target);

      setStage("building");
      const built = await buildGraph(target);

      setMentions([]);
      setRepo(built.repo); // the backend decides the id, so two owners' "utils" repos never clash
      setLabel(built.display);
      setLanguages(built.languages);
      setStage("ready");
    } catch (err) {
      setStage("error");
      setError(
        err.code === "ERR_NETWORK"
          ? "Could not reach the backend on port 8000. Start it with: uvicorn backend.main:app --reload"
          : err.response?.data?.detail || err.message || "The request failed."
      );
    }
  };

  const onNodeClick = useCallback((node) => {
    setPending({ id: Date.now(), text: questionFor(node) });
  }, []);

  const toggleCrt = () => {
    setCrt((on) => {
      try {
        localStorage.setItem("devgraph-scanlines", on ? "off" : "on");
      } catch {
        /* storage may be unavailable */
      }
      return !on;
    });
  };

  return (
    <div className="app" data-crt={crt ? "on" : "off"}>
      <div className="crt" aria-hidden="true" />

      <header className="topbar">
        <h1 className="logo">
          <svg width="30" height="30" viewBox="0 0 14 14" shapeRendering="crispEdges" aria-hidden="true">
            <rect x="5" y="2" width="4" height="1" fill="#928374" />
            <rect x="2" y="5" width="1" height="5" fill="#928374" />
            <rect x="2" y="10" width="3" height="1" fill="#928374" />
            <rect x="10" y="5" width="1" height="5" fill="#928374" />
            <rect x="8" y="10" width="3" height="1" fill="#928374" />
            <rect x="1" y="1" width="4" height="4" fill="#fabd2f" />
            <rect x="9" y="1" width="4" height="4" fill="#8ec07c" />
            <rect x="5" y="9" width="4" height="4" fill="#d3869b" />
          </svg>
          <span className="logo-word">
            dev<b>graph</b>
          </span>
        </h1>
        <p className="tagline">Ask a codebase questions. Explore it as a graph.</p>
        <span className="spacer" />
        <a className="toplink" href="https://github.com/Raj-cyber9/devgraph" target="_blank" rel="noreferrer">
          github.com/Raj-cyber9/devgraph
        </a>
      </header>

      <CommandBar url={url} setUrl={setUrl} onSubmit={analyze} stage={stage} error={error} languages={languages} />

      <main className="workspace">
        <Window title="graph" note={label ?? "demo data"} className="win-graph">
          <GraphView
            repoName={repo}
            fx={fx}
            onToggleFx={() => setFx((v) => (v === "magnet" ? "off" : "magnet"))}
            onNodeClick={onNodeClick}
            onHover={setHover}
            onStats={setStats}
            mentions={mentions}
            overlay={
              !repo && (
                <div className="overlay">
                  <div className="overlay-card px-box">
                    <p className="overlay-title">This is demo data</p>
                    <p>Move your cursor over it. Paste a GitHub URL above to load a real repository.</p>
                  </div>
                </div>
              )
            }
          />
        </Window>

        <Window title="ask" note={label ?? "waiting for a repo"} className="win-chat">
          <ChatPanel
            key={repo ?? "none"}
            repoName={repo}
            label={label}
            pending={pending}
            onPendingHandled={() => setPending(null)}
            onMentions={setMentions}
          />
        </Window>
      </main>

      <StatusBar stage={stage} repo={label} stats={stats} hover={hover} fx={fx} crt={crt} onToggleCrt={toggleCrt} />
    </div>
  );
}
