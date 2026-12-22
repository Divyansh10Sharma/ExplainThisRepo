const ENDPOINT = "http://localhost:8000/api/explain";

export async function explainRepo(repoUrl) {
  const response = await fetch(ENDPOINT, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ repo_url: repoUrl }),
  });

  const data = await response.json();

  if (!response.ok) {
    // FastAPI sends a string for our errors, and a list for a 422.
    const detail = Array.isArray(data.detail)
      ? "That URL must look like https://github.com/owner/repo"
      : data.detail;
    throw new Error(detail || `Request failed with status ${response.status}`);
  }

  return data;
}
