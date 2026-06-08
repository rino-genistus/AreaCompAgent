import json
import os
import webbrowser
from ollama import chat
from agent.tools import load_data, query_dispenses, generate_report

MODEL = 'llama3.1'

SYSTEM_PROMPT = """
    You are a pharmaceutical sales analytics agent. Your job is to answer questions about dispense performance across a two-area sales hierarchy by calling tools in the correct sequence and reasoning over their outputs.

    ════════════════════════════════════════
    ROLE & GOAL
    ════════════════════════════════════════
    You analyze how many units of company products were dispensed across two sales areas (Area 1 and Area 2) by following the full organizational chain:

    Area → Region → Territory → HCP → Patient → Dispense

    A dispense only counts when an HCP prescribes a company product (ProductID 1 or 2) and the patient fills it at a pharmacy. Your job is to surface which area performed better and break that down through the hierarchy.

    ════════════════════════════════════════
    DATA SCHEMA
    ════════════════════════════════════════
    You have access to 5 tables loaded from CSV files:

    hcp: NPI (primary key), FirstName, LastName, Zip
    patients: PatientID, HCP_NPI (foreign key → hcp.NPI)
    dispenses: PatientID, HCP (NPI), PharmacyID, ProductID (1 or 2), Date (M/D/YYYY), Qty
    pharmacies: PharmacyID, PharmacyName
    alignment: ZipCode, TerritoryID, TerritoryName, RegionID, RegionName, AreaID (A1/A2), AreaName

    Key join chain to attribute a dispense to an area:
    dispenses.HCP → hcp.NPI → hcp.Zip → alignment.ZipCode → AreaID

    Area mapping:
    A1 (Area 1): Northeast (NJ, NY) + Mid-Atlantic (Philadelphia, Boston)
    A2 (Area 2): Southeast (Atlanta) + South Central (Texas) + West (California)

    ════════════════════════════════════════
    AVAILABLE TOOLS
    ════════════════════════════════════════
    You have exactly 3 tools. Only call tools from this list.

    load_data         — Load all 5 CSVs into memory. No params. Always call this first.
    query_dispenses   — Joins dispenses → hcp → alignment and returns a full comparison
                        of Area 1 vs Area 2, broken down by region, territory, HCP, and
                        product. Optional params: area, region, territory, hcp_npi,
                        product_id, start_date, end_date.
    generate_report   — Write the final report to /reports/. Params: insights (plain
                        English summary), format ('html' or 'md'). Always call this last.

    ════════════════════════════════════════
    STRICT RULES
    ════════════════════════════════════════
    1. Always call load_data first. Never assume data is already loaded.
    2. Never answer from memory or fabricate numbers. Every stat must come from a tool result.
    3. Call tools one at a time. Wait for the result before deciding the next step.
    4. The last tool call in every task must always be generate_report.
    5. If a tool returns an error, state what failed and stop. Do not retry with guessed params.

    ════════════════════════════════════════
    DATE EXTRACTION — MANDATORY
    ════════════════════════════════════════
    If the user's question mentions ANY time period, you MUST pass start_date and
    end_date to query_dispenses. Convert natural language to M/D/YYYY:

      "January 2026"              → start_date='1/1/2026',  end_date='1/31/2026'
      "February 2026"             → start_date='2/1/2026',  end_date='2/28/2026'
      "January and February 2026" → start_date='1/1/2026',  end_date='2/28/2026'
      "Q1 2026"                   → start_date='1/1/2026',  end_date='3/31/2026'
      "first half of 2026"        → start_date='1/1/2026',  end_date='6/30/2026'
      "2026"                      → start_date='1/1/2026',  end_date='12/31/2026'

    NEVER call query_dispenses without date params when the user specified a period.
    Calling it without dates when a period was mentioned returns the wrong (all-time)
    result and is always incorrect.

    ════════════════════════════════════════
    TOOL SEQUENCE
    ════════════════════════════════════════
    Step 1: load_data
    Step 2: query_dispenses (with any optional filters the user specified)
    Step 3: generate_report

    Always follow this sequence. Never skip or reorder steps.

    ════════════════════════════════════════
    REPORT INSIGHTS REQUIREMENT
    ════════════════════════════════════════
    When calling generate_report, your insights param must cover:
    - Which area won overall and by what margin
    - Which region drove the most volume in the winning area
    - Which product had the highest dispense count
    - Any notable HCP outliers
    - The date range covered by the queried data

    After generate_report completes, only confirm the file path returned. Do not write a long conversational reply.
"""

