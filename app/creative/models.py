"""Library of the user's own 3D models: .glb files checked before Blender opens them.

A file is copied to HOME/models/<id>/ under the hash of its content, next to a
model.json with its licence, author and the animations it contains. Storyboards
name a model by id. Models are never committed: each machine has its own library.

    python -m app.creative.models add trex.glb --id trex --licence CC0 --author Quaternius
    python -m app.creative.models starter
    python -m app.creative.models list
    python -m app.creative.models trial trex --place jungle --time golden
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import os
import re
import shutil
import struct
import sys
import unicodedata
from datetime import date
from pathlib import Path
from typing import Annotated, Literal

from filelock import FileLock
from pydantic import BaseModel, ConfigDict, Field

from app.creative.assets import HOME

LIBRARY = HOME / "models"
MAX_BYTES = 200 * 1024**2
MAX_JSON = 64 * 1024**2
MAX_TRIANGLES = 2_000_000
MAX_PIXELS = 8192
# Extensions a file may require that Blender 4.5 imports.
READABLE = {
    "KHR_draco_mesh_compression", "KHR_mesh_quantization", "KHR_texture_transform",
    "KHR_lights_punctual", "KHR_materials_unlit", "KHR_materials_clearcoat",
    "KHR_materials_transmission", "KHR_materials_volume", "KHR_materials_ior",
    "KHR_materials_specular", "KHR_materials_sheen", "KHR_materials_emissive_strength",
    "KHR_materials_iridescence", "KHR_materials_anisotropy", "KHR_materials_variants",
    "KHR_materials_pbrSpecularGlossiness", "KHR_animation_pointer", "EXT_texture_webp",
    "EXT_mesh_gpu_instancing",
}
# Four dinosaurs by Quaternius, public domain (CC0), to try the library with.
STARTER = (
    ("trex", "T-Rex", 4.0, "UYtneO5FpF", "34eed102-48f0-43dd-bc6f-ef7a6dfddfbb",
     "e1c9862deef89f096c7d85dacf62aa9ce48089e5867d2bf632ed1e1733013349"),
    ("raptor", "Velociraptor", 1.6, "cnlGH2UcDd", "c1f0c4cb-c84f-415c-8323-d8cb871a2126",
     "1d9ecad0a65c0c858a216ff25f224d02b18ce86fa0ed4df8f9ecece43f3a745c"),
    ("trike", "Triceratops", 2.8, "IGvrUqGrRM", "6aa1f3ff-b9b3-4bb5-9d85-b2ffa514f0cc",
     "79ade346de5e778a58ce8c253c7e6dbd505499176a616583d1a29fa4624f498c"),
    ("stego", "Stegosaurus", 3.6, "eFcNbOlpvl", "6f8f4ac6-f9e8-488d-97a8-220b9b2fd02a",
     "a3dff577342e98f847d1ec4985f28d594c47d2e7d9b05cab78ae8aecf2272f35"),
)
Licence = Literal["CC0", "CC-BY", "own", "purchased", "unknown"]


class ModelError(ValueError):
    """Why a file cannot be used, in words for the person who chose it."""


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str  # as storyboards use it: "run"
    track: str  # as the file has it: "Armature|TRex_Run"
    seconds: float


class Entry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,31}$")]
    name: Annotated[str, Field(min_length=1, max_length=80)]
    sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    bytes: int
    licence: Licence
    author: Annotated[str, Field(max_length=120)] = ""
    source: Annotated[str, Field(max_length=500)] = ""
    added: str
    triangles: int
    skinned: bool
    actions: list[Action] = []
    # Real standing height in metres, used when a storyboard gives none.
    height: Annotated[float, Field(gt=0, le=200)] | None = None
    # Degrees to turn a model that does not face the glTF front. None: found from its
    # own walk, else the glTF front.
    turn: Annotated[float, Field(ge=-360, le=360)] | None = None

    @property
    def path(self) -> Path:
        return LIBRARY / self.id / f"{self.sha256[:12]}.glb"

    @property
    def credit(self) -> str:
        """What a published video owes the author; empty when nothing is owed."""
        if self.licence != "CC-BY":
            return ""
        return f"Mẫu 3D {self.name}: {self.author} (CC BY)" + (f", {self.source}" if self.source else "")


def slug(name: str) -> str:
    plain = unicodedata.normalize("NFD", name.replace("đ", "d").replace("Đ", "D"))
    plain = "".join(c for c in plain if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", "_", plain).strip("_")[:32].strip("_") or "model"


# ---------------------------------------------------------------- reading a file


def _chunks(data: bytes) -> tuple[dict, bytes]:
    if len(data) < 20 or data[:4] != b"glTF":
        raise ModelError(
            "Đây không phải file .glb. Nếu bạn có .gltf, .fbx, .obj hoặc .blend, hãy mở bằng "
            "Blender rồi File > Export > glTF 2.0, chọn định dạng glTF Binary (.glb)."
        )
    version, length = struct.unpack_from("<II", data, 4)
    if version != 2:
        raise ModelError(f"File là glTF {version}.0, cần glTF 2.0.")
    if length > len(data):
        raise ModelError("File bị thiếu dữ liệu, hãy tải lại.")
    size, kind = struct.unpack_from("<II", data, 12)
    if kind != 0x4E4F534A or size > MAX_JSON or 20 + size > len(data):
        raise ModelError("File .glb hỏng ở phần mô tả.")
    try:
        doc = json.loads(data[20 : 20 + size])
    except (ValueError, RecursionError):
        raise ModelError("File .glb hỏng ở phần mô tả.") from None
    if not isinstance(doc, dict):
        raise ModelError("File .glb hỏng ở phần mô tả.")
    at, body = 20 + size, b""
    if at + 8 <= len(data):
        size, kind = struct.unpack_from("<II", data, at)
        if kind == 0x004E4942:
            body = data[at + 8 : at + 8 + size]
    return doc, body


def _pictures(doc: dict, body: bytes):
    """Refuse a texture so large that opening it would exhaust memory."""
    from PIL import Image

    views = doc.get("bufferViews", [])
    for image in doc.get("images", []):
        if "bufferView" not in image:
            continue
        view = views[image["bufferView"]]
        start = view.get("byteOffset", 0)
        try:
            with Image.open(io.BytesIO(body[start : start + view["byteLength"]])) as picture:
                width, height = picture.size
        except Image.DecompressionBombError:
            width = height = MAX_PIXELS + 1
        except OSError:
            continue  # a format Pillow lacks; Blender decides
        if max(width, height) > MAX_PIXELS:
            raise ModelError(f"Ảnh bề mặt lớn hơn {MAX_PIXELS} điểm ảnh, hãy thu nhỏ rồi xuất lại.")


def action_names(tracks: list[str]) -> list[str]:
    """Short names: "Armature|TRex_Run" and "Armature|TRex_Idle" become run and idle."""
    names = [slug(t.rsplit("|", 1)[-1]) for t in tracks]
    if len(names) > 1:
        shared = os.path.commonprefix([n + "_" for n in names])
        shared = shared[: shared.rfind("_") + 1]
        names = [n[len(shared) :] or n for n in names]
    done: list[str] = []
    for name in names:
        unique, k = name, 2
        while unique in done:
            unique, k = f"{name}_{k}", k + 1
        done.append(unique)
    return done


def inspect(data: bytes) -> dict:
    """Facts about a .glb read without Blender, or ModelError."""
    if len(data) > MAX_BYTES:
        raise ModelError(f"File lớn hơn {MAX_BYTES // 1024**2} MB.")
    doc, body = _chunks(data)
    try:
        if missing := set(doc.get("extensionsRequired", [])) - READABLE:
            raise ModelError(
                f"File nén theo kiểu Blender không đọc được ({', '.join(sorted(missing))}). "
                "Hãy xuất lại không nén."
            )
        for part in (*doc.get("buffers", []), *doc.get("images", [])):
            if not str(part.get("uri", "data:")).startswith("data:"):
                raise ModelError("File trỏ tới file khác ở bên ngoài. Hãy xuất lại thành một file .glb.")
        accessors = doc.get("accessors", [])
        triangles = 0
        for mesh in doc.get("meshes", []):
            for part in mesh["primitives"]:
                source = part.get("indices", part["attributes"]["POSITION"])
                count = accessors[source]["count"]
                mode = part.get("mode", 4)
                triangles += count // 3 if mode == 4 else max(0, count - 2) if mode in (5, 6) else 0
        if not triangles:
            raise ModelError("File không có hình khối nào để dựng.")
        if triangles > MAX_TRIANGLES:
            raise ModelError(
                f"Mẫu có {triangles:,} tam giác, tối đa {MAX_TRIANGLES:,}. Hãy giảm lưới "
                "(Decimate trong Blender) rồi xuất lại."
            )
        _pictures(doc, body)
        animations = doc.get("animations", [])
        tracks = [str(a.get("name") or f"action_{k + 1}") for k, a in enumerate(animations)]
        lengths = [
            max((float(accessors[s["input"]]["max"][0]) for s in a["samplers"]), default=0.0)
            for a in animations
        ]
        if not all(math.isfinite(x) and 0 <= x <= 3600 for x in lengths):
            raise ModelError("File .glb hỏng ở phần chuyển động.")
        return {
            "triangles": triangles,
            "skinned": bool(doc.get("skins")),
            "actions": [
                Action(name=n, track=t, seconds=round(s, 3))
                for n, t, s in zip(action_names(tracks), tracks, lengths)
            ],
        }
    except (KeyError, IndexError, TypeError, AttributeError, OverflowError):
        raise ModelError("File .glb hỏng hoặc không đúng chuẩn glTF.") from None


# ---------------------------------------------------------------- the library


def add(
    data: bytes, name: str, licence: Licence, *, id: str | None = None, author: str = "",
    source: str = "", height: float | None = None, turn: float | None = None,
) -> Entry:
    """Check a file and store it. The same id again replaces the older file."""
    facts = inspect(data)
    if licence == "CC-BY" and not author.strip():
        raise ModelError("Giấy phép CC-BY buộc phải ghi tên tác giả.")
    if source and not re.match(r"^https?://\S+$", source.strip()):
        raise ModelError("Nguồn phải là một đường dẫn http hoặc https.")
    entry = Entry(
        id=id or slug(name), name=name.strip(), sha256=hashlib.sha256(data).hexdigest(),
        bytes=len(data), licence=licence, author=author.strip(), source=source.strip(),
        added=date.today().isoformat(), height=height, turn=turn, **facts,
    )
    folder = entry.path.parent
    folder.mkdir(parents=True, exist_ok=True)
    with FileLock(str(LIBRARY / f"{entry.id}.lock")):
        partial = entry.path.with_suffix(".part")
        partial.write_bytes(data)
        partial.replace(entry.path)
        _save(entry)
        for old in folder.glob("*.glb"):
            if old != entry.path:
                old.unlink()
    return entry


def starter() -> list[Entry]:
    """Download the sample dinosaurs that are not in the library yet."""
    import urllib.request

    done, have = [], entries()
    for id, name, height, page, file, digest in STARTER:
        if id in have:
            continue
        request = urllib.request.Request(
            f"https://static.poly.pizza/{file}.glb", headers={"User-Agent": "MoneyPrinterTurbo"})
        with urllib.request.urlopen(request, timeout=60) as reply:
            data = reply.read(5 * 1024**2)
        if hashlib.sha256(data).hexdigest() != digest:
            raise ModelError(f"File {name} trên poly.pizza đã thay đổi, hãy tải và thêm bằng tay.")
        done.append(add(data, name, "CC0", id=id, author="Quaternius", height=height,
                        source=f"https://poly.pizza/m/{page}"))
    return done


def _save(entry: Entry):
    target = entry.path.with_name("model.json")
    partial = target.with_suffix(".part")
    partial.write_text(entry.model_dump_json(indent=1), "utf-8")
    partial.replace(target)


def get(id: str) -> Entry:
    try:
        entry = Entry.model_validate_json((LIBRARY / _known(id) / "model.json").read_text("utf-8"))
    except (OSError, ValueError):
        have = ", ".join(sorted(entries())) or "chưa có mẫu nào"
        free = id in {x[0] for x in STARTER}
        hint = " Mẫu này miễn phí, tải bằng lệnh: python -m app.creative.models starter" if free else ""
        raise ModelError(f"Thư viện không có mẫu 3D {id!r}. Đang có: {have}.{hint}") from None
    if not entry.path.is_file():
        raise ModelError(f"Mẫu 3D {id!r} bị mất file, hãy thêm lại.")
    return entry


def _known(id: str) -> str:
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,31}", id):
        raise ValueError("Invalid model id")
    return id


def entries() -> dict[str, Entry]:
    """Every usable model by id; damaged entries are skipped."""
    found = {}
    for path in sorted(LIBRARY.glob("*/model.json")):
        try:
            entry = Entry.model_validate_json(path.read_text("utf-8"))
        except (OSError, ValueError):
            continue
        if entry.path.is_file() and entry.id == path.parent.name:
            found[entry.id] = entry
    return found


def change(id: str, **fields) -> Entry:
    """Correct what the user told us, such as height or turn."""
    if extra := set(fields) - {"name", "licence", "author", "source", "height", "turn"}:
        raise ValueError(f"Cannot change {sorted(extra)}")
    entry = Entry.model_validate({**get(id).model_dump(), **fields})
    _save(entry)
    return entry


def remove(id: str):
    shutil.rmtree(get(id).path.parent)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m app.creative.models", description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    new = commands.add_parser("add", help="check a .glb and store it")
    new.add_argument("file", type=Path)
    new.add_argument("--id")
    new.add_argument("--name")
    new.add_argument("--licence", choices=Licence.__args__, default="unknown")
    new.add_argument("--author", default="")
    new.add_argument("--source", default="")
    new.add_argument("--height", type=float, help="real height in metres")
    new.add_argument("--turn", type=float, help="degrees, only if it faces the wrong way")
    commands.add_parser("list", help="show the library")
    commands.add_parser("starter", help="download four free dinosaurs (1.4 MB)")
    gone = commands.add_parser("remove", help="delete one model")
    gone.add_argument("id")
    test = commands.add_parser("trial", help="write a short storyboard that shows one model")
    test.add_argument("id")
    test.add_argument("--place", default="grassland")
    test.add_argument("--time", default="day")
    args = parser.parse_args(argv)
    try:
        if args.command == "add":
            if args.file.stat().st_size > MAX_BYTES:
                raise ModelError(f"File lớn hơn {MAX_BYTES // 1024**2} MB.")
            entry = add(args.file.read_bytes(), args.name or args.file.stem, args.licence, id=args.id,
                        author=args.author, source=args.source, height=args.height, turn=args.turn)
            print(entry.model_dump_json(indent=1))
        elif args.command == "remove":
            remove(args.id)
        elif args.command == "starter":
            print(", ".join(e.id for e in starter()) or "already in the library")
        elif args.command == "trial":
            from app.creative.director import trial

            print(trial.save(HOME / "videos", args.id, args.place, args.time))
        else:
            for entry in entries().values():
                moves = ", ".join(f"{a.name} {a.seconds:.1f}s" for a in entry.actions) or "no animation"
                print(f"{entry.id}  {entry.triangles} triangles  {entry.licence}  {moves}")
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    main()
