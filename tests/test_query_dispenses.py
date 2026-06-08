"""
Unit tests for query_dispenses — every assertion derives from the raw CSV rows.
Run from the project root: python -m pytest tests/ -v
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import pytest
from agent.tools import load_data, query_dispenses, _data

# ── helpers ──────────────────────────────────────────────────────────────────

def area_qty(result, area_id):
    row = next((r for r in result['by_area'] if r['AreaID'] == area_id), None)
    return row['TotalQty'] if row else 0

def region_qty(result, region_id):
    row = next((r for r in result['by_region'] if r['RegionID'] == region_id), None)
    return row['TotalQty'] if row else 0

def territory_qty(result, territory_id):
    row = next((r for r in result['by_territory'] if r['TerritoryID'] == territory_id), None)
    return row['TotalQty'] if row else 0

def hcp_qty(result, npi):
    row = next((r for r in result['by_hcp'] if r['HCP'] == npi), None)
    return row['TotalQty'] if row else 0

def product_area_qty(result, area_id, product_id):
    row = next((r for r in result['by_product']
                if r['AreaID'] == area_id and r['ProductID'] == product_id), None)
    return row['TotalQty'] if row else 0

def pharmacy_area_qty(result, area_id, pharmacy_name):
    row = next((r for r in result['by_pharmacy']
                if r['AreaID'] == area_id and r['PharmacyName'] == pharmacy_name), None)
    return row['TotalQty'] if row else 0

def month_area_qty(result, area_id, year_month):
    row = next((r for r in result['by_month']
                if r['AreaID'] == area_id and r['YearMonth'] == year_month), None)
    return row['TotalQty'] if row else 0

# ── fixture ───────────────────────────────────────────────────────────────────

@pytest.fixture(scope='module', autouse=True)
def loaded():
    load_data()

# ══════════════════════════════════════════════════════════════════════════════
# 1. ALL-TIME (no filters)
# ══════════════════════════════════════════════════════════════════════════════

class TestAllTime:
    def test_total_dispenses(self):
        r = query_dispenses()
        assert r['total_dispenses'] == 52

    def test_area_a1(self):
        r = query_dispenses()
        assert area_qty(r, 'A1') == 30

    def test_area_a2(self):
        r = query_dispenses()
        assert area_qty(r, 'A2') == 22

    def test_area_totals_sum_to_grand_total(self):
        r = query_dispenses()
        assert area_qty(r, 'A1') + area_qty(r, 'A2') == r['total_dispenses']

    def test_both_areas_present(self):
        r = query_dispenses()
        area_ids = {row['AreaID'] for row in r['by_area']}
        assert 'A1' in area_ids and 'A2' in area_ids

# ══════════════════════════════════════════════════════════════════════════════
# 2. DATE FILTERS — the core bug being investigated
# ══════════════════════════════════════════════════════════════════════════════

class TestDateFilters:
    """
    All data lives in Jan–Feb 2026.
    January-only and February-only totals must be strictly less than all-time,
    confirming the filter is actually applied and not silently ignored.
    """

    def test_january_total(self):
        r = query_dispenses(start_date='1/1/2026', end_date='1/31/2026')
        assert r['total_dispenses'] == 32, (
            f"Expected 32 for January; got {r['total_dispenses']}. "
            "If this equals 52, the date filter is not being applied."
        )

    def test_january_a1(self):
        r = query_dispenses(start_date='1/1/2026', end_date='1/31/2026')
        assert area_qty(r, 'A1') == 19, (
            f"Expected A1=19 for January; got {area_qty(r, 'A1')}."
        )

    def test_january_a2(self):
        r = query_dispenses(start_date='1/1/2026', end_date='1/31/2026')
        assert area_qty(r, 'A2') == 13, (
            f"Expected A2=13 for January; got {area_qty(r, 'A2')}."
        )

    def test_february_total(self):
        r = query_dispenses(start_date='2/1/2026', end_date='2/28/2026')
        assert r['total_dispenses'] == 20, (
            f"Expected 20 for February; got {r['total_dispenses']}."
        )

    def test_february_a1(self):
        r = query_dispenses(start_date='2/1/2026', end_date='2/28/2026')
        assert area_qty(r, 'A1') == 11

    def test_february_a2(self):
        r = query_dispenses(start_date='2/1/2026', end_date='2/28/2026')
        assert area_qty(r, 'A2') == 9

    def test_jan_plus_feb_equals_all_time(self):
        """Since every row is in Jan–Feb, the combined window must equal all-time."""
        r = query_dispenses(start_date='1/1/2026', end_date='2/28/2026')
        assert r['total_dispenses'] == 52

    def test_january_a1_less_than_alltime_a1(self):
        """Regression guard: filtered result must differ from unfiltered."""
        jan = query_dispenses(start_date='1/1/2026', end_date='1/31/2026')
        assert area_qty(jan, 'A1') < 30, "Date filter had no effect on A1"

    def test_january_a2_less_than_alltime_a2(self):
        feb = query_dispenses(start_date='1/1/2026', end_date='1/31/2026')
        assert area_qty(feb, 'A2') < 22, "Date filter had no effect on A2"

    def test_iso_date_format(self):
        """LLMs often emit ISO dates; verify pd.to_datetime handles them."""
        r = query_dispenses(start_date='2026-01-01', end_date='2026-01-31')
        assert r['total_dispenses'] == 32, (
            f"ISO date format not handled; got {r['total_dispenses']} instead of 32"
        )

    def test_start_only_excludes_nothing(self):
        """start_date=2/1/2026 with no end_date should return February rows only."""
        r = query_dispenses(start_date='2/1/2026')
        assert r['total_dispenses'] == 20

    def test_end_only_covers_all_january(self):
        """end_date=1/31/2026 with no start_date should return January rows only."""
        r = query_dispenses(end_date='1/31/2026')
        assert r['total_dispenses'] == 32

    def test_date_range_field_reflects_filter(self):
        """date_range in result must be within the requested window."""
        r = query_dispenses(start_date='1/1/2026', end_date='1/31/2026')
        assert r['date_range']['start'] is not None
        assert r['date_range']['end'] is not None
        # All January dates — earliest is 1/1, latest is 1/26
        assert r['date_range']['start'] == '01/01/2026'
        assert r['date_range']['end'] == '01/26/2026'

# ══════════════════════════════════════════════════════════════════════════════
# 3. AREA FILTER
# ══════════════════════════════════════════════════════════════════════════════

class TestAreaFilter:
    def test_filter_a1_only(self):
        r = query_dispenses(area='A1')
        assert r['total_dispenses'] == 30
        assert area_qty(r, 'A2') == 0

    def test_filter_a2_only(self):
        r = query_dispenses(area='A2')
        assert r['total_dispenses'] == 22
        assert area_qty(r, 'A1') == 0

# ══════════════════════════════════════════════════════════════════════════════
# 4. PRODUCT FILTER
# ══════════════════════════════════════════════════════════════════════════════

class TestProductFilter:
    def test_product1_total(self):
        r = query_dispenses(product_id=1)
        assert r['total_dispenses'] == 28

    def test_product1_a1(self):
        r = query_dispenses(product_id=1)
        assert area_qty(r, 'A1') == 18

    def test_product1_a2(self):
        r = query_dispenses(product_id=1)
        assert area_qty(r, 'A2') == 10

    def test_product2_total(self):
        r = query_dispenses(product_id=2)
        assert r['total_dispenses'] == 24

    def test_product2_a1(self):
        r = query_dispenses(product_id=2)
        assert area_qty(r, 'A1') == 12

    def test_product2_a2(self):
        r = query_dispenses(product_id=2)
        assert area_qty(r, 'A2') == 12

    def test_products_sum_to_total(self):
        p1 = query_dispenses(product_id=1)['total_dispenses']
        p2 = query_dispenses(product_id=2)['total_dispenses']
        assert p1 + p2 == 52

# ══════════════════════════════════════════════════════════════════════════════
# 5. REGION & TERRITORY BREAKDOWN
# ══════════════════════════════════════════════════════════════════════════════

class TestRegionTerritory:
    def test_region_r1_northeast(self):
        r = query_dispenses()
        # R1 = HCPs 1609096213 (8) + 1124488671 (7) + 1184619900 (7) = 22
        assert region_qty(r, 'R1') == 22

    def test_region_r2_midatlantic(self):
        r = query_dispenses()
        # R2 = HCPs 1023014012 (3) + 1356594781 (5) = 8
        assert region_qty(r, 'R2') == 8

    def test_region_r3_southeast(self):
        r = query_dispenses()
        # R3 = HCPs 1487756833 (6) + 1598867944 (6) = 12
        assert region_qty(r, 'R3') == 12

    def test_region_r4_southcentral(self):
        r = query_dispenses()
        # R4 = HCPs 1710978055 (4) + 1821089166 (4) = 8
        assert region_qty(r, 'R4') == 8

    def test_region_r5_west(self):
        r = query_dispenses()
        # R5 = HCP 1932190277 (2) = 2
        assert region_qty(r, 'R5') == 2

    def test_a1_regions_sum_to_a1(self):
        r = query_dispenses()
        a1_region_total = region_qty(r, 'R1') + region_qty(r, 'R2')
        assert a1_region_total == 30

    def test_a2_regions_sum_to_a2(self):
        r = query_dispenses()
        a2_region_total = region_qty(r, 'R3') + region_qty(r, 'R4') + region_qty(r, 'R5')
        assert a2_region_total == 22

    def test_territory_t1_nj(self):
        r = query_dispenses()
        # T1 = HCPs 1609096213 (8) + 1124488671 (7) = 15
        assert territory_qty(r, 'T1') == 15

    def test_territory_t2_ny(self):
        r = query_dispenses()
        # T2 = HCP 1184619900 = 7
        assert territory_qty(r, 'T2') == 7

    def test_territory_t5_atlanta(self):
        r = query_dispenses()
        # T5 = HCPs 1487756833 (6) + 1598867944 (6) = 12
        assert territory_qty(r, 'T5') == 12

# ══════════════════════════════════════════════════════════════════════════════
# 6. HCP FILTER
# ══════════════════════════════════════════════════════════════════════════════

class TestHcpFilter:
    def test_hcp_1609096213_total(self):
        # Rows: 1+1+1+2+1+1+1 = 8
        r = query_dispenses(hcp_npi='1609096213')
        assert r['total_dispenses'] == 8

    def test_hcp_filter_returns_only_that_hcp(self):
        r = query_dispenses(hcp_npi='1609096213')
        assert len(r['by_hcp']) == 1
        assert r['by_hcp'][0]['HCP'] == 1609096213

    def test_hcp_1184619900_total(self):
        # Rows 15-20: 1+1+1+2+1+1 = 7
        r = query_dispenses(hcp_npi='1184619900')
        assert r['total_dispenses'] == 7

# ══════════════════════════════════════════════════════════════════════════════
# 7. PHARMACY BREAKDOWN
# ══════════════════════════════════════════════════════════════════════════════

class TestPharmacyBreakdown:
    def test_cvs_a1(self):
        r = query_dispenses()
        assert pharmacy_area_qty(r, 'A1', 'CVS') == 14

    def test_cvs_a2(self):
        r = query_dispenses()
        assert pharmacy_area_qty(r, 'A2', 'CVS') == 7

    def test_walgreen_a1(self):
        r = query_dispenses()
        assert pharmacy_area_qty(r, 'A1', 'Walgreen') == 8

    def test_walgreen_a2(self):
        r = query_dispenses()
        assert pharmacy_area_qty(r, 'A2', 'Walgreen') == 7

    def test_riteaid_total(self):
        r = query_dispenses()
        assert pharmacy_area_qty(r, 'A1', 'Rite Aid') + pharmacy_area_qty(r, 'A2', 'Rite Aid') == 10

    def test_duanereade_total(self):
        r = query_dispenses()
        assert pharmacy_area_qty(r, 'A1', 'Duane Reade') + pharmacy_area_qty(r, 'A2', 'Duane Reade') == 6

    def test_all_pharmacies_sum_to_total(self):
        r = query_dispenses()
        grand = sum(row['TotalQty'] for row in r['by_pharmacy'])
        assert grand == 52

# ══════════════════════════════════════════════════════════════════════════════
# 8. MONTHLY BREAKDOWN
# ══════════════════════════════════════════════════════════════════════════════

class TestMonthlyBreakdown:
    def test_january_a1(self):
        r = query_dispenses()
        assert month_area_qty(r, 'A1', '2026-01') == 19

    def test_january_a2(self):
        r = query_dispenses()
        assert month_area_qty(r, 'A2', '2026-01') == 13

    def test_february_a1(self):
        r = query_dispenses()
        assert month_area_qty(r, 'A1', '2026-02') == 11

    def test_february_a2(self):
        r = query_dispenses()
        assert month_area_qty(r, 'A2', '2026-02') == 9

    def test_monthly_sum_equals_total(self):
        r = query_dispenses()
        monthly_total = sum(row['TotalQty'] for row in r['by_month'])
        assert monthly_total == 52

    def test_two_months_present(self):
        r = query_dispenses()
        months = {row['YearMonth'] for row in r['by_month']}
        assert months == {'2026-01', '2026-02'}

# ══════════════════════════════════════════════════════════════════════════════
# 9. COMBINED FILTERS
# ══════════════════════════════════════════════════════════════════════════════

class TestCombinedFilters:
    def test_a1_january(self):
        r = query_dispenses(area='A1', start_date='1/1/2026', end_date='1/31/2026')
        assert r['total_dispenses'] == 19

    def test_a2_february(self):
        r = query_dispenses(area='A2', start_date='2/1/2026', end_date='2/28/2026')
        assert r['total_dispenses'] == 9

    def test_product1_january(self):
        # Product 1 in January: all product-1 rows with January dates
        # A1: rows 3,5,7,8,10,13,15,18,19,21,24,27 → 1+1+1+1+1+1+1+2+1+1+1+1 = 13
        # A2: rows 28,32,34,35,37,40,43 → 1+1+1+1+1+1+1 = 7
        # Total = 20
        r = query_dispenses(product_id=1, start_date='1/1/2026', end_date='1/31/2026')
        assert r['total_dispenses'] == 20

    def test_product2_february(self):
        # Product 2 in February: rows 6,9,14,20,31,33,36,44
        # A1: 2+1+2+1 = 6, A2: 2+1+2+1 = 6, total = 12?
        # Let me recount: rows 6(A1,2), 9(A1,1), 14(A1,2), 20(A1,1) = 6
        # rows 31(A2,2), 33(A2,1), 36(A2,2), 44(A2,1) = 6, total = 12
        r = query_dispenses(product_id=2, start_date='2/1/2026', end_date='2/28/2026')
        assert r['total_dispenses'] == 12
