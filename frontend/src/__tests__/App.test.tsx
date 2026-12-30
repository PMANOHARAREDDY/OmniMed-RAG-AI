import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { AppRoutes } from "../App";
import { omnimedApi } from "../services/api";

vi.mock("../services/api", async () => {
  const actual: any = await vi.importActual("../services/api");
  return {
    ...actual,
    omnimedApi: {
      ...actual.omnimedApi,
      me: vi.fn().mockRejectedValue(new Error("unauth")),
      createQuery: vi.fn().mockResolvedValue({
        query_id: "qry_test123",
        normalized_text: "mild eczema care",
        language: "en",
        requested_language: "auto",
        config_id: "C6",
        image_present: false,
        status: "ready_to_process",
        disclaimer: "preliminary only",
      }),
      processQuery: vi.fn().mockResolvedValue({}),
      getStatus: vi.fn().mockResolvedValue({
        query_id: "qry_test123",
        status: "completed",
        stages: [],
      }),
      getResult: vi.fn().mockResolvedValue({
        query_id: "qry_test123",
        original_text: "What helps mild eczema?",
        normalized_text: "What helps mild eczema?",
        language: "en",
        requested_language: "auto",
        config_id: "C6",
        image_present: false,
        image_condition: "text_only",
        status: "completed",
        created_at: "2026-01-01T00:00:00Z",
        image: null,
        response: {
          id: "rsp_1",
          response_text: "Gentle daily moisturizers help restore the skin barrier [P001].",
          response_mode: "Supported",
          workflow_outcome: "answered",
          citation_list: [{ passage_id: "P001", source_id: "MEDLINE-DERM-001", source_title: "MedlinePlus Eczema", source_type: "guideline", source_url: "https://medlineplus.gov/eczema.html" }],
          coverage_status: "substantive",
          confidence_explanation: "1/1 claims supported.",
          revision_count: 0,
          created_at: "2026-01-01T00:00:00Z",
        },
        retrieved_passages: [
          { passage_id: "P001", source_id: "MEDLINE-DERM-001", source_title: "MedlinePlus Eczema", source_type: "guideline", source_url: "https://medlineplus.gov/eczema.html", passage_text: "Gentle daily moisturizers help restore the skin barrier.", rank: 1, dense_score: 0.72, bm25_score: 8.4, rrf_score: 0.032, rerank_score: 0.88 },
        ],
        claims: [
          { id: "clm_1", claim_text: "Gentle daily moisturizers help restore the skin barrier.", claim_type: "recommendation", weight: 2, supporting_passage_ids: ["P001"], entailment_score: 0.91, contradiction_score: 0.04, kg_status: "consistent", verdict: "supported", action_taken: "retained", kg_checks: [] },
        ],
        audit_log: {
          id: "aud_1",
          query_id: "qry_test123",
          configuration: "C6",
          model_versions: { pipeline_version: "0.1.0" },
          latency_ms: 42.3,
          stage_latencies_ms: { normalization: 0.2, red_flag: 0.3, retrieval: 12.1 },
          red_flag_triggered: false,
          red_flag_categories: [],
          abstention_triggered: false,
          abstention_reasons: [],
          unsupported_claim_index: 0.0,
          sanitized_query_preview: "What helps mild eczema?",
          created_at: "2026-01-01T00:00:00Z",
        },
        disclaimer: "preliminary only",
      }),
      listAuditLogs: vi.fn().mockResolvedValue({ total: 0, items: [] }),
      getReferenceBenchmark: vi.fn().mockResolvedValue({
        data_origin: "reported_benchmark_reference",
        validation_notice: "Reference benchmark evaluation only.",
        dataset_summary: {},
        retrieval: [
          { config: "C1", label: "BM25 (C1)", ndcg_at_10: 0.584, recall_at_10: 0.692 },
          { config: "C2", label: "Frozen Dense (C2)", ndcg_at_10: 0.641, recall_at_10: 0.748 },
          { config: "C3", label: "Adapter + RRF + Re-rank (C3)", ndcg_at_10: 0.736, recall_at_10: 0.834 },
        ],
        end_to_end: [
          { config: "C6", acceptability_pct: 81.8, acceptable_count: 368, total: 450, potential_harm_pct: 3.6, coverage_pct: 93.1, h_w: 0.041, median_latency_s: 3.89, p95_latency_s: 6.12 },
        ],
        primary_comparison_c6_vs_c2: {
          both_acceptable: 287,
          both_failed: 66,
          c6_only_acceptable: 81,
          c2_only_acceptable: 16,
          c6_acceptability_pct: 81.8,
          c2_acceptability_pct: 67.3,
          paired_gain_pp: 14.4,
          ci_95_low_pp: 10.4,
          ci_95_high_pp: 18.4,
          exact_mcnemar_p_display: "< 0.001",
        },
        image_conditions: [{ condition: "reviewed_vlm", label: "Reviewed VLM", acceptability_pct: 78.0, acceptable_count: 117, total: 150 }],
        triage: [{ screen: "On", emergency_under_triage_pct: 2.5, emergency_under_triage_count: 1, emergency_total: 40, nonemergency_over_triage_pct: 13.8, nonemergency_over_triage_count: 11, nonemergency_total: 80 }],
      }),
      getAdminAnalytics: vi.fn().mockResolvedValue({
        summary: {
          total_queries: 10,
          completed_queries: 10,
          red_flag_count: 1,
          red_flag_rate_pct: 10.0,
          abstention_count: 1,
          abstention_rate_pct: 10.0,
          image_query_count: 2,
          total_users: 2,
          avg_latency_ms: 48.2,
          p50_latency_ms: 45.0,
          p95_latency_ms: 82.0,
          avg_hw: 0.05,
          total_claims: 20,
          supported_claims: 18,
          contradicted_claims: 0,
          unresolved_claims: 2,
          claim_support_rate_pct: 90.0,
          llm_external_count: 8,
          llm_fallback_count: 0,
          llm_fallback_rate_pct: 0.0,
          total_sources_cited: 16,
          live_pubmed_cited: 6,
          live_medlineplus_cited: 4,
          live_europepmc_cited: 4,
          local_corpus_cited: 2,
          cited_response_rate_pct: 100.0,
        },
        by_response_mode: [{ mode: "Supported", count: 8 }],
        by_language: [{ language: "en", count: 10 }],
        by_config: [{ config: "C6", count: 10 }],
        by_generator_backend: [{ backend: "gemini:gemini-flash-latest", count: 8 }],
        stage_latencies_avg_ms: [{ stage: "retrieval", avg_ms: 12.1 }],
        claims_by_type: [{ claim_type: "information", supported: 10, contradicted: 0, unresolved: 0 }],
        daily_volume: [{ date: "2026-12-20", queries: 10 }],
        system: { framework: "Django + DRF", environment: "development", corpus_size: 70, faiss_enabled: false, kg_nodes: 60, kg_edges: 46, default_config: "C6", llm: { configured_provider: "gemini", active_provider: "gemini", active_model: "gemini-flash-latest", protocol: "gemini", api_key_present: true, ready: true, fallback_to_local: true, supported_providers: [] } },
        recent_queries: [],
      }),
      getLatestLiveEvaluation: vi.fn().mockResolvedValue({ available: false }),
    },
  };
});

