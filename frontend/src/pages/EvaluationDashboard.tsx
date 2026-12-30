import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AlertTriangle, Cpu, Lock, RefreshCw } from "lucide-react";
import { omnimedApi } from "../services/api";
import { isAdminRole } from "../components/Layout";
import { StatusBadge } from "../components/StatusBadge";
import type { AdminAnalytics, User } from "../types/api";

interface Props {
  user: User | null;
  onOpenAuth: () => void;
}

export const EvaluationDashboard: React.FC<Props> = ({ user, onOpenAuth }) => {
  const isAdmin = isAdminRole(user);
  const [analytics, setAnalytics] = useState<AdminAnalytics | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadMetrics = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await omnimedApi.getAdminAnalytics();
      setAnalytics(data);
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Failed to load live admin metrics.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!isAdmin) return;
    loadMetrics();
  }, [isAdmin]);

  if (!isAdmin) {
    return (
      <div className="card stack-sm" style={{ maxWidth: "560px", margin: "2rem auto", textAlign: "center", padding: "2.25rem" }}>
        <div className="row-gap" style={{ justifyContent: "center" }}>
          <Lock size={22} color="#0e5a6b" />
          <h2 style={{ margin: 0 }}>Admin Access Required</h2>
        </div>
        <p className="text-sm text-secondary" style={{ margin: 0 }}>
          System metrics, LLM status, latency breakdowns, and safety analytics are restricted to admin and researcher accounts.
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

  return (
    <div className="stack-md">
      {/* Header */}
      <div className="row-between">
        <div>
          <h1 style={{ margin: 0 }}>Admin Metrics</h1>
          <p className="text-sm text-secondary" style={{ margin: "0.15rem 0 0 0" }}>
            Real-time database, safety, claim verification, latency, and LLM metrics.
          </p>
        </div>

        <div className="row-gap">
          <Link to="/audit" className="btn btn-secondary btn-sm">Audit Log</Link>
          <button type="button" className="btn btn-primary btn-sm" onClick={loadMetrics} disabled={loading}>
            <RefreshCw size={14} /> {loading ? "Refreshing..." : "Refresh"}
          </button>
        </div>
      </div>

      {error && (
        <div className="alert alert-danger">
          <AlertTriangle size={18} /> {error}
        </div>
      )}

      {analytics && (
        <>
          {/* System & Active LLM Strip */}
          <div className="card card-tight row-between text-xs">
            <div className="row-gap">
              <span className="badge badge-info">{analytics.system.framework}</span>
              <span className="text-secondary">
                Corpus: <strong>{analytics.system.corpus_size}</strong> passages · KG:{" "}
                <strong>{analytics.system.kg_nodes}</strong> nodes / <strong>{analytics.system.kg_edges}</strong> edges · FAISS:{" "}
                <strong>{analytics.system.faiss_enabled ? "on" : "NumPy"}</strong>
              </span>
            </div>
            <div className="row-gap">
              <Cpu size={14} color="#0e5a6b" />
              <span className="mono text-secondary">
                LLM: <strong>{analytics.system.llm.active_provider}</strong> / {analytics.system.llm.active_model}
              </span>
              <span className={`badge ${analytics.system.llm.ready ? "badge-supported" : "badge-contradicted"}`}>
                {analytics.system.llm.ready ? "Configured" : "Missing key"}
              </span>
            </div>
          </div>

          {/* Row 1: Traffic & Latency KPIs */}
          <section className="grid-4">
            <div className="card card-tight">
              <div className="kpi-label">Total Queries</div>
              <div className="kpi-value">{analytics.summary.total_queries}</div>
              <div className="kpi-sub">
                Completed: {analytics.summary.completed_queries} · Images: {analytics.summary.image_query_count} · Users: {analytics.summary.total_users}
              </div>
            </div>
            <div className="card card-tight">
              <div className="kpi-label">Red-Flag Escalations</div>
              <div className="kpi-value" style={{ color: "#b42318" }}>{analytics.summary.red_flag_count}</div>
              <div className="kpi-sub">{analytics.summary.red_flag_rate_pct.toFixed(1)}% of processed queries</div>
            </div>
            <div className="card card-tight">
              <div className="kpi-label">Selective Abstentions</div>
              <div className="kpi-value">{analytics.summary.abstention_count}</div>
              <div className="kpi-sub">{analytics.summary.abstention_rate_pct.toFixed(1)}% abstention rate</div>
            </div>
            <div className="card card-tight">
              <div className="kpi-label">Latency (p50 / p95)</div>
              <div className="kpi-value">
                {analytics.summary.p50_latency_ms.toFixed(0)} / {analytics.summary.p95_latency_ms.toFixed(0)} ms
              </div>
              <div className="kpi-sub">Avg: {analytics.summary.avg_latency_ms.toFixed(1)} ms</div>
            </div>
          </section>

          {/* Row 2: Verification & LLM Reliability KPIs */}
          <section className="grid-4">
            <div className="card card-tight">
              <div className="kpi-label">Claim Support Rate</div>
              <div className="kpi-value">{analytics.summary.claim_support_rate_pct.toFixed(1)}%</div>
              <div className="kpi-sub">
                {analytics.summary.supported_claims}/{analytics.summary.total_claims} claims supported
              </div>
            </div>
            <div className="card card-tight">
              <div className="kpi-label">Contradicted Claims</div>
              <div className="kpi-value" style={{ color: analytics.summary.contradicted_claims > 0 ? "#b42318" : "#0f6239" }}>
                {analytics.summary.contradicted_claims}
              </div>
              <div className="kpi-sub">Unresolved: {analytics.summary.unresolved_claims}</div>
            </div>
            <div className="card card-tight">
              <div className="kpi-label">Avg Unsupported Index (H_w)</div>
              <div className="kpi-value">
                {analytics.summary.avg_hw !== null ? analytics.summary.avg_hw.toFixed(3) : "—"}
              </div>
              <div className="kpi-sub">Weighted (lower is better)</div>
            </div>
            <div className="card card-tight">
              <div className="kpi-label">LLM Fallbacks</div>
              <div className="kpi-value" style={{ color: analytics.summary.llm_fallback_count > 0 ? "#8a5600" : "#0f6239" }}>
                {analytics.summary.llm_fallback_count}
              </div>
              <div className="kpi-sub">
                External OK: {analytics.summary.llm_external_count} ({analytics.summary.llm_fallback_rate_pct.toFixed(1)}% fallback)
              </div>
            </div>
          </section>

          {/* Source Grounding Strip (real cited sources only) */}
          <div className="card card-tight row-between text-xs">
            <div className="row-gap">
              <strong>Sources Actually Cited:</strong>
              <span className="badge badge-supported">PubMed Live: {analytics.summary.live_pubmed_cited}</span>
              <span className="badge badge-info">MedlinePlus Live: {analytics.summary.live_medlineplus_cited}</span>
              <span className="badge badge-supported">Europe PMC Live: {analytics.summary.live_europepmc_cited}</span>
              <span className="badge badge-unresolved">Local Corpus: {analytics.summary.local_corpus_cited}</span>
            </div>
            <div className="text-secondary">
              Responses with cited sources: <strong>{analytics.summary.cited_response_rate_pct.toFixed(1)}%</strong> ({analytics.summary.total_sources_cited} total citations)
            </div>
          </div>

          {/* Metric Charts Grid */}
          <section className="grid-2">
            <div className="card stack-sm">
              <h3 style={{ margin: 0 }}>Avg Latency by Pipeline Stage (ms)</h3>
              {analytics.stage_latencies_avg_ms.length === 0 ? (
                <p className="text-sm text-muted">No stage timing metrics recorded yet.</p>
              ) : (
                <div style={{ width: "100%", height: 240 }}>
                  <ResponsiveContainer>
                    <BarChart data={analytics.stage_latencies_avg_ms} margin={{ top: 10, right: 16, left: -10, bottom: 20 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e4ecef" />
                      <XAxis dataKey="stage" tick={{ fontSize: 10 }} angle={-15} textAnchor="end" interval={0} />
                      <YAxis unit="ms" />
                      <Tooltip />
                      <Bar dataKey="avg_ms" name="Avg ms" fill="#0e5a6b" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            <div className="card stack-sm">
              <h3 style={{ margin: 0 }}>Claims by Type & Verdict</h3>
              {analytics.summary.total_claims === 0 ? (
                <p className="text-sm text-muted">No verified claims recorded yet.</p>
              ) : (
                <div style={{ width: "100%", height: 240 }}>
                  <ResponsiveContainer>
                    <BarChart data={analytics.claims_by_type} margin={{ top: 10, right: 16, left: -12, bottom: 5 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e4ecef" />
                      <XAxis dataKey="claim_type" />
                      <YAxis allowDecimals={false} />
                      <Tooltip />
                      <Legend />
                      <Bar dataKey="supported" stackId="a" name="Supported" fill="#0f6239" />
                      <Bar dataKey="unresolved" stackId="a" name="Unresolved" fill="#d97706" />
                      <Bar dataKey="contradicted" stackId="a" name="Contradicted" fill="#b42318" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            <div className="card stack-sm">
              <h3 style={{ margin: 0 }}>Responses by Safety Outcome</h3>
              {analytics.by_response_mode.length === 0 ? (
                <p className="text-sm text-muted">No completed queries yet.</p>
              ) : (
                <div style={{ width: "100%", height: 220 }}>
                  <ResponsiveContainer>
                    <BarChart data={analytics.by_response_mode} margin={{ top: 10, right: 16, left: -12, bottom: 5 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e4ecef" />
                      <XAxis dataKey="mode" tick={{ fontSize: 10 }} />
                      <YAxis allowDecimals={false} />
                      <Tooltip />
                      <Bar dataKey="count" name="Queries" fill="#3a9db2" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            <div className="card stack-sm">
              <h3 style={{ margin: 0 }}>Daily Query Volume</h3>
              {analytics.daily_volume.length === 0 ? (
                <p className="text-sm text-muted">No query activity recorded yet.</p>
              ) : (
                <div style={{ width: "100%", height: 220 }}>
                  <ResponsiveContainer>
                    <LineChart data={analytics.daily_volume} margin={{ top: 10, right: 16, left: -12, bottom: 5 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e4ecef" />
                      <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                      <YAxis allowDecimals={false} />
                      <Tooltip />
                      <Line type="monotone" dataKey="queries" name="Queries" stroke="#0e5a6b" strokeWidth={2.5} dot={{ r: 3 }} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>
          </section>

          {/* Distributions Row */}
          <section className="grid-2">
            <div className="card stack-sm">
              <h3 style={{ margin: 0 }}>Queries by Generator Backend</h3>
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr><th>Backend</th><th className="num">Queries</th></tr>
                  </thead>
                  <tbody>
                    {analytics.by_generator_backend.length === 0 ? (
                      <tr><td colSpan={2} className="text-muted">No records yet.</td></tr>
                    ) : (
                      analytics.by_generator_backend.map((row) => (
                        <tr key={row.backend}>
                          <td className="mono text-xs">{row.backend}</td>
                          <td className="num">{row.count}</td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="card stack-sm">
              <h3 style={{ margin: 0 }}>Queries by Language</h3>
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr><th>Language</th><th className="num">Queries</th></tr>
                  </thead>
                  <tbody>
                    {analytics.by_language.length === 0 ? (
                      <tr><td colSpan={2} className="text-muted">No records yet.</td></tr>
                    ) : (
                      analytics.by_language.map((row) => (
                        <tr key={row.language}>
                          <td className="mono text-xs">{row.language}</td>
                          <td className="num">{row.count}</td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          </section>

          {/* Recent Queries with Actual LLM Backend & Fallback Reason */}
          <section className="card stack-sm">
            <div className="row-between">
              <h3 style={{ margin: 0 }}>Recent Queries & LLM Provenance</h3>
              <Link to="/audit" className="btn btn-secondary btn-sm">Open Full Audit Log</Link>
            </div>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Preview</th>
                    <th>Lang</th>
                    <th>Backend Used</th>
                    <th>Outcome</th>
                    <th className="num">H_w</th>
                    <th className="num">Latency</th>
                    <th>Inspect</th>
                  </tr>
                </thead>
                <tbody>
                  {analytics.recent_queries.length === 0 ? (
                    <tr>
                      <td colSpan={7} style={{ textAlign: "center", padding: "1.5rem" }} className="text-muted">
                        No audit entries yet.
                      </td>
                    </tr>
                  ) : (
                    analytics.recent_queries.map((q) => (
                      <tr key={q.query_id}>
                        <td style={{ maxWidth: "260px" }}>{q.sanitized_query_preview}</td>
                        <td className="mono text-xs">{q.language}</td>
                        <td className="mono text-xs" style={{ maxWidth: "220px" }}>
                          <div>{q.generator_backend}</div>
                          {q.llm_fallback_used && (
                            <span className="badge badge-partially" title={q.llm_fallback_reason || "Fallback used"} style={{ marginTop: "3px" }}>
                              Fallback
                            </span>
                          )}
                          {q.llm_fallback_reason && (
                            <div className="text-xs text-muted" style={{ marginTop: "2px" }}>
                              {q.llm_fallback_reason.slice(0, 90)}
                            </div>
                          )}
                        </td>
                        <td><StatusBadge status={q.response_mode} /></td>
                        <td className="num">
                          {q.unsupported_claim_index !== null ? q.unsupported_claim_index.toFixed(3) : "—"}
                        </td>
                        <td className="num">{q.latency_ms.toFixed(1)} ms</td>
                        <td>
                          <Link to={`/audit/${q.query_id}`} className="btn btn-secondary btn-sm">Details</Link>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </div>
  );
};
