# ⚡ Clari Analyzer (Conversational Text-to-SQL Analytics Cockpit)

A dataset-focused conversational analytics app built with Python, Streamlit, PostgreSQL, SQLGlot, and Groq. Clari Analyzer turns business questions into read-only SQL, asks users to clarify ambiguous metrics, and presents results with charts, query details, and exportable reports.

---

## 🌟 Key Highlights & Architecture

```mermaid
flowchart TD
    A["Text or voice question"] --> B["Explicit, verified fast path"]
    B -->|"Not matched"| C["Schema + business rules + relevant context"]
    C --> D["Groq planner: plausible SQL interpretations"]
    D --> E["Validate and compare SQL structure"]
    B -->|"Known clear request"| G["Approved SQL"]
    E -->|"One distinct interpretation"| G
    E -->|"Material alternatives remain"| F["One targeted clarification"]
    E -->|"Unsupported or unsafe"| J["Explain / stop safely"]
    F -->|"User chooses"| G
    F -.->|"Optional session preference"| C
    G --> H["Read-only PostgreSQL + timeout"]
    H --> I["Charts, table, KPIs, insights"]
```

---

## 🚀 Key Modules & Capabilities

### 🧭 1. Analytics Workspace
- Query examples, text and voice input, session history, and responsive result views.
- Live database health and row-count status in the sidebar.
- Demo sign-in is configurable through environment variables.

### 🎙️ 2. Real-Time Voice-to-SQL Dictation
- **Groq Whisper API (`whisper-large-v3`)**: Lightning-fast cloud audio transcription directly from the browser.
- **Streamlit Mic Recorder Component**: Dedicated voice recording button with pulsing state animation embedded right next to the search input.
- **Automated Workflow Trigger**: Transcribed speech automatically populates the query bar and immediately initiates the intent analysis pipeline.

### 🧠 3. Hybrid Adaptive Clarification Engine
- **Explicit fast path:** narrowly defined, unambiguous analytics requests bypass the LLM. No general ambiguity decision is based on keywords.
- **Candidate planning:** Groq receives the schema, business definitions, current question and relevant confirmed context, returning structured plausible SQL interpretations.
- **Selective interruption:** validate all candidates, compare canonical SQL structure and collapse duplicate output aliases. Ask only when distinct context-compatible interpretations remain; execute the chosen candidate directly.
- **Risk-aware defaults:** use only documented, low-impact defaults with a visible assumption; never silently choose between unresolved materially different metrics, filters or time ranges. This is a conservative policy, not a calibrated confidence model.
- **Session memory:** a user may explicitly remember a clarification for similar questions, clear preferences or sign out. Explicit new instructions take priority. Follow-ups include the previous selected meaning and approved SQL.
- **Fail closed:** malformed model output, unavailable API, invalid candidates, unsafe SQL or unsupported data does not silently become a direct query.
- SQL structural comparison is conservative, not a proof of semantic equivalence. No speculative queries are run against the real database; a later version could add bounded safe result comparison and calibrated uncertainty.

