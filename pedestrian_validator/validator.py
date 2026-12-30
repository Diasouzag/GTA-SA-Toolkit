"""Classify structural problems, warnings, sample differences and information."""

from dataclasses import dataclass
from collections import Counter
from math import isfinite

from dff_inspector import UnsupportedGeometryError, affine, frame_world_matrices, inspect_dff, multiply
from txd_inspector import UnsupportedTxdError, compare_dff_textures, inspect_txd


@dataclass(frozen=True)
class Finding:
    category: str
    code: str
    message: str


@dataclass(frozen=True)
class ValidationReport:
    findings: tuple[Finding, ...]
    metrics: dict
    complete: bool

    @property
    def structurally_valid(self):
        return not any(f.category == "structural_error" for f in self.findings)


@dataclass(frozen=True)
class Baseline:
    samples: tuple[dict, ...]


def topology(geometry):
    """Index-space topology; seams may appear as boundaries."""
    faces, edges = Counter(), Counter()
    degenerate = 0
    points = geometry.morph_targets[0].vertices if geometry.morph_targets else None
    for triangle in geometry.triangles:
        a, b, c = triangle.vertices
        faces[tuple(sorted((a, b, c)))] += 1
        if len({a, b, c}) < 3:
            degenerate += 1
        elif points:
            u = tuple(points[b][i] - points[a][i] for i in range(3))
            v = tuple(points[c][i] - points[a][i] for i in range(3))
            cross = (u[1]*v[2]-u[2]*v[1], u[2]*v[0]-u[0]*v[2], u[0]*v[1]-u[1]*v[0])
            degenerate += not any(cross)
        for x, y in ((a, b), (b, c), (c, a)):
            if x != y:
                edges[tuple(sorted((x, y)))] += 1
    return {"degenerate_faces": degenerate, "duplicate_faces": sum(n - 1 for n in faces.values()),
            "boundary_edges": sum(n == 1 for n in edges.values()),
            "nonmanifold_edges": sum(n > 2 for n in edges.values())}


def snapshot(report, txd=None):
    parents = []
    for listing in report.frame_lists:
        frames = listing.frames
        for f in frames:
            if f.hanim:
                parent = frames[f.parent] if 0 <= f.parent < len(frames) else None
                parents.append((f.hanim.bone_id, parent.hanim.bone_id if parent and parent.hanim else None))
    skins = [r.skin for r in report.geometry_rigs if r.skin]
    result = {
        "vertices": sum(g.vertex_count for g in report.geometries),
        "triangles": sum(g.triangle_count for g in report.geometries),
        "materials": sum(len(g.materials) for g in report.geometries),
        "frames": sum(len(f.frames) for f in report.frame_lists),
        "bone_counts": tuple(s.bone_count for s in skins),
        "bone_parents": tuple(sorted(parents, key=lambda p: p[0])),
        "uv_sets": tuple(len(g.uv_layers) for g in report.geometries),
        "max_influences": max((sum(w != 0 for w in ws) for s in skins for ws in s.weights), default=0),
    }
    if txd is not None:
        result.update(textures=len(txd.textures),
                      texture_formats=tuple(sorted({t.d3d_format for t in txd.textures})),
                      texture_dimensions=tuple(sorted((t.width, t.height) for t in txd.textures)))
    return result


def make_baseline(reports, texture_reports=None):
    """Build an observational baseline from already inspected DFF reports."""
    reports = tuple(reports)
    textures = tuple(texture_reports) if texture_reports is not None else (None,) * len(reports)
    if len(textures) != len(reports):
        raise ValueError("baseline DFF and TXD counts differ")
    samples = tuple(snapshot(r, t) for r, t in zip(reports, textures))
    if not samples:
        raise ValueError("baseline requires at least one sample")
    return Baseline(samples)


