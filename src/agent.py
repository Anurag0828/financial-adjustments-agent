"""
Financial Adjustments Agent
============================
Core components:
  - DataLoader:     Reads JSON and CSV input files
  - Validator:      8 deterministic accounting rules (NO AI for math)
  - LLMExplainer:   AI-powered plain-English rejection drafts
  - EmailService:   SMTP email delivery for rejected entries
"""

import json
import csv
import os
import smtplib
from datetime import datetime
from typing import List, Dict, Set
from email.message import EmailMessage
from dotenv import load_dotenv

# Load .env for email credentials
load_dotenv()


# ─────────────────────────────────────────────────────────────
# DATA LOADER
# ─────────────────────────────────────────────────────────────
class DataLoader:
    """Loads and parses input files."""

    @staticmethod
    def load_json(filepath: str) -> Dict:
        with open(filepath, 'r', encoding='utf-8') as f:
            return json.load(f)

    @staticmethod
    def load_chart_of_accounts(filepath: str) -> Dict[str, Dict]:
        """
        Returns a dict keyed by account_code.
        Each value is the full row (account_name, account_type, etc.)
        so we can check if an account is a 'Header' type.
        """
        accounts = {}
        with open(filepath, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                code = row['account_code'].strip()
                accounts[code] = {
                    'name': row['account_name'].strip(),
                    'type': row['account_type'].strip(),
                    'statement': row.get('statement', '').strip(),
                    'normal_balance': row.get('normal_balance', '').strip(),
                }
        return accounts


# ─────────────────────────────────────────────────────────────
# VALIDATOR — 8 Deterministic Accounting Rules
# ─────────────────────────────────────────────────────────────
class Validator:
    """
    Runs strict, deterministic accounting checks.
    NO AI is used here — every rule is pure Python math/logic.
    """

    def __init__(self, coa: Dict[str, Dict], period: str = ""):
        self.coa = coa                              # Full COA dict
        self.valid_codes = set(coa.keys())           # Set of valid account codes
        self.header_codes = {                        # Accounts you can't post to
            code for code, info in coa.items()
            if info['type'] == 'Header'
        }
        self.period = period                         # e.g. "2024-Q4"

    def validate_entry(self, entry: Dict) -> List[Dict]:
        """
        Runs all 8 checks on a journal entry.
        Returns a list of error dicts: [{"rule": ..., "detail": ...}]
        If empty, the entry is clean.
        """
        errors = []
        lines = entry.get('lines', [])

        # ── Rule 1: Double-Entry Balance ──────────────────────
        # The #1 law of accounting: Total Debits MUST equal Total Credits.
        total_debits = sum(line.get('debit', 0.0) for line in lines)
        total_credits = sum(line.get('credit', 0.0) for line in lines)
        diff = abs(total_debits - total_credits)

        if diff > 0.01:
            errors.append({
                "rule": "BALANCE_CHECK",
                "detail": f"Debits (${total_debits:,.2f}) != Credits (${total_credits:,.2f}). Off by ${diff:,.2f}."
            })

        # ── Rule 2: Account Existence ─────────────────────────
        # Every account code used must exist in the official Chart of Accounts.
        for line in lines:
            acc = str(line.get('account', '')).strip()
            if acc not in self.valid_codes:
                errors.append({
                    "rule": "ACCOUNT_NOT_FOUND",
                    "detail": f"Account '{acc}' does not exist in the Chart of Accounts."
                })

        # ── Rule 3: No Posting to Header Accounts ─────────────
        # Header accounts (like "1000 Total Assets") are grouping labels.
        # You cannot post real money to them.
        for line in lines:
            acc = str(line.get('account', '')).strip()
            if acc in self.header_codes:
                acc_name = self.coa[acc]['name']
                errors.append({
                    "rule": "HEADER_ACCOUNT_POSTING",
                    "detail": f"Account '{acc}' ({acc_name}) is a Header/summary account. You cannot post journal entries to summary accounts."
                })

        # ── Rule 4: Self-Cancelling / Circular Entry ──────────
        # If you debit and credit the SAME account for the SAME amount,
        # the entry does nothing. This is a red flag for IC circular entries.
        account_nets = {}
        for line in lines:
            acc = str(line.get('account', '')).strip()
            net = line.get('debit', 0.0) - line.get('credit', 0.0)
            account_nets[acc] = account_nets.get(acc, 0.0) + net

        for acc, net in account_nets.items():
            if abs(net) < 0.01 and acc in self.valid_codes:
                # This account was used on both sides and nets to zero
                debit_sum = sum(l.get('debit', 0.0) for l in lines if str(l.get('account', '')).strip() == acc)
                if debit_sum > 0:  # Only flag if there were actual amounts (not just zeros)
                    acc_name = self.coa.get(acc, {}).get('name', acc)
                    errors.append({
                        "rule": "SELF_CANCELLING_ENTRY",
                        "detail": f"Account '{acc}' ({acc_name}) is both debited and credited for the same net amount. This entry has no economic effect — possible circular intercompany entry."
                    })

        # ── Rule 5: Negative Amounts ──────────────────────────
        # Debits and credits must always be >= 0 in accounting.
        for i, line in enumerate(lines):
            if line.get('debit', 0.0) < 0:
                errors.append({
                    "rule": "NEGATIVE_AMOUNT",
                    "detail": f"Line {i+1}: Debit amount is negative (${line['debit']:,.2f}). Debits must be >= 0."
                })
            if line.get('credit', 0.0) < 0:
                errors.append({
                    "rule": "NEGATIVE_AMOUNT",
                    "detail": f"Line {i+1}: Credit amount is negative (${line['credit']:,.2f}). Credits must be >= 0."
                })

        # ── Rule 6: Single-Sided Lines ────────────────────────
        # A single line should be EITHER a debit OR a credit, never both.
        for i, line in enumerate(lines):
            if line.get('debit', 0.0) > 0 and line.get('credit', 0.0) > 0:
                errors.append({
                    "rule": "DUAL_SIDED_LINE",
                    "detail": f"Line {i+1}: Has both debit (${line['debit']:,.2f}) AND credit (${line['credit']:,.2f}). Each line must be one-sided."
                })

        # ── Rule 7: Zero-Value Lines ──────────────────────────
        # A line with $0 debit and $0 credit is useless and should be flagged.
        for i, line in enumerate(lines):
            if line.get('debit', 0.0) == 0 and line.get('credit', 0.0) == 0:
                errors.append({
                    "rule": "ZERO_VALUE_LINE",
                    "detail": f"Line {i+1} (Account '{line.get('account', '')}'): Both debit and credit are $0. This line has no financial impact."
                })

        # ── Rule 8: Date Within Reporting Period ──────────────
        # If the file says period is "2024-Q4", entries should be Oct-Dec 2024.
        entry_date_str = entry.get('date', '')
        if entry_date_str and self.period:
            try:
                entry_date = datetime.strptime(entry_date_str, '%Y-%m-%d')
                period_valid = self._is_date_in_period(entry_date)
                if not period_valid:
                    errors.append({
                        "rule": "DATE_OUT_OF_PERIOD",
                        "detail": f"Entry date '{entry_date_str}' falls outside the reporting period '{self.period}'."
                    })
            except ValueError:
                errors.append({
                    "rule": "INVALID_DATE_FORMAT",
                    "detail": f"Entry date '{entry_date_str}' is not a valid date (expected YYYY-MM-DD)."
                })

        return errors

    def _is_date_in_period(self, dt: datetime) -> bool:
        """Check if a date falls within the stated period (e.g. '2024-Q4')."""
        try:
            if '-Q' in self.period:
                year, quarter = self.period.split('-Q')
                year = int(year)
                quarter = int(quarter)
                quarter_start_month = (quarter - 1) * 3 + 1
                quarter_end_month = quarter * 3
                return (dt.year == year and
                        quarter_start_month <= dt.month <= quarter_end_month)
        except (ValueError, IndexError):
            pass
        return True  # If we can't parse the period, don't block the entry


# ─────────────────────────────────────────────────────────────
# LLM EXPLAINER — AI-Powered Rejection Emails (NVIDIA API)
# ─────────────────────────────────────────────────────────────
class LLMExplainer:
    """
    Takes a batch of rejected entries and generates a single, consolidated 
    summary email using a real LLM via the NVIDIA API.
    Falls back to a smart mock if the API is unavailable.
    """

    def __init__(self):
        self.api_key = os.getenv("NVIDIA_API_KEY")
        self.api_url = os.getenv("NVIDIA_API_URL", "https://integrate.api.nvidia.com/v1/chat/completions")
        self.model = os.getenv("NVIDIA_MODEL", "openai/gpt-oss-120b")
        self.use_real_llm = bool(self.api_key)

        if self.use_real_llm:
            print("  [LLM] NVIDIA API key found — using real LLM for batch explanation.")
        else:
            print("  [LLM] No API key found — using mock explainer as fallback.")

    def _call_llm(self, prompt: str) -> str:
        """Calls the NVIDIA-hosted LLM API and returns the response text."""
        import requests

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json",
            "Content-Type": "application/json"
        }

        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 1024,
            "temperature": 0.7,
            "top_p": 0.9,
            "stream": False,
        }

        response = requests.post(self.api_url, headers=headers, json=payload, timeout=90)
        response.raise_for_status()
        data = response.json()
        return data["choices"][0]["message"]["content"]

    def explain_batch_rejections(self, rejected_log: List[Dict]) -> str:
        """Generates a plain-English summary email for all rejected entries at once."""

        if not rejected_log:
            return "Good news! All journal entries passed validation."

        # Build a structured summary of ALL rejections
        batch_summary = ""
        for record in rejected_log:
            entry_id = record['entry_id']
            desc = record['original_entry'].get('description', '')
            errors = record['python_errors']
            
            batch_summary += f"Entry {entry_id} ('{desc}'):\n"
            for e in errors:
                batch_summary += f"  - [{e['rule']}] {e['detail']}\n"
            batch_summary += "\n"

        prompt = (
            f"You are a Senior Accountant reviewing a batch of rejected journal entries.\n\n"
            f"The following {len(rejected_log)} entries failed our automated validation checks:\n\n"
            f"{batch_summary}\n"
            f"Draft a highly structured, professional summary email to the finance team using the following exact layout:\n\n"
            f"Subject: Action Required — {len(rejected_log)} Journal Entries Rejected\n\n"
            f"Hi Finance Team,\n\n"
            f"[1-2 sentences acknowledging the batch failure and noting that the detailed CSV report is attached.]\n\n"
            f"KEY ISSUES DETECTED:\n"
            f"[Provide a bulleted list of the common themes or most critical errors found. For each bullet, state the error type and provide one specific, actionable piece of advice (e.g., if there's an unbalanced entry, suggest checking the math or a missing tax line). Use clear, jargon-free English.]\n\n"
            f"NEXT STEPS:\n"
            f"[1 sentence reminding them to review the attached CSV, correct the source data, and resubmit.]\n\n"
            f"Best regards,\n"
            f"Automated Adjustments Agent"
        )

        # Try the real LLM first, fall back to mock if it fails
        if self.use_real_llm:
            try:
                return self._call_llm(prompt)
            except Exception as e:
                print(f"    ⚠️ [LLM Error] API call failed: {e}. Falling back to mock.")

        # ─── FALLBACK: Smart Mock Implementation ────────────────
        email = f"Subject: Action Required — {len(rejected_log)} Journal Entries Rejected\n"
        email += f"{'─' * 50}\n\n"
        email += f"Hi Finance Team,\n\n"
        email += f"We processed the latest batch of manual adjustments, and unfortunately, {len(rejected_log)} entries failed our automated validation checks. A detailed CSV report containing the exact errors for each entry is attached to this email.\n\n"
        email += f"KEY ISSUES DETECTED:\n"
        
        # Pick out a few unique rules to mention
        rules_found = set()
        for record in rejected_log:
            for err in record['python_errors']:
                rules_found.add(err['rule'])
                
        if "BALANCE_CHECK" in rules_found:
            email += f"- Unbalanced Entries: Some entries have debits that do not equal credits. Please ensure your lines balance to exactly $0.00.\n"
        if "ACCOUNT_NOT_FOUND" in rules_found:
            email += f"- Invalid Accounts: We found account codes that do not exist in the Chart of Accounts. Please verify the account strings against the active COA.\n"
        if "SELF_CANCELLING_ENTRY" in rules_found:
            email += f"- Circular Entries: We detected entries that debit and credit the same account, resulting in zero net effect. If this is an IC settlement, each entity should book their own side separately.\n"
            
        email += f"\nNEXT STEPS:\n"
        email += f"Please review the attached report, correct the entries in your source system, and resubmit.\n\n"
        email += f"Best regards,\n"
        email += f"Automated Adjustments Agent"
        return email

    def _suggest_similar_accounts(self, bad_code: str) -> str:
        """Simple heuristic: suggest accounts with the same first 2 digits."""
        prefix = bad_code[:2] if len(bad_code) >= 2 else ""
        if prefix:
            return f"Try accounts starting with '{prefix}xx' in your Chart of Accounts"
        return ""


