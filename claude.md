# Natural DS — Project Overview

> **Natural DS** (Natural Data Science) is an AI-powered data analysis platform that enables data analysts, data scientists, and business users to work with complex datasets using plain natural language — no SQL expertise or Python knowledge required.

---

## Vision

Democratize data analysis by allowing any user — technical or not — to perform sophisticated data transformations, cleaning, and visualization by simply describing what they want in everyday language.

---

## Target Users

- **Individual data analysts** — speed up repetitive querying and transformation workflows
- **Data science teams** — collaborate with shared conversational data pipelines
- **Non-technical business users** — self-serve analytics without relying on engineers

---

## Core Features

### 1. Natural Language to Python/Pandas Code
The LLM interprets user intent and generates executable Pandas/Spark code behind the scenes. Users see results, not code — unless they want to inspect it.

### 2. Natural Language to SQL
For SQL-backed datasources, the system additionally generates SQL queries, allowing hybrid execution depending on the data source type.

### 3. Data Cleaning & Transformation
Users can describe transformations in plain English:
- "Remove rows where revenue is null"
- "Normalize the age column between 0 and 1"
- "Pivot the sales table by region and quarter"

### 4. Data Visualization & Charting
Auto-generate charts and graphs from natural language requests:
- "Show me a bar chart of monthly revenue by product"
- "Plot the distribution of customer age"

### 5. Schema Auto-Detection
On data upload or connection, the system automatically infers column types, detects relationships, and builds context for the LLM to produce accurate code.

### 6. Conversation History & Context Memory
Multi-turn conversations allow users to chain transformations naturally:
- "Now filter that to only Q3" (references prior result)
- "Do the same analysis but for Europe"

### 7. Multi-step / Chained Transformations
Complex pipelines can be built incrementally through dialogue, with each step building on the last.

---

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | React / JavaScript (Jupyter-like notebook UI) |
| Backend | Python |
| LLM | OpenAI / Anthropic API |
| Data Processing | Pandas, NumPy, Apache Spark |
| Data Sources | CSV / flat files, SQL databases |
| Code Execution | Python sandbox (persistent kernel per session, server-side) |

---

## Key Technical Challenges

### Schema Auto-Detection
On load, the system must infer: column names, data types, nullability, likely relationships, and domain context (e.g., currency, dates, IDs). This schema context is injected into every LLM prompt to ensure accurate code generation.

> **Privacy Rule: Real data never leaves the server.** Only the schema (column names, types, sample statistics if needed) is sent to the LLM. All actual data remains in the sandboxed execution environment and is never included in any LLM API call.

### Multi-step Chained Transformations
Each user message must carry awareness of prior transformations. The system maintains a transformation graph — a chain of operations applied to the original dataset — and passes relevant state into each LLM call.

### Conversation History & Context Memory
A session-scoped memory layer stores:
- The current dataset schema
- Prior transformations and their output's names and schema
- intermediate results' name and schema
- User preferences observed during the session
- Never stores the actual data values

---

## UI Design — Jupyter Notebook Style

The Natural DS interface mirrors the familiar Jupyter Notebook experience, with a notebook-first layout where each user interaction becomes a **cell**.

### Cell Structure

Each cell consists of:
- **Input** — the user's natural language prompt (instead of raw code)
- **Generated Code** — the Pandas/Spark/SQL code produced by the LLM (collapsible, inspectable)
- **Output** — the result: a dataframe preview, chart, or transformation summary
- **Cell number** — `[1]`, `[2]`, `[3]`... just like Jupyter, indicating execution order

### In-Memory Kernel (Persistent Session State)

Exactly like Jupyter's IPython kernel, Natural DS maintains a **persistent Python kernel per user session**. Each cell execution runs inside the same kernel process, so all variables and dataframes from prior cells remain in memory and are accessible to subsequent cells.

Example session:

```
[1] "Load the sales CSV"
    → df = pd.read_csv("sales.csv")          # df is now in kernel memory

[2] "Filter to only rows where region is APAC"
    → df_apac = df[df['region'] == 'APAC']   # df still in memory, df_apac added

[3] "Show a bar chart of monthly revenue for df_apac"
    → uses df_apac from memory               # no need to reload or re-filter
```

