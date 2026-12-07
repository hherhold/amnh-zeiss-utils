#!/bin/env python

'''
decimate-ply.py

Reduce the number of triangles in a PLY surface model with fast quadric
decimation, from the command line. Meant for models too big to open
comfortably elsewhere (e.g. a several-hundred-million-triangle air space
model from segment-to-ply.py that crashes Blender).

  - Algorithm: Sven Forstmann's Fast Quadric Mesh Simplification, via the
    'fast-simplification' package (pip install fast-simplification). On a
    2M-triangle test mesh it took 2.6 s where VTK's vtkQuadricDecimation
    took 17 s for the same reduction.
  - Afterwards, any triangle the decimation folded into a duplicate of
    another is removed (that otherwise leaves a few non-manifold edges), and
    normals are recomputed the way Slicer computes them for segment
    surfaces (unless --no-normals).
  - The PLY header's comments (e.g. Slicer's 'SPACE=LPS') are carried over,
    so the model still loads in the right place in Slicer. Vertex colors and
    other per-vertex data aren't kept.
  - Memory: decimation needs roughly 400 bytes per input triangle on top of
    the mesh itself (measured at 340-360 on test meshes). Before starting,
    the tool checks this against the machine's RAM and stops with an error
    rather than swap for hours; --skip-memory-check overrides that. For
    meshes too big for that, make a smaller mesh in the first place
    (segment-to-ply.py --downsample).

The same decimation is available directly in segment-to-ply.py (--decimate,
--target-triangles), which avoids writing and re-reading the full-size model.

Like segment-to-ply.py, it exits non-zero on any failure and writes the
output via a temporary file, so it works as a Makefile recipe.

By Hollister Herhold, AMNH, 2026.
Claude Opus 5.5 used for initial authoring.

'''

import argparse
import os
import sys
import time

try:
    from vtkmodules.vtkIOPLY import vtkPLYReader
except ImportError as e:
    sys.exit(f"Error: VTK is needed ('pip install vtk'): {e}")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from meshtools import (MeshError, compute_normals, decimate,  # noqa: E402
                       peak_memory_mb, write_ply)


def read_ply(path):
    """Return (polydata, header comments) of a PLY file."""
    if not os.path.isfile(path):
        raise MeshError(f"'{path}' doesn't exist.")
    reader = vtkPLYReader()
    reader.SetFileName(path)
    reader.Update()
    polydata = reader.GetOutput()
    if reader.GetErrorCode() != 0 or polydata.GetNumberOfPolys() == 0:
        raise MeshError(f"can't read a surface mesh from '{path}'.")
    comments = reader.GetComments()
    kept = []
    for i in range(comments.GetNumberOfValues()):
        comment = comments.GetValue(i)
        if comment != 'VTK generated PLY File':
            kept.append(comment)
    return polydata, kept


def main():
    parser = argparse.ArgumentParser(
        description="Decimate a PLY surface model (fast quadric "
                    "decimation), keeping its header comments such as "
                    "Slicer's SPACE=LPS.")
    parser.add_argument("-i", "--input-ply-file", required=True,
                        help="Input .ply model")
    parser.add_argument("-o", "--output-ply-file", required=True,
                        help="Output .ply model")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--decimate", type=float, metavar="FRACTION",
                        help="Fraction of the triangles to remove: 0.9 keeps "
                             "10%%.")
    target.add_argument("--target-triangles", type=int, metavar="N",
                        help="Decimate to about N triangles.")
    parser.add_argument("--aggressiveness", type=float, default=7.0,
                        help="How hard the decimation pushes: higher is "
                             "faster but less faithful to the shape; low "
                             "values may stop short of the target. Default: "
                             "7 (the library's default).")
    parser.add_argument("--skip-memory-check", action="store_true",
                        help="Decimate even if the mesh looks too big for "
                             "this machine's memory.")
    parser.add_argument("--no-normals", action="store_true",
                        help="Don't compute surface normals.")
    parser.add_argument("--ascii", action="store_true",
                        help="Write an ASCII PLY instead of binary.")
    parser.add_argument("-q", "--quiet", action="store_true",
                        help="Only print warnings and errors.")
    args = parser.parse_args()

    if args.decimate is not None and not 0.0 < args.decimate < 1.0:
        parser.error("--decimate must be between 0 and 1 (e.g. 0.9)")
    if args.target_triangles is not None and args.target_triangles < 4:
        parser.error("--target-triangles must be at least 4")

    def say(message):
        if not args.quiet:
            print(message)

    start = time.time()
    try:
        if (os.path.exists(args.output_ply_file) and os.path.exists(
                args.input_ply_file) and os.path.samefile(
                    args.output_ply_file, args.input_ply_file)):
            raise MeshError("the output file can't be the input file")
        polydata, comments = read_ply(args.input_ply_file)
        n_in = polydata.GetNumberOfPolys()
        say(f"Read {args.input_ply_file}: {polydata.GetNumberOfPoints():,} "
            f"vertices, {n_in:,} triangles"
            + (f" ({', '.join(comments)})" if comments else ""))
        result = decimate(polydata, reduction=args.decimate,
                          target_triangles=args.target_triangles,
                          skip_memory_check=args.skip_memory_check,
                          aggressiveness=args.aggressiveness)
        del polydata
        if result.GetNumberOfPolys() == 0:
            raise MeshError("decimation left no triangles.")
        if not args.no_normals:
            result = compute_normals(result)
        written = write_ply(result, args.output_ply_file, comments,
                            not args.ascii)
    except MeshError as e:
        sys.exit(f"Error: {e}")
    except KeyboardInterrupt:
        sys.exit("Interrupted; no model written.")

    n_out = written.GetNumberOfPolys()
    say(f"Wrote {args.output_ply_file}: {written.GetNumberOfPoints():,} "
        f"vertices, {n_out:,} triangles ({100 * n_out / n_in:.1f}% of the "
        f"input; {time.time() - start:.1f} s, peak memory "
        f"{peak_memory_mb():.0f} MB)")


if __name__ == "__main__":
    main()
