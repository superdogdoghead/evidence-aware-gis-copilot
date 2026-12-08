"""Create original fictional demo footprints. Coordinates are an invented offshore grid."""
import json
from pathlib import Path
import math

output = Path(__file__).with_name("synthetic-demo")
output.mkdir(exist_ok=True)
primary, reference = [], []
for y in range(13):
    for x in range(17):
        if (x - 8)**2 / 85 + (y - 6)**2 / 61 > 1 or (x + 3*y) % 17 == 4:
            continue
        lon = 0.045 + x*.00165 + math.sin(y*.35)*.00115
        lat = 0.025 + y*.00148 + math.sin(x*.42)*.00072
        width = .00062 + (x*7 + y*3)%9*.000055
        height = .00047 + (x*5 + y*7)%7*.000063
        paired = (x < 7 or 8 <= x <= 10 and 5 <= y <= 8) and (y+x)%5 != 3
        function = "Residence" if (paired and (x+y)%5 != 0) or (not paired and (x+y)%5 == 0) else (
            "Office" if (x+2*y)%3 == 0 else "Civic")
        z = 7 + (x*11+y*17)%47 + (y*17+x)/1000

        def polygon(west,south,east,north):
            return {"type":"Polygon","coordinates":[[[west,south],[east,south],[east,north],[west,north],[west,south]]]}

        primary.append({"type":"Feature","properties":{"label":f"P-{len(primary)+1:03d}","Function":function,"Height":z},
                 "geometry":polygon(lon,lat,lon+width,lat+height)})
        if paired:
            reference.append({"type":"Feature","properties":{"label":f"R-{len(reference)+1:03d}"},
                "geometry":polygon(lon+width*.2,lat+height*.18,lon+width*.92,lat+height*.9)})

for name,rows in [("fictional-primary.geojson",primary),("fictional-reference.geojson",reference)]:
    (output/name).write_text(json.dumps({"type":"FeatureCollection","features":rows},separators=(",",":"))+"\n",encoding="utf-8")
print(f"{len(primary)} primary and {len(reference)} reference footprints.")
