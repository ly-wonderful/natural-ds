# Natural DS — AI-Powered Data Analysis Notebook

A Jupyter-style notebook where you type questions in plain English and a multi-agent AI system understands, plans, writes Python code, executes it, and shows the results.

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│  React Frontend (Jupyter-like UI)                               │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │  Cell: "Create a histogram chart by age"                 │   │
│  │  ┌──────────────────────────────────────────────────┐   │   │
│  │  │  🧠 Understanding → ✍️ Coding → ⚙️ Executing →  💡│   │   │
│  │  └──────────────────────────────────────────────────┘   │   │
│  │  [generated code]   [chart image]   [insight text]       │   │
│  └──────────────────────────────────────────────────────────┘   │
└───────────────────────┬─────────────────────────────────────────┘
                        │ WebSocket
┌───────────────────────▼─────────────────────────────────────────┐
│  FastAPI Backend                                                 │
│                                                                  │
│  Agent 1 — Understanding  (claude-haiku-4-5, fast)              │
│      ↓  parses question → analysis plan                         │
│  Agent 2 — Code Gen       (claude-opus-4-6 + adaptive thinking) │
│      ↓  streaming → Python code                                 │
│  Executor — runs code, captures matplotlib figures               │
│      ↓  base64 PNGs + text + HTML tables                        │
│  Agent 3 — Explanation    (claude-haiku-4-5, fast)              │
│      ↓  natural language insight                                 │
└──────────────────────────────────────────────────────────────────┘
```

## Quick Start

### 1. Backend

```bash
cd backend
python -m venv venv
# Windows:
venv\Scripts\activate
# Mac/Linux:
source venv/bin/activate

pip install -r requirements.txt

# Set your API key
copy .env.example .env
# Edit .env and add your ANTHROPIC_API_KEY

python main.py
# Server runs at http://localhost:8000
```

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
# App opens at http://localhost:3000
```

## Usage

1. **Upload** a CSV or Excel file in the left sidebar
2. **Type** a natural language question in any cell, e.g.:
   - `"Create a histogram chart by age"`
   - `"Show monthly revenue trend as a line chart"`
   - `"What are the top 10 products by sales?"`
   - `"Plot a scatter plot of price vs quantity colored by category"`
   - `"Show the correlation heatmap between all numeric columns"`
3. Press **▶ Run** (or Ctrl+Enter) to execute
4. Watch the 4-phase pipeline stream results in real time

## What the agents do

| Phase | Agent | Model | Task |
|-------|-------|-------|------|
| 🧠 Understanding | Agent 1 | claude-haiku-4-5 | Parse the question, identify columns & chart type |
| ✍️ Coding | Agent 2 | claude-opus-4-6 | Generate Python code (with adaptive thinking) |
| ⚙️ Executing | — | — | Run code, capture matplotlib figures & output |
| 💡 Insights | Agent 3 | claude-haiku-4-5 | Explain what the result shows |

## Requirements

- Python 3.9+
- Node.js 18+
- Anthropic API key
