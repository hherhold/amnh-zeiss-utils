'''
meshtools.py

Shared mesh helpers for segment-to-ply.py and decimate-ply.py: quadric
decimation, surface normals, and writing a PLY safely. Not a program itself.

Decimation uses the 'fast-simplification' package (pip install
fast-simplification), a wrapper of Sven Forstmann's Fast Quadric Mesh
Simplification (https://github.com/sp4cerat/Fast-Quadric-Mesh-Simplification).

By Hollister Herhold, AMNH, 2026.
Claude Opus 5.5 used for initial authoring.
'''

import os
import sys

import numpy as np
from vtkmodules.util.numpy_support import numpy_to_vtk, vtk_to_numpy
from vtkmodules.vtkCommonCore import vtkPoints
from vtkmodules.vtkCommonDataModel import vtkCellArray, vtkPolyData
from vtkmodules.vtkFiltersCore import vtkPolyDataNormals, vtkTriangleFilter
from vtkmodules.vtkIOPLY import vtkPLYWriter

# Memory fast quadric decimation needs, per input triangle, on top of the
# mesh it starts from. Measured at about 340-360 bytes on two test meshes
# (2M and 15M triangles); rounded up for headroom.
DECIMATION_BYTES_PER_TRIANGLE = 400


class MeshError(Exception):
    """A problem reported to the user without a traceback."""


def physical_memory():
    """Total RAM in bytes, or None if it can't be found."""
    try:
        return os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES')
    except (ValueError, OSError, AttributeError):
        return None


def check_decimation_memory(n_triangles, skip=False):
    """Raise MeshError if decimating n_triangles would need more than about
    85% of this machine's RAM (it would swap for hours, or be killed)."""
    need = n_triangles * DECIMATION_BYTES_PER_TRIANGLE
    total = physical_memory()
    if skip or total is None or need < 0.85 * total:
        return need
    raise MeshError(
        f"decimating {n_triangles:,} triangles needs roughly "
        f"{need / 2**30:.0f} GB of memory, and this machine has "
        f"{total / 2**30:.0f} GB. Make a smaller mesh first (e.g. "
        f"segment-to-ply.py --downsample 2), or use --skip-memory-check to "
        f"try anyway.")


def polydata_to_arrays(polydata):
    """(points float64 (n, 3), triangles int32 (m, 3)) from triangle-only
    polydata."""
    polys = polydata.GetPolys()
    n = polys.GetNumberOfCells()
    if (polydata.GetNumberOfStrips() or
            polys.GetNumberOfConnectivityIds() != 3 * n):
        tri = vtkTriangleFilter()
        tri.SetInputData(polydata)
        tri.Update()
        polydata = tri.GetOutput()
        polys = polydata.GetPolys()
    points = vtk_to_numpy(polydata.GetPoints().GetData()).astype(np.float64)
    if len(points) >= 2**31:
        raise MeshError("the mesh has too many vertices to decimate "
                        "(2^31 or more).")
    triangles = vtk_to_numpy(polys.GetConnectivityArray()).astype(
        np.int32).reshape(-1, 3)
    return points, triangles


def arrays_to_polydata(points, triangles):
    """Triangle polydata from (n, 3) points and (m, 3) vertex indices."""
    pts = vtkPoints()
    pts.SetData(numpy_to_vtk(np.ascontiguousarray(points, dtype=np.float32),
                             deep=True))
    cells = vtkCellArray()
    tris = np.ascontiguousarray(triangles, dtype=np.int64)
    offsets = np.arange(0, 3 * len(tris) + 1, 3, dtype=np.int64)
    cells.SetData(numpy_to_vtk(offsets, deep=True),
                  numpy_to_vtk(tris.ravel(), deep=True))
    polydata = vtkPolyData()
    polydata.SetPoints(pts)
    polydata.SetPolys(cells)
    return polydata


