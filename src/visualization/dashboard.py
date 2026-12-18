"""FINORA 07. Generate a local interactive report from Modules 03 and 06."""
import argparse
import csv
import json
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPORTS = ROOT / "reports"
OUTPUT = REPORTS / "finora_dashboard.html"


def dataset():
    snapshot = json.loads((REPORTS / "analytics/dashboard.json").read_text(encoding="utf8"))
    expected = snapshot["tables"]["overview"][0]
    rows = []
    with (ROOT / "data/processed/clean_transactions.csv").open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            rows.append([row["local_date"], row["category"], row["payment_method"],
                         row["customer_id"], int(row["successful_paise"]),
                         int(row["status"] == "Success"), int(row["is_fraud"])])
    actual = [len(rows), sum(r[4] for r in rows), sum(r[5] for r in rows), sum(r[6] for r in rows)]
    if not rows or actual != [expected[k] for k in ("attempts", "volume_paise", "successful", "simulated_fraud_labels")]:
        raise ValueError("Overview mismatch. Rerun the pipeline and financial analytics.")
    return json.dumps(sorted(rows),separators=(",",":")).replace("<", r"\u003c")


PAGE = r"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Finora AI | Payments</title>
<style>
*{box-sizing:border-box}body{margin:0;color:#f1f5fc;background:#0a101a;font:14px system-ui,sans-serif;font-variant-numeric:tabular-nums;--muted:#9aaac2;--accent:#54e4b3;--edge:#253043}
main,nav{max-width:1340px;margin:auto;padding:0 4%}nav,.row,.key,.split{display:flex;align-items:center;justify-content:space-between;gap:12px}
header{border-bottom:1px solid var(--edge)}nav{height:68px}strong{font-size:20px;letter-spacing:-.6px}em{color:var(--accent);font-style:normal}nav svg{vertical-align:middle;margin-right:10px}small,label,.muted{font-size:12px;color:var(--muted)}
button,select,input{font:inherit;color:inherit;border:1px solid #34435a;background:#161f30;border-radius:8px;padding:9px 12px;color-scheme:dark;cursor:pointer}button:hover,select:hover{border-color:var(--accent)}button:focus-visible{outline:2px solid var(--accent)}
h1{font-size:31px;letter-spacing:-1px;margin:0 0 5px}h2{font-size:16px;margin:0 0 5px;letter-spacing:-.2px}.top{padding:28px 0 22px;flex-wrap:wrap}.filters{display:flex;gap:10px;align-items:end;flex-wrap:wrap}label>*{display:block;margin-top:5px;height:38px;font-size:13px}
.grid,.stats{display:grid;gap:15px;margin-bottom:15px}.grid{grid-template-columns:1.8fr 1fr}.stats{grid-template-columns:repeat(4,1fr)}
section{background:#111b2a;border:1px solid var(--edge);border-radius:15px;padding:20px;min-width:0}
.stats b{font-size:clamp(22px,2vw,30px);display:block;letter-spacing:-1px;margin:8px 0 4px}.stats section:first-child{background:linear-gradient(115deg,#14332f,#12252b);border-color:#255247;color:var(--accent)}
.key{margin:19px 0 7px;font-size:13px}.track{height:7px;background:#233046;border-radius:7px}.track div{height:100%;border-radius:7px}
#chart{position:relative;margin-top:10px}#chart svg{width:100%;display:block;overflow:visible}svg text{font:12px system-ui;fill:#a4b4cc}
#tip{position:absolute;pointer-events:none;background:#060c16;color:white;border:1px solid #45566c;border-radius:7px;padding:9px;top:0;font-size:12px;white-space:pre-line}
table{width:100%;border-collapse:collapse;text-align:right;font-size:13px;margin-top:12px}td,th{padding:9px 0;border-top:1px solid var(--edge)}th{font-size:12px;font-weight:500;color:var(--muted)}td:first-child,th:first-child{text-align:left}
footer{padding:4px 0 24px;color:var(--muted);font-size:12px}#reset{font-size:13px;height:38px}#mode{font-size:12px}#risk{color:#ffbd81}
@media(max-width:920px){.grid,.stats{grid-template-columns:1fr 1fr}.grid{grid-template-columns:1fr}.top{gap:20px}}
@media(max-width:540px){section{padding:13px}.stats{gap:8px}.stats b{font-size:19px}.stats small{font-size:11px}nav strong{font-size:17px}h1{font-size:26px}.filters{gap:7px}input{max-width:145px}.key{font-size:12px}#mode{max-width:115px}td,th{font-size:11px}}
</style>
<header><nav><strong><svg width="28" height="30" viewBox="0 0 28 30"><path fill="#54e4b3" d="M1 2H28L23 9H1ZM1 13H20L15 20H1ZM1 24H12L7 30H1Z"/></svg>Finora <em>AI</em></strong><small>Payment analytics &nbsp; / &nbsp; <em>● Synthetic data</em></small></nav></header>
<main><div class="row top"><div><h1>Payment overview</h1><div id="period" class="muted"></div></div>
<div class="filters"><label>From<input id="start" type="date"></label><label>Through<input id="end" type="date"></label><label>Category<select id="category"><option value="">All categories</option></select></label><button id="reset">Reset</button></div></div>
<p id="notice" role="status"></p><div id="content">
<div class="stats" id="stats"></div>
<div class="grid"><section><div class="row"><div><h2>Payment trend</h2><small id="grain"></small></div><select id="mode" aria-label="Trend metric"><option>Successful volume</option><option>Attempts</option><option>Success rate</option></select></div><div id="chart"></div></section>
<section><h2>Category mix</h2><small>Share of successful payment volume</small><div id="mix"></div></section></div>
<div class="grid"><section><h2>Top customers</h2><small>Ranked by successful payment volume</small><table><thead><tr><th>Customer ID</th><th>Payments</th><th>Average</th><th>Volume</th></tr></thead><tbody id="rank"></tbody></table></section>
<section><h2>Payment methods</h2><small>Share of attempts · success rate</small><div id="methods"></div><div class="row" style="margin-top:25px"><small>Simulated fraud labels</small><b id="risk"></b></div></section></div></div>
<footer>Dates use Indian Standard Time. Failed payments count as attempts only. Fraud labels are simulated, not model predictions. This local file contains customer IDs.</footer></main>
<script>
const data=__DATA__, $=id=>document.getElementById(id), fmt=n=>n.toLocaleString('en-IN'), money=p=>'₹'+(p/100).toLocaleString('en-IN',{minimumFractionDigits:2,maximumFractionDigits:2}), pct=(a,b)=>b?(a*100/b).toFixed(2)+'%':'—',
compact=p=>p>=1e9?'₹'+(p/1e9).toFixed(2)+' Cr':p>=1e7?'₹'+(p/1e7).toFixed(2)+' L':money(p),
colors=['#54e4b3','#869bff','#f8bb79','#c197ff'],esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
const first=data[0][0],last=data.at(-1)[0];
for(const s of new Set(data.map(r=>r[1]))) $('category').add(new Option(s,s));
for(let id of ['start','end']){$(id).min=first;$(id).max=last}
function reset(){ $('start').value=first;$('end').value=last;$('category').value='';$('mode').selectedIndex=0;render()}
function add(m,k,p,s){let v=m.get(k)||{k,p:0,s:0,n:0};v.p+=p;v.s+=s;v.n++;m.set(k,v)}
function entries(m,field){return [...m.values()].sort((a,b)=>b[field]-a[field]||a.k.localeCompare(b.k))}
function bars(m,key,total){return entries(m,key).map((v,i)=>'<div class="key"><span>'+esc(v.k)+'</span><span>'+(key==='p'?compact(v.p)+' · '+pct(v.p,total):pct(v.n,total)+' · '+pct(v.s,v.n))+'</span></div><div class="track"><div style="width:'+(total?100*v[key]/total:0)+'%;background:'+colors[i%4]+'"></div></div>').join('')}
function render(){
const a=$('start').value,b=$('end').value,c=$('category').value,monthly=(Date.parse(b)-Date.parse(a))/86400000>62;
let n=0,s=0,p=0,f=0,trend=new Map(),mix=new Map(),methods=new Map(),people=new Map();
for(let [date,cat,method,id,amount,ok,fraud] of data){
if(date<a||date>b||(c&&cat!==c))continue;
n++;s+=ok;p+=amount;f+=fraud;add(trend,monthly?date.slice(0,7):date,amount,ok);add(mix,cat,amount,ok);add(methods,method,amount,ok);if(ok)add(people,id,amount,ok)}
$('period').textContent=first+' to '+last+'  ·  Dataset coverage';
$('notice').textContent=!a||!b||a>b?'Choose a valid date range.':!n?'No payments match these filters.':'';
$('content').hidden=!!$('notice').textContent;if($('content').hidden)return;
$('stats').innerHTML=[['Successful volume',compact(p),money(p)],['Payment attempts',fmt(n),fmt(s)+' successful'],['Success rate',pct(s,n),fmt(n-s)+' failed'],['Average payment',s?money(p/s):'—',fmt(people.size)+' paying customers']].map(([k,v,d])=>'<section><small>'+k+'</small><b>'+v+'</b><small>'+d+'</small></section>').join('');
$('mix').innerHTML=bars(mix,'p',p);$('methods').innerHTML=bars(methods,'n',n);$('risk').textContent=fmt(f)+' · '+pct(f,n);
$('rank').innerHTML=entries(people,'p').slice(0,5).map(v=>'<tr><td>'+esc(v.k)+'</td><td>'+fmt(v.s)+'</td><td>'+money(v.p/v.s)+'</td><td>'+money(v.p)+'</td></tr>').join('')||'<tr><td colspan="4">No successful payments</td></tr>';
$('grain').textContent=monthly?'Monthly · IST':'Daily · IST';
draw([...trend.values()],monthly)}
function draw(rows,monthly){
const box=$('chart'),w=Math.max(280,box.clientWidth),h=216,left=78,right=w-23,bottom=h-29,
mode=$('mode').selectedIndex,vals=rows.map(v=>[v.p,v.n,100*v.s/v.n][mode]),max=mode===2?100:Math.max(1,...vals)*1.1,
x=i=>rows.length===1?(left+right)/2:left+(right-left)*i/(rows.length-1),y=v=>bottom-(bottom-15)*v/max,
points=vals.map((v,i)=>x(i)+','+y(v)).join(' '),axis=v=>[compact(v),fmt(Math.round(v)),v.toFixed(0)+'%'][mode];
let svg='<svg role="img" aria-label="Payment trend" viewBox="0 0 '+w+' '+h+'"><defs><linearGradient id="fade" x2="0" y2="1"><stop stop-color="#54e4b3" stop-opacity=".32"/><stop offset="1" stop-color="#54e4b3" stop-opacity=".01"/></linearGradient></defs>';
for(let t=0;t<=4;t++){let v=max*t/4;svg+='<path stroke="#28374a" d="M'+left+' '+y(v)+'H'+right+'"/><text x="0" y="'+(y(v)+4)+'">'+axis(v)+'</text>'}
svg+='<polygon points="'+x(0)+','+bottom+' '+points+' '+x(rows.length-1)+','+bottom+'" fill="url(#fade)"/><polyline points="'+points+'" stroke="#54e4b3" stroke-width="2.5" fill="none"/>';
rows.forEach((r,i)=>{svg+='<circle cx="'+x(i)+'" cy="'+y(vals[i])+'" r="3" fill="#54e4b3"/>';
if(i%Math.ceil(rows.length/Math.max(1,Math.floor((right-left)/46)))===0)svg+='<text text-anchor="middle" x="'+x(i)+'" y="'+(bottom+22)+'">'+(monthly?new Date(r.k+'-01T12:00Z').toLocaleString('en',{month:'short',timeZone:'UTC'}):r.k.slice(5))+'</text>'});
box.innerHTML=svg+'</svg><div id="tip" hidden></div>';
box.onpointermove=box.onpointerdown=e=>{let i=Math.max(0,Math.min(rows.length-1,Math.round((e.clientX-box.getBoundingClientRect().left-left)*(rows.length-1)/(right-left)))),r=rows[i],tip=$('tip');tip.textContent=r.k+'\n'+money(r.p)+'\n'+fmt(r.n)+' attempts · '+pct(r.s,r.n);tip.hidden=false;tip.style.left=Math.max(0,Math.min(w-tip.offsetWidth,x(i)-70))+'px'};
box.onpointerleave=()=>$('tip').hidden=true}
$('reset').onclick=reset;for(let id of ['start','end','category','mode'])$(id).onchange=render;
window.onresize=render;reset();
</script></html>"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args()
    try:
        OUTPUT.write_text(PAGE.replace("__DATA__", dataset()), encoding="utf-8")
    except (OSError, ValueError, KeyError) as error:
        raise SystemExit(f"Dashboard error: {error}") from None
    print("Dashboard saved to", OUTPUT)
    if not args.no_open:
        webbrowser.open(OUTPUT.as_uri())
