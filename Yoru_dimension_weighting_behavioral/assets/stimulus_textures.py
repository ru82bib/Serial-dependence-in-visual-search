"""Deterministic PNG geometry for ImageStim, without vector stroke joins."""
from pathlib import Path
import json
import math

import numpy as np
from PIL import Image, PngImagePlugin


# The straight bar texture is 128 x 1024; its opaque rectangle is 64 x 960.
BAR_VISIBLE_FRACTIONS = (0.5, 0.9375)  # Width, length.
CIRCLE_VISIBLE_DIAMETER_FRACTION = 0.9375
CIRCLE_TEXTURE_SIZE = 1024
POLYGON_TEXTURE_SIZE = 2048


def create_circle_texture(path, stroke_fraction):
    """Return a closed-ring PNG with a calibrated stroke/outer-diameter ratio.

    stroke_fraction is the desired radial stroke in screen pixels divided by
    the desired outer diameter in screen pixels, for example 8 / diameter_px.
    Display the square PNG at diameter_px / .9375 in both dimensions.

    The alpha annulus is computed from radial distance, with no path endpoint
    or polygon seam. RGB is white in transparent pixels too, to avoid dark
    fringes under interpolation; tint the image through ImageStim.color.
    """
    fraction = float(stroke_fraction)
    if not math.isfinite(fraction) or not 0 < fraction < 0.5:
        raise ValueError("Circle stroke fraction must be finite, positive, and less than 0.5.")
    destination = Path(path)
    if destination.exists():
        try:
            with Image.open(destination) as cached:
                if (cached.mode == "RGBA"
                        and cached.size == (CIRCLE_TEXTURE_SIZE, CIRCLE_TEXTURE_SIZE)
                        and cached.info.get("geometry") == "closed-analytic-annulus-v1"
                        and float(cached.info.get("stroke_fraction", "nan")) == fraction):
                    return str(destination)
        except (OSError, ValueError):
            pass
    destination.parent.mkdir(parents=True, exist_ok=True)
    size = CIRCLE_TEXTURE_SIZE
    outer = size * CIRCLE_VISIBLE_DIAMETER_FRACTION / 2
    inner = outer - fraction * (2 * outer)
    coordinates = np.arange(size, dtype=np.float64) + 0.5 - size / 2
    radius = np.hypot(coordinates[:, None], coordinates[None, :])
    coverage = np.clip(outer + 0.5 - radius, 0, 1) * np.clip(radius - inner + 0.5, 0, 1)
    rgba = np.full((size, size, 4), 255, dtype=np.uint8)
    rgba[:, :, 3] = np.rint(coverage * 255).astype(np.uint8)
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text("geometry", "closed-analytic-annulus-v1")
    metadata.add_text("stroke_fraction", repr(fraction))
    Image.fromarray(rgba, "RGBA").save(destination, pnginfo=metadata, optimize=True)
    return str(destination)


