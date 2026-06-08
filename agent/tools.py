import os
import pandas as pd
from datetime import datetime

DATA_DIR = r'C:\Users\rinog\OneDrive\Desktop\Projects\AreaCompAgent\data'
REPORTS_DIR = r'C:\Users\rinog\OneDrive\Desktop\Projects\AreaCompAgent\reports'

_data = {}
_last_result = {}


def load_data() -> dict:
    print('[tool] load_data called')

    _data['alignment'] = pd.read_csv(
        os.path.join(DATA_DIR, 'Alignment_Sample_Data.csv'),
        skiprows=2,
        names=['ZipCode', 'TerritoryID', 'TerritoryName', 'RegionID', 'RegionName', 'AreaID', 'AreaName']
    )
    _data['dispenses'] = pd.read_csv(
        os.path.join(DATA_DIR, 'Dispenses_Sample_Data.csv'),
        skiprows=2,
        names=['PatientID', 'HCP', 'PharmacyID', 'ProductID', 'Date', 'Qty']
    )
    _data['hcp'] = pd.read_csv(
        os.path.join(DATA_DIR, 'HCP_Sample_Data.csv'),
        skiprows=2,
        names=['NPI', 'FirstName', 'LastName', 'Zip']
    )
    _data['patients'] = pd.read_csv(
        os.path.join(DATA_DIR, 'Patient_Sample_Data.csv'),
        skiprows=2,
        names=['PatientID', 'HCP_NPI']
    )
    _data['pharmacies'] = pd.read_csv(
        os.path.join(DATA_DIR, 'Pharmacy_Sample_Data.csv'),
        skiprows=2,
        names=['PharmacyID', 'PharmacyName']
    )

    total_rows = sum(len(df) for df in _data.values())
    print(f'[tool] load_data complete — {total_rows} total rows across {len(_data)} tables')
    return {'status': 'ok', 'tables': list(_data.keys())}


def query_dispenses(
    area=None,
    region=None,
    territory=None,
    hcp_npi=None,
    product_id=None,
    start_date=None,
    end_date=None,
) -> dict:
    if 'dispenses' not in _data:
        load_data()
    print(f'[tool] query_dispenses called — filters: area={area}, region={region}, '
          f'territory={territory}, hcp_npi={hcp_npi}, product_id={product_id}, '
          f'start_date={start_date}, end_date={end_date}')

    # Full join chain: Dispenses → HCP → Alignment → Patients → Pharmacies
    df = (
        _data['dispenses']
        .merge(_data['hcp'],       left_on='HCP',      right_on='NPI',     how='left')
        .merge(_data['alignment'], left_on='Zip',       right_on='ZipCode', how='left')
        .merge(_data['patients'],  on='PatientID',                          how='left')
        .merge(_data['pharmacies'], on='PharmacyID',                        how='left')
    )

    df['Date'] = pd.to_datetime(df['Date'], format='%m/%d/%Y')

    if area:
        df = df[df['AreaID'] == area]
    if region:
        df = df[df['RegionID'] == region]
    if territory:
        df = df[df['TerritoryID'] == territory]
    if hcp_npi:
        df = df[df['HCP'] == int(hcp_npi)]
    if product_id:
        df = df[df['ProductID'] == int(product_id)]
    if start_date:
        df = df[df['Date'] >= pd.to_datetime(start_date)]
    if end_date:
        df = df[df['Date'] <= pd.to_datetime(end_date)]

    df['PharmacyName'] = df['PharmacyName'].fillna('Unknown')

    def agg(group_cols):
        return (
            df.groupby(group_cols)['Qty']
            .sum()
            .reset_index()
            .rename(columns={'Qty': 'TotalQty'})
            .sort_values('TotalQty', ascending=False)
            .to_dict(orient='records')
        )

    df_m = df.copy()
    df_m['YearMonth'] = df_m['Date'].dt.to_period('M').astype(str)
    by_month = (
        df_m.groupby(['AreaID', 'YearMonth'])['Qty']
        .sum()
        .reset_index()
        .rename(columns={'Qty': 'TotalQty'})
        .sort_values(['YearMonth', 'AreaID'])
        .to_dict(orient='records')
    )

    result = {
        'by_area':      agg(['AreaID', 'AreaName']),
        'by_region':    agg(['AreaID', 'RegionID', 'RegionName']),
        'by_territory': agg(['AreaID', 'TerritoryID', 'TerritoryName']),
        'by_hcp':       agg(['AreaID', 'HCP', 'FirstName', 'LastName']),
        'by_product':   agg(['AreaID', 'ProductID']),
        'by_pharmacy':  agg(['AreaID', 'PharmacyID', 'PharmacyName']),
        'by_month':     by_month,
        'date_range': {
            'start': df['Date'].min().strftime('%m/%d/%Y') if not df.empty else None,
            'end':   df['Date'].max().strftime('%m/%d/%Y') if not df.empty else None,
        },
        'total_dispenses': int(df['Qty'].sum()),
    }

    _last_result.clear()
    _last_result.update(result)
    print(f'[tool] query_dispenses complete — {result["total_dispenses"]} total dispenses')
    return result


