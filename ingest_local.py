"""
ingest_local.py — Ingest AWS + Azure XLS data into local SQLite database.
                  No Neo4j or external services required.

Run: python src/ingest_local.py
"""

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

import xlrd
import uuid
import re
from local_db import setup_schema, clear_data, get_connection, upsert_row, get_stats

# Import shared helpers from ingest.py
from config import AWS_XLS, AZURE_XLS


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
    if not v:
        return ""
    try:
        from datetime import date
        f = float(v)
        d = date.fromordinal(int(f) + 693594)
        return d.strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        s = safe_str(v)
        m = re.match(r"(\d{4}-\d{2}-\d{2})", s)
        return m.group(1) if m else s[:10]


def slugify(text):
    return re.sub(r"[^a-zA-Z0-9_]", "_", safe_str(text).lower())[:80]


# ──────────────────────────────────────────────────────────────
# AWS Ingestion
# ──────────────────────────────────────────────────────────────
def ingest_aws():
    wb = xlrd.open_workbook(str(AWS_XLS))
    ws = wb.sheet_by_index(0)
    headers = [str(ws.cell_value(0, c)) for c in range(ws.ncols)]
    h = {v: i for i, v in enumerate(headers)}

    conn = get_connection()
    total, errors = 0, 0
    for r in range(1, ws.nrows):
        row = ws.row_values(r)
        try:
            upsert_row(conn, {
                "provider_name":    "AWS",
                "account_id":       safe_str(row[h["BillingAccountId"]]) or "aws-unknown",
                "account_name":     safe_str(row[h["BillingAccountName"]]) or "aws-unknown",
                "service_key":      f"AWS::{slugify(safe_str(row[h['ServiceName']]) or 'unknown')}",
                "service_name":     safe_str(row[h["ServiceName"]]) or "Unknown Service",
                "service_category": safe_str(row[h["ServiceCategory"]]) or "Other",
                "service_description": safe_str(row[h["ChargeDescription"]]),
                "text_for_embed":   f"AWS {safe_str(row[h['ServiceName']])} {safe_str(row[h['ServiceCategory']])} {safe_str(row[h['RegionName']])} {safe_str(row[h['ResourceType']])} {safe_str(row[h['ChargeDescription']])}",
                "location_key":     f"AWS::{slugify(safe_str(row[h['RegionName']]) or 'global')}",
                "region_id":        safe_str(row[h["RegionId"]]),
                "region_name":      safe_str(row[h["RegionName"]]) or "Global",
                "resource_key":     f"AWS::{slugify(safe_str(row[h['ResourceName']]) or 'unnamed')}::{slugify(safe_str(row[h['ResourceType']]) or 'unknown')}",
                "resource_name":    safe_str(row[h["ResourceName"]]) or "unnamed",
                "resource_type":    safe_str(row[h["ResourceType"]]) or "Unknown",
                "record_id":        f"AWS-{r}-{uuid.uuid4().hex[:8]}",
                "charge_date":      excel_date_to_str(row[h["ChargePeriodStart"]]),
                "charge_period_end":excel_date_to_str(row[h["ChargePeriodEnd"]]),
                "billed_cost":      safe_float(row[h["BilledCost"]]),
                "effective_cost":   safe_float(row[h["EffectiveCost"]]),
                "list_cost":        safe_float(row[h["ListCost"]]),
                "currency":         safe_str(row[h["BillingCurrency"]]) or "USD",
                "charge_category":  safe_str(row[h["ChargeCategory"]]),
                "charge_description": safe_str(row[h["ChargeDescription"]]),
                "consumed_quantity":safe_float(row[h["ConsumedQuantity"]]),
                "consumed_unit":    safe_str(row[h["ConsumedUnit"]]),
                "pricing_category": safe_str(row[h["PricingCategory"]]),
                "tags":             safe_str(row[h["Tags"]]),
            })
            total += 1
            if total % 200 == 0:
                conn.commit()
                print(f"  AWS: {total} rows ingested...")
        except Exception as e:
            errors += 1
            print(f"  AWS row {r} error: {e}")

    conn.commit()
    conn.close()
    print(f"[OK] AWS ingestion: {total} rows, {errors} errors")