def create_polygon_texture(path, vertices_deg, stroke_deg, *, outer_height_deg):
    """Return a calibrated closed convex-polygon ring and its square size.

    Vertices define the outline CENTERLINE in visual degrees, relative to
    the item's own rotation origin (0, 0). This origin stays at the PNG center,
    even for an asymmetrically positioned triangle. Each edge is offset by
    +/- stroke_deg/2 along its unit normal, creating a uniform mitered stroke.
    Scale the centerline about the origin to give the upright shape the
    requested outer height, including the stroke at the tips.
    Set ImageStim(image=result['path'], size=result['size_deg'], units='deg').
    """
    stroke = float(stroke_deg)
    vertices = tuple(tuple(float(v) for v in point) for point in vertices_deg)
    if len(vertices) > 1 and vertices[0] == vertices[-1]:
        vertices = vertices[:-1]
    if (len(vertices) < 3 or any(len(point) != 2 for point in vertices)
            or not all(math.isfinite(v) for point in vertices for v in point)
            or not math.isfinite(stroke) or stroke <= 0):
        raise ValueError("A polygon needs finite 2D vertices and a positive finite stroke.")
    area2 = sum(x * vertices[(i + 1) % len(vertices)][1]
                - y * vertices[(i + 1) % len(vertices)][0]
                for i, (x, y) in enumerate(vertices))
    if abs(area2) < 1e-12:
        raise ValueError("Polygon area must be nonzero.")
    orientation = 1 if area2 > 0 else -1
    edges = []
    for i, (x, y) in enumerate(vertices):
        qx, qy = vertices[(i + 1) % len(vertices)]
        dx, dy = qx - x, qy - y
        length = math.hypot(dx, dy)
        if length <= 1e-12:
            raise ValueError("Polygon edges must have nonzero length.")
        nx, ny = orientation * -dy / length, orientation * dx / length
        if any(nx * (vx - x) + ny * (vy - y) < -1e-9 for vx, vy in vertices):
            raise ValueError("Only convex polygons are supported.")
        edges.append((nx, ny, nx * x + ny * y))

    def offset_vertices(shift):
        points = []
        for i, (nx, ny, constant) in enumerate(edges):
            px, py, previous_constant = edges[i - 1]
            determinant = px * ny - py * nx
            if abs(determinant) < 1e-12:
                raise ValueError("Consecutive polygon edges must not be collinear.")
            a, b = previous_constant + shift, constant + shift
            points.append(((a * ny - py * b) / determinant,
                           (px * b - a * nx) / determinant))
        return points

    half = stroke / 2
    height = float(outer_height_deg)
    # A vertex on the outer edge is scale * vertex plus a fixed miter offset.
    # These shapes have their top and bottom outer miters at their original
    # vertical extrema. Tied bottom vertices have the same miter offset.
    top = max(range(len(vertices)), key=lambda i: vertices[i][1])
    bottom = min(range(len(vertices)), key=lambda i: vertices[i][1])
    centerline_height = vertices[top][1] - vertices[bottom][1]
    reference_outer = offset_vertices(-half)
    joined_stroke_height = reference_outer[top][1] - reference_outer[bottom][1] - centerline_height
    if not math.isfinite(height) or height <= joined_stroke_height:
        raise ValueError("Polygon stroke must fit inside the requested outer height.")
    scale = (height - joined_stroke_height) / centerline_height
    vertices = tuple((scale * x, scale * y) for x, y in vertices)
    edges = [(nx, ny, scale * constant) for nx, ny, constant in edges]
    outer_vertices = offset_vertices(-half)
    inner_vertices = offset_vertices(half)
    if any(nx * x + ny * y < constant + half - 1e-9
           for x, y in inner_vertices for nx, ny, constant in edges):
        raise ValueError("Polygon stroke is too thick to preserve its interior hole.")
    # Symmetric extent preserves the item's origin rather than recentering
    # the polygon's bounding box. Padding retains antialiasing at miter tips.
    extent = max(abs(v) for point in outer_vertices for v in point)
    side = 2 * (extent + max(stroke, 0.05))
    result = {
        'path': str(Path(path)), 'size_deg': (side, side),
        'vertices_deg': vertices,
        'centerline_inradius_deg': min(-constant for _, _, constant in edges),
    }
    cache_geometry = json.dumps({
        'geometry': 'closed-convex-halfplane-ring-v1',
        'vertices_deg': vertices, 'stroke_deg': stroke,
        'canvas_side_deg': side, 'texture_size': POLYGON_TEXTURE_SIZE,
    }, sort_keys=True, separators=(',', ':'))
    destination = Path(path)
    if destination.exists():
        try:
            with Image.open(destination) as cached:
                if (cached.mode == 'RGBA'
                        and cached.size == (POLYGON_TEXTURE_SIZE, POLYGON_TEXTURE_SIZE)
                        and cached.info.get('polygon_geometry') == cache_geometry):
                    return result
        except OSError:
            pass
    destination.parent.mkdir(parents=True, exist_ok=True)
    size = POLYGON_TEXTURE_SIZE
    x = ((np.arange(size, dtype=np.float32) + 0.5) / size - 0.5) * side
    y = (0.5 - (np.arange(size, dtype=np.float32) + 0.5) / size) * side
    signed_distance = np.full((size, size), np.inf, dtype=np.float32)
    for nx, ny, constant in edges:
        np.minimum(signed_distance, nx * x[None, :] + ny * y[:, None] - constant,
                   out=signed_distance)
    texel_deg = side / size
    outside_coverage = np.clip((signed_distance + half) / texel_deg + 0.5, 0, 1)
    inside_coverage = np.clip((signed_distance - half) / texel_deg + 0.5, 0, 1)
    rgba = np.full((size, size, 4), 255, dtype=np.uint8)
    rgba[:, :, 3] = np.rint((outside_coverage - inside_coverage) * 255).astype(np.uint8)
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text('polygon_geometry', cache_geometry)
    Image.fromarray(rgba, 'RGBA').save(destination, pnginfo=metadata, optimize=True)
    return result
