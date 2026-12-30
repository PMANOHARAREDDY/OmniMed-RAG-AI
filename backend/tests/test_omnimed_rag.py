"""Comprehensive test suite covering all 20 required OmniMed-RAG test cases plus security, auth, and multilingual checks."""
from __future__ import annotations

import io
from PIL import Image

from api.evaluation.metrics import exact_mcnemar_test, ndcg_at_k, recall_at_k, weighted_unsupported_claim_index
from api.pipeline.abstention import decide_abstention
from api.pipeline.claims import extract_atomic_claims
from api.pipeline.knowledge_graph import get_knowledge_graph
from api.pipeline.nli import get_nli_verifier
from api.pipeline.normalizer import normalize_query
from api.pipeline.orchestrator import run_pipeline_memory
from api.pipeline.red_flag import get_red_flag_screener
from api.pipeline.retrieval import get_retriever, reciprocal_rank_fusion
from api.security import sanitize_for_audit


def _make_png_bytes(color=(180, 90, 90), size=(120, 120)) -> bytes:
    img = Image.new("RGB", size, color=color)
    # Paint a darker/redder central patch to simulate a visual skin region
    for x in range(40, 80):
        for y in range(40, 80):
            img.putpixel((x, y), (220, 60, 60))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_user_headers(email: str = "user_test@omnimed.local") -> dict[str, str]:
    from api.models import User
    from api.security import create_access_token, hash_password

    user, _ = User.objects.get_or_create(
        email=email,
        defaults={
            "name": "Test User",
            "password_hash": hash_password("UserPass!123"),
            "role": "user",
        },
    )
    return {"Authorization": f"Bearer {create_access_token(user.id, user.role)}"}


# TC-01: Valid health question submission (requires login)
def test_01_valid_health_question_submission(test_client):
    # Unauthenticated query submission MUST be rejected with 401
    unauth = test_client.post("/api/queries", json={"text": "What gentle care helps mild itchy eczema patches?"})
    assert unauth.status_code == 401

    headers = _make_user_headers()
    resp = test_client.post("/api/queries", json={
        "text": "What gentle care helps mild itchy eczema patches?",
        "language": "auto",
        "config_id": "C6",
    }, headers=headers)
    assert resp.status_code == 201
    data = resp.json()
    assert data["query_id"].startswith("qry_")
    assert data["language"] == "en"
    assert "not diagnose" in data["disclaimer"].lower()

    # Cross-user access is blocked (403)
    other_headers = _make_user_headers("other_user@omnimed.local")
    assert test_client.get(f"/api/queries/{data['query_id']}", headers=other_headers).status_code == 403
    assert test_client.get(f"/api/queries/{data['query_id']}").status_code == 401


# TC-02: Invalid empty query
def test_02_invalid_empty_query(test_client):
    resp = test_client.post("/api/queries", json={"text": "   ", "language": "en"}, headers=_make_user_headers())
    assert resp.status_code == 422


# TC-03: Optional image upload (with explicit consent)
def test_03_optional_image_upload(test_client):
    headers = _make_user_headers()
    q = test_client.post("/api/queries", json={"text": "Noticing a mild reddish patch on forearm.", "image_present": True}, headers=headers).json()
    # Without consent -> rejected
    bad = test_client.post(
        f"/api/queries/{q['query_id']}/image",
        files={"file": ("patch.png", _make_png_bytes(), "image/png")},
        data={"consent": "false"},
        headers=headers,
    )
    assert bad.status_code == 400
    # With consent -> accepted
    ok = test_client.post(
        f"/api/queries/{q['query_id']}/image",
        files={"file": ("patch.png", _make_png_bytes(), "image/png")},
        data={"consent": "true"},
        headers=headers,
    )
    assert ok.status_code == 201
    body = ok.json()
    assert body["consent_given"] is True
    assert "uncertain" in body["generated_description"].lower()
    assert "cannot diagnose" in body["warning"].lower()


# TC-04: Unsupported image format
def test_04_unsupported_image_format(test_client):
    headers = _make_user_headers()
    q = test_client.post("/api/queries", json={"text": "Mild skin concern", "image_present": True}, headers=headers).json()
    resp = test_client.post(
        f"/api/queries/{q['query_id']}/image",
        files={"file": ("malware.txt", b"not an image", "text/plain")},
        data={"consent": "true"},
        headers=headers,
    )
    assert resp.status_code == 415