def generate_report(insights: str, format: str = 'html', data: dict = None) -> str:
    if data is None:
        data = _last_result
    print(f'[tool] generate_report called — format={format}')

    os.makedirs(REPORTS_DIR, exist_ok=True)
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')

    if format == 'html':
        filepath = os.path.join(REPORTS_DIR, f'report_{timestamp}.html')
        content = _render_html(data, insights)
    else:
        filepath = os.path.join(REPORTS_DIR, f'report_{timestamp}.md')
        content = _render_md(data, insights)

    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(content)

    print(f'[tool] generate_report complete — {filepath}')
    return filepath


def _render_html(data: dict, insights: str) -> str:
    def table_rows(records, cols):
        return ''.join(
            '<tr>' + ''.join(f'<td>{r.get(c, "")}</td>' for c in cols) + '</tr>'
            for r in records
        )

    date_range = data.get('date_range', {})
    total = data.get('total_dispenses', 0)

    area_rows      = table_rows(data.get('by_area', []),      ['AreaID', 'AreaName', 'TotalQty'])
    region_rows    = table_rows(data.get('by_region', []),    ['AreaID', 'RegionName', 'TotalQty'])
    territory_rows = table_rows(data.get('by_territory', []), ['AreaID', 'TerritoryName', 'TotalQty'])
    product_rows   = table_rows(data.get('by_product', []),   ['AreaID', 'ProductID', 'TotalQty'])
    pharmacy_rows  = table_rows(data.get('by_pharmacy', []),  ['AreaID', 'PharmacyName', 'TotalQty'])
    month_rows     = table_rows(data.get('by_month', []),     ['AreaID', 'YearMonth', 'TotalQty'])
    hcp_rows = ''.join(
        f'<tr><td>{r["AreaID"]}</td><td>{r["FirstName"]} {r["LastName"]}</td>'
        f'<td>{r["HCP"]}</td><td>{r["TotalQty"]}</td></tr>'
        for r in data.get('by_hcp', [])
    )

    return f"""<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8">
  <title>Area Dispense Report</title>
  <style>
    body {{ font-family: Arial, sans-serif; margin: 40px; color: #222; }}
    h1 {{ color: #2c3e50; }}
    h2 {{ color: #34495e; margin-top: 30px; }}
    table {{ border-collapse: collapse; width: 100%; margin-bottom: 24px; }}
    th {{ background: #2c3e50; color: #fff; padding: 8px 12px; text-align: left; }}
    td {{ padding: 8px 12px; border-bottom: 1px solid #ddd; }}
    tr:hover td {{ background: #f5f5f5; }}
    .summary {{ background: #eaf4fb; border-left: 4px solid #2980b9; padding: 16px; margin-bottom: 24px; }}
  </style>
</head>
<body>
  <h1>Area Dispense Performance Report</h1>
  <p><strong>Date range:</strong> {date_range.get('start', 'N/A')} — {date_range.get('end', 'N/A')}
     &nbsp;|&nbsp; <strong>Total dispenses:</strong> {total}</p>

  <div class="summary">
    <h2 style="margin-top:0">Key Insights</h2>
    <p>{insights}</p>
  </div>

  <h2>By Area</h2>
  <table><tr><th>Area ID</th><th>Area Name</th><th>Total Qty</th></tr>{area_rows}</table>

  <h2>By Region</h2>
  <table><tr><th>Area</th><th>Region</th><th>Total Qty</th></tr>{region_rows}</table>

  <h2>By Territory</h2>
  <table><tr><th>Area</th><th>Territory</th><th>Total Qty</th></tr>{territory_rows}</table>

  <h2>By HCP</h2>
  <table><tr><th>Area</th><th>HCP Name</th><th>NPI</th><th>Total Qty</th></tr>{hcp_rows}</table>

  <h2>By Product</h2>
  <table><tr><th>Area</th><th>Product ID</th><th>Total Qty</th></tr>{product_rows}</table>

  <h2>By Pharmacy</h2>
  <table><tr><th>Area</th><th>Pharmacy</th><th>Total Qty</th></tr>{pharmacy_rows}</table>

  <h2>Monthly Trend</h2>
  <table><tr><th>Area</th><th>Month</th><th>Total Qty</th></tr>{month_rows}</table>
</body>
</html>"""


