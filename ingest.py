"""
ingest.py — Part B: Load AWS and Azure billing XLS → Neo4j knowledge graph

Node types  : Provider, Account, Service, Location, Resource, CostRecord
Relationships: INCURRED_BY, USES_SERVICE, DEPLOYED_IN, USES_RESOURCE, PROVIDED_BY
"""

import xlrd
import uuid
import re
from datetime import datetime, date
from neo4j import GraphDatabase
from config import NEO4J_URI, NEO4J_USERNAME, NEO4J_PASSWORD, AWS_XLS, AZURE_XLS


# ──────────────────────────────────────────────────────────────
# Neo4j driver
# ──────────────────────────────────────────────────────────────
def get_driver():
    return GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USERNAME, NEO4J_PASSWORD))


def setup_schema(driver):
    """Create constraints and indexes (idempotent)."""
    constraints = [
        "CREATE CONSTRAINT IF NOT EXISTS FOR (p:Provider) REQUIRE p.name IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (s:Service) REQUIRE s.service_key IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (l:Location) REQUIRE l.location_key IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (a:Account) REQUIRE a.account_id IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (c:CostRecord) REQUIRE c.record_id IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (r:Resource) REQUIRE r.resource_key IS UNIQUE",
    ]
    indexes = [
        "CREATE INDEX IF NOT EXISTS FOR (c:CostRecord) ON (c.charge_date)",
        "CREATE INDEX IF NOT EXISTS FOR (c:CostRecord) ON (c.billed_cost)",
        "CREATE INDEX IF NOT EXISTS FOR (s:Service) ON (s.service_name)",
        "CREATE INDEX IF NOT EXISTS FOR (s:Service) ON (s.service_category)",
    ]
    with driver.session() as session:
        for stmt in constraints + indexes:
            session.run(stmt)
    print("✅ Schema (constraints + indexes) ready")


# ──────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────
def safe_float(v, default=0.0):
    try:
        f = float(v)
        return f if f >= 0 else default
    except (TypeError, ValueError):
        return default


def safe_str(v):
    if v is None:
        return ""
    return str(v).strip()


def excel_date_to_str(v):
    """Convert Excel serial date or ISO string to YYYY-MM-DD string."""
    if not v:
        return ""
    try:
        f = float(v)
        # Excel epoch: Dec 30 1899
        d = date.fromordinal(int(f) + 693594)
        return d.strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        s = safe_str(v)
        # already ISO-ish: 2025-03-01 00:00:00+00:00
        m = re.match(r"(\d{4}-\d{2}-\d{2})", s)
        return m.group(1) if m else s[:10]


def slugify(text):
    return re.sub(r"[^a-zA-Z0-9_]", "_", safe_str(text).lower())[:80]


# ──────────────────────────────────────────────────────────────
# MERGE helpers (run within a session)
# ──────────────────────────────────────────────────────────────
CYPHER_MERGE = """
MERGE (prov:Provider {name: $provider_name})
MERGE (acct:Account  {account_id: $account_id})
  ON CREATE SET acct.account_name = $account_name,
                acct.provider     = $provider_name
MERGE (svc:Service   {service_key: $service_key})
  ON CREATE SET svc.service_name     = $service_name,
                svc.service_category = $service_category,
                svc.provider         = $provider_name,
                svc.description      = $service_description,
                svc.text_for_embed   = $text_for_embed
MERGE (loc:Location  {location_key: $location_key})
  ON CREATE SET loc.region_id   = $region_id,
                loc.region_name = $region_name,
                loc.provider    = $provider_name
MERGE (res:Resource  {resource_key: $resource_key})
  ON CREATE SET res.resource_name = $resource_name,
                res.resource_type = $resource_type,
                res.provider      = $provider_name
CREATE (cr:CostRecord {record_id: $record_id})
  SET cr.charge_date       = $charge_date,
      cr.charge_period_end = $charge_period_end,
      cr.billed_cost       = $billed_cost,
      cr.effective_cost    = $effective_cost,
      cr.list_cost         = $list_cost,
      cr.currency          = $currency,
      cr.charge_category   = $charge_category,
      cr.charge_description= $charge_description,
      cr.consumed_quantity = $consumed_quantity,
      cr.consumed_unit     = $consumed_unit,
      cr.pricing_category  = $pricing_category,
      cr.provider          = $provider_name,
      cr.tags              = $tags
CREATE (cr)-[:INCURRED_BY]->(acct)
CREATE (cr)-[:USES_SERVICE]->(svc)
CREATE (cr)-[:DEPLOYED_IN]->(loc)
CREATE (cr)-[:USES_RESOURCE]->(res)
MERGE  (acct)-[:BELONGS_TO]->(prov)
MERGE  (res)-[:PROVIDED_BY]->(prov)
"""


