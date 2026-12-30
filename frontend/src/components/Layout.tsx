import React from "react";
import { NavLink, Link } from "react-router-dom";
import { ShieldAlert, Stethoscope, User as UserIcon, LogOut } from "lucide-react";
import type { User } from "../types/api";

interface Props {
  children: React.ReactNode;
  user: User | null;
  onOpenAuth: () => void;
  onLogout: () => void;
}

export const isAdminRole = (user: User | null): boolean =>
  Boolean(user && (user.role === "admin" || user.role === "researcher"));

export const Layout: React.FC<Props> = ({ children, user, onOpenAuth, onLogout }) => {
  const isAdmin = isAdminRole(user);

  return (
    <div>
      {/* Persistent medical safety disclaimer banner required on EVERY user-facing page */}
      <div className="safety-banner" role="region" aria-label="Medical safety disclaimer">
        <div className="safety-banner-inner">
          <ShieldAlert size={17} color="#ffd66b" style={{ flexShrink: 0 }} />
          <div>
            <strong>Preliminary Health Information Only:</strong>{" "}
            OmniMed-RAG does <em>not</em> diagnose patients, prescribe treatment, or replace licensed medical professionals.
            For possible medical emergencies, contact local emergency services immediately (112 / 108 in India, 911 in US/Canada, 999 in UK).
          </div>
        </div>
      </div>

      <header className="site-header">
        <div className="header-inner">
          <Link to="/" className="brand-mark">
            <span className="brand-icon" aria-hidden="true">
              <Stethoscope size={20} />
            </span>
            <span>
              OmniMed-RAG
              <span className="brand-sub">{isAdmin ? "Admin Console" : "Health Information"}</span>
            </span>
          </Link>

          <nav className="nav-links" aria-label="Primary navigation">
            <NavLink to="/" end className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
              Home
            </NavLink>
            <NavLink to="/ask" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
              Ask Question
            </NavLink>

            {isAdmin && (
              <>
                <NavLink to="/audit" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
                  Audit Log
                </NavLink>
                <NavLink to="/evaluation" className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
                  Analytics
                </NavLink>
              </>
            )}

            {user ? (
              <div className="row-gap" style={{ marginLeft: "0.4rem" }}>
                <span className="badge badge-info">
                  <UserIcon size={12} /> {user.name}
                  {isAdmin ? ` (${user.role})` : ""}
                </span>
                <button type="button" className="btn btn-secondary btn-sm" onClick={onLogout} title="Sign out">
                  <LogOut size={13} /> Sign out
                </button>
              </div>
            ) : (
              <button type="button" className="btn btn-secondary btn-sm" onClick={onOpenAuth} style={{ marginLeft: "0.4rem" }}>
                <UserIcon size={13} /> Sign in
              </button>
            )}
          </nav>
        </div>
      </header>

      <main className="main-container">{children}</main>

      <footer className="site-footer">
        <div className="footer-inner">
          <div>
            <strong>OmniMed-RAG</strong> — Preliminary consumer-health information assistant.
          </div>
          <div>
            Not clinically validated · No diagnosis or prescriptions · Consult a licensed professional.
          </div>
        </div>
      </footer>
    </div>
  );
};