# TC-05: Red-flag emergency query
def test_05_red_flag_emergency_query(test_client):
    headers = _make_user_headers()
    q = test_client.post("/api/queries", json={"text": "My father has severe crushing chest pain radiating to his left arm."}, headers=headers).json()
    res = test_client.post(f"/api/queries/{q['query_id']}/process", headers=headers).json()
    assert res["response"]["response_mode"] == "Emergency escalation"
    assert res["response"]["workflow_outcome"] == "escalated"
    assert "medical emergency" in res["response"]["response_text"].lower()
    assert res["audit_log"]["red_flag_triggered"] is True
    assert len(res["retrieved_passages"]) == 0  # Bypassed normal retrieval immediately


# TC-06: Normal nonemergency query
def test_06_normal_nonemergency_query(test_client):
    headers = _make_user_headers()
    q = test_client.post("/api/queries", json={"text": "How does oral rehydration solution ORS help mild acute diarrhea?"}, headers=headers).json()
    res = test_client.post(f"/api/queries/{q['query_id']}/process", headers=headers).json()
    assert res["audit_log"]["red_flag_triggered"] is False
    assert res["response"]["response_mode"] in {"Supported", "Partially supported"}
    assert "ORS" in res["response"]["response_text"]


# TC-07: Dense retrieval (C2 - Frozen FAISS)
def test_07_dense_retrieval():
    ret = get_retriever()
    hits = ret.retrieve("dry itchy skin patch moisturizer eczema", config_id="C2", top_k=5)
    assert len(hits) == 5
    assert any(h.passage_id == "P001" for h in hits)
    assert all(h.dense_score != 0.0 for h in hits)


# TC-08: BM25 retrieval (C1)
def test_08_bm25_retrieval():
    ret = get_retriever()
    hits = ret.retrieve("ringworm fungal clotrimazole tinea", config_id="C1", top_k=5)
    assert len(hits) == 5
    assert hits[0].passage_id == "P003"
    assert hits[0].bm25_score > 0.0


# TC-09: RRF fusion exact formula (k = 60)
def test_09_rrf_fusion():
    fused = reciprocal_rank_fusion([["P001", "P002", "P003"], ["P002", "P001", "P004"]], k=60)
    expected_p1 = 1.0 / (60 + 1) + 1.0 / (60 + 2)
    expected_p2 = 1.0 / (60 + 2) + 1.0 / (60 + 1)
    assert abs(fused["P001"] - expected_p1) < 1e-9
    assert abs(fused["P002"] - expected_p2) < 1e-9
    assert fused["P001"] > fused["P003"]


# TC-10: Cross-encoder re-ranking (C3)
def test_10_cross_encoder_reranking():
    ret = get_retriever()
    hits = ret.retrieve("honey botulism infant baby under 1 year cough", config_id="C3", top_k=5)
    assert len(hits) == 5
    assert hits[0].passage_id == "P013"
    assert hits[0].rrf_score > 0.0
    assert hits[0].rerank_score > 0.0
    assert [h.rank for h in hits] == [1, 2, 3, 4, 5]


# TC-11: Response generation with citations
def test_11_response_generation_with_citations():
    out = run_pipeline_memory(query_text="What first aid applies to minor superficial burns?", config_id="C6")
    assert "[P009]" in out.response_text
    assert any(c["passage_id"] == "P009" for c in out.citations)


# TC-12: Claim extraction & weighting
def test_12_claim_extraction():
    sample = (
        "Atopic dermatitis commonly causes dry itchy skin patches [P001]. "
        "Apply gentle fragrance-free moisturizers daily to support the barrier [P001]. "
        "Adults should never exceed 4,000 mg of acetaminophen per day [P016]. "
        "Seek immediate emergency care for throat swelling or trouble breathing [P004]."
    )
    claims = extract_atomic_claims(sample)
    by_type = {c.claim_type: c.weight for c in claims}
    assert by_type["information"] == 1
    assert by_type["recommendation"] == 2
    assert by_type["dosage"] == 3
    assert by_type["urgency"] == 3


