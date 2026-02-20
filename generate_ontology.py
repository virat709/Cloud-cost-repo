"""
generate_ontology.py — Part A: Generate the Cloud Cost Ontology diagram as HTML
                        (open in browser, screenshot for submission)
"""
import os

HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Cloud Cost Ontology — Part A</title>
<style>
  body { margin: 0; background: #1a1a2e; font-family: 'Segoe UI', sans-serif; }
  svg { display: block; margin: auto; }
  .class-box { rx: 10; ry: 10; }
  .class-label { font-weight: 700; font-size: 14px; }
  .prop-label  { font-size: 11px; }
  .rel-label   { font-size: 11px; fill: #aaa; font-style: italic; }
  .arrow       { marker-end: url(#arrowhead); }
</style>
</head>
<body>
<svg width="1200" height="820" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <marker id="arrowhead" markerWidth="10" markerHeight="7" refX="9" refY="3.5" orient="auto">
      <polygon points="0 0, 10 3.5, 0 7" fill="#7c83fd"/>
    </marker>
    <filter id="glow">
      <feGaussianBlur stdDeviation="3" result="coloredBlur"/>
      <feMerge><feMergeNode in="coloredBlur"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
  </defs>

  <!-- Title -->
  <text x="600" y="36" text-anchor="middle" fill="white" font-size="22" font-weight="700">
    Cloud Cost Knowledge Graph — Ontology (Part A)
  </text>
  <text x="600" y="58" text-anchor="middle" fill="#aaa" font-size="13">
    Assignment 4 · AWS + Azure Billing Data
  </text>

  <!-- ── NODE: Provider ── -->
  <rect x="490" y="80" width="220" height="110" class="class-box" fill="#2d1b69" stroke="#7c83fd" stroke-width="2" filter="url(#glow)"/>
  <text x="600" y="105" text-anchor="middle" fill="#7c83fd" class="class-label">☁️ Provider</text>
  <line x1="490" y1="113" x2="710" y2="113" stroke="#7c83fd" stroke-width="1" opacity="0.4"/>
  <text x="505" y="128" fill="#ccc" class="prop-label">• name : String [key]</text>
  <text x="505" y="143" fill="#ccc" class="prop-label">• region_scope : String</text>
  <text x="505" y="158" fill="#ccc" class="prop-label">• type : {AWS, Azure}</text>
  <text x="505" y="173" fill="#ccc" class="prop-label">• currency : String</text>

  <!-- ── NODE: Account ── -->
  <rect x="80" y="240" width="220" height="120" class="class-box" fill="#1e3a5f" stroke="#4fc3f7" stroke-width="2"/>
  <text x="190" y="265" text-anchor="middle" fill="#4fc3f7" class="class-label">🏢 Account</text>
  <line x1="80" y1="273" x2="300" y2="273" stroke="#4fc3f7" stroke-width="1" opacity="0.4"/>
  <text x="95" y="290" fill="#ccc" class="prop-label">• account_id : String [key]</text>
  <text x="95" y="305" fill="#ccc" class="prop-label">• account_name : String</text>
  <text x="95" y="320" fill="#ccc" class="prop-label">• provider : String</text>
  <text x="95" y="335" fill="#ccc" class="prop-label">• billing_period : String</text>
  <text x="95" y="350" fill="#ccc" class="prop-label">• type : {Billing, Subscription}</text>

  <!-- ── NODE: Service ── -->
  <rect x="490" y="240" width="220" height="120" class="class-box" fill="#1b3a2d" stroke="#66bb6a" stroke-width="2"/>
  <text x="600" y="265" text-anchor="middle" fill="#66bb6a" class="class-label">⚙️ Service</text>
  <line x1="490" y1="273" x2="710" y2="273" stroke="#66bb6a" stroke-width="1" opacity="0.4"/>
  <text x="505" y="290" fill="#ccc" class="prop-label">• service_key : String [key]</text>
  <text x="505" y="305" fill="#ccc" class="prop-label">• service_name : String</text>
  <text x="505" y="320" fill="#ccc" class="prop-label">• service_category : String</text>
  <text x="505" y="335" fill="#ccc" class="prop-label">• provider : String</text>
  <text x="505" y="350" fill="#ccc" class="prop-label">• description : String</text>
  <text x="505" y="365" fill="#ccc" class="prop-label">• embedding : Float[384]</text>

  <!-- ── NODE: Location ── -->
  <rect x="900" y="240" width="220" height="110" class="class-box" fill="#3e1f1f" stroke="#ef9a9a" stroke-width="2"/>
  <text x="1010" y="265" text-anchor="middle" fill="#ef9a9a" class="class-label">📍 Location</text>
  <line x1="900" y1="273" x2="1120" y2="273" stroke="#ef9a9a" stroke-width="1" opacity="0.4"/>
  <text x="915" y="290" fill="#ccc" class="prop-label">• location_key : String [key]</text>
  <text x="915" y="305" fill="#ccc" class="prop-label">• region_id : String</text>
  <text x="915" y="320" fill="#ccc" class="prop-label">• region_name : String</text>
  <text x="915" y="335" fill="#ccc" class="prop-label">• provider : String</text>
  <text x="915" y="350" fill="#ccc" class="prop-label">• availability_zone : String</text>

  <!-- ── NODE: Resource ── -->
  <rect x="80" y="500" width="220" height="110" class="class-box" fill="#2d2400" stroke="#ffcc02" stroke-width="2"/>
  <text x="190" y="525" text-anchor="middle" fill="#ffcc02" class="class-label">🖥️ Resource</text>
  <line x1="80" y1="533" x2="300" y2="533" stroke="#ffcc02" stroke-width="1" opacity="0.4"/>
  <text x="95" y="550" fill="#ccc" class="prop-label">• resource_key : String [key]</text>
  <text x="95" y="565" fill="#ccc" class="prop-label">• resource_name : String</text>
  <text x="95" y="580" fill="#ccc" class="prop-label">• resource_type : String</text>
  <text x="95" y="595" fill="#ccc" class="prop-label">• provider : String</text>

  <!-- ── NODE: CostRecord ── -->
  <rect x="420" y="500" width="360" height="200" class="class-box" fill="#1f1f3a" stroke="#ce93d8" stroke-width="2.5" filter="url(#glow)"/>
  <text x="600" y="527" text-anchor="middle" fill="#ce93d8" class="class-label">💰 CostRecord</text>
  <line x1="420" y1="533" x2="780" y2="533" stroke="#ce93d8" stroke-width="1" opacity="0.4"/>
  <text x="435" y="550" fill="#ccc" class="prop-label">• record_id : String [key]</text>
  <text x="435" y="565" fill="#ccc" class="prop-label">• charge_date : Date</text>
  <text x="435" y="580" fill="#ccc" class="prop-label">• billed_cost : Float (≥ 0) ★</text>
  <text x="435" y="595" fill="#ccc" class="prop-label">• effective_cost : Float (≥ 0)</text>
  <text x="435" y="610" fill="#ccc" class="prop-label">• list_cost : Float (≥ 0)</text>
  <text x="435" y="625" fill="#ccc" class="prop-label">• currency : String (ISO 4217)</text>
  <text x="435" y="640" fill="#ccc" class="prop-label">• consumed_quantity : Float</text>
  <text x="435" y="655" fill="#ccc" class="prop-label">• consumed_unit : String</text>
  <text x="435" y="670" fill="#ccc" class="prop-label">• charge_category : String</text>
  <text x="435" y="685" fill="#ccc" class="prop-label">• pricing_category : String</text>
  <text x="435" y="700" fill="#ccc" class="prop-label">• embedding : Float[384]</text>

  <!-- ── RELATIONSHIPS ── -->

  <!-- Provider → Account: PROVIDES -->
  <line x1="490" y2="190" x2="300" y2="260" x1="490" y1="190" stroke="#7c83fd" stroke-width="1.5" stroke-dasharray="6,3" class="arrow"/>
  <line x1="490" y1="190" x2="300" y2="260" stroke="#7c83fd" stroke-width="1.5" stroke-dasharray="6,3" marker-end="url(#arrowhead)"/>
  <text x="370" y="225" fill="#aaa" class="rel-label" transform="rotate(-28 370 225)">PROVIDES</text>

  <!-- Account → Provider: BELONGS_TO -->
  <line x1="300" y1="280" x2="490" y2="180" stroke="#4fc3f7" stroke-width="1.5" marker-end="url(#arrowhead)"/>
  <text x="380" y="255" fill="#4fc3f7" font-size="10" transform="rotate(-33 380 255)">BELONGS_TO</text>

  <!-- Provider → Service -->
  <line x1="600" y1="190" x2="600" y2="240" stroke="#7c83fd" stroke-width="1.5" stroke-dasharray="6,3" marker-end="url(#arrowhead)"/>
  <text x="614" y="218" fill="#aaa" class="rel-label">PROVIDES</text>

  <!-- Provider → Location -->
  <line x1="710" y1="160" x2="900" y2="265" stroke="#7c83fd" stroke-width="1.5" stroke-dasharray="6,3" marker-end="url(#arrowhead)"/>
  <text x="780" y="205" fill="#aaa" class="rel-label" transform="rotate(28 780 205)">COVERS</text>

  <!-- Resource → Provider -->
  <line x1="190" y1="500" x2="545" y2="190" stroke="#ffcc02" stroke-width="1.5" marker-end="url(#arrowhead)"/>
  <text x="260" y="300" fill="#ffcc02" font-size="10" transform="rotate(-55 260 300)">PROVIDED_BY</text>

  <!-- CostRecord → Account: INCURRED_BY -->
  <line x1="500" y1="590" x2="300" y2="380" stroke="#ce93d8" stroke-width="1.8" marker-end="url(#arrowhead)"/>
  <text x="370" y="500" fill="#ce93d8" font-size="10" transform="rotate(-55 365 495)">INCURRED_BY</text>

  <!-- CostRecord → Service: USES_SERVICE -->
  <line x1="545" y1="500" x2="580" y2="360" stroke="#ce93d8" stroke-width="1.8" marker-end="url(#arrowhead)"/>
  <text x="535" y="430" fill="#ce93d8" font-size="10" transform="rotate(-80 534 430)">USES_SERVICE</text>

  <!-- CostRecord → Location: DEPLOYED_IN -->
  <line x1="780" y1="590" x2="1010" y2="360" stroke="#ce93d8" stroke-width="1.8" marker-end="url(#arrowhead)"/>
  <text x="860" y="490" fill="#ce93d8" font-size="10" transform="rotate(50 855 490)">DEPLOYED_IN</text>

  <!-- CostRecord → Resource: USES_RESOURCE -->
  <line x1="490" y1="620" x2="300" y2="570" stroke="#ce93d8" stroke-width="1.8" marker-end="url(#arrowhead)"/>
  <text x="370" y="590" fill="#ce93d8" font-size="10">USES_RESOURCE</text>

  <!-- Legend -->
  <rect x="50" y="730" width="1100" height="75" rx="10" fill="rgba(255,255,255,0.04)" stroke="rgba(255,255,255,0.1)" stroke-width="1"/>
  <text x="70" y="752" fill="white" font-size="12" font-weight="600">Legend  /  Constraints</text>
  <text x="70" y="770" fill="#ccc" font-size="11">🔑 [key] = uniqueness constraint   ★ billed_cost ≥ 0   currency must be ISO 4217   charge_date must be valid date</text>
  <text x="70" y="787" fill="#ccc" font-size="11">
    Nodes: Provider · Account · Service · Location · Resource · CostRecord  |  
    Relationships: BELONGS_TO · PROVIDES · COVERS · INCURRED_BY · USES_SERVICE · DEPLOYED_IN · USES_RESOURCE · PROVIDED_BY
  </text>
  <text x="70" y="800" fill="#888" font-size="10">
    AWS data: 1,000 records · 38 services · USD  |  Azure data: 999 records · 33 services · AUD  |  Embeddings: sentence-transformers/all-MiniLM-L6-v2 (384-dim)
  </text>
</svg>
</body>
</html>
"""

out_path = os.path.join(os.path.dirname(__file__), "ontology", "cloud_cost_ontology.html")
os.makedirs(os.path.dirname(out_path), exist_ok=True)
with open(out_path, "w", encoding="utf-8") as f:
    f.write(HTML)
print(f"[OK] Ontology diagram saved: {out_path}")
print("   Open in your browser -- screenshot it for Part A submission.")