def validate_reports(dff, txd=None, baseline=None, *, matrix_tolerance=1e-4):
    if matrix_tolerance <= 0:
        raise ValueError("matrix_tolerance must be positive")
    findings = []

    def add(category, code, message):
        findings.append(Finding(category, code, message))

    metrics = snapshot(dff, txd)
    complete = txd is not None
    if not dff.frame_lists:
        add("warning", "frames_missing", "Frame List ausente; hierarquia não avaliada.")
        complete = False
    for listing in dff.frame_lists:
        for warning in listing.warnings:
            add("structural_error", "frame_hierarchy", warning)
            complete = False
        for f in listing.frames:
            if not all(isfinite(v) for row in f.rotation for v in row) or not all(map(isfinite, f.position)):
                add("structural_error", "frame_matrix", f"Frame {f.index}: transformação não finita.")
    world = ()
    if len(dff.frame_lists) == 1 and not dff.frame_lists[0].warnings:
        try:
            world = frame_world_matrices(dff.frame_lists[0])
        except ValueError:
            complete = False
    elif dff.frame_lists:
        add("warning", "frame_scope", "Múltiplas listas ou hierarquia inválida; matrizes acumuladas indisponíveis.")
        complete = False
    metrics["topology"] = []
    for index, (g, rig) in enumerate(zip(dff.geometries, dff.geometry_rigs)):
        prefix = f"Geometria {index}"
        add("info", "geometry", f"{prefix}: {g.vertex_count} vértices, {g.triangle_count} triângulos.")
        if not g.vertex_count or not g.triangle_count:
            add("warning", "empty_geometry", f"{prefix}: malha sem vértices ou faces convencionais.")
        topo = topology(g)
        metrics["topology"].append(topo)
        if topo["degenerate_faces"] or topo["duplicate_faces"] or topo["nonmanifold_edges"]:
            add("warning", "topology", f"{prefix}: verificar topologia por índices {topo}.")
        if any(not isfinite(v) for layer in g.uv_layers for uv in layer for v in uv):
            add("structural_error", "uv_nonfinite", f"{prefix}: UV não finita.")
        if any(not isfinite(v) for target in g.morph_targets if target.normals
               for normal in target.normals for v in normal):
            add("structural_error", "normal_nonfinite", f"{prefix}: normal não finita.")
        usage = rig.vertex_usage
        add("info", "vertex_usage", f"{prefix}: {usage.reused_vertices} índices reutilizados; "
            f"{usage.repeated_positions} posições repetidas exatamente.")
        for warning in rig.warnings:
            add("warning", "rig", f"{prefix}: {warning}")
        if rig.bin_mesh:
            for warning in rig.bin_mesh.warnings:
                add("warning", "bin_mesh", f"{prefix}: {warning}")
        else:
            add("info", "bin_mesh_absent", f"{prefix}: Bin Mesh ausente.")
        skin = rig.skin
        if not skin:
            add("warning", "skin_missing", f"{prefix}: Skin ausente.")
            complete = False
            continue
        for warning in skin.warnings:
            category = "structural_error" if ("out of range" in warning or "non-finite" in warning) else "warning"
            add(category, "skin", f"{prefix}: {warning}")
        if any(not isfinite(v) for matrix in skin.inverse_matrices for row in matrix for v in row):
            add("structural_error", "skin_matrix", f"{prefix}: matriz Skin não finita.")
        if len(rig.bone_bindings) != skin.bone_count or any(b.frame_index is None for b in rig.bone_bindings):
            add("warning", "bone_mapping", f"{prefix}: associação HAnim/Skin incompleta.")
            complete = False
        products = []
        if world:
            for b in rig.bone_bindings:
                if b.frame_index is not None and 0 <= b.skin_index < len(skin.inverse_matrices):
                    products.append(multiply(affine(skin.inverse_matrices[b.skin_index]), world[b.frame_index]))
        if products and all(isfinite(v) for p in products for row in p for v in row):
            def spread(matrices):
                return max((abs(m[i][j] - matrices[0][i][j]) for m in matrices
                            for i in range(4) for j in range(4)), default=0)
            full = spread(products)
            rest = spread(products[1:]) if len(products) > 1 else 0
            add("info", "binding_spread", f"{prefix}: dispersão do produto de vinculação {full:.6g}.")
            if full > matrix_tolerance:
                detail = "primeira associação discrepante" if rest <= matrix_tolerance else "produtos divergentes"
                add("warning", "binding_consistency", f"{prefix}: {detail}; verificar espaços de coordenadas.")
    if txd is None:
        add("warning", "txd_missing", "TXD não fornecido; correspondência não avaliada.")
    else:
        for warning in txd.warnings:
            add("warning", "dictionary", warning)
        for texture in txd.textures:
            for warning in texture.warnings:
                add("warning", "texture", f"{texture.name}: {warning}")
        for match in compare_dff_textures(dff, txd):
            if match.status != "matched":
                add("warning", "texture_match", f"{match.reference}: {match.status}.")
            if match.mask and len(match.mask_indices) != 1:
                add("warning", "mask_match", f"Máscara {match.mask}: correspondência ausente ou ambígua.")
    if baseline:
        for key in ("vertices", "triangles", "materials", "frames", "max_influences"):
            values = [s[key] for s in baseline.samples]
            if not min(values) <= metrics[key] <= max(values):
                add("sample_difference", key, f"{key}: {metrics[key]} fora da faixa observada "
                    f"{min(values)}–{max(values)}; sem limite obrigatório inferido.")
        for key in ("bone_counts", "bone_parents", "uv_sets"):
            if all(metrics[key] != s[key] for s in baseline.samples):
                add("sample_difference", key, f"{key} difere dos padrões observados na amostra.")
        for key in ("textures", "texture_formats", "texture_dimensions"):
            if key in metrics and all(key in s for s in baseline.samples):
                values = [s[key] for s in baseline.samples]
                if key == "textures":
                    different = not min(values) <= metrics[key] <= max(values)
                else:
                    different = metrics[key] not in values
                if different:
                    add("sample_difference", key, f"{key} difere dos padrões observados na amostra.")
    return ValidationReport(tuple(findings), metrics, complete)


def validate_paths(dff_path, txd_path=None, baseline=None):
    """Inspect local files read-only and classify parser failures."""
    try:
        dff = inspect_dff(dff_path)
    except (OSError, UnsupportedGeometryError) as exc:
        return ValidationReport((Finding("warning", "dff_unavailable", str(exc)),), {}, False)
    except ValueError as exc:
        return ValidationReport((Finding("structural_error", "dff_read", str(exc)),), {}, False)
    txd = None
    if txd_path is not None:
        try:
            txd = inspect_txd(txd_path)
        except (OSError, UnsupportedTxdError) as exc:
            partial = validate_reports(dff, None, baseline)
            return ValidationReport(partial.findings + (Finding("warning", "txd_unavailable", str(exc)),),
                                    partial.metrics, False)
        except ValueError as exc:
            partial = validate_reports(dff, None, baseline)
            return ValidationReport(partial.findings + (Finding("structural_error", "txd_read", str(exc)),),
                                    partial.metrics, False)
    return validate_reports(dff, txd, baseline)
