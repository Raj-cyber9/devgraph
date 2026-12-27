import axios from "axios";

const api = axios.create({
  baseURL: "http://localhost:8000",
  headers: { "Content-Type": "application/json" },
});

export async function cloneRepo(githubUrl) {
  const r = await api.post("/repo/clone", { github_url: githubUrl });
  return r.data;
}
export async function buildGraph(githubUrl) {
  const r = await api.post("/repo/build-graph", { github_url: githubUrl });
  return r.data;
}
// The assistant may look at several files before answering, so give it room.
export async function chat(repoName, messages) {
  const r = await api.post(`/repo/${repoName}/chat`, { messages }, { timeout: 120_000 });
  return r.data;
}
export async function getGraphData(repoName) {
  const r = await api.get(`/repo/${repoName}/graph-data`);
  return r.data;
}
export default api;
