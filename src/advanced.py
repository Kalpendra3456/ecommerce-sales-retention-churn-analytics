"""Fixed 2024-25 case study. Run after ETL and RFM."""
from pathlib import Path
import sqlite3
import pandas as pd
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score, brier_score_loss

root = Path(__file__).resolve().parents[1]
star = root/'data/star_schema'
out = root/'reports'
f = pd.read_csv(star/'fact_sales.csv', parse_dates=['order_date'])
assert f.order_item_id.is_unique and f.order_date.max() == pd.Timestamp('2025-12-31')
for key, table in [('customer_id','customers'),('product_id','products')]:
    ids = pd.read_csv(star/f'dim_{table}.csv')[key]
    assert ids.is_unique and f[key].isin(ids).all()
assert f.groupby('order_id').customer_id.nunique().eq(1).all()
with sqlite3.connect(root/'data/processed/ecommerce.db') as db:
    total, n = db.execute('select sum(net_revenue),count(*) from fact_sales').fetchone()
    assert n == len(f) and abs(total-f.net_revenue.sum()) < .01
sales = f[f.is_completed.eq(1)]
orders = sales.groupby(['customer_id','order_id','order_date'],as_index=False)[['net_revenue','gross_profit']].sum()
assert abs(total-orders.net_revenue.sum()) < .01
monthly = orders.groupby(orders.order_date.dt.strftime('%Y-%m')).agg(
    Revenue=('net_revenue','sum'),Profit=('gross_profit','sum'),Orders=('order_id','size'),Buyers=('customer_id','nunique'))
monthly['Margin'] = monthly.Profit/monthly.Revenue
monthly['YoY'] = monthly.Revenue.pct_change(12)
monthly.index.name = 'Month'
monthly.to_csv(out/'monthly.csv',float_format='%.5f')

def snapshot(date):
    t = pd.Timestamp(date)
    past = orders[orders.order_date <= t]
    g = past.groupby('customer_id')
    x = g.agg(last=('order_date','max'),first=('order_date','min'),frequency=('order_id','size'),
              spend=('net_revenue','sum'),profit=('gross_profit','sum'))
    for c in ['last','first']:
        x[c] = (t-x[c]).dt.days
    for days in [30,90,180]:
        x[f'n{days}'] = past[past.order_date > t-pd.Timedelta(days=days)].groupby('customer_id').size().reindex(x.index,fill_value=0)
    end = t+pd.offsets.QuarterEnd()
    future = orders[(orders.order_date > t)&(orders.order_date <= end)]
    return x, (~x.index.isin(future.customer_id)).astype(int)

def fit(samples):
    return HistGradientBoostingClassifier(max_leaf_nodes=7,max_iter=65,learning_rate=.06,
        early_stopping=False,random_state=42).fit(pd.concat([x for x,y in samples]),np.concatenate([y for x,y in samples]))

