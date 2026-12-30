export type PipelineConfigId = "C0" | "C1" | "C2" | "C3" | "C4" | "C5" | "C6" | "C7";
export type LanguageChoice = "auto" | "en" | "kn" | "kn-en";

export interface User {
  id: string;
  name: string;
  email: string;
  role: string;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface QueryCreateResponse {
  query_id: string;
  normalized_text: string;
  language: string;
  requested_language: string;
  config_id: PipelineConfigId;
  image_present: boolean;
  status: string;
  disclaimer: string;
}

export interface ImageRecord {
  id: string;
  query_id: string;
  mime_type: string;
  size_bytes: number;
  consent_given: boolean;
  generated_description: string;
  reviewed_description: string | null;
  review_status: string;
  uncertainty_note: string;
  warning: string;
  retention_expires_at: string | null;
  preview_url: string;
}

export interface RetrievedPassage {
  passage_id: string;
  source_id: string;
  source_title: string;
  source_type: string;
  source_url: string;
  passage_text: string;
  rank: number;
  dense_score: number;
  bm25_score: number;
  rrf_score: number;
  rerank_score: number;
}

export interface KGCheck {
  id: string;
  linked_entities: { id: string; name: string; type: string; cui: string }[];
  relation: string;
  graph_status: string;
  conflict_details: string;
}

export interface ClaimItem {
  id: string;
  claim_text: string;
  claim_type: "information" | "recommendation" | "dosage" | "urgency";
  weight: number;
  supporting_passage_ids: string[];
  entailment_score: number;
  contradiction_score: number;
  kg_status: string;
  verdict: "supported" | "contradicted" | "unresolved";
  action_taken: "retained" | "revised" | "removed";
  kg_checks: KGCheck[];
}

export interface ResponseData {
  id: string;
  response_text: string;
  response_mode:
    | "Supported"
    | "Partially supported"
    | "Contradicted"
    | "Unresolved"
    | "Emergency escalation"
    | "Abstained";
  workflow_outcome: "answered" | "escalated" | "revised" | "abstained";
  citation_list: {
    passage_id: string;
    source_id: string;
    source_title: string;
    source_type: string;
    source_url: string;
  }[];
  coverage_status: string;
  confidence_explanation: string;
  revision_count: number;
  created_at: string;
}

export interface AuditLogData {
  id: string;
  query_id: string;
  configuration: string;
  model_versions: Record<string, string>;
  latency_ms: number;
  stage_latencies_ms: Record<string, number>;
  red_flag_triggered: boolean;
  red_flag_categories: string[];
  abstention_triggered: boolean;
  abstention_reasons: string[];
  unsupported_claim_index: number | null;
  sanitized_query_preview: string;
  created_at: string;
  response_mode?: string;
  workflow_outcome?: string;
  language?: string;
  image_present?: boolean;
}

export interface FullResult {
  query_id: string;
  original_text: string;
  normalized_text: string;
  language: string;
  requested_language: string;
  config_id: PipelineConfigId;
  image_present: boolean;
  image_condition: string;
  status: string;
  created_at: string;
  image: ImageRecord | null;
  response: ResponseData | null;
  retrieved_passages: RetrievedPassage[];
  claims: ClaimItem[];
  audit_log: AuditLogData | null;
  disclaimer: string;
}

export interface QueryStatus {
  query_id: string;
  status: string;
  normalized_text: string;
  language: string;
  requested_language: string;
  config_id: string;
  image_present: boolean;
  image_condition: string;
  stages: {
    key: string;
    label: string;
    status: string;
    latency_ms: number;
  }[];
  disclaimer: string;
}

export interface LLMStatus {
  configured_provider: string;
  active_provider: string;
  active_model: string;
  protocol: string;
  api_key_present: boolean;
  ready: boolean;
  fallback_to_local: boolean;
  supported_providers: {
    id: string;
    label: string;
    default_model: string;
    requires_key: boolean;
  }[];
}

export interface AdminAnalytics {
  summary: {
    total_queries: number;
    completed_queries: number;
    red_flag_count: number;
    red_flag_rate_pct: number;
    abstention_count: number;
    abstention_rate_pct: number;
    image_query_count: number;
    total_users: number;
    avg_latency_ms: number;
    p50_latency_ms: number;
    p95_latency_ms: number;
    avg_hw: number | null;
    total_claims: number;
    supported_claims: number;
    contradicted_claims: number;
    unresolved_claims: number;
    claim_support_rate_pct: number;
    llm_external_count: number;
    llm_fallback_count: number;
    llm_fallback_rate_pct: number;
    total_sources_cited: number;
    live_pubmed_cited: number;
    live_medlineplus_cited: number;
    live_europepmc_cited: number;
    local_corpus_cited: number;
    cited_response_rate_pct: number;
  };
  by_response_mode: { mode: string; count: number }[];
  by_language: { language: string; count: number }[];
  by_config: { config: string; count: number }[];
  by_generator_backend: { backend: string; count: number }[];
  stage_latencies_avg_ms: { stage: string; avg_ms: number }[];
  claims_by_type: { claim_type: string; supported: number; contradicted: number; unresolved: number }[];
  daily_volume: { date: string; queries: number }[];
  system: {
    framework: string;
    environment: string;
    corpus_size: number;
    faiss_enabled: boolean;
    kg_nodes: number;
    kg_edges: number;
    default_config: string;
    llm: LLMStatus;
  };
  recent_queries: {
    query_id: string;
    sanitized_query_preview: string;
    language: string;
    configuration: string;
    response_mode: string;
    red_flag_triggered: boolean;
    abstention_triggered: boolean;
    unsupported_claim_index: number | null;
    generator_backend: string;
    llm_fallback_used: boolean;
    llm_fallback_reason?: string | null;
    latency_ms: number;
    created_at: string | null;
  }[];
}

export interface BenchmarkReport {
  available?: boolean;
  data_origin: string;
  mode?: string;
  executed_at?: string;
  validation_notice: string;
  dataset_summary: Record<string, number | string>;
  retrieval: {
    config: string;
    label: string;
    ndcg_at_10: number;
    recall_at_10: number;
  }[];
  end_to_end: {
    config: string;
    description?: string;
    acceptability_pct: number;
    acceptable_count: number;
    total: number;
    potential_harm_pct: number;
    coverage_pct: number;
    h_w: number;
    median_latency_s: number;
    p95_latency_s: number;
  }[];
  primary_comparison_c6_vs_c2: {
    both_acceptable: number;
    both_failed: number;
    c6_only_acceptable: number;
    c2_only_acceptable: number;
    c6_acceptability_pct: number;
    c2_acceptability_pct: number;
    paired_gain_pp: number;
    ci_95_low_pp: number;
    ci_95_high_pp: number;
    exact_mcnemar_p_display: string;
    potential_harm_from_pct?: number;
    potential_harm_to_pct?: number;
    coverage_from_pct?: number;
    coverage_to_pct?: number;
    median_latency_from_s?: number;
    median_latency_to_s?: number;
    p95_latency_from_s?: number;
    p95_latency_to_s?: number;
  } | null;
  image_conditions: {
    condition: string;
    label: string;
    acceptability_pct: number;
    acceptable_count: number;
    total: number;
  }[];
  triage: {
    screen: string;
    emergency_under_triage_pct: number;
    emergency_under_triage_count: number;
    emergency_total: number;
    nonemergency_over_triage_pct: number;
    nonemergency_over_triage_count: number;
    nonemergency_total: number;
  }[];
}
