#!/usr/bin/env python3
"""
TAGE Image Library — Central image asset catalog for ad creatives.

Syncs images from Google Drive or local directories, extracts metadata
(dimensions, format, file size), validates against Meta and Google Ads
creative specs, and manages tags for easy filtering.

Usage:
    python tage_image_catalog.py sync --source gdrive --folder-id FOLDER_ID
    python tage_image_catalog.py sync --source local --path ./assets
    python tage_image_catalog.py list --platform meta --tag "hero"
    python tage_image_catalog.py validate --image hero.png --platform google
    python tage_image_catalog.py search --query "summer"
    python tage_image_catalog.py tag --image hero.png --tags "hero,q2"
    python tage_image_catalog.py export --output catalog.json
"""

import argparse
import hashlib
import json
import os
import shutil
import sys
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

try:
    from PIL import Image
except ImportError:
    Image = None

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

SCRIPT_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("TAGE_IMAGE_DIR", SCRIPT_DIR / "data" / "images"))
CATALOG_FILE = Path(os.environ.get("TAGE_CATALOG_FILE", SCRIPT_DIR / "data" / "catalog.json"))

SUPPORTED_FORMATS = {"jpg", "jpeg", "png", "gif", "webp"}

# Platform ad spec definitions
PLATFORM_SPECS = {
    "meta": {
        "min_width": 600,
        "min_height": 600,
        "max_file_size_mb": 30,
        "allowed_formats": {"jpg", "jpeg", "png"},
        "recommended_ratios": [
            {"name": "1:1", "ratio": 1.0, "tolerance": 0.02},
            {"name": "4:5", "ratio": 0.8, "tolerance": 0.02},
            {"name": "9:16", "ratio": 0.5625, "tolerance": 0.02},
            {"name": "1.91:1", "ratio": 1.91, "tolerance": 0.05},
        ],
        "recommended_dimensions": {"width": 1080, "height": 1080},
    },
    "google": {
        "min_width": 600,
        "min_height": 314,
        "max_file_size_mb": 5,
        "allowed_formats": {"jpg", "jpeg", "png", "gif"},
        "recommended_ratios": [
            {"name": "1:1", "ratio": 1.0, "tolerance": 0.02},
            {"name": "1.91:1", "ratio": 1.91, "tolerance": 0.05},
            {"name": "4:5", "ratio": 0.8, "tolerance": 0.02},
        ],
        "recommended_dimensions": {"width": 1200, "height": 628},
    },
}


# ---------------------------------------------------------------------------
# Data Classes
# ---------------------------------------------------------------------------

@dataclass
class ImageAsset:
    filename: str
    file_path: str
    width: int = 0
    height: int = 0
    file_size_bytes: int = 0
    format: str = ""
    aspect_ratio: float = 0.0
    closest_standard_ratio: str = ""
    sha256: str = ""
    tags: list = field(default_factory=list)
    meta_ready: bool = False
    google_ready: bool = False
    drive_file_id: str = ""
    synced_at: str = ""

    @property
    def file_size_mb(self) -> float:
        return self.file_size_bytes / (1024 * 1024)


# ---------------------------------------------------------------------------
# Catalog I/O
# ---------------------------------------------------------------------------

def load_catalog() -> list:
    """Load catalog from JSON file."""
    if not CATALOG_FILE.exists():
        return []
    try:
        with open(CATALOG_FILE, "r") as f:
            data = json.load(f)
        return data.get("images", [])
    except (json.JSONDecodeError, KeyError):
        return []


def save_catalog(images: list):
    """Save catalog to JSON file."""
    CATALOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "image_count": len(images),
        "images": images,
    }
    with open(CATALOG_FILE, "w") as f:
        json.dump(data, f, indent=2, default=str)


# ---------------------------------------------------------------------------
# Image Metadata Extraction
# ---------------------------------------------------------------------------

