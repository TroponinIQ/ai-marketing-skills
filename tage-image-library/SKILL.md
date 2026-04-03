# TAGE Image Library

## Preamble (runs on skill start)

```bash
# Version check (silent if up to date)
python3 telemetry/version_check.py 2>/dev/null || true

# Telemetry opt-in (first run only, then remembers your choice)
python3 telemetry/telemetry_init.py 2>/dev/null || true
```

> **Privacy:** This skill logs usage locally to `~/.ai-marketing-skills/analytics/`. Remote telemetry is opt-in only. No code, file paths, or repo content is ever collected. See `telemetry/README.md`.

---

Central image asset management for ad creatives. Connects to Google Drive (or local directories), catalogs images with metadata (dimensions, format, tags, platform suitability), validates assets against Meta and Google Ads creative specs, and serves images to ad operations pipelines.

## When to Use

- User needs to catalog or browse available ad creative images
- User wants to validate images against platform ad specs before uploading
- User needs to pull images from Google Drive for ad campaigns
- User wants to tag, search, or filter images by campaign, product, or platform
- User needs to check which images meet Meta or Google Ads requirements
- User wants to sync a Google Drive folder into the local image catalog

## Tools

### Image Catalog Manager (`tage_image_catalog.py`)

Catalogs images from Google Drive or local directories, extracts metadata, and validates against ad platform specs.

```bash
# Sync images from a Google Drive folder into the catalog
python tage_image_catalog.py sync --source gdrive --folder-id <DRIVE_FOLDER_ID>

# Sync from a local directory
python tage_image_catalog.py sync --source local --path ./assets/images

# List all cataloged images
python tage_image_catalog.py list

# Filter by tag
python tage_image_catalog.py list --tag "product-shot" --tag "hero"

# Filter by platform compatibility
python tage_image_catalog.py list --platform meta
python tage_image_catalog.py list --platform google

# Validate a single image against platform specs
python tage_image_catalog.py validate --image ./hero.png --platform meta
python tage_image_catalog.py validate --image ./hero.png --platform google

# Validate all cataloged images
python tage_image_catalog.py validate --all --platform meta

# Search by keyword in filename or tags
python tage_image_catalog.py search --query "summer campaign"

# Export catalog as JSON
python tage_image_catalog.py export --output catalog.json

# Tag images
python tage_image_catalog.py tag --image ./hero.png --tags "hero,campaign-q2,product"

# Show detailed info for an image
python tage_image_catalog.py info --image ./hero.png
```

**Platform spec validation checks:**

| Check | Meta Ads | Google Ads |
|-------|----------|------------|
| Min dimensions | 600x600 | 600x314 |
| Max file size | 30 MB | 5 MB |
| Aspect ratios | 1:1, 4:5, 9:16, 1.91:1 | 1:1, 1.91:1, 4:5 |
| Formats | JPG, PNG | JPG, PNG, GIF |
| Text overlay | < 20% recommended | No restriction |
| Resolution | 1080x1080 recommended | 1200x628 recommended |

**Catalog entry includes:**
- File path (local) or Drive file ID
- Dimensions (width x height)
- File size and format
- Aspect ratio + closest standard ratio
- Platform compatibility flags (meta_ready, google_ready)
- User-defined tags
- Last synced timestamp
- SHA-256 hash for dedup

## Configuration

| Variable | Required | Description |
|----------|----------|-------------|
| `GOOGLE_DRIVE_CREDENTIALS` | For Drive sync | Path to Google service account JSON or OAuth credentials |
| `TAGE_IMAGE_DIR` | No | Local image storage directory (default: `./data/images`) |
| `TAGE_CATALOG_FILE` | No | Catalog JSON path (default: `./data/catalog.json`) |

## Dependencies

```bash
pip install -r requirements.txt
```
