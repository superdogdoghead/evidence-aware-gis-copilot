"""Small entirely fictional teaching inputs, generated locally. No public or private records."""
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED


def _zip(members):
    out = BytesIO()
    with ZipFile(out, 'w', compression=ZIP_DEFLATED) as z:
        for name, body in sorted(members.items()):
            info = ZipInfo(name, (1980,1,1,0,0,0))
            info.compress_type = ZIP_DEFLATED
            z.writestr(info, body)
    return out.getvalue()


@lru_cache(maxsize=1)
def teaching_files():
    import numpy as np
    from rasterio.io import MemoryFile
    from rasterio.transform import from_origin
    # Fictional 2 x 1 km lattice; six explicitly published values, including one zero.
    fine = (
        "id;x;y;count\n"
        "F1;4321050;3210050;0\nF2;4321150;3210050;5\nF3;4321250;3210050;10\n"
        "F4;4322050;3210050;3\nF5;4322150;3210050;7\nF6;4322250;3210050;4\n"
    ).encode()
    coarse = "id;x;y;count\nC1;4321500;3210500;16\nC2;4322500;3210500;15\n".encode()
    raster = np.ones((10,20),dtype="float32")
    raster[-1,:3] = [1,2,4]
    raster[-1,10:13] = [1,3,2]
    def tiff(a):
        with MemoryFile() as mem:
            with mem.open(driver="GTiff",height=10,width=20,count=1,dtype="float32",
                          crs="EPSG:3035",transform=from_origin(4321000,3211000,100,100)) as dst:
                dst.write(a,1)
            return mem.read()
    return {"teaching-grid.zip":_zip({"fine.csv":fine,"coarse.csv":coarse}),
            "teaching-density.tif":tiff(raster),"teaching-root.tif":tiff(np.sqrt(raster))}


def teaching_manifest():
    pack={"id":"synthetic-teaching-v1","files":[{"name":n,"bytes":len(b),"sha256":sha256(b).hexdigest()} for n,b in teaching_files().items()]}
    return {"case_id":"synthetic-teaching-v1","provided_locally":True,"local_pack":pack["id"],"packs":[pack],"files":pack["files"]}


def teaching_archive():
    return _zip({**teaching_files(),"README.txt":b"Fictional teaching inputs only. No real-world locations, observations or thesis results are claimed.\n"})
