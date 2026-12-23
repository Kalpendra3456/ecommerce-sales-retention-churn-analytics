import json,zipfile,csv,io,base64,zlib,uuid,re
from pathlib import Path
root=Path(__file__).resolve().parents[1]
src=root/'data/star_schema'
out=root/'dashboards'
z=zipfile.ZipFile(out/'layout-base.zip')
dump=lambda x:json.dumps(x,ensure_ascii=False,separators=(',',':'))
uid=lambda:uuid.uuid4().hex[:20]
model=dict(defaultPowerBIDataSourceVersion='powerBI_V3',culture='en-US',tables=[],relationships=[],sourceQueryCulture='en-US')
schema=dict(name='Commerce',compatibilityLevel=1550,model=model)
tab={}
fields={}
def read(name):
    return list(csv.DictReader(open(src/(name+'.csv'),encoding='utf-8-sig')))
def table(name,rows,spec):
    cols=[]
    buf=io.StringIO()
    wr=csv.writer(buf)
    for r in rows:wr.writerow([r[c] for c in spec])
    b=base64.b64encode(zlib.compress(buf.getvalue().encode(),9)[2:-4]).decode()
    types=[]
    for c,desc in spec.items():
        label,dtype=desc.split(':') if ':' in desc else (desc,'s')
        dt,mt={'s':('string','type text'),'i':('int64','Int64.Type'),'d':('double','type number')}[dtype]
        cols.append(dict(name=label,dataType=dt,sourceColumn=label,summarizeBy='none'))
        types.append('{"'+label+'", '+mt+'}')
        fields[name,label]='Column'
    m='let\n Data = Binary.Decompress(Binary.FromText(Text.Combine({'+','.join(dump(b[i:i+18000]) for i in range(0,len(b),18000))+'}), BinaryEncoding.Base64), Compression.Deflate),\n Rows = Csv.Document(Data,[Delimiter=",", Columns={'+','.join(dump(c['name']) for c in cols)+'}, Encoding=65001, QuoteStyle=QuoteStyle.Csv]),\n Result = Table.TransformColumnTypes(Table.ReplaceValue(Rows,"",null,Replacer.ReplaceValue,Table.ColumnNames(Rows)),{'+','.join(types)+'},"en-US")\nin Result'
    assert zlib.decompress(base64.b64decode(b),-15).decode()==buf.getvalue()
    t=dict(name=name,columns=cols,partitions=[dict(name=name,mode='import',source=dict(type='m',expression=m.splitlines()))],measures=[])
    tab[name]=t
    model['tables'].append(t)
table('Sales',read('fact_sales'),dict(order_id='Order ID',customer_id='Buyer ID',product_id='SKU',date_key='Day key:i',is_completed='Complete:i',is_returned='Returned:i',is_cancelled='Cancelled:i',quantity='Quantity:i',net_revenue='Net:d',gross_profit='GP:d',payment_method='Payment'))
table('Products',read('dim_products'),dict(product_id='SKU',product_name='Product',category='Category'))
table('Calendar',read('dim_date'),dict(date_key='Day key:i',year='Year',year_month='Month',quarter='Quarter'))
table('Customers',read('dim_customers'),dict(customer_id='Buyer ID',region='Region',acquisition_channel='Channel',loyalty_tier='Tier'))
scores=read('next_quarter_scores')
pilot={r['customer_id']:r['arm'] for r in csv.DictReader(open(root/'reports/pilot.csv'))}
for r in scores:
    r['band']='High' if float(r['risk'])>=.65 else 'Medium' if float(r['risk'])>=.4 else 'Low'
    r['arm']=pilot.get(r['customer_id'],'Outside pilot')
table('Scores',scores,dict(customer_id='Buyer ID',rfm_segment='Segment',risk='Score:d',band='Risk band',arm='Pilot arm',spend='History:d',profit='Profit to date:d',last='Days away:i',frequency='Purchases:i',priority='Weight:d'))
co=[dict(month=r['cohort_month'],year=r['cohort_month'][:4],size=int(float(r['cohort_size'])),**{'m'+str(i):float(r[str(i)])/100 if r[str(i)] else '' for i in range(9)}) for r in read('cohort_retention_matrix')]
table('Cohorts',co,dict(month='First month',year='Cohort year',size='Size:i',**{'m'+str(i):'Age '+str(i)+':d' for i in range(9)}))
for fact,dim,c in [('Sales','Products','SKU'),('Sales','Calendar','Day key'),('Sales','Customers','Buyer ID'),('Scores','Customers','Buyer ID')]:
    model['relationships'].append(dict(name=str(uuid.uuid4()),fromTable=fact,fromColumn=c,toTable=dim,toColumn=c))
