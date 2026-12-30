import React, { useEffect, useState } from "react";
import { useParams, Link } from "react-router-dom";
import { Download, RefreshCw, ArrowLeft, Lock } from "lucide-react";
import { omnimedApi } from "../services/api";
import { StatusBadge } from "../components/StatusBadge";
import { isAdminRole } from "../components/Layout";
import type { AuditLogData, FullResult, User } from "../types/api";

interface Props {
  user: User | null;
  onOpenAuth: () => void;
}

export const AuditPage: React.FC<Props> = ({ user, onOpenAuth }) => {
  const isAdmin = isAdminRole(user);
  const { queryId } = useParams<{ queryId: string }>();
  const [logs, setLogs] = useState<AuditLogData[]>([]);
  const [detail, setDetail] = useState<FullResult | null>(null);
  const [redFlagOnly, setRedFlagOnly] = useState(false);
  const [abstainedOnly, setAbstainedOnly] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadList = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await omnimedApi.listAuditLogs({
        red_flag_only: redFlagOnly,
        abstained_only: abstainedOnly,
        limit: 50,
      });
      setLogs(res.items);
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Unable to fetch audit logs.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!isAdmin) return;
    if (queryId) {
      omnimedApi
        .getResult(queryId)
        .then(setDetail)
        .catch((err) => setError(err?.response?.data?.detail || "Audit record not found."));
    } else {
      loadList();
    }
  }, [isAdmin, queryId, redFlagOnly, abstainedOnly]);

  if (!isAdmin) {
    return (
      <div className="card stack-sm" style={{ maxWidth: "560px", margin: "2rem auto", textAlign: "center", padding: "2.25rem" }}>
        <div className="row-gap" style={{ justifyContent: "center" }}>
          <Lock size={22} color="#0e5a6b" />
          <h2 style={{ margin: 0 }}>Admin Access Required</h2>
        </div>
        <p className="text-sm text-secondary" style={{ margin: 0 }}>
          Audit logs contain internal verification traces and are available only to signed-in admins and researchers.
        </p>
        {!user && (
          <div style={{ marginTop: "0.5rem" }}>
            <button type="button" className="btn btn-primary btn-sm" onClick={onOpenAuth}>
              Sign in as Admin
            </button>
          </div>
        )}
      </div>
    );
  }

  const exportJson = (obj: unknown, filename: string) => {
    const blob = new Blob([JSON.stringify(obj, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  if (queryId) {
    if (error) return <div className="alert alert-danger">{error}</div>;
    if (!detail) return <div className="card">Loading audit record...</div>;

    return (
      <div className="stack-lg">
        <div className="row-between">
          <div>
            <Link to="/audit" className="text-sm row-gap" style={{ marginBottom: "0.3rem" }}>
              <ArrowLeft size={14} /> Back to Audit Log List
            </Link>
            <h1 style={{ margin: 0 }}>Audit Record: <code className="mono">{detail.query_id}</code></h1>
          </div>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => exportJson(detail, `audit_${detail.query_id}.json`)}>
            <Download size={14} /> Export JSON
          </button>
        </div>

        <div className="grid-2">
          <div className="card stack-sm">
            <h3 style={{ margin: 0 }}>Query & Configuration</h3>
            <div className="text-sm"><strong>Sanitized preview:</strong> {detail.audit_log?.sanitized_query_preview}</div>
            <div className="text-sm"><strong>Language:</strong> {detail.language} (requested: {detail.requested_language})</div>
            <div className="text-sm"><strong>Configuration:</strong> <span className="mono">{detail.audit_log?.configuration}</span></div>
            <div className="text-sm"><strong>Image Condition:</strong> <span className="mono">{detail.image_condition}</span></div>
            <div className="text-sm"><strong>Response Mode:</strong> {detail.response && <StatusBadge status={detail.response.response_mode} />}</div>
            <div className="text-sm"><strong>Red Flag Triggered:</strong> {detail.audit_log?.red_flag_triggered ? "YES" : "No"}</div>
            <div className="text-sm"><strong>Abstention Triggered:</strong> {detail.audit_log?.abstention_triggered ? "YES" : "No"}</div>
            {detail.audit_log?.abstention_reasons && detail.audit_log.abstention_reasons.length > 0 && (
              <div className="text-xs text-secondary">
                <strong>Abstention Reasons:</strong> {detail.audit_log.abstention_reasons.join("; ")}
              </div>
            )}
          </div>

          <div className="card stack-sm">
            <h3 style={{ margin: 0 }}>Model Versions & Stage Latencies</h3>
            <div className="text-sm"><strong>Total Latency:</strong> <span className="mono">{detail.audit_log?.latency_ms.toFixed(2)} ms</span></div>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr><th>Stage</th><th className="num">Latency (ms)</th></tr>
                </thead>
                <tbody>
                  {Object.entries(detail.audit_log?.stage_latencies_ms || {}).map(([k, v]) => (
                    <tr key={k}><td className="mono text-xs">{k}</td><td className="num">{Number(v).toFixed(2)}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr><th>Component</th><th>Version / Backend</th></tr>
                </thead>
                <tbody>
                  {Object.entries(detail.audit_log?.model_versions || {}).map(([k, v]) => (
                    <tr key={k}><td className="mono text-xs">{k}</td><td className="mono text-xs">{String(v)}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>

        <div className="card stack-sm">
          <h3 style={{ margin: 0 }}>Retrieved Passages & Ranking Scores ({detail.retrieved_passages.length})</h3>
          {detail.retrieved_passages.length === 0 ? (
            <p className="text-sm text-muted">No passages retrieved (baseline C0 or emergency escalation bypassed retrieval).</p>
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Rank</th><th>ID</th><th>Source</th><th className="num">Dense</th><th className="num">BM25</th><th className="num">RRF</th><th className="num">Re-rank</th>
                  </tr>
                </thead>
                <tbody>
                  {detail.retrieved_passages.map((p) => (
                    <tr key={p.passage_id}>
                      <td className="mono">#{p.rank}</td>
                      <td className="mono">{p.passage_id}</td>
                      <td>{p.source_title}</td>
                      <td className="num">{p.dense_score.toFixed(4)}</td>
                      <td className="num">{p.bm25_score.toFixed(4)}</td>
                      <td className="num">{p.rrf_score.toFixed(5)}</td>
                      <td className="num">{p.rerank_score.toFixed(4)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="card stack-sm">
          <h3 style={{ margin: 0 }}>Claim Scores & Knowledge-Graph Checks ({detail.claims.length})</h3>
          {detail.claims.length === 0 ? (
            <p className="text-sm text-muted">No claims recorded.</p>
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr><th>Claim</th><th>Type (w)</th><th className="num">Entail</th><th className="num">Contra</th><th>KG Check Details</th><th>Verdict</th></tr>
                </thead>
                <tbody>
                  {detail.claims.map((c) => (
                    <tr key={c.id}>
                      <td>{c.claim_text}</td>
                      <td className="mono text-xs">{c.claim_type} ({c.weight})</td>
                      <td className="num">{c.entailment_score.toFixed(3)}</td>
                      <td className="num">{c.contradiction_score.toFixed(3)}</td>
                      <td className="text-xs">
                        {c.kg_checks.map((k) => (
                          <div key={k.id}>
                            <strong>{k.relation}</strong> ({k.graph_status}): {k.conflict_details}
                          </div>
                        ))}
                      </td>
                      <td><StatusBadge status={c.verdict} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="stack-md">
      <div className="row-between">
        <div>
          <h1 style={{ margin: 0 }}>Audit Log Explorer</h1>
          <p className="text-secondary" style={{ margin: 0 }}>
            Inspect sanitized query records, configurations, model versions, latencies, red-flag triggers, and abstentions.
          </p>
        </div>
        <button type="button" className="btn btn-secondary btn-sm" onClick={loadList} disabled={loading}>
          <RefreshCw size={14} /> Refresh
        </button>
      </div>

      <div className="card card-tight row-gap">
        <label className="row-gap text-sm" style={{ cursor: "pointer" }}>
          <input type="checkbox" checked={redFlagOnly} onChange={(e) => setRedFlagOnly(e.target.checked)} />
          Red-flag escalations only
        </label>
        <label className="row-gap text-sm" style={{ cursor: "pointer", marginLeft: "1rem" }}>
          <input type="checkbox" checked={abstainedOnly} onChange={(e) => setAbstainedOnly(e.target.checked)} />
          Abstentions only
        </label>
      </div>

      {error && <div className="alert alert-danger">{error}</div>}

      <div className="table-wrap">
        <table className="data-table">
          <thead>
            <tr>
              <th>Query ID</th>
              <th>Sanitized Preview</th>
              <th>Config</th>
              <th>Lang</th>
              <th>Response Mode</th>
              <th>Flags</th>
              <th className="num">H_w</th>
              <th className="num">Latency (ms)</th>
              <th>Inspect</th>
            </tr>
          </thead>
          <tbody>
            {logs.length === 0 ? (
              <tr>
                <td colSpan={9} style={{ textAlign: "center", padding: "2rem" }} className="text-muted">
                  No audit records match the current filter yet. Submit a question on the{" "}
                  <Link to="/ask">Ask Question</Link> page to generate one.
                </td>
              </tr>
            ) : (
              logs.map((row) => (
                <tr key={row.id}>
                  <td className="mono text-xs">{row.query_id}</td>
                  <td style={{ maxWidth: "280px" }}>{row.sanitized_query_preview}</td>
                  <td className="mono text-xs">{row.configuration}</td>
                  <td className="mono text-xs">{row.language || "en"}</td>
                  <td><StatusBadge status={row.response_mode || "Pending"} /></td>
                  <td className="text-xs">
                    {row.red_flag_triggered && <span className="badge badge-emergency">Red-flag</span>}{" "}
                    {row.abstention_triggered && <span className="badge badge-abstained">Abstained</span>}{" "}
                    {row.image_present && <span className="badge badge-info">Image</span>}
                    {!row.red_flag_triggered && !row.abstention_triggered && !row.image_present && <span className="text-muted">—</span>}
                  </td>
                  <td className="num">{row.unsupported_claim_index !== null ? row.unsupported_claim_index.toFixed(3) : "—"}</td>
                  <td className="num">{row.latency_ms.toFixed(1)}</td>
                  <td>
                    <Link to={`/audit/${row.query_id}`} className="btn btn-secondary btn-sm">
                      Details
                    </Link>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
};
