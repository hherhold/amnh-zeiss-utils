#!/bin/env python

'''
segment-to-ply.py

Make a PLY surface model of one segment of a 3D Slicer segmentation
(.seg.nrrd), from the command line, without Slicer.

This does what "Show 3D" followed by "Export to model" and saving the model
as a .ply does in Slicer, using the same VTK filters with the same settings
(see vtkBinaryLabelmapToClosedSurfaceConversionRule.cxx in Slicer), so the
mesh comes out the same and in the same place. The difference is memory and
time: Slicer loads every segment, usually the source volume too, and builds a
surface for every segment when you press "Show 3D". This tool streams through
the .seg.nrrd once, keeps only the one segment's bounding box (as a 1 byte
per voxel mask), and builds only that surface.

  - Segments are picked by name (or by segment ID). Segments that share a
    labelmap layer are handled: the layer and label value come from the
    file's Segment<N>_Layer and Segment<N>_LabelValue header fields.
  - Surface: vtkDiscreteFlyingEdges3D on the segment's voxels (Slicer's
    default), or vtkSurfaceNets3D with --method surface-nets (Slicer's other
    option; faster, and gives a different mesh).
  - Smoothing is off by default. --smoothing takes Slicer's 0-1 smoothing
    factor (Slicer's own default is 0.5) and maps it to the same windowed
    sinc filter settings Slicer uses.
  - Surface normals are computed as Slicer does (flying edges only), unless
    --no-normals is given.
  - For very large segments: --downsample N builds the model from the
    segment at 1/N resolution (N x N x N blocks, majority vote), which cuts
    triangles and memory sharply but can close up structures thinner than
    about N voxels; --decimate / --target-triangles decimate the finished
    mesh (fast quadric, same as decimate-ply.py, which needs 'pip install
    fast-simplification'). Neither is something Slicer's export does.
  - The model is written in LPS coordinates with a "SPACE=LPS" comment in the
    PLY header, which is what current Slicer versions write by default, so it
    lines up with models saved from Slicer and loads in the right place in
    Slicer. --ras writes RAS (with "SPACE=RAS") instead.
  - The reference volume (-r) isn't needed to build the model: the
    segmentation file carries its own geometry. If you give it, only its
    header is read, to check the segment lies inside it (a warning if not,
    which usually means the wrong pair of files).

Meant to work as a Makefile recipe: no GUI, exit status 0 on success and
non-zero on any failure (including an empty or missing segment), and the
output is written to a temporary file and renamed into place at the end, so
a failed or interrupted run never leaves a partial .ply that looks newer
than its segmentation.

Input .seg.nrrd files can be raw, gzip or bzip2 encoded, with an attached or
a detached (.nhdr) header.

By Hollister Herhold, AMNH, 2026.
Claude Opus 5.5 used for initial authoring.

'''

import argparse
import bz2
import math
import os
import re
import sys
import time
import zlib

import numpy as np
import nrrd
from tqdm import tqdm

try:
    from vtkmodules.util.numpy_support import numpy_to_vtk, vtk_to_numpy
    from vtkmodules.vtkCommonDataModel import vtkImageData
    from vtkmodules.vtkFiltersCore import vtkWindowedSincPolyDataFilter
    from vtkmodules.vtkFiltersGeneral import vtkDiscreteFlyingEdges3D
except ImportError as e:
    sys.exit(f"Error: VTK is needed ('pip install vtk'): {e}")

# Shared with decimate-ply.py; lives next to this script.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from meshtools import (MeshError, compute_normals, decimate,  # noqa: E402
                       peak_memory_mb, write_ply)

# NRRD type names (including the spec's aliases) to numpy dtypes.
_NRRD_TO_NUMPY = {}
for _names, _dtype in (
        (('signed char', 'int8', 'int8_t'), 'i1'),
        (('uchar', 'unsigned char', 'uint8', 'uint8_t'), 'u1'),
        (('short', 'short int', 'signed short', 'signed short int', 'int16',
          'int16_t'), 'i2'),
        (('ushort', 'unsigned short', 'unsigned short int', 'uint16',
          'uint16_t'), 'u2'),
        (('int', 'signed int', 'int32', 'int32_t'), 'i4'),
        (('uint', 'unsigned int', 'uint32', 'uint32_t'), 'u4'),
        (('longlong', 'long long', 'long long int', 'signed long long',
          'signed long long int', 'int64', 'int64_t'), 'i8'),
        (('ulonglong', 'unsigned long long', 'unsigned long long int',
          'uint64', 'uint64_t'), 'u8')):
    for _name in _names:
        _NRRD_TO_NUMPY[_name] = _dtype