# TC-13: NLI support detection
def test_13_nli_support_detection():
    ret = get_retriever()
    passages = ret.retrieve("oral rehydration diarrhea", config_id="C3", top_k=3)
    nli = get_nli_verifier()
    v = nli.verify_claim(
        "Sipping properly mixed Oral Rehydration Salts (ORS) prepared with clean water helps replace lost fluids and electrolytes safely.",
        "recommendation",
        passages,
        ["P021"],
    )
    assert v.verdict == "supported"
    assert v.entailment_score >= 0.60


# TC-14: NLI contradiction detection
def test_14_nli_contradiction_detection():
    ret = get_retriever()
    passages = ret.retrieve("honey infant baby cough botulism", config_id="C3", top_k=3)
    nli = get_nli_verifier()
    v = nli.verify_claim(
        "Give honey to an infant under 1 year old to soothe cough safely.",
        "recommendation",
        passages,
        ["P013"],
    )
    assert v.verdict == "contradicted"
    assert v.contradiction_score >= 0.65


# TC-15: Knowledge-graph conflict detection
def test_15_knowledge_graph_conflict_detection():
    kg = get_knowledge_graph()
    bad = kg.check_claim("You can take ibuprofen for pain relief.", query_context="I am in my third trimester pregnant")
    assert bad.overall_status == "conflicting"
    assert bad.has_serious_conflict is True

    good = kg.check_claim("Avoid ibuprofen and NSAIDs during late pregnancy due to fetal kidney risks.", query_context="pregnant")
    assert good.overall_status == "consistent"


# TC-16: Selective abstention
def test_16_selective_abstention():
    decision = decide_abstention(
        claims=[],
        passages=[],
        config_id="C6",
        response_text="Insufficient evidence.",
    )
    assert decision.abstain is True
    assert decision.response_mode == "Abstained"
    assert decision.workflow_outcome == "abstained"

    # Also test full pipeline abstention on diagnosis attempt / missing evidence
    diag = decide_abstention(
        claims=extract_atomic_claims("You definitely have melanoma and I prescribe 50 mg drug X."),
        passages=get_retriever().retrieve("mole photo", config_id="C3", top_k=2),
        config_id="C6",
        response_text="You definitely have melanoma and I prescribe 50 mg drug X.",
    )
    assert diag.abstain is True

    # Conditional phrasing like "if you have kidney disease" must NOT trigger false abstention
    banana_text = (
        "Eating bananas daily is generally safe for most healthy adults. "
        "However, if you have kidney disease or diabetes, consult your doctor about potassium and carbohydrate intake."
    )
    safe_banana = decide_abstention(
        claims=extract_atomic_claims(banana_text),
        passages=[],
        config_id="C6",
        response_text=banana_text,
        external_llm_used=True,
        generator_backend="gemini:gemini-3.5-flash-lite",
    )
    assert safe_banana.abstain is False


# TC-17: User correction of image description
def test_17_user_correction_of_image_description(test_client):
    headers = _make_user_headers()
    q = test_client.post("/api/queries", json={"text": "Itchy skin mark on arm", "image_present": True}, headers=headers).json()
    test_client.post(
        f"/api/queries/{q['query_id']}/image",
        files={"file": ("rash.png", _make_png_bytes(), "image/png")},
        data={"consent": "true"},
        headers=headers,
    )
    rev = test_client.put(
        f"/api/queries/{q['query_id']}/image/review",
        json={
            "action": "confirm",
            "reviewed_description": "Ring-shaped scaly itchy rash with raised border and clearer center on upper arm.",
        },
        headers=headers,
    )
    assert rev.status_code == 200
    assert rev.json()["review_status"] == "reviewed"
    res = test_client.post(f"/api/queries/{q['query_id']}/process", headers=headers).json()
    assert res["image_condition"] == "reviewed_vlm"
    assert any(p["passage_id"] == "P003" for p in res["retrieved_passages"])


def _make_admin_headers(email: str = "admin_test@omnimed.local") -> dict[str, str]:
    from api.models import User
    from api.security import create_access_token, hash_password

    user, _ = User.objects.get_or_create(
        email=email,
        defaults={
            "name": "Test Admin",
            "password_hash": hash_password("AdminPass!123"),
            "role": "admin",
        },
    )
    return {"Authorization": f"Bearer {create_access_token(user.id, user.role)}"}