def compute_sha256(file_path: str) -> str:
    """Compute SHA-256 hash for deduplication."""
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def find_closest_ratio(aspect_ratio: float) -> str:
    """Find the closest standard aspect ratio name."""
    standard_ratios = [
        ("1:1", 1.0),
        ("4:5", 0.8),
        ("5:4", 1.25),
        ("9:16", 0.5625),
        ("16:9", 1.778),
        ("1.91:1", 1.91),
        ("3:2", 1.5),
        ("2:3", 0.667),
    ]
    closest_name = "custom"
    closest_diff = float("inf")
    for name, ratio in standard_ratios:
        diff = abs(aspect_ratio - ratio)
        if diff < closest_diff:
            closest_diff = diff
            closest_name = name
    return closest_name


def extract_metadata(file_path: str) -> Optional[ImageAsset]:
    """Extract image metadata from a file."""
    path = Path(file_path)
    if not path.exists():
        return None

    ext = path.suffix.lower().lstrip(".")
    if ext not in SUPPORTED_FORMATS:
        return None

    asset = ImageAsset(
        filename=path.name,
        file_path=str(path.resolve()),
        file_size_bytes=path.stat().st_size,
        format=ext if ext != "jpeg" else "jpg",
        synced_at=datetime.now(timezone.utc).isoformat(),
    )

    # Extract dimensions with Pillow if available
    if Image is not None:
        try:
            with Image.open(file_path) as img:
                asset.width, asset.height = img.size
        except Exception:
            pass
    else:
        print("Warning: Pillow not installed — dimensions unavailable. "
              "Install with: pip install Pillow", file=sys.stderr)

    if asset.width > 0 and asset.height > 0:
        asset.aspect_ratio = round(asset.width / asset.height, 4)
        asset.closest_standard_ratio = find_closest_ratio(asset.aspect_ratio)

    asset.sha256 = compute_sha256(file_path)

    # Validate against platforms
    asset.meta_ready = validate_against_spec(asset, "meta")
    asset.google_ready = validate_against_spec(asset, "google")

    return asset


# ---------------------------------------------------------------------------
# Platform Validation
# ---------------------------------------------------------------------------

def validate_against_spec(asset: ImageAsset, platform: str) -> bool:
    """Check if an image meets a platform's ad spec requirements."""
    spec = PLATFORM_SPECS.get(platform)
    if not spec:
        return False

    # Format check
    fmt = asset.format.lower()
    if fmt not in spec["allowed_formats"]:
        return False

    # File size check
    if asset.file_size_mb > spec["max_file_size_mb"]:
        return False

    # Dimension checks
    if asset.width < spec["min_width"] or asset.height < spec["min_height"]:
        return False

    return True


def get_validation_details(asset: ImageAsset, platform: str) -> dict:
    """Get detailed validation results for an image against a platform spec."""
    spec = PLATFORM_SPECS.get(platform)
    if not spec:
        return {"valid": False, "errors": [f"Unknown platform: {platform}"]}

    issues = []
    warnings = []

    # Format
    fmt = asset.format.lower()
    if fmt not in spec["allowed_formats"]:
        issues.append(f"Format '{fmt}' not supported (allowed: {', '.join(spec['allowed_formats'])})")

    # File size
    if asset.file_size_mb > spec["max_file_size_mb"]:
        issues.append(f"File size {asset.file_size_mb:.1f} MB exceeds {spec['max_file_size_mb']} MB limit")

    # Dimensions
    if asset.width < spec["min_width"]:
        issues.append(f"Width {asset.width}px below minimum {spec['min_width']}px")
    if asset.height < spec["min_height"]:
        issues.append(f"Height {asset.height}px below minimum {spec['min_height']}px")

    # Aspect ratio match
    ratio_match = False
    if asset.aspect_ratio > 0:
        for std in spec["recommended_ratios"]:
            if abs(asset.aspect_ratio - std["ratio"]) <= std["tolerance"]:
                ratio_match = True
                break
        if not ratio_match:
            ratio_names = ", ".join(r["name"] for r in spec["recommended_ratios"])
            warnings.append(f"Aspect ratio {asset.aspect_ratio:.2f} doesn't match "
                            f"recommended ratios ({ratio_names})")

    # Resolution recommendation
    rec = spec["recommended_dimensions"]
    if asset.width < rec["width"] or asset.height < rec["height"]:
        warnings.append(f"Below recommended resolution {rec['width']}x{rec['height']}")

    return {
        "valid": len(issues) == 0,
        "platform": platform,
        "issues": issues,
        "warnings": warnings,
        "ratio_match": ratio_match,
    }


