import React, { useEffect, useState } from "react";
import { useParams, Link } from "react-router-dom";
import {
  AlertTriangle,
  Clock,
  ExternalLink,
  FileSearch,
  Globe,
  Image as ImageIcon,
  Lock,
  Network,
  PlusCircle,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import { omnimedApi } from "../services/api";
import { AuthImage } from "../components/AuthImage";
import { StatusBadge } from "../components/StatusBadge";
import { isAdminRole } from "../components/Layout";
import type { FullResult, User } from "../types/api";

function renderInlineFormatting(text: string, onCiteClick: (pid: string) => void, keyPrefix: string) {
  // Split out citation tags, bold (**...**), and italic (*...*) safely without dangerouslySetInnerHTML.
  const tokenRe = /(\[[PMER]\d{3}\]|\*\*[^*]+\*\*|\*[^*\n]+\*)/g;
  const parts = text.split(tokenRe);
  return parts.map((part, idx) => {
    const key = `${keyPrefix}-${idx}`;
    const citeMatch = part.match(/^\[([PMER]\d{3})\]$/);
    if (citeMatch) {
      return (
        <button
          key={key}
          type="button"
          className="cite-chip"
          onClick={() => onCiteClick(citeMatch[1])}
          title={`Jump to source ${citeMatch[1]}`}
        >
          {citeMatch[1]}
        </button>
      );
    }
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return <strong key={key}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith("*") && part.endsWith("*") && part.length > 2) {
      return <em key={key}>{part.slice(1, -1)}</em>;
    }
    return <React.Fragment key={key}>{part}</React.Fragment>;
  });
}

function renderFormattedResponse(text: string, onCiteClick: (pid: string) => void) {
  const lines = text.split(/\r?\n/);
  const blocks: React.ReactNode[] = [];
  let bullets: string[] = [];
  let ordered: string[] = [];

  const flushLists = (idx: number) => {
    if (bullets.length > 0) {
      blocks.push(
        <ul key={`ul-${idx}`} style={{ margin: "0.45rem 0", paddingLeft: "1.35rem" }}>
          {bullets.map((b, bi) => (
            <li key={bi} style={{ marginBottom: "0.28rem" }}>
              {renderInlineFormatting(b, onCiteClick, `ul-${idx}-${bi}`)}
            </li>
          ))}
        </ul>
      );
      bullets = [];
    }
    if (ordered.length > 0) {
      blocks.push(
        <ol key={`ol-${idx}`} style={{ margin: "0.45rem 0", paddingLeft: "1.35rem" }}>
          {ordered.map((item, oi) => (
            <li key={oi} style={{ marginBottom: "0.28rem" }}>
              {renderInlineFormatting(item, onCiteClick, `ol-${idx}-${oi}`)}
            </li>
          ))}
        </ol>
      );
      ordered = [];
    }
  };

  lines.forEach((rawLine, idx) => {
    const line = rawLine.trim();
    if (!line) {
      flushLists(idx);
      return;
    }
    const bulletMatch = line.match(/^[-*•]\s+(.*)$/);
    if (bulletMatch) {
      if (ordered.length > 0) flushLists(idx);
      bullets.push(bulletMatch[1]);
      return;
    }
    const ordMatch = line.match(/^\d+[.)]\s+(.*)$/);
    if (ordMatch) {
      if (bullets.length > 0) flushLists(idx);
      ordered.push(ordMatch[1]);
      return;
    }
    flushLists(idx);
    blocks.push(
      <p key={`p-${idx}`} style={{ margin: "0.45rem 0" }}>
        {renderInlineFormatting(line, onCiteClick, `p-${idx}`)}
      </p>
    );
  });
  flushLists(lines.length);
  return blocks;
}

function sourceTypeMeta(sourceType: string): { label: string; className: string; isLive: boolean } {
  if (sourceType === "pubmed_live") {
    return { label: "PubMed (Live)", className: "badge-supported", isLive: true };
  }
  if (sourceType === "medlineplus_live") {
    return { label: "MedlinePlus (Live)", className: "badge-info", isLive: true };
  }
  if (sourceType === "europepmc_live") {
    return { label: "Europe PMC (Live)", className: "badge-supported", isLive: true };
  }
  return { label: "Local Reference", className: "badge-unresolved", isLive: false };
}

interface Props {
  user: User | null;
  authLoading?: boolean;
  onOpenAuth: () => void;
}