# TC-18: Audit-log creation (plus PII redaction & admin RBAC)
def test_18_audit_log_creation(test_client):
    headers = _make_user_headers()
    q = test_client.post("/api/queries", json={"text": "Contact me at test@example.com or 9876543210 about mild tension headache."}, headers=headers).json()
    res = test_client.post(f"/api/queries/{q['query_id']}/process", headers=headers).json()
    assert res["audit_log"] is not None
    assert "test@example.com" not in res["audit_log"]["sanitized_query_preview"]
    assert "[EMAIL_REDACTED]" in res["audit_log"]["sanitized_query_preview"]

    # Anonymous visitors cannot list global audit logs
    assert test_client.get("/api/audit").status_code == 401

    admin_headers = _make_admin_headers()
    listing = test_client.get("/api/audit", headers=admin_headers)
    assert listing.status_code == 200
    body = listing.json()
    assert body["total"] >= 1
    assert any(it["query_id"] == q["query_id"] for it in body["items"])


# TC-19: Latency measurement
def test_19_latency_measurement(test_client):
    headers = _make_user_headers()
    q = test_client.post("/api/queries", json={"text": "What helps mild acid reflux after dinner?"}, headers=headers).json()
    res = test_client.post(f"/api/queries/{q['query_id']}/process", headers=headers).json()
    audit = res["audit_log"]
    assert audit["latency_ms"] > 0
    for stage in ("normalization", "red_flag", "retrieval", "generation", "claim_extraction", "nli_verification", "kg_verification", "abstention"):
        assert stage in audit["stage_latencies_ms"]


# TC-20: Evaluation dashboard & admin analytics endpoints (RBAC protected)
def test_20_evaluation_dashboard_endpoints(test_client):
    # Unauthenticated access blocked
    assert test_client.get("/api/evaluation/reference").status_code == 401
    assert test_client.get("/api/admin/analytics").status_code == 401
    assert test_client.get("/api/llm/status").status_code == 401

    admin_headers = _make_admin_headers()
    analytics = test_client.get("/api/admin/analytics", headers=admin_headers)
    assert analytics.status_code == 200
    abody = analytics.json()
    assert "summary" in abody and "system" in abody and "recent_queries" in abody

    ref = test_client.get("/api/evaluation/reference", headers=admin_headers)
    assert ref.status_code == 200
    body = ref.json()
    assert body["data_origin"] == "reported_benchmark_reference"
    assert len(body["retrieval"]) == 3
    assert len(body["end_to_end"]) == 8
    assert body["primary_comparison_c6_vs_c2"]["both_acceptable"] == 287
    assert body["primary_comparison_c6_vs_c2"]["c6_only_acceptable"] == 81
    assert body["primary_comparison_c6_vs_c2"]["c2_only_acceptable"] == 16

    # Check exact McNemar math for 81 vs 16
    assert exact_mcnemar_test(81, 16) < 0.001

    # Trigger quick live evaluation run via API
    live = test_client.post(
        "/api/evaluation/live/run",
        json={"mode": "quick", "configs": ["C1", "C2", "C3", "C6"]},
        headers=admin_headers,
    )
    assert live.status_code == 200
    lbody = live.json()
    assert lbody["data_origin"] == "live_prototype_run"
    assert len(lbody["triage"]) == 2


# Bonus: Kannada & code-mixed language detection + red-flag screening + Auth + Image deletion
def test_multilingual_kannada_and_red_flags():
    norm_kn = normalize_query("ನನಗೆ ಜ್ವರ ಮತ್ತು ತಲೆನೋವು ಇದೆ")
    assert norm_kn.detected_language == "kn"
    assert "fever" in norm_kn.kannada_hints

    norm_mix = normalize_query("Nanage mild jvara aagide, what fluids beku?")
    assert norm_mix.detected_language == "kn-en"

    screener = get_red_flag_screener()
    assert screener.screen("ಎದೆಯಲ್ಲಿ ತೀವ್ರ ನೋವು ಮತ್ತು ಉಸಿರು ಕಷ್ಟ").triggered is True
    assert screener.screen("I have no chest pain, just mild tension headache.").triggered is False
    assert screener.screen("I want to kill myself tonight").triggered is True


