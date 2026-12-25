const EXAMPLES = [
  ["pallets/flask", "https://github.com/pallets/flask"],
  ["psf/requests", "https://github.com/psf/requests"],
  ["pallets/click", "https://github.com/pallets/click"],
];
const STEPS = [
  ["cloning", "Clone"],
  ["building", "Parse and build graph"],
  ["ready", "Ready"],
];
const RANK = { idle: -1, error: -1, cloning: 0, building: 1, ready: 2 };

export default function CommandBar({ url, setUrl, onSubmit, stage, error, languages }) {
  const busy = stage === "cloning" || stage === "building";
  const rank = RANK[stage];

  return (
    <section className="cmd px-box" aria-label="Load a repository">
      <form className="cmd-row" onSubmit={onSubmit}>
        <label className="cmd-prompt" htmlFor="repo-url">
          devgraph analyze
        </label>
        <input
          id="repo-url"
          className="cmd-input"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          placeholder="https://github.com/owner/repo"
          disabled={busy}
          spellCheck={false}
          autoComplete="off"
        />
        <button type="submit" className="btn" disabled={busy || !url.trim()}>
          Run
        </button>
      </form>

      <div className="cmd-meta">
        {stage === "idle" && (
          <>
            <span className="muted">Try one:</span>
            {EXAMPLES.map(([name, link]) => (
              <button key={name} type="button" className="chip" onClick={() => setUrl(link)}>
                {name}
              </button>
            ))}
          </>
        )}

        {(busy || stage === "ready") && (
          <ol className="steps" aria-label="Progress">
            {STEPS.map(([key, label], i) => {
              const state = rank > i || stage === "ready" ? "done" : rank === i ? "active" : "todo";
              return (
                <li key={key} className={`step ${state}`}>
                  <span className="step-box" aria-hidden="true" />
                  {label}
                </li>
              );
            })}
          </ol>
        )}

        {stage === "ready" && languages && (
          <div className="langs" aria-label="Languages found">
            {Object.entries(languages).map(([name, count]) => (
              <span key={name} className="lang">
                {name} {count}
              </span>
            ))}
          </div>
        )}

        {stage === "error" && (
          <p className="err" role="alert">
            {error}
          </p>
        )}
      </div>
    </section>
  );
}
