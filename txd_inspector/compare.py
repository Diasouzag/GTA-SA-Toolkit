"""Match DFF material texture references to TXD names without reading pixels."""

from dataclasses import dataclass


@dataclass(frozen=True)
class TextureMatch:
    geometry_index: int
    material_index: int
    reference: str
    mask: str
    texture_indices: tuple[int, ...]
    mask_indices: tuple[int, ...]

    @property
    def status(self):
        if not self.texture_indices:
            return "missing"
        return "ambiguous" if len(self.texture_indices) > 1 else "matched"


def compare_dff_textures(dff_report, dictionary):
    """Match names case-insensitively, preserving duplicate candidates."""
    lookup = {}
    for i, texture in enumerate(dictionary.textures):
        lookup.setdefault(texture.name.casefold(), []).append(i)
    matches = []
    for gi, geometry in enumerate(dff_report.geometries):
        for mi, material in enumerate(geometry.materials):
            if material.texture is None:
                continue
            ref = material.texture
            matches.append(TextureMatch(gi, mi, ref.name, ref.mask,
                                        tuple(lookup.get(ref.name.casefold(), ())),
                                        tuple(lookup.get(ref.mask.casefold(), ())) if ref.mask else ()))
    return tuple(matches)
