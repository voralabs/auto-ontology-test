"""Sample order-to-cash data, modeled on an old ERP system, for a US janitorial and safety supplies distributor.

Built to look like a legacy ERP: terse table and column names, one-letter status codes,
dates stored as yyyymmdd integers, money in integer cents next to prices in dollars,
pack sizes, a parent/child account hierarchy, credit memos that point back at invoices,
and a code table that explains some codes but not all. No constraints are declared.
No real people or companies: every name is generated from word lists. Fixed seed.

Usage: python3 generate.py OUT_DIR
"""
from __future__ import annotations

import csv
import datetime as dt
import random
import sys
from pathlib import Path

R = random.Random(20261209)
OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)

D0, D1 = dt.date(2024, 1, 1), dt.date(2025, 12, 31)


def ymd(d: dt.date) -> int:
    return d.year * 10000 + d.month * 100 + d.day


def bday(d: dt.date, n: int) -> dt.date:
    while n > 0:
        d += dt.timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


def write(name, header, rows):
    with open(OUT / f"{name}.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


# ---------------------------------------------------------------- code table (explains some codes only)
SEG = {"HC": "Healthcare", "ED": "Education", "GV": "Government", "IN": "Industrial / manufacturing",
       "HO": "Hospitality", "ZZ": "Internal / test account"}
CHNL = {"E": "EDI", "W": "Web portal", "P": "Phone / inside sales", "R": "Field rep"}
OSTS = {"O": "Open", "H": "Credit hold", "S": "Shipped, not invoiced", "I": "Invoiced", "X": "Cancelled"}
WHS = {"01": "Columbus OH", "03": "Atlanta GA", "07": "Reno NV", "11": "Dallas TX"}
CLS = {"JN": "Janitorial chemicals", "PP": "Paper products", "CL": "Can liners", "SF": "Safety / PPE",
       "FS": "Foodservice disposables", "EQ": "Equipment and parts"}
cd_rows = ([("acct", "seg", k, v) for k, v in SEG.items()] + [("oh", "chnl", k, v) for k, v in CHNL.items()]
           + [("oh", "sts", k, v) for k, v in OSTS.items()] + [("shp", "whs", k, v) for k, v in WHS.items()]
           + [("itm", "cls", k, v) for k, v in CLS.items()])
write("cd", ["tbl", "fld", "cd", "dsc"], cd_rows)

# ---------------------------------------------------------------- geography
STATES = {  # state: (region code, nearest warehouse, cities)
    "OH": ("MW", "01", ["Dayton", "Toledo", "Akron", "Canton"]), "MI": ("MW", "01", ["Lansing", "Flint", "Saginaw"]),
    "IN": ("MW", "01", ["Muncie", "Fort Wayne", "Evansville"]), "PA": ("NE", "01", ["Erie", "Allentown", "Scranton"]),
    "NY": ("NE", "01", ["Albany", "Utica", "Syracuse"]), "GA": ("SE", "03", ["Macon", "Augusta", "Savannah"]),
    "FL": ("SE", "03", ["Ocala", "Tallahassee", "Lakeland"]), "NC": ("SE", "03", ["Durham", "Wilmington", "Hickory"]),
    "TN": ("SE", "03", ["Knoxville", "Jackson", "Clarksville"]), "NV": ("WE", "07", ["Sparks", "Carson City", "Elko"]),
    "CA": ("WE", "07", ["Fresno", "Modesto", "Redding"]), "OR": ("WE", "07", ["Salem", "Medford", "Bend"]),
    "TX": ("SC", "11", ["Waco", "Tyler", "Abilene", "Lubbock"]), "OK": ("SC", "11", ["Norman", "Lawton", "Enid"]),
    "LA": ("SC", "11", ["Monroe", "Lafayette", "Houma"]),
}
ST_W = {"OH": 9, "MI": 6, "IN": 5, "PA": 7, "NY": 6, "GA": 8, "FL": 9, "NC": 6, "TN": 5, "NV": 3, "CA": 9, "OR": 4,
        "TX": 12, "OK": 4, "LA": 4}

# ---------------------------------------------------------------- accounts (parents first, then children and singles)
PRE = ["Lakeview", "Maple", "Riverbend", "Granite", "Cedar", "Summit", "Harbor", "Prairie", "Northgate", "Willow",
       "Ironwood", "Bayside", "Oakridge", "Sterling", "Pinecrest", "Redstone", "Clearwater", "Highland", "Fairview",
       "Brookside", "Silverlake", "Eastfield", "Westmont", "Kingsley", "Ashford"]
SUF = {"HC": ["Regional Hospital", "Medical Center", "Surgery Center", "Care Center", "Health Clinic"],
       "ED": ["School District", "Community College", "Academy", "Unified Schools", "University"],
       "GV": ["County Facilities", "City Public Works", "State Dept of Corrections", "Municipal Services"],
       "IN": ["Plastics", "Metal Works", "Fabrication", "Packaging Co", "Foundry"],
       "HO": ["Hotel", "Resort", "Conference Center", "Suites", "Inn"]}
SEG_W = {"HC": 24, "ED": 20, "GV": 14, "IN": 26, "HO": 16}

accts = []  # dict rows
used = set()


def new_no():
    while True:
        n = f"C{R.randint(100000, 899999)}"
        if n not in used:
            used.add(n)
            return n


def mk_acct(seg, parent=None, name=None, st=None):
    st = st or R.choices(list(ST_W), weights=list(ST_W.values()))[0]
    rgn = STATES[st][0]
    if name is None:
        name = f"{R.choice(PRE)} {R.choice(SUF[seg])}"
    opn = D0 - dt.timedelta(days=R.randint(30, 5000)) if R.random() < 0.82 else D0 + dt.timedelta(days=R.randint(0, 700))
    lim = R.choice([5, 10, 15, 25, 40, 60, 100, 150, 250]) * 100000  # cents
    a = dict(acct_no=new_no(), acct_nm=name, prnt_no=parent, rgn=rgn, seg=seg, crlim_c=lim, opn_dt=ymd(opn),
             sts=R.choices("AHC", weights=[90, 4, 6])[0], st=st, opn=opn)
    accts.append(a)
    return a


parents = []
for i in range(110):
    seg = R.choices(list(SEG_W), weights=list(SEG_W.values()))[0]
    base = f"{R.choice(PRE)} {R.choice(SUF[seg])}"
    p = mk_acct(seg, name=f"{base} - HQ")
    p["sts"] = "A"
    parents.append(p)
    for k in range(R.randint(2, 7)):
        c = mk_acct(seg, parent=p["acct_no"], name=f"{base} #{k + 2}", st=p["st"] if R.random() < 0.7 else None)
        if R.random() < 0.97:
            c["sts"] = R.choices("AHC", weights=[92, 3, 5])[0]
for i in range(1150):
    mk_acct(R.choices(list(SEG_W), weights=list(SEG_W.values()))[0])
for i in range(8):
    a = mk_acct("ZZ", name=f"TEST ACCT {i + 1}", st="OH")
    a["crlim_c"] = 99999900
write("acct", ["acct_no", "acct_nm", "prnt_no", "rgn", "seg", "crlim_c", "opn_dt", "sts"],
      [[a[k] if a[k] is not None else "" for k in ["acct_no", "acct_nm", "prnt_no", "rgn", "seg", "crlim_c", "opn_dt", "sts"]]
       for a in accts])

# ---------------------------------------------------------------- locations: one bill-to per account, 1-4 ship-tos
locs, ship_tos = [], {}
lid = 4000
for a in accts:
    lid += R.randint(1, 3)
    locs.append([lid, a["acct_no"], "B", R.choice(STATES[a["st"]][2]), a["st"], f"{R.randint(10000, 99999)}"])
    ship_tos[a["acct_no"]] = []
    for _ in range(R.choices([1, 2, 3, 4], weights=[55, 25, 12, 8])[0]):
        lid += R.randint(1, 3)
        st = a["st"] if R.random() < 0.85 else R.choice(list(STATES))
        locs.append([lid, a["acct_no"], "S", R.choice(STATES[st][2]), st, f"{R.randint(10000, 99999)}"])
        ship_tos[a["acct_no"]].append((lid, st))
write("loc", ["loc_id", "acct_no", "ltyp", "cty", "st", "zip5"], locs)

# ---------------------------------------------------------------- items
WORDS = {"JN": ["Neutral Floor Cleaner", "Glass Cleaner RTU", "Disinfectant Quat", "Degreaser Conc", "Hand Soap Foam",
                "Floor Finish 25%", "Stripper Low Odor", "Bowl Cleaner"],
         "PP": ["Roll Towel 800ft", "Multifold Towel", "Bath Tissue 2-ply", "Jumbo Roll Tissue", "Facial Tissue",
                "C-Fold Towel", "Center Pull Towel"],
         "CL": ["Liner 33gal 1.2mil", "Liner 45gal 1.5mil", "Liner 55gal 2mil", "Liner 16gal 6mic", "Liner 60gal Blk"],
         "SF": ["Nitrile Glove M", "Nitrile Glove L", "Safety Glasses Clr", "Ear Plug Corded", "Hi-Vis Vest L",
                "N95 Respirator", "Vinyl Glove XL"],
         "FS": ["Foam Cup 12oz", "Hinged Container 9in", "Cutlery Kit", "Deli Container 16oz", "Napkin 1-ply",
                "Plate 9in Paper"],
         "EQ": ["Mop Head 24oz", "Wet Floor Sign", "Trigger Sprayer", "Microfiber Cloth", "Dust Pan Lobby",
                "Squeegee 18in", "Bucket Wringer 35qt"]}
CLS_W = {"JN": 18, "PP": 22, "CL": 16, "SF": 16, "FS": 14, "EQ": 14}
items = []
seen = set()
for i in range(900):
    cls = R.choices(list(CLS_W), weights=list(CLS_W.values()))[0]
    while True:
        no = f"{R.randint(10, 89)}-{R.randint(10000, 99999)}"
        if no not in seen:
            seen.add(no)
            break
    uom, pk = R.choice({"EQ": [("EA", 1), ("EA", 1), ("EA", 1), ("BX", 6), ("CS", 12)],
                        "SF": [("BX", 100), ("BX", 50), ("BX", 12), ("CS", 10)],
                        "JN": [("CS", 4), ("CS", 6), ("CS", 2), ("EA", 1)],
                        "PP": [("CS", 6), ("CS", 12), ("CS", 24), ("CS", 30), ("CS", 96)],
                        "CL": [("CS", 100), ("CS", 150), ("CS", 250), ("CS", 500)],
                        "FS": [("CS", 250), ("CS", 500), ("CS", 1000), ("CS", 3000)]}[cls])
    unit = {"JN": 11.0, "PP": 3.4, "CL": 0.16, "SF": 0.30, "FS": 0.045, "EQ": 16.0}[cls] * R.uniform(0.6, 1.7)
    if cls == "SF" and pk <= 12:
        unit *= 12
    price = round(unit * pk, 2)
    unit_wt = {"JN": 8.5, "PP": 2.1, "CL": 0.09, "SF": 0.05, "FS": 0.02, "EQ": 3.0}[cls] * R.uniform(0.7, 1.4)
    items.append(dict(itm_no=no, dsc=f"{R.choice(WORDS[cls])} {R.choice(['', 'Pro ', 'Value ', 'Green '])}".strip(),
                      cls=cls, uom=uom, pk_qty=pk, lst_prc=max(price, 1.5), act_fl="Y" if R.random() < 0.88 else "N",
                      wt=round(max(0.3, pk * unit_wt), 1), pop=R.paretovariate(1.3)))
write("itm", ["itm_no", "dsc", "cls", "uom", "pk_qty", "lst_prc", "act_fl"],
      [[i[k] for k in ["itm_no", "dsc", "cls", "uom", "pk_qty", "lst_prc", "act_fl"]] for i in items])
act_items = [i for i in items if i["act_fl"] == "Y"]
inact = [i for i in items if i["act_fl"] == "N"]

# ---------------------------------------------------------------- orders, lines, shipments, receivables
CARR = {"01": ["UPSG", "FDXG", "LTL4", "OWN1"], "03": ["UPSG", "FDXG", "LTL2", "OWN3"],
        "07": ["UPSG", "FDXE", "LTL7"], "11": ["UPSG", "FDXG", "LTL4", "OWN9"]}
PROMOS = ["SPR24", "BTS24", "Q4FRT", "NEWCST", "SPR25", "BTS25", "GRN10", "Q4F25"]
oh, ol, shp, ar = [], [], [], []
doc = 3100000
shpn = 7700000
arno = 510000
weights = [max(0.05, R.paretovariate(1.6)) for _ in accts]
span = (D1 - D0).days
for n in range(42000):
    a = R.choices(accts, weights=weights)[0]
    d = D0 + dt.timedelta(days=R.randint(0, span))
    if d.weekday() >= 5:
        d -= dt.timedelta(days=d.weekday() - 4)
    if d < a["opn"]:
        d = min(D1, a["opn"] + dt.timedelta(days=R.randint(0, 60)))
    if a["sts"] == "C" and R.random() < 0.6:
        continue
    doc += R.randint(1, 4)
    seg = a["seg"]
    chnl = R.choices("EWPR", weights={"GV": [50, 20, 15, 15], "HC": [45, 25, 15, 15], "ED": [20, 45, 20, 15],
                                      "IN": [10, 40, 25, 25], "HO": [5, 45, 30, 20], "ZZ": [0, 60, 40, 0]}[seg])[0]
    stl, sst = R.choice(ship_tos[a["acct_no"]])
    days_old = (D1 - d).days
    if R.random() < 0.05:
        sts = "X"
    elif a["sts"] == "H" and days_old < 120:
        sts = "H"
    elif days_old < 3:
        sts = R.choice("OOS")
    elif days_old < 8:
        sts = R.choice("SSI")
    else:
        sts = "I"
    pro = R.choice(PROMOS) if R.random() < 0.12 and chnl in "WP" else ""
    nl = R.choices(range(1, 9), weights=[22, 20, 16, 13, 10, 8, 6, 5])[0]
    lines, merch_o, merch_s, wt = [], 0.0, 0.0, 0.0
    pool = act_items if R.random() < 0.985 else items
    chosen = R.sample(pool, k=min(nl, 40)) if R.random() < 0.3 else R.choices(pool, weights=[i["pop"] for i in pool], k=nl)
    seen_i = set()
    for ln, it in enumerate(chosen, start=1):
        if it["itm_no"] in seen_i:
            continue
        seen_i.add(it["itm_no"])
        oq = R.choices([1, 2, 3, 4, 5, 6, 8, 10, 12, 20, 40], weights=[30, 18, 10, 9, 7, 6, 5, 5, 4, 3, 2])[0]
        dp = R.choice([0, 0, 0, 0, 2, 3, 5, 5, 7.5, 10, 12.5, 15]) if chnl != "E" else R.choice([0, 0, 2, 3])
        if pro:
            dp = min(25.0, dp + R.choice([5, 10]))
        up = round(it["lst_prc"] * R.uniform(0.82, 1.0), 2)
        if sts in "SI":
            sq = oq if R.random() > 0.09 else R.randint(0, oq - 1) if oq > 1 else 0
        else:
            sq = 0
        merch_o += oq * up * (1 - dp / 100)
        merch_s += sq * up * (1 - dp / 100)
        wt += sq * it["wt"]
        ol.append([doc, len(seen_i), it["itm_no"], oq, sq, f"{up:.2f}", f"{dp:.1f}"])
    tot_c = round(merch_o * 100)
    oh.append([doc, a["acct_no"], stl, ymd(d), chnl, sts, pro, tot_c])
    if sts not in "SI" or merch_s <= 0:
        continue
    near = STATES[sst][1]
    whs = near if R.random() < 0.88 else R.choice([w for w in WHS if w != near])
    nsh = 2 if R.random() < 0.13 else 1
    shares = [1.0] if nsh == 1 else [r := round(R.uniform(0.4, 0.8), 2), round(1 - r, 2)]
    sd = bday(d, R.choices([0, 1, 2, 3, 5, 7], weights=[10, 40, 25, 12, 8, 5])[0])
    for k, sh in enumerate(shares):
        shpn += R.randint(1, 3)
        sdt = sd if k == 0 else bday(sd, R.randint(2, 9))
        if sdt > D1:
            sdt = D1
        w = round(max(1.0, wt * sh), 1)
        carr = R.choice(CARR[whs]) if w < 150 else R.choice([c for c in CARR[whs] if c.startswith(("LTL", "OWN"))])
        frt = 0 if (carr.startswith("OWN") or merch_s * sh > 750) else round((9.5 + w * R.uniform(0.35, 0.6)) * 100)
        sno = f"S{shpn}"
        shp.append([sno, doc, whs if k == 0 or R.random() < 0.5 else R.choice(list(WHS)), ymd(sdt), carr, f"{w:.1f}", frt])
        if sts != "I":
            continue
        arno += R.randint(1, 2)
        amt = round(merch_s * sh * 100) + frt
        terms = 45 if seg == "GV" else 30
        due = sdt + dt.timedelta(days=terms)
        late = R.random() < {"GV": 0.35, "ED": 0.2}.get(seg, 0.12)
        pdt = due + dt.timedelta(days=R.randint(1, 60)) if late else sdt + dt.timedelta(days=R.randint(5, terms))
        pdt_v = "" if pdt > D1 or (R.random() < 0.015) else ymd(pdt)
        ar.append([arno, "IN", sno, a["acct_no"], ymd(sdt), amt, ymd(due), pdt_v, ""])
        inv = arno
        if R.random() < 0.045:  # credit memo: return or price adjustment, positive amount, points at the invoice
            arno += 1
            cdt = min(D1, sdt + dt.timedelta(days=R.randint(3, 50)))
            ar.append([arno, "CM", "", a["acct_no"], ymd(cdt), round(amt * R.choice([0.05, 0.1, 0.2, 0.3, 1.0])),
                       ymd(cdt), ymd(cdt), inv])
        elif R.random() < 0.006:  # debit memo: freight or fee rebill
            arno += 1
            ddt = min(D1, sdt + dt.timedelta(days=R.randint(3, 30)))
            ar.append([arno, "DM", "", a["acct_no"], ymd(ddt), R.choice([2500, 3500, 5000, 7500]),
                       ymd(ddt + dt.timedelta(days=30)), "", inv])
write("oh", ["doc", "bt", "st_loc", "odt", "chnl", "sts", "pro", "tot_c"], oh)
write("ol", ["doc", "ln", "itm", "oq", "sq", "up", "dpct"], ol)
write("shp", ["shp_no", "doc", "whs", "sdt", "carr", "wt", "frt_c"], shp)
write("ar", ["ar_no", "typ", "shp_no", "bt", "adt", "amt_c", "due", "pdt", "ref_ar"], ar)
print({"acct": len(accts), "loc": len(locs), "itm": len(items), "oh": len(oh), "ol": len(ol), "shp": len(shp),
       "ar": len(ar), "cd": len(cd_rows)})
