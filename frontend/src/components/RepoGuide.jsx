function FileLink({ repoUrl, path }) {
  return (
    <a href={`${repoUrl}/blob/HEAD/${path}`} target="_blank" rel="noreferrer">
      {path}
    </a>
  );
}

export default function RepoGuide({ guide, repoUrl }) {
  return (
    <article className="guide">
      <section>
        <h2>Summary</h2>
        <p>{guide.summary}</p>
      </section>

      <section>
        <h2>Tech stack</h2>
        <ul className="tags">
          {guide.tech_stack.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      </section>

      <section>
        <h2>How to run</h2>
        <ol>
          {guide.how_to_run.map((step, index) => (
            <li key={index}>
              <code>{step}</code>
            </li>
          ))}
        </ol>
      </section>

      <section>
        <h2>Key files</h2>
        <ul>
          {guide.key_files.map((file) => (
            <li key={file.path}>
              <FileLink repoUrl={repoUrl} path={file.path} /> — {file.purpose}
            </li>
          ))}
        </ul>
      </section>

      <section>
        <h2>Start here</h2>
        <ol>
          {guide.start_here.map((path) => (
            <li key={path}>
              <FileLink repoUrl={repoUrl} path={path} />
            </li>
          ))}
        </ol>
      </section>

      <section>
        <h2>Files the agent read</h2>
        <ul>
          {guide.files_read.map((path) => (
            <li key={path}>
              <FileLink repoUrl={repoUrl} path={path} />
            </li>
          ))}
        </ul>
      </section>
    </article>
  );
}
