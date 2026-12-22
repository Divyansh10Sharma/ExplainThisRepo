const ENDPOINT = "http://localhost:8000/api/explain";
const STREAM_ENDPOINT = "http://localhost:8000/api/explain/stream";

function post(url, repoUrl) {
  return fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ repo_url: repoUrl }),
  });
}

function errorFrom(data, status) {
  // FastAPI sends a string for our errors, and a list for a 422.
  const detail = Array.isArray(data.detail)
    ? "That URL must look like https://github.com/owner/repo"
    : data.detail;
  return new Error(detail || `Request failed with status ${status}`);
}

export async function explainRepo(repoUrl) {
  const response = await post(ENDPOINT, repoUrl);
  const data = await response.json();

  if (!response.ok) {
    throw errorFrom(data, response.status);
  }

  return data;
}

/**
 * The same thing, but the server sends each step as it happens.
 * onStatus is called with a line of text every time the agent moves on.
 */
export async function explainRepoStreaming(repoUrl, onStatus) {
  const response = await post(STREAM_ENDPOINT, repoUrl);

  if (!response.ok) {
    throw errorFrom(await response.json(), response.status);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let guide = null;

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });

    // Server-sent events are separated by a blank line.
    const chunks = buffer.split("\n\n");
    buffer = chunks.pop();

    for (const chunk of chunks) {
      const line = chunk.trim();
      if (!line.startsWith("data:")) continue;

      const message = JSON.parse(line.slice(5));
      if (message.error) throw new Error(message.error);
      if (message.status) onStatus(message.status);
      if (message.guide) guide = message.guide;
    }
  }

  if (!guide) throw new Error("The server finished without sending a guide.");
  return guide;
}