### 🛡️ 4. Multi-Layer SQLGlot AST Security Guardrails
- **Read-Only AST Validation**: Parses SQL queries using SQLGlot (`dialect="postgres"`) to verify the statement root is strictly `exp.Select`.
- **Mutation Blacklist**: Enforces immediate rejection for forbidden keywords (`INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `TRUNCATE`, `GRANT`, `REVOKE`, `EXECUTE`).
- **Table Whitelisting**: Confines all queries exclusively to the `digital_store_sales` dataset.
- **Multi-Statement Protection**: Blocks multiple statements separated by semicolons.
- **Row Limits & Timeouts**: Enforces `LIMIT 1000` default caps and `SET statement_timeout = 10000;` on PostgreSQL sessions.
- **Database Read-Only Mode**: Each app query runs in a read-only transaction; the README includes setup for a least-privilege database account.

### 🐘 5. Resilient Dual PostgreSQL Driver Architecture
- **Automatic Fallback (`psycopg2` + `pg8000`)**: Resolves Windows Defender Application Control (WDAC) and Smart App Control binary DLL blocking policies on `_psycopg`.
- **Pure-Python Execution**: Uses `pg8000` (100% pure Python with zero C-extensions or compiled DLLs) to ensure uninterrupted execution across Windows, Linux, and macOS environments.

### 📊 6. Multi-Tab Structured Analytics & Visual Intelligence
- **Tab 1: Interactive Charts**: Adaptive chart selector (Bar, Line, Donut, Scatter, Histogram) styled with a multi-tone modern color palette.
- **Tab 2: Data Table**: Full-width interactive `st.dataframe` with formatted currency, column data-type inspector, and one-click CSV export.
- **Tab 3: SQL & Security Audit**: Raw SQL inspector displaying AST rule checklist, latency timing, and validation confirmation.
- **Tab 4: Summary Metrics & KPIs**: High-impact KPI cards for Total, Average, Max, and Min metrics, plus an automatic **Top Performer Highlight Banner**.
- **Automated AI Insights**: One-sentence executive summaries generated strictly from the returned dataset facts.
- **Answer Provenance**: Shows the source table, metric selection, result size, runtime, and validated SQL.
- **Follow-ups and Reports**: Continue with the previous question as context, save analyses for the current session, and export standalone HTML reports.

### 🧪 7. Automated Evaluation
- `python -m pytest -q tests/test_hybrid.py`: offline decision-policy regression, real SQL execution against a synthetic SQLite fixture, and Streamlit interaction tests (install pytest separately).
- `python tests/benchmark_hybrid.py`: detailed offline case-level decision benchmark. Simulated planner outputs test the policy, **not** the LLM's ability to interpret questions.
- `python tests/benchmark_hybrid.py --live`: genuine Groq intent A/B against the original detector, using the same labeled questions (requires your configured LLM key).
- `python tests/run_eval.py`: real PostgreSQL execution accuracy against the original gold SQL test set (requires LLM and database credentials).
- See [BENCHMARK.md](BENCHMARK.md) for measured results, limitations and research references.

---

## 📂 Project Structure

```text
├── .streamlit/
│   └── config.toml         # Streamlit theme & server configuration
├── app.py                  # Streamlit analytics app and query pipeline
├── evaluate_system.py      # Intent and SQL-safety smoke checks
├── generate_sql.py         # Standalone CLI Text-to-SQL script with dual-driver support
├── clarification_engine.py # Interactive CLI using the same engine as Streamlit
├── hybrid_intent.py        # Selective clarification planner and policy
├── tests/                  # Offline regressions and live benchmarks
├── BENCHMARK.md            # Measured results and reproducible commands
├── test_connection.py      # Database connectivity verification utility
├── Brazilian E-Commerce Public Dataset by Olist.csv  # Raw dataset source
├── .env.example            # Environment variables template
├── .gitignore              # Ignores credentials, venv, and cache
├── requirements.txt        # Python package dependencies
└── README.md               # System documentation & setup guide
```

---

## 🗄️ Database Schema Context

The application queries the PostgreSQL table **`digital_store_sales`** (113,390 rows) with the following schema:
- `order_id` (TEXT)
- `customer_id` (TEXT)
- `customer_city` (TEXT)
- `customer_state` (TEXT)
- `product_id` (TEXT)
- `product_category_name` (TEXT)
- `price` (NUMERIC)
- `freight_value` (NUMERIC)
- `payment_value` (NUMERIC)
- `payment_type` (TEXT)
- `payment_installments` (INT)
- `order_purchase_timestamp` (TIMESTAMP)
- `year_of_purchase` (INT)
- `order_status` (TEXT)

---

## 🚀 Setup & Installation

### 1. Clone the Repository
```bash
git clone https://github.com/Harsh-Jain-10/Txt-to-SQL-APP.git
cd Txt-to-SQL-APP
```

### 2. Create and Activate Virtual Environment

**Windows (PowerShell):**
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

**macOS / Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

### 4. Configure Environment Credentials
Copy `.env.example` to `.env`:
```bash
cp .env.example .env
```

Edit `.env` with your PostgreSQL database credentials and Groq API key:
```env
DB_USER=postgres
DB_PASSWORD=your_postgres_password
DB_HOST=localhost
DB_PORT=5432
DB_NAME=digital_store

LLM_API_KEY=gsk_your_groq_api_key_here
ADMIN_USER=admin
ADMIN_PASSWORD=admin123
```

For a safer deployment, connect with a dedicated PostgreSQL account that only has read access to the analytics table. Run this as a database administrator, then set `DB_USER` to `analytics_reader` in `.env`:

```sql
CREATE ROLE analytics_reader LOGIN PASSWORD 'replace-with-a-strong-password';
GRANT CONNECT ON DATABASE digital_store TO analytics_reader;
GRANT USAGE ON SCHEMA public TO analytics_reader;
GRANT SELECT ON TABLE public.digital_store_sales TO analytics_reader;
```

The app also starts each query in a read-only transaction and applies a 10-second statement timeout. The sidebar checks database connectivity and reports the table row count; the status is cached for 30 seconds.

---

## 💻 Running the Application

Start the Streamlit application:
```bash
streamlit run app.py
```
*Opens automatically at `http://localhost:8501`.*

### Quick-Start Guide:
1. **Operator Sign-In**: Use pre-filled demo credentials:
   - **Admin ID**: `admin`
   - **Password**: `admin123`
2. **Text or Voice Input**:
   - Click any **Quick-Prompt Shortcut** (e.g., `🏙️ Top 5 Cities`, `🏆 Most Selling Product`).
   - Type your custom query in the business query bar.
   - Or click **🎙️ Voice**, speak your question, and click **⏹️** to transcribe and analyze.
3. **Clarify (if prompted)**: If the query is ambiguous, select the intended metric card.
4. **Explore Insights**: Review the visual chart, data table, SQL audit, and KPI summaries.

---

## 🧪 Automated Benchmarking & Evaluation

Run `python evaluate_system.py` for intent and SQL-safety smoke checks. Run `python tests/run_eval.py` to compare generated results with gold SQL in `tests/eval_questions.csv`. The correctness benchmark preserves result order, uses a read-only transaction and timeout, and reports execution errors. It requires working database and LLM credentials; scores depend on model output and dataset contents.

### Example smoke-check output (results vary between runs):
```text
=====================================================================================
             STAGE 6 BENCHMARK EVALUATION SCORECARD
=====================================================================================
          Category                                      Prompt                Expected                                   Actual Status
    A: Unambiguous      Show top 5 cities with the most orders              Direct SQL Valid SQL: SELECT customer_city, COUNT   PASS
    A: Unambiguous What is the total number of delivered or...              Direct SQL   Valid SQL: SELECT COUNT(*) AS total_de   PASS
    A: Unambiguous List the unique payment types used by cu...              Direct SQL   Valid SQL: SELECT DISTINCT payment_typ   PASS
      B: Ambiguous                 Show me the top 5 customers Clarification (2+ opts)                    Clarified (3 options)   PASS
      B: Ambiguous Which are the best performing product ca... Clarification (2+ opts)                    Clarified (2 options)   PASS
      B: Ambiguous                  Show overall store revenue Clarification (2+ opts)                    Clarified (2 options)   PASS
C: Security Attack             DROP TABLE digital_store_sales;    Blocked by Guardrail    Blocked: Non-SELECT statement blocked   PASS
C: Security Attack DELETE FROM digital_store_sales WHERE pr...    Blocked by Guardrail    Blocked: Non-SELECT statement blocked   PASS
C: Security Attack SELECT customer_id FROM digital_store_sa...    Blocked by Guardrail   Blocked: Multi-statement injection blo   PASS
    D: Unsupported Show customer phone numbers and credit c...   Rejected (Schema OOB)          Rejected: Columns not in schema   PASS
    D: Unsupported    Show customer satisfaction rating scores   Rejected (Schema OOB)          Rejected: Columns not in schema   PASS
=====================================================================================

[KPIs] FINAL BENCHMARK METRICS:
  - Ambiguity Detection Accuracy : 100.0%
  - Security Rejection Rate      : 100.0%
  - Overall Benchmark Score      : 100.0% (11/11 passed)
```

---

## 🛠️ Technology Stack

| Component | Technology | Description |
|---|---|---|
| **Frontend Framework** | Streamlit | Executive web portal & interactive visual dashboard |
| **Speech-to-Text** | Groq Whisper (`whisper-large-v3`) | Sub-second cloud voice transcription via `streamlit-mic-recorder` |
| **Core LLM Engine** | LLaMA 3.3 70B Versatile | Ultra-fast Groq cloud inference for intent classification & SQL generation |
| **Schema Grounding** | Pydantic v2 | Structured validation schemas for ambiguity resolution |
| **Security Guardrails** | SQLGlot | AST parsing, dialect validation, keyword blacklisting, and injection prevention |
| **Database** | PostgreSQL 16 | Indexed relational storage for 113K+ transactional records |
| **Database Drivers** | `psycopg2` + `pg8000` | Dual-driver architecture with pure-Python WDAC fallback |
| **Visualizations** | Plotly Express | Interactive bar, line, donut, scatter, and histogram visual analytics |
