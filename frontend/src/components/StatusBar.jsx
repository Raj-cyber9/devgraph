const MODE = {
  idle: ["idle", "idle"],
  cloning: ["cloning", "busy"],
  building: ["building", "busy"],
  ready: ["ready", "ready"],
  error: ["error", "error"],
};

export default function StatusBar({ stage, repo, stats, hover, fx, crt, onToggleCrt }) {
  const [label, tone] = MODE[stage];
  const typeName = hover ? (hover.type === "Function" ? "fn" : hover.type.toLowerCase()) : "";

  return (
    <footer className="status" role="contentinfo">
      <span className={`seg mode ${tone}`}>{label}</span>
      <span className="seg repo">{repo ?? "no repo"}</span>
      {stats && (
        <span className="seg">
          {stats.File} files<span className="gap" />
          {stats.Class} classes<span className="gap" />
          {stats.Function} functions
        </span>
      )}
      <span className="seg grow">
        {hover ? (
          <>
            <b className="hl">{hover.label}</b>
            <span className="gap" />
            {typeName} in {hover.path}
          </>
        ) : (
          <span className="muted">Hover a node to inspect it</span>
        )}
      </span>
      <span className="seg">lens {fx === "magnet" ? "on" : "off"}</span>
      <button type="button" className="seg crt-btn" aria-pressed={crt} onClick={onToggleCrt} title="Toggle scanlines">
        scanlines {crt ? "on" : "off"}
      </button>
    </footer>
  );
}
