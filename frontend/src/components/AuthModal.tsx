import React, { useState } from "react";
import { X, Lock } from "lucide-react";
import { omnimedApi } from "../services/api";
import type { User } from "../types/api";

interface Props {
  open: boolean;
  onClose: () => void;
  onAuthenticated: (user: User) => void;
}

export const AuthModal: React.FC<Props> = ({ open, onClose, onAuthenticated }) => {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  if (!open) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res =
        mode === "login"
          ? await omnimedApi.login(email, password)
          : await omnimedApi.register(name, email, password);
      onAuthenticated(res.user);
      onClose();
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Authentication failed. Please check your credentials.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="auth-modal-title">
      <div className="modal-panel">
        <div className="row-between" style={{ marginBottom: "1rem" }}>
          <h3 id="auth-modal-title" style={{ display: "flex", alignItems: "center", gap: "0.45rem", margin: 0 }}>
            <Lock size={18} color="#0e5a6b" />
            {mode === "login" ? "Sign in to OmniMed-RAG" : "Create Account"}
          </h3>
          <button type="button" className="btn btn-secondary btn-sm" onClick={onClose} aria-label="Close">
            <X size={16} />
          </button>
        </div>

        <p className="text-sm text-secondary" style={{ marginTop: 0 }}>
          Sign in to keep your health questions private. Admins and researchers also unlock Analytics and Audit Logs.
        </p>

        {error && (
          <div className="alert alert-danger" style={{ marginBottom: "0.85rem", fontSize: "0.85rem" }}>
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="stack-sm">
          {mode === "register" && (
            <div>
              <label className="field-label" htmlFor="auth-name">Full name</label>
              <input id="auth-name" className="input" value={name} onChange={(e) => setName(e.target.value)} required />
            </div>
          )}
          <div>
            <label className="field-label" htmlFor="auth-email">Email address</label>
            <input id="auth-email" type="email" className="input" value={email} onChange={(e) => setEmail(e.target.value)} required />
          </div>
          <div>
            <label className="field-label" htmlFor="auth-password">Password</label>
            <input
              id="auth-password"
              type="password"
              className="input"
              minLength={mode === "register" ? 8 : 1}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </div>
          <button type="submit" className="btn btn-primary" style={{ width: "100%", marginTop: "0.5rem" }} disabled={loading}>
            {loading ? "Please wait..." : mode === "login" ? "Sign in" : "Register"}
          </button>
        </form>

        <div className="text-sm text-secondary" style={{ marginTop: "1rem", textAlign: "center" }}>
          {mode === "login" ? (
            <>
              Need an account?{" "}
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => { setMode("register"); setError(null); }}>
                Register
              </button>
            </>
          ) : (
            <>
              Already registered?{" "}
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => { setMode("login"); setError(null); }}>
                Sign in
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
};