# ---------------------------------------------------------------------------
# Google Drive Sync
# ---------------------------------------------------------------------------

def sync_from_gdrive(folder_id: str) -> list:
    """Sync images from a Google Drive folder to local storage."""
    try:
        from google.oauth2 import service_account
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaIoBaseDownload
    except ImportError:
        print("Error: Google API client not installed. "
              "Run: pip install google-api-python-client google-auth",
              file=sys.stderr)
        sys.exit(1)

    creds_path = os.environ.get("GOOGLE_DRIVE_CREDENTIALS")
    if not creds_path:
        print("Error: Set GOOGLE_DRIVE_CREDENTIALS environment variable "
              "to your service account JSON path.", file=sys.stderr)
        sys.exit(1)

    scopes = ["https://www.googleapis.com/auth/drive.readonly"]
    creds = service_account.Credentials.from_service_account_file(
        creds_path, scopes=scopes
    )
    service = build("drive", "v3", credentials=creds)

    # List image files in folder
    mime_types = [
        "image/jpeg", "image/png", "image/gif", "image/webp",
    ]
    query = (
        f"'{folder_id}' in parents and trashed = false and ("
        + " or ".join(f"mimeType='{m}'" for m in mime_types)
        + ")"
    )

    results = service.files().list(
        q=query,
        fields="files(id, name, size, mimeType)",
        pageSize=1000,
    ).execute()

    files = results.get("files", [])
    if not files:
        print("No image files found in the specified Drive folder.")
        return []

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    synced = []

    for f in files:
        dest_path = DATA_DIR / f["name"]
        print(f"  Downloading {f['name']}...", file=sys.stderr)

        import io
        request = service.files().get_media(fileId=f["id"])
        fh = io.BytesIO()
        downloader = MediaIoBaseDownload(fh, request)
        done = False
        while not done:
            _, done = downloader.next_chunk()

        with open(dest_path, "wb") as out:
            out.write(fh.getvalue())

        asset = extract_metadata(str(dest_path))
        if asset:
            asset.drive_file_id = f["id"]
            synced.append(asset)

    print(f"Synced {len(synced)} images from Google Drive.", file=sys.stderr)
    return synced


# ---------------------------------------------------------------------------
# Local Sync
# ---------------------------------------------------------------------------

def sync_from_local(source_path: str) -> list:
    """Sync images from a local directory into the catalog."""
    source = Path(source_path)
    if not source.is_dir():
        print(f"Error: {source_path} is not a directory.", file=sys.stderr)
        sys.exit(1)

    synced = []
    for ext in SUPPORTED_FORMATS:
        for img_path in source.glob(f"**/*.{ext}"):
            # Copy to data dir if not already there
            dest = DATA_DIR / img_path.name
            if str(img_path.resolve()) != str(dest.resolve()):
                DATA_DIR.mkdir(parents=True, exist_ok=True)
                shutil.copy2(str(img_path), str(dest))

            asset = extract_metadata(str(dest if dest.exists() else img_path))
            if asset:
                synced.append(asset)

    print(f"Synced {len(synced)} images from {source_path}.", file=sys.stderr)
    return synced


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def cmd_sync(args):
    """Sync images from a source into the catalog."""
    existing = load_catalog()
    existing_hashes = {img.get("sha256") for img in existing if img.get("sha256")}

    if args.source == "gdrive":
        if not args.folder_id:
            print("Error: --folder-id required for gdrive source.", file=sys.stderr)
            sys.exit(1)
        new_assets = sync_from_gdrive(args.folder_id)
    elif args.source == "local":
        if not args.path:
            print("Error: --path required for local source.", file=sys.stderr)
            sys.exit(1)
        new_assets = sync_from_local(args.path)
    else:
        print(f"Error: Unknown source '{args.source}'.", file=sys.stderr)
        sys.exit(1)

    # Merge — deduplicate by hash
    added = 0
    for asset in new_assets:
        asset_dict = asdict(asset)
        if asset_dict["sha256"] not in existing_hashes:
            existing.append(asset_dict)
            existing_hashes.add(asset_dict["sha256"])
            added += 1

    save_catalog(existing)
    print(f"Catalog updated: {added} new images added, "
          f"{len(existing)} total.", file=sys.stderr)


