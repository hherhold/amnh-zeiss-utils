# amnh-zeiss-utils

**Warning:** This repo is somewhat mis-named as there are utilities for other tasks such
as handling slicer segmentation files, tracking GE metadata, etc. It's a bit of a dumping
ground for scripts used to facilitate CT analysis, much of it designed specifically for
the Microscopy and Imaging Facility at AMNH. What this means is:
 - No warranties expressed or implied
 - No suitability of purpose
 - This code may screw up your data (unlikely but the risk is on you)
 - Your mileage may vary
 - Don't run with scissors
 - You get the idea

It is assumed that you are familiar with running python scripts from the command line
and setting up conda environments. If you aren't, [SETUP.md](SETUP.md) walks you
through it (see Requirements, below).

With that out of the way...

This repo contains tools for:

 - Handling Zeiss txm and txrm files, specifically micro-CT files. These python scripts
allow extraction of metadata from unreconstructed ('`txrm`') and reconstructed ('`txm`')
files, as well as converting reconstructed ('`txm`') files to TIFF stacks or NRRD files.
(You can convert unreconstructed files too, not sure why you'd want to.) There are also
some utilities for OLE files (the format Zeiss uses for these files.) 

 - Walking globus directory trees/collections to find specific file types. This is used
   for hunting for (and retrieving) PCA and PCR files. In particular, globus-clone
   will make a copy of a directory tree of a DTN over globus, copying over only the
   files you want (for example, .pca and .pcr).

 - Scanning PCA and PCR files (from a GE scanner) for metadata and putting it in a small
   local database for report generation, etc. This is **very** much in early stages; the
   db created here is only marginally better than a giant CSV file. I am **not** a
   database person, nor do I want to be, so don't spam me with "are these tables 
   normalized" or "you could have used postgres" or "Excel will do that", or whatever.

 - Tools for handling Slicer files, and translating file formats for Slicer. There are
   a few utilities that subsample slices of a segmentation in different axes for use
   as preprocessors for Biomedisa. These are all **very** experimental and probably
   not useful to anybody but me.

There are also a couple of markdown files with requirements for some of the tools.
These were fed to Claude Sonnet and/or Claude Opus (various versions of both) for
development.

Note that this repo does not rely on any proprietary libraries (such as Zeiss) and is
standalone (apart from setting up python dependencies in an environment, see below) and
you can run scripts here on any machine. This means that changes to Zeiss' (or anybody
else's) proprietary file formats may break this code.

## Requirements

**New to conda?** See [SETUP.md](SETUP.md) for a step-by-step guide to
installing Miniconda and setting up an environment (Windows and Mac).

If you already know your way around conda, the short version is:

```bash
conda create -n amnh-zeiss-utils --override-channels -c conda-forge python=3.12
conda activate amnh-zeiss-utils
pip install globus-sdk pyside6 numpy olefile tifffile pynrrd tqdm vtk fast-simplification
```

That installs (almost) everything the scripts in this repo need. There may be
a handful of packages for the database stuff; it's not documented thoroughly
yet because I'm not sure what I'm going to do with it, or if it will be used
at all in its current form.

**Note:** This repo also contains an `amnh-zeiss-utils.yaml` environment file
(with some extras used in development, such as Jupyter notebook support). It is
currently out of date and may not install cleanly, so use the commands above
instead. If a script complains about a missing module, `pip install` it into the
environment and try again.

## TL;DR - `txrm-monitor.py` at AMNH MIF

If you're here for the Zeiss metadata scanner, `txrm-monitor.py`, here's the short
version. 

 - Nearly everything is run from an anaconda powershell prompt, available from
   the Start menu on the Zeiss machine (if you're logged in as 'Zeiss'.)
 - It is installed in `c:\Users\Zeiss\amnh-zeiss-utils`
 - To update the repo with the latest version: 
   - `cd c:\Users\Zeiss\amnh-zeiss-utils`
   - `git pull`
 - To run the program:
   - `cd c:\Users\Zeiss\amnh-zeiss-utils`
   - `conda activate amnh-zeiss-utils`
   - `python txrm-monitor.py`

OR

Unzip the txrm-monitor.zip folder and double-click on it. This is relatively
untested, however - I don't have a lot of experience with pyinstaller, which is
what I used to make the .exe file.

## Programs

### `txrm-monitor.py`

A PySide6 GUI application that monitors directories for new `.txrm` and/or `.txm`
files and automatically extracts metadata when files are stable. This was implemented
using Claude Sonnet 4.5 and 4.6 inside VS Code with Github Copilot.

**Features:**
- Monitors configured directories recursively (scans subdirectories)
- Configurable scan interval (default 5 minutes) and file-stability window (default 10 
  minutes)
- Monitors `.txrm` files, `.txm` files, or both — selectable in Preferences
- Automatically extracts metadata when a file has not changed size for the stability
  duration
- Saves metadata to `.txrm.txt` / `.txm.txt` files alongside source files
- Daily-rotated logging to a configurable log directory (default `logs/`)
- Real-time log viewer in GUI
- Status bar updated after each scan or processing operation
- Countdown timer for next scan
- Manual "Scan Now" button for immediate scanning
- "Process Selected Now" button to force immediate metadata extraction for a selected file
- Drag-and-drop support: drop `.txrm` / `.txm` files **or folders** onto the window for
  immediate processing (no stability wait); folders are scanned recursively and all
  matching files are processed
- Preferences panel for all configurable settings (see below)
- All settings persisted in `txrm-monitor-config.json`

**Preferences Panel:**

Open with the **Preferences…** button. Settings are saved when you click OK.

| Section | Setting | Default |
|---|---|---|
| File Types | Scan `.txrm` files | ✓ enabled |
| File Types | Scan `.txm` files | disabled |
| Timing | Scan interval | 5 minutes |
| Timing | Stability duration | 10 minutes |
| Log Directory | Path for log files | `logs/` next to script |
| Output Fields | Which `ImageInfo` OLE fields to write | common set (see below) |

- If neither file type is selected a warning is displayed; the application will
  not monitor any files until at least one type is enabled.
- Output Fields shows all known `ImageInfo` fields as checkboxes. Fields
  available only in `.txrm` files are grouped in a separate section and are
  greyed out (and unchecked) when `.txrm` scanning is disabled.
- Changing the log directory takes effect immediately without restarting.

**Usage:**

```bash
python txrm-monitor.py
```

The application provides a graphical interface where you can:
1. Add/remove directories to monitor
2. View the list of monitored files and their status
3. See real-time log output
4. Trigger manual scans or force-process a selected file
5. Drag and drop `.txrm` / `.txm` files **or folders** onto the window to process them
   immediately (folders are scanned recursively)

The window can be minimized while the application continues to run in the
background. Closing the window exits the application.

### `get-metadata-from-txrm.py`

```text
usage: get-metadata-from-txrm.py [-h] -i INPUT_TXRM_FILE [-v] [-f FIELDS] [-a]

Extract metadata from a Zeiss txrm file.

options:
    -h, --help            show this help message and exit
    -i, --input-txrm-file INPUT_TXRM_FILE
                          Input Zeiss txrm file
    -v, --verbose         Enable verbose output
    -f, --fields FIELDS   Comma-separated list of fields to extract
    -a, --all             Extract all available metadata fields
```

Metadata is printed to stdout; redirect it (`> file.txt`) to save it.


### `dump-ole-directory.py`

Diagnostic tool that prints (or saves) the full OLE directory tree of any
`.txrm`, `.txm`, or other OLE-structured file. Useful for exploring what streams
are available inside a file before reading them with `read-ole-item.py` or
`get-metadata-from-txrm.py`.

```text
usage: dump-ole-directory.py [-h] -i INPUT_FILE [-o OUTPUT_FILE]

Dump the OLE directory structure of a file.

options:
    -h, --help            show this help message and exit
    -i INPUT_FILE, --input-file INPUT_FILE
                            Input OLE file (e.g. .txrm, .txm, .ole)
    -o OUTPUT_FILE, --output-file OUTPUT_FILE
                            Output text file (default: stdout)
```

**Example:**

```bash
python dump-ole-directory.py -i "scan.txrm" -o scan_tree.txt
```

### `read-ole-item.py`

Diagnostic tool that reads and prints the value(s) stored at a specific OLE
stream path inside a `.txrm`, `.txm`, or other OLE file. Supports numeric types
(int8–int64, uint8–uint64, float32, float64) and string types (UTF-8,
UTF-16-LE). When an OLE stream contains an array of values (e.g. per-image
exposure times), all values are printed. Use `--raw` to also see the underlying
hex bytes.

```text
usage: read-ole-item.py [-h] -i INPUT_FILE -p PATH -t TYPE [--raw]

Read and print the value(s) at an OLE directory path in an OLE file.

options:
    -h, --help            show this help message and exit
    -i INPUT_FILE, --input-file INPUT_FILE
                            Input OLE file (e.g. .txrm, .txm, .ole)
    -p PATH, --path PATH  OLE directory path, slash-separated
                            (e.g. 'ImageInfo/ImageWidth')
    -t TYPE, --type TYPE  Data type: int8, uint8, int16, uint16, int32, uint32,
                            int64, uint64, float32, float64, str, utf8, utf16
    --raw                 Also print the raw bytes as hex
```

**Examples:**

```bash
# Read a 32-bit integer field
python read-ole-item.py -i "scan.txrm" -p "ImageInfo/ImageWidth" -t int32

# Read a UTF-16-LE string field
python read-ole-item.py -i "scan.txrm" -p "ImageInfo/ObjectiveName" -t utf16

# Read an array of floats and also show raw bytes
python read-ole-item.py -i "scan.txrm" -p "ImageInfo/ExpTimes" -t float32 --raw
```


### `txm-to-nrrd.py`

```text
usage: txm-to-nrrd.py [-h] -i INPUT_TXM_FILE -o OUTPUT_NRRD_FILE [-v]

Convert reconstructed Zeiss txm to NRRD format.

NOTE that this does not set the voxel size properly - I need to do some investigating on this.

options:
    -h, --help            show this help message and exit
    -i INPUT_TXM_FILE, --input-txm-file INPUT_TXM_FILE
                            Input Zeiss txm file
    -o OUTPUT_NRRD_FILE, --output-nrrd-file OUTPUT_NRRD_FILE
                            Output NRRD file to save data
    -v, --verbose         Enable verbose output
```

### `txm-to-tiff.py`

```text
usage: txm-to-tiff.py [-h] -i INPUT_TXM_FILE [-p PREFIX] [-o OUTPUT_DIR] [-v]

Convert reconstructed Zeiss txm to TIFF format.

options:
    -h, --help            show this help message and exit
    -i INPUT_TXM_FILE, --input-txm-file INPUT_TXM_FILE
                            Input Zeiss txm file
    -p PREFIX, --prefix PREFIX
                            Filename prefix for output TIFF files
    -o OUTPUT_DIR, --output-dir OUTPUT_DIR
                            Output directory for TIFF files
    -v, --verbose         Enable verbose output
```

### `tiff-to-nrrd.py`

Converts a directory of 2D TIFF slices (one slice per file) into a single NRRD
volume, for loading into 3D Slicer. It streams the slices into the output file
one at a time, so memory use stays at a few hundred MB however large the stack
is. An 80 GB volume never has to fit in memory.

```text
usage: tiff-to-nrrd.py [-h] -i INPUT_DIR -o OUTPUT_NRRD_FILE [-s MM [MM ...]]
                       [-g GLOB] [-c {0-9}] [-v]

options:
    -h, --help            show this help message and exit
    -i, --input-dir INPUT_DIR
                          Directory holding the TIFF slices, one slice per file.
                          Files are taken in natural name order (slice_2 before
                          slice_10).
    -o, --output-nrrd-file OUTPUT_NRRD_FILE
                          Output NRRD file
    -s, --voxel-size MM [MM ...]
                          Voxel size in mm: one value for isotropic voxels, or
                          three for X Y Z. If omitted, the NRRD has no physical
                          size (Slicer will assume 1 mm).
    -g, --glob GLOB       Which files in the directory are slices, as a case-
                          insensitive shell-style pattern (default: *.tif*, i.e.
                          .tif and .tiff). Hidden files are always skipped.
    -c, --compression-level {0-9}
                          gzip compression level; 0 writes uncompressed (raw)
                          data, which is fastest to write and to load (default: 1)
    -v, --verbose         Enable verbose output
```

- **Slice order:** the first file in natural name order becomes slice 0.
  Numbers in file names sort numerically, so unpadded names like `slice_2` and
  `slice_10` come out in the right order.
- **Checks before writing:** every file must be a single grayscale 2D image,
  with the same size and data type as the others. The tool checks every file's
  header before writing anything, so a bad file is caught at the start rather
  than partway through a long conversion. The data type is kept (8-bit, 16-bit,
  float, ...).
- **Hidden files are skipped,** including the `._` files macOS leaves next to
  every file on external drives formatted as exFAT or FAT.
- **Failures and Ctrl-C:** if the conversion fails or is stopped, the
  incomplete output file is deleted.
- **Compression and speed:** gzip compression runs on a single core, at about
  75 MB/s at the default level 1 (roughly 20 minutes for an 80 GB stack). For
  very large volumes, `-c 0` writes uncompressed data as fast as the disk
  allows, and Slicer loads it faster too, at the cost of a larger file. CT data
  typically compresses only modestly.

**Example** — a stack with 12.5 µm isotropic voxels, written uncompressed:

```bash
python tiff-to-nrrd.py -i recon_tiffs -o specimen.nrrd -s 0.0125 -c 0
```

### `crop-nrrd.py`

Crops a 3D NRRD volume to a Slicer ROI and writes the result to a new NRRD,
optionally resampling it. The ROI is the `.mrk.json` file you get by saving
the Crop Volume module's ROI (e.g. `Crop Volume ROI.mrk.json`). Slicer's Crop
Volume module holds the whole input volume and the whole output in memory at
once. This tool reads only the part of the input inside the ROI and writes
the output slice by slice, so memory stays at a few hundred MB whatever the
volume size. The ROI is optional: without `-r` the whole volume is used, so
`-s` alone resamples the entire volume.

```text
usage: crop-nrrd.py [-h] [-r ROI] -i INPUT_NRRD_FILE [-o OUTPUT_NRRD_FILE]
                    [-s SPACING_SCALE | -m [N]] [-n] [-c {0-9}] [-v]

options:
    -h, --help            show this help message and exit
    -r, --roi ROI         Slicer ROI markup file (.mrk.json), e.g. 'Crop Volume
                          ROI.mrk.json'. Optional: without it the whole volume
                          is used (resampled if the spacing scale isn't 1.0).
    -i, --input-nrrd-file INPUT_NRRD_FILE
                          Input NRRD volume (.nrrd or .nhdr)
    -o, --output-nrrd-file OUTPUT_NRRD_FILE
                          Output NRRD file. Required unless -m is given; with -m
                          the default is the input's name with
                          '-rescaled-<scale>x' inserted (e.g.
                          '-rescaled-1.25x'), or '-cropped' if only a ROI crop
                          was needed.
    -s, --spacing-scale SPACING_SCALE
                          Output voxel size as a multiple of the input's, as in
                          Slicer's Crop Volume module: 1.0 (the default) crops
                          without resampling; 0.5 halves the voxel size (twice as
                          many voxels along each axis); 2.0 doubles it.
    -m, --max-dimension [N]
                          Downsample just enough that no output axis has more
                          than N voxels (N defaults to 2048, the largest 3D
                          texture Slicer's volume rendering gets on Apple
                          Silicon). The spacing scale is computed from the volume
                          (or ROI): the smallest one, in hundredths, that fits. A
                          volume that already fits isn't resampled.
    -n, --nearest         Resample with nearest-neighbor instead of linear
                          interpolation (use this for label maps /
                          segmentations). Only matters when the spacing scale
                          isn't 1.0.
    -c, --compression-level {0-9}
                          gzip compression level for the output; 0 writes
                          uncompressed (raw) data. Default: match the input (raw
                          stays raw, compressed becomes gzip level 1).
    -v, --verbose         Enable verbose output
```

- **Spacing scale 1.0** (the default) copies the input voxels whose centers
  fall inside the ROI, unchanged, like Slicer's voxel-based cropping. The
  output keeps the input's voxel size and axis directions.
- **Any other spacing scale** resamples the ROI with linear interpolation, the
  default in Slicer's interpolated cropping. The output voxel size is the
  input's times the scale, and the output grid is centered in the ROI. Use
  `-n` for segmentations and label maps, so voxel values aren't blended. Parts
  of the ROI outside the volume are filled with 0. Halving the voxel size
  (`-s 0.5`) gives 8 times as many voxels, so check the output size the tool
  prints before it starts writing.
- **Fitting a volume for volume rendering (`-m`):** on Apple Silicon, Slicer's
  GPU volume rendering can't use a 3D texture larger than 2048 voxels along
  any axis. `-m` works out the spacing scale for you: the smallest one, in
  hundredths, that brings every axis of the output (the whole volume, or the
  ROI with `-r`) to 2048 or fewer voxels, or to `N` with `-m N`. The scale
  isn't just the longest axis divided by the limit, rounded to the nearest
  hundredth, because rounding down can overshoot: a 2570-voxel axis gives
  2570/2048 = 1.2549, but 1.25 would give 2056 voxels, so `-m` picks 1.26
  (2040). Without `-o` the output goes next to the input, named e.g.
  `specimen-rescaled-1.26x.nrrd`. A volume that already fits isn't touched;
  a ROI that already fits is cropped without resampling, to
  `specimen-cropped.nrrd`. `-m` and `-s` can't be used together.
- **Supported ROIs:** the ROI's axes must be parallel to the volume's, which
  is the case unless you've rotated it in Slicer. Rotated ROIs are refused
  with a message; crop those in Slicer. A transform applied to the ROI in the
  Slicer scene isn't saved in its `.mrk.json`, so it isn't applied here.
- **Unlike Slicer, the output keeps the input's axis directions.** Slicer's
  interpolated cropping aligns the output to the ROI's axes, which usually
  flips its X and Y relative to the input. The physical geometry is the same
  either way, so it looks identical in Slicer, but here the voxels stay laid
  out like the input's.
- **Inputs:** the input can be raw, gzip or bzip2 encoded, with an attached or
  detached (`.nhdr`) header, and the ROI can be in LPS or RAS coordinates.
- **Speed:** uncompressed input is fastest. The tool seeks straight to the
  slices and rows it needs. Compressed input has to be decompressed from the
  start up to the end of the ROI. Cropping a raw 89 GB volume at scale 4 took
  8 seconds.
- **Failures and Ctrl-C:** the incomplete output file is deleted.

**Example** — crop to a saved ROI without resampling, then a half-resolution
version:

```bash
python crop-nrrd.py -r "Crop Volume ROI.mrk.json" -i specimen.nrrd -o specimen_crop.nrrd
python crop-nrrd.py -r "Crop Volume ROI.mrk.json" -i specimen.nrrd -o specimen_crop_x2.nrrd -s 2.0
python crop-nrrd.py -i specimen.nrrd -o specimen_x2.nrrd -s 2.0    # whole volume, downsampled
python crop-nrrd.py -i specimen.nrrd -m    # fit in 2048^3 -> specimen-rescaled-<scale>x.nrrd
```

### `extract-pca-data.py`

Recursively searches a directory for Zeiss `.pca` files (INI-format scan parameter files) and
assembles selected fields into a single CSV. Extracted fields are: voxel size, exposure time,
frame averaging count, skip frames, X-ray voltage, and X-ray current.

```text
usage: extract-pca-data.py [-h] search_path [output]

positional arguments:
    search_path  Root directory to search for .pca files (searched recursively)
    output       Output CSV file path (default: pca_data.csv)

options:
    -h, --help   show this help message and exit
```

**Example:**

```bash
python extract-pca-data.py /data/scans all_scans.csv
```

### `subsample_segment.py`

Creates a subsampled segmentation NRRD for [biomedisa](https://biomedisa.info/) Smart Interpolation.
Reads a 3D Slicer `.seg.nrrd` segmentation, merges all segments into a single label volume, then
retains only every Nth slice along the specified axes (zeroing all other voxels). The output can be
passed directly to `biomedisa.interpolation` with `--allaxis`.

```text
usage: subsample_segment.py [-h] [--step [AXIS,STEP ...]]
                            [--segments NAME [NAME ...]] [-o OUTPUT]
                            SEGMENTATION.seg.nrrd

positional arguments:
    SEGMENTATION.seg.nrrd Path to the 3D Slicer segmentation file

options:
    -h, --help            show this help message and exit
    --step [AXIS,STEP ...]
                          Keep one slice every STEP slices along AXIS. Provide one or
                          more AXIS,STEP pairs (no spaces around comma). Valid axes: 0,
                          1, 2. STEP must be >= 2. Omit entirely to sample all 3 axes
                          at step 15.
    --segments NAME [NAME ...]
                          Names of segments to include in the merged volume.
                          If omitted, all segments are included.
    -o OUTPUT, --output OUTPUT
                          Output .seg.nrrd filename (default: subsampled_<stem>.seg.nrrd
                          next to the input)
```

**Examples:**

```bash
# All 3 axes at default step of 15:
python subsample_segment.py brain.seg.nrrd

# Axis 0 only, every 10 slices:
python subsample_segment.py brain.seg.nrrd --step 0,10

# Axis 0 every 10, axis 1 every 15:
python subsample_segment.py brain.seg.nrrd --step 0,10 1,15

# All axes with mixed steps, custom output name:
python subsample_segment.py brain.seg.nrrd --step 0,10 1,15 2,10 -o seeds.seg.nrrd

# Include only specific segments by name:
python subsample_segment.py brain.seg.nrrd --segments "Endocast" "Cranium"

# Then run biomedisa (--allaxis required for multi-axis seeds):
python -m biomedisa.interpolation scan.nrrd subsampled_brain.seg.nrrd --allaxis
```

### `segment-to-ply.py`

Makes a PLY surface model of one segment of a Slicer segmentation
(`.seg.nrrd`) from the command line: the same thing as "Show 3D", then
"Export to model" in the Segmentations module, then saving the model as a
`.ply`, but without Slicer. It uses the same VTK filters with the same
settings as Slicer's closed surface conversion
(`vtkBinaryLabelmapToClosedSurfaceConversionRule`), so the mesh and its
position match what Slicer would save.

It's quicker and much lighter on memory than doing it in Slicer, which loads
every segment (and usually the source volume) and builds a surface for every
segment when you press "Show 3D". This tool reads through the `.seg.nrrd`
once, keeps only the chosen segment's bounding box (1 byte per voxel), and
builds only that one surface. What's left of the memory use is mostly the
mesh itself.

```text
usage: segment-to-ply.py [-h] -i INPUT_SEGMENTATION [-s SEGMENT]
                         [-o OUTPUT_PLY_FILE] [-r REFERENCE_VOLUME]
                         [--smoothing FACTOR]
                         [--method {flying-edges,surface-nets}]
                         [--downsample N] [--decimate FRACTION |
                         --target-triangles N] [--skip-memory-check]
                         [--no-normals] [--ras] [--ascii] [-l] [-q]

Make a PLY surface model of one segment of a Slicer segmentation (.seg.nrrd),
as Slicer's 'Show 3D' + 'Export to model' would, without Slicer.

options:
  -h, --help            show this help message and exit
  -i, --input-segmentation INPUT_SEGMENTATION
                        Slicer segmentation file (.seg.nrrd)
  -s, --segment SEGMENT
                        Name of the segment (or its segment ID, e.g.
                        'Segment_1'). Required unless -l is given.
  -o, --output-ply-file OUTPUT_PLY_FILE
                        Output .ply file. Required unless -l is given.
  -r, --reference-volume REFERENCE_VOLUME
                        The segmentation's source volume (.nrrd). Optional and
                        not needed for the model: only its header is read, to
                        check the segment lies inside it.
  --smoothing FACTOR    Slicer's smoothing factor, 0 (none) to 1 (strong).
                        Default: 0, no smoothing. Slicer's own default is 0.5.
  --method {flying-edges,surface-nets}
                        Surface method, as in Slicer's conversion parameters.
                        Default: flying-edges (Slicer's default).
  --downsample N        Make the model from the segment at 1/N of its
                        resolution: each N x N x N block of voxels becomes one
                        voxel, set if at least half the block is in the
                        segment. About N^2 times fewer triangles and much less
                        memory, but structures thinner than about N voxels can
                        close up or vanish. Default: 1 (full resolution).
  --decimate FRACTION   Decimate the mesh (fast quadric), removing this
                        fraction of its triangles: 0.9 keeps 10%. Needs 'pip
                        install fast-simplification'.
  --target-triangles N  Decimate the mesh to about N triangles.
  --skip-memory-check   Decimate even if the mesh looks too big for this
                        machine's memory.
  --no-normals          Don't compute surface normals (smaller file, less
                        memory; Slicer computes them).
  --ras                 Write RAS coordinates (header 'SPACE=RAS') instead of
                        LPS (Slicer's default).
  --ascii               Write an ASCII PLY instead of binary.
  -l, --list            List the segments in the file and exit.
  -q, --quiet           Only print warnings and errors.
```

- **Picking the segment:** by its name as shown in Slicer (`-s endocast`),
  or by its segment ID (`-s Segment_1`) if two segments share a name. `-l`
  lists the segments in the file. Segments that share a labelmap layer are
  handled.
- **Smoothing is off by default**, unlike Slicer, whose default smoothing
  factor is 0.5. `--smoothing` takes the same 0-1 factor as Slicer's "Show
  3D" smoothing setting and gives the same result.
- **Coordinates:** the model is written in LPS with `comment SPACE=LPS` in the
  PLY header, which is what current Slicer versions write by default, so it lines
  up with models saved from Slicer and loads in the right place. `--ras`
  writes RAS instead. A transform applied to the segmentation in a Slicer
  scene isn't saved in the `.seg.nrrd` and isn't applied here.
- **The reference volume (`-r`) is optional.** The segmentation file holds its
  own geometry, so the volume isn't needed to make the model. If given, only
  its header is read, to warn if the segment lies outside it (which usually
  means mismatched files).
- **Very large segments:** a big air space segment can make hundreds of
  millions of triangles, too many for Blender. Two ways to make fewer:
  - `--downsample N` builds the model from the segment at 1/N resolution:
    each N x N x N block of voxels counts as in the segment if at least half
    of it is. That gives roughly N² times fewer triangles and uses much less
    memory, but structures thinner than about N voxels (fine tracheae, thin
    walls) can close up or disappear.
  - `--decimate FRACTION` (0.9 keeps 10% of the triangles) or
    `--target-triangles N` decimates the finished mesh with fast quadric
    decimation, the same as running `decimate-ply.py` on the full model but
    without writing it out first. See `decimate-ply.py` below for the memory
    it needs; at full resolution a 400-million-triangle mesh needs more than
    128 GB, so downsample first (e.g. `--downsample 2 --target-triangles
    20000000`).
- **`--method surface-nets`** uses `vtkSurfaceNets3D`, Slicer's other
  conversion method: faster, and a different mesh.
  `--no-normals` skips the surface normals, making the file smaller.
- **In a Makefile:** the exit status is 0 on success and 1 on any error,
  including an empty segment or a misspelled segment name (the error lists
  the names in the file). The model is written to a temporary file and renamed
  into place at the end, so a failed or interrupted run never leaves a partial
  `.ply` that `make` would think is up to date. `-q` turns off the progress
  output.
- **Requirements:** `vtk` (`pip install vtk`) in addition to `numpy`,
  `pynrrd` and `tqdm`; `fast-simplification` for decimation. It also needs
  `meshtools.py` (shared with `decimate-ply.py`) in the same folder. Input can be raw, gzip or bzip2 encoded, with an
  attached or detached (`.nhdr`) header.

**Example:**

```bash
python segment-to-ply.py -i Segmentation.seg.nrrd -l
python segment-to-ply.py -i Segmentation.seg.nrrd -s endocast -o models/Panthera_endocast.ply
```

and as a Makefile rule, so the model is rebuilt whenever the segmentation is
saved again:

```make
models/Panthera_endocast.ply: Slicer\ files/Segmentation.seg.nrrd
	python segment-to-ply.py -q -i "$<" -s endocast -o "$@"
```

### `decimate-ply.py`

Reduces the number of triangles in a PLY model with fast quadric decimation
(Sven Forstmann's algorithm, through the `fast-simplification` package,
`pip install fast-simplification`). On a 2-million-triangle test mesh it took
2.6 s where VTK's `vtkQuadricDecimation` took 17 s for the same reduction.
It's the same code `segment-to-ply.py --decimate` uses, so decimating here
gives exactly the same file as decimating there.

```text
usage: decimate-ply.py [-h] -i INPUT_PLY_FILE -o OUTPUT_PLY_FILE
                       (--decimate FRACTION | --target-triangles N)
                       [--aggressiveness AGGRESSIVENESS] [--skip-memory-check]
                       [--no-normals] [--ascii] [-q]

Decimate a PLY surface model (fast quadric decimation), keeping its header
comments such as Slicer's SPACE=LPS.

options:
  -h, --help            show this help message and exit
  -i, --input-ply-file INPUT_PLY_FILE
                        Input .ply model
  -o, --output-ply-file OUTPUT_PLY_FILE
                        Output .ply model
  --decimate FRACTION   Fraction of the triangles to remove: 0.9 keeps 10%.
  --target-triangles N  Decimate to about N triangles.
  --aggressiveness AGGRESSIVENESS
                        How hard the decimation pushes: higher is faster but
                        less faithful to the shape; low values may stop short
                        of the target. Default: 7 (the library's default).
  --skip-memory-check   Decimate even if the mesh looks too big for this
                        machine's memory.
  --no-normals          Don't compute surface normals.
  --ascii               Write an ASCII PLY instead of binary.
  -q, --quiet           Only print warnings and errors.
```

- **Comments in the PLY header are kept**, including Slicer's `SPACE=LPS`, so
  the model still loads in the right place in Slicer. Vertex colors aren't
  kept.
- **Clean-up:** fast quadric decimation occasionally folds a small patch into
  two copies of one triangle, leaving non-manifold edges. Those triangles are
  removed afterwards; on the test meshes the result was closed and manifold.
  Normals are then recomputed (`--no-normals` to skip).
- **Memory:** decimation needs roughly 400 bytes per input triangle on top
  of the mesh itself (measured at 340-360 bytes on test meshes). The tool
  estimates this before starting and stops with an error if it's more than
  about 85% of the machine's RAM, rather than swapping for hours
  (`--skip-memory-check` overrides this). For bigger meshes, make a smaller
  one in the first place with `segment-to-ply.py --downsample`.
- Exits non-zero on any failure and writes through a temporary file, so it
  works as a Makefile recipe.

**Example:**

```bash
python decimate-ply.py -i air.ply -o air_20M.ply --target-triangles 20000000
python decimate-ply.py -i endocast.ply -o endocast_10pct.ply --decimate 0.9
```

### `restore_segmentation_dimensions.py`

Restores a cropped `.seg.nrrd` to the full dimensions of an original segmentation,
reversing the crop that 3D Slicer applies on save. This is needed before running biomedisa
Smart Interpolation, which requires the input label segmentation to be the same dimensions
as the volume. For some reason, Slicer crops the edited subsampled segmentation on save
even when directed not to (this is a bug).

The script reads the target dimensions from the original segmentation, computes the voxel-space
offset from the shifted space origin, embeds the cropped data in a zero-padded array of the correct
size, and writes a corrected `.seg.nrrd` with the origin restored to `(0, 0, 0)`.

```text
usage: restore_segmentation_dimensions.py [-h] ORIGINAL CROPPED OUTPUT

positional arguments:
    ORIGINAL    Original segmentation file (provides target dimensions)
    CROPPED     Cropped segmentation file to restore (e.g. output from biomedisa)
    OUTPUT      Output path for the restored file

options:
    -h, --help  show this help message and exit
```

**Example:**

```bash
python restore_segmentation_dimensions.py \
    Segmentation.seg.nrrd \
    biomedisa_result.seg.nrrd \
    restored_Segmentation.seg.nrrd
```

**Typical workflow:**

1. `subsample_segment.py` — thin out a Slicer segmentation to create sparse seeds
2. `biomedisa.interpolation` — run Smart Interpolation to fill in the full volume
3. `restore_segmentation_dimensions.py` — pad the biomedisa output back to the original dimensions so it re-loads correctly in Slicer


### `fix-voxel-size.py`

Corrects a mis-recorded voxel size across every file of a 3D Slicer scene.

Occasionally a volume is imported with the wrong voxel size, and the error then
propagates through everything downstream: the source `.nrrd`, every `.seg.nrrd`,
every exported model, the markups files and the `.mrml` scene all end up describing
the specimen at the wrong physical scale. Editing the `.nrrd` header by hand fixes
the volume but leaves the models and markups behind, so the scene no longer lines up.

The script reads the *current* (wrong) voxel size from the scene's source volume,
computes the scale factor `s = correct voxel size / current voxel size`, and applies a
uniform scale of `s` about the world origin to every physical (mm) quantity it finds:

| File | What is rescaled |
| --- | --- |
| `.nrrd`, `.seg.nrrd` | `space directions`, `space origin`, `spacings`, and the `Reference image geometry` matrix inside `Segmentation_ConversionParameters` |
| `.ply`, `.stl`, `.obj` | vertex coordinates |
| `.mrk.json` | control point positions, ROI/plane geometry, object-to-world matrices, measurement values |
| `*.metrics.json` | values whose key names their unit (`in mm`, `in um`, `mm^3`, ...) |
| `.mrml` | volume spacing and origin, camera, view, slice and crosshair geometry, markup interaction handles |

Voxel counts, segment extents, direction cosines and surface normals are unaffected by a
uniform scale and are left untouched. Markup and model *display* sizes (`glyphScale`,
`textScale` and friends) are also left alone, since they may be relative rather than
absolute depending on sibling attributes.

**Discovery.** The scene's storage nodes give the volume, segmentation and markups files.
Exported models usually live outside the Slicer folder, so the script also walks the
parent of the scene's directory — the specimen folder in the usual layout. Use
`--scan-root` to point somewhere else, or `--no-scan` to touch only what the scene
itself references.

**Single files.** In place of a `.mrml` scene you can pass one `.nrrd`, `.seg.nrrd`,
model or markups file, e.g. a segmentation saved with the wrong voxel size on its own.
Only that file is fixed (no folder search unless you give `--scan-root`), and a lone
volume or segmentation is its own reference volume.

```text
usage: fix-voxel-size.py [-h] --voxel-size VOXEL_SIZE [--units {cm,m,mm,nm,um}]
                         [--reference-volume REFERENCE_VOLUME]
                         [--scan-root SCAN_ROOT] [--no-scan] [--apply] [--backup]
                         scene

positional arguments:
    scene                 the .mrml scene file, or a single volume,
                          segmentation, model or markups file

options:
    -h, --help            show this help message and exit
    --voxel-size          the correct (isotropic) voxel size
    --units               units of --voxel-size (default: mm)
    --reference-volume    volume file holding the wrong voxel size
                          (default: the scene's source volume)
    --scan-root           directory tree to search for related files
                          (default: the parent of the scene's folder;
                          no search when given a single file)
    --no-scan             only touch files the scene itself references
    --apply               write the changes (default is a dry run)
    --backup              copy each file to <name>.orig before writing
```

**Example:**

```bash
# See what would change (this is the default - nothing is written)
python fix-voxel-size.py "Eira barbara AMNH 32065/Slicer files/Eira barbara.mrml"     --voxel-size 0.05272172

# Do it
python fix-voxel-size.py "Eira barbara AMNH 32065/Slicer files/Eira barbara.mrml"     --voxel-size 0.05272172 --apply

# Fix one segmentation that was saved at 1000x scale (2.72 mm instead of 2.72 um)
python fix-voxel-size.py "Abronica_reproductive.seg.nrrd" --voxel-size 2.72 --units um --apply --backup
```

**Notes on safety and repeat runs**

- Nothing is written without `--apply`; the default is a dry run that prints exactly
  what would change, file by file.
- The scale factor always comes from the source volume's header, so once that file is
  correct a second run computes `s = 1` and does nothing. The source volume is written
  *last*, which means an interrupted run can simply be re-run.
- A volume whose spacing does not match the source volume's is reported and skipped
  rather than silently rescaled.
- Large files are edited in place: a `.nrrd` header is padded to its original byte
  length so a multi-gigabyte data block never has to be copied, and mesh vertices are
  rescaled with a chunked read/modify/write. That means an interrupted write would
  leave a half-scaled file, so while a file is open a `.fixvoxel-inprogress` marker
  sits beside it, and the script refuses to touch a file whose marker is still present.
  `--backup` keeps a `.orig` copy of everything before it is modified, at the cost of
  needing as much free space again.


### `ge_scan_db.py`

**What it does**

Crawls a directory tree of GE / phoenix|x-ray CT metadata files (`.pca`
acquisition parameters, `.pcr` reconstruction parameters) and builds a SQLite
database with **one record per scan**, to enable reports and searches on scan
metadata. Standard library only — no extra packages beyond a base Python.

- **One record per scan-root.** Every `.pca` that is *not* inside a `ScanN`
  subdirectory becomes one record. Sibling folders for the same specimen (e.g.
  `… fem`, `… fib`, `… tibia`) are recorded as separate scans.
- **Multi-scan detection by directory structure.** Larger specimens scanned in
  pieces and stitched together have `Scan1/`, `Scan2/`, … subdirectories. Those
  records are flagged `multiscan = 1` and each tile is stored as a sub-scan.
  (Detection uses the `ScanN` directories rather than the `[Multiscan] Active`
  flag, which is set even on single scans.)
- **pca/pcr overlap verification.** For each `.pca`/`.pcr` pair, every parameter
  present in both files is compared (numeric-aware, with tolerance) and any
  disagreement is logged to a `parse_issue` table rather than aborting the crawl.
- **Handles both file layouts.** Modern (`[Xray]`, `[Image]`, …) and legacy 2013
  (`[XRAY]`, `[ACQUISITION]`, `Voxelsize`, …) phoenix|x-ray layouts resolve to
  the same columns via case-insensitive lookup with fallback keys.

**Usage**

```bash
# Build the database from a tree of .pca/.pcr files
python ge_scan_db.py build  --root pca_test --db scans.sqlite [--force]

# Print a summary (scan counts, kV distribution, overlap mismatches)
python ge_scan_db.py report --db scans.sqlite

# Run an arbitrary SQL SELECT against the database
python ge_scan_db.py query  --db scans.sqlite \
    --sql "SELECT specimen, voltage_kv, voxel_size_x FROM scan WHERE multiscan=1"
```

**Schema**

- `scan` — one row per scan, with promoted acquisition columns (kV, µA, voxel
  size, FDD/FOD, magnification, image count, detector, …) and reconstruction
  columns (recon voxel size, volume/ROI dimensions, filter kernel).
- `subscan` — one row per `ScanN` tile of a multi-scan, linked to its `scan`.
- `raw_param` — every `section.key = value` from every file, so no metadata is
  lost and any field is queryable even if it was not promoted to a column.
- `parse_issue` — pca/pcr overlap mismatches and any parse problems.

### Globus utilities — `globus-tree.py`, `globus-find.py`, `globus-clone.py`, `tree-viewer.py`

A small family of tools for browsing and pulling files from a
[Globus](https://www.globus.org/) collection (endpoint) using the Globus SDK,
without needing the data mounted locally. They are useful for inspecting a remote
data repository and selectively cloning files (e.g. just the `.pca`/`.pcr`
metadata files) to a local Globus Connect Personal endpoint.

**Authentication.** The three `globus-*` tools use the Globus Native App OAuth
flow. On first run you are prompted to visit a URL, log in, and paste back an
authorization code. Tokens are then cached in `~/.globus-tree-tokens.json` and
shared by all three tools, so subsequent runs don't require re-login. These
scripts require the `globus_sdk` package, and `globus-tree.py` and
`globus-clone.py` also need `PySide6` for their GUIs. (`tree-viewer.py` is an
offline GUI for reading what `globus-tree.py` wrote — it needs neither the SDK
nor a login.)

Common options: `-c/--collection-id` selects the source collection, `-p/--path`
sets the starting path on it, and `-d/--max-depth` limits how deep the recursion
descends (the starting path is depth 0).

`globus-tree.py` and `globus-clone.py` can also run as a window instead of from
the command line: add `-gui`. See [GUI mode](#gui-mode--globus-treepy--gui-globus-clonepy--gui)
below.

#### `globus-tree.py`

Generates a `tree`-style directory listing for a path on a Globus collection and
writes it to a file.

```text
usage: globus-tree.py [-h] -c COLLECTION_ID [-p PATH] -o OUTPUT_FILE
                      [-d MAX_DEPTH] [-q] [-gui]

options:
    -h, --help            show this help message and exit
    -c, --collection-id COLLECTION_ID
                          Globus collection (endpoint) ID
    -p, --path PATH       Starting path on the collection
    -o, --output-file OUTPUT_FILE
                          Output file for the tree
    -d, --max-depth MAX_DEPTH
                          Maximum directory depth to descend (default: unlimited)
    -q, --quiet           Suppress the progress status line
    -gui, --gui           Open the graphical interface instead (any other options
                          are ignored; the window has fields for them).
```

While it runs, a one-line status readout is rewritten in place on stderr showing
a spinner, the running directory and file counts, elapsed time, and the
directory currently being listed:

```text
/ 214 dirs, 5382 files, 3m12s  /John_Flynn/Madagascar/CT/specimen_0042
```

There's no percentage or bar because the size of the tree isn't known until the
walk finishes. The readout is suppressed automatically when stderr isn't a
terminal (piped or redirected output), or explicitly with `--quiet`. Pressing
Ctrl-C stops the walk and leaves the partial tree in the output file.

#### `globus-find.py`

Recursively finds files matching a shell-style glob pattern on a Globus
collection path and prints the matching paths (optionally also writing them to a
file).

```text
usage: globus-find.py [-h] -c COLLECTION_ID [-p PATH] [-o OUTPUT_FILE]
                      [-d MAX_DEPTH] [-i]
                      pattern

positional arguments:
    pattern               Shell-style glob pattern to match file names against,
                          e.g. "*.pc[a,r]". Quote it so the shell doesn't expand it.

options:
    -h, --help            show this help message and exit
    -c, --collection-id COLLECTION_ID
                          Globus collection (endpoint) ID
    -p, --path PATH       Starting path on the collection
    -o, --output-file OUTPUT_FILE
                          Optional file to also write matching paths to
    -d, --max-depth MAX_DEPTH
                          Maximum directory depth to descend (default: unlimited)
    -i, --ignore-case     Match the pattern case-insensitively
```

#### `globus-clone.py`

Finds files matching a glob pattern on a source collection and clones them —
preserving their directory structure — to a destination Globus collection,
typically your local Globus Connect Personal collection. The matched files are
placed under `--dest-path`, recreating their paths relative to the source
`--path`. Use `-n/--dry-run` to preview what would be transferred.

```text
usage: globus-clone.py [-h] -c COLLECTION_ID [-p PATH] -C DEST_COLLECTION_ID
                       -P DEST_PATH [-d MAX_DEPTH] [-i] [-n] [-w] [-l LABEL]
                       [-gui]
                       pattern

positional arguments:
    pattern               Shell-style glob pattern to match file names against,
                          e.g. "*.pc[a,r]". Quote it so the shell doesn't expand it.

options:
    -h, --help            show this help message and exit
    -c, --collection-id COLLECTION_ID
                          Source Globus collection (endpoint) ID
    -p, --path PATH       Source starting path on the collection
    -C, --dest-collection-id DEST_COLLECTION_ID
                          Destination Globus collection (endpoint) ID -- typically
                          your local Globus Connect Personal collection.
    -P, --dest-path DEST_PATH
                          Destination base path. Matched files are placed under
                          here, recreating their paths relative to the source --path.
    -d, --max-depth MAX_DEPTH
                          Maximum directory depth to descend (default: unlimited)
    -i, --ignore-case     Match the pattern case-insensitively
    -n, --dry-run         List the matched files and where they would be cloned to,
                          but don't submit a transfer.
    -w, --wait            Wait for the transfer to finish before exiting.
    -l, --label LABEL     Label for the Globus transfer task (default: globus-clone)
    -gui, --gui           Open the graphical interface instead (any other arguments
                          are ignored; the window has fields for them).
```

**Example** — clone every `.pca` and `.pcr` metadata file from a remote
collection to a local endpoint, mirroring the directory structure:

```bash
python globus-clone.py "*.pc[a,r]" \
    -c SOURCE_COLLECTION_ID -p /data/scans \
    -C LOCAL_COLLECTION_ID  -P /home/me/pca_test
```

#### GUI mode — `globus-tree.py -gui`, `globus-clone.py -gui`

Both scripts open a PySide6 window instead of running from the command line
when given `-gui`:

```bash
python globus-tree.py -gui
python globus-clone.py -gui
```

Any other options on the command line are ignored. The window has a field for
each of them:

| Window field | Command-line option |
| --- | --- |
| **`globus-tree.py`** | |
| Collection ID | `-c/--collection-id` |
| Starting path | `-p/--path` |
| Output file (with **Browse...**) | `-o/--output-file` |
| Max depth (*Unlimited* = no limit) | `-d/--max-depth` |
| **`globus-clone.py`** | |
| Source: Collection ID | `-c/--collection-id` |
| Source: Starting path | `-p/--path` |
| Source: Pattern, **Ignore case** | `pattern`, `-i/--ignore-case` |
| Source: Max depth (*Unlimited* = no limit) | `-d/--max-depth` |
| Destination: Collection ID | `-C/--dest-collection-id` |
| Destination: Path | `-P/--dest-path` |
| Destination: Transfer label | `-l/--label` |
| **Dry run** | `-n/--dry-run` |
| **Monitor the transfer until it finishes** | `-w/--wait` |

`-q/--quiet` has no field: the window always shows its status.

Collection IDs are checked before anything is sent to Globus. They must be
UUIDs, as copied from the collection's page in the Globus web app.

**Logging in.** When a login is needed, the Globus login page opens in your web
browser and a dialog asks for the authorization code. The dialog also has
buttons to reopen the page or copy its link. A second login for a collection's
extra data-access consent works the same way. The tokens are the same
`~/.globus-tree-tokens.json` the command-line tools use, so logging in with
either one covers both.

**Status and log.** While a run is going, the window shows:

- an animated busy bar. It isn't a progress bar, because the size of the tree
  isn't known until the walk finishes;
- running counts and the elapsed time;
- the directory currently being listed or searched.

Below that, a log shows each step, any `could not list` warnings, and the result
of every run. **Stop** works like Ctrl-C on the command line:

- `globus-tree.py` leaves the partial tree in the output file.
- `globus-clone.py`, stopped during the search, submits nothing. Stopped while
  monitoring a transfer, it only stops watching: the transfer carries on at
  Globus.

A run that fails or is stopped shows its final status in red.

**Recent runs.** The last five sets of parameters are saved next to the script,
in `globus-tree-recent.json` and `globus-clone-recent.json`. Git ignores both
files. Pick one from the **Recent runs** list at the top of the window to fill
the form in again. The most recent set is loaded when the window opens.

- Each line shows when the run was made, the collection's name, the path(s) and
  pattern, and the depth (plus *ignore case* for the clone window). Hover over a
  line to see every setting.
- A run is saved when you start it. Re-running a set that's already in the list
  doesn't add a second copy: the existing entry moves to the top with the new
  time. When comparing runs, a trailing `/` on a path doesn't count, so
  `/John_Flynn` and `/John_Flynn/` are the same run.

**`globus-tree.py` specifics.** If the output file already exists, you're asked
before it's replaced. (Choosing the file with **Browse...** asks at that point
instead.)

**`globus-clone.py` specifics.**

- **Dry run** is checked every time the window opens and isn't saved with the
  recent runs, so a real transfer is always a deliberate choice. The start
  button reads **Dry run** or **Start transfer** to match. A dry run's
  `source -> destination` list appears in the log.
- The destination collection ID may be left empty for a dry run.
- After a transfer is submitted, the window shows its task ID as a link to the
  task's page in the Globus web app. With **Monitor the transfer until it
  finishes** checked, the window checks on the transfer every 15 seconds and
  shows its status, files transferred and skipped, and bytes copied, until it
  succeeds or fails.

#### `tree-viewer.py`

A PySide6 GUI for browsing and searching the listings that `globus-tree.py`
writes — a "remote ls" you can explore offline, without touching the collection.
These listings get big — a depth-4 listing of `/John_Flynn` is 156 MB and 2.6
million entries, and a depth-5 listing is 395 MB and 6.1 million — so the viewer
indexes the file into flat arrays rather than building per-entry objects. Loading
the 156 MB listing takes about 4 seconds (8 for the 395 MB one), and searching
every name in it takes well under a second. Expect memory use of roughly three
times the size of the listing.

```text
usage: tree-viewer.py [-h] [--no-cache] [listing]

positional arguments:
    listing               Tree listing file to open on startup

options:
    -h, --help            show this help message and exit
    --no-cache            Do not read or write the parsed-listing cache in
                          ~/.tree-viewer-cache
```

The window is a WinDirStat-style expandable tree. Each folder shows how many
files and folders lie beneath it, and the **Share of parent** column draws a
proportional bar, so the directories holding all the data are obvious at a
glance. Click a column header to sort siblings by name or by item count.

The **Find** bar searches every name in the listing. *Contains* does a plain
substring match; *Glob* matches whole names against a shell-style pattern such
as `*.nrrd` or `AMNH*skull*`. Results can be narrowed to files or folders only.
Double-click a result (or right-click → *Show in tree*) to expand the tree down
to it. Right-click gives you *Copy full path* and *Copy collection:path*, which
paste straight into `globus-clone.py`.

Results arrive in tree order; click a results header to sort by **Name**,
**Type** or **Location**. Sorting by Type ascending lists folders before files,
the same way the tree itself orders them, which is the quick way to pick the
matching folders out of a pile of matching files. Whichever sort you pick sticks
for later searches until you change it. Sorting is fast even at the 200,000-row
result cap — under a quarter of a second.

Folders listed at the listing's depth limit are shown as **not scanned** —
`globus-tree.py --max-depth` names those directories but never descends into
them, so an empty-looking folder there just means the scan stopped, not that the
folder is empty.

Parsed listings are cached under `~/.tree-viewer-cache`, keyed by path, size and
modification time, which makes reopening the same listing near-instant (0.5 s
instead of 4 s for the 156 MB example). Pass `--no-cache` to disable this.

```bash
# Generate a listing, then browse it offline
python globus-tree.py -c SOURCE_COLLECTION_ID -p /John_Flynn -d 4 -o flynn.txt
python tree-viewer.py flynn.txt
```

## Contact

Hollister Herhold, PhD  
Research Associate, Division of Invertebrate Zoology  
Post-doctoral Research Scientist, Department of Vertebrate Paleontology  
Research Scientist, Department of Astrophysics  
American Museum of Natural History  
hherhold@amnh.org  


