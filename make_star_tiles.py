"""Render the Hipparcos star catalog as a pyramid of transparent PNG tiles.

The sky is cut into a regular grid in equatorial coordinates (right ascension
and declination, both in degrees). For each zoom level in TILE_LEVELS, every
grid cell that contains at least one star is drawn as a square PNG with white
star dots sized by brightness, and a manifest.json describes the tiles in that
level so a viewer, planetarium or flight sim can place them on the sky.

Output layout:

    star_tiles_radec/
        30-00/                   one folder per tile width ("DD-MM", degrees-arcminutes)
            manifest.json        tile bounds and star counts for this level
            ra0000_dec0003.png   tile at RA column 0, Dec row 3
            ...

Tiles use a simple plate carree (equirectangular) mapping: RA runs left to
right and Dec runs bottom to top inside each tile. See the README for the
known trade-offs of that choice.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import matplotlib
# Pick the non-interactive backend before pyplot is imported.
matplotlib.use("Agg")  # Save PNGs without opening plot windows.

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from skyfield.data import hipparcos


# --------------------------- Settings ---------------------------

# All paths are relative to this script, so it can be run from any folder.
SCRIPT_DIR = Path(__file__).resolve().parent
# The raw Hipparcos main catalog (ESA 1997, CDS catalog I/239), about 53 MB.
HIPPARCOS_FILE = SCRIPT_DIR / "hip_main.dat"
CACHE_DIR = SCRIPT_DIR / "cache"
STAR_CACHE_FILE = CACHE_DIR / "hip_main_dataframe.pkl"
OUTPUT_DIR = SCRIPT_DIR / "star_tiles_radec"

# How long the parsed catalog pickle is reused before it is rebuilt
# (about two hours). Parsing hip_main.dat takes a few seconds; reading the
# pickle is nearly instant.
CACHE_SECONDS = 7_500

# Each level is (folder name, tile width in degrees). The folder name is the
# width written as "DD-MM" (degrees-arcminutes), so "00-45" is 45 arcminutes.
# Every width here divides 180 evenly, so tiles stay square except where the
# RA/Dec range ends.
#
# TILE_LEVELS_OLD is the full pyramid down to 30 arcminutes. It is kept for
# reference and is not used; copy levels into TILE_LEVELS to render them.
# The fine levels produce a very large number of files (the 30 arcminute
# level alone is about 94,000 PNGs).
TILE_LEVELS_OLD = [
    ("30-00", 30),
    ("20-00", 20),
    ("18-00", 18),
    ("15-00", 15),
    ("12-00", 12),
    ("10-00", 10),
    ("06-00", 6.0),
    ("05-00", 5.0),
    ("04-00", 4.0),
    ("03-00", 3.0),
    ("02-00", 2.0),
    ("01-00", 1.0),
    ("00-45", 45.0 / 60.0),
    ("00-30", 30.0 / 60.0)
]

# The levels that are actually rendered.
TILE_LEVELS = [
    ("30-00", 30),
    ("20-00", 20),
    ("18-00", 18),
    ("15-00", 15),
]

# PNG rendering settings. Each tile is TILE_PIXELS x TILE_PIXELS.
TILE_PIXELS = 1024
# True: stars on a transparent background, for overlaying on other imagery.
# False: stars on solid black.
TRANSPARENT_BACKGROUND = True

# Marker area is scaled from magnitude. Lower magnitude means brighter.
# Adjust these if you want brighter/larger or dimmer/smaller stars.
# Areas are matplotlib scatter sizes, in points squared.
#   BASE_MARKER_AREA     area of a star at REFERENCE_MAGNITUDE
#   REFERENCE_MAGNITUDE  magnitude that gets exactly BASE_MARKER_AREA
#   MIN/MAX_MARKER_AREA  clamp so faint stars stay visible and bright stars
#                        (Sirius is about -1.4) do not become huge discs
BASE_MARKER_AREA = 8.0
REFERENCE_MAGNITUDE = 8.0
MIN_MARKER_AREA = 0.1
MAX_MARKER_AREA = 100.0


# --------------------------- Catalog loading ---------------------------

def cache_is_fresh(path: Path) -> bool:
    """Return True if the file exists and is younger than CACHE_SECONDS."""
    if not path.is_file():
        return False
    age_seconds = time.time() - path.stat().st_mtime
    return age_seconds < CACHE_SECONDS


def load_star_catalog() -> pd.DataFrame:
    """Load the Hipparcos catalog as a DataFrame, using a pickle cache.

    The cache is used only if it is fresh and hip_main.dat has not been
    modified since the cache was written. Otherwise the catalog is parsed
    with Skyfield and the cache is rewritten. Skyfield's dataframe has
    ra_degrees, dec_degrees and magnitude columns, indexed by HIP number.
    """
    if not HIPPARCOS_FILE.is_file():
        raise FileNotFoundError(
            f"Could not find the Hipparcos catalog:\n{HIPPARCOS_FILE}\n"
            "Place hip_main.dat beside this script."
        )

    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    catalog_is_newer = (
        STAR_CACHE_FILE.is_file()
        and HIPPARCOS_FILE.stat().st_mtime > STAR_CACHE_FILE.stat().st_mtime
    )

    if cache_is_fresh(STAR_CACHE_FILE) and not catalog_is_newer:
        try:
            print(f"Using cached catalog: {STAR_CACHE_FILE}")
            return pd.read_pickle(STAR_CACHE_FILE)
        except Exception as exc:
            # A corrupt or incompatible pickle (for example from another
            # pandas version) is not fatal: fall through and reparse.
            print(f"Could not read star cache ({exc}); rebuilding it.")

    print(f"Loading catalog: {HIPPARCOS_FILE}")
    with HIPPARCOS_FILE.open("rb") as catalog_file:
        dataframe = hipparcos.load_dataframe(catalog_file)

    dataframe.to_pickle(STAR_CACHE_FILE)
    print(f"Cached parsed catalog: {STAR_CACHE_FILE}")
    return dataframe


# --------------------------- Tile generation ---------------------------

def get_valid_star_arrays(dataframe: pd.DataFrame):
    """Return (ra, dec, magnitude) NumPy arrays for stars with usable data.

    A handful of Hipparcos entries have no position or no magnitude; those
    come through as NaN and are dropped here, along with anything outside
    the valid RA/Dec range.
    """
    required = {"ra_degrees", "dec_degrees", "magnitude"}
    missing = required.difference(dataframe.columns)

    if missing:
        raise ValueError(
            "Catalog is missing required columns: "
            + ", ".join(sorted(missing))
        )

    ra = pd.to_numeric(dataframe["ra_degrees"], errors="coerce").to_numpy(
        dtype=float
    )
    dec = pd.to_numeric(dataframe["dec_degrees"], errors="coerce").to_numpy(
        dtype=float
    )
    magnitude = pd.to_numeric(dataframe["magnitude"], errors="coerce").to_numpy(
        dtype=float
    )

    valid = (
        np.isfinite(ra)
        & np.isfinite(dec)
        & np.isfinite(magnitude)
        & (ra >= 0.0)
        & (ra < 360.0)
        & (dec >= -90.0)
        & (dec <= 90.0)
    )

    return ra[valid], dec[valid], magnitude[valid]


def marker_areas_from_magnitude(magnitudes: np.ndarray) -> np.ndarray:
    """Convert visual magnitudes to scatter marker areas.

    Marker area is proportional to the star's relative flux, so a star one
    magnitude brighter gets about 2.5 times the area.
    """
    # Relative flux: a difference of 5 magnitudes corresponds to a factor of 100.
    areas = BASE_MARKER_AREA * 10.0 ** (
        -0.4 * (magnitudes - REFERENCE_MAGNITUDE)
    )
    return np.clip(areas, MIN_MARKER_AREA, MAX_MARKER_AREA)


def save_tiles(dataframe: pd.DataFrame) -> None:
    """Render every occupied tile at every level in TILE_LEVELS.

    Empty tiles are skipped, so a viewer should treat a missing file as
    "no stars here". Each level folder gets a manifest.json listing the
    tiles that were written.
    """
    ra, dec, magnitude = get_valid_star_arrays(dataframe)

    if len(ra) == 0:
        print("No valid catalog stars found.")
        return

    marker_areas = marker_areas_from_magnitude(magnitude)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    for level_name, tile_width in TILE_LEVELS:
        level_dir = OUTPUT_DIR / level_name
        level_dir.mkdir(parents=True, exist_ok=True)

        # RA tiles begin at 0 degrees. Dec tiles begin at -90 degrees.
        ra_indices = np.floor(ra / tile_width).astype(np.int64)
        dec_indices = np.floor((dec + 90.0) / tile_width).astype(np.int64)

        # Keep RA=360° and Dec=+90° boundary cases inside the last tile.
        max_ra_index = int(np.ceil(360.0 / tile_width)) - 1
        max_dec_index = int(np.ceil(180.0 / tile_width)) - 1
        ra_indices = np.clip(ra_indices, 0, max_ra_index)
        dec_indices = np.clip(dec_indices, 0, max_dec_index)

        # Only render grid cells that actually contain stars.
        # Note: each tile below scans every star with a boolean mask, so
        # runtime grows with (tiles x stars). That is fine for the coarse
        # levels but slow for the fine ones in TILE_LEVELS_OLD.
        tile_indices = np.column_stack((ra_indices, dec_indices))
        occupied_tiles = np.unique(tile_indices, axis=0)

        manifest_tiles = []

        for ra_index, dec_index in occupied_tiles:
            in_tile = (
                (ra_indices == ra_index)
                & (dec_indices == dec_index)
            )

            # Sky bounds of this tile in degrees.
            ra_start = float(ra_index * tile_width)
            ra_end = min(ra_start + tile_width, 360.0)
            dec_start = float(dec_index * tile_width - 90.0)
            dec_end = min(dec_start + tile_width, 90.0)

            # Star coordinates relative to the lower-left of this tile.
            local_ra = ra[in_tile] - ra_start
            local_dec = dec[in_tile] - dec_start
            local_areas = marker_areas[in_tile]

            # figsize is in inches; at dpi=100 this gives TILE_PIXELS pixels.
            fig, ax = plt.subplots(
                figsize=(TILE_PIXELS / 100, TILE_PIXELS / 100),
                dpi=100,
            )

            if TRANSPARENT_BACKGROUND:
                fig.patch.set_alpha(0.0)
                ax.patch.set_alpha(0.0)
            else:
                fig.patch.set_facecolor("black")
                ax.set_facecolor("black")

            ax.scatter(
                local_ra,
                local_dec,
                s=local_areas,
                c="white",
                alpha=1.0,
                linewidths=0,
            )

            # Axes span exactly the tile, with no margins, ticks or frame,
            # so pixel (0, 0) is the tile's upper-left corner (RA start,
            # Dec end). Stars near an edge can be clipped at the boundary.
            ax.set_xlim(0.0, ra_end - ra_start)
            ax.set_ylim(0.0, dec_end - dec_start)
            ax.set_aspect("equal", adjustable="box")
            ax.set_axis_off()
            fig.subplots_adjust(left=0, right=1, bottom=0, top=1)

            # Zero-padded grid indices, so files sort in grid order.
            # dec index 0 is the row that starts at Dec -90 (south pole).
            filename = f"ra{ra_index:04d}_dec{dec_index:04d}.png"
            output_path = level_dir / filename

            fig.savefig(
                output_path,
                dpi=100,
                transparent=TRANSPARENT_BACKGROUND,
                facecolor="none" if TRANSPARENT_BACKGROUND else "black",
                edgecolor="none",
                pad_inches=0,
            )
            # Close each figure, or matplotlib keeps them all in memory.
            plt.close(fig)

            manifest_tiles.append({
                "file": filename,
                "ra_index": int(ra_index),
                "dec_index": int(dec_index),
                "ra_start_deg": ra_start,
                "ra_end_deg": ra_end,
                "dec_start_deg": dec_start,
                "dec_end_deg": dec_end,
                "star_count": int(np.count_nonzero(in_tile)),
            })

        manifest = {
            "coordinate_system": "equatorial RA/Dec",
            "ra_units": "degrees",
            "dec_units": "degrees",
            "tile_width_deg": tile_width,
            "image_pixels": TILE_PIXELS,
            "transparent_background": TRANSPARENT_BACKGROUND,
            "tiles": manifest_tiles,
        }

        (level_dir / "manifest.json").write_text(
            json.dumps(manifest, indent=2),
            encoding="utf-8",
        )

        print(
            f"{level_name}: saved {len(occupied_tiles)} occupied tiles "
            f"to {level_dir}"
        )

    print(f"\nFinished. Tile folders are in:\n{OUTPUT_DIR}")


def main() -> None:
    """Load the catalog and render all configured tile levels."""
    dataframe = load_star_catalog()
    save_tiles(dataframe)


if __name__ == "__main__":
    main()