usd='$#,0;($#,0);$0'
pct='0.0%;(0.0%);0.0%'
def measure(t,n,e,fmt='#,0'):
    tab[t]['measures'].append(dict(name=n,expression=e,formatString=fmt))
    fields[t,n]='Measure'
def sale(*args):measure('Sales',*args)
sale('Revenue','SUM(Sales[Net])',usd)
sale('Gross profit','SUM(Sales[GP])',usd)
sale('Margin','DIVIDE([Gross profit],[Revenue])',pct)
sale('Orders','DISTINCTCOUNT(Sales[Order ID])')
sale('Completed orders','CALCULATE([Orders],Sales[Complete]=1)')
sale('Average order','DIVIDE([Revenue],[Completed orders])',usd)
sale('Buyers','CALCULATE(DISTINCTCOUNT(Sales[Buyer ID]),Sales[Complete]=1)')
sale('Repeat buyers','COUNTROWS(FILTER(VALUES(Sales[Buyer ID]),[Completed orders]>1))')
sale('Repeat rate','DIVIDE([Repeat buyers],[Buyers])',pct)
sale('Returns','CALCULATE([Orders],Sales[Returned]=1)+0')
sale('Return rate','DIVIDE([Returns],[Orders])',pct)
sale('Cancel rate','DIVIDE(CALCULATE([Orders],Sales[Cancelled]=1)+0,[Orders])',pct)
sale('Units sold','CALCULATE(SUM(Sales[Quantity]),Sales[Complete]=1)')
sale('Profit per buyer','DIVIDE([Gross profit],[Buyers])',usd)
measure('Cohorts','Cohort buyers','SUM(Cohorts[Size])')
for i in range(9):measure('Cohorts','Month '+str(i),f'AVERAGE(Cohorts[Age {i}])',pct)
measure('Scores','Scored buyers','COUNTROWS(Scores)')
measure('Scores','Mean risk','AVERAGE(Scores[Score])',pct)
measure('Scores','Historical sales','SUM(Scores[History])',usd)
measure('Scores','Historical profit','SUM(Scores[Profit to date])',usd)
measure('Scores','Days since order','AVERAGE(Scores[Days away])')
measure('Scores','Priority','SUM(Scores[Weight])')
measure('Scores','High risk','CALCULATE([Scored buyers],KEEPFILTERS(Scores[Risk band]="High"))+0')
measure('Scores','High risk share','DIVIDE([High risk],[Scored buyers])',pct)
layout=json.loads(z.read('Report/Layout').decode('utf-16le'))
layout['sections']=[]
def lit(v):return {'expr':{'Literal':{'Value':v}}}
def st(s):return lit("'"+s+"'")
def color(s):return {'solid':{'color':st(s)}}
def prop(**p):return [dict(properties=p)]
navy='#102D46'
teal='#007C79'
white='#FFFFFF'
def page(title,subtitle):
    global vs
    vs=[]
    n=len(layout['sections'])
    layout['sections'].append(dict(id=n,name=uid(),displayName=title,filters='[]',ordinal=n,visualContainers=vs,config=dump(dict(objects=dict(background=prop(color=color('#EFF4F8'),transparency=lit('0D'))))),displayOption=1,width=1440,height=900))
    textbar(0,0,1440,66,'   0'+str(n+1)+'    /    '+title+'      •      '+subtitle,navy,19)
def add(single,x,y,w,h):
    i=len(vs)+1
    pos=dict(x=x,y=y,width=w,height=h,z=i*1000,tabOrder=i*1000)
    vs.append(dict(**pos,config=dump(dict(name=uid(),layouts=[dict(id=0,position=pos)],singleVisual=single)),filters='[]'))
def box(bg):
    return dict(background=prop(show=lit('true'),color=color(bg),transparency=lit('0D')),border=prop(show=lit('true'),color=color(bg),radius=lit('9D')))
