import { useEffect, useState } from "react";
import { API_BASE_URL } from "./config";

const emptyForm = {
  query: "",
  service_hint: "",
  logs: "",
};

const emptyKnowledgeForm = {
  title: "",
  source_type: "uploaded_note",
  service: "payment-service",
  severity: "medium",
  tags: "",
  content: "",
};

function App() {
  const [health, setHealth] = useState(null);
  const [sampleIncidents, setSampleIncidents] = useState([]);
  const [history, setHistory] = useState([]);
  const [knowledgeDocs, setKnowledgeDocs] = useState([]);
  const [evaluation, setEvaluation] = useState(null);
  const [form, setForm] = useState(emptyForm);
  const [knowledgeForm, setKnowledgeForm] = useState(emptyKnowledgeForm);
  const [analysis, setAnalysis] = useState(null);
  const [loading, setLoading] = useState(false);
  const [knowledgeLoading, setKnowledgeLoading] = useState(false);
  const [evaluationLoading, setEvaluationLoading] = useState(false);
  const [knowledgeMessage, setKnowledgeMessage] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    loadDashboard();
  }, []);

  async function loadDashboard() {
    setError("");
    try {
      const [healthResponse, sampleResponse, historyResponse, docsResponse] = await Promise.all([
        fetch(`${API_BASE_URL}/api/health`),
        fetch(`${API_BASE_URL}/api/sample-incidents`),
        fetch(`${API_BASE_URL}/api/incidents/history?limit=6`),
        fetch(`${API_BASE_URL}/api/knowledge/documents?limit=8`),
      ]);

      if (!healthResponse.ok || !sampleResponse.ok || !historyResponse.ok || !docsResponse.ok) {
        throw new Error("Unable to load the dashboard data from the backend.");
      }

      const [healthData, sampleData, historyData, docsData] = await Promise.all([
        healthResponse.json(),
        sampleResponse.json(),
        historyResponse.json(),
        docsResponse.json(),
      ]);

      setHealth(healthData);
      setSampleIncidents(sampleData);
      setHistory(historyData);
      setKnowledgeDocs(docsData);
      if (sampleData.length > 0 && !form.query) {
        applySample(sampleData[0]);
      }
    } catch (loadError) {
      setError(loadError.message);
    }
  }

  function applySample(sample) {
    setForm({
      query: sample.query,
      service_hint: sample.service_hint || "",
      logs: sample.logs.join("\n"),
    });
    setAnalysis(null);
    setError("");
  }

  function updateField(event) {
    const { name, value } = event.target;
    setForm((current) => ({ ...current, [name]: value }));
  }

  function updateKnowledgeField(event) {
    const { name, value } = event.target;
    setKnowledgeForm((current) => ({ ...current, [name]: value }));
  }

  function handleKnowledgeFile(event) {
    const file = event.target.files?.[0];
    if (!file) {
      return;
    }

    const reader = new FileReader();
    reader.onload = () => {
      const content = typeof reader.result === "string" ? reader.result : "";
      setKnowledgeForm((current) => ({
        ...current,
        title: current.title || file.name,
        content,
      }));
    };
    reader.readAsText(file);
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setLoading(true);
    setError("");

    try {
      const payload = {
        query: form.query,
        service_hint: form.service_hint || null,
        logs: form.logs
          .split("\n")
          .map((line) => line.trim())
          .filter(Boolean),
      };

      const response = await fetch(`${API_BASE_URL}/api/analyze`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
      });

      if (!response.ok) {
        throw new Error("Analysis failed. Check the backend and request payload.");
      }

      const result = await response.json();
      setAnalysis(result);
      const [historyResponse, healthResponse] = await Promise.all([
        fetch(`${API_BASE_URL}/api/incidents/history?limit=6`),
        fetch(`${API_BASE_URL}/api/health`),
      ]);
      if (historyResponse.ok) {
        setHistory(await historyResponse.json());
      }
      if (healthResponse.ok) {
        setHealth(await healthResponse.json());
      }
    } catch (submitError) {
      setError(submitError.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleKnowledgeSubmit(event) {
    event.preventDefault();
    setKnowledgeLoading(true);
    setKnowledgeMessage("");
    setError("");

    try {
      const payload = {
        ...knowledgeForm,
        tags: knowledgeForm.tags
          .split(",")
          .map((tag) => tag.trim())
          .filter(Boolean),
      };

      const response = await fetch(`${API_BASE_URL}/api/knowledge/documents`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
      });

      if (!response.ok) {
        throw new Error("Knowledge ingestion failed.");
      }

      const created = await response.json();
      const label = knowledgeForm.title || created.titles?.[0] || "document";
      setKnowledgeMessage(
        created.chunked
          ? `Stored ${created.stored_count} chunks from ${label} in the knowledge base.`
          : `Stored ${label} in the knowledge base.`,
      );
      setKnowledgeForm(emptyKnowledgeForm);
      const [docsResponse, healthResponse] = await Promise.all([
        fetch(`${API_BASE_URL}/api/knowledge/documents?limit=8`),
        fetch(`${API_BASE_URL}/api/health`),
      ]);
      if (docsResponse.ok) {
        setKnowledgeDocs(await docsResponse.json());
      }
      if (healthResponse.ok) {
        setHealth(await healthResponse.json());
      }
    } catch (submitError) {
      setError(submitError.message);
    } finally {
      setKnowledgeLoading(false);
    }
  }

  async function runEvaluation() {
    setEvaluationLoading(true);
    setError("");
    try {
      const response = await fetch(`${API_BASE_URL}/api/evaluate/samples`);
      if (!response.ok) {
        throw new Error("Sample evaluation failed.");
      }
      const payload = await response.json();
      setEvaluation(payload);
    } catch (evaluationError) {
      setError(evaluationError.message);
    } finally {
      setEvaluationLoading(false);
    }
  }

  function confidenceClass(value) {
    return `confidence ${value}`;
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <p className="eyebrow">GenAI + RAG + FastAPI</p>
        <h1>AI Incident Copilot</h1>
        <p className="sidebar-copy">
          Analyze enterprise incident logs, retrieve supporting runbooks, and generate a grounded
          root-cause hypothesis with remediation steps.
        </p>

        {health ? (
          <div className="sidebar-section">
            <h2>System health</h2>
            <div className="status-grid">
              <div className="mini-stat">
                <span>Docs</span>
                <strong>{health.knowledge_document_count}</strong>
              </div>
              <div className="mini-stat">
                <span>Persisted</span>
                <strong>{health.persisted_document_count}</strong>
              </div>
              <div className="mini-stat">
                <span>Analyses</span>
                <strong>{health.analysis_count}</strong>
              </div>
              <div className="mini-stat">
                <span>Database</span>
                <strong>{health.database_backend}</strong>
              </div>
            </div>
            <p className="status-note">
              AI mode: <strong>{health.llm_mode}</strong> via <strong>{health.configured_llm_provider}</strong>
            </p>
            <p className="status-note">{health.llm_status}</p>
          </div>
        ) : null}

        <div className="sidebar-section">
          <h2>Sample incidents</h2>
          <div className="sample-list">
            {sampleIncidents.map((sample) => (
              <button key={sample.incident_id} className="sample-card" onClick={() => applySample(sample)}>
                <span>{sample.incident_id}</span>
                <strong>{sample.title}</strong>
              </button>
            ))}
          </div>
        </div>

        <div className="sidebar-section">
          <h2>Signals shown</h2>
          <ul>
            <li>Python + FastAPI backend</li>
            <li>RAG retrieval with citations</li>
            <li>Local Llama via Ollama or API-backed LLMs</li>
            <li>PostgreSQL-ready persistence</li>
          </ul>
        </div>
      </aside>

      <main className="content">
        <section className="panel input-panel">
          <div className="panel-heading">
            <div>
              <p className="eyebrow">Incident intake</p>
              <h2>Analyze an incident</h2>
            </div>
          </div>

          <form onSubmit={handleSubmit} className="incident-form">
            <label>
              Incident summary
              <textarea
                name="query"
                value={form.query}
                onChange={updateField}
                rows={4}
                placeholder="Describe the production incident..."
              />
            </label>

            <label>
              Service hint
              <input
                name="service_hint"
                value={form.service_hint}
                onChange={updateField}
                placeholder="payment-service"
              />
            </label>

            <label>
              Logs
              <textarea
                name="logs"
                value={form.logs}
                onChange={updateField}
                rows={10}
                placeholder="Paste relevant log lines here..."
              />
            </label>

            <div className="form-actions">
              <button type="submit" disabled={loading}>
                {loading ? "Analyzing..." : "Run analysis"}
              </button>
            </div>
          </form>
        </section>

        <section className="panel output-panel">
          <div className="panel-heading">
            <div>
              <p className="eyebrow">Investigation output</p>
              <h2>Grounded diagnosis</h2>
            </div>
            {analysis ? <span className={confidenceClass(analysis.confidence)}>{analysis.confidence}</span> : null}
          </div>

          {error ? <div className="error-banner">{error}</div> : null}

          {!analysis && !error ? (
            <div className="empty-state">
              Load a sample incident or paste your own logs, then run the analysis.
            </div>
          ) : null}

          {analysis ? (
            <div className="analysis-grid">
              <article className="result-card">
                <h3>Root-cause hypothesis</h3>
                <p>{analysis.root_cause}</p>
              </article>

              <article className="result-card">
                <h3>Impacted services</h3>
                <div className="chip-row">
                  {analysis.impacted_services.map((service) => (
                    <span key={service} className="chip">
                      {service}
                    </span>
                  ))}
                </div>
              </article>

              <article className="result-card wide">
                <h3>Reasoning summary</h3>
                <p>{analysis.reasoning_summary}</p>
              </article>

              <article className="result-card">
                <h3>Remediation steps</h3>
                <ol>
                  {analysis.remediation_steps.map((step) => (
                    <li key={step}>{step}</li>
                  ))}
                </ol>
              </article>

              <article className="result-card">
                <h3>Pipeline metadata</h3>
                <p>Retrieval mode: {analysis.retrieval_mode}</p>
                <p>LLM mode: {analysis.llm_mode}</p>
                <p>Analysis id: {analysis.analysis_id || "pending"}</p>
              </article>

              <article className="result-card wide">
                <h3>Retrieved evidence</h3>
                <div className="evidence-list">
                  {analysis.evidence.map((item) => (
                    <div key={item.doc_id} className="evidence-item">
                      <div className="evidence-meta">
                        <strong>{item.title}</strong>
                        <span>
                          {item.source_type} | {item.service} | score {item.score.toFixed(3)}
                        </span>
                      </div>
                      <p>{item.snippet}</p>
                    </div>
                  ))}
                </div>
              </article>
            </div>
          ) : null}
        </section>

        <section className="dashboard-grid">
          <article className="panel">
            <div className="panel-heading">
              <div>
                <p className="eyebrow">Knowledge ingestion</p>
                <h2>Add a document</h2>
              </div>
            </div>

            <form onSubmit={handleKnowledgeSubmit} className="incident-form">
              <label>
                Title
                <input
                  name="title"
                  value={knowledgeForm.title}
                  onChange={updateKnowledgeField}
                  placeholder="Payment provider outage runbook"
                />
              </label>

              <label>
                Source type
                <select name="source_type" value={knowledgeForm.source_type} onChange={updateKnowledgeField}>
                  <option value="uploaded_note">uploaded_note</option>
                  <option value="runbook">runbook</option>
                  <option value="log">log</option>
                  <option value="incident_report">incident_report</option>
                  <option value="architecture_note">architecture_note</option>
                </select>
              </label>

              <label>
                Service
                <input
                  name="service"
                  value={knowledgeForm.service}
                  onChange={updateKnowledgeField}
                  placeholder="payment-service"
                />
              </label>

              <label>
                Severity
                <input
                  name="severity"
                  value={knowledgeForm.severity}
                  onChange={updateKnowledgeField}
                  placeholder="medium"
                />
              </label>

              <label>
                Tags
                <input
                  name="tags"
                  value={knowledgeForm.tags}
                  onChange={updateKnowledgeField}
                  placeholder="provider, payments, runbook"
                />
              </label>

              <label>
                Load from file
                <input type="file" accept=".txt,.log,.md" onChange={handleKnowledgeFile} />
              </label>

              <label>
                Content
                <textarea
                  name="content"
                  value={knowledgeForm.content}
                  onChange={updateKnowledgeField}
                  rows={8}
                  placeholder="Paste document or log content here..."
                />
              </label>

              <div className="form-actions">
                <button type="submit" disabled={knowledgeLoading}>
                  {knowledgeLoading ? "Saving..." : "Save document"}
                </button>
              </div>
            </form>

            {knowledgeMessage ? <div className="success-banner">{knowledgeMessage}</div> : null}

            <div className="compact-list">
              <h3>Latest stored documents</h3>
              {knowledgeDocs.map((document) => (
                <div key={document.doc_id} className="compact-item">
                  <strong>{document.title}</strong>
                  <span>
                    {document.source_type} | {document.service} | {document.persisted ? "persisted" : "seed"}
                  </span>
                </div>
              ))}
            </div>
          </article>

          <article className="panel">
            <div className="panel-heading">
              <div>
                <p className="eyebrow">Persistence</p>
                <h2>Recent analyses</h2>
              </div>
            </div>

            <div className="history-list">
              {history.length === 0 ? (
                <div className="empty-state">Run an analysis to populate incident history.</div>
              ) : (
                history.map((item) => (
                  <div key={item.analysis_id} className="history-item">
                    <div className="history-header">
                      <strong>{item.root_cause}</strong>
                      <span className={confidenceClass(item.confidence)}>{item.confidence}</span>
                    </div>
                    <p>{item.query}</p>
                    <span className="history-meta">
                      {item.service_hint || "no service hint"} | {item.retrieval_mode} | {item.llm_mode}
                    </span>
                  </div>
                ))
              )}
            </div>
          </article>

          <article className="panel wide-panel">
            <div className="panel-heading">
              <div>
                <p className="eyebrow">Evaluation</p>
                <h2>Sample benchmark</h2>
              </div>
              <button className="secondary-button" onClick={runEvaluation} disabled={evaluationLoading}>
                {evaluationLoading ? "Evaluating..." : "Run sample evaluation"}
              </button>
            </div>

            {evaluation ? (
              <div className="evaluation-wrap">
                <div className="status-grid">
                  <div className="mini-stat">
                    <span>Total cases</span>
                    <strong>{evaluation.total_cases}</strong>
                  </div>
                  <div className="mini-stat">
                    <span>Exact matches</span>
                    <strong>{evaluation.exact_matches}</strong>
                  </div>
                  <div className="mini-stat">
                    <span>Accuracy</span>
                    <strong>{Math.round(evaluation.accuracy * 100)}%</strong>
                  </div>
                  <div className="mini-stat">
                    <span>High confidence</span>
                    <strong>{evaluation.confidence_breakdown.high}</strong>
                  </div>
                </div>

                <div className="history-list">
                  {evaluation.results.map((item) => (
                    <div key={item.incident_id} className="history-item">
                      <div className="history-header">
                        <strong>{item.title}</strong>
                        <span className={item.match ? "match-chip match" : "match-chip miss"}>
                          {item.match ? "match" : "miss"}
                        </span>
                      </div>
                      <p>
                        Expected: {item.expected_root_cause}
                        <br />
                        Predicted: {item.predicted_root_cause}
                      </p>
                      <span className="history-meta">
                        {item.retrieval_mode} | {item.llm_mode} | {item.confidence}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            ) : (
              <div className="empty-state">
                Run the evaluation to score the app against the seeded incident scenarios.
              </div>
            )}
          </article>
        </section>
      </main>
    </div>
  );
}

export default App;
