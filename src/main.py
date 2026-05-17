"""
Manual Adjustments Agent - Main Pipeline
=========================================
This script orchestrates the full validation pipeline:
1. Opens two GUI file pickers (one for adjustments JSON, one for COA CSV)
2. Validates each journal entry using deterministic accounting rules
3. Generates plain-English rejection emails using AI reasoning
4. Sends real emails via SMTP for rejected entries
5. Outputs approved_entries.json and audit_log_rejections.json
"""

import os
import sys
import json
import csv
import datetime as dt
from datetime import datetime
import tkinter as tk
from tkinter import filedialog, messagebox
from agent import DataLoader, Validator, LLMExplainer, EmailService


def select_file(title: str, file_type: str, file_ext: str) -> str:
    """Opens a native OS file picker and returns the selected path."""
    path = filedialog.askopenfilename(
        title=title,
        filetypes=[(file_type, file_ext), ("All Files", "*.*")]
    )
    if not path:
        messagebox.showwarning("No File Selected", f"You must select a {file_type}. Exiting.")
        sys.exit(0)
    return path


def main():
    print("=" * 60)
    print("  Financial Adjustments Agent - Validation Pipeline")
    print("=" * 60)
    print()

    # ── Step 1: Setup ──────────────────────────────────────────
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    output_dir = os.path.join(base_dir, 'output')
    os.makedirs(output_dir, exist_ok=True)

    # ── Step 2: File Selection (GUI) ───────────────────────────
    print("[Step 1] Please select your input files...\n")
    root = tk.Tk()
    root.withdraw()  # Hide the empty tkinter window

    # Pick Input 1: Manual Adjustments JSON
    je_path = select_file(
        title="Step 1 of 2: Select the Manual Adjustments JSON file",
        file_type="JSON Files",
        file_ext="*.json"
    )
    print(f"  Selected Adjustments: {je_path}")

    # Pick Input 2: Chart of Accounts CSV
    coa_path = select_file(
        title="Step 2 of 2: Select the Chart of Accounts CSV file",
        file_type="CSV Files",
        file_ext="*.csv"
    )
    print(f"  Selected COA:         {coa_path}")

    root.destroy()  # Clean up the tkinter instance
    print()

    # ── Step 3: Load Data ──────────────────────────────────────
    print("[Step 2] Loading and parsing input files...")
    coa = DataLoader.load_chart_of_accounts(coa_path)
    adjustments_data = DataLoader.load_json(je_path)
    entries = adjustments_data.get("entries", [])
    period = adjustments_data.get("period", "")
    print(f"  Period:          {period or 'Not specified'}")
    print(f"  Valid Accounts:  {len(coa)} loaded from COA")
    print(f"  Journal Entries: {len(entries)} to validate")
    print()

    # ── Step 4: Validate Each Entry ────────────────────────────
    print("[Step 3] Running deterministic validation checks...")
    print("-" * 50)

    validator = Validator(coa, period)
    explainer = LLMExplainer()

    approved_entries = []
    rejected_log = []

    for entry in entries:
        entry_id = entry.get("id", "Unknown")
        description = entry.get("description", "")
        print(f"  Validating {entry_id}: {description}")

        errors = validator.validate_entry(entry)

        if not errors:
            print(f"    ✓ APPROVED")
            approved_entries.append(entry)
        else:
            print(f"    ✗ REJECTED ({len(errors)} issue(s) found)")
            for err in errors:
                print(f"      - [{err['rule']}] {err['detail']}")

            # Build the audit trail record
            rejection_record = {
                "entry_id": entry_id,
                "status": "REJECTED",
                "timestamp": datetime.now().isoformat(),
                "python_errors": errors,
                "original_entry": entry
            }
            rejected_log.append(rejection_record)

    print("-" * 50)
    print()

    # ── Step 5: Generate Batch Report & Send Email ─────────────
    if rejected_log:
        print("[Step 4] Generating batch rejection report and emailing team...")
        
        # 1. Generate CSV
        csv_path = os.path.join(output_dir, 'rejections_report.csv')
        with open(csv_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(['Entry ID', 'Description', 'Error Rule', 'Error Detail', 'Timestamp'])
            for record in rejected_log:
                for err in record['python_errors']:
                    writer.writerow([
                        record['entry_id'],
                        record['original_entry'].get('description', ''),
                        err['rule'],
                        err['detail'],
                        record['timestamp']
                    ])
        print(f"  Generated CSV: {csv_path}")

        # 2. Get AI Summary
        ai_summary = explainer.explain_batch_rejections(rejected_log)

        # 3. Send Email
        EmailService.send_summary_email(ai_summary, csv_path)
        print()
    else:
        print("[Step 4] No rejections found. Skipping batch email.")
        print()

    # ── Step 6: Write JSON Output Files ────────────────────────
    print("[Step 5] Writing final JSON output files...")

    approved_out = os.path.join(output_dir, 'approved_entries.json')
    rejected_out = os.path.join(output_dir, 'audit_log_rejections.json')

    with open(approved_out, 'w', encoding='utf-8') as f:
        json.dump(approved_entries, f, indent=2)
    print(f"  Saved: {approved_out}")

    with open(rejected_out, 'w', encoding='utf-8') as f:
        json.dump(rejected_log, f, indent=2)
    print(f"  Saved: {rejected_out}")

    # ── Summary ────────────────────────────────────────────────
    print()
    print("=" * 60)
    print(f"  PIPELINE COMPLETE")
    print(f"  Approved: {len(approved_entries)} entries")
    print(f"  Rejected: {len(rejected_log)} entries")
    print("=" * 60)


if __name__ == "__main__":
    main()