def _render_md(data: dict, insights: str) -> str:
    date_range = data.get('date_range', {})
    total = data.get('total_dispenses', 0)

    lines = [
        '# Area Dispense Performance Report',
        f'**Date range:** {date_range.get("start", "N/A")} — {date_range.get("end", "N/A")}  |  **Total dispenses:** {total}',
        '',
        '## Key Insights',
        insights,
        '',
        '## By Area',
        '| Area ID | Area Name | Total Qty |',
        '|---------|-----------|-----------|',
    ]
    for r in data.get('by_area', []):
        lines.append(f'| {r["AreaID"]} | {r["AreaName"]} | {r["TotalQty"]} |')

    lines += ['', '## By Region', '| Area | Region | Total Qty |', '|------|--------|-----------|']
    for r in data.get('by_region', []):
        lines.append(f'| {r["AreaID"]} | {r["RegionName"]} | {r["TotalQty"]} |')

    lines += ['', '## By Territory', '| Area | Territory | Total Qty |', '|------|-----------|-----------|']
    for r in data.get('by_territory', []):
        lines.append(f'| {r["AreaID"]} | {r["TerritoryName"]} | {r["TotalQty"]} |')

    lines += ['', '## By HCP', '| Area | HCP Name | NPI | Total Qty |', '|------|----------|-----|-----------|']
    for r in data.get('by_hcp', []):
        lines.append(f'| {r["AreaID"]} | {r["FirstName"]} {r["LastName"]} | {r["HCP"]} | {r["TotalQty"]} |')

    lines += ['', '## By Product', '| Area | Product ID | Total Qty |', '|------|------------|-----------|']
    for r in data.get('by_product', []):
        lines.append(f'| {r["AreaID"]} | {r["ProductID"]} | {r["TotalQty"]} |')

    lines += ['', '## By Pharmacy', '| Area | Pharmacy | Total Qty |', '|------|----------|-----------|']
    for r in data.get('by_pharmacy', []):
        lines.append(f'| {r["AreaID"]} | {r["PharmacyName"]} | {r["TotalQty"]} |')

    lines += ['', '## Monthly Trend', '| Area | Month | Total Qty |', '|------|-------|-----------|']
    for r in data.get('by_month', []):
        lines.append(f'| {r["AreaID"]} | {r["YearMonth"]} | {r["TotalQty"]} |')

    return '\n'.join(lines)