export const ResultsPage: React.FC<Props> = ({ user, authLoading = false, onOpenAuth }) => {
  const isAdmin = isAdminRole(user);
  const { queryId } = useParams<{ queryId: string }>();
  const [data, setData] = useState<FullResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [highlightPid, setHighlightPid] = useState<string | null>(null);
  const [deletedImgMsg, setDeletedImgMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!queryId || !user || authLoading) return;
    omnimedApi
      .getResult(queryId)
      .then(setData)
      .catch((err) => setError(err?.response?.data?.detail || "Could not load query results."));
  }, [queryId, user, authLoading]);

  const jumpToPassage = (pid: string) => {
    setHighlightPid(pid);
    const el = document.getElementById(`passage-${pid}`);
    if (el) el.scrollIntoView({ behavior: "smooth", block: "center" });
    window.setTimeout(() => setHighlightPid(null), 2200);
  };

  const handleDeleteImage = async () => {
    if (!queryId) return;
    try {
      await omnimedApi.deleteImage(queryId);
      setDeletedImgMsg("Uploaded image file has been securely deleted from transient storage.");
      const updated = await omnimedApi.getResult(queryId);
      setData(updated);
    } catch {
      setDeletedImgMsg("Failed to delete image.");
    }
  };

  if (authLoading) return <div className="card">Checking sign-in status...</div>;
  if (!user) {
    return (
      <div className="card stack-sm" style={{ maxWidth: "560px", margin: "2rem auto", textAlign: "center", padding: "2.25rem" }}>
        <div className="row-gap" style={{ justifyContent: "center" }}>
          <Lock size={22} color="#0e5a6b" />
          <h2 style={{ margin: 0 }}>Sign in Required</h2>
        </div>
        <p className="text-sm text-secondary" style={{ margin: 0 }}>
          Please sign in to view your health guidance results.
        </p>
        <div style={{ marginTop: "0.5rem" }}>
          <button type="button" className="btn btn-primary" onClick={onOpenAuth}>
            Sign in / Create Account
          </button>
        </div>
      </div>
    );
  }
  if (error) return <div className="alert alert-danger">{error}</div>;
  if (!data || !data.response) return <div className="card">Loading results...</div>;

  const isEmergency = data.response.response_mode === "Emergency escalation";
  const isAbstained = data.response.response_mode === "Abstained";
  const genBackend = data.audit_log?.model_versions?.generator_backend;

  return (
    <div className="stack-lg">
      {/* Header & metadata */}
      <div className="row-between">
        <div>
          <div className="row-gap" style={{ marginBottom: "0.35rem" }}>
            <StatusBadge status={data.response.response_mode} />
            <span className="badge badge-unresolved">Lang: {data.language}</span>
            {isAdmin && (
              <>
                <span className="badge badge-info">Outcome: {data.response.workflow_outcome}</span>
                <span className="badge badge-unresolved mono">Config {data.config_id}</span>
                {genBackend && <span className="badge badge-unresolved mono">{genBackend}</span>}
              </>
            )}
            {data.image_condition !== "text_only" && (
              <span className="badge badge-partially">{data.image_condition}</span>
            )}
          </div>
          <h1 style={{ margin: 0 }}>{isAdmin ? "Verification Results" : "Health Guidance Result"}</h1>
          {isAdmin && (
            <p className="text-sm text-muted mono" style={{ margin: "0.2rem 0 0 0" }}>
              Query ID: {data.query_id}
            </p>
          )}
        </div>

        <div className="row-gap">
          {isAdmin && (
            <Link to={`/audit/${data.query_id}`} className="btn btn-secondary btn-sm">
              <FileSearch size={14} /> Full Audit Record
            </Link>
          )}
          <Link to="/ask" className="btn btn-primary btn-sm">
            <PlusCircle size={14} /> New Question
          </Link>
        </div>
      </div>

      {/* Original Question */}
      <div className="card card-tight stack-sm">
        <div className="text-xs text-muted" style={{ fontWeight: 700, textTransform: "uppercase" }}>
          Submitted Question
        </div>
        <div style={{ fontWeight: 600 }}>{data.original_text}</div>
        {data.normalized_text && data.normalized_text !== data.original_text && (
          <div className="text-xs text-secondary">Normalized: {data.normalized_text}</div>
        )}
      </div>

      {/* Emergency Escalation Callout */}
      {isEmergency ? (
        <div className="card" style={{ border: "2px solid #b42318", background: "#fff5f5" }}>
          <div className="row-gap" style={{ marginBottom: "0.6rem" }}>
            <AlertTriangle size={24} color="#b42318" />
            <h2 style={{ margin: 0, color: "#912018" }}>Emergency Escalation</h2>
          </div>
          <p style={{ fontSize: "1.05rem", fontWeight: 600, color: "#7a271a", whiteSpace: "pre-line", marginTop: 0 }}>
            {data.response.response_text}
          </p>
          <div className="text-sm text-secondary">
            Normal retrieval and answer generation were bypassed immediately to avoid delaying emergency care.
            This screening uses rule-based indicators and is <strong>not</strong> a medical diagnosis.
          </div>
        </div>
      ) : (
        /* Normal / Revised / Abstained Final Answer */
        <div className="card stack-md" style={isAbstained ? { borderColor: "#b8c9d4", background: "#f7fafc" } : undefined}>
          <div className="row-between">
            <h2 style={{ margin: 0, display: "flex", alignItems: "center", gap: "0.45rem" }}>
              <ShieldCheck size={20} color="#0e5a6b" />
              {isAbstained ? "Safe Selective Abstention" : "Health Guidance Response"}
            </h2>
            {isAdmin && data.audit_log && (
              <div className="row-gap text-xs text-muted mono">
                <Clock size={14} /> {data.audit_log.latency_ms.toFixed(1)} ms
                {data.audit_log.unsupported_claim_index !== null && (
                  <span>· H_w = {data.audit_log.unsupported_claim_index.toFixed(3)}</span>
                )}
              </div>
            )}
          </div>

          <div style={{ fontSize: "0.98rem", lineHeight: 1.65 }}>
            {renderFormattedResponse(data.response.response_text, jumpToPassage)}
          </div>

          <div className="alert alert-info" style={{ fontSize: "0.86rem" }}>
            <div>
              <strong>Note:</strong> {data.response.confidence_explanation}
            </div>
          </div>

          {/* Inline Jump Chips for Actually Cited Sources */}
          {data.response.citation_list.length > 0 && (
            <div>
              <div className="field-label">Cited Sources Used</div>
              <div className="row-gap">
                {data.response.citation_list.map((c) => (
                  <button
                    key={c.passage_id}
                    type="button"
                    className="sample-chip"
                    onClick={() => jumpToPassage(c.passage_id)}
                  >
                    <strong className="mono">{c.passage_id}</strong> — {c.source_title}
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Optional Image Provenance Card */}
      {data.image && (
        <div className="card stack-sm">
          <div className="row-between">
            <h3 style={{ margin: 0, display: "flex", alignItems: "center", gap: "0.45rem" }}>
              <ImageIcon size={18} color="#0e5a6b" /> Attached Image Provenance (Marked Uncertain)
            </h3>
            <button type="button" className="btn btn-danger btn-sm" onClick={handleDeleteImage}>
              <Trash2 size={14} /> Delete Image Now
            </button>
          </div>
          <div className="grid-2">
            <div>
              <AuthImage
                src={data.image.preview_url}
                alt="Attached query image"
                style={{ maxWidth: "100%", maxHeight: "180px", borderRadius: "8px", border: "1px solid var(--border-color)" }}
              />
            </div>
            <div className="stack-sm text-sm">
              <div><strong>Review Status:</strong> {data.image.review_status}</div>
              <div><strong>Active Description ({data.image_condition}):</strong> {data.image.reviewed_description || data.image.generated_description}</div>
              <div className="text-xs text-muted">{data.image.warning}</div>
            </div>
          </div>
        </div>
      )}
      {deletedImgMsg && <div className="alert alert-ok">{deletedImgMsg}</div>}

      {/* Claim-Level Verification Table (Admin / Researcher only) */}
      {isAdmin && data.claims.length > 0 && (
        <section className="card stack-sm">
          <div className="row-between">
            <h2 style={{ margin: 0 }}>Claim-Level NLI & Knowledge-Graph Verification</h2>
            <span className="text-xs text-muted">
              Weights: Information=1 · Recommendation=2 · Dosage=3 · Urgency=3
            </span>
          </div>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th style={{ minWidth: "260px" }}>Atomic Claim</th>
                  <th>Type (w)</th>
                  <th>NLI Scores</th>
                  <th>KG Status</th>
                  <th>Verdict</th>
                  <th>Action</th>
                  <th>Citations</th>
                </tr>
              </thead>
              <tbody>
                {data.claims.map((cl) => (
                  <tr key={cl.id}>
                    <td>{cl.claim_text}</td>
                    <td>
                      <span className="badge badge-info" style={{ textTransform: "capitalize" }}>
                        {cl.claim_type} (w={cl.weight})
                      </span>
                    </td>
                    <td style={{ minWidth: "145px" }}>
                      <div className="text-xs mono">Entail: {cl.entailment_score.toFixed(2)}</div>
                      <div className="score-bar-track">
                        <div className="score-bar-fill" style={{ width: `${Math.min(100, cl.entailment_score * 100)}%`, background: "#0f6239" }} />
                      </div>
                      <div className="text-xs mono" style={{ marginTop: "4px" }}>Contra: {cl.contradiction_score.toFixed(2)}</div>
                      <div className="score-bar-track">
                        <div className="score-bar-fill" style={{ width: `${Math.min(100, cl.contradiction_score * 100)}%`, background: "#b42318" }} />
                      </div>
                    </td>
                    <td>
                      <StatusBadge status={cl.kg_status} />
                      {cl.kg_checks.some((k) => k.linked_entities.length > 0) && (
                        <div className="text-xs text-muted" style={{ marginTop: "4px" }}>
                          <Network size={11} style={{ verticalAlign: "middle" }} />{" "}
                          {cl.kg_checks
                            .flatMap((k) => k.linked_entities.map((e) => e.name))
                            .filter((v, i, a) => a.indexOf(v) === i)
                            .slice(0, 3)
                            .join(", ")}
                        </div>
                      )}
                    </td>
                    <td>
                      <StatusBadge status={cl.verdict} />
                    </td>
                    <td className="text-xs mono">{cl.action_taken}</td>
                    <td>
                      {cl.supporting_passage_ids.map((pid) => (
                        <button key={pid} type="button" className="cite-chip" onClick={() => jumpToPassage(pid)}>
                          {pid}
                        </button>
                      ))}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* Sources Actually Used to Document This Answer */}
      {!isEmergency && (
        <section className="card stack-sm">
          <div className="row-between">
            <h2 style={{ margin: 0 }}>Sources Used in This Answer</h2>
            <span className="text-xs text-muted">
              Only sources actually cited by the response are shown
            </span>
          </div>

          {data.retrieved_passages.length === 0 ? (
            <div className="card-subtle text-sm text-secondary">
              No specific retrieved source passage was cited for this answer. Please verify key details with a licensed healthcare professional.
            </div>
          ) : (
            <div className="stack-sm">
              {data.retrieved_passages.map((p) => {
                const meta = sourceTypeMeta(p.source_type);
                return (
                  <div
                    key={p.passage_id}
                    id={`passage-${p.passage_id}`}
                    className="card-subtle stack-sm"
                    style={{
                      borderColor: highlightPid === p.passage_id ? "#0e5a6b" : undefined,
                      background: highlightPid === p.passage_id ? "#e6f2f5" : undefined,
                      transition: "background-color 0.25s ease",
                    }}
                  >
                    <div className="row-between">
                      <div className="row-gap">
                        <span className="badge badge-info mono">{p.passage_id}</span>
                        <span className={`badge ${meta.className}`}>
                          {meta.isLive && <Globe size={11} />} {meta.label}
                        </span>
                        <strong>{p.source_title}</strong>
                      </div>
                      {p.source_url && (
                        <a href={p.source_url} target="_blank" rel="noreferrer" className="btn btn-secondary btn-sm">
                          Open Source <ExternalLink size={12} />
                        </a>
                      )}
                    </div>
                    <p className="text-sm" style={{ margin: 0, lineHeight: 1.55 }}>{p.passage_text}</p>
                    {isAdmin && !meta.isLive && (
                      <div className="row-gap text-xs mono text-muted">
                        <span>Dense: {p.dense_score.toFixed(4)}</span>
                        <span>· BM25: {p.bm25_score.toFixed(4)}</span>
                        <span>· RRF: {p.rrf_score.toFixed(5)}</span>
                        <span>· Re-rank: {p.rerank_score.toFixed(4)}</span>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </section>
      )}
    </div>
  );
};
