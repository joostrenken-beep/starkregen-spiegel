"""Fließtiefe über das Querprofil und Wasserstand am Haus."""
import numpy as np
import pytest

from starkregen import schutz
from starkregen.model import analyse_terrain, flow_depth, manning_depth, run_fill_spill


def rinne(quer, nr=200, nc=201, laengs=0.005):
    y = np.arange(nr)[:, None]
    x = np.abs(np.arange(nc) - nc // 2)[None, :]
    return 20 + laengs * (nr - 1 - y) + quer * x


def normalabfluss(quer, Q, laengs=0.005, n=0.05):
    lo, hi = 0.0, 10.0
    b = quer * np.abs(np.arange(-40, 41))
    for _ in range(60):
        w = (lo + hi) / 2
        if (np.maximum(w - b, 0) ** (5 / 3)).sum() * laengs ** 0.5 / n < Q:
            lo = w
        else:
            hi = w
    return hi


def rechne(dem, regen, roof=None):
    v = np.ones_like(dem, bool)
    roof = np.zeros_like(v) if roof is None else roof
    h = analyse_terrain(dem, v, roof)
    r = run_fill_spill(h, regen)
    lake = r.lake_depth > 0.005
    alt = manning_depth(r.flow_volume, r.slope, 3600, 0.05)
    alt[lake | roof] = 0
    return flow_depth(h, r, 3600, 0.05, roof), alt


@pytest.mark.parametrize("quer", [0.01, 0.03])
@pytest.mark.parametrize("V", [1000, 3600, 10000])
def test_rinne_entspricht_normalabfluss(quer, V):
    dem = rinne(quer)
    regen = np.zeros_like(dem)
    regen[2, 100] = V
    neu, alt = rechne(dem, regen)
    soll = normalabfluss(quer, V / 3600)
    assert neu[100].max() == pytest.approx(soll, rel=0.05)
    assert alt[100].max() > 2 * soll            # 1-m-Rechnung überschätzt deutlich
    assert neu[100, 97] == pytest.approx(neu[100, 100] - 3 * quer, abs=0.01)


def test_breiter_flaechenabfluss_bleibt_unveraendert():
    dem = np.tile(20 - 0.01 * np.arange(100.0)[:, None], (1, 60))
    neu, alt = rechne(dem, np.full_like(dem, 0.2))
    assert alt[50, 30] < 0.05 or neu[50, 30] == pytest.approx(alt[50, 30], rel=0.05)
    assert neu[90, 30] == pytest.approx(alt[90, 30], rel=0.05)


def test_enge_gasse_staut_hoeher_als_offenes_profil():
    dem = rinne(0.01)
    roof = np.zeros_like(dem, bool)
    roof[60:140, 90:98] = roof[60:140, 103:111] = True
    regen = np.zeros_like(dem)
    regen[2, 100] = 10000
    offen, _ = rechne(dem, regen)
    eng, alt = rechne(np.where(roof, dem + 5, dem), regen, roof)
    assert offen[100, 100] < eng[100, 100] < alt[100, 100]
    assert (eng[roof] == 0).all()


def test_hang_wird_nicht_unter_wasser_gesetzt():
    """Quer abfallender Hang: das Profil darf nicht bergab weiterlaufen."""
    y, x = np.mgrid[0:120, 0:120].astype(float)
    dem = 50 - 0.05 * y - 0.05 * x
    regen = np.zeros_like(dem)
    regen[10, 10] = 5000
    neu, alt = rechne(dem, regen)
    assert neu.max() <= alt.max() + 1e-6


def test_wasserstand_am_haus_braucht_flaeche():
    ring = np.zeros((4, 10), int)
    ring[0], ring[1], ring[2, :3] = 1, 2, 3
    d = np.zeros((4, 10))
    d[0, 0] = 1.8                               # Kellerabgang 1 m²
    d[0, 1:6] = 0.12
    d[1, :5] = [0.6, 0.55, 0.7, 0.8, 0.52]
    d[2, :3] = 0.9                              # Ring kleiner als 5 m²
    haus = schutz.depth_on_area(d, ring, 4, 5)
    assert haus == pytest.approx([0.12, 0.52, 0.0, 0.0])
    assert list(schutz.hazard_level(d, ring, 4, 5, [0.1, 0.3, 0.5])) == [1, 3, 0, 0]


def test_pfuetze_in_der_rinne_engt_das_profil_nicht_ein():
    dem = rinne(0.03)
    regen = np.zeros_like(dem)
    regen[2, 100] = 3600
    glatt, _ = rechne(dem, regen)
    dem[95:98, 99:102] -= 0.06
    neu, _ = rechne(dem, regen)
    assert neu[88:94, 100].max() < 1.3 * glatt[91, 100]


def test_gelaendekante_staut_kein_wasser_in_der_luft():
    """Neben der Rinne fällt das Gelände um 30 cm ab: dort läuft Wasser ab, es steht nicht."""
    dem = rinne(0.03)
    regen = np.zeros_like(dem)
    regen[2, 100] = 20000
    offen, _ = rechne(dem, regen)
    kante = dem.copy()
    kante[:, 108:160] = dem[:, 100:101] - 0.3
    kante[:, 160:] += 5
    neu, _ = rechne(kante, regen)
    assert neu[100, 100] <= offen[100, 100] + 0.01


def test_maeander_zaehlt_den_abfluss_nur_einmal():
    """Fließweg mit Querstrecken: Tiefe bleibt in der Größenordnung des geraden Laufs."""
    dem = rinne(0.03)
    regen = np.zeros_like(dem)
    regen[2, 100] = 5000
    gerade, _ = rechne(dem, regen)
    y = np.arange(200)
    mitte = 100 + np.round(8 * np.sin(y / 8)).astype(int)
    x = np.abs(np.arange(201)[None, :] - mitte[:, None])
    dem2 = 20 + 0.005 * (199 - y)[:, None] + 0.03 * x
    neu, _ = rechne(dem2, regen)
    assert np.median(neu[60:140].max(axis=1)) < 1.6 * gerade[60:140].max()
