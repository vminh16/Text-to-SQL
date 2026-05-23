import os
import sys
import json
import sqlite3
import hashlib
import re
from typing import Dict, Any, List

def calculate_schema_hash(schema_dict: Dict[str, Any]) -> str:
    """Computes a deterministic SHA256 hash of the schema metadata structure."""
    serialized = json.dumps(schema_dict, sort_keys=True)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()

def is_sensitive_column(column_name: str) -> bool:
    """Detects sensitive columns automatically using a security denylist regex."""
    sensitive_patterns = [
        r"pass(word)?", r"pwd", r"salary", r"phone", r"email", 
        r"citizen", r"address", r"card", r"token", r"key", r"secret", r"birth"
    ]
    combined_regex = re.compile("|".join(sensitive_patterns), re.IGNORECASE)
    return bool(combined_regex.search(column_name))

def extract_sqlite_metadata(db_path: str, db_id: str, schema_version: str = "1.0") -> Dict[str, Any]:
    """
    Scans a raw SQLite database and automatically generates a valid SchemaMetadata structure
    according to JSON Schema Draft-07 (v2.3 project specification).
    """
    if not os.path.exists(db_path):
        raise FileNotFoundError(f"Database file not found: {db_path}")

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # Get list of all tables (excluding system tables)
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';")
    tables = [row[0] for row in cursor.fetchall()]

    metadata_tables = []
    root_foreign_keys = []

    for table in tables:
        # Get primary keys and columns details using PRAGMA
        cursor.execute(f"PRAGMA table_info({table});")
        columns_info = cursor.fetchall()
        
        # Get foreign keys using PRAGMA
        cursor.execute(f"PRAGMA foreign_key_list({table});")
        fks_info = cursor.fetchall()

        # Build column maps
        cols_meta = []
        for col_info in columns_info:
            col_id, col_name, col_type, notnull, default_val, pk = col_info
            
            is_pk = bool(pk)
            is_sensitive = is_sensitive_column(col_name)
            is_categorical = False
            safe_values = []
            
            # Analyze Column Cardinality and Categorical Status
            if not is_sensitive:
                try:
                    cursor.execute(f"SELECT COUNT(DISTINCT [{col_name}]) FROM [{table}];")
                    cardinality = cursor.fetchone()[0]
                    
                    # If unique value count is small (< 20), classify as categorical
                    if 0 < cardinality < 20:
                        is_categorical = True
                        cursor.execute(f"SELECT DISTINCT [{col_name}] FROM [{table}] WHERE [{col_name}] IS NOT NULL LIMIT 20;")
                        safe_values = [row[0] for row in cursor.fetchall()]
                except Exception:
                    pass

            cols_meta.append({
                "name": col_name,
                "type": col_type.lower() or "string",
                "description": f"Field {col_name} in table {table}.",
                "is_primary_key": is_pk,
                "is_sensitive": is_sensitive,
                "is_categorical": is_categorical,
                "safe_values": safe_values,
                "value_aliases": []  # Empty array to be enriched offline by humans/dictionaries
            })

        metadata_tables.append({
            "table_name": table,
            "description": f"Data table for {table}.",
            "is_sensitive": any(col["is_sensitive"] for col in cols_meta),
            "columns": cols_meta
        })

        # Process foreign keys at table level and append to root list
        for fk in fks_info:
            fk_id, seq, to_table, from_col, to_col, on_update, on_delete, match = fk
            root_foreign_keys.append({
                "from_table": table,
                "from_column": from_col,
                "to_table": to_table,
                "to_column": to_col
            })

    conn.close()

    # Construct the JSON structure
    schema_draft = {
        "db_id": db_id,
        "schema_version": schema_version,
        "schema_hash": "placeholder",
        "tables": metadata_tables,
        "foreign_keys": root_foreign_keys
    }

    # Generate exact deterministic schema hash
    schema_draft["schema_hash"] = calculate_schema_hash(schema_draft)
    return schema_draft

def main():
    if len(sys.argv) < 4:
        print("Usage: python generate_schema_metadata.py <db_path> <db_id> <output_json_path>")
        sys.exit(1)

    db_path = sys.argv[1]
    db_id = sys.argv[2]
    output_path = sys.argv[3]

    try:
        print(f"[*] Scanning SQLite database at: {db_path}")
        schema_metadata = extract_sqlite_metadata(db_path, db_id)
        
        # Save output in pretty printed standard JSON
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(schema_metadata, f, indent=2, ensure_ascii=False)
            
        print(f"[+] Schema metadata successfully generated at: {output_path}")
        print(f"[+] Total tables scanned: {len(schema_metadata['tables'])}")
        print(f"[+] Schema hash generated: {schema_metadata['schema_hash']}")
        
    except Exception as e:
        print(f"[-] Error generating schema metadata: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