def ingest_row(session, row_dict):
    session.run(CYPHER_MERGE, **row_dict)


# ──────────────────────────────────────────────────────────────
# AWS ingestion
# ──────────────────────────────────────────────────────────────
def ingest_aws(driver):
    wb = xlrd.open_workbook(str(AWS_XLS))
    ws = wb.sheet_by_index(0)
    headers = [str(ws.cell_value(0, c)) for c in range(ws.ncols)]
    h = {v: i for i, v in enumerate(headers)}

    total, errors = 0, 0
    with driver.session() as session:
        for r in range(1, ws.nrows):
            row = ws.row_values(r)
            try:
                provider_name   = "AWS"
                account_id      = safe_str(row[h["BillingAccountId"]]) or "aws-unknown"
                account_name    = safe_str(row[h["BillingAccountName"]]) or account_id
                service_name    = safe_str(row[h["ServiceName"]]) or "Unknown Service"
                service_category= safe_str(row[h["ServiceCategory"]]) or "Other"
                region_id       = safe_str(row[h["RegionId"]])
                region_name     = safe_str(row[h["RegionName"]]) or "Global"
                resource_name   = safe_str(row[h["ResourceName"]]) or "unnamed"
                resource_type   = safe_str(row[h["ResourceType"]]) or "Unknown"
                charge_date     = excel_date_to_str(row[h["ChargePeriodStart"]])
                charge_period_end = excel_date_to_str(row[h["ChargePeriodEnd"]])
                billed_cost     = safe_float(row[h["BilledCost"]])
                effective_cost  = safe_float(row[h["EffectiveCost"]])
                list_cost       = safe_float(row[h["ListCost"]])
                currency        = safe_str(row[h["BillingCurrency"]]) or "USD"
                charge_category = safe_str(row[h["ChargeCategory"]])
                charge_desc     = safe_str(row[h["ChargeDescription"]])
                consumed_qty    = safe_float(row[h["ConsumedQuantity"]])
                consumed_unit   = safe_str(row[h["ConsumedUnit"]])
                pricing_cat     = safe_str(row[h["PricingCategory"]])
                tags            = safe_str(row[h["Tags"]])

                service_key     = f"AWS::{slugify(service_name)}"
                location_key    = f"AWS::{slugify(region_name)}"
                resource_key    = f"AWS::{slugify(resource_name)}::{slugify(resource_type)}"
                record_id       = f"AWS-{r}-{uuid.uuid4().hex[:8]}"
                text_for_embed  = (
                    f"AWS {service_name} {service_category} {region_name} "
                    f"{resource_type} {charge_desc}"
                )

                ingest_row(session, {
                    "provider_name": provider_name,
                    "account_id": account_id, "account_name": account_name,
                    "service_key": service_key, "service_name": service_name,
                    "service_category": service_category,
                    "service_description": charge_desc,
                    "text_for_embed": text_for_embed,
                    "location_key": location_key, "region_id": region_id,
                    "region_name": region_name,
                    "resource_key": resource_key, "resource_name": resource_name,
                    "resource_type": resource_type,
                    "record_id": record_id,
                    "charge_date": charge_date, "charge_period_end": charge_period_end,
                    "billed_cost": billed_cost, "effective_cost": effective_cost,
                    "list_cost": list_cost, "currency": currency,
                    "charge_category": charge_category,
                    "charge_description": charge_desc,
                    "consumed_quantity": consumed_qty,
                    "consumed_unit": consumed_unit,
                    "pricing_category": pricing_cat, "tags": tags,
                })
                total += 1
                if total % 100 == 0:
                    print(f"  AWS: {total} rows ingested…")
            except Exception as e:
                errors += 1
                print(f"  ⚠️  AWS row {r} error: {e}")
    print(f"✅ AWS ingestion complete: {total} rows, {errors} errors")


