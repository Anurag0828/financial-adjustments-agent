# Financial Reporting System: Manual Adjustments Agent ("The Bouncer")

## Overview
This project implements the **Manual Adjustments Agent** (Worker 2) of a broader Orchestrator-Worker financial reporting system. It acts as a deterministic "Bouncer" for journal entries — ensuring that only mathematically sound, valid adjustments enter the reporting pipeline.

The system uses **strict Python-based validation** for all accounting math (8 deterministic rules), and only leverages an **LLM (NVIDIA API)** as a *Translation Layer* to draft plain-English, actionable feedback emails for the finance team when entries are rejected. This design was a deliberate architectural decision: LLMs hallucinate math; Python doesn't.

## Key Features
- **8 Deterministic Validation Rules:** Double-entry balancing, account existence (O(1) set lookups), header-account posting prevention, circular IC entry detection, negative amounts, single-sided lines, zero-value lines, and period-bound date validation.
- **Real LLM Integration:** Uses the NVIDIA API (`openai/gpt-oss-120b`) to reason about financial errors and generate batch summary emails. Falls back to a smart mock if the API is unavailable — zero downtime guaranteed.
- **Batch Rejection Report:** Generates a `rejections_report.csv` file for all failed entries (not individual emails), mimicking how enterprise financial systems handle exceptions.
- **Live SMTP Email with Attachment:** Sends a single summary email with the CSV report attached via Google SMTP.
- **Dual GUI File Picker:** Uses `tkinter` to prompt the user to select both the `manual_adjustments.json` and `chart_of_accounts.csv` files via native OS dialogs.
- **Full Audit Trail:** Outputs `approved_entries.json` and `audit_log_rejections.json` with timestamps, error codes, and the AI's explanation for every decision.

## Repository Structure
```
prototype/
├── Architecture.md          # System design document (Deliverable 4.1)
├── Reflection.md            # One-page reflection (Deliverable 4.3)
├── README.md                # This file
├── .env.example             # Template for environment variables
├── .gitignore               # Protects secrets from version control
├── requirements.txt         # Python dependencies
├── inputs/                  # Messy mock data (provided with assignment)
│   ├── manual_adjustments.json
│   └── chart_of_accounts.csv
├── output/                  # Generated artifacts from the latest run
│   ├── approved_entries.json
│   ├── audit_log_rejections.json
│   └── rejections_report.csv
└── src/
    ├── __init__.py
    ├── agent.py              # Core: DataLoader, Validator, LLMExplainer, EmailService
    └── main.py               # Pipeline orchestrator
```

## Quick Start

### Prerequisites
- Python 3.9+

### Setup
```bash
# 1. Clone the repo
git clone <repo-url>
cd prototype

# 2. Create a virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\Activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment variables
cp .env.example .env
# Edit .env with your NVIDIA API key and Gmail App Password
```

### Run
```bash
python src/main.py
```
Two file picker dialogs will open. Select:
1. `inputs/manual_adjustments.json`
2. `inputs/chart_of_accounts.csv`

The pipeline will validate all 10 entries, generate a CSV rejection report, call the LLM for a summary, and email it to the configured recipient.

## How I Used AI Tools
- **Antigravity (AI Coding Agent):** Used for scaffolding, iterating on validation rules, and prompt engineering.
- **Where AI helped:** Generating boilerplate (SMTP, file pickers) and thinking through edge cases like the Header Account rule.
- **Where I overrode AI:** The AI initially suggested using the LLM for balance checks. I rejected this because `28500 != 25000` is a math fact, not a judgment call.

See `Reflection.md` for the full write-up.

## Technical Challenges
1. **API Timeouts:** The NVIDIA LLM model timed out at 30s. Fixed with a 90s timeout + automatic fallback to a deterministic mock.
2. **LLM Math Hallucinations:** Solved by strictly decoupling validation (Python) from translation (LLM). The LLM only receives pre-calculated diffs.
3. **SMTP Authentication:** Gmail blocks basic auth. Solved with App Passwords stored in `.env`, protected by `.gitignore`.
