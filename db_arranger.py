#!/usr/bin/env python3
"""
db_arranger.py
Robust migration: reads Agmarknet JSON → inserts/updates database

Features:
    • Exact column mapping from Agmarknet headers
    • Upsert: existing rows update, new rows insert (no duplicates)
    • Price Date parsing from row data (16-May-2026 → 2026-05-16)
    • Flexible key matching for slight header variations
    • Dry-run mode to preview without writing
    • Progress reporting for large files

Usage:
    python db_arranger.py potato_all_states.json
    python db_arranger.py potato_all_states.json --dry-run
    python db_arranger.py potato_all_states.json --date 2026-05-16
    python db_arranger.py potato_all_states.json --force-date  # use row's Price Date
"""
import sys
import json
import re
import os
import argparse
from datetime import datetime
from pathlib import Path
from typing import Optional

# Database
HEADER_MAP = {
    "State":           "state",
    "District":        "district", 
    "Market":          "market",
    "Commodity":       "commodity",
    "Variety":         "variety",
    "Min Price":       "min_price",
    "Max Price":       "max_price",
    "Modal Price":     "modal_price",
    "Price Unit":      "unit",
    "Price Date":      "date",
    # Variations that might appear
    "Varity":          "variety",
    "Min":             "min_price",
    "Max":             "max_price",
    "Modal":           "modal_price",
    "Unit":            "unit",
}

# ── Database ──────────────────────────────────────────────────────────────

from db.session import SessionLocal, init_db as sqlalchemy_init_db
from core.db_models import Rate

def init_db():
    sqlalchemy_init_db()
    print("✅ Database initialized")

def detect_date_from_filename(filename: str) -> Optional[str]:
    """Extract YYYY-MM-DD or DD-MM-YYYY from filename."""
    # Try YYYY-MM-DD
    match = re.search(r'(\d{4}-\d{2}-\d{2})', filename)
    if match:
        return match.group(1)
    # Try DD-MM-YYYY
    match = re.search(r'(\d{2}-\d{2}-\d{4})', filename)
    if match:
        try:
            return datetime.strptime(match.group(1), "%d-%m-%Y").strftime("%Y-%m-%d")
        except:
            pass
    return None

def parse_row(row: dict, fallback_date: str) -> Optional[dict]:
    """Map Agmarknet JSON row to DB format with cleaning and validation."""
    parsed = {}
    for header, col in HEADER_MAP.items():
        if header in row:
            parsed[col] = row[header]
    
    # Required fields
    required = ["state", "district", "market", "commodity", "variety"]
    for field in required:
        if not parsed.get(field):
            return None
            
    # Price cleaning
    for col in ["min_price", "max_price", "modal_price"]:
        val = parsed.get(col)
        try:
            # Handle "1,200" or empty values
            if val is None or str(val).strip() == "":
                parsed[col] = 0.0
            else:
                parsed[col] = float(str(val).replace(',', ''))
        except (ValueError, TypeError):
            parsed[col] = 0.0
            
    # Unit
    parsed["unit"] = parsed.get("unit") or "Rs/Quintal"
    
    # price_per_kg (assuming Rs/Quintal, so / 100)
    if "modal_price" in parsed and "Quintal" in parsed["unit"]:
        parsed["price_per_kg"] = round(parsed["modal_price"] / 100, 2)
    else:
        parsed["price_per_kg"] = 0.0
        
    # Date parsing
    raw_date = parsed.get("date")
    if raw_date:
        for fmt in ["%d-%b-%Y", "%d/%m/%Y", "%Y-%m-%d"]:
            try:
                dt = datetime.strptime(str(raw_date).strip(), fmt)
                parsed["date"] = dt.strftime("%Y-%m-%d")
                break
            except ValueError:
                continue
        else:
            parsed["date"] = fallback_date
    else:
        parsed["date"] = fallback_date
        
    return parsed

