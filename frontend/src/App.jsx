import { useState } from "react";

import { explainRepo } from "./api";
import RepoForm from "./components/RepoForm";
import RepoGuide from "./components/RepoGuide";

export default function App() {
  const [url, setUrl] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [guide, setGuide] = useState(null);
  const [guideUrl, setGuideUrl] = useState("");

  async function handleExplain() {
    setLoading(true);
    setError("");
    setGuide(null);

    try {
      const result = await explainRepo(url.trim());
      setGuide(result);
      setGuideUrl(url.trim().replace(/\/$/, ""));
    } catch (problem) {
      setError(problem.message);
    } finally {
      setLoading(false);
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

      {loading && <p className="status">Reading the repo. This takes a few seconds.</p>}
      {error && <p className="error">{error}</p>}
      {guide && <RepoGuide guide={guide} repoUrl={guideUrl} />}
    </main>
  );
}
