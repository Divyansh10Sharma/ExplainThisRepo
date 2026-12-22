export default function RepoForm({ url, onUrlChange, onSubmit, loading }) {
  function handleSubmit(event) {
    event.preventDefault();
    onSubmit();
  }

  return (
    <form className="repo-form" onSubmit={handleSubmit}>
      <input
        type="text"
        value={url}
        placeholder="https://github.com/pallets/flask"
        onChange={(event) => onUrlChange(event.target.value)}
        disabled={loading}
      />
      <button type="submit" disabled={loading || url.trim() === ""}>
        {loading ? "Reading..." : "Explain"}
      </button>
    </form>
  );
}
