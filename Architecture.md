# Architecture Document: Agentic Financial Reporting System

## 1. System Topology: The Orchestrator-Worker Model
For a financial statement generation system, reliability and auditability are paramount. Therefore, I have chosen an **Orchestrator with Sub-Agents** topology rather than a single autonomous agent. 

A single "God agent" given all the files and prompted to "generate financials" is dangerous because it hallucinates math and blends steps. By using an Orchestrator, we maintain strict control over the pipeline. The Orchestrator acts as a deterministic state machine, routing data to specialized, narrow-scope sub-agents only when LLM reasoning is required.

### The Sub-Agents
1. **The Mapper Agent:** Resolves ambiguous accounts and orphans by semantic similarity to the COA.
2. **The Adjustments Agent (The Bouncer):** Validates manual entries deterministically, and only uses the LLM to generate plain-English explanations for rejections.
3. **The Statement Builder Agent:** Formats the final numbers into standard accounting structures (BS/PL).
4. **The Verification Agent:** A separate LLM instance that critiques the Statement Builder's output (e.g., verifying Assets = Liabilities + Equity) before final output.

## 2. The Line Between Deterministic Code and LLM Reasoning
LLMs are powerful reasoning engines but terrible calculators. In this architecture, **math is strictly deterministic**.

*   **Deterministic Code Handles:** FX translation multiplication, trial balance aggregation, debit/credit balancing, intercompany math, and verifying if an account string exactly matches the COA.
*   **LLM Reasoning Handles:** Semantic matching of unmapped accounts (e.g., mapping "Holiday Party" to "Meals & Entertainment"), translating complex validation errors into human-readable instructions, and summarizing reconciliation deltas. 

The AI "earns its keep" by acting as an intelligent translation layer between rigid mathematical rules and human messiness, drastically reducing the time humans spend debugging rejected entries or mapping orphan accounts.

## 3. Handling Production Failure Modes
Production finance systems die from edge cases. Here is how the system handles the seeded defects:
*   **Hallucinated Account Mappings:** The Mapper Agent outputs a confidence score. If the score is below a strict threshold (e.g., 85%), the system quarantines the line item in a designated "Suspense Account" and triggers a human-in-the-loop (HITL) review. It never silently guesses.
*   **Debits ≠ Credits:** The Adjustments Agent uses rigid Python math. If an entry is unbalanced, the entire specific batch/entry is rejected and the LLM drafts an error explanation. It never attempts to "auto-plug" a difference to make it balance.
*   **Missing FX Rates:** The system alerts the user and halts translation for that specific currency pair, rather than hallucinating an exchange rate.
*   **Circular Intercompany Entries:** Deterministic graph-traversal logic identifies loops in intercompany accounts before the entry is permitted to post.

## 4. Validation and Self-Correction Loop
Before the final financial statements are presented, the **Verification Agent** performs a strict audit. It runs predefined checks:
1.  Does Total Assets equal Total Liabilities + Total Equity?
2.  Does the Net Income on the P&L match the Retained Earnings roll-forward on the Balance Sheet?

If a check fails, the Verification Agent does not attempt to change the numbers. It halts the pipeline, logs a critical error tracing back to the specific account code that broke the equation, and alerts the finance team. 

## 5. Auditability and Traceability
Finance software is unusable without auditability. 
Every final cell on the generated Balance Sheet contains an invisible metadata payload (a JSON lineage trace). This trace contains:
1.  The original `trial_balance.csv` row(s).
2.  The specific FX rate applied.
3.  The IDs of any manual adjustments (e.g., `JE-002`) applied to that account.
4.  A cryptographic hash of the LLM prompt and response if the Mapper Agent touched it.

An auditor can click any number and instantly see the exact mathematical and agentic path taken to arrive at that sum.