# ─────────────────────────────────────────────────────────────
# EMAIL SERVICE — SMTP Delivery
# ─────────────────────────────────────────────────────────────
class EmailService:
    """Sends rejection emails via SMTP using credentials from .env, with attachments."""

    @staticmethod
    def send_summary_email(ai_draft: str, attachment_path: str):
        import mimetypes
        
        smtp_server = os.getenv("SMTP_SERVER", "smtp.gmail.com")
        smtp_port = int(os.getenv("SMTP_PORT", 587))
        sender_email = os.getenv("SENDER_EMAIL")
        sender_password = os.getenv("SENDER_PASSWORD")
        receiver_email = os.getenv("RECEIVER_EMAIL")

        if not all([sender_email, sender_password, receiver_email]):
            print(f"    📧 [Email Skipped] No SMTP credentials in .env — summary email saved to audit log only.")
            return

        msg = EmailMessage()
        
        # Convert simple markdown to HTML so bold text and line breaks render correctly in Gmail
        import re
        html_content = ai_draft.replace('\n', '<br>')
        html_content = re.sub(r'\*\*(.*?)\*\*', r'<b>\1</b>', html_content)
        
        msg.set_content(ai_draft)  # Plain text fallback
        msg.add_alternative(html_content, subtype='html')
        
        msg['Subject'] = f"Action Required: Journal Entry Batch Rejections"
        msg['From'] = sender_email
        msg['To'] = receiver_email
        
        # Attach the CSV file
        if os.path.exists(attachment_path):
            ctype, encoding = mimetypes.guess_type(attachment_path)
            if ctype is None or encoding is not None:
                ctype = 'application/octet-stream'
            maintype, subtype = ctype.split('/', 1)
            
            with open(attachment_path, 'rb') as fp:
                msg.add_attachment(fp.read(),
                                   maintype=maintype,
                                   subtype=subtype,
                                   filename=os.path.basename(attachment_path))

        try:
            with smtplib.SMTP(smtp_server, smtp_port) as server:
                server.starttls()
                server.login(sender_email, sender_password)
                server.send_message(msg)
            print(f"    📧 [Email Sent] Summary email with attachment sent to {receiver_email}.")
        except Exception as e:
            print(f"    📧 [Email Failed] Could not send summary email: {e}")