_LPS_NAMES = ('left-posterior-superior', 'lps')
_RAS_NAMES = ('right-anterior-superior', 'ras')

# Read and decompress in chunks of this size.
_CHUNK = 4 << 20


class SegError(Exception):
    """A problem with the inputs, reported to the user without a traceback."""


# ---------------------------------------------------------------------------
# Reading the segmentation
# ---------------------------------------------------------------------------

def read_header(path):
    """Return (header, offset of the data in the file)."""
    try:
        with open(path, 'rb') as fh:
            header = nrrd.read_header(fh)
            return header, fh.tell()
    except OSError as e:
        raise SegError(f"can't open '{path}': {e.strerror}")
    except Exception as e:
        raise SegError(f"can't read NRRD header of '{path}': {e}")


def space_to_lps(header, path):
    """The 3x3 IJK-to-physical directions (as columns) and origin of a NRRD,
    converted to LPS. Leading non-spatial axes (the layer axis of a
    .seg.nrrd) are skipped."""
    space = str(header.get('space', 'left-posterior-superior')).lower()
    if space in _LPS_NAMES:
        flip = np.array([1.0, 1.0, 1.0])
    elif space in _RAS_NAMES:
        flip = np.array([-1.0, -1.0, 1.0])
    else:
        raise SegError(f"'{path}': unsupported NRRD space '{space}' (LPS or "
                       f"RAS only).")
    if 'space directions' in header:
        rows = [r for r in np.array(header['space directions'], dtype=float)
                if np.all(np.isfinite(r))]
        directions = np.array(rows, dtype=float).T
    else:
        spacings = [float(s) for s in header.get('spacings', [1, 1, 1])
                    if np.isfinite(float(s))]
        directions = np.diag(spacings)
    if directions.shape != (3, 3) or abs(np.linalg.det(directions)) < 1e-12:
        raise SegError(f"'{path}' doesn't have three spatial axes with valid "
                       f"space directions.")
    origin = np.array(header.get('space origin', [0.0, 0.0, 0.0]), dtype=float)
    return flip[:, None] * directions, flip * origin


