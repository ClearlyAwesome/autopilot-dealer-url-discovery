"""Stage open-data candidates without modifying the production crawler queue."""
import csv
import json
from pathlib import Path
import duckdb

RELEASE = "2026-11-18.0"
URL = f"s3://overturemaps-us-west-2/release/{RELEASE}/theme=places/type=place/*"

def main():
    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs; SET s3_region='us-west-2'")
    con.execute("INSTALL spatial; LOAD spatial")
    sql = """
    SELECT id AS source_id, names.primary AS name, taxonomy.primary AS category,
           confidence, addresses[1].freeform AS street,
           addresses[1].locality AS city, addresses[1].region AS state,
           addresses[1].postcode AS zip, addresses[1].country AS country,
           websites[1] AS website, phones[1] AS phone, emails[1] AS email,
           CAST(sources AS JSON) AS provenance
    FROM read_parquet(?)
    WHERE addresses[1].country = 'US'
      AND regexp_matches(lower(taxonomy.primary), '(car|auto|automobile|truck|vehicle).*(dealer|dealership)|^used_car_dealer$')
    """
    cur = con.execute(sql, [URL])
    fields = [d[0] for d in cur.description]
    out = Path("expansion/overture-us-candidates.csv")
    out.parent.mkdir(exist_ok=True)
    count = 0
    with out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(fields + ["release", "review_status"])
        while batch := cur.fetchmany(1000):
            for row in batch:
                writer.writerow([*row, RELEASE, "pending"])
                count += 1
    Path("expansion/progress.json").write_text(json.dumps({"source":"Overture Maps Places","release":RELEASE,"candidate_count":count,"status":"staged_not_verified_or_deduplicated"}, indent=2))
    print(f"Staged {count} candidates")

if __name__ == "__main__":
    main()
