# One-Page Reflection: Manual Adjustments Agent

## 1. What I Would Build Differently With 3 Months
With 3 months, I would extend beyond the single "Adjustments Agent" slice and build the full Orchestrator pipeline end-to-end. Specifically:
- **A Mapper Agent** that uses LLM-powered semantic similarity (embeddings + cosine distance) to resolve unmapped or ambiguous accounts against the COA, with confidence scores and a human-in-the-loop escalation queue for low-confidence matches.
- **An async message queue** (e.g., RabbitMQ or AWS SQS) to decouple the validation step from the LLM explanation step. Currently, the pipeline blocks while waiting for the NVIDIA API. At scale, the validator should push rejected entries to a queue, and background workers should process the LLM calls in parallel.
- **A web-based dashboard** (React or Streamlit) replacing the `tkinter` file pickers, with real-time status updates, drill-down audit trails, and the ability for finance users to approve, reject, or override flagged entries directly.
- **Database persistence** (PostgreSQL) instead of flat JSON files, so every run, every decision, and every LLM prompt/response is stored with full lineage for SOX/IFRS compliance.

## 2. Where the Prototype Would Break at Scale
- **1,000+ entries with LLM calls:** The current synchronous architecture would be unusable. Each LLM API call takes 10-30 seconds. With 500 rejected entries, the pipeline would take hours. The fix is async processing with batched API calls.
- **Multi-entity consolidation:** The current validator checks entries in isolation. In a multi-entity setup (e.g., parent + 5 subsidiaries), intercompany eliminations require cross-entity graph traversal. My Rule 4 (circular entry detection) only catches single-entity self-cancelling entries; true IC elimination requires a directed graph across entities.
- **Concurrent users:** The `tkinter` GUI and file-based I/O assume a single user. In production, multiple accountants submit adjustments simultaneously. This requires a proper API layer (FastAPI), job queuing, and file locking or database transactions.
- **FX edge cases:** My validator doesn't handle multi-currency entries where debit and credit are in different currencies. Balancing across currencies requires the FX rate lookup to happen *before* the balance check, which changes the pipeline order.

## 3. How I Used AI Tools
- **Antigravity (AI Coding Agent):** Used extensively for scaffolding the project structure, writing boilerplate (SMTP setup, file pickers), and iterating on the validation rules. It was extremely effective at generating the mock LLM explainer and email service code. It also helped me think through edge cases I wouldn't have considered (e.g., the Header Account rule came from exploring the COA CSV structure with AI assistance).
- **Where AI helped most:** Prompt engineering for the LLM Explainer. The AI helped me craft the exact system prompt that instructs the NVIDIA model to reason about the numbers (e.g., "Could the $3,500 gap be a 14% tax charge?") without attempting to recalculate them.
- **Where AI led me wrong:** Initially, the AI suggested using the LLM for the balance check itself (passing all lines to GPT and asking "are debits equal to credits?"). I immediately rejected this — it's a math fact, not a judgment call. This reinforced my core design principle: deterministic math in Python, AI only for translation.

## 4. One Thing I Think You Are Underestimating
**The human-in-the-loop feedback loop is the hardest part to get right, not the AI.**

The assignment focuses on generating correct financial statements, but in my experience, the real bottleneck in production is not the math — it's getting humans to actually *act* on the AI's feedback in a timely manner. An AI agent that correctly identifies 500 errors but dumps them into a log file that nobody reads is useless. 

That's why I invested heavily in the email delivery and CSV reporting features. The system doesn't just *detect* errors — it *communicates* them in a format that a non-technical finance user can understand and act on immediately. The LLM's job isn't to be smart; it's to be *clear*. I believe the difference between a prototype and a production system is not the quality of the validation logic — it's the quality of the feedback loop that closes the gap between "error detected" and "error fixed."
