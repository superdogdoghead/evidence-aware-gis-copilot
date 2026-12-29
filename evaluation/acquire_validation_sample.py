"""Acquire the public Census 2020 same-source benchmark; no raw geometry committed."""
import argparse,csv,json
from pathlib import Path
import acquire_area_review as a

def acquire(output):
    output.mkdir(parents=True,exist_ok=True)
    a.BBOX=(-74.01386499957614,40.67174800024314,-74.00267200021064,40.68305400030303)
    src,source_url=a.download(a.SOURCE,["GEOID","NAME","POP100"])
    a.BBOX=(-74.009,40.676,-74.005,40.679)
    target,target_url=a.download(a.TARGET,["GEOID","NAME","POP100"])
    assert len(src["features"])==7 and len(target["features"])==4
    assert sum(x["properties"]["POP100"] for x in src["features"])==15330
    (output/"source.geojson").write_text(json.dumps(src),encoding="utf-8")
    (output/"target-observed.geojson").write_text(json.dumps(target),encoding="utf-8")
    with (output/"observations.csv").open("w",encoding="utf-8",newline="") as f:
        writer=csv.writer(f);writer.writerow(["id","observed"])
        writer.writerows((x["id"],x["properties"].pop("POP100")) for x in target["features"])
    (output/"target-holdout.geojson").write_text(json.dumps(target),encoding="utf-8")
    (output/"queries.json").write_text(json.dumps({"source":source_url,"target":target_url},indent=2),encoding="utf-8")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("out",type=Path);args=p.parse_args();acquire(args.out)
