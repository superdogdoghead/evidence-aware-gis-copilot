import unittest
from pyproj import Transformer
from generic_reference import project_reference,map_location

CRS = "+proj=laea +lat_0=40.677 +lon_0=-74.007 +datum=WGS84 +units=m +type=crs"

class ReferenceTests(unittest.TestCase):
    def test_exact_reprojection_and_inverse(self):
        a=[-74.008,40.677]; b=[-74.006,40.678]
        doc={"type":"FeatureCollection","features":[
            {"type":"Feature","properties":{"name":"Road"},"geometry":{"type":"LineString","coordinates":[a,b]}},
            {"type":"Feature","properties":{"name":"Place"},"geometry":{"type":"Point","coordinates":a}}]}
        p=project_reference(doc,CRS)
        t=Transformer.from_crs("EPSG:4326",CRS,always_xy=True)
        x,y=t.transform(*a)
        self.assertAlmostEqual(p["lines"][0]["xy"][0][0],x,places=7)
        self.assertAlmostEqual(p["points"][0]["xy"][1],y,places=7)
        self.assertEqual(p["feature_count"],2)
        loc=map_location([x,y],[x-10,y-10,x+10,y+10],CRS)
        self.assertAlmostEqual(loc["centre"][0],a[0],places=7)
        self.assertAlmostEqual(loc["centre"][1],a[1],places=7)
    def test_reject_bad_inputs(self):
        for g in ({"type":"Point","coordinates":[500000,600000]},{"type":"Polygon","coordinates":[]},{"type":"LineString","coordinates":[[0,0]]}):
            with self.assertRaises(ValueError):
                project_reference({"type":"FeatureCollection","features":[{"type":"Feature","geometry":g}]},CRS)
        with self.assertRaises(ValueError):
            project_reference({"type":"FeatureCollection","crs":{"type":"name","properties":{"name":"EPSG:3857"}},"features":[]},CRS)

if __name__ == "__main__": unittest.main()