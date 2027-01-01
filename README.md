# SpriteGate CI

**Make sprite-sheet quality measurable before game assets enter your build.**

SpriteGate is a small, local Python CLI and library for 2D game teams and coding agents. Define an acceptance contract for a regular-grid PNG sheet, then fail CI on unexpected empty frames, border clipping risk, repeated frames, and pose-alignment drift. It complements sprite generators and visual editors rather than trying to replace them.

![Original synthetic robot sprite sheet](demo_pass.png)

## Quick start

Python 3.10+ and Pillow are required. From the repository directory:

```sh
python -m pip install .
spritegate demo_pass.png demo_contract.json
spritegate demo_fail.png demo_contract.json --format junit
```

The bundled examples are synthetic original robot sprites. The first command returns exit code 0; the second deliberately returns 1. You can also run `python spritegate.py` instead of installing the CLI after installing Pillow.

![Deliberately defective sample](demo_fail.png)

The defective sample has an elevated baseline, a shifted sprite touching the frame border, and an empty frame. Try the CLI to identify affected indices.

## Contract

Create a JSON file:

```json
{
  "cell_width": 32,
  "cell_height": 32,
  "columns": 4,
  "rows": 1,
  "padding": 2,
  "alpha_threshold": 32,
  "min_coverage": 0.05,
  "max_coverage": 0.7,
  "max_baseline_shift": 2,
  "max_center_shift": 3,
  "clips": [{"name": "walk", "frames": [0, 1, 2, 3]}]
}
```

Indices are zero-based in row-major order. Grid dimensions are required; other fields have defaults. Clips must cover each active frame once, without overlap. By default each occupied row is a clip.

| Check | What it detects |
| --- | --- |
| SHEET_SIZE | Sheet dimensions differ from the declared grid |
| EMPTY_FRAME | Active frame is empty above the alpha threshold |
| IGNORED_NOT_EMPTY | Unused grid cell still contains visible pixels |
| MARGIN | Visible bounds enter the configured transparent border |
| COVERAGE | Visible alpha area outside the declared ratio range |
| BASELINE_DRIFT | Bottom visible pixel deviates from clip median |
| CENTER_DRIFT | Horizontal bounding-box center deviates from clip median |
| DUPLICATE_FRAME | Identical normalized RGBA bytes within a clip |

All findings fail the check. To allow unused cells, list their indices in `ignore_frames` and leave them out of clips. To allow intentional exact holds, list permitted pair(s) in `allow_duplicate_pairs`, e.g. `[[0, 2]]`. For each repeated frame, every identical pair must be explicitly allowed.

The alpha threshold ranges 1–255 (default 1); below-threshold pixels are treated as transparent, including hidden RGB. Default padding 1px, coverage 0.001–0.98, maximum baseline difference 2px, center difference 4px. The baseline and center metrics are computed per clip against its median, not adjacent frames. These are measurable heuristics, not semantics: a jump or attack may legitimately shift the silhouette. Set bounds appropriate to the clip or separate different animations.

## CI / agent workflow

```sh
python -m pip install .
spritegate assets/walk.png assets/walk-contract.json --format junit --output sprite-report.xml
```

Exit codes:
- **0**: passed all checks
- **1**: valid input, one or more contract violations
- **2**: invalid input, malformed contract, unsupported image, or I/O failure

Default JSON includes ordered findings, frame bounds, coverage, baseline, twice-center coordinate (integer precision for half-pixel centers), and SHA-256 hashes of normalized visible tile bytes. JUnit provides a standard CI-readable result. `--output` will not overwrite an existing file. Use unique output names or shell redirection if replacement is explicitly intended.

Sample reports are checked into this repository: [pass JSON](demo_pass_report.json), [fail JSON](demo_fail_report.json), and [JUnit failure](demo_fail_report.xml). They can be regenerated using the commands above. `python make_demo.py` recreates the two sample PNGs in place.

### GitHub Actions example

A project that installs SpriteGate from this repository can add a workflow step:

```yaml
- name: Sprite quality gate
  run: |
    python -m pip install "git+https://github.com/Javapixel/spritegate-ci.git"
    spritegate assets/walk.png assets/walk-contract.json --format junit --output sprite-report.xml
```

Pin a reviewed release/commit when using in production. The tool does not need a model, API key, or network connection after its dependency is installed.

## Scope and limitations

- Supports a single PNG with a **uniform rectangular grid**, not irregular texture atlases, extrusion or animated PNGs.
- Does not create, retouch, crop or upload source artwork. Processing is local and read-only.
- Tests pixels, not artistic quality, hitboxes, animation intent, legal ownership, or exact pose anatomy.
- Maximum 16 million pixels, 1,000 cells and 1 MB JSON contract.
- This is an initial developer preview, not an independently audited production security system. Reports expose geometry and hashes; review before sharing confidential asset reports.

## Development

```sh
python -m pip install .
python -m unittest -v
```

The included regression tests cover known-good and defective sheets, malformed inputs, alpha threshold behavior, duplicate allowances, clipping, clip isolation, report output, and CLI exit codes.

Contributions welcome: real reproducible **synthetic or share-authorized** fixtures, configurable baseline checks, CI integrations, and bug reports.

MIT license. No telemetry. No paid services. Original implementation; not affiliated with sprite generators or game engines.
