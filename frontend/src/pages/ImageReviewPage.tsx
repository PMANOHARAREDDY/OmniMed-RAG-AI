import React, { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { AlertTriangle, CheckCircle2, Lock, Trash2, ArrowRight } from "lucide-react";
import { omnimedApi } from "../services/api";
import { AuthImage } from "../components/AuthImage";
import type { FullResult, User } from "../types/api";

interface Props {
  user: User | null;
  authLoading?: boolean;
  onOpenAuth: () => void;
}

export const ImageReviewPage: React.FC<Props> = ({ user, authLoading = false, onOpenAuth }) => {
  const { queryId } = useParams<{ queryId: string }>();
  const navigate = useNavigate();
  const [data, setData] = useState<FullResult | null>(null);
  const [description, setDescription] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!queryId || !user || authLoading) return;
    omnimedApi
      .getResult(queryId)
      .then((res) => {
        setData(res);
        setDescription(res.image?.reviewed_description || res.image?.generated_description || "");
      })
      .catch((err) => setError(err?.response?.data?.detail || "Could not load image review record."));
  }, [queryId, user, authLoading]);

  const handleConfirm = async () => {
    if (!queryId) return;
    if (!description.trim()) {
      setError("Please enter or confirm a cautious visual description before continuing.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await omnimedApi.reviewImage(queryId, {
        action: "confirm",
        reviewed_description: description.trim(),
      });
      navigate(`/processing/${queryId}`);
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Failed to save reviewed description.");
    } finally {
      setBusy(false);
    }
  };

  const handleSkipUncorrected = async () => {
    if (!queryId) return;
    setBusy(true);
    setError(null);
    try {
      await omnimedApi.reviewImage(queryId, { action: "skip_uncorrected" });
      navigate(`/processing/${queryId}`);
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Failed to continue with uncorrected description.");
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteImage = async () => {
    if (!queryId) return;
    setBusy(true);
    try {
      await omnimedApi.deleteImage(queryId);
      navigate(`/processing/${queryId}`);
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Failed to delete image.");
    } finally {
      setBusy(false);
    }
  };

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
          Please sign in to review your uploaded image.
        </p>
        <div style={{ marginTop: "0.5rem" }}>
          <button type="button" className="btn btn-primary" onClick={onOpenAuth}>
            Sign in / Create Account
          </button>
        </div>
      </div>
    );
  }

  if (error && !data) {
    return <div className="alert alert-danger">{error}</div>;
  }
  if (!data || !data.image) {
    return <div className="card">Loading uploaded image for review...</div>;
  }

  return (
    <div style={{ maxWidth: "960px", margin: "0 auto" }} className="stack-md">
      <div>
        <h1>Review & Correct Image Description</h1>
        <p className="text-secondary" style={{ margin: 0 }}>
          Reviewing the automated visual description before retrieval significantly improves safety and relevance (see Evaluation Dashboard).
        </p>
      </div>

      <div className="alert alert-warn">
        <AlertTriangle size={20} style={{ flexShrink: 0, marginTop: "2px" }} />
        <div>
          <strong>Image Interpretation Limitation:</strong> {data.image.warning} All image-derived content is tagged as{" "}
          <strong>uncertain</strong> and is never used to diagnose a disease alone.
        </div>
      </div>

      {error && <div className="alert alert-danger">{error}</div>}

      <div className="grid-2">
        <div className="card stack-sm">
          <h3 style={{ margin: 0 }}>Uploaded Image Preview</h3>
          <div style={{ background: "#edf2f4", borderRadius: "10px", overflow: "hidden", textAlign: "center", padding: "0.75rem" }}>
            <AuthImage
              src={data.image.preview_url}
              alt="User-uploaded image for visual description review"
              style={{ maxWidth: "100%", maxHeight: "320px", borderRadius: "6px", objectFit: "contain" }}
            />
          </div>
          <div className="text-xs text-muted mono">
            MIME: {data.image.mime_type} · Size: {(data.image.size_bytes / 1024).toFixed(1)} KB · Consent recorded: Yes
          </div>
          <div className="text-xs text-secondary">{data.image.uncertainty_note}</div>
          <button type="button" className="btn btn-danger btn-sm" onClick={handleDeleteImage} disabled={busy}>
            <Trash2 size={14} /> Delete Image & Continue Text-Only
          </button>
        </div>

        <div className="card stack-md">
          <div>
            <div className="field-label">Your original question</div>
            <div className="card-subtle text-sm">{data.original_text}</div>
          </div>

          <div>
            <div className="field-label">Automated cautious description (uncorrected VLM)</div>
            <div className="card-subtle text-sm text-secondary">{data.image.generated_description}</div>
          </div>

          <div>
            <label className="field-label" htmlFor="corrected-desc">
              Editable corrected description (used for retrieval)
            </label>
            <textarea
              id="corrected-desc"
              className="textarea"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              maxLength={1500}
              placeholder="Describe visible features cautiously (location, color, scaling, border, itch/pain, duration)..."
            />
            <div className="text-xs text-muted" style={{ marginTop: "0.3rem" }}>
              Example: “Ring-shaped scaly itchy patch with raised border on upper arm for 5 days, no oozing or fever.”
            </div>
          </div>

          <div className="row-between">
            <button type="button" className="btn btn-secondary" onClick={handleSkipUncorrected} disabled={busy}>
              Continue Uncorrected <ArrowRight size={15} />
            </button>
            <button type="button" className="btn btn-primary" onClick={handleConfirm} disabled={busy}>
              <CheckCircle2 size={16} /> Confirm Description & Run Pipeline
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