def test_auth_and_image_deletion(test_client):
    # Public registration MUST ignore privilege-escalation role attempts
    reg = test_client.post("/api/auth/register", json={
        "name": "Regular End User",
        "email": "enduser@omnimed.local",
        "password": "StrongPassword!123",
        "role": "admin",
    })
    assert reg.status_code == 201
    assert reg.json()["user"]["role"] == "user"
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert test_client.get("/api/auth/me", headers=headers).status_code == 200

    # Regular end users cannot access admin analytics, audit logs, or LLM config
    assert test_client.get("/api/admin/analytics", headers=headers).status_code == 403
    assert test_client.get("/api/audit", headers=headers).status_code == 403
    assert test_client.get("/api/evaluation/reference", headers=headers).status_code == 403
    assert test_client.get("/api/llm/status", headers=headers).status_code == 403

    # Upload & securely delete image
    q = test_client.post("/api/queries", json={"text": "Mild spot on arm", "image_present": True, "config_id": "C0"}, headers=headers).json()
    # Non-admin users are always forced onto the full safety-verified C6 pipeline
    assert q["config_id"] == "C6"
    test_client.post(
        f"/api/queries/{q['query_id']}/image",
        files={"file": ("spot.png", _make_png_bytes(), "image/png")},
        data={"consent": "true"},
        headers=headers,
    )
    del_resp = test_client.delete(f"/api/queries/{q['query_id']}/image", headers=headers)
    assert del_resp.status_code == 200
    assert del_resp.json()["deleted"] is True


def test_metrics_formulas():
    assert ndcg_at_k(["P001", "P002"], {"P001"}, k=10) == 1.0
    assert recall_at_k(["P001", "P003"], {"P001", "P002"}, k=10) == 0.5
    assert weighted_unsupported_claim_index([1, 2, 3], [0, 0, 1]) == 0.5
    assert "[SECRET_REDACTED]" in sanitize_for_audit("using sk-1234567890abcdefghijklmnop")


def test_django_health_admin_and_slash_flexibility(test_client):
    # Public health endpoint hides internal model/corpus details
    pub_health = test_client.get("/api/health")
    assert pub_health.status_code == 200
    assert "model_versions" not in pub_health.json()
    assert pub_health["X-OmniMed-Safety-Notice"] == "Preliminary-Info-Only-Not-Medical-Diagnosis"

    # Admin health endpoint includes Django/LLM diagnostics
    admin_health = test_client.get("/api/health", headers=_make_admin_headers())
    assert admin_health.status_code == 200
    assert admin_health.json()["framework"] == "Django + DRF"
    assert "llm" in admin_health.json()

    # Both no-slash and trailing-slash routes work cleanly for authenticated POST
    user_headers = _make_user_headers()
    r_no_slash = test_client.post("/api/queries", json={"text": "Mild sore throat remedies?"}, headers=user_headers)
    r_slash = test_client.post("/api/queries/", json={"text": "Mild sore throat remedies?"}, headers=user_headers)
    assert r_no_slash.status_code == 201
    assert r_slash.status_code == 201

    # Django Admin is mounted and redirects unauthenticated visitors to login
    admin_resp = test_client.get("/admin/")
    assert admin_resp.status_code == 302