class Segmentation:
    """A .seg.nrrd's segments, geometry and data layout, from its header."""

    def __init__(self, path):
        self.path = path
        header, header_end = read_header(path)
        self.header = header

        dimension = int(header['dimension'])
        sizes = [int(n) for n in header['sizes']]
        if dimension == 3:
            self.layers = 1
            self.sizes = sizes                      # x, y, z
        elif dimension == 4:
            # Slicer writes several layers as "sizes: L X Y Z", kinds
            # "list domain domain domain": the layer is the fastest axis.
            kinds = [str(k).lower() for k in header.get('kinds', [])]
            if kinds and kinds[0] in ('domain', 'space'):
                raise SegError(f"'{path}' is 4D but its first axis isn't a "
                               f"layer axis (kinds: {' '.join(kinds)}).")
            self.layers = sizes[0]
            self.sizes = sizes[1:]
        else:
            raise SegError(f"'{path}' has {dimension} dimensions; a "
                           f".seg.nrrd should have 3 or 4.")

        try:
            dtype = np.dtype(_NRRD_TO_NUMPY[header['type']])
        except KeyError:
            raise SegError(f"unsupported segmentation voxel type "
                           f"'{header['type']}' (integer types only).")
        endian = header.get('endian', 'little')
        self.dtype = dtype.newbyteorder('<' if endian == 'little' else '>')

        encoding = header['encoding'].lower()
        self.encoding = {'gz': 'gzip', 'bz2': 'bzip2'}.get(encoding, encoding)
        if self.encoding not in ('raw', 'gzip', 'bzip2'):
            raise SegError(f"unsupported NRRD encoding '{encoding}' (raw, "
                           f"gzip and bzip2 are supported).")

        self.directions, self.origin = space_to_lps(header, path)
        self._locate_data(header, header_end)
        self.segments = self._read_segments(header)

    def _locate_data(self, header, header_end):
        if int(header.get('line skip', 0)) != 0:
            raise SegError("NRRDs using 'line skip' aren't supported.")
        byte_skip = int(header.get('byte skip', 0))
        data_file = header.get('data file') or header.get('datafile')
        if data_file:
            if (not isinstance(data_file, str) or data_file.startswith('LIST')
                    or ' ' in data_file.strip()):
                raise SegError("NRRDs split across several data files "
                               "aren't supported.")
            self.data_path = os.path.join(os.path.dirname(self.path),
                                          data_file)
            offset = 0
        else:
            self.data_path = self.path
            offset = header_end
        total = math.prod(self.sizes) * self.layers * self.dtype.itemsize
        if byte_skip == -1:
            if self.encoding != 'raw':
                raise SegError("'byte skip: -1' only works with raw data.")
            offset = os.path.getsize(self.data_path) - total
        elif byte_skip:
            if self.encoding != 'raw':
                raise SegError("'byte skip' with compressed data isn't "
                               "supported.")
            offset += byte_skip
        self.data_offset = offset

    def _read_segments(self, header):
        pattern = re.compile(r'^Segment(\d+)_(.+)$')
        found = {}
        for key, value in header.items():
            m = pattern.match(key)
            if m:
                found.setdefault(int(m.group(1)), {})[m.group(2)] = value
        segments = []
        for index in sorted(found):
            fields = found[index]
            try:
                layer = int(fields.get('Layer', 0))
                label = int(fields.get('LabelValue', 1))
            except ValueError:
                raise SegError(f"segment {index} has an invalid Layer or "
                               f"LabelValue.")
            extent = None
            if 'Extent' in fields:
                try:
                    extent = [int(v) for v in fields['Extent'].split()]
                except ValueError:
                    extent = None
                if extent is not None and len(extent) != 6:
                    extent = None
            segments.append({
                'index': index,
                'id': fields.get('ID', f'Segment_{index}'),
                'name': fields.get('Name', fields.get('ID', f'Segment_{index}')),
                'layer': layer,
                'label': label,
                'extent': extent,   # i0 i1 j0 j1 k0 k1 in file indices
            })
        if not segments:
            raise SegError(f"'{self.path}' has no Segment<N>_ fields in its "
                           f"header; is it a Slicer .seg.nrrd?")
        return segments

    def find(self, name):
        """The segment called `name`, or with ID `name`."""
        by_name = [s for s in self.segments if s['name'] == name]
        if len(by_name) > 1:
            ids = ', '.join(s['id'] for s in by_name)
            raise SegError(f"{len(by_name)} segments are named '{name}' "
                           f"(IDs {ids}); pick one by its ID instead.")
        if by_name:
            return by_name[0]
        by_id = [s for s in self.segments if s['id'] == name]
        if by_id:
            return by_id[0]
        names = ', '.join(f"'{s['name']}'" for s in self.segments)
        raise SegError(f"no segment named '{name}'. Segments in this file: "
                       f"{names}")

    def check_segment(self, seg):
        if not 0 <= seg['layer'] < self.layers:
            raise SegError(f"segment '{seg['name']}' is on layer "
                           f"{seg['layer']}, but the file has {self.layers}.")


