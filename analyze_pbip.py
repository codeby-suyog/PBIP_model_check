import os
import re
import json
from datetime import datetime

# --- User Configuration ---
# Set the base folder path for your Power BI project here.
# Example: base_folder = r"C:\Users\YourUser\Documents\MyPowerBIProject"
base_folder = r"C:\Users\SUYOG\Downloads\New folder"

# Set the relative paths to the Semantic Model and Report folders within the base folder.
# You typically won't need to change these unless your project structure is unusual.
semantic_model_subfolder = "SHPMS.SemanticModel"
report_subfolder = "SHPMS.Report"
# --------------------------

def get_all_tmdl_files(base_path):
    """Recursively find all .tmdl files in the given base path."""
    tmdl_files = []
    for root, _, files in os.walk(base_path):
        for file in files:
            if file.endswith(".tmdl"):
                tmdl_files.append(os.path.join(root, file))
    return tmdl_files

def parse_tmdl_definitions(file_path):
    """Parse a .tmdl file to extract table, column, and measure names."""
    table_name = None
    columns = []
    measures = []
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()
        # Extract table name
        table_match = re.search(r'table\s+(\w+)', content)
        if table_match:
            table_name = table_match.group(1)

        # Extract column names
        column_matches = re.findall(r'column\s+(\w+)', content)
        for col in column_matches:
            columns.append(col)
        
        # Extract measure names
        measure_matches = re.findall(r'measure\s+(\w+)', content)
        for measure in measure_matches:
            measures.append(measure)

    return table_name, columns, measures

def parse_relationships_tmdl(file_path):
    """Parse relationships.tmdl to find columns used in relationships."""
    used_references = set()
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()
        # Find fromColumn and toColumn in relationships
        relationship_matches = re.findall(r'(?:fromColumn|toColumn):\s+(\w+\.\w+)', content)
        for col_ref in relationship_matches:
            used_references.add(col_ref)
    return used_references

def find_references_in_json(json_data, all_definitions_flat):
    """Recursively search for column and measure references in JSON data."""
    found_references = set()
    json_string = json.dumps(json_data)

    for definition in all_definitions_flat:
        # Simple string search for now. This can be improved with more sophisticated parsing
        if definition in json_string:
            found_references.add(definition)
    return found_references

def main():
    semantic_model_path = os.path.join(base_folder, semantic_model_subfolder)
    report_path = os.path.join(base_folder, report_subfolder)

    if not os.path.exists(semantic_model_path):
        print(f"Error: Semantic model path not found: {semantic_model_path}")
        return
    if not os.path.exists(report_path):
        print(f"Error: Report path not found: {report_path}")
        return

    all_tables_columns = {} # {table_name: [column1, column2, ...]}
    all_measures = {} # {table_name: [measure1, measure2, ...]} or {model_name: [measure1, ...]}
    all_definitions_flat = set() # {TableName.ColumnName, TableName.MeasureName, ...}

    # 1. Get all columns and measures from .tmdl files
    all_tmdl_files = get_all_tmdl_files(os.path.join(semantic_model_path, "definition"))
    for tmdl_file in all_tmdl_files:
        table_name, columns, measures = parse_tmdl_definitions(tmdl_file)
        if table_name:
            if columns:
                all_tables_columns[table_name] = columns
                for col in columns:
                    all_definitions_flat.add(f"{table_name}.{col}")
            if measures:
                all_measures[table_name] = measures
                for measure in measures:
                    all_definitions_flat.add(f"{table_name}.{measure}")
        elif measures: # Measures can also be defined at the model level (model.tmdl)
            model_name = "Model" # Assuming 'Model' for model-level measures
            if model_name not in all_measures:
                all_measures[model_name] = []
            all_measures[model_name].extend(measures)
            for measure in measures:
                all_definitions_flat.add(f"{model_name}.{measure}")


    # 2. Get references used in relationships
    relationships_file = os.path.join(semantic_model_path, "definition", "relationships.tmdl")
    used_in_relationships = parse_relationships_tmdl(relationships_file)

    # 3. Get references used in reports (visuals, etc.) and other TMDL files (for DAX expressions)
    all_used_references = set()
    all_used_references.update(used_in_relationships)

    # Search in all TMDL files for DAX expressions referencing other measures/columns
    for tmdl_file in all_tmdl_files:
        with open(tmdl_file, 'r', encoding='utf-8') as f:
            content = f.read()
            for definition in all_definitions_flat:
                # Look for direct references in the content (simplified)
                if re.search(r'\b' + re.escape(definition) + r'\b', content):
                    all_used_references.add(definition)

    # Search in all JSON files in the report for references
    for root, _, files in os.walk(report_path):
        for file in files:
            if file.endswith(".json"):
                json_file_path = os.path.join(root, file)
                try:
                    with open(json_file_path, 'r', encoding='utf-8') as f:
                        json_data = json.load(f)
                        found_refs = find_references_in_json(json_data, all_definitions_flat)
                        all_used_references.update(found_refs)
                except json.JSONDecodeError:
                    pass
                except Exception as e:
                    pass

    # Determine unused columns
    unused_columns_by_table = {}
    for table, columns in all_tables_columns.items():
        unused_columns_by_table[table] = []
        for col in columns:
            full_column_name = f"{table}.{col}"
            if full_column_name not in all_used_references:
                unused_columns_by_table[table].append(col)

    # Determine unused measures
    unused_measures_by_table = {}
    for table, measures in all_measures.items():
        unused_measures_by_table[table] = []
        for measure in measures:
            full_measure_name = f"{table}.{measure}"
            if full_measure_name not in all_used_references:
                unused_measures_by_table[table].append(measure)

    # Prepare results for output
    output_lines = []
    output_lines.append("Unused Definitions in Power BI Model:")
    output_lines.append("-------------------------------------")
    found_unused = False

    output_lines.append("\n--- Unused Columns ---")
    column_found = False
    for table, unused_cols in unused_columns_by_table.items():
        if unused_cols:
            column_found = True
            found_unused = True
            output_lines.append(f"Table: {table}")
            for col in unused_cols:
                output_lines.append(f"  - Column: {col}")
    if not column_found:
        output_lines.append("No unused columns found based on this analysis.")

    output_lines.append("\n--- Unused Measures ---")
    measure_found = False
    for table, unused_measures in unused_measures_by_table.items():
        if unused_measures:
            measure_found = True
            found_unused = True
            output_lines.append(f"Table/Model: {table}")
            for measure in unused_measures:
                output_lines.append(f"  - Measure: {measure}")
    if not measure_found:
        output_lines.append("No unused measures found based on this analysis.")

    output_lines.append("\n-------------------------------------")
    if not found_unused:
        output_lines.append("Overall: No unused columns or measures found.")

    # Generate dynamic filename
    current_time = datetime.now()
    timestamp_str = current_time.strftime("%d_%m_%y_%H_%M")
    output_filename = f"optimization_review_{timestamp_str}.txt"
    
    # Define the output directory within the base_folder
    output_dir = os.path.join(base_folder, "MODE_QC")
    os.makedirs(output_dir, exist_ok=True) # Create the directory if it doesn't exist
    output_file_path = os.path.join(output_dir, output_filename)

    with open(output_file_path, 'w', encoding='utf-8') as f:
        for line in output_lines:
            f.write(line + "\n")
    
    print(f"Analysis complete. Results saved to: {output_file_path}")


if __name__ == "__main__":
    main()