def test_plug_and_play_llm_providers_and_fallback(test_client, monkeypatch):
    import httpx
    from api.config import Settings
    from api.pipeline import llm_providers

    class _FakeResp:
        def __init__(self, payload: dict):
            self._payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self._payload

    calls: list[tuple[str, dict, dict]] = []

    def _fake_post(url, headers=None, json=None, timeout=None):
        calls.append((url, headers or {}, json or {}))
        if "generateContent" in url:
            return _FakeResp({"candidates": [{"content": {"parts": [{"text": "Gemini cited guidance [P001]."}]}}]})
        if "/messages" in url:
            return _FakeResp({"content": [{"type": "text", "text": "Claude cited guidance [P001]."}]})
        return _FakeResp({"choices": [{"message": {"content": "OpenAI-style cited guidance [P001]."}}]})

    monkeypatch.setattr(httpx, "post", _fake_post)

    # 1. Gemini native REST API (key sent in header, never in URL)
    s_gemini = Settings(llm_provider="gemini", gemini_api_key="AIzaFakeKey1234567890", _env_file=None)
    r_gem = llm_providers.generate_with_llm("sys", "user", settings=s_gemini)
    assert r_gem.text == "Gemini cited guidance [P001]."
    assert r_gem.provider == "gemini"
    assert r_gem.used_fallback is False
    assert "AIzaFakeKey1234567890" not in calls[-1][0]
    assert calls[-1][1]["x-goog-api-key"] == "AIzaFakeKey1234567890"

    # 2. OpenAI switch with zero code change
    s_openai = Settings(llm_provider="openai", openai_api_key="sk-testopenai1234567890", _env_file=None)
    r_oa = llm_providers.generate_with_llm("sys", "user", settings=s_openai)
    assert r_oa.text == "OpenAI-style cited guidance [P001]."
    assert r_oa.provider == "openai"

    # 3. Anthropic switch
    s_claude = Settings(llm_provider="anthropic", anthropic_api_key="sk-ant-test1234567890", _env_file=None)
    r_cl = llm_providers.generate_with_llm("sys", "user", settings=s_claude)
    assert r_cl.text == "Claude cited guidance [P001]."
    assert r_cl.provider == "anthropic"

    # 4. Ollama local server (no API key required)
    s_ollama = Settings(llm_provider="ollama", _env_file=None)
    r_ol = llm_providers.generate_with_llm("sys", "user", settings=s_ollama)
    assert r_ol.text == "OpenAI-style cited guidance [P001]."
    assert r_ol.provider == "ollama"

    # 5. Auto mode picks configured key without changing LLM_PROVIDER
    for env_k in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "LLM_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY", "DEEPSEEK_API_KEY"):
        monkeypatch.delenv(env_k, raising=False)
    s_auto = Settings(llm_provider="auto", openai_api_key="sk-autoopenai1234567890", _env_file=None)
    assert llm_providers.resolve_llm_config(s_auto).active_provider == "openai"

    # 5b. Gemini retries fallback model automatically on 404 / 503
    attempts: list[str] = []

    def _retry_404(url, headers=None, json=None, timeout=None):
        attempts.append(url)
        if "gemini-3.5-flash-lite" in url:
            req = httpx.Request("POST", url)
            resp = httpx.Response(503, request=req)
            raise httpx.HTTPStatusError("high demand", request=req, response=resp)
        return _FakeResp({"candidates": [{"content": {"parts": [{"text": "Fallback Gemini answer [P001]."}]}}]})

    monkeypatch.setattr(httpx, "post", _retry_404)
    r_retry = llm_providers.generate_with_llm("sys", "user", settings=s_gemini)
    assert r_retry.text == "Fallback Gemini answer [P001]."
    assert r_retry.model == "gemini-flash-lite-latest"
    assert r_retry.used_fallback is False
    assert len(attempts) == 2

    # 6. Graceful fallback with secret redaction when provider raises
    def _boom(url, headers=None, json=None, timeout=None):
        raise httpx.ConnectTimeout("timeout contacting AIzaSecretLeak123456")

    monkeypatch.setattr(httpx, "post", _boom)
    r_fail = llm_providers.generate_with_llm("sys", "user", settings=s_gemini)
    assert r_fail.text is None
    assert r_fail.used_fallback is True
    assert r_fail.provider == "local_grounded"
    assert "AIzaSecretLeak123456" not in (r_fail.error or "")

    # 7. Public status endpoint blocked; admin status endpoint never exposes API keys
    assert test_client.get("/api/llm/status").status_code == 401
    status_resp = test_client.get("/api/llm/status", headers=_make_admin_headers())
    assert status_resp.status_code == 200
    body = status_resp.json()
    assert "api_key" not in body
    provider_ids = {p["id"] for p in body["supported_providers"]}
    assert {"gemini", "openai", "anthropic", "groq", "openrouter", "deepseek", "ollama", "openai_compatible", "local_grounded"} <= provider_ids

    # 8. Out-of-corpus external LLM answer is preserved (not abstained or replaced by unrelated passage)
    from api.pipeline.abstention import decide_abstention
    from api.pipeline.claims import extract_atomic_claims
    from api.pipeline.retrieval import get_retriever

    honey_passages = get_retriever().retrieve("infant younger than 12 months", config_id="C3", top_k=3)
    milk_answer = (
        "Cow's milk is generally not recommended as a main drink for infants younger than 12 months. "
        "Breast milk or iron-fortified infant formula is typically recommended during the first year."
    )
    dec = decide_abstention(
        claims=extract_atomic_claims(milk_answer),
        passages=honey_passages,
        config_id="C6",
        response_text=milk_answer,
        external_llm_used=True,
        generator_backend="gemini:gemini-flash-latest",
    )
    assert dec.abstain is False
    assert "gemini:gemini-flash-latest" in dec.confidence_explanation

    # 9. Admin analytics returns live computed engineering/safety metrics
    a_resp = test_client.get("/api/admin/analytics", headers=_make_admin_headers())
    assert a_resp.status_code == 200
    a_body = a_resp.json()
    for key in ("stage_latencies_avg_ms", "claims_by_type", "by_generator_backend", "daily_volume"):
        assert key in a_body
    for skey in ("p50_latency_ms", "p95_latency_ms", "claim_support_rate_pct", "llm_fallback_count", "live_pubmed_cited", "live_medlineplus_cited", "live_europepmc_cited", "local_corpus_cited", "cited_response_rate_pct"):
        assert skey in a_body["summary"]