def textbar(x,y,w,h,title,bg,size):
    add(dict(visualType='textbox',objects=dict(general=prop(paragraphs=[dict(textRuns=[dict(value=title,textStyle=dict(fontSize=str(size)+'pt',fontFamily='Segoe UI Semibold',color=white))])])),vcObjects=dict(background=prop(show=lit('true'),color=color(bg),transparency=lit('0D'))),drillFilterOtherVisuals=True),x,y,w,h)
def vis(kind,title,items,x,y,w,h,sort=None):
    pr={};fr={};sel=[];refs=[]
    for role,field in items:
        if '.' in field:t,n=field.split('.',1)
        else:t,n=next((a,b) for (a,b),k in fields.items() if b==field and k=='Measure')
        alias=t.lower()
        fr[alias]=dict(Name=alias,Entity=t,Type=0)
        ref={fields[t,n]:dict(Expression=dict(SourceRef=dict(Source=alias)),Property=n)}
        refs.append(ref)
        q=t+'.'+n
        sel.append(dict(**ref,Name=q,NativeReferenceName=n))
        pr.setdefault(role,[]).append(dict(queryRef=q))
    query=dict(Version=2,From=list(fr.values()),Select=sel)
    if sort is not None:query['OrderBy']=[dict(Direction=1 if sort==0 else 2,Expression=refs[sort])]
    obj={}
    card=kind=='card'
    vc=box(teal if card and x==24 else navy if card else white)
    if title:vc['title']=prop(show=lit('true'),text=st(title),fontColor=color(white if card else navy),fontSize=lit('12D'),fontFamily=st('Segoe UI Semibold'),alignment=st('center' if card else 'left'))
    if card:obj=dict(labels=prop(color=color(white),fontSize=lit('25D'),labelDisplayUnits=lit('1D')),categoryLabels=prop(show=lit('false')))
    elif kind=='slicer':obj=dict(data=prop(mode=st('Dropdown')),selection=prop(singleSelect=lit('false'),selectAllCheckboxEnabled=lit('true')),header=prop(show=lit('true'),fontColor=color(navy)))
    elif kind=='tableEx':obj=dict(grid=prop(rowPadding=lit('5D')),columnHeaders=prop(fontColor=color(teal),fontSize=lit('11D')),values=prop(fontSize=lit('11D')))
    else:
        obj=dict(dataPoint=prop(defaultColor=color(teal)),legend=prop(show=lit('true'),position=st('Top')),categoryAxis=prop(showAxisTitle=lit('false')),valueAxis=prop(showAxisTitle=lit('false')))
        if kind=='clusteredBarChart':obj['labels']=prop(show=lit('true'))
    if kind=='lineChart' and len(items)>2:
        obj['dataPoint']=[dict(selector=dict(metadata=a['Name']),properties=dict(fill=color(c))) for a,c in zip(sel[1:],[teal,'#DF743D'])]
    if kind=='tableEx':
        widths={6:[174,95,130,142,131,113],10:[235,167,98,115,125,88,170,142,88,112],9:[162,103,141,127,168,144,138,162,112],11:[149,154]+[114]*9,8:[155,210,157,184,130,185,190,121]}[len(items)]
        obj['columnWidth']=[dict(selector=dict(metadata=a['Name']),properties=dict(value=lit(str(v)+'D'))) for a,v in zip(sel,widths)]
    add(dict(visualType=kind,projections=pr,prototypeQuery=query,objects=obj,vcObjects=vc,drillFilterOtherVisuals=True),x,y,w,h)
def top(filters,cards):
    for i,f in enumerate(filters):vis('slicer','',[('Values',f)],24+i*352,80,336,78)
    for i,f in enumerate(cards):vis('card',f,[('Values',f)],24+i*352,172,336,107)
def chart(title,dim,metrics,x,y,w,h,line=False):
    vis('lineChart' if line else 'clusteredBarChart',title,[('Category',dim)]+[('Y',m) for m in metrics],x,y,w,h,0 if line else 1)
