import React, { useEffect, useState } from "react";
import { useNavigate, useParams, Link } from "react-router-dom";
import { CheckCircle2, Loader2, Lock, AlertTriangle, ArrowRight, SkipForward } from "lucide-react";
import { omnimedApi } from "../services/api";
import type { QueryStatus, User } from "../types/api";

interface Props {
  user: User | null;
  authLoading?: boolean;
  onOpenAuth: () => void;
}

export const ProcessingPage: React.FC<Props> = ({ user, authLoading = false, onOpenAuth }) => {
  const { queryId } = useParams<{ queryId: string }>();
  const navigate = useNavigate();
  const [statusData, setStatusData] = useState<QueryStatus | null>(null);
  const [phase, setPhase] = useState<"running" | "done" | "error">("running");
  const [error, setError] = useState<string | null>(null);
  const [activeStep, setActiveStep] = useState(0);

  useEffect(() => {
    if (!queryId || !user || authLoading) return;
    let cancelled = false;

    const timer = window.setInterval(() => {
      setActiveStep((s) => (s < 3 ? s + 1 : s));
    }, 260);

    const run = async () => {
      try {
        await omnimedApi.processQuery(queryId);
        const st = await omnimedApi.getStatus(queryId);
        if (!cancelled) {
          setStatusData(st);
          setActiveStep(4);
          setPhase("done");
          window.clearInterval(timer);
          // Smoothly transition to Results page while keeping manual button visible
          window.setTimeout(() => {
            if (!cancelled) navigate(`/results/${queryId}`);
          }, 900);
        }
      } catch (err: any) {
        if (!cancelled) {
          window.clearInterval(timer);
          setError(err?.response?.data?.detail || "Pipeline execution failed. Check backend server logs.");
          setPhase("error");
        }
      }
    };

    run();
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [queryId, navigate, user, authLoading]);

  if (authLoading) {
    return <div className="card">Checking sign-in status...</div>;
  }
  if (!user) {
    return (
      <div className="card stack-sm" style={{ maxWidth: "560px", margin: "2rem auto", textAlign: "center", padding: "2.25rem" }}>
        <div className="row-gap" style={{ justifyContent: "center" }}>
          <Lock size={22} color="#0e5a6b" />
          <h2 style={{ margin: 0 }}>Sign in Required</h2>
        </div>
        <p className="text-sm text-secondary" style={{ margin: 0 }}>
          Please sign in to process and view your health question.
        </p>
        <div style={{ marginTop: "0.5rem" }}>
          <button type="button" className="btn btn-primary" onClick={onOpenAuth}>
            Sign in / Create Account
          </button>
        </div>
      </div>
    );
  }

  const fallbackStages = [
    { key: "normalization", label: "Query Normalization & Language Detection", status: activeStep > 0 ? "completed" : "running", latency_ms: 0 },
    { key: "red_flag", label: "Red-Flag Emergency Screening", status: activeStep > 1 ? "completed" : activeStep === 1 ? "running" : "pending", latency_ms: 0 },
    { key: "retrieval", label: "Hybrid Retrieval (FAISS + BM25 + RRF + Re-rank)", status: activeStep > 2 ? "completed" : activeStep === 2 ? "running" : "pending", latency_ms: 0 },
    { key: "verification", label: "Generation, Claim Extraction, NLI & KG Verification", status: activeStep > 3 ? "completed" : activeStep === 3 ? "running" : "pending", latency_ms: 0 },
  ];

  const stages = statusData?.stages || fallbackStages;

  return (
    <div style={{ maxWidth: "740px", margin: "1rem auto" }} className="stack-md">
      <div>
        <h1>Processing Pipeline</h1>
        <p className="text-secondary" style={{ margin: 0 }}>
          Running query <code className="mono">{queryId}</code> through OmniMed-RAG safety screening, retrieval, and verification stages.
        </p>
      </div>

      {error && (
        <div className="alert alert-danger">
          <AlertTriangle size={18} />
          <div>
            <strong>Error:</strong> {error}
          </div>
        </div>
      )}

      <div className="card stack-md">
        {stages.map((st) => {
          let icon = <Loader2 size={18} className="spin" color="#0e5a6b" />;
          let labelClass = "text-primary";
          if (st.status === "completed") {
            icon = <CheckCircle2 size={18} color="#0f6239" />;
          } else if (st.status === "escalated") {
            icon = <AlertTriangle size={18} color="#b42318" />;
          } else if (st.status === "skipped") {
            icon = <SkipForward size={18} color="#667e87" />;
            labelClass = "text-muted";
          } else if (st.status === "pending") {
            icon = <span style={{ width: 18, height: 18, display: "inline-block", borderRadius: "50%", border: "2px solid #cdd8de" }} />;
            labelClass = "text-muted";
          }

          return (
            <div
              key={st.key}
              className="row-between card-subtle"
              style={{ borderColor: st.status === "escalated" ? "#f4b6b6" : undefined, background: st.status === "escalated" ? "#fdecec" : undefined }}
            >
              <div className="row-gap">
                {icon}
                <strong className={labelClass}>{st.label}</strong>
              </div>
              <div className="row-gap">
                <span className="badge badge-info" style={{ textTransform: "capitalize" }}>
                  {st.status}
                </span>
                {phase === "done" && (
                  <span className="mono text-xs text-muted">{st.latency_ms.toFixed(1)} ms</span>
                )}
              </div>
            </div>
          );
        })}

        {phase === "done" && queryId && (
          <div className="row-between" style={{ paddingTop: "0.5rem" }}>
            <span className="text-sm text-secondary">Pipeline complete — redirecting to Results...</span>
            <Link to={`/results/${queryId}`} className="btn btn-primary btn-sm">
              View Results Now <ArrowRight size={14} />
            </Link>
          </div>
        )}
      </div>

      <style>{`
        @keyframes omnimed-spin { to { transform: rotate(360deg); } }
        .spin { animation: omnimed-spin 0.9s linear infinite; }
      `}</style>
    </div>
  );
};