class SliceReader:
    """Reads whole z slices (all layers) of a segmentation in increasing
    order. Raw data is read by seeking; compressed data is decompressed from
    the start, throwing away slices before the ones asked for."""

    def __init__(self, seg, progress=None):
        self.seg = seg
        nx, ny, _ = seg.sizes
        self.slice_bytes = nx * ny * seg.layers * seg.dtype.itemsize
        self.progress = progress
        self.next_slice = 0
        self.file = open(seg.data_path, 'rb')
        self.file.seek(seg.data_offset)
        if seg.encoding != 'raw':
            self.buffer = bytearray()
            self.decompressor = self._new_decompressor()

    def close(self):
        self.file.close()

    def _new_decompressor(self):
        if self.seg.encoding == 'gzip':
            return zlib.decompressobj(47)   # gzip or zlib header
        return bz2.BZ2Decompressor()

    def _fill(self, n):
        truncated = SegError("the segmentation's data ends early -- is the "
                             "file truncated?")
        while len(self.buffer) < n:
            d = self.decompressor
            if d.eof:
                # Concatenated compressed streams (e.g. from pigz) are valid.
                leftover = d.unused_data
                self.decompressor = d = self._new_decompressor()
                if leftover:
                    self.buffer += d.decompress(leftover, _CHUNK)
                    continue
            if isinstance(d, bz2.BZ2Decompressor):
                data = self.file.read(_CHUNK) if d.needs_input else b''
                if d.needs_input and not data:
                    raise truncated
            else:
                data = d.unconsumed_tail or self.file.read(_CHUNK)
                if not data:
                    tail = d.flush()
                    if not tail:
                        raise truncated
                    self.buffer += tail
                    continue
            self.buffer += d.decompress(data, _CHUNK)

    def read(self, k):
        """Slice k as an array indexed [y, x, layer]."""
        if k < self.next_slice:
            raise RuntimeError("slices must be read in increasing order")
        n = self.slice_bytes
        if self.seg.encoding == 'raw':
            self.file.seek(self.seg.data_offset + k * n)
            data = self.file.read(n)
            if len(data) != n:
                raise SegError("the segmentation's data ends early -- is the "
                               "file truncated?")
        else:
            while self.next_slice < k:
                self._fill(n)
                del self.buffer[:n]
                self.next_slice += 1
                if self.progress is not None:
                    self.progress.update()
            self._fill(n)
            data = bytes(self.buffer[:n])
            del self.buffer[:n]
        if self.progress is not None:
            self.progress.update(k + 1 - self.next_slice)
        self.next_slice = k + 1
        nx, ny, _ = self.seg.sizes
        return np.frombuffer(data, dtype=self.seg.dtype).reshape(
            ny, nx, self.seg.layers)