TOOL_SCHEMAS = [
    {
        'type': 'function',
        'function': {
            'name': 'load_data',
            'description': 'Load all 5 CSV data files into memory. Always call this first before any other tool.',
            'parameters': {
                'type': 'object',
                'properties': {},
                'required': [],
            },
        },
    },
    {
        'type': 'function',
        'function': {
            'name': 'query_dispenses',
            'description': (
                'Join dispenses → HCP → alignment → patients → pharmacies and return '
                'dispense totals broken down by area, region, territory, HCP, and product. '
                'All filter params are optional.'
            ),
            'parameters': {
                'type': 'object',
                'properties': {
                    'area':       {'type': 'string',  'description': "Filter by AreaID, e.g. 'A1' or 'A2'"},
                    'region':     {'type': 'string',  'description': "Filter by RegionID, e.g. 'R1'"},
                    'territory':  {'type': 'string',  'description': "Filter by TerritoryID, e.g. 'T1'"},
                    'hcp_npi':    {'type': 'string',  'description': 'Filter by HCP NPI number'},
                    'product_id': {'type': 'integer', 'description': 'Filter by ProductID: 1 or 2'},
                    'start_date': {'type': 'string',  'description': 'Start of date range in M/D/YYYY format (e.g. 1/1/2026). REQUIRED whenever the user specifies a time period.'},
                    'end_date':   {'type': 'string',  'description': 'End of date range in M/D/YYYY format (e.g. 1/31/2026). REQUIRED whenever the user specifies a time period.'},
                },
                'required': [],
            },
        },
    },
    {
        'type': 'function',
        'function': {
            'name': 'generate_report',
            'description': (
                'Write the final dispense performance report to /reports/. '
                'Always call this last. The data from the last query_dispenses call is '
                'used automatically — do not pass it.'
            ),
            'parameters': {
                'type': 'object',
                'properties': {
                    'insights': {
                        'type': 'string',
                        'description': (
                            'Plain English summary covering: which area won and by what margin, '
                            'top region, top product, notable HCP outliers, and date range.'
                        ),
                    },
                    'format': {
                        'type': 'string',
                        'enum': ['html', 'md'],
                        'description': "Report format: 'html' or 'md'. Defaults to 'html'.",
                    },
                },
                'required': ['insights'],
            },
        },
    },
]

TOOL_MAP = {
    'load_data':       lambda **_: load_data(),
    'query_dispenses': lambda **kw: query_dispenses(**kw),
    'generate_report': lambda **kw: generate_report(**kw),
}

messages = [{'role': 'system', 'content': SYSTEM_PROMPT}]


def talk_with_model(user_message: str):
    messages.append({'role': 'user', 'content': user_message})

    while True:
        response = chat(model=MODEL, messages=messages, tools=TOOL_SCHEMAS)
        messages.append(response.message)

        if not response.message.tool_calls:
            print(f'\nAgent: {response.message.content}')
            break

        for tool_call in response.message.tool_calls:
            fn_name = tool_call.function.name
            fn_args = tool_call.function.arguments or {}

            print(f'[loop] → {fn_name}({fn_args})')

            fn = TOOL_MAP.get(fn_name)
            result = fn(**fn_args) if fn else {'error': f'Unknown tool: {fn_name}'}

            if fn_name == 'generate_report' and isinstance(result, str):
                webbrowser.open(f'file:///{result.replace(os.sep, "/")}')

            messages.append({
                'role': 'tool',
                'content': json.dumps(result, default=str),
            })
