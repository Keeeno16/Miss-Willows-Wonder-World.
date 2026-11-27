"""Willow GLB palette export: authored hexadecimal colors are sRGB, glTF factors are linear.
No external packages are required. All non-JSON chunks are preserved byte-for-byte.
Run with one or more .glb paths; applying the conversion twice is safe.
"""
from __future__ import annotations
import json
import re
import struct
from pathlib import Path

GARDEN_PALETTE = {
    "8AB387": "699B58",  # main grass
    "E5CEA7": "D2BA91",  # warm sand path
    "C2B496": "AA946F",  # path edging
    "A47650": "8C5E3C",  # wood / tree trunks
    "659967": "3B7747", "77A273": "508C50",
    "90B68A": "689E58", "A8BD83": "89AF65",
    "7EA57B": "5D894C", "739B73": "527F46", "729C70": "4F813F",
    "557C58": "39633C", "67906A": "4C7F49", "65916A": "3B7949",
    "FFF3DD": "F2E3C9",  # warm cottage trim, not brilliant white
    "F0D8AE": "E7C89A", "AA7065": "A85D4C",
    "D5C8DD": "BAA6C6", "668D87": "3E7870",
    "547F82": "3C6875", "698E87": "417B6E", "658E91": "48818A",
    "496F63": "315F50", "E7D5B2": "CEB488",
    "CFBE9B": "BAA27C", "BC9078": "A57259", "D9CCAD": "C7AF87",
    "B5C1A1": "779467", "76BFC0": "408F9D", "CDC7AC": "B4AD91",
    "F2DC90": "E9BA50", "E9B5A6": "DA8191", "B8A1C8": "9672B6",
    "DCAB87": "DF8D69", "C6B0CA": "AC7CB6", "E9D287": "EBC65A",
    "D8AC54": "DDA64B", "EAD8B0": "E1C79D",
}

def srgb_to_linear(value: float) -> float:
    if not 0.0 <= value <= 1.0:
        raise ValueError("sRGB channel outside [0, 1]")
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4

def unpack_glb(data: bytes):
    if len(data) < 20:
        raise ValueError("Truncated GLB")
    magic, version, total = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF" or version != 2 or total != len(data):
        raise ValueError("Invalid GLB 2.0 header")
    chunks = []
    offset = 12
    while offset < total:
        size, kind = struct.unpack_from("<II", data, offset)
        offset += 8
        if size % 4 or offset + size > total:
            raise ValueError("Invalid GLB chunk")
        chunks.append((kind, data[offset:offset + size]))
        offset += size
    if not chunks or chunks[0][0] != 0x4E4F534A:
        raise ValueError("GLB must start with JSON")
    return json.loads(chunks[0][1].decode("utf-8")), chunks[1:]

def recolor_glb(data: bytes, garden: bool = False) -> bytes:
    document, remaining = unpack_glb(data)
    for material in document.get("materials", []):
        name = material.get("name", "")
        if re.fullmatch(r"mat_[0-9A-Fa-f]{6}", name) is None:
            raise ValueError("Unexpected authored material name: " + name)
        color = name[4:].upper()
        if garden:
            color = GARDEN_PALETTE.get(color, color)
        rgb = [int(color[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
        pbr = material.setdefault("pbrMetallicRoughness", {})
        alpha = pbr.get("baseColorFactor", [1, 1, 1, 1])[3]
        pbr["baseColorFactor"] = [srgb_to_linear(v) for v in rgb] + [alpha]
        pbr["metallicFactor"] = 0.0
        pbr["roughnessFactor"] = 0.92 if garden else 0.86
        material["name"] = "mat_" + color
        material.setdefault("extras", {}).update({
            "willow_srgb_hex": color,
            "willow_factor_encoding": "linear",
            "willow_palette_version": "0.4.1",
        })
    document.setdefault("asset", {}).setdefault("extras", {})["willow_palette_version"] = "0.4.1"
    payload = json.dumps(document, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    payload += b" " * ((-len(payload)) % 4)
    chunks = [(0x4E4F534A, payload)] + remaining
    body = b"".join(struct.pack("<II", len(chunk), kind) + chunk for kind, chunk in chunks)
    return struct.pack("<4sII", b"glTF", 2, len(body) + 12) + body

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path)
    args = parser.parse_args()
    for path in args.files:
        if path.suffix.lower() != ".glb":
            parser.error("Only .glb files are supported")
        path.write_bytes(recolor_glb(path.read_bytes(), garden=path.stem == "storybook_garden"))
        print("Color pipeline updated:", path.name)
