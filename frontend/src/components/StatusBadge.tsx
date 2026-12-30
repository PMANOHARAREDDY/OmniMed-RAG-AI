import React from "react";
import {
  AlertTriangle,
  Ban,
  CheckCircle2,
  HelpCircle,
  ShieldAlert,
  XCircle,
} from "lucide-react";

interface Props {
  status: string;
}

export const StatusBadge: React.FC<Props> = ({ status }) => {
  const s = status.trim();
  const low = s.toLowerCase();

  if (low === "emergency escalation" || low === "escalated") {
    return (
      <span className="badge badge-emergency" role="status">
        <AlertTriangle size={13} /> {s}
      </span>
    );
  }
  if (low === "supported" || low === "consistent") {
    return (
      <span className="badge badge-supported" role="status">
        <CheckCircle2 size={13} /> {s}
      </span>
    );
  }
  if (low === "partially supported" || low === "revised" || low === "insufficient_evidence") {
    return (
      <span className="badge badge-partially" role="status">
        <ShieldAlert size={13} /> {s}
      </span>
    );
  }
  if (low === "contradicted" || low === "conflicting") {
    return (
      <span className="badge badge-contradicted" role="status">
        <XCircle size={13} /> {s}
      </span>
    );
  }
  if (low === "abstained") {
    return (
      <span className="badge badge-abstained" role="status">
        <Ban size={13} /> {s}
      </span>
    );
  }
  return (
    <span className="badge badge-unresolved" role="status">
      <HelpCircle size={13} /> {s}
    </span>
  );
};