# ──────────────────────────────────────────────────────────────
# Azure ingestion
# ──────────────────────────────────────────────────────────────
def ingest_azure(driver):
    wb = xlrd.open_workbook(str(AZURE_XLS))
    ws = wb.sheet_by_index(0)
    headers = [str(ws.cell_value(0, c)) for c in range(ws.ncols)]
    h = {v: i for i, v in enumerate(headers)}

    total, errors = 0, 0
    with driver.session() as session:
        for r in range(1, ws.nrows):
            row = ws.row_values(r)
            try:
                provider_name   = "Azure"
                account_id      = safe_str(row[h["subaccountid"]]) or "azure-unknown"
                account_name    = safe_str(row[h["subaccountname"]]) or account_id
                service_name    = safe_str(row[h["servicename"]]) or "Unknown Service"
                service_category= safe_str(row[h["servicecategory"]]) or "Other"
                region_id       = safe_str(row[h["regionid"]])
                region_name     = safe_str(row[h["regionname"]]) or "Global"
                resource_name   = safe_str(row[h["resourcename"]]) or "unnamed"
                resource_type   = safe_str(row[h["resourcetype"]]) or "Unknown"
                charge_date     = excel_date_to_str(row[h["chargeperiodstart"]])
                charge_period_end = excel_date_to_str(row[h["chargeperiodend"]])
                billed_cost     = safe_float(row[h["billedcost"]])
                effective_cost  = safe_float(row[h["effectivecost"]])
                list_cost       = safe_float(row[h["listcost"]])
                currency        = safe_str(row[h["billingcurrency"]]) or "AUD"
                charge_category = safe_str(row[h["chargecategory"]])
                charge_desc     = safe_str(row[h["chargedescription"]])
                consumed_qty    = safe_float(row[h["consumedquantity"]])
                consumed_unit   = safe_str(row[h["consumedunit"]])
                pricing_cat     = safe_str(row[h["pricingcategory"]])
                tags            = safe_str(row[h["tags"]])

                service_key     = f"Azure::{slugify(service_name)}"
                location_key    = f"Azure::{slugify(region_name)}"
                resource_key    = f"Azure::{slugify(resource_name)}::{slugify(resource_type)}"
                record_id       = f"AZ-{r}-{uuid.uuid4().hex[:8]}"
                text_for_embed  = (
                    f"Azure {service_name} {service_category} {region_name} "
                    f"{resource_type} {charge_desc}"
                )

                ingest_row(session, {
                    "provider_name": provider_name,
                    "account_id": account_id, "account_name": account_name,
                    "service_key": service_key, "service_name": service_name,
                    "service_category": service_category,
                    "service_description": charge_desc,
                    "text_for_embed": text_for_embed,
                    "location_key": location_key, "region_id": region_id,
                    "region_name": region_name,
                    "resource_key": resource_key, "resource_name": resource_name,
                    "resource_type": resource_type,
                    "record_id": record_id,
                    "charge_date": charge_date, "charge_period_end": charge_period_end,
                    "billed_cost": billed_cost, "effective_cost": effective_cost,
                    "list_cost": list_cost, "currency": currency,
                    "charge_category": charge_category,
                    "charge_description": charge_desc,
                    "consumed_quantity": consumed_qty,
                    "consumed_unit": consumed_unit,
                    "pricing_category": pricing_cat, "tags": tags,
                })
                total += 1
                if total % 100 == 0:
                    print(f"  Azure: {total} rows ingested…")
            except Exception as e:
                errors += 1
                print(f"  ⚠️  Azure row {r} error: {e}")
    print(f"✅ Azure ingestion complete: {total} rows, {errors} errors")


# ──────────────────────────────────────────────────────────────
# Stats
# ──────────────────────────────────────────────────────────────
def get_stats(driver):
    with driver.session() as session:
        result = session.run("""
            MATCH (n) RETURN labels(n)[0] AS label, count(n) AS cnt
            ORDER BY cnt DESC
        """)
        return {r["label"]: r["cnt"] for r in result}


def get_relationship_stats(driver):
    with driver.session() as session:
        result = session.run("""
            MATCH ()-[r]->() RETURN type(r) AS rel, count(r) AS cnt ORDER BY cnt DESC
        """)
        return {r["rel"]: r["cnt"] for r in result}


# ──────────────────────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("🔌 Connecting to Neo4j…")
    driver = get_driver()
    driver.verify_connectivity()
    print("✅ Connected to Neo4j")

    print("\n📐 Setting up schema…")
    setup_schema(driver)

    print("\n🔄 Ingesting AWS billing data…")
    ingest_aws(driver)

    print("\n🔄 Ingesting Azure billing data…")
    ingest_azure(driver)

    print("\n📊 Graph statistics:")
    stats = get_stats(driver)
    for label, cnt in stats.items():
        print(f"  {label}: {cnt} nodes")

    rstats = get_relationship_stats(driver)
    print("\n🔗 Relationship counts:")
    for rel, cnt in rstats.items():
        print(f"  {rel}: {cnt}")

    driver.close()
    print("\n🎉 Ingestion complete!")