### What the LLM Receives Per Cell

The LLM is given:
- The dataset schema
- A summary of all variables currently in kernel memory (name + shape + dtype)
- The conversation history (prior prompts and outputs)
- The current user prompt

It does **not** receive the actual data values — only the schema and memory variable manifest.

### Key UI Behaviours

- Cells can be **re-run** individually (re-executes that cell's code against the current kernel state)
- Cells can be **deleted** or **reordered** (triggers a kernel restart and replay from cell 1)
- A **kernel memory panel** shows all live variables: name, type, shape, and memory size
- Output is **cached per cell** — if a cell hasn't changed, its output is shown from cache without re-execution
- Users can toggle between **natural language view** and **code view** per cell

---



**Real data never leaves the execution environment.**

| What is sent to the LLM | What stays local |
|---|---|
| Column names | Actual row data |
| Data types | Cell values |
| Nullable / non-nullable flags | PII or sensitive fields |
| Aggregate stats (row count, distinct count) | Raw dataset files |
| Inferred domain hints (e.g. "looks like currency") | Query results |

The LLM only ever sees the schema and conversation context — never the underlying data. All code generated by the LLM is executed server-side in an isolated sandbox that has access to the real data. Results are returned to the user directly, never routed back through the LLM.

---



## Architecture (Planned)

```
User Input (Natural Language prompt in a cell)
        │
        ▼
  Context Builder
  ├── Dataset schema
  ├── Kernel memory manifest (variable names + shapes, NO values)
  ├── Conversation history (prior cell prompts + outputs)
  └── ⚠️  NO real data — schema + manifest only
        │
        ▼
    LLM API Call
  (OpenAI / Anthropic)
  receives: NL prompt + schema + memory manifest + history
  never receives: actual row data
        │
        ▼
  Generated Code
  (Pandas / Spark / SQL)
        │
        ▼
  Persistent Python Kernel  ◄── Real data lives here only
  (per-session kernel; executes code; all variables cached in memory)
        │
        ▼
  Cell Output (dataframe preview / chart / summary)
  └── Cached per cell; returned to frontend
        │
        ▼
   React Frontend (Jupyter-like Notebook UI)
```

---

## Data Sources (Phase 1)

- **CSV / Flat files** — drag-and-drop upload with auto schema detection
- **SQL databases** — connect via connection string; schema introspected on connection

---

## Project Status

**Stage: Early idea / planning**

The project is in the concept and architecture phase. No code has been committed yet. The primary next steps are:

1. Define the LLM prompt architecture (system prompt design for code generation)
2. Prototype schema auto-detection pipeline
3. Build a persistent Python kernel per session (IPython kernel or equivalent)
4. Scaffold the React frontend with Jupyter-like notebook cell UI
5. Implement kernel memory manifest — variable names, shapes, dtypes passed to LLM context
6. Evaluate Gemini vs Anthropic for code generation accuracy on Pandas tasks

---

## Deployment Model

**Web App (SaaS)** — Natural DS is delivered as a browser-based application. No installation required. Users sign in and access their datasets, transformation history, and visualizations from any device.

Key implications:
- Backend Python execution environment runs on the server (not the user's machine)
- Dataset files are uploaded to secure server-side storage, never processed client-side
- Session state (schema, conversation history, intermediate results) is managed server-side per user session
- React frontend communicates with the Python backend via REST API or WebSocket for streaming responses

---

## Open Questions

- How to handle very large datasets that exceed Pandas memory limits? (ignore for now)
- How to validate and safely execute LLM-generated code in production? (Sandboxing strategy — Docker, gVisor, etc.)
- What happens to the kernel when a cell is deleted or reordered — smart dependency tracking
- How long should idle kernels be kept alive before teardown? - keep it on by default
- What authentication model to use — email/password, SSO, or OAuth? (ignore for now)
- How to handle concurrent users running heavy Spark jobs simultaneously? (ignore for now)
- Should notebooks be saveable and shareable (like `.ipynb` files)? - yes

---

## Naming Candidates

| Name | Notes |
|---|---|
| **Natural DS** ✅ | **Selected** — clear, descriptive, speaks directly to the audience |

---

*This file is a living document. Update as the project evolves.*