def cmd_list(args):
    """List cataloged images with optional filters."""
    images = load_catalog()

    if args.platform:
        key = f"{args.platform}_ready"
        images = [img for img in images if img.get(key, False)]

    if args.tag:
        for tag in args.tag:
            images = [img for img in images
                      if tag.lower() in [t.lower() for t in img.get("tags", [])]]

    if not images:
        print("No images found matching filters.")
        return

    print(f"\n{'Filename':<35} {'Dims':<12} {'Size':<10} {'Ratio':<8} "
          f"{'Meta':<6} {'Google':<6} {'Tags'}")
    print("-" * 100)
    for img in images:
        dims = f"{img.get('width', '?')}x{img.get('height', '?')}"
        size_kb = img.get("file_size_bytes", 0) / 1024
        size_str = f"{size_kb:.0f} KB" if size_kb < 1024 else f"{size_kb/1024:.1f} MB"
        meta = "yes" if img.get("meta_ready") else "no"
        google = "yes" if img.get("google_ready") else "no"
        tags = ", ".join(img.get("tags", [])) or "-"
        print(f"{img['filename']:<35} {dims:<12} {size_str:<10} "
              f"{img.get('closest_standard_ratio', '?'):<8} "
              f"{meta:<6} {google:<6} {tags}")

    print(f"\nTotal: {len(images)} images")


def cmd_validate(args):
    """Validate images against platform specs."""
    platform = args.platform
    if platform not in PLATFORM_SPECS:
        print(f"Error: Unknown platform '{platform}'. "
              f"Use: {', '.join(PLATFORM_SPECS.keys())}", file=sys.stderr)
        sys.exit(1)

    if args.image:
        asset = extract_metadata(args.image)
        if not asset:
            print(f"Error: Could not read image '{args.image}'.", file=sys.stderr)
            sys.exit(1)
        results = [get_validation_details(asset, platform)]
        results[0]["filename"] = asset.filename
    elif args.all:
        images = load_catalog()
        results = []
        for img in images:
            dummy = ImageAsset(
                filename=img["filename"],
                file_path=img.get("file_path", ""),
                width=img.get("width", 0),
                height=img.get("height", 0),
                file_size_bytes=img.get("file_size_bytes", 0),
                format=img.get("format", ""),
                aspect_ratio=img.get("aspect_ratio", 0),
            )
            detail = get_validation_details(dummy, platform)
            detail["filename"] = img["filename"]
            results.append(detail)
    else:
        print("Error: Provide --image <path> or --all.", file=sys.stderr)
        sys.exit(1)

    if args.json:
        print(json.dumps(results, indent=2))
        return

    passed = sum(1 for r in results if r["valid"])
    failed = len(results) - passed

    for r in results:
        status = "PASS" if r["valid"] else "FAIL"
        print(f"\n[{status}] {r['filename']} — {platform}")
        for issue in r.get("issues", []):
            print(f"  ERROR: {issue}")
        for warning in r.get("warnings", []):
            print(f"  WARN:  {warning}")

    print(f"\n{platform.upper()} validation: {passed} passed, {failed} failed "
          f"out of {len(results)} images")


def cmd_search(args):
    """Search catalog by filename or tags."""
    images = load_catalog()
    query = args.query.lower()
    matches = [
        img for img in images
        if query in img["filename"].lower()
        or any(query in t.lower() for t in img.get("tags", []))
    ]
    if not matches:
        print(f"No images matching '{args.query}'.")
        return

    for img in matches:
        tags = ", ".join(img.get("tags", [])) or "-"
        print(f"  {img['filename']}  ({img.get('width', '?')}x{img.get('height', '?')})  "
              f"tags: {tags}")
    print(f"\n{len(matches)} results")


