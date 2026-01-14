
import os
import sys
import json
import psycopg
from psycopg.rows import dict_row


def _load_dotenv_file(path: str) -> None:
    """Minimal .env loader (no external deps).

    Loads KEY=VALUE lines into os.environ only if the key isn't already set.
    """
    if not path or not os.path.exists(path):
        return

    try:
        with open(path, "r", encoding="utf-8") as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line or line.startswith("#"):
                    continue
                if line.lower().startswith("export "):
                    line = line[7:].strip()
                if "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip()
                if not key:
                    continue
                if key in os.environ and os.environ.get(key):
                    continue
                # Strip wrapping quotes
                if (value.startswith('"') and value.endswith('"')) or (value.startswith("'") and value.endswith("'")):
                    value = value[1:-1]
                os.environ[key] = value
    except Exception:
        # Non-fatal: if parsing fails, fall back to plain environment.
        return


def _load_dotenvs() -> None:
    """Load env vars from common .env locations.

    This script is often invoked from repo root; we search relative paths.
    """
    script_dir = os.path.dirname(os.path.abspath(__file__))
    api_dir = os.path.abspath(os.path.join(script_dir, ".."))
    repo_root = os.path.abspath(os.path.join(api_dir, ".."))

    candidates = [
        os.path.join(os.getcwd(), ".env"),
        os.path.join(os.getcwd(), ".env.local"),
        os.path.join(api_dir, ".env"),
        os.path.join(api_dir, ".env.local"),
        os.path.join(repo_root, ".env"),
        os.path.join(repo_root, ".env.local"),
        os.path.join(repo_root, "apps", "api", ".env"),
        os.path.join(repo_root, "apps", "api", ".env.local"),
        os.path.join(repo_root, "apps", "web", ".env"),
        os.path.join(repo_root, "apps", "web", ".env.local"),
    ]

    for p in candidates:
        _load_dotenv_file(p)

# Configuration
_load_dotenvs()

SOURCE_URL = os.environ.get("SOURCE_DATABASE_URL", "")
DEST_URL = os.environ.get("DEST_DATABASE_URL", "")

if not SOURCE_URL or not DEST_URL:
    print("❌ Error: SOURCE_DATABASE_URL and DEST_DATABASE_URL environment variables must be set.")
    sys.exit(1)

def convert_values_for_insert(row_dict, json_fields=None):
    """Convert dict/list values to JSON strings for psycopg insertion.
    
    Args:
        row_dict: Dictionary of column:value pairs
        json_fields: Optional set of field names that should be JSON-stringified
    
    Returns:
        List of values ready for SQL insertion
    """
    vals = []
    for col, val in row_dict.items():
        if json_fields and col in json_fields and val is not None:
            vals.append(json.dumps(val))
        elif json_fields is None and isinstance(val, (dict, list)):
            vals.append(json.dumps(val))
        else:
            vals.append(val)
    return vals


def _fetch_dest_template_maps(dest_cur):
    """Build lookup maps from destination DB.

    Returns:
        (existing_ids_set, url_to_id_dict)
    """
    dest_cur.execute('SELECT id, "sourceUrl" FROM website_templates')
    rows = dest_cur.fetchall() or []

    existing_ids = set()
    url_to_id = {}
    for r in rows:
        # row_factory isn't dict for dest_conn; handle both tuple and mapping.
        if isinstance(r, dict):
            tid = r.get("id")
            url = r.get("sourceUrl")
        else:
            tid = r[0] if len(r) > 0 else None
            url = r[1] if len(r) > 1 else None

        if tid:
            existing_ids.add(tid)
        if url:
            url_to_id[str(url)] = tid

    return existing_ids, url_to_id

def migrate():
    print(f"🚀 Starting migration from lua_dev to lua_prod...")
    
    try:
        # Connect to both databases
        with psycopg.connect(SOURCE_URL, row_factory=dict_row) as src_conn, \
             psycopg.connect(DEST_URL) as dest_conn:
            
            with src_conn.cursor() as src_cur, dest_conn.cursor() as dest_cur:
                
                # 1. Enable pgvector in destination just in case
                print("Checking for pgvector extension in production...")
                dest_cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")
                dest_conn.commit()

                # 2. Migrate Website Templates
                print("Migrating website_templates...")
                # We select all columns. For the 'embedding' (vector) type, 
                # we cast it to string during selection and cast it back during insertion 
                # to avoid driver-specific type issues for only 10 rows.
                src_cur.execute("""
                    SELECT *, embedding::text as embedding_text 
                    FROM website_templates
                """)
                templates = src_cur.fetchall()

                # Idempotency by URL: if destination already has the template's sourceUrl,
                # do NOT insert/update it again. Instead, map the source template id to the
                # existing destination template id so we can safely migrate components.
                existing_dest_ids, dest_url_to_id = _fetch_dest_template_maps(dest_cur)
                template_id_map = {}

                inserted_templates = 0
                skipped_by_id = 0
                skipped_by_url = 0
                
                for t in templates:
                    src_template_id = t.get("id")
                    src_url = t.get("sourceUrl")

                    # If this exact id already exists, treat it as already migrated.
                    if src_template_id and src_template_id in existing_dest_ids:
                        template_id_map[src_template_id] = src_template_id
                        skipped_by_id += 1
                        continue

                    # If a template with the same sourceUrl already exists in dest, skip inserting
                    # and map source->dest for component migration.
                    if src_url and str(src_url) in dest_url_to_id:
                        template_id_map[src_template_id] = dest_url_to_id[str(src_url)]
                        skipped_by_url += 1
                        continue

                    # Remove the original embedding and replace with the text version for the insert
                    emb_text = t.pop('embedding_text')
                    t.pop('embedding') # remove the "Unsupported" binary field
                    
                    columns = list(t.keys())
                    # Convert only JSON-specific fields to JSON strings. 
                    # String[] fields (industries, tags) should stay as lists for psycopg.
                    json_fields = {'colorPalette', 'typography', 'vectorHints'}
                    vals_list = convert_values_for_insert(t, json_fields)
                    
                    if emb_text:
                        columns.append('embedding')
                        vals_list.append(emb_text)

                    # Quote column names for PostgreSQL case-sensitivity (e.g. "colorPalette")
                    quoted_columns = [f'"{c}"' for c in columns]
                    placeholders = []
                    for c in columns:
                        if c == 'embedding':
                            placeholders.append("%s::vector")
                        else:
                            placeholders.append("%s")
                    
                    columns_str = ", ".join(quoted_columns)
                    placeholders_str = ", ".join(placeholders)
                    
                    # For DO UPDATE SET, we need to map "col" = EXCLUDED."col"
                    query = f"""
                        INSERT INTO website_templates ({columns_str})
                        VALUES ({placeholders_str})
                        ON CONFLICT (id) DO NOTHING
                    """
                    dest_cur.execute(query, vals_list)

                    # Inserted (or at least now exists by id)
                    template_id_map[src_template_id] = src_template_id
                    inserted_templates += 1
                
                print(
                    f"✅ Templates: inserted={inserted_templates}, skipped_by_id={skipped_by_id}, skipped_by_url={skipped_by_url} (total_src={len(templates)})"
                )

                # 3. Migrate Website Template Components
                print("Migrating website_template_components...")
                src_cur.execute("SELECT * FROM website_template_components")
                components = src_cur.fetchall()

                inserted_components = 0
                skipped_components_conflict = 0
                skipped_components_no_template = 0
                
                for c in components:
                    src_tid = c.get("websiteTemplateId")
                    dest_tid = template_id_map.get(src_tid)

                    # If we couldn't map the template, skip to avoid foreign-key issues.
                    if not dest_tid:
                        skipped_components_no_template += 1
                        continue

                    # Re-point component to the destination template id.
                    c["websiteTemplateId"] = dest_tid

                    columns = list(c.keys())
                    vals_list = convert_values_for_insert(c)
                    
                    quoted_columns = [f'"{col}"' for col in columns]
                    placeholders = ", ".join(["%s"] * len(vals_list))
                    columns_str = ", ".join(quoted_columns)
                    update_str = ", ".join([f'{col} = EXCLUDED.{col}' for col in quoted_columns])
                    
                    query = f"""
                        INSERT INTO website_template_components ({columns_str})
                        VALUES ({placeholders})
                        ON CONFLICT ("websiteTemplateId", "filePath") DO NOTHING
                    """
                    dest_cur.execute(query, vals_list)

                    # rowcount is 1 if inserted, 0 if conflict/do-nothing
                    if getattr(dest_cur, "rowcount", 0) == 1:
                        inserted_components += 1
                    else:
                        skipped_components_conflict += 1
                
                print(
                    f"✅ Components: inserted={inserted_components}, skipped_existing={skipped_components_conflict}, skipped_no_template_map={skipped_components_no_template} (total_src={len(components)})"
                )
                
                dest_conn.commit()
                print("🎉 Migration completed successfully!")

    except psycopg.OperationalError as e:
        print(f"❌ Database connection failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    except psycopg.DatabaseError as e:
        print(f"❌ Database error during migration: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    except Exception as e:
        print(f"❌ Unexpected error during migration: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    migrate()
