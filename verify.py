"""Acceptance checks for the supplied synthetic snapshot."""
from pathlib import Path
import pandas as pd
from openpyxl import load_workbook

root = Path(__file__).resolve().parent
reports = root / 'reports'
monthly = pd.read_csv(reports/'monthly.csv')
assert len(monthly)==24 and monthly.Orders.sum()==8808
assert round(monthly.Revenue.sum(),2)==2225638.14
assert round(monthly.Profit.sum(),2)==939159.58
matrix = pd.read_csv(root/'data/star_schema/cohort_retention_matrix.csv')
assert matrix.cohort_size.sum()==2426
for age in range(24):
    assert matrix[str(age)].notna().sum()==24-age
scores = pd.read_csv(root/'data/star_schema/next_quarter_scores.csv')
assert scores.customer_id.nunique()==len(scores)==2426 and scores.risk.between(0,1).all()
pilot = pd.read_csv(reports/'pilot.csv')
assert pilot.customer_id.is_unique and pilot.risk.min()>=.65
assert pilot.arm.value_counts().to_dict()=={'Offer':100,'Control':100}
tests = pd.read_csv(reports/'backtest.csv')
assert len(tests)==3 and tests['Model AUC'].between(0,1).all()
book = load_workbook(reports/'Commerce.xlsx')
assert book['Overview']['B33'].value=='=B28*(B31*B30-B29)'
assert book['Monthly'].max_row==27 and book['Pilot'].max_row==203
print('Snapshot checks passed')