# ──────────────────────────────────────────────────────────────
# Azure Ingestion
# ──────────────────────────────────────────────────────────────
def ingest_azure():
    wb = xlrd.open_workbook(str(AZURE_XLS))
    ws = wb.sheet_by_index(0)
    headers = [str(ws.cell_value(0, c)) for c in range(ws.ncols)]
    h = {v: i for i, v in enumerate(headers)}

    conn = get_connection()
    total, errors = 0, 0
    for r in range(1, ws.nrows):
        row = ws.row_values(r)
        try:
            upsert_row(conn, {
                "provider_name":    "Azure",
                "account_id":       safe_str(row[h["subaccountid"]]) or "azure-unknown",
                "account_name":     safe_str(row[h["subaccountname"]]) or "azure-unknown",
                "service_key":      f"Azure::{slugify(safe_str(row[h['servicename']]) or 'unknown')}",
                "service_name":     safe_str(row[h["servicename"]]) or "Unknown Service",
                "service_category": safe_str(row[h["servicecategory"]]) or "Other",
                "service_description": safe_str(row[h["chargedescription"]]),
                "text_for_embed":   f"Azure {safe_str(row[h['servicename']])} {safe_str(row[h['servicecategory']])} {safe_str(row[h['regionname']])} {safe_str(row[h['resourcetype']])} {safe_str(row[h['chargedescription']])}",
                "location_key":     f"Azure::{slugify(safe_str(row[h['regionname']]) or 'global')}",
                "region_id":        safe_str(row[h["regionid"]]),
                "region_name":      safe_str(row[h["regionname"]]) or "Global",
                "resource_key":     f"Azure::{slugify(safe_str(row[h['resourcename']]) or 'unnamed')}::{slugify(safe_str(row[h['resourcetype']]) or 'unknown')}",
                "resource_name":    safe_str(row[h["resourcename"]]) or "unnamed",
                "resource_type":    safe_str(row[h["resourcetype"]]) or "Unknown",
                "record_id":        f"AZ-{r}-{uuid.uuid4().hex[:8]}",
                "charge_date":      excel_date_to_str(row[h["chargeperiodstart"]]),
                "charge_period_end":excel_date_to_str(row[h["chargeperiodend"]]),
                "billed_cost":      safe_float(row[h["billedcost"]]),
                "effective_cost":   safe_float(row[h["effectivecost"]]),
                "list_cost":        safe_float(row[h["listcost"]]),
                "currency":         safe_str(row[h["billingcurrency"]]) or "AUD",
                "charge_category":  safe_str(row[h["chargecategory"]]),
                "charge_description": safe_str(row[h["chargedescription"]]),
                "consumed_quantity":safe_float(row[h["consumedquantity"]]),
                "consumed_unit":    safe_str(row[h["consumedunit"]]),
                "pricing_category": safe_str(row[h["pricingcategory"]]),
                "tags":             safe_str(row[h["tags"]]),
            })
            total += 1
            if total % 200 == 0:
                conn.commit()
                print(f"  Azure: {total} rows ingested...")
        except Exception as e:
            errors += 1
            print(f"  Azure row {r} error: {e}")

    conn.commit()
    conn.close()
    print(f"[OK] Azure ingestion: {total} rows, {errors} errors")


# ──────────────────────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("Setting up local SQLite database...")
    setup_schema()

    print("\nClearing existing data...")
    clear_data()

    print("\nIngesting AWS billing data...")
    ingest_aws()

    print("\nIngesting Azure billing data...")
    ingest_azure()

    print("\nDatabase statistics:")
    stats = get_stats()
    for table, count in stats.items():
        print(f"  {table}: {count:,} rows")

    print("\n[DONE] Local database ready at: data/cloud_costs.db")
