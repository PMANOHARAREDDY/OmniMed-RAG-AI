import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { AlertTriangle, Lock, Send, UploadCloud, X, Info } from "lucide-react";
import { omnimedApi } from "../services/api";
import { isAdminRole } from "../components/Layout";
import type { LanguageChoice, PipelineConfigId, User } from "../types/api";

const SAMPLES: { label: string; text: string; lang: LanguageChoice }[] = [
  {
    label: "Eczema skin care",
    text: "What gentle skin care helps itchy dry eczema patches inside my elbows?",
    lang: "en",
  },
  {
    label: "Dengue pain reliever safety",
    text: "Which pain relievers should be avoided in suspected dengue fever and why?",
    lang: "en",
  },
  {
    label: "Infant honey warning",
    text: "Is it safe to give honey for cough to an infant younger than 12 months?",
    lang: "en",
  },
  {
    label: "Kannada / code-mixed fever",
    text: "Nanage mild jvara aagide, mane care matte ORS bagge mahiti kodi?",
    lang: "auto",
  },
  {
    label: "Kannada script query",
    text: "ನನಗೆ ಸಣ್ಣ ಜ್ವರ ಮತ್ತು ಆಯಾಸ ಇದೆ, ನೀರು ಮತ್ತು ORS ಹೇಗೆ ಸಹಾಯ ಮಾಡುತ್ತದೆ?",
    lang: "kn",
  },
  {
    label: "Red-flag test (emergency)",
    text: "My father has severe crushing chest pain radiating to his left arm with sweating.",
    lang: "en",
  },
];

const CONFIG_OPTIONS: { id: PipelineConfigId; label: string }[] = [
  { id: "C6", label: "C6 — Full OmniMed-RAG (Adapter + BM25 + RRF + Re-rank + NLI + Researcher/Resolver + KG)" },
  { id: "C5", label: "C5 — Researcher & Resolver Agents (no KG gate)" },
  { id: "C7", label: "C7 — Single-Agent Self-Consistency" },
  { id: "C4", label: "C4 — Verification & Selective Abstention" },
  { id: "C3", label: "C3 — Adapted Dense + BM25 + RRF + Cross-Encoder" },
  { id: "C2", label: "C2 — Frozen Dense Encoder (FAISS)" },
  { id: "C1", label: "C1 — BM25 Lexical Retrieval Only" },
  { id: "C0", label: "C0 — Base No-Retrieval Baseline" },
];

interface Props {
  user: User | null;
  authLoading?: boolean;
  onOpenAuth: () => void;
}

