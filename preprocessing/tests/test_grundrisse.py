"""Mehrere Hausnummern auf demselben Grundriss bekommen dieselben Werte."""
import geopandas as gpd
import numpy as np
from rasterio.transform import from_origin
from shapely.geometry import box

from starkregen import landcover, schutz


def test_hausnummern_mit_gleichem_grundriss():
    a, b = box(5, 5, 12, 12), box(20, 5, 27, 12)
    # gleicher Grundriss, andere Punktreihenfolge
    a2 = box(5, 5, 12, 12, ccw=False)
    g = gpd.GeoDataFrame(geometry=[a, b, a2], crs="EPSG:25832")
    rep = landcover.shared_footprints(g)
    assert rep.tolist() == [2, 1, 2]
    bid = landcover.rasterize_buildings(g, from_origin(0, 20, 1, 1), (20, 35))
    assert set(np.unique(bid)) == {0, 2, 3}          # nur der letzte Eintrag steht im Raster
    ring = landcover.building_ring(bid, 2)
    haus = schutz.depth_on_area(np.where(ring == 3, 0.4, 0.0), ring, 3, 5)
    assert haus.tolist() == [0.0, 0.0, 0.4]
    assert haus[rep].tolist() == [0.4, 0.0, 0.4]


def test_keine_gebaeude():
    assert len(landcover.shared_footprints(gpd.GeoDataFrame(geometry=[], crs="EPSG:25832"))) == 0
