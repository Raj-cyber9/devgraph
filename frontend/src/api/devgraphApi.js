import axios from "axios";

const API_BASE = "http://localhost:8000";

const api = axios.create({
  baseURL: API_BASE,
  headers: { "Content-Type": "application/json" },
});

export async function cloneRepo(githubUrl) {
  const response = await api.post("/repo/clone", { github_url: githubUrl });
  return response.data;
}

export async function buildGraph(githubUrl) {
  const response = await api.post("/repo/build-graph", { github_url: githubUrl });
  return response.data;
}

export async function askQuestion(repoName, question) {
  const response = await api.post(`/repo/${repoName}/ask`, { question });
  return response.data;
}

export async function getRepoStructure(repoName) {
  const response = await api.get(`/repo/${repoName}/structure`);
  return response.data;
}
export async function getGraphData(repoName) {
  const response = await api.get(`/repo/${repoName}/graph-data`);
  return response.data;
}

export default api;

