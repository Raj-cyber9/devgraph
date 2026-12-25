import "./setup.js";
import { state, stepFrames } from "./setup.js";
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, fireEvent, act, waitFor, cleanup } from "@testing-library/react";

vi.mock("../src/api/devgraphApi", () => {
  const nodes = [
    { id: "r|src/app.py", label: "app.py", type: "File", path: "src/app.py", language: "python" },
    { id: "r|src/app.py|class|Flask|3", label: "Flask", type: "Class", kind: "class", path: "src/app.py", language: "python" },
    { id: "r|src/app.py|fn|Flask.run|5", label: "run", type: "Function", path: "src/app.py", language: "python" },
    { id: "r|src/cli.py", label: "cli.py", type: "File", path: "src/cli.py", language: "python" },
  ];
  const links = [
    { source: "r|src/app.py", target: "r|src/app.py|class|Flask|3", kind: "contains" },
    { source: "r|src/app.py|class|Flask|3", target: "r|src/app.py|fn|Flask.run|5", kind: "contains" },
    { source: "r|src/cli.py", target: "r|src/app.py", kind: "imports" },
  ];
  return {
    cloneRepo: vi.fn(async () => ({ status: "cloned", repo: "pallets__flask" })),
    buildGraph: vi.fn(async () => ({ repo: "pallets__flask", display: "pallets/flask", languages: { python: 80, typescript: 3 }, graph_summary: {} })),
    getGraphData: vi.fn(async () => ({ nodes, links })),
    askQuestion: vi.fn(async (_r, q) => ({ intent_detected: "explain_file", answer: `Answer to **${q}** see \`Flask\` and \`app.py\`` })),
  };
});

import App from "../src/App.jsx";
import { askQuestion } from "../src/api/devgraphApi";

const frames = (n) => act(async () => { stepFrames(n); await Promise.resolve(); });
const canvas = () => document.querySelector("canvas");

describe("DevGraph UI", () => {
  beforeEach(() => vi.clearAllMocks());
  afterEach(() => cleanup());

  it("shows an interactive demo graph before any repo is loaded", async () => {
    render(<App />);
    await frames(8);
    expect(canvas()).toBeTruthy();
    expect(state.calls.fillRect).toBeGreaterThan(50); // ~118 demo nodes drawn
    expect(screen.getByText(/This is demo data/)).toBeTruthy();
    expect(screen.getByPlaceholderText("Load a repository first").disabled).toBe(true);
  });

  it("responds to the cursor: hover inspector appears, ring is drawn, leaving clears it", async () => {
    render(<App />);
    await frames(6);
    // sweep the pointer over the canvas until it lands on some node
    let hovered = false;
    for (let x = 100; x < 800 && !hovered; x += 9) {
      for (let y = 100; y < 500 && !hovered; y += 9) {
        fireEvent.pointerMove(canvas(), { clientX: x, clientY: y });
        await frames(1);
        hovered = !!document.querySelector(".inspector");
      }
    }
    expect(hovered).toBe(true);
    expect(document.querySelector(".insp-name").textContent.length).toBeGreaterThan(0);
    expect(document.querySelector(".status .hl")).toBeTruthy(); // status bar mirrors it
    expect(state.calls.arcs).toBeGreaterThan(0); // lens ring
    fireEvent.pointerLeave(canvas());
    await frames(3);
    expect(document.querySelector(".inspector")).toBeNull();
  });

  it("filters, search and fx toggle don't crash", async () => {
    render(<App />);
    await frames(4);
    fireEvent.click(screen.getByRole("button", { name: /fn/ }));
    fireEvent.click(screen.getByRole("button", { name: /cursor lens/ }));
    expect(document.querySelector(".status").textContent).toContain("lens off");
    const find = screen.getByLabelText("Find a node by name");
    fireEvent.change(find, { target: { value: "app" } });
    fireEvent.keyDown(find, { key: "Enter" });
    fireEvent.click(screen.getByRole("button", { name: "Fit graph to view" }));
    fireEvent.wheel(canvas(), { clientX: 400, clientY: 300, deltaY: -240 });
    fireEvent.doubleClick(canvas());
    await frames(5);
    expect(state.calls.text.length).toBeGreaterThan(0);
  });

  it("full flow: analyze -> graph loads -> click node asks the chat -> answer lights up the graph", async () => {
    render(<App />);
    fireEvent.change(screen.getByLabelText("devgraph analyze"), { target: { value: "https://github.com/pallets/flask.git" } });
    fireEvent.click(screen.getByRole("button", { name: "Run" }));
    await waitFor(() => expect(document.querySelector(".status .mode").textContent).toBe("ready"));
    await waitFor(() => expect(document.querySelector(".status").textContent).toContain("2 files")); // layout done, stats shown
    await frames(12);

    expect(document.querySelector(".win-note").textContent).toBe("pallets/flask");
    expect(document.querySelector(".langs").textContent).toContain("python 80");
    expect(document.querySelectorAll(".tog")[2].getAttribute("aria-pressed")).toBe("false"); // fn off by default for a repo

    // find a node by sweeping, then click it
    let clicked = false;
    for (let x = 60; x < 840 && !clicked; x += 9) {
      for (let y = 60; y < 540 && !clicked; y += 9) {
        fireEvent.pointerMove(canvas(), { clientX: x, clientY: y });
        await frames(1);
        if (document.querySelector(".inspector")) {
          fireEvent.pointerDown(canvas(), { clientX: x, clientY: y, button: 0, pointerId: 1 });
          fireEvent.pointerUp(canvas(), { clientX: x, clientY: y, button: 0, pointerId: 1 });
          clicked = true;
        }
      }
    }
    expect(clicked).toBe(true);
    await waitFor(() => expect(askQuestion).toHaveBeenCalledTimes(1));
    expect(askQuestion.mock.calls[0][0]).toBe("pallets__flask"); // the id, not the display name
    expect(askQuestion.mock.calls[0][1]).toMatch(/^What (does|is the) /);
    await waitFor(() => expect(document.querySelector(".msg.assistant")).toBeTruthy());
    expect(document.querySelector(".tag").textContent).toBe("explain file");
    await frames(6); // mentions (`Flask`, `app.py`) now drive pulsing reticles without throwing
    expect(state.calls.strokes).toBeGreaterThan(0);
  });

  it("backend git failure is reported, not swallowed", async () => {
    const api = await import("../src/api/devgraphApi");
    api.cloneRepo.mockRejectedValueOnce({ response: { data: { detail: "repository not found" } } });
    render(<App />);
    fireEvent.change(screen.getByLabelText("devgraph analyze"), { target: { value: "https://github.com/nope/nope" } });
    fireEvent.click(screen.getByRole("button", { name: "Run" }));
    await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("repository not found"));
  });
});

describe("layout", () => {
  it("async layout matches sync layout shape and can be cancelled", async () => {
    const { computeLayout, computeLayoutAsync } = await import("../src/lib/layout.js");
    const { makeDemoGraph } = await import("../src/lib/demo.js");
    const data = makeDemoGraph();
    const a = computeLayout(data);
    const progress = [];
    const b = await computeLayoutAsync(data, { onProgress: (p) => progress.push(p) });
    expect(b.nodes.length).toBe(a.nodes.length);
    expect(b.links.some((l) => l.kind === "imports")).toBe(true);
    expect(progress.at(-1)).toBe(1);
    const control = { cancelled: true };
    expect(await computeLayoutAsync(data, { control })).toBeNull();
  });
});
