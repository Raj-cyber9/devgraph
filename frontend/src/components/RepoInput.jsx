import { useState } from "react";
import { cloneRepo, buildGraph } from "../api/devgraphApi";

function RepoInput({ onRepoReady }) {
  const [url, setUrl] = useState("");
  const [status, setStatus] = useState("idle");
  const [errorMsg, setErrorMsg] = useState("");

  const extractRepoName = (githubUrl) => {
    return githubUrl.replace(/\/$/, "").split("/").pop();
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!url.trim()) return;

    setErrorMsg("");

    try {
      setStatus("cloning");
      await cloneRepo(url);

      setStatus("building");
      await buildGraph(url);

      const repoName = extractRepoName(url);
      setStatus("done");
      onRepoReady(repoName);

    } catch (err) {
      setStatus("error");
      setErrorMsg(err.response?.data?.error || "Something went wrong. Check the backend terminal.");
    }
  };

  return (
    <div className="repo-input">
      <form onSubmit={handleSubmit}>
        <input
          type="text"
          placeholder="https://github.com/pallets/flask"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          disabled={status === "cloning" || status === "building"}
        />
        <button type="submit" disabled={status === "cloning" || status === "building"}>
          {status === "cloning" && "Cloning repo..."}
          {status === "building" && "Building graph..."}
          {(status === "idle" || status === "done" || status === "error") && "Analyze Repository"}
        </button>
      </form>

      {errorMsg && <p className="error-text">{errorMsg}</p>}
    </div>
  );
}

export default RepoInput;