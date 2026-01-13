
import os
import sys
import json
import psycopg
from psycopg.rows import dict_row

# Configuration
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
                
                for t in templates:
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
                    update_str = ", ".join([f'{col} = EXCLUDED.{col}' for col in quoted_columns])

                    query = f"""
                        INSERT INTO website_templates ({columns_str})
                        VALUES ({placeholders_str})
                        ON CONFLICT (id) DO UPDATE SET 
                        {update_str}
                    """
                    dest_cur.execute(query, vals_list)
                
                print(f"✅ Migrated {len(templates)} templates.")

                # 3. Migrate Website Template Components
                print("Migrating website_template_components...")
                src_cur.execute("SELECT * FROM website_template_components")
                components = src_cur.fetchall()
                
                for c in components:
                    columns = list(c.keys())
                    vals_list = convert_values_for_insert(c)
                    
                    quoted_columns = [f'"{col}"' for col in columns]
                    placeholders = ", ".join(["%s"] * len(vals_list))
                    columns_str = ", ".join(quoted_columns)
                    update_str = ", ".join([f'{col} = EXCLUDED.{col}' for col in quoted_columns])
                    
                    query = f"""
                        INSERT INTO website_template_components ({columns_str})
                        VALUES ({placeholders})
                        ON CONFLICT ("websiteTemplateId", "filePath") DO UPDATE SET
                        {update_str}
                    """
                    dest_cur.execute(query, vals_list)
                
                print(f"✅ Migrated {len(components)} components.")
                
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