def grid(title,cols,x,y,w,h,s=0):vis('tableEx',title,[('Values',c) for c in cols],x,y,w,h,s)
filters=['Calendar.Year','Calendar.Quarter','Customers.Region','Products.Category']
page('Executive overview','Completed sales and gross profit')
top(filters,['Revenue','Gross profit','Margin','Completed orders'])
chart('Monthly performance','Calendar.Month',['Revenue','Gross profit'],24,295,890,312,True)
chart('Revenue by region','Customers.Region',['Revenue'],930,295,486,312)
chart('Profit by category','Products.Category',['Gross profit'],24,623,540,255)
grid('Acquisition performance',['Customers.Channel','Buyers','Revenue','Average order','Repeat rate','Margin'],580,623,836,255,2)
page('Product economics','Returns count distinct orders within each category')
top(filters,['Gross profit','Units sold','Return rate','Cancel rate'])
chart('Gross margin by category','Products.Category',['Margin'],24,295,688,264)
chart('Return rate by category','Products.Category',['Return rate'],728,295,688,264)
grid('Product detail   /   Select a category above to narrow the list',['Products.Product','Products.Category','Units sold','Revenue','Gross profit','Margin','Completed orders','Average order','Returns','Return rate'],24,575,1392,303,4)
page('Customer behavior','Repeat purchases within the selection')
top(['Calendar.Year','Customers.Channel','Customers.Region','Customers.Tier'],['Buyers','Repeat buyers','Repeat rate','Profit per buyer'])
chart('Active buyers by month','Calendar.Month',['Buyers'],24,295,846,300,True)
chart('Repeat rate by channel','Customers.Channel',['Repeat rate'],886,295,530,300)
grid('Regional breakdown',['Customers.Region','Buyers','Repeat buyers','Repeat rate','Completed orders','Average order','Revenue','Profit per buyer','Margin'],24,611,1392,267,1)
page('Cohort retention','Average share returning after first purchase   /   Blanks indicate future months')
for i,f in enumerate(['Cohorts.Cohort year','Cohorts.First month']):vis('slicer','',[('Values',f)],24+704*i,80,688,78)
for i,f in enumerate(['Cohort buyers','Month 1','Month 3','Month 6']):vis('card',f,[('Values',f)],24+i*352,172,336,107)
chart('Month 1 retention by entry cohort','Cohorts.First month',['Month 1'],24,295,1392,245,True)
grid('Monthly retention   /   Each eligible cohort has equal weight in the total',['Cohorts.First month','Cohort buyers']+['Month '+str(i) for i in range(9)],24,556,1392,322)
page('Churn and retention pilot','Q1 2026 inactivity scores   /   Experimental model')
top(['Customers.Region','Scores.Segment','Scores.Risk band','Scores.Pilot arm'],['Scored buyers','Mean risk','High risk','Historical sales'])
chart('Buyers by RFM segment','Scores.Segment',['Scored buyers'],24,295,688,245)
chart('Historical profit by risk band','Scores.Risk band',['Historical profit'],728,295,688,245)
grid('Buyer priority   /   Score × positive historical profit   /   High risk starts at 65%',['Scores.Buyer ID','Scores.Segment','Scores.Pilot arm','Days since order','Mean risk','Historical sales','Historical profit','Priority'],24,556,1392,322,7)
def enc(o):return dump(o).encode('utf-16le')
model['annotations']=[dict(name='PBI_QueryOrder',value=dump(list(tab))),dict(name='__PBI_TimeIntelligenceEnabled',value='0')]
with zipfile.ZipFile(out/'Commerce.pbit','w',zipfile.ZIP_DEFLATED) as dst:
    for k in z.namelist():
        if k in ['SecurityBindings','DataModel','DiagramLayout']:continue
        data=z.read(k)
        if k=='Report/Layout':data=enc(layout)
        if k=='[Content_Types].xml':
            data=re.sub(b'<Override PartName="/(SecurityBindings|DiagramLayout)"[^>]+/>',b'',data).replace(b'/DataModel"',b'/DataModelSchema"')
        dst.writestr(k,data)
    dst.writestr('DataModelSchema',enc(schema))
(out/'Measures.dax').write_text('\n\n'.join('// '+t['name']+'\n'+m['name']+' = '+m['expression'] for t in model['tables'] for m in t['measures']),encoding='utf8')
print([(s['displayName'],len(s['visualContainers'])) for s in layout['sections']])