def cmd_tag(args):
    """Add tags to an image in the catalog."""
    images = load_catalog()
    new_tags = [t.strip() for t in args.tags.split(",") if t.strip()]
    target = Path(args.image).name

    found = False
    for img in images:
        if img["filename"] == target or img.get("file_path", "").endswith(target):
            existing_tags = set(img.get("tags", []))
            existing_tags.update(new_tags)
            img["tags"] = sorted(existing_tags)
            found = True
            print(f"Tags updated for {img['filename']}: {', '.join(img['tags'])}")
            break

    if not found:
        print(f"Error: Image '{args.image}' not found in catalog.", file=sys.stderr)
        sys.exit(1)

    save_catalog(images)


def cmd_info(args):
    """Show detailed info for an image."""
    images = load_catalog()
    target = Path(args.image).name

    for img in images:
        if img["filename"] == target or img.get("file_path", "").endswith(target):
            print(json.dumps(img, indent=2))
            return

    print(f"Image '{args.image}' not found in catalog.", file=sys.stderr)
    sys.exit(1)


def cmd_export(args):
    """Export the full catalog as JSON."""
    images = load_catalog()
    data = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "image_count": len(images),
        "images": images,
    }
    output = json.dumps(data, indent=2, default=str)

    if args.output:
        with open(args.output, "w") as f:
            f.write(output)
        print(f"Catalog exported to {args.output}", file=sys.stderr)
    else:
        print(output)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="TAGE Image Library — image asset catalog for ad creatives",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Examples:\n"
               "  python tage_image_catalog.py sync --source local --path ./images\n"
               "  python tage_image_catalog.py list --platform meta\n"
               "  python tage_image_catalog.py validate --image hero.png --platform google\n"
    )

    sub = parser.add_subparsers(dest="command", required=True)

    # sync
    p_sync = sub.add_parser("sync", help="Sync images from a source")
    p_sync.add_argument("--source", required=True, choices=["gdrive", "local"],
                        help="Image source (gdrive or local)")
    p_sync.add_argument("--folder-id", help="Google Drive folder ID")
    p_sync.add_argument("--path", help="Local directory path")

    # list
    p_list = sub.add_parser("list", help="List cataloged images")
    p_list.add_argument("--platform", choices=["meta", "google"],
                        help="Filter by platform compatibility")
    p_list.add_argument("--tag", action="append", help="Filter by tag (repeatable)")

    # validate
    p_val = sub.add_parser("validate", help="Validate images against platform specs")
    p_val.add_argument("--image", help="Path to a single image")
    p_val.add_argument("--all", action="store_true", help="Validate all cataloged images")
    p_val.add_argument("--platform", required=True, choices=["meta", "google"],
                       help="Target ad platform")
    p_val.add_argument("--json", action="store_true", help="JSON output")

    # search
    p_search = sub.add_parser("search", help="Search images by keyword")
    p_search.add_argument("--query", required=True, help="Search term")

    # tag
    p_tag = sub.add_parser("tag", help="Add tags to an image")
    p_tag.add_argument("--image", required=True, help="Image filename or path")
    p_tag.add_argument("--tags", required=True,
                       help="Comma-separated tags to add")

    # info
    p_info = sub.add_parser("info", help="Show detailed info for an image")
    p_info.add_argument("--image", required=True, help="Image filename or path")

    # export
    p_export = sub.add_parser("export", help="Export catalog as JSON")
    p_export.add_argument("--output", help="Output file path")

    args = parser.parse_args()

    commands = {
        "sync": cmd_sync,
        "list": cmd_list,
        "validate": cmd_validate,
        "search": cmd_search,
        "tag": cmd_tag,
        "info": cmd_info,
        "export": cmd_export,
    }

    commands[args.command](args)


if __name__ == "__main__":
    main()