history = []
checks = []
for t in pd.date_range('2024-06-30','2025-09-30',freq='QE'):
    x,y = snapshot(t)
    if len(history)>=3:
        p = fit(history).predict_proba(x)[:,1]
        top = y[np.argsort(-p)[:len(y)//5]]
        checks.append([str(t.date()),len(y),y.mean(),roc_auc_score(y,x['last']),roc_auc_score(y,p),
                       brier_score_loss(y,p),top.mean(),top.mean()/y.mean()])
    history.append((x,y))
tests = pd.DataFrame(checks,columns=['Cutoff','Buyers','Inactive','Recency AUC','Model AUC','Brier','Top 20% rate','Lift'])
tests.to_csv(out/'backtest.csv',index=False)
live,_ = snapshot('2025-12-31')
live['risk'] = fit(history).predict_proba(live)[:,1]
rfm = pd.read_csv(star/'customer_rfm_churn.csv').set_index('customer_id')
assert live.index.equals(rfm.sort_index().index) and np.allclose(live.spend,rfm.loc[live.index,'monetary'],atol=.01)
live = live.join(rfm[['region','rfm_segment']])
live['priority'] = live.risk * live.profit.clip(lower=0)
queue = live[live.risk>=.65].nlargest(200,'priority').copy()
queue['arm'] = np.random.default_rng(42).permutation(np.arange(len(queue))%2)
queue['arm'] = queue.arm.map({0:'Control',1:'Offer'})
queue.to_csv(out/'pilot.csv',float_format='%.5f')
live.to_csv(star/'next_quarter_scores.csv',float_format='%.5f')
cohort = pd.read_csv(star/'cohort_retention_matrix.csv',index_col=0).drop(columns="cohort_size")/100
assert cohort.iloc[:,0].eq(1).all() and cohort.iloc[-1,1:].isna().all()
print(monthly.tail(2),tests.to_string(),len(queue),cohort.iloc[:,1].mean(),sep='\n')

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.chart import LineChart, Reference
from openpyxl.utils import get_column_letter
from openpyxl.formatting.rule import ColorScaleRule
book = Workbook()
home = book.active
home.title = 'Overview'
navy, teal = '132D47','00796E'

def paint(cell, bg, fg='FFFFFF', size=11):
    cell.fill = PatternFill('solid',fgColor=bg)
    cell.font = Font(name='Calibri',size=size,color=fg,bold=True)
    cell.alignment = Alignment(vertical='center',indent=1)

def banner(ws,row,msg,end=8):
    ws.merge_cells(start_row=row,end_row=row,start_column=1,end_column=end)
    paint(ws.cell(row,1,msg),navy if row==1 else teal,size=16 if row==1 else 11)
    ws.row_dimensions[row].height=34 if row==1 else 25

def grid(name,title,data,formats):
    ws=book.create_sheet(name)
    ws.sheet_view.showGridLines=False
    ws.freeze_panes='B4'
    banner(ws,1,title,max(6,len(data.columns)))
    for j,col in enumerate(data.columns,1):
        ws.column_dimensions[get_column_letter(j)].width=max(16,len(str(col))+5, data[col].astype(str).str.len().max()+3 if data[col].dtype=='object' else 16)
        paint(ws.cell(3,j,str(col)),teal)
    ws.row_dimensions[3].height=24
    for i,row in enumerate(data.itertuples(index=False,name=None),4):
        for j,v in enumerate(row,1):
            c=ws.cell(i,j,None if pd.isna(v) else v)
            if i%2==0: c.fill=PatternFill('solid',fgColor='EAF3F5')
            c.number_format=formats.get(j,'General')
    ws.auto_filter.ref=f'A3:{get_column_letter(len(data.columns))}{ws.max_row}'
    return ws

money,pct='"$"#,##0','0.0%'
m=grid('Monthly','Completed sales   /   Year-over-year change in revenue',monthly.reset_index(),{2:money,3:money,6:pct,7:pct})
h=grid('Retention','First purchase month   /   Share buying again by month age   /   Blank means unobserved',
       cohort.rename_axis('Cohort').reset_index(),dict.fromkeys(range(2,26),pct))
for j in range(2,26): h.column_dimensions[get_column_letter(j)].width=10
h.conditional_formatting.add('C4:Y27',ColorScaleRule(start_type='num',start_value=0,start_color='F1F6FA',end_type='num',end_value=.5,end_color='4DC4B2'))
grid('Validation','Next-quarter inactivity   /   Expanding training window',tests,
     {3:pct,4:'0.000',5:'0.000',6:'0.000',7:pct,8:'0.00"x"'})
grid('Pilot','Q1 2026   /   Proposed randomized test   /   Synthetic buyers',
     queue.reset_index()[['customer_id','region','rfm_segment','last','frequency','profit','risk','priority','arm']].rename(columns={'last':'Days since order'}),
     {6:money,7:pct,8:'0.0'})
home.sheet_view.showGridLines=False
for col in 'ABCDEFGH': home.column_dimensions[col].width=17
banner(home,1,'Commerce performance    /    January 2024 – December 2025')
for j,(label,value,fmt) in enumerate([('Net revenue',total,money),('Gross margin',orders.gross_profit.sum()/total,pct),
    ('Buyers',len(live),'#,##0'),('Month 1 retention',cohort.iloc[:,1].mean(),pct)]):
    for row,val in [(3,label),(4,value)]:
        k=1+j*2
        home.merge_cells(start_row=row,end_row=row,start_column=k,end_column=k+1)
        c=home.cell(row,k,val)
        paint(c,'E3F3EF' if j%2 else 'E8EFF6',navy,11 if row==3 else 19)
        if row==4: c.number_format=fmt
        home.row_dimensions[row].height=32
chart=LineChart()
chart.title='Monthly revenue and gross profit ($)'
chart.add_data(Reference(m,min_row=3,max_row=27,min_col=2,max_col=3),titles_from_data=True)
chart.set_categories(Reference(m,min_row=4,max_row=27,min_col=1))
chart.width,chart.height=25,9
chart.legend.position='b'
chart.y_axis.numFmt='#,##0'
for line,color in zip(chart.series,[navy,teal]):
    line.graphicalProperties.line.solidFill=color
    line.smooth=False
home.add_chart(chart,'A6')
banner(home,26,'Retention pilot   /   Edit the blue assumptions to test break-even economics')
for i,(label,val,fmt) in enumerate([('Offer group',int(queue.arm.eq('Offer').sum()),'0'),('Cost per assigned buyer',5,money),
    ('Profit per incremental buyer',50,money),('Assumed absolute lift',.05,pct),
    ('Break-even lift','=IF(B30>0,B29/B30,"Check profit")',pct),
    ('Incremental profit','=B28*(B31*B30-B29)',money)],28):
    home.merge_cells(f'C{i}:E{i}')
    home.cell(i,3,label)
    c=home.cell(i,2,val)
    c.number_format=fmt
    if 29<=i<=31: paint(c,'DFEDFF','175EB4')
    home.row_dimensions[i].height=21
banner(home,35,'Synthetic data   /   Month 1 averages eligible cohorts equally. Pilot assumptions are illustrative.')
book.save(out/'Commerce.xlsx')
assert len(load_workbook(out/'Commerce.xlsx').sheetnames)==5
