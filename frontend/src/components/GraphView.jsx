import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import GraphCanvas from "./GraphCanvas";
import { computeLayout, computeLayoutAsync } from "../lib/layout";
import { makeDemoGraph } from "../lib/demo";
import { getGraphData } from "../api/devgraphApi";

const TYPES = [
  { key: "File", label: "file", shape: "hollow" },
  { key: "Class", label: "class", shape: "diamond" },
  { key: "Function", label: "fn", shape: "small" },
];
const TYPE_VAR = { File: "var(--amber)", Class: "var(--aqua)", Function: "var(--pink)" };
const ALL_ON = { File: true, Class: true, Function: true };
const DEFAULT_REPO_VIEW = { File: true, Class: true, Function: false };

let demoLayout = null;
const getDemoLayout = () => (demoLayout ??= computeLayout(makeDemoGraph()));

export default function GraphView({ repoName, fx, onToggleFx, onNodeClick, onHover, onStats, mentions, overlay }) {
  const canvasRef = useRef(null);
  const [layout, setLayout] = useState(null);
  const [phase, setPhase] = useState("idle"); // idle | loading | layout | ready | empty | error
  const [progress, setProgress] = useState(0);
  const [visible, setVisible] = useState(ALL_ON);
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState(null);
  const [hover, setHover] = useState(null);

  // Load the repo graph, then compute the layout on the next tick so the
  // "computing layout" message gets a chance to paint first.
  useEffect(() => {
    setSelected(null);
    setHover(null);
    setQuery("");
    if (!repoName) {
      setLayout(null);
      setPhase("idle");
      setVisible(ALL_ON);
      return undefined;
    }
    const control = { cancelled: false };
    setLayout(null);
    setVisible(DEFAULT_REPO_VIEW);
    setProgress(0);
    setPhase("loading");
    getGraphData(repoName)
      .then((data) => {
        if (control.cancelled) return null;
        if (!data.nodes?.length) {
          setPhase("empty");
          return null;
        }
        setPhase("layout");
        // runs in short slices, so even a 4,000 node graph never freezes the page
        return computeLayoutAsync(data, { control, onProgress: setProgress });
      })
      .then((result) => {
        if (!result || control.cancelled) return;
        setLayout(result);
        setPhase("ready");
      })
      .catch(() => {
        if (!control.cancelled) setPhase("error");
      });
    return () => {
      control.cancelled = true;
    };
  }, [repoName]);

  const active = repoName ? layout : getDemoLayout();

  const counts = useMemo(() => {
    const c = { File: 0, Class: 0, Function: 0 };
    if (active) for (const n of active.nodes) c[n.type] += 1;
    return c;
  }, [active]);

  useEffect(() => {
    if (repoName && layout) onStats?.({ ...counts, links: layout.links.length });
    else onStats?.(null);
  }, [repoName, layout, counts, onStats]);

  const handleHover = useCallback(
    (info) => {
      setHover(info);
      onHover?.(info);
    },
    [onHover]
  );
  const handleClick = useCallback(
    (info) => {
      setSelected(info);
      if (repoName) onNodeClick?.(info);
    },
    [repoName, onNodeClick]
  );
  const handleBackground = useCallback(() => setSelected(null), []);

  const toggle = (key) => setVisible((v) => ({ ...v, [key]: !v[key] }));
  const info = hover || selected;

  const meta = (i) => {
    const parts = [];
    if (i.neighbors.File) parts.push(`${i.neighbors.File} ${i.neighbors.File === 1 ? "file" : "files"}`);
    if (i.neighbors.Class) parts.push(`${i.neighbors.Class} ${i.neighbors.Class === 1 ? "class" : "classes"}`);
    if (i.neighbors.Function) parts.push(`${i.neighbors.Function} ${i.neighbors.Function === 1 ? "function" : "functions"}`);
    return parts.length ? `Connected to ${parts.join(", ")}` : "No connections";
  };

  const message = {
    loading: "Reading the graph from Neo4j",
    layout: `Arranging the nodes ${Math.round(progress * 100)}%`,
    empty: "The graph is empty. Run the analysis again.",
    error: "Could not load graph data. Is the backend running?",
  }[phase];

  return (
    <div className="gv">
      <div className="gtools">
        <div className="gtools-group" role="group" aria-label="Show node types">
          {TYPES.map((t) => (
            <button
              key={t.key}
              type="button"
              className={`tog ${visible[t.key] ? "on" : ""}`}
              aria-pressed={visible[t.key]}
              onClick={() => toggle(t.key)}
              style={{ "--c": TYPE_VAR[t.key] }}
            >
              <span className={`shape ${t.shape}`} aria-hidden="true" />
              {t.label}
              <span className="tog-count">{counts[t.key]}</span>
            </button>
          ))}
        </div>
        <button
          type="button"
          className={`tog ${fx === "magnet" ? "on" : ""}`}
          aria-pressed={fx === "magnet"}
          onClick={onToggleFx}
          title="Nodes lean toward your cursor. Turn off for a still graph."
        >
          cursor lens
        </button>
        <label className="search">
          <span aria-hidden="true">/</span>
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") canvasRef.current?.focusMatches();
              if (e.key === "Escape") setQuery("");
            }}
            placeholder="find a node"
            aria-label="Find a node by name"
            spellCheck={false}
          />
        </label>
      </div>

      <div className="stage">
        {active && (
          <GraphCanvas
            ref={canvasRef}
            layout={active}
            visible={visible}
            query={query}
            mentionLabels={mentions}
            selectedId={selected?.id}
            fx={fx}
            onHover={handleHover}
            onNodeClick={handleClick}
            onBackgroundClick={handleBackground}
          />
        )}

        {message && (
          <div className={`stage-msg ${phase === "error" ? "bad" : ""}`} role="status">
            {message}
            {phase === "layout" && (
              <span className="bar" aria-hidden="true">
                <i style={{ width: `${Math.round(progress * 100)}%` }} />
              </span>
            )}
            {phase === "loading" && <span className="caret" aria-hidden="true" />}
          </div>
        )}

        {overlay}

        {info && (
          <div className="inspector" style={{ "--c": TYPE_VAR[info.type] }}>
            <div className="insp-head">
              <span className="insp-type">{info.type === "Function" ? "fn" : info.kind || info.type.toLowerCase()}</span>
              <span className="insp-name">{info.label}</span>
              {info.language && <span className="insp-lang">{info.language}</span>}
            </div>
            <div className="insp-path">{info.path}</div>
            <div className="insp-meta">{meta(info)}</div>
            {repoName && <div className="insp-hint">{hover ? "Click to ask about this" : "Selected"}</div>}
          </div>
        )}

        {active && (
          <div className="zoom" role="group" aria-label="Zoom">
            <button type="button" onClick={() => canvasRef.current?.zoomBy(1.4)} aria-label="Zoom in">+</button>
            <button type="button" onClick={() => canvasRef.current?.zoomBy(1 / 1.4)} aria-label="Zoom out">−</button>
            <button type="button" className="fit" onClick={() => canvasRef.current?.fit()} aria-label="Fit graph to view">fit</button>
          </div>
        )}

        <p className="stage-hint">Hover to inspect. Click to ask. Scroll to zoom. Drag to pan. Double-click to fit.</p>
      </div>
    </div>
  );
}