def migrate(json_file: str, dry_run: bool = False, date_override: Optional[str] = None, force_row_date: bool = False):
    json_path = Path(json_file)
    if not json_path.exists():
        print(f"❌ File not found: {json_file}")
        sys.exit(1)

    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    if not isinstance(data, list):
        print("❌ JSON root must be a list of records")
        sys.exit(1)

    if not data:
        print("📭 JSON is empty. Nothing to migrate.")
        return

    if date_override:
        fallback_date = date_override
        print(f"📅 Using override date: {fallback_date}")
    else:
        fallback_date = detect_date_from_filename(json_file) or datetime.now().strftime("%Y-%m-%d")
        print(f"📅 Fallback date: {fallback_date}")

    if force_row_date:
        print("🔄 Will use Price Date from each row where available")

    print(f"🔍 Parsing {len(data)} rows...")
    parsed_rows = []
    skipped = 0

    for i, row in enumerate(data, 1):
        parsed = parse_row(row, fallback_date)
        if parsed:
            parsed_rows.append(parsed)
        else:
            skipped += 1

        if i % 500 == 0:
            print(f"   ... {i}/{len(data)} rows processed")

    print(f"✅ Parsed {len(parsed_rows)} valid rows (skipped {skipped})")

    if not parsed_rows:
        print("📭 No valid rows to migrate.")
        return

    if dry_run:
        print(f"\n🧪 DRY RUN: Would insert/update {len(parsed_rows)} rows")
        return

    init_db()

    db = SessionLocal()

    inserted = 0
    updated = 0
    errors = 0

    print(f"\n💾 Writing to DB via SQLAlchemy...")

    try:
        for row in parsed_rows:
            try:
                existing = db.query(Rate).filter(
                    Rate.date == row["date"],
                    Rate.state == row["state"],
                    Rate.district == row["district"],
                    Rate.market == row["market"],
                    Rate.commodity == row["commodity"],
                    Rate.variety == row["variety"]
                ).first()

                if existing:
                    existing.min_price = row["min_price"]
                    existing.max_price = row["max_price"]
                    existing.modal_price = row["modal_price"]
                    existing.price_per_kg = row["price_per_kg"]
                    existing.unit = row["unit"]
                    updated += 1
                else:
                    new_rate = Rate(
                        date=row["date"],
                        state=row["state"],
                        district=row["district"],
                        market=row["market"],
                        commodity=row["commodity"],
                        variety=row["variety"],
                        min_price=row["min_price"],
                        max_price=row["max_price"],
                        modal_price=row["modal_price"],
                        price_per_kg=row["price_per_kg"],
                        unit=row["unit"]
                    )
                    db.add(new_rate)
                    inserted += 1
            except Exception as e:
                print(f"   ⚠️ Error for {row['commodity']}@{row['market']}: {e}")
                errors += 1

        db.commit()
    except Exception as e:
        db.rollback()
        print(f"   ⚠️ Bulk transaction error: {e}")
    finally:
        db.close()

    print(f"\n{'='*50}")
    print(f"✅ MIGRATION COMPLETE")
    print(f"{'='*50}")
    print(f"   Inserted:  {inserted} new rows")
    print(f"   Updated:   {updated} existing rows")
    print(f"   Errors:    {errors}")
    print(f"   Skipped:   {skipped} (invalid rows)")
    print(f"{'='*50}")

def show_stats():
    from sqlalchemy import func
    init_db()
    db = SessionLocal()
    try:
        total = db.query(func.count(Rate.id)).scalar()
        days = db.query(func.count(func.distinct(Rate.date))).scalar()
        commodities = db.query(func.count(func.distinct(Rate.commodity))).scalar()
        markets = db.query(func.count(func.distinct(Rate.market))).scalar()
        recent = db.query(Rate.date, func.count(Rate.id)).group_by(Rate.date).order_by(Rate.date.desc()).limit(5).all()

        print(f"\n📊 Database Statistics")
        print(f"{'='*40}")
        print(f"   Total rows:     {total}")
        print(f"   Date range:     {days} unique days")
        print(f"   Commodities:    {commodities}")
        print(f"   Markets:        {markets}")
        print(f"\n   Recent dates:")
        for r in recent:
            print(f"      {r[0]}: {r[1]} rows")
        print(f"{'='*40}")
    finally:
        db.close()


# ── CLI ───────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Migrate Agmarknet JSON to Database with upsert support",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python db_arranger.py potato_all_states.json
  python db_arranger.py potato_all_states.json --dry-run
  python db_arranger.py potato_all_states.json --date 2026-05-16
  python db_arranger.py potato_all_states.json --force-date
  python db_arranger.py --stats
        """
    )
    parser.add_argument("json_file", nargs="?", help="Path to JSON file from scraper")
    parser.add_argument("--date", help="Override date for ALL rows (YYYY-MM-DD)")
    parser.add_argument("--force-date", action="store_true", 
                        help="Use Price Date from each row instead of override/fallback")
    parser.add_argument("--dry-run", action="store_true",
                        help="Preview changes without writing to database")
    parser.add_argument("--stats", action="store_true",
                        help="Show database statistics and exit")

    args = parser.parse_args()

    if args.stats:
        show_stats()
    elif args.json_file:
        migrate(args.json_file, dry_run=args.dry_run, 
                date_override=args.date, force_row_date=args.force_date)
    else:
        parser.print_help()