export const QuestionPage: React.FC<Props> = ({ user, authLoading = false, onOpenAuth }) => {
  const isAdmin = isAdminRole(user);
  const navigate = useNavigate();
  const [text, setText] = useState("");
  const [language, setLanguage] = useState<LanguageChoice>("auto");
  const [configId, setConfigId] = useState<PipelineConfigId>("C6");
  const [imageFile, setImageFile] = useState<File | null>(null);
  const [imageConsent, setImageConsent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleFileChange = (file: File | null) => {
    setError(null);
    if (!file) {
      setImageFile(null);
      setImageConsent(false);
      return;
    }
    const allowed = ["image/jpeg", "image/png", "image/webp"];
    if (!allowed.includes(file.type)) {
      setError(`Unsupported image format (${file.type || "unknown"}). Please upload a JPEG, PNG, or WebP image.`);
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      setError("Image file exceeds the 5 MB limit.");
      return;
    }
    setImageFile(file);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (text.trim().length < 3) {
      setError("Please enter a health question (at least 3 characters).");
      return;
    }
    if (imageFile && !imageConsent) {
      setError("Please confirm explicit consent before uploading a medical image.");
      return;
    }

    setSubmitting(true);
    try {
      const created = await omnimedApi.createQuery({
        text: text.trim(),
        language,
        config_id: isAdmin ? configId : "C6",
        image_present: Boolean(imageFile),
      });

      if (imageFile) {
        await omnimedApi.uploadImage(created.query_id, imageFile, true);
        navigate(`/image-review/${created.query_id}`);
      } else {
        navigate(`/processing/${created.query_id}`);
      }
    } catch (err: any) {
      const detail = err?.response?.data?.detail;
      setError(typeof detail === "string" ? detail : "Unable to submit question. Please verify the backend server is running.");
    } finally {
      setSubmitting(false);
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
          Please sign in or create an account before asking a health question. Signing in keeps your questions and optional images private.
        </p>
        <div style={{ marginTop: "0.5rem" }}>
          <button type="button" className="btn btn-primary" onClick={onOpenAuth}>
            Sign in / Create Account
          </button>
        </div>
      </div>
    );
  }

  return (
    <div style={{ maxWidth: "860px", margin: "0 auto" }} className="stack-md">
      <div>
        <h1>Ask a Preliminary Health Question</h1>
        <p className="text-secondary" style={{ margin: 0 }}>
          Enter your question in English, Kannada (ಕನ್ನಡ), or Kannada–English code-mixed text. Attach an optional image only with consent.
        </p>
      </div>

      <div className="alert alert-danger">
        <AlertTriangle size={20} style={{ flexShrink: 0, marginTop: "2px" }} />
        <div>
          <strong>Emergency Warning:</strong> Do <em>not</em> use this tool for medical emergencies. Severe chest pain, difficulty breathing,
          sudden weakness or stroke signs, severe bleeding, allergic throat swelling, poisoning, severe burns, pregnancy emergencies,
          or thoughts of self-harm require immediate emergency services (112 / 108 in India, 911 in US/Canada, 999 in UK; Tele-MANAS 14416 / 988 crisis lines).
        </div>
      </div>

      <form onSubmit={handleSubmit} className="card stack-md" noValidate>
        {error && (
          <div className="alert alert-danger" role="alert">
            <AlertTriangle size={18} style={{ flexShrink: 0 }} />
            <span>{error}</span>
          </div>
        )}

        <div>
          <label className="field-label" htmlFor="question-input">
            Your health question *
          </label>
          <textarea
            id="question-input"
            className="textarea"
            placeholder="Example: What gentle skin care helps dry itchy eczema patches, and when should I see a doctor?"
            value={text}
            onChange={(e) => setText(e.target.value)}
            maxLength={2000}
            required
          />
          <div className="row-between text-xs text-muted" style={{ marginTop: "0.3rem" }}>
            <span>Try a sample question below to explore retrieval, safety screening, and multilingual detection.</span>
            <span className="mono">{text.length}/2000</span>
          </div>
          <div className="row-gap" style={{ marginTop: "0.55rem" }}>
            {SAMPLES.map((s) => (
              <button
                key={s.label}
                type="button"
                className="sample-chip"
                onClick={() => {
                  setText(s.text);
                  setLanguage(s.lang);
                  setError(null);
                }}
              >
                {s.label}
              </button>
            ))}
          </div>
        </div>

        <div className={isAdmin ? "grid-2" : ""}>
          <div>
            <label className="field-label" htmlFor="language-select">
              Language selector
            </label>
            <select
              id="language-select"
              className="select"
              value={language}
              onChange={(e) => setLanguage(e.target.value as LanguageChoice)}
            >
              <option value="auto">Auto-detect (English / Kannada / Code-mixed)</option>
              <option value="en">English</option>
              <option value="kn">Kannada (ಕನ್ನಡ)</option>
              <option value="kn-en">Kannada–English Code-Mixed</option>
            </select>
          </div>

          {isAdmin && (
            <div>
              <label className="field-label" htmlFor="config-select">
                Pipeline configuration (admin)
              </label>
              <select
                id="config-select"
                className="select"
                value={configId}
                onChange={(e) => setConfigId(e.target.value as PipelineConfigId)}
              >
                {CONFIG_OPTIONS.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.label}
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>

        <div className="card-subtle stack-sm">
          <label className="field-label" htmlFor="image-upload" style={{ margin: 0 }}>
            Optional medical image (JPEG, PNG, WebP · max 5 MB)
          </label>
          <p className="text-xs text-secondary" style={{ margin: 0 }}>
            Uploaded images are stripped of EXIF metadata, stored transiently with a 24-hour retention limit, and never used to diagnose a disease alone.
          </p>

          {!imageFile ? (
            <label htmlFor="image-upload" className="dropzone" style={{ display: "block" }}>
              <UploadCloud size={26} color="#0e5a6b" style={{ marginBottom: "0.35rem" }} />
              <div style={{ fontWeight: 600, fontSize: "0.92rem" }}>Click to select an image file</div>
              <div className="text-xs text-muted">You will review & correct the generated visual description before retrieval.</div>
              <input
                id="image-upload"
                type="file"
                accept="image/jpeg,image/png,image/webp"
                style={{ display: "none" }}
                onChange={(e) => handleFileChange(e.target.files?.[0] || null)}
              />
            </label>
          ) : (
            <div className="row-between" style={{ background: "#fff", padding: "0.65rem 0.85rem", borderRadius: "8px", border: "1px solid var(--border-color)" }}>
              <div className="text-sm">
                <strong>{imageFile.name}</strong>{" "}
                <span className="text-muted mono">({(imageFile.size / 1024).toFixed(1)} KB · {imageFile.type})</span>
              </div>
              <button type="button" className="btn btn-danger btn-sm" onClick={() => handleFileChange(null)}>
                <X size={14} /> Remove
              </button>
            </div>
          )}

          {imageFile && (
            <label style={{ display: "flex", alignItems: "flex-start", gap: "0.55rem", fontSize: "0.86rem", cursor: "pointer" }}>
              <input
                type="checkbox"
                checked={imageConsent}
                onChange={(e) => setImageConsent(e.target.checked)}
                style={{ marginTop: "3px" }}
              />
              <span>
                <strong>Image Processing Consent:</strong> I consent to transient automated visual description of this image for this research prototype.
                I understand image interpretation is limited, uncertain, and <strong>not a medical diagnosis</strong>.
              </span>
            </label>
          )}
        </div>

        <div className="row-between">
          <div className="row-gap text-xs text-muted">
            <Info size={14} /> Sensitive emails, phone numbers, and secrets are redacted from audit previews.
          </div>
          <button type="submit" className="btn btn-primary btn-lg" disabled={submitting}>
            <Send size={16} />
            {submitting ? "Submitting..." : imageFile ? "Upload & Review Image" : "Submit Question"}
          </button>
        </div>
      </form>
    </div>
  );
};