def decimate(polydata, reduction=None, target_triangles=None,
             skip_memory_check=False, aggressiveness=7.0):
    """Fast quadric decimation. Give `reduction` (fraction of triangles to
    remove, e.g. 0.9 keeps 10%) or `target_triangles`. Returns new
    polydata (no normals); `polydata` itself may be emptied to save
    memory."""
    try:
        import fast_simplification
    except ImportError:
        raise MeshError("decimation needs the fast-simplification package "
                        "('pip install fast-simplification').")
    n = polydata.GetNumberOfPolys()
    check_decimation_memory(n, skip_memory_check)
    points, triangles = polydata_to_arrays(polydata)
    polydata.Initialize()     # free VTK's copy before decimating
    if target_triangles is not None:
        if target_triangles >= n:
            return arrays_to_polydata(points, triangles)
        kwargs = {'target_count': int(target_triangles)}
    else:
        kwargs = {'target_reduction': float(reduction)}
    points, triangles = fast_simplification.simplify(
        points, triangles, agg=aggressiveness, **kwargs)
    points, triangles = remove_collapsed_triangles(points, triangles)
    return arrays_to_polydata(points, triangles)


def remove_collapsed_triangles(points, triangles):
    """Fast quadric decimation now and then folds a patch flat into two
    copies of one triangle, which leaves non-manifold edges. Drop every
    triangle that appears more than once (in any vertex order) and any
    degenerate ones, then any vertices no longer used. On the meshes tested
    this left a closed, manifold surface."""
    ordered = np.sort(triangles, axis=1)
    _, inverse, counts = np.unique(ordered, axis=0, return_inverse=True,
                                   return_counts=True)
    keep = (counts[inverse.ravel()] == 1)
    keep &= (ordered[:, 0] != ordered[:, 1]) & (ordered[:, 1] != ordered[:, 2])
    if keep.all():
        return points, triangles
    triangles = triangles[keep]
    used = np.unique(triangles)
    remap = np.full(len(points), -1, dtype=np.int64)
    remap[used] = np.arange(len(used))
    return points[used], remap[triangles]


def compute_normals(polydata):
    """Point normals as Slicer computes them for segment surfaces."""
    normals = vtkPolyDataNormals()
    normals.SetInputData(polydata)
    normals.ConsistencyOn()
    normals.SplittingOff()
    normals.Update()
    result = normals.GetOutput()
    normals.SetInputData(None)
    return result


def write_ply(polydata, path, comments=(), binary=True):
    """Write `polydata` (triangulated) to `path` via a temporary file, so
    `path` only ever holds a complete model. Returns what was written."""
    polys = polydata.GetPolys()
    if (polydata.GetNumberOfStrips() == 0 and polydata.GetNumberOfLines() == 0
            and polys.GetNumberOfConnectivityIds()
            == 3 * polys.GetNumberOfCells()):
        triangles = polydata    # already triangles: skip the copy
    else:
        triangle_filter = vtkTriangleFilter()
        triangle_filter.SetInputData(polydata)
        triangle_filter.Update()
        triangles = triangle_filter.GetOutput()
    writer = vtkPLYWriter()
    writer.SetInputData(triangles)
    if binary:
        writer.SetFileTypeToBinary()
    else:
        writer.SetFileTypeToASCII()
    for comment in comments:
        writer.AddComment(comment)
    directory, name = os.path.split(os.path.abspath(path))
    # Ends in .ply: VTK's PLY writer appends .ply to any other name.
    temp = os.path.join(directory, f'.{name}.tmp-{os.getpid()}.ply')
    writer.SetFileName(temp)
    try:
        ok = writer.Write()
        if ok != 1 or writer.GetErrorCode() != 0:
            raise MeshError(f"VTK couldn't write '{path}' (is the directory "
                            f"writable and is there space?).")
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.remove(temp)
    return triangles


def peak_memory_mb():
    import resource
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # Bytes on macOS, kilobytes on Linux.
    return peak / 2**20 if sys.platform == 'darwin' else peak / 2**10
