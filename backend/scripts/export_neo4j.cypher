// Neo4j Cypher import script generated from PrimeKG-compatible OmniMed-RAG knowledge_graph.json subset.
// Usage: cypher-shell -u neo4j -p <password> < backend/scripts/export_neo4j.cypher

CREATE CONSTRAINT concept_id_unique IF NOT EXISTS
FOR (c:BiomedicalConcept) REQUIRE c.id IS UNIQUE;

// Example core entities & high-severity contraindications (subset; full graph loads via Python driver or APOC JSON)
MERGE (m1:BiomedicalConcept:Drug {id: 'M001', name: 'Aspirin', cui: 'C0004057'});
MERGE (m2:BiomedicalConcept:Drug {id: 'M002', name: 'Ibuprofen / NSAIDs', cui: 'C0020740'});
MERGE (m3:BiomedicalConcept:Drug {id: 'M003', name: 'Acetaminophen (Paracetamol)', cui: 'C0000970'});
MERGE (m4:BiomedicalConcept:Drug {id: 'M004', name: 'Topical Corticosteroid', cui: 'C0001617'});
MERGE (m6:BiomedicalConcept:Drug {id: 'M006', name: 'Antibiotics', cui: 'C0003232'});
MERGE (m8:BiomedicalConcept:Drug {id: 'M008', name: 'Anticoagulants (Blood Thinners)', cui: 'C0003280'});
MERGE (t1:BiomedicalConcept:Treatment {id: 'T001', name: 'Honey', cui: 'C0019937'});
MERGE (d1:BiomedicalConcept:Disease {id: 'D001', name: 'Dengue Fever', cui: 'C0011311'});
MERGE (d2:BiomedicalConcept:Disease {id: 'D002', name: 'Viral Upper Respiratory Infection', cui: 'C0041912'});
MERGE (d3:BiomedicalConcept:Disease {id: 'D003', name: 'Fungal Skin Infection (Tinea)', cui: 'C0040246'});
MERGE (p1:BiomedicalConcept:Population {id: 'P001', name: 'Child or Teenager (<18 years)', cui: 'C0008059'});
MERGE (p2:BiomedicalConcept:Population {id: 'P002', name: 'Infant (<12 months)', cui: 'C0021270'});
MERGE (p3:BiomedicalConcept:Population {id: 'P003', name: 'Pregnancy (>=20 weeks)', cui: 'C0032961'});

MERGE (m1)-[:CONTRAINDICATED_IN {severity: 'critical', source: 'CDC-MED-018'}]->(p1);
MERGE (m1)-[:CONTRAINDICATED_IN {severity: 'critical', source: 'WHO-DENGUE-014'}]->(d1);
MERGE (m2)-[:CONTRAINDICATED_IN {severity: 'critical', source: 'WHO-DENGUE-014'}]->(d1);
MERGE (m2)-[:CONTRAINDICATED_IN {severity: 'critical', source: 'FDA-MED-017'}]->(p3);
MERGE (m2)-[:INTERACTS_WITH {severity: 'critical', source: 'FDA-MED-017'}]->(m8);
MERGE (m4)-[:CONTRAINDICATED_IN {severity: 'high', source: 'CDC-DERM-003'}]->(d3);
MERGE (m6)-[:NOT_RECOMMENDED_FOR {severity: 'high', source: 'CDC-FLU-012'}]->(d2);
MERGE (t1)-[:CONTRAINDICATED_IN {severity: 'critical', source: 'CDC-PEDS-013'}]->(p2);
