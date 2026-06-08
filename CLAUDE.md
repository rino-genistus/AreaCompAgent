# Area Analytics Agent — Project Context

## What This Project Is

A standalone Python agentic workflow that answers comparative analytics questions about pharmaceutical dispense performance across a two-area sales hierarchy. The agent reads structured CSV data, joins it across the full organizational chain (Area → Region → Territory → HCP → Patient → Dispense), and produces a formatted HTML/MD report.

This is **not** part of SnowBot. It is a separate proof-of-concept that:
- Demonstrates agentic tool-use with the Claude API
- Uses CSV files as the data source (Snowflake migration is future scope)
- Covers Use Case 2 from the project brief: comparing Area 1 vs Area 2 dispense performance

---

## Business Context

### The Hierarchy
```
Area (A1 / A2)
  └── Region (R1–R25)
        └── Territory (T1–T7)
              └── HCP (identified by NPI + Zip)
                    └── Patient
                          └── Dispense (ProductID, Qty, Date, Pharmacy)
```

### The Core Question
Which area generated more dispenses? The count only increments when an HCP prescribes **the company's product** — tracked via ProductID in the Dispenses table. Comparisons can be sliced by area, region, territory, HCP, product, pharmacy, or date range.

### Data Tables (CSV files in `/data`)
| File | Key Fields |
|------|-----------|
| `hcp.csv` | NPI, FirstName, LastName, Zip |
| `patients.csv` | PatientID, HCP (NPI) |
| `dispenses.csv` | PatientID, HCP, PharmacyID, ProductID, Date, Qty |
| `pharmacies.csv` | PharmacyID, Pharmacy Name |
| `alignment.csv` | ZipCode, TerritoryID, TerritoryName, RegionID, RegionName, AreaID, AreaName |

### Join Chain for Dispense Attribution
```
Dispenses.HCP → HCP.NPI → HCP.Zip → Alignment.ZipCode → (Territory → Region → Area)
```

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Language | Python 3.11+ |
| AI | Anthropic Claude API (`claude-sonnet-4-20250514`) — tool_use pattern |
| Data | pandas — CSV loading, joins, aggregation |
| Output | Jinja2 or f-string HTML template → `.html` report in `/reports` |
| Dependencies | `anthropic`, `pandas`, `python-dotenv` |

---

## Project Structure

```
area-analytics-agent/
├── CLAUDE.md               ← this file
├── main.py                 ← entry point; accepts a natural language question
├── agent/
│   ├── orchestrator.py     ← Claude API agentic loop (tool_use)
│   └── tools.py            ← tool definitions + implementations (joins, aggregation)
├── data/
│   ├── hcp.csv
│   ├── patients.csv
│   ├── dispenses.csv
│   ├── pharmacies.csv
│   └── alignment.csv
├── reports/
│   └── (generated HTML/MD reports land here)
├── requirements.txt
└── .env                    ← ANTHROPIC_API_KEY (never commit)
```

---

## Agentic Architecture

### How It Works
The agent uses Claude's `tool_use` pattern. Claude receives a natural language question, a system prompt with schema context, and a set of tool definitions. It decides which tools to call and in what order. The orchestrator executes those tool calls and feeds results back to Claude, looping until Claude signals `end_turn` and produces the final report.

### The Agentic Loop (in `orchestrator.py`)
```
User question
    ↓
Claude API call (with tools + system prompt)
    ↓
If stop_reason == "tool_use":
    → Execute tool(s)
    → Append tool result to messages
    → Loop back to Claude
If stop_reason == "end_turn":
    → Extract final response
    → Write report to /reports/
```

### Tools (defined in `tools.py`)
| Tool | Description | Who Writes It |
|------|-------------|---------------|
| `load_data()` | Load all 5 CSVs into pandas DataFrames; cache in memory | **Ruban** |
| `query_dispenses(area?, region?, territory?, hcp_npi?, product_id?, start_date?, end_date?)` | Join Dispenses → HCP → Alignment; filter by any combination of params; return aggregated summary | **Ruban** |
| `aggregate_by(group_by: "area" \| "region" \| "territory" \| "hcp" \| "product" \| "pharmacy")` | Group and sum dispense quantities by the specified dimension; return ranked results | **Ruban** |
| `generate_report(data, insights, format: "html" \| "md")` | Format structured data into a readable comparative report; write to `/reports/` | **Claude Code** |

---

## Division of Labour

### Ruban Writes
- `agent/orchestrator.py` — the agentic loop (Claude API + tool execution)
- `agent/prompts.py` — system prompt engineering, schema context injection
- `agent/tools.py` — all join logic, aggregation, data loading (pandas)
- Tool schemas (the JSON definitions passed to Claude)

### Claude Code Generates
- `generate_report` tool implementation (HTML/MD formatter)
- `main.py` entry point and CLI argument parsing
- `requirements.txt`
- Any boilerplate dataclass/type definitions

**Rule:** If an interviewer asked you to whiteboard it, you should be able to. Everything in Ruban's column, you can. The report formatter is scaffolding.

---

## System Prompt Design (guide for `prompts.py`)

The system prompt injected into every Claude call must include:

1. **Role** — "You are a pharmaceutical sales analytics agent. Your job is to answer questions about dispense performance across a two-area sales hierarchy."
2. **Schema context** — compact table descriptions with column names and join keys
3. **Hierarchy reminder** — Area → Region → Territory → HCP (Zip) → Patient → Dispense
4. **Tool instructions** — always start with `load_data` if data isn't loaded yet; use `query_dispenses` before `aggregate_by`; call `generate_report` last
5. **Output format instruction** — final answer must be a report, not a chat response

---

## Example Questions the Agent Should Handle

- "Compare total dispenses between Area 1 and Area 2 for January and February 2026"
- "Which region had the highest dispense volume?"
- "Break down Area 1 performance by territory"
- "Which HCP prescribed the most of Product 1?"
- "Which pharmacy dispensed the most units in Area 2?"
- "Show me dispense trends by product across both areas"

---

## Future Migration Path (out of scope for this POC)

When this moves to Snowflake:
- `load_data()` → replaced by Snowflake Python connector query
- `query_dispenses()` → becomes a SQL generator (NL-to-SQL, same pattern as SnowBot)
- `aggregate_by()` → pushed down to SQL GROUP BY
- The orchestrator and prompts layer stays identical

The POC proves the agentic loop works before adding the Snowflake complexity.

---

## Environment Variables (`.env`)
```
ANTHROPIC_API_KEY=sk-ant-...
```

---

## Key Constraints
- Data is read-only — never modify CSVs
- All tool calls must be logged to stdout for visibility during development
- Reports must include: total dispenses per area, breakdown by region, breakdown by product, and a clear winner summary
- Date handling: dates in `dispenses.csv` are `M/D/YYYY` format — parse accordingly