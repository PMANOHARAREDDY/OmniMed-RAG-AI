import React from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  BarChart3,
  FileSearch,
  Image as ImageIcon,
  Languages,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { isAdminRole } from "../components/Layout";
import type { User } from "../types/api";

interface Props {
  user: User | null;
}

export const HomePage: React.FC<Props> = ({ user }) => {
  const isAdmin = isAdminRole(user);

  return (
    <div className="stack-lg">
      <section className="hero-section">
        <h1 className="hero-title">Reliable Preliminary Health Guidance, Backed by Cited Sources</h1>
        <p className="hero-subtitle">
          Ask a everyday health question in English or Kannada and get cautious, source-cited information—with immediate emergency screening and optional image description review.
        </p>

        <div className="alert alert-warn" style={{ marginBottom: "1.5rem" }}>
          <ShieldAlert size={20} style={{ flexShrink: 0, marginTop: "2px" }} />
          <div>
            <strong>Not a Medical Diagnosis:</strong> OmniMed-RAG provides preliminary health information only. It does <strong>not</strong> diagnose conditions, prescribe treatment, or replace a doctor. For emergencies, call local emergency services immediately.
          </div>
        </div>

        <div className="row-gap">
          <Link to="/ask" className="btn btn-primary btn-lg">
            Start a Health Question <ArrowRight size={18} />
          </Link>
          {isAdmin && (
            <>
              <Link to="/evaluation" className="btn btn-secondary btn-lg">
                <BarChart3 size={18} /> Admin Analytics
              </Link>
              <Link to="/audit" className="btn btn-secondary btn-lg">
                <FileSearch size={18} /> Audit Log
              </Link>
            </>
          )}
        </div>
      </section>

      <section className="grid-3">
        <div className="card stack-sm">
          <div className="row-gap">
            <Languages size={20} color="#0e5a6b" />
            <h3 style={{ margin: 0, fontSize: "1.05rem" }}>Ask in Your Language</h3>
          </div>
          <p className="text-sm text-secondary" style={{ margin: 0 }}>
            Type naturally in English, Kannada (ಕನ್ನಡ), or mixed Kannada–English text.
          </p>
        </div>

        <div className="card stack-sm">
          <div className="row-gap">
            <ImageIcon size={20} color="#0e5a6b" />
            <h3 style={{ margin: 0, fontSize: "1.05rem" }}>Optional Photo Review</h3>
          </div>
          <p className="text-sm text-secondary" style={{ margin: 0 }}>
            Attach a photo only with your consent. Review or edit the automated description before submission, or delete it at any time.
          </p>
        </div>

        <div className="card stack-sm">
          <div className="row-gap">
            <ShieldCheck size={20} color="#0f6239" />
            <h3 style={{ margin: 0, fontSize: "1.05rem" }}>Safety First</h3>
          </div>
          <p className="text-sm text-secondary" style={{ margin: 0 }}>
            Urgent warning signs escalate immediately. Every response cites retrieved health references and clearly declines to guess when unsure.
          </p>
        </div>
      </section>
    </div>
  );
};
