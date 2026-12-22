import { useState } from "react";

import { explainRepoStreaming } from "./api";
import RepoForm from "./components/RepoForm";
import RepoGuide from "./components/RepoGuide";

export default function App() {
  const [url, setUrl] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [guide, setGuide] = useState(null);
  const [guideUrl, setGuideUrl] = useState("");
  const [status, setStatus] = useState("");

  async function handleExplain() {
    setLoading(true);
    setError("");
    setGuide(null);
    setStatus("Starting...");

    try {
      const result = await explainRepoStreaming(url.trim(), setStatus);
      setGuide(result);
      setGuideUrl(url.trim().replace(/\/$/, ""));
    } catch (problem) {
      setError(problem.message);
    } finally {
      setLoading(false);
      setStatus("");
    }
  }

  return (
    <main>
      <h1>Explain This Repo</h1>
      <p className="lead">
        Paste a public GitHub repo URL. An agent reads a few important files and writes a
        short guide.
      </p>

      <RepoForm url={url} onUrlChange={setUrl} onSubmit={handleExplain} loading={loading} />

      {loading && (
        <p className="status">
          <span className="spinner" aria-hidden="true" />
          {status}
        </p>
      )}
      {error && <p className="error">{error}</p>}
      {guide && <RepoGuide guide={guide} repoUrl={guideUrl} />}
    </main>
  );
}