def read_mask(seg_file, seg, quiet, step=1):
    """Read one segment as a uint8 0/1 mask, indexed [z, y, x], covering the
    segment's voxels plus one empty voxel on every side.

    With step > 1 the mask is downsampled while reading: each mask voxel
    covers a step x step x step block of file voxels and is set if at least
    half of them are in the segment.

    Returns (mask, offset): offset is the file voxel index (i, j, k),
    possibly fractional, of the center of mask[0, 0, 0]; mask voxels are
    `step` file voxels apart. Returns (None, None) for an empty segment."""
    nx, ny, nz = seg_file.sizes
    extent = seg['extent']
    if extent is None:
        extent = [0, nx - 1, 0, ny - 1, 0, nz - 1]
    i0, i1 = max(extent[0], 0), min(extent[1], nx - 1)
    j0, j1 = max(extent[2], 0), min(extent[3], ny - 1)
    k0, k1 = max(extent[4], 0), min(extent[5], nz - 1)
    if i0 > i1 or j0 > j1 or k0 > k1:
        return None, None
    n_i, n_j, n_k = [-(-(b - a + 1) // step)        # ceil division
                     for a, b in ((i0, i1), (j0, j1), (k0, k1))]

    # One voxel of zero padding all round, so the surface is always closed
    # (Slicer pads only when the segment touches the border; the surface is
    # the same either way).
    mask = np.zeros((n_k + 2, n_j + 2, n_i + 2), dtype=np.uint8)
    if step > 1:
        counts = np.zeros((n_j * step, n_i * step), dtype=np.uint16)
        half = step ** 3 / 2
    first = 0 if seg_file.encoding != 'raw' else k0
    progress = tqdm(total=k1 + 1 - first, desc="Reading", unit="slice",
                    disable=quiet, file=sys.stderr)
    reader = SliceReader(seg_file, progress)
    reader.next_slice = first
    try:
        for k in range(k0, k1 + 1):
            image = reader.read(k)
            inside = (image[j0:j1 + 1, i0:i1 + 1, seg['layer']]
                      == seg['label'])
            if step == 1:
                mask[k - k0 + 1, 1:-1, 1:-1] = inside
                continue
            counts[:inside.shape[0], :inside.shape[1]] += inside
            if (k - k0) % step == step - 1 or k == k1:
                blocks = counts.reshape(n_j, step, n_i, step).sum(
                    axis=(1, 3))
                mask[(k - k0) // step + 1, 1:-1, 1:-1] = blocks >= half
                counts[:] = 0
    finally:
        reader.close()
        progress.close()

    # Shrink to the voxels actually set (the saved extent can be loose).
    nonzero = [np.flatnonzero(mask.any(axis=axes)) for axes in
               ((1, 2), (0, 2), (0, 1))]
    if any(len(n) == 0 for n in nonzero):
        return None, None
    (z0, z1), (y0, y1), (x0, x1) = [(n[0] - 1, n[-1] + 1) for n in nonzero]
    if (z0, y0, x0) != (0, 0, 0) or (z1, y1, x1) != tuple(
            s - 1 for s in mask.shape):
        mask = np.ascontiguousarray(mask[z0:z1 + 1, y0:y1 + 1, x0:x1 + 1])
    # Mask index m (padded) is the block starting at file index
    # first + (m - 1) * step; its center is (step - 1) / 2 further on.
    offset = (np.array([i0, j0, k0], dtype=float)
              + (np.array([x0, y0, z0], dtype=float) - 1) * step
              + (step - 1) / 2)
    return mask, offset


# ---------------------------------------------------------------------------
# Building the surface (follows vtkBinaryLabelmapToClosedSurfaceConversionRule)
# ---------------------------------------------------------------------------

def build_surface(mask, ijk_to_world, method, smoothing, normals,
                  decimation=None, say=print):
    """Surface of the mask's voxels, in world coordinates. `decimation`
    is None or a dict of keyword arguments for meshtools.decimate()."""
    image = vtkImageData()
    nz, ny, nx = mask.shape
    image.SetDimensions(nx, ny, nz)
    image.SetOrigin(0, 0, 0)          # IJK space, as Slicer does; the
    image.SetSpacing(1, 1, 1)         # geometry is applied at the end
    scalars = numpy_to_vtk(mask.ravel(), deep=False)
    image.GetPointData().SetScalars(scalars)

    if method == 'flying-edges':
        surface = vtkDiscreteFlyingEdges3D()
        surface.ComputeGradientsOff()
        surface.ComputeNormalsOff()
    else:
        from vtkmodules.vtkFiltersCore import vtkSurfaceNets3D
        surface = vtkSurfaceNets3D()
        surface.SmoothingOff()
    surface.SetInputData(image)
    surface.SetValue(0, 1)
    surface.Update()
    result = surface.GetOutput()
    if result.GetNumberOfPolys() == 0:
        return None

    # Free the voxels before the mesh grows any further.
    surface.SetInputData(None)
    del image, scalars

    if smoothing > 0:
        # Slicer's mapping from its 0-1 smoothing factor.
        smoother = vtkWindowedSincPolyDataFilter()
        smoother.SetInputData(result)
        smoother.SetNumberOfIterations(int(20 + smoothing * 40))
        smoother.SetPassBand(10.0 ** (-4.0 * smoothing))
        smoother.BoundarySmoothingOff()
        smoother.FeatureEdgeSmoothingOff()
        smoother.NonManifoldSmoothingOn()
        smoother.NormalizeCoordinatesOn()
        smoother.Update()
        result = smoother.GetOutput()

    # IJK to world, in place on the points (what vtkTransformPolyDataFilter
    # does in Slicer, without a second copy of the mesh).
    points = vtk_to_numpy(result.GetPoints().GetData())
    for start in range(0, len(points), 1 << 20):
        block = points[start:start + (1 << 20)].astype(float)
        points[start:start + (1 << 20)] = (block @ ijk_to_world[:3, :3].T
                                           + ijk_to_world[:3, 3])
    result.GetPoints().Modified()

    # Decimation runs last, on the final coordinates, so the result is the
    # same as running decimate-ply.py on the undecimated model. (Slicer
    # decimates before smoothing, in voxel coordinates, with a different
    # algorithm, vtkDecimatePro.)
    if decimation:
        say(f"Decimating {result.GetNumberOfPolys():,} triangles...")
        result = decimate(result, **decimation)
    if normals and method == 'flying-edges':
        result = compute_normals(result)

    # Slicer drops the label scalars so they don't colour the model.
    point_data = result.GetPointData()
    for name in [point_data.GetArrayName(i)
                 for i in range(point_data.GetNumberOfArrays())]:
        if name != 'Normals':
            point_data.RemoveArray(name)
    result.GetCellData().Initialize()
    return result


# ---------------------------------------------------------------------------
# Reference volume check
# ---------------------------------------------------------------------------

def check_reference(volume_path, seg_file, mask, offset, step):
    """Warn if the segment's bounding box isn't inside the volume's."""
    header, _ = read_header(volume_path)
    if int(header['dimension']) != 3:
        raise SegError(f"reference volume '{volume_path}' isn't a 3D scalar "
                       f"volume.")
    directions, origin = space_to_lps(header, volume_path)
    sizes = np.array([int(n) for n in header['sizes']], dtype=float)

    # Segment bounding box corners (voxel centers), in world coordinates,
    # then in the volume's continuous voxel indices.
    nz, ny, nx = mask.shape
    low = offset + step
    high = offset + (np.array([nx, ny, nz]) - 2) * step
    corners = np.array([[a, b, c] for a in (low[0], high[0])
                        for b in (low[1], high[1])
                        for c in (low[2], high[2])]).T
    world = seg_file.origin[:, None] + seg_file.directions @ corners
    index = np.linalg.solve(directions, world - origin[:, None])
    outside = (index < -1).any() or (index > sizes[:, None]).any()
    if outside:
        print(f"Warning: the segment extends outside the reference volume "
              f"'{volume_path}'. Are these the right pair of files?",
              file=sys.stderr)
    return not outside


# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Make a PLY surface model of one segment of a Slicer "
                    "segmentation (.seg.nrrd), as Slicer's 'Show 3D' + "
                    "'Export to model' would, without Slicer.")
    parser.add_argument("-i", "--input-segmentation", required=True,
                        help="Slicer segmentation file (.seg.nrrd)")
    parser.add_argument("-s", "--segment",
                        help="Name of the segment (or its segment ID, e.g. "
                             "'Segment_1'). Required unless -l is given.")
    parser.add_argument("-o", "--output-ply-file",
                        help="Output .ply file. Required unless -l is given.")
    parser.add_argument("-r", "--reference-volume",
                        help="The segmentation's source volume (.nrrd). "
                             "Optional and not needed for the model: only its "
                             "header is read, to check the segment lies "
                             "inside it.")
    parser.add_argument("--smoothing", type=float, default=0.0,
                        metavar="FACTOR",
                        help="Slicer's smoothing factor, 0 (none) to 1 "
                             "(strong). Default: 0, no smoothing. Slicer's "
                             "own default is 0.5.")
    parser.add_argument("--method", choices=("flying-edges", "surface-nets"),
                        default="flying-edges",
                        help="Surface method, as in Slicer's conversion "
                             "parameters. Default: flying-edges (Slicer's "
                             "default).")
    parser.add_argument("--downsample", type=int, default=1, metavar="N",
                        help="Make the model from the segment at 1/N of its "
                             "resolution: each N x N x N block of voxels "
                             "becomes one voxel, set if at least half the "
                             "block is in the segment. About N^2 times fewer "
                             "triangles and much less memory, but structures "
                             "thinner than about N voxels can close up or "
                             "vanish. Default: 1 (full resolution).")
    reduce = parser.add_mutually_exclusive_group()
    reduce.add_argument("--decimate", type=float, metavar="FRACTION",
                        help="Decimate the mesh (fast quadric), removing "
                             "this fraction of its triangles: 0.9 keeps 10%%. "
                             "Needs 'pip install fast-simplification'.")
    reduce.add_argument("--target-triangles", type=int, metavar="N",
                        help="Decimate the mesh to about N triangles.")
    parser.add_argument("--skip-memory-check", action="store_true",
                        help="Decimate even if the mesh looks too big for "
                             "this machine's memory.")
    parser.add_argument("--no-normals", action="store_true",
                        help="Don't compute surface normals (smaller file, "
                             "less memory; Slicer computes them).")
    parser.add_argument("--ras", action="store_true",
                        help="Write RAS coordinates (header 'SPACE=RAS') "
                             "instead of LPS (Slicer's default).")
    parser.add_argument("--ascii", action="store_true",
                        help="Write an ASCII PLY instead of binary.")
    parser.add_argument("-l", "--list", action="store_true",
                        help="List the segments in the file and exit.")
    parser.add_argument("-q", "--quiet", action="store_true",
                        help="Only print warnings and errors.")
    args = parser.parse_args()

    if not args.list and (args.segment is None or args.output_ply_file is None):
        parser.error("-s/--segment and -o/--output-ply-file are required "
                     "unless -l is given")
    if not 0.0 <= args.smoothing <= 1.0:
        parser.error("--smoothing must be between 0 and 1")
    if args.downsample < 1:
        parser.error("--downsample must be at least 1")
    if args.decimate is not None and not 0.0 < args.decimate < 1.0:
        parser.error("--decimate must be between 0 and 1 (e.g. 0.9)")
    if args.target_triangles is not None and args.target_triangles < 4:
        parser.error("--target-triangles must be at least 4")
    decimation = None
    if args.decimate is not None or args.target_triangles is not None:
        decimation = {'reduction': args.decimate,
                      'target_triangles': args.target_triangles,
                      'skip_memory_check': args.skip_memory_check}

    def say(message):
        if not args.quiet:
            print(message)

    start = time.time()
    try:
        seg_file = Segmentation(args.input_segmentation)
        if args.list:
            for s in seg_file.segments:
                print(f"{s['name']}\t(ID {s['id']}, layer {s['layer']}, "
                      f"label {s['label']})")
            return
        seg = seg_file.find(args.segment)
        seg_file.check_segment(seg)
        if (os.path.exists(args.output_ply_file) and os.path.samefile(
                args.output_ply_file, args.input_segmentation)):
            raise SegError("the output file can't be the input file")
        nx, ny, nz = seg_file.sizes
        say(f"Segmentation: {nx} x {ny} x {nz}, {seg_file.layers} layer(s), "
            f"{seg_file.encoding}; segment '{seg['name']}' (ID {seg['id']}, "
            f"layer {seg['layer']}, label {seg['label']})")

        step = args.downsample
        mask, offset = read_mask(seg_file, seg, args.quiet, step)
        if mask is None:
            raise SegError(f"segment '{seg['name']}' is empty; no model "
                           f"written.")
        first = np.round(offset + step - (step - 1) / 2).astype(int)
        say(f"Segment voxels: {int(mask.sum())} in a "
            f"{mask.shape[2] - 2} x {mask.shape[1] - 2} x {mask.shape[0] - 2}"
            f" box starting at voxel {first}"
            + (f" (downsampled {step}x)" if step > 1 else ""))

        if args.reference_volume:
            if check_reference(args.reference_volume, seg_file, mask, offset,
                               step):
                say(f"Segment lies inside reference volume "
                    f"'{args.reference_volume}'.")

        ijk_to_world = np.eye(4)
        ijk_to_world[:3, :3] = seg_file.directions * step
        ijk_to_world[:3, 3] = seg_file.origin + seg_file.directions @ offset
        space = 'LPS'
        if args.ras:
            ijk_to_world = np.diag([-1.0, -1.0, 1.0, 1.0]) @ ijk_to_world
            space = 'RAS'

        surface = build_surface(mask, ijk_to_world, args.method,
                                args.smoothing, not args.no_normals,
                                decimation, say)
        del mask
        if surface is None:
            raise SegError(f"no surface could be made from segment "
                           f"'{seg['name']}'.")
        written = write_ply(surface, args.output_ply_file,
                            [f'SPACE={space}'], not args.ascii)
    except (SegError, MeshError) as e:
        sys.exit(f"Error: {e}")
    except KeyboardInterrupt:
        sys.exit("Interrupted; no model written.")

    say(f"Wrote {args.output_ply_file}: {written.GetNumberOfPoints():,} "
        f"vertices, {written.GetNumberOfPolys():,} triangles, {space}, "
        f"{'smoothing ' + format(args.smoothing, 'g') if args.smoothing else 'no smoothing'}"
        f" ({time.time() - start:.1f} s, peak memory "
        f"{peak_memory_mb():.0f} MB)")


if __name__ == "__main__":
    main()