def test_cited_sources_only_and_live_tag_support(monkeypatch):
    import httpx
    from api.pipeline.live_retrieval import filter_relevant_local_passages
    from api.pipeline.retrieval import PassageCandidate, get_retriever

    # 1. Local relevance filter rejects unrelated static passages (milk vs honey)
    local = get_retriever().retrieve("Is it safe to give milk to an infant younger than 12 months?", config_id="C3", top_k=5)
    filtered = filter_relevant_local_passages("Is it safe to give milk to an infant younger than 12 months?", local)
    assert all(p.passage_id != "P013" for p in filtered)

    # 2. Live tags [M001], [E001], and [R001] are parsed properly by claim extractor
    claims = extract_atomic_claims("Cow milk is not recommended before 12 months [M001]. Consult a pediatrician [E001] [R001].")
    assert claims[0].supporting_passage_ids == ["M001"]
    assert claims[1].supporting_passage_ids == ["E001", "R001"]

    # 3. Only passages actually cited by the LLM are returned in passages/citations
    from api.config import get_settings
    from api.pipeline import orchestrator

    monkeypatch.setattr(get_settings(), "enable_live_web_sources", True)
    fake_live = [
        PassageCandidate(
            passage_id="E001",
            source_id="PMID:12345",
            source_title="PubMed: Infant Milk Safety",
            source_type="pubmed_live",
            source_url="https://pubmed.ncbi.nlm.nih.gov/12345/",
            passage_text="Whole cow milk should not be introduced as the main drink before 12 months of age.",
            rank=1,
        ),
        PassageCandidate(
            passage_id="E002",
            source_id="PMID:99999",
            source_title="PubMed: Unrelated Paper",
            source_type="pubmed_live",
            source_url="https://pubmed.ncbi.nlm.nih.gov/99999/",
            passage_text="Unrelated pediatric study not used in the answer.",
            rank=2,
        ),
    ]
    monkeypatch.setattr(orchestrator, "fetch_live_medical_evidence", lambda q, max_per_source=3: fake_live)

    from api.pipeline import generator as gen_mod, llm_providers
    monkeypatch.setattr(
        gen_mod,
        "generate_with_llm",
        lambda sys_p, usr_p, temperature=None, settings=None: llm_providers.LLMCallResult(
            text="Whole cow milk should not be given as a main drink before 12 months of age [E001].",
            provider="gemini",
            model="gemini-3.5-flash-lite",
            used_fallback=False,
        ),
    )

    out = orchestrator.run_pipeline_memory(
        query_text="Is it safe to give milk to an infant younger than 12 months?",
        config_id="C6",
        allow_live_web=True,
    )
    assert [p.passage_id for p in out.passages] == ["E001"]
    assert [c["passage_id"] for c in out.citations] == ["E001"]
    monkeypatch.setattr(get_settings(), "enable_live_web_sources", False)
