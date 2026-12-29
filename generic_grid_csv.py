"""Explicit bounded CSV-to-grid conversion with a raw byte seal."""
import base64, binascii, csv, io, re, hashlib, math
from decimal import Decimal
from generic_point_review import _json
CSV_SCHEMA="documented-grid-csv/1"
LIMIT=10000
MAX_CSV=5*1024*1024
FIELDS={"encoding","delimiter","decimal","id_field","x_field","y_field","value_field","missing_tokens","zero_tokens","scope","confirmed"}
def convert_csv(envelope,config,reconstruct):
    if set(envelope) not in ({"schema","csv_base64","mapping"},{"schema","csv_base64","mapping","preclip"}): raise ValueError("Invalid grid CSV envelope")
    m=envelope["mapping"]
    if not isinstance(m,dict) or set(m)!=FIELDS or m["confirmed"] is not True: raise ValueError("Confirm CSV mapping and published/missing-value codes")
    if m["encoding"] not in ("utf-8-sig","cp1252","latin-1") or m["delimiter"] not in (",",";","\t") or m["decimal"] not in (".",",") or m["delimiter"]==m["decimal"]: raise ValueError("Choose distinct delimiter and decimal convention, and encoding")
    try:
        if not isinstance(envelope["csv_base64"],str): raise ValueError("CSV bytes required")
        data=base64.b64decode(envelope["csv_base64"],validate=True)
        if not 0<len(data)<=MAX_CSV: raise ValueError("Use scoped CSV up to 5 MiB")
        text=data.decode(m["encoding"],errors="strict")
    except (UnicodeError,binascii.Error) as e: raise ValueError("Invalid CSV bytes or selected encoding") from e
    receipt=envelope.get("preclip")
    if receipt is not None:
        wanted={"schema","filename","member","source_bytes","source_sha256","archive_bytes","archive_sha256","subset_sha256","subset_bytes","total_records","selected_records","config"}
        if not isinstance(receipt,dict) or set(receipt)!=wanted or receipt["schema"]!="grid-local-clip/1": raise ValueError("Invalid local clipping receipt")
        def sha(x):return isinstance(x,str) and re.fullmatch(r"[a-f0-9]{64}",x)
        if not sha(receipt["source_sha256"]) or receipt["subset_sha256"]!=hashlib.sha256(data).hexdigest() or receipt["subset_bytes"]!=len(data):raise ValueError("Local clipping receipt subset fingerprint mismatch")
        if not isinstance(receipt["filename"],str) or not receipt["filename"] or len(receipt["filename"])>260:raise ValueError("Invalid clipping filename")
        if any(type(receipt[k]) is not int or receipt[k]<1 for k in ("source_bytes","subset_bytes","total_records","selected_records")) or receipt["source_bytes"]>256*1024*1024 or receipt["source_bytes"]<len(data) or receipt["selected_records"]>receipt["total_records"]:raise ValueError("Invalid clipping receipt counts")
        if receipt["member"] is None:
            if receipt["archive_bytes"] is not None or receipt["archive_sha256"] is not None:raise ValueError("Unexpected archive metadata")
        elif not isinstance(receipt["member"],str) or len(receipt["member"])>250 or type(receipt["archive_bytes"]) is not int or not 1<=receipt["archive_bytes"]<=256*1024*1024 or not sha(receipt["archive_sha256"]):raise ValueError("Invalid clipping archive metadata")
        clip=receipt["config"]
        if not isinstance(clip,dict) or set(clip)!={"encoding","delimiter","decimal","x_field","y_field","bounds","crs"} or any(clip[k]!=m[k] for k in ("encoding","delimiter","decimal","x_field","y_field")) or clip["crs"]!=config["crs"]:raise ValueError("Local clipping mapping or CRS changed; crop original again")
        bb=clip["bounds"]
        if not isinstance(bb,list) or len(bb)!=4 or any(type(v) not in (float,int) or not math.isfinite(v) or abs(v)>1e12 for v in bb) or bb[0]>=bb[2] or bb[1]>=bb[3]:raise ValueError("Invalid local clipping extent")
    if "\x00" in text: raise ValueError("NUL in CSV")
    fields=[m[k] for k in ("id_field","x_field","y_field","value_field")]
    if any(not isinstance(x,str) or not x or len(x)>200 for x in fields) or len(set(fields))!=4: raise ValueError("Specify four distinct CSV fields")
    missing,zeros=m["missing_tokens"],m["zero_tokens"]
    if any(not isinstance(v,list) or len(v)>20 or any(not isinstance(x,str) or len(x)>80 for x in v) for v in (missing,zeros)) or set(missing)&set(zeros): raise ValueError("Distinct explicit missing and published-zero tokens required")
    def number(token,label,coords=False):
        token=token.strip()
        pattern=r"[+-]?(?:\d+(?:D\d+)?|D\d+)".replace("D",re.escape(m["decimal"]))
        if not re.fullmatch(pattern,token): raise ValueError(label+": invalid number or undeclared code")
        d=Decimal(token.replace(m["decimal"],"."))
        if not d.is_finite() or abs(d)>1e12 or (coords and d.as_tuple().exponent<-6): raise ValueError(label+": unsupported precision or magnitude")
        return float(d)
    reader=csv.reader(io.StringIO(text,newline=""),delimiter=m["delimiter"],strict=True)
    all_features=[];states=[]
    try:
        header=next(reader)
        if not header or any(not h or len(h)>200 for h in header) or len(header)!=len(set(header)) or len(header)>200: raise ValueError("Empty or duplicate CSV header")
        if not set(fields)<=set(header): raise ValueError("Mapped CSV field not found")
        for i,rec in enumerate(reader,2):
            if len(all_features)>=LIMIT: raise ValueError("Scope CSV first: maximum 10000 data rows")
            if len(rec)!=len(header): raise ValueError(f"CSV record {i}: unequal column count")
            p=dict(zip(header,rec));ident=p[m["id_field"]]
            if not ident.strip() or len(ident)>300: raise ValueError(f"CSV record {i}: missing or oversized ID")
            v=p[m["value_field"]].strip()
            state="reported_missing" if v in missing else "published_zero_code" if v in zeros else "published_value"
            val=None if state=="reported_missing" else 0 if state=="published_zero_code" else number(v,f"CSV record {i} value")
            p[m["value_field"]]=val
            x,y=[number(p[k],f"CSV record {i} coordinate",True) for k in fields[1:3]]
            if receipt is not None and not(bb[0]<=x<bb[2] and bb[1]<=y<bb[3]):raise ValueError("CSV record outside clipping receipt extent")
            all_features.append({"type":"Feature","id":ident,"geometry":{"type":"Point","coordinates":[x,y]},"properties":p})
            states.append({"source_id":ident,"csv_record":i,"original_value_token":v,"state":state})
    except (StopIteration,csv.Error) as e: raise ValueError("Malformed CSV") from e
    if receipt is not None and len(states)!=receipt["selected_records"]:raise ValueError("Local clipping receipt selected count mismatch")
    # Validate all rows, even those with missing values, before exclusion.
    checked_all=reconstruct(_json({"type":"FeatureCollection","features":all_features}),config)
    rows=checked_all["evidence"]["rows"];scope=m["scope"];unpublished=[]
    if scope is not None:
        if not isinstance(scope,list) or len(scope)!=4 or any(type(v) is not int or abs(v)>1000000000 for v in scope): raise ValueError("Scope requires integer lattice indices: min column,row; exclusive max column,row")
        c0,r0,c1,r1=scope
        if not 0<(c1-c0)*(r1-r0)<=LIMIT or c1<=c0 or r1<=r0: raise ValueError("Explicit rectangular support must contain 1-10000 cells")
        keys={(a["grid_column"],a["grid_row"]) for a in rows}
        if any(not(c0<=c<c1 and r0<=r<r1) for c,r in keys): raise ValueError("Published row lies outside stated support")
        from generic_grid_support import _setting_decimal
        ox,oy,size=(_setting_decimal(config[k],k) for k in ("origin_x","origin_y","size_m"))
        if receipt is not None and [float(ox+c0*size),float(oy+r0*size),float(ox+c1*size),float(oy+r1*size)]!=receipt["config"]["bounds"]:raise ValueError("Clipping extent differs from declared complete grid scope; crop original again")
        from pyproj import CRS, Transformer
        from pyproj.exceptions import ProjError
        tr=Transformer.from_crs(CRS.from_user_input(config["crs"]),4326,always_xy=True,allow_ballpark=False)
        try:
            xx=[float(ox+c*size) for c in (c0,c1,c1,c0)]
            yy=[float(oy+r*size) for r in (r0,r0,r1,r1)]
            lons,lats=tr.transform(xx,yy,errcheck=True)
            if not all(-180<=lon<=180 and -90<=lat<=90 for lon,lat in zip(lons,lats)):raise ValueError("Invalid declared support coordinates")
        except ProjError as e:raise ValueError("Invalid declared support coordinates") from e
        for r in range(r0,r1):
            for c in range(c0,c1):
                if (c,r) not in keys:
                    x,y=ox+c*size,oy+r*size
                    unpublished.append({"grid_column":c,"grid_row":r,"native_bounds_xy":list(map(float,[x,y,x+size,y+size])),"state":"unpublished"})
    for a,s in zip(rows,states): s.update({k:a[k] for k in ("grid_column","grid_row","native_bounds_xy")})
    included=[f for f,s in zip(all_features,states) if s["state"]!="reported_missing"]
    if not included: raise ValueError("No numeric published cells to reconstruct")
    checked=reconstruct(_json({"type":"FeatureCollection","features":included}),config)
    ev=checked["evidence"];ev.pop("sha256")
    ev["csv_conversion"]={"schema":CSV_SCHEMA,"csv_bytes_sha256":hashlib.sha256(data).hexdigest(),
      "file_bytes":len(data),"mapping":m,"original_rows":len(states),"eligible_cells":len(included),
      "reported_missing_cells":len(states)-len(included),"unpublished_cells":len(unpublished) if scope is not None else None,
      "expected_cells":None if scope is None else len(states)+len(unpublished),"records":states,"unpublished":unpublished,
      "limitations":["Unpublished and reported-missing cells excluded from numeric support; absent count known only inside declared scope.",
        "Published-zero codes are user-confirmed; privacy-perturbed zero is not exact underlying zero.",
        "CSV values are not assumed independent observations. Original CSV bytes and mapping required to recompute."]}
    if receipt is not None:ev["csv_conversion"]["preclip"]={**receipt,"source_limitation":"Original source hash and extent supplied by local clipping client; server verifies exact subset bytes, fields, count and extent, not original authorship or completeness."}
    return checked
