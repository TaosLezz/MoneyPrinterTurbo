"""Public-domain source data, downloaded once and cached outside git.

Terrain is measured, not painted: NOAA NCEI ETOPO 2022 (60 arc-seconds, ice
surface). Earth imagery is NASA Blue Marble Next Generation.
"""

from __future__ import annotations

import os
import re
import struct
import sys
import urllib.request
from pathlib import Path

import numpy as np

from filelock import FileLock

ROOT = Path(__file__).resolve().parents[2]
HOME = Path(os.environ.get("MPT_CREATIVE_HOME", ROOT / "storage" / "creative"))
ERDDAP = "https://oceanwatch.pifsc.noaa.gov/erddap/griddap/ETOPO_2022_v1_60s.nc"
BLUE_MARBLE = (
    "https://assets.science.nasa.gov/content/dam/science/esd/eo/images/bmng/"
    "bmng-topography-bathymetry/january/world.topo.bathy.200401.3x5400x2700.jpg"
)
CREDITS = {
    "terrain": "Địa hình: NOAA NCEI ETOPO 2022",
    "earth_color": "Ảnh Trái Đất: NASA Blue Marble",
}

# name: (south, north, west, east, stride). Longitudes run 0-360.
REGIONS = {
    "terrain_world": (-89.99, 89.99, 0.01, 359.99, 4),
    "terrain_sunda": (-12, 26, 92, 128, 1),
    "terrain_atlantic": (20, 50, 310, 345, 1),
    "terrain_mariana": (6, 20, 136, 152, 1),
    "terrain_himalaya": (25, 31, 83, 90, 1),
}


def _download(url: str, target: Path, limit=600 * 1024**2):
    request = urllib.request.Request(url, headers={"User-Agent": "MoneyPrinterTurbo"})
    partial = target.with_suffix(".part")
    with urllib.request.urlopen(request, timeout=180) as r, partial.open("wb") as f:
        total = 0
        while block := r.read(1 << 20):
            total += len(block)
            if total > limit:
                raise ValueError("Download is larger than expected")
            f.write(block)
    partial.replace(target)


def read_netcdf3(path: Path) -> dict[str, np.ndarray]:
    """Variables of a classic netCDF file without record dimensions."""
    data = path.read_bytes()
    if data[:4] not in (b"CDF\x01", b"CDF\x02"):
        raise ValueError("Not a classic netCDF file")
    wide = data[3] == 2
    at = 8

    def integer():
        nonlocal at
        value = struct.unpack_from(">i", data, at)[0]
        at += 4
        return value

    def name():
        nonlocal at
        size = integer()
        value = data[at : at + size].decode()
        at += (size + 3) // 4 * 4
        return value

    sizes = {1: 1, 2: 1, 3: 2, 4: 4, 5: 4, 6: 8}
    kinds = {1: "i1", 2: "S1", 3: ">i2", 4: ">i4", 5: ">f4", 6: ">f8"}

    def attributes():
        nonlocal at
        integer()
        for _ in range(integer()):
            name()
            size = sizes[integer()]
            size *= integer()
            at += (size + 3) // 4 * 4

    integer()
    dims = []
    for _ in range(integer()):
        name()
        dims.append(integer())
    attributes()
    integer()
    result = {}
    for _ in range(integer()):
        label = name()
        shape = [dims[integer()] for _ in range(integer())]
        attributes()
        kind = integer()
        integer()
        begin = struct.unpack_from(">q" if wide else ">i", data, at)[0]
        at += 8 if wide else 4
        count = int(np.prod(shape))
        result[label] = np.frombuffer(data, kinds[kind], count, begin).reshape(shape)
    return result


def _terrain(name: str, target: Path):
    south, north, west, east, stride = REGIONS[name]
    query = f"?z[({south}):{stride}:({north})][({west}):{stride}:({east})]"
    raw = target.with_suffix(".nc")
    if not raw.exists():
        _download(ERDDAP + query, raw)
    grid = read_netcdf3(raw)
    z = grid["z"].astype("<f4")
    if not np.isfinite(z).all() or not -11100 < z.min() < z.max() < 8900:
        raise ValueError(f"{name}: implausible elevations")
    partial = target.with_suffix(".part.npz")
    np.savez(partial, z=z, lat=grid["latitude"].astype("<f8"),
             lon=grid["longitude"].astype("<f8"))
    partial.replace(target)
    raw.unlink()


def fetch(name: str) -> Path:
    """Local path of a named asset. Terrain is npz with z (metres), lat, lon."""
    folder = HOME / "assets"
    folder.mkdir(parents=True, exist_ok=True)
    if not re.fullmatch(r"[a-z_]+", name):
        raise ValueError("Invalid asset name")
    with FileLock(str(folder / f"{name}.lock")):
        if name == "earth_color":
            target = folder / "earth_color.jpg"
            if not target.exists():
                _download(BLUE_MARBLE, target)
        elif name in REGIONS:
            target = folder / f"{name}.npz"
            if not target.exists():
                _terrain(name, target)
        else:
            raise ValueError(f"Unknown asset {name}")
    return target


if __name__ == "__main__":
    for asset in sys.argv[1:] or ("earth_color", *REGIONS):
        print(fetch(asset))
