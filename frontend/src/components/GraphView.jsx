import { useState, useEffect, useRef } from "react";
import cytoscape from "cytoscape";
import coseBilkent from "cytoscape-cose-bilkent";
import { getGraphData } from "../api/devgraphApi";

cytoscape.use(coseBilkent);

const COLORS = { File: "#6366f1", Class: "#22c55e", Function: "#f59e0b" };

export default function GraphView({ repoName, onNodeClick }) {
  const containerRef = useRef(null);
  const cyRef = useRef(null);
  const [rawData, setRawData] = useState({ nodes: [], links: [] });
  const [isLoading, setIsLoading] = useState(true);
  const [visible, setVisible] = useState({ File: true, Class: true, Function: false });
  const [nodeCount, setNodeCount] = useState(0);

  // Fetch graph data when repo changes
  useEffect(() => {
    let cancelled = false;
    setIsLoading(true);
    getGraphData(repoName)
      .then((d) => { if (!cancelled) { setRawData(d); setIsLoading(false); } })
      .catch(() => { if (!cancelled) setIsLoading(false); });
    return () => { cancelled = true; };
  }, [repoName]);

  // Rebuild cytoscape whenever data or filters change
  useEffect(() => {
    if (isLoading || !containerRef.current) return;

    const visibleNodes = rawData.nodes.filter((n) => visible[n.type]);
    const visibleIds = new Set(visibleNodes.map((n) => n.id));
    const visibleLinks = rawData.links.filter((l) => {
      const s = typeof l.source === "object" ? l.source.id : l.source;
      const t = typeof l.target === "object" ? l.target.id : l.target;
      return visibleIds.has(s) && visibleIds.has(t);
    });

    setNodeCount(visibleNodes.length);

    if (cyRef.current) { cyRef.current.destroy(); cyRef.current = null; }

    cyRef.current = cytoscape({
      container: containerRef.current,
      elements: [
        ...visibleNodes.map((n) => ({
          data: { id: n.id, label: n.label, type: n.type }
        })),
        ...visibleLinks.map((l, i) => ({
          data: {
            id: `e${i}`,
            source: typeof l.source === "object" ? l.source.id : l.source,
            target: typeof l.target === "object" ? l.target.id : l.target,
          },
        })),
      ],
      layout: {
        name: "cose-bilkent",
        padding: 50,
        nodeDimensionsIncludeLabels: true,
        idealEdgeLength: 80,
        edgeElasticity: 0.45,
        nestingFactor: 0.1,
        gravity: 0.25,
        numIter: 2500,
        tile: true,
        animate: false,
        randomize: false,
        tilingPaddingVertical: 10,
        tilingPaddingHorizontal: 10,
      },
      style: [
        {
          selector: "node",
          style: {
            label: "data(label)",
            "text-valign": "bottom",
            "text-halign": "center",
            "font-size": "9px",
            "font-family": "Courier New, monospace",
            color: "#888",
            "text-outline-color": "#0a0a0a",
            "text-outline-width": "2px",
            width: 14,
            height: 14,
          },
        },
        {
          selector: "node[type='File']",
          style: { "background-color": "#6366f1", width: 20, height: 20 }
        },
        {
          selector: "node[type='Class']",
          style: { "background-color": "#22c55e", width: 14, height: 14 }
        },
        {
          selector: "node[type='Function']",
          style: { "background-color": "#f59e0b", width: 9, height: 9 }
        },
        {
          selector: "edge",
          style: {
            width: 1,
            "line-color": "#1e1e1e",
            "target-arrow-color": "#2a2a2a",
            "target-arrow-shape": "triangle",
            "curve-style": "bezier",
          },
        },
        {
          // Normal selected state
          selector: "node:selected",
          style: {
            "border-width": 2,
            "border-color": "#00ff41",
          },
        },
        {
          // Highlighted state when clicked for chat
          selector: "node.highlighted",
          style: {
            "border-width": 3,
            "border-color": "#00ff41",
            "background-color": "#00ff41",
          },
        },
      ],
      userZoomingEnabled: true,
      userPanningEnabled: true,
      boxSelectionEnabled: false,
    });

    // Click handler — fires onNodeClick and highlights the node
    cyRef.current.on("tap", "node", (e) => {
      const node = e.target;

      // Remove highlight from all other nodes first
      cyRef.current.nodes().removeClass("highlighted");
      // Highlight the clicked node
      node.addClass("highlighted");

      if (onNodeClick) {
        onNodeClick({
          label: node.data("label"),
          type: node.data("type"),
          id: node.data("id"),
        });
      }
    });

    // Click on empty canvas — remove all highlights
    cyRef.current.on("tap", (e) => {
      if (e.target === cyRef.current) {
        cyRef.current.nodes().removeClass("highlighted");
      }
    });

    return () => {
      if (cyRef.current) { cyRef.current.destroy(); cyRef.current = null; }
    };
  }, [rawData, visible, isLoading]);

  const toggle = (t) => setVisible((p) => ({ ...p, [t]: !p[t] }));

  if (isLoading) return <div className="graph-status">// loading graph...</div>;

  return (
    <>
      <div className="graph-controls">
        {Object.keys(COLORS).map((t) => (
          <button
            key={t}
            className={`graph-toggle ${visible[t] ? "active" : ""}`}
            onClick={() => toggle(t)}
          >
            <i style={{ background: COLORS[t] }} />
            {t}
          </button>
        ))}
        <span className="graph-count">{nodeCount} nodes</span>
      </div>

      <div className="graph-container" ref={containerRef} />

      <div className="graph-empty-hint">
        click node to ask · scroll to zoom · drag to pan
      </div>
    </>
  );
}