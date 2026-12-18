# star-tiles

Render the night sky from the [Hipparcos](https://www.cosmos.esa.int/web/hipparcos) star catalog as a pyramid of transparent PNG tiles, ready to project onto a sky dome, planetarium, or flight-sim background.

Each tile covers a fixed square of sky in equatorial coordinates (right ascension and declination). Stars are drawn as white dots whose area follows their brightness, on a transparent background so the tiles can be layered over other imagery. Every zoom level also gets a `manifest.json` that says exactly which patch of sky each tile covers.

## Quick start

You need Python 3.10 or newer.

```powershell
pip install -r requirements.txt
```

Download the Hipparcos main catalog (about 53 MB) from CDS, catalog I/239, and save it as `hip_main.dat` next to the script:

```powershell
curl.exe -o hip_main.dat https://cdsarc.cds.unistra.fr/ftp/cats/I/239/hip_main.dat
```

Then render the tiles:

```powershell
python make_star_tiles.py
```

Tiles are written to `star_tiles_radec/`. The first run parses the catalog and caches it in `cache/` so later runs start almost instantly.

## Output

```
star_tiles_radec/
    30-00/
        manifest.json
        ra0000_dec0000.png
        ra0000_dec0001.png
        ...
    20-00/
    18-00/
    15-00/
```

- **Level folders** are named for the tile width as `DD-MM` (degrees-arcminutes). `30-00` is 30°, `00-45` is 45′.
- **Tile files** are named `ra{column}_dec{row}.png`. Column 0 starts at RA 0°, and row 0 starts at Dec −90° (the south celestial pole).
- **Inside a tile**, RA increases left to right and Dec increases bottom to top. The top-left pixel is (RA start, Dec end).
- **Empty tiles are skipped.** If a file is missing, there are no catalog stars in that patch.
- **Images** are 1024 × 1024 pixels by default.

Each `manifest.json` looks like this:

```json
{
  "coordinate_system": "equatorial RA/Dec",
  "ra_units": "degrees",
  "dec_units": "degrees",
  "tile_width_deg": 30,
  "image_pixels": 1024,
  "transparent_background": true,
  "tiles": [
    {
      "file": "ra0000_dec0000.png",
      "ra_index": 0,
      "dec_index": 0,
      "ra_start_deg": 0.0,
      "ra_end_deg": 30.0,
      "dec_start_deg": -90.0,
      "dec_end_deg": -60.0,
      "star_count": 666
    }
  ]
}
```

## Configuration

All settings are constants at the top of `make_star_tiles.py`:

| Setting | What it does |
| --- | --- |
| `TILE_LEVELS` | Which zoom levels to render, as `(folder name, width in degrees)`. |
| `TILE_LEVELS_OLD` | The full pyramid from 30° down to 30′, kept for reference. Copy levels into `TILE_LEVELS` to render them. |
| `TILE_PIXELS` | Width and height of each PNG. |
| `TRANSPARENT_BACKGROUND` | `True` for transparent tiles, `False` for stars on black. |
| `BASE_MARKER_AREA`, `REFERENCE_MAGNITUDE` | Star size at a reference magnitude. Raise the area for bigger stars overall. |
| `MIN_MARKER_AREA`, `MAX_MARKER_AREA` | Clamp star sizes so faint stars stay visible and the brightest stay reasonable. |
| `CACHE_SECONDS` | How long the parsed-catalog cache is reused. |

The fine levels get large fast. Rendering every level in `TILE_LEVELS_OLD` produces about 250,000 PNGs and more than 1 GB of output, and the 30′ level alone is about 94,000 files.

## Things to know

These come from a review of the code and are worth keeping in mind when you use the tiles:

- **Plate carrée mapping.** Tiles are a straight RA/Dec grid, not a true projection. Near the celestial poles the RA direction is stretched (a degree of RA covers less sky as declination rises), so constellations near the poles look wider than they are. Draping the tiles on a sphere by their RA/Dec bounds undoes this.
- **Sky orientation.** RA increases to the right inside each tile. On the real sky, seen from the ground looking up, RA increases to the east, which is to the left when you face south. If your viewer shows the sky from inside a dome, you may need to flip tiles horizontally.
- **Edge clipping.** A star sitting right on a tile boundary is drawn only in the tile that contains its center, so its dot can be cut off at the edge. At high zoom this can show as a faint seam.
- **Catalog epoch.** Hipparcos positions are for epoch J1991.25 and the script does not apply proper motion. That is well below a pixel for nearly every star at these tile sizes.
- **Runtime at fine levels.** Each tile scans the whole star list, so render time grows with tiles × stars. The coarse levels are quick; the 30′ and 45′ levels take a long time. Sorting stars by tile index once per level would speed this up a lot if it becomes a problem.

## Data credit

Star data is from the Hipparcos main catalog: ESA, 1997, *The Hipparcos and Tycho Catalogues*, ESA SP-1200, distributed by CDS Strasbourg as catalog [I/239](https://cdsarc.cds.unistra.fr/viz-bin/cat/I/239). Catalog parsing uses [Skyfield](https://rhodesmill.org/skyfield/).

## Manifesto

This project is part of a larger set of free, privacy-respecting tools. Read why I build them at [bradploeger.com/manifesto](https://bradploeger.com/manifesto/).

## License

[MIT](LICENSE) © 2026 Brad Ploeger
