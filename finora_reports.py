"""FINORA 17. Run from the project root with pipenv run python finora_reports.py."""
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.colors import HexColor

ROOT = Path(__file__).resolve().parent / "reports"
OUT = ROOT / "exports"
NAVY, TEAL, MUTE, PALE = "102238", "007761", "476078", "EFF5F8"


def read(path):
    with (ROOT / path).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f)) if path.endswith(".csv") else json.load(f)


def build():
    d = read("analytics/dashboard.json")
    t = d["tables"]
    o = t["overview"][0]
    seg = read("segmentation/segment_summary.csv")
    fraud = read("fraud/metrics.json")
    fc = read("forecast/metrics.json")
    daily = read("forecast/forecast.csv")
    months = t["monthly"]
    for group in ("monthly", "category", "city", "payment_method"):
        for k in ("attempts", "successful", "failed", "volume_paise"):
            if sum(int(r[k]) for r in t[group]) != int(o[k]):
                raise ValueError(f"{group} does not match the overview for {k}. Regenerate analytics.")
    if (sum(int(r["customers"]) for r in seg) != o["paying_customers"] or
            sum(int(r["volume_paise"]) for r in seg) != o["volume_paise"]):
        raise ValueError("Segmentation and analytics differ. Refresh both snapshots.")
    if len(daily) != fc["horizon_days"] or abs(sum(float(r["forecast_inr"]) for r in daily)-float(fc["forecast_total_inr"])) > len(daily)*.005+.01:
        raise ValueError("Forecast rows differ from the forecast metrics.")
    period = months[0]["segment"] + " to " + months[-1]["segment"]
    stamp = f"Synthetic data  |  {period}  |  Analytics snapshot {d['generated_utc'][:10]} UTC"
    model, base = fc["test"]["wape_pct"], fc["historical_mean_test"]["wape_pct"]
    winner = "Historical mean" if base < model else "Selected model" if model < base else "Tie"
    book = Workbook()
    book.remove(book.active)
    money, count, percent = '#,##0.00', '#,##0', '0.00%'

    def sheet(name, headers, rows, formats):
        s = book.create_sheet(name)
        s.sheet_view.showGridLines = False
        s.sheet_properties.pageSetUpPr.fitToPage = True
        s.page_setup.orientation = "landscape"
        s.page_setup.fitToWidth, s.page_setup.fitToHeight = 1, 0
        s.freeze_panes = "B5"
        s.print_title_rows = "1:4"
        s.sheet_properties.tabColor = TEAL
        for i, label in enumerate(["FINORA AI   /   " + name, stamp], 1):
            s.merge_cells(start_row=i, end_row=i, start_column=1, end_column=len(headers))
            c = s.cell(i, 1, label)
            c.font = Font(name="Calibri", bold=i==1, size=16 if i==1 else 10, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor=NAVY)
            c.alignment = Alignment(vertical="center", indent=1)
            s.row_dimensions[i].height = 32 if i==1 else 23
        s.append([])
        s.append(headers)
        for row in rows:
            s.append(row)
        for j, h in enumerate(headers, 1):
            s.column_dimensions[get_column_letter(j)].width = max(19, len(h)+6, 32 if j==1 else 0, 38 if len(headers)<=3 else 0)
        for row in s.iter_rows(min_row=4):
            for c in row:
                if isinstance(c.value, str):
                    c.data_type = "s"
                c.font = Font(name="Calibri", bold=c.row==4, color="FFFFFF" if c.row==4 else NAVY)
                c.fill = PatternFill("solid", fgColor=TEAL if c.row==4 else PALE if c.row%2 else "FFFFFF")
                c.alignment = Alignment(vertical="center", indent=1)
                if c.row>4 and formats[c.column-1]:
                    c.number_format = formats[c.column-1]
            s.row_dimensions[row[0].row].height = 24
        s.auto_filter.ref = f"A4:{get_column_letter(len(headers))}{s.max_row}"
        return s

    summary = [
        ("Successful volume",o["volume_paise"]/100,"INR",money),
        ("Attempts",o["attempts"],"Payments",count),
        ("Successful",o["successful"],"Payments",count),
        ("Failed",o["failed"],"Payments",count),
        ("Success rate",o["successful"]/o["attempts"],"All attempts",percent),
        ("Paying customers",o["paying_customers"],"Distinct customers",count),
        ("Reviewed",fraud["reviewed"],"Test attempts",count),
        ("Simulated positives found",fraud["true_positives"],"Review queue",count),
        ("Simulated positives missed",fraud["missed"],"Outside review queue",count),
        ("Precision",fraud["precision"],"Review queue",percent),
        ("Recall",fraud["recall"],"Test positives",percent),
        ("Forecast volume",fc["forecast_total_inr"],"INR",money),
        ("Model WAPE",model/100,fc["selected"],percent),
        ("Baseline WAPE",base/100,"Historical mean",percent)]
    s = sheet("Summary", ["Metric","Value","Unit or scope"], [r[:3] for r in summary],[None]*3)
    for i,r in enumerate(summary,5):
        s.cell(i,2).number_format = r[3]
    for group,title in [("monthly","Monthly"),("category","Categories"),("city","Cities"),("payment_method","Methods")]:
        sheet(title,["Group","Attempts","Successful","Failed","Volume INR","Success rate"],
              [(r["segment"],r["attempts"],r["successful"],r["failed"],r["volume_paise"]/100,r["successful"]/r["attempts"] if r["attempts"] else None) for r in t[group]],
              [None,count,count,count,money,percent])
    sheet("Segments",["Segment","Customers","Volume share","Median payments","Median INR"],
          [(r["segment"],int(r["customers"]),float(r["volume_share_pct"])/100,float(r["median_payments"]),float(r["median_volume_inr"])) for r in seg],
          [None,count,percent,money,money])
    sheet("Forecast",["Date","Forecast INR"],[(r["date"],float(r["forecast_inr"])) for r in daily],[None,money])

    OUT.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=OUT) as folder:
        x = Path(folder)/"finora_report.xlsx"
        pdf = x.with_suffix(".pdf")
        book.save(x)
        check = load_workbook(x,read_only=True)
        try:
            if check["Summary"]["B6"].value != o["attempts"] or len(check.sheetnames)!=7:
                raise ValueError("Workbook verification failed.")
        finally:
            check.close()
        p = Canvas(str(pdf),pagesize=(595,842))
        p.setTitle("Finora AI | Payment review")
        def box(x,y,w,h,color):
            p.setFillColor(HexColor("#"+color))
            p.roundRect(x,y,w,h,6,stroke=0,fill=1)
        def label(x,y,value,size=11,color=NAVY,bold=False,right=False):
            p.setFillColor(HexColor("#"+color))
            p.setFont("Helvetica-Bold" if bold else "Helvetica",size)
            (p.drawRightString if right else p.drawString)(x,y,str(value))
        def page(title,n):
            label(36,798,"FINORA AI     /     PAYMENTS",11,TEAL,True)
            label(559,798,f"0{n}   /   02",10,MUTE,right=True)
            label(36,754,title,26,NAVY,True)
            label(36,730,stamp,10,MUTE)
            label(36,32,"Local demo   /   Saved full-dataset reports   /   INR",9,MUTE)
        page("Payment overview",1)
        for i,(title,value) in enumerate([("Successful volume",f"INR {o['volume_paise']/1e9:.2f} Cr"),("Attempts",f"{o['attempts']:,}"),("Success rate",str(o["success_pct"])+"%")]):
            left=36+i*177
            box(left,625,169,77,NAVY)
            label(left+12,678,title,10,"B6D3DB")
            label(left+12,643,value,18,"FFFFFF",True)
        label(36,592,f"{o['successful']:,} successful payments    /    {o['failed']:,} failed    /    {o['paying_customers']:,} paying customers",11,MUTE)
        label(36,545,"Monthly volume in lakhs",15,NAVY,True)
        peak=max(r["volume_paise"] for r in months)
        w=520/len(months)
        for i,r in enumerate(months):
            v=r["volume_paise"]
            h=137*v/(peak or 1)
            left=36+i*w
            box(left,352,w-8,h,TEAL if v==peak else "72CDB7")
            label(left,360+h,f"{v/1e7:.1f}",9)
            label(left,334,r["segment"][-2:],9,MUTE)
        label(36,307,"Months run in calendar order from "+months[0]["segment"]+". The darkest bar marks the peak.",10,MUTE)
        label(36,263,"Category share of successful volume",15,NAVY,True)
        for i,r in enumerate(t["category"]):
            y=223-i*38
            share=r["volume_paise"]/(o["volume_paise"] or 1)
            label(36,y,r["segment"])
            box(138,y,225,10,PALE)
            box(138,y,225*share,10,TEAL)
            label(559,y,f"INR {r['volume_paise']/1e9:.2f} Cr    /    {share:.2%}",11,NAVY,True,True)
        p.showPage()
        page("Customers, risk and outlook",2)
        label(36,681,"Customer segments",16,NAVY,True)
        for i,r in enumerate(seg[:4]):
            y=636-i*38
            box(36,y-10,523,32,PALE)
            label(48,y,r["segment"],11,TEAL,True)
            label(96,y,f"{int(r['customers']):,} customers     /     {r['volume_share_pct']}% of volume     /     Median {float(r['median_payments']):g} payments")
        if len(seg)>4:
            label(36,493,"First four segments shown. See the workbook for all groups.",9,MUTE)
        label(36,453,"Fraud review",16,NAVY,True)
        label(36,421,f"The model flagged {fraud['reviewed']:,} test payments. Review found {fraud['true_positives']:,} simulated positives.")
        label(36,397,f"The queue included {fraud['false_positives']:,} false positives and missed {fraud['missed']:,} simulated positives.")
        label(36,359,f"Precision {fraud['precision']:.2%}     /     Recall {fraud['recall']:.2%}",13,TEAL,True)
        label(36,331,"The score prioritizes manual review. A high score alone does not establish fraud.",10,MUTE)
        label(36,268,"Payment forecast",16,NAVY,True)
        label(36,234,f"{daily[0]['date']} through {daily[-1]['date']}    /    INR {fc['forecast_total_inr']:,.2f}",13,TEAL,True)
        label(36,198,f"Test WAPE    /    {fc['selected']} {model:.2f}%    /    Historical mean {base:.2f}%")
        label(36,168,"Lower weighted absolute percentage error is better. Best result: "+winner+".",10,MUTE)
        label(36,103,"Sources    /    Analytics, segmentation, fraud and forecast snapshots",10,MUTE)
        p.save()
        for path in (pdf,x):
            path.replace(OUT/path.name)
            print("Saved",OUT/path.name)


if __name__ == "__main__":
    try:
        build()
    except PermissionError:
        raise SystemExit("Close the exported files and check folder permissions, then retry.")
    except FileNotFoundError as e:
        raise SystemExit(f"Missing report: {e.filename}. Run its generating module first.")
