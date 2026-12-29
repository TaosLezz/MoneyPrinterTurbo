"""Public-domain source data, downloaded once and cached outside git.

Terrain is measured, not painted: NOAA NCEI ETOPO 2022 (60 arc-seconds, ice
surface), and USGS SRTM through the Terrain Tiles open dataset where a single
mountain needs finer detail. Earth imagery is NASA Blue Marble Next Generation.
"""

from __future__ import annotations

import math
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
TILES = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
CREDITS = {
    "terrain": "Địa hình: NOAA NCEI ETOPO 2022",
    "everest": "Địa hình Everest: Mapzen Terrain Tiles, SRTM (USGS)",
    "earth_color": "Ảnh Trái Đất: NASA Blue Marble",
}

# name: (south, north, west, east, stride). Longitudes run 0-360.
REGIONS = {
    "terrain_world": (-89.99, 89.99, 0.01, 359.99, 4),
    "terrain_sunda": (-12, 26, 92, 128, 1),
    "terrain_atlantic": (20, 50, 310, 345, 1),
    "terrain_mariana": (6, 20, 136, 152, 1),
}

# name: (latitude, longitude, zoom, tiles on each side of the centre tile)
PEAKS = {"everest": (27.98806, 86.92528, 11, 2)}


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


def _peak(name: str, target: Path):
    """Square metre grid centred on a summit: npz with z and spacing (metres)."""
    from PIL import Image

    lat, lon, zoom, reach = PEAKS[name]
    size = 2**zoom
    x = (lon + 180) / 360 * size
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * size
    rows = []
    for row in range(int(y) - reach, int(y) + reach + 1):
        line = []
        for col in range(int(x) - reach, int(x) + reach + 1):
            tile = target.with_name(f"{name}-{zoom}-{col}-{row}.png")
            if not tile.exists():
                _download(TILES.format(z=zoom, x=col, y=row), tile, 4 * 1024**2)
            with Image.open(tile) as image:
                line.append(np.asarray(image.convert("RGB"), np.float32))
        rows.append(np.concatenate(line, 1))
    mosaic = np.concatenate(rows, 0)
    z = mosaic[..., 0] * 256 + mosaic[..., 1] + mosaic[..., 2] / 256 - 32768
    row, col = (int((v - int(v) + reach) * 256) for v in (y, x))
    near = z[row - 20 : row + 21, col - 20 : col + 21]
    drow, dcol = np.unravel_index(near.argmax(), near.shape)
    row, col = row + drow - 20, col + dcol - 20
    half = min(row, col, z.shape[0] - 1 - row, z.shape[1] - 1 - col)
    z = z[row - half : row + half + 1, col - half : col + half + 1][::-1]
    if not 8000 < z.max() < 9000:
        raise ValueError(f"{name}: implausible summit {z.max():.0f} m")
    spacing = 40_075_017 / size / 256 * math.cos(math.radians(lat))
    partial = target.with_suffix(".part.npz")
    np.savez(partial, z=z.astype("<f4"), spacing=spacing)
    partial.replace(target)
    for tile in target.parent.glob(f"{name}-{zoom}-*.png"):
        tile.unlink()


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
        elif name in REGIONS or name in PEAKS:
            target = folder / f"{name}.npz"
            if not target.exists():
                (_terrain if name in REGIONS else _peak)(name, target)
        else:
            raise ValueError(f"Unknown asset {name}")
    return target


if __name__ == "__main__":
    for asset in sys.argv[1:] or ("earth_color", *REGIONS, *PEAKS):
        print(fetch(asset))
