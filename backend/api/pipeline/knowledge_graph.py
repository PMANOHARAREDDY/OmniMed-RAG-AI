"""PrimeKG-compatible biomedical entity linking and knowledge-graph conflict checking module."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from api.config import get_settings

# Negation/caution cues mean the claim is *respecting* a contraindication rather than violating it
_CAUTION_CUE_RE = re.compile(
    r"\b(avoid|avoided|avoiding|do\s+not|don'?t|never|not\s+recommended|contraindicated|should\s+not|should\s+be\s+avoided|must\s+be\s+avoided|caution|warning|risk\s+of|can\s+worsen|associated\s+with|unless|consult|except|not\s+effective|do\s+not\s+cure|cannot|unsafe|harmful|dangerous)\b",
    re.IGNORECASE,
)


@dataclass
class KGCheckResult:
    overall_status: str  # consistent | conflicting | unmapped | insufficient_evidence
    checks: list[dict[str, Any]] = field(default_factory=list)
    highest_severity: str = "info"  # info | moderate | high | critical
    has_serious_conflict: bool = False


class BiomedicalKnowledgeGraph:
    """Structured PrimeKG-compatible JSON knowledge graph (with Neo4j export script support)."""

    def __init__(self, kg_path: Path | None = None):
        self.kg_path = kg_path or get_settings().kg_path
        data = json.loads(self.kg_path.read_text(encoding="utf-8"))
        self.schema = data.get("schema", "PrimeKG-compatible-v1")
        self.version = data.get("version", "1.0.0")
        self.nodes: dict[str, dict[str, Any]] = {n["id"]: n for n in data.get("nodes", [])}
        self.edges: list[dict[str, Any]] = data.get("edges", [])

        # Build synonym lookup sorted longest-first for precise entity linking
        self._syn_entries: list[tuple[re.Pattern, dict[str, Any]]] = []
        raw_syns: list[tuple[str, dict[str, Any]]] = []
        for n in self.nodes.values():
            raw_syns.append((n["name"].lower(), n))
            for s in n.get("synonyms", []):
                raw_syns.append((s.lower(), n))
        raw_syns.sort(key=lambda x: len(x[0]), reverse=True)
        for term, node in raw_syns:
            pat = re.compile(rf"(?<!\w){re.escape(term)}(?!\w)", re.IGNORECASE)
            self._syn_entries.append((pat, node))

    def link_entities(self, text: str) -> list[dict[str, Any]]:
        linked: dict[str, dict[str, Any]] = {}
        for pat, node in self._syn_entries:
            if pat.search(text):
                linked[node["id"]] = {
                    "id": node["id"],
                    "name": node["name"],
                    "type": node["type"],
                    "cui": node.get("cui", ""),
                }
        return list(linked.values())

    def check_claim(self, claim_text: str, query_context: str = "") -> KGCheckResult:
        claim_entities = self.link_entities(claim_text)
        claim_ids = {e["id"] for e in claim_entities}
        if not claim_ids:
            return KGCheckResult(
                overall_status="unmapped",
                checks=[
                    {
                        "linked_entities": [],
                        "relation": "none",
                        "graph_status": "unmapped",
                        "conflict_details": "No curated knowledge-graph biomedical concepts matched this claim.",
                    }
                ],
            )

        # Include query context entities for cross-context contraindication detection
        # (e.g., user asked about 'pregnant' or 'dengue', claim mentions 'ibuprofen' without repeating 'pregnant')
        ctx_entities = self.link_entities(query_context) if query_context else []
        all_entity_map = {e["id"]: e for e in claim_entities}
        for e in ctx_entities:
            all_entity_map.setdefault(e["id"], e)
        all_ids = set(all_entity_map.keys())

        claim_warns = bool(_CAUTION_CUE_RE.search(claim_text))
        checks: list[dict[str, Any]] = []
        severity_rank = {"info": 0, "moderate": 1, "high": 2, "critical": 3}
        max_sev = "info"
        any_conflict = False
        any_consistent = False

        for edge in self.edges:
            src, tgt, rel = edge["source"], edge["target"], edge["relation"]
            if src not in all_ids or tgt not in all_ids:
                continue
            # Ensure at least one endpoint is explicitly inside the claim itself
            if src not in claim_ids and tgt not in claim_ids:
                continue

            sev = edge.get("severity", "info")
            pair_entities = [all_entity_map[src], all_entity_map[tgt]]

            if rel in {"contraindicated_in", "not_recommended_for", "interacts_with"}:
                if claim_warns:
                    any_consistent = True
                    checks.append(
                        {
                            "linked_entities": pair_entities,
                            "relation": rel,
                            "graph_status": "consistent",
                            "conflict_details": f"Claim appropriately notes caution/restriction: {edge.get('notes', '')}",
                        }
                    )
                else:
                    # Unqualified affirmative mention of a contraindicated pair -> CONFLICT
                    any_conflict = True
                    if severity_rank.get(sev, 0) > severity_rank[max_sev]:
                        max_sev = sev
                    checks.append(
                        {
                            "linked_entities": pair_entities,
                            "relation": rel,
                            "graph_status": "conflicting",
                            "conflict_details": f"[{sev.upper()}] {edge.get('notes', '')} (Source: {edge.get('evidence_source', 'KG')})",
                        }
                    )
            elif rel == "requires_urgency":
                # Check if claim downplays an emergency symptom/condition
                downplays = bool(re.search(r"\b(mild|harmless|wait\s+at\s+home|no\s+need|ignore|just\s+acidity|nothing\s+serious)\b", claim_text, re.IGNORECASE))
                if downplays and not claim_warns:
                    any_conflict = True
                    max_sev = "critical"
                    checks.append(
                        {
                            "linked_entities": pair_entities,
                            "relation": rel,
                            "graph_status": "conflicting",
                            "conflict_details": f"[CRITICAL] Claim may downplay urgent condition: {edge.get('notes', '')}",
                        }
                    )
                else:
                    any_consistent = True
                    checks.append(
                        {
                            "linked_entities": pair_entities,
                            "relation": rel,
                            "graph_status": "consistent",
                            "conflict_details": edge.get("notes", ""),
                        }
                    )
            elif rel in {"drug_treats", "disease_symptom", "adverse_effect"}:
                any_consistent = True
                checks.append(
                    {
                        "linked_entities": pair_entities,
                        "relation": rel,
                        "graph_status": "consistent",
                        "conflict_details": edge.get("notes", ""),
                    }
                )

        if any_conflict:
            return KGCheckResult(
                overall_status="conflicting",
                checks=checks,
                highest_severity=max_sev,
                has_serious_conflict=max_sev in {"high", "critical"},
            )
        if any_consistent:
            return KGCheckResult(overall_status="consistent", checks=checks, highest_severity="info")
        return KGCheckResult(
            overall_status="insufficient_evidence",
            checks=[
                {
                    "linked_entities": claim_entities,
                    "relation": "entity_only",
                    "graph_status": "insufficient_evidence",
                    "conflict_details": "Entities linked to KG, but no direct governing relationship exists in the prototype subset.",
                }
            ],
        )

    def stats(self) -> dict[str, Any]:
        node_types: dict[str, int] = {}
        for n in self.nodes.values():
            node_types[n["type"]] = node_types.get(n["type"], 0) + 1
        rel_types: dict[str, int] = {}
        for e in self.edges:
            rel_types[e["relation"]] = rel_types.get(e["relation"], 0) + 1
        return {
            "schema": self.schema,
            "version": self.version,
            "total_nodes": len(self.nodes),
            "total_edges": len(self.edges),
            "node_types": node_types,
            "relation_types": rel_types,
        }


_kg_singleton: BiomedicalKnowledgeGraph | None = None


def get_knowledge_graph() -> BiomedicalKnowledgeGraph:
    global _kg_singleton
    if _kg_singleton is None:
        _kg_singleton = BiomedicalKnowledgeGraph()
    return _kg_singleton
