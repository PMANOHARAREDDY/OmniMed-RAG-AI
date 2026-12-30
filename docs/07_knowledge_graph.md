# Biomedical Knowledge Graph Documentation

Implementation: [knowledge_graph.py](../../backend/app/pipeline/knowledge_graph.py), [knowledge_graph.json](../../backend/data/knowledge_graph.json), [export_neo4j.cypher](../../backend/scripts/export_neo4j.cypher).

## Structure (PrimeKG-Compatible JSON Subset)

The prototype knowledge graph stores biomedical concepts (`nodes`) and directed clinical relationships (`edges`) modeled with PrimeKG-compatible fields (`id`, `name`, `type`, `cui`, `synonyms`, `source`, `target`, `relation`, `severity`, `evidence_source`, `notes`).

### Entity Types
- `disease` (e.g., Dengue Fever, Viral URI, Fungal Tinea, Eczema, Peptic Ulcer, CKD, Liver Disease, Anaphylaxis, Stroke, Snakebite)
- `symptom` (e.g., Severe Chest Pain, Difficulty Breathing, Facial Droop / Slurred Speech, Throat Swelling, Fever, Cough)
- `drug` (e.g., Aspirin, Ibuprofen/NSAIDs, Acetaminophen, Topical Corticosteroid, Topical Antifungal, Antibiotics, Benzocaine, Anticoagulants, Sedating/Non-sedating Antihistamines)
- `treatment` (e.g., Honey, ORS, Cool Running Water, Ice/Butter/Toothpaste on Burn, Tourniquet/Suction, Driving)
- `population` (e.g., Child/Teen <18y, Infant <12mo, Pregnancy ≥20wk)
- `adverse_effect` (e.g., Reye's Syndrome, Infant Botulism, Severe Bleeding Risk, Hepatotoxicity, Methemoglobinemia)
- `urgency_level` (Immediate Emergency Care)

### Checked Relation Types
- `contraindicated_in`
- `not_recommended_for`
- `interacts_with`
- `drug_treats`
- `disease_symptom`
- `adverse_effect`
- `requires_urgency`

## Cross-Context Conflict Detection

During claim verification, entity linking runs on **both** the atomic claim **and** the user's query context (so if a user states *"I am in my third trimester pregnant"* and a claim recommends *"ibuprofen"* without repeating *"pregnant"*, the `M002 → contraindicated_in → P003` edge is still triggered!).

- If the claim contains caution/prohibition language (`avoid`, `do not`, `never`, `contraindicated`, `not recommended`), the edge is logged as **`consistent`**.
- If the claim affirms the contraindicated pair without warning, it is logged as **`conflicting`** with severity (`high` / `critical`), triggering Researcher/Resolver revision or selective abstention in `C6`.
- Unlinked claims return **`unmapped`**; entity-only hits without a governing edge return **`insufficient_evidence`**.

## Neo4j Export Path

To load the core schema and critical contraindications into Neo4j:

```bash
cypher-shell -u neo4j -p <password> < backend/scripts/export_neo4j.cypher
```