describe("OmniMed-RAG Frontend", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it("displays persistent medical safety disclaimer on Home page", () => {
    render(
      <MemoryRouter initialEntries={["/"]}>
        <AppRoutes />
      </MemoryRouter>
    );
    expect(screen.getByText(/Preliminary Health Information Only/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Start a Health Question/i })).toBeInTheDocument();
  });

  it("requires sign in on Question page when unauthenticated", () => {
    render(
      <MemoryRouter initialEntries={["/ask"]}>
        <AppRoutes />
      </MemoryRouter>
    );
    expect(screen.getByText(/Sign in Required/i)).toBeInTheDocument();
  });

  it("validates empty question submission on Question page when signed in", async () => {
    localStorage.setItem("omnimed_token", "fake-token");
    vi.mocked(omnimedApi.me).mockResolvedValueOnce({
      id: "usr_1",
      name: "Test User",
      email: "user@example.com",
      role: "user",
      created_at: "2026-01-01T00:00:00Z",
    });
    render(
      <MemoryRouter initialEntries={["/ask"]}>
        <AppRoutes />
      </MemoryRouter>
    );
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Submit Question/i })).toBeInTheDocument();
    });
    await userEvent.click(screen.getByRole("button", { name: /Submit Question/i }));
    expect(screen.getByRole("alert")).toHaveTextContent(/at least 3 characters/i);
  });

  it("submits valid question via API client when signed in", async () => {
    localStorage.setItem("omnimed_token", "fake-token");
    vi.mocked(omnimedApi.me).mockResolvedValueOnce({
      id: "usr_1",
      name: "Test User",
      email: "user@example.com",
      role: "user",
      created_at: "2026-01-01T00:00:00Z",
    });
    render(
      <MemoryRouter initialEntries={["/ask"]}>
        <AppRoutes />
      </MemoryRouter>
    );
    await waitFor(() => {
      expect(screen.getByLabelText(/Your health question/i)).toBeInTheDocument();
    });
    await userEvent.type(screen.getByLabelText(/Your health question/i), "What helps mild dry eczema?");
    await userEvent.click(screen.getByRole("button", { name: /Submit Question/i }));
    await waitFor(() => {
      expect(omnimedApi.createQuery).toHaveBeenCalled();
    });
  });

  it("renders simplified end-user Results page without internal ML clutter", async () => {
    localStorage.setItem("omnimed_token", "fake-token");
    vi.mocked(omnimedApi.me).mockResolvedValueOnce({
      id: "usr_1",
      name: "Test User",
      email: "user@example.com",
      role: "user",
      created_at: "2026-01-01T00:00:00Z",
    });
    render(
      <MemoryRouter initialEntries={["/results/qry_test123"]}>
        <AppRoutes />
      </MemoryRouter>
    );
    await waitFor(() => {
      expect(screen.getByText(/Health Guidance Result/i)).toBeInTheDocument();
    });
    expect(screen.getByText("MedlinePlus Eczema")).toBeInTheDocument();
    expect(screen.queryByText(/recommendation \(w=2\)/i)).not.toBeInTheDocument();
    expect(screen.getByText(/Preliminary Health Information Only/i)).toBeInTheDocument();
  });

  it("blocks analytics page behind Admin Access Required for non-admin users", async () => {
    render(
      <MemoryRouter initialEntries={["/evaluation"]}>
        <AppRoutes />
      </MemoryRouter>
    );
    await waitFor(() => {
      expect(screen.getByText(/Admin Access Required/i)).toBeInTheDocument();
    });
  });
});
