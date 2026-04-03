#!/usr/bin/env python3
"""
Google Ad Ops — Campaign and asset management for Google Ads.

Creates Search, Display, and Performance Max campaign structures. Assembles
ad assets with images from the TAGE Image Library, validates against Google
Ads specs, generates headline/description variants, and exports for Google
Ads Editor bulk upload or API push.

Usage:
    python google_ad_manager.py create-campaign --name "Brand Search" --type search ...
    python google_ad_manager.py create-campaign --name "Display" --type display --images-tag hero ...
    python google_ad_manager.py create-campaign --name "PMax" --type pmax --images-tag hero ...
    python google_ad_manager.py generate-variants --seed-headline "AI Tools" --headline-count 15
    python google_ad_manager.py validate --config campaign.json
    python google_ad_manager.py export-bulk --config campaign.json --output bulk.csv
    python google_ad_manager.py specs
"""

import argparse
import csv
import json
import os
import sys
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_CATALOG = Path(os.environ.get(
    "TAGE_CATALOG_FILE",
    SCRIPT_DIR.parent / "tage-image-library" / "data" / "catalog.json"
))

CAMPAIGN_TYPES = ["search", "display", "pmax"]

# Google Ads asset limits
ASSET_LIMITS = {
    "search": {
        "headlines_min": 3,
        "headlines_max": 15,
        "headline_chars": 30,
        "descriptions_min": 2,
        "descriptions_max": 4,
        "description_chars": 90,
    },
    "display": {
        "headlines_min": 1,
        "headlines_max": 5,
        "headline_chars": 30,
        "long_headline_chars": 90,
        "descriptions_min": 1,
        "descriptions_max": 5,
        "description_chars": 90,
        "images_min": 1,
        "images_max": 20,
        "landscape_min_width": 600,
        "landscape_min_height": 314,
        "square_min_width": 300,
        "square_min_height": 300,
    },
    "pmax": {
        "headlines_min": 3,
        "headlines_max": 15,
        "headline_chars": 30,
        "long_headlines_min": 1,
        "long_headlines_max": 5,
        "long_headline_chars": 90,
        "descriptions_min": 2,
        "descriptions_max": 5,
        "description_chars": 90,
        "images_min": 1,
        "images_max": 20,
        "landscape_min_width": 600,
        "landscape_min_height": 314,
        "square_min_width": 300,
        "square_min_height": 300,
    },
}

# Image aspect ratio classification
RATIO_LANDSCAPE_MIN = 1.5
RATIO_SQUARE_MAX = 1.1
RATIO_SQUARE_MIN = 0.9


# ---------------------------------------------------------------------------
# Data Classes
# ---------------------------------------------------------------------------

@dataclass
class ImageAsset:
    filename: str = ""
    file_path: str = ""
    width: int = 0
    height: int = 0
    aspect_ratio: float = 0.0
    category: str = ""  # "landscape", "square", "portrait"


@dataclass
class AdGroup:
    adgroup_id: str = ""
    name: str = ""
    keywords: list = field(default_factory=list)
    match_type: str = "BROAD"
    headlines: list = field(default_factory=list)
    descriptions: list = field(default_factory=list)
    long_headlines: list = field(default_factory=list)
    images: list = field(default_factory=list)
    final_url: str = ""
    valid: bool = False
    issues: list = field(default_factory=list)


@dataclass
class Campaign:
    campaign_id: str = ""
    name: str = ""
    campaign_type: str = "search"
    status: str = "PAUSED"
    daily_budget: float = 0.0
    ad_groups: list = field(default_factory=list)
    created_at: str = ""


# ---------------------------------------------------------------------------
# TAGE Image Library Integration
# ---------------------------------------------------------------------------

def load_tage_catalog() -> list:
    """Load images from the TAGE Image Library catalog."""
    if not DEFAULT_CATALOG.exists():
        print(f"Warning: TAGE catalog not found at {DEFAULT_CATALOG}. "
              f"Run tage_image_catalog.py sync first.", file=sys.stderr)
        return []
    try:
        with open(DEFAULT_CATALOG, "r") as f:
            data = json.load(f)
        return data.get("images", [])
    except (json.JSONDecodeError, KeyError):
        return []


def get_google_ready_images(tag: Optional[str] = None) -> list:
    """Get images from TAGE catalog that pass Google Ads validation."""
    images = load_tage_catalog()
    ready = [img for img in images if img.get("google_ready", False)]

    if tag:
        ready = [img for img in ready
                 if tag.lower() in [t.lower() for t in img.get("tags", [])]]

    return ready


def classify_image(img: dict) -> ImageAsset:
    """Classify an image as landscape, square, or portrait."""
    ratio = img.get("aspect_ratio", 0)
    if ratio >= RATIO_LANDSCAPE_MIN:
        category = "landscape"
    elif RATIO_SQUARE_MIN <= ratio <= RATIO_SQUARE_MAX:
        category = "square"
    else:
        category = "portrait"

    return ImageAsset(
        filename=img.get("filename", ""),
        file_path=img.get("file_path", ""),
        width=img.get("width", 0),
        height=img.get("height", 0),
        aspect_ratio=ratio,
        category=category,
    )


def prepare_image_assets(tag: Optional[str] = None) -> dict:
    """Get and categorize Google-ready images from TAGE catalog."""
    images = get_google_ready_images(tag=tag)
    classified = [classify_image(img) for img in images]

    return {
        "all": [asdict(c) for c in classified],
        "landscape": [asdict(c) for c in classified if c.category == "landscape"],
        "square": [asdict(c) for c in classified if c.category == "square"],
        "portrait": [asdict(c) for c in classified if c.category == "portrait"],
    }


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def validate_ad_group(ad_group: AdGroup, campaign_type: str) -> list:
    """Validate an ad group against Google Ads specs."""
    limits = ASSET_LIMITS.get(campaign_type)
    if not limits:
        return [f"Unknown campaign type: {campaign_type}"]

    issues = []

    # Headline count
    h_count = len(ad_group.headlines)
    if h_count < limits["headlines_min"]:
        issues.append(f"Need at least {limits['headlines_min']} headlines "
                      f"(have {h_count})")
    if h_count > limits["headlines_max"]:
        issues.append(f"Max {limits['headlines_max']} headlines "
                      f"(have {h_count})")

    # Headline character limits
    for i, h in enumerate(ad_group.headlines):
        if len(h) > limits["headline_chars"]:
            issues.append(f"Headline {i+1} exceeds {limits['headline_chars']} chars: "
                          f"'{h}' ({len(h)} chars)")

    # Description count
    d_count = len(ad_group.descriptions)
    if d_count < limits["descriptions_min"]:
        issues.append(f"Need at least {limits['descriptions_min']} descriptions "
                      f"(have {d_count})")
    if d_count > limits.get("descriptions_max", 99):
        issues.append(f"Max {limits['descriptions_max']} descriptions "
                      f"(have {d_count})")

    # Description character limits
    for i, d in enumerate(ad_group.descriptions):
        if len(d) > limits["description_chars"]:
            issues.append(f"Description {i+1} exceeds {limits['description_chars']} chars: "
                          f"'{d[:40]}...' ({len(d)} chars)")

    # Long headlines (display/pmax)
    if "long_headlines_min" in limits:
        lh_count = len(ad_group.long_headlines)
        if lh_count < limits["long_headlines_min"]:
            issues.append(f"Need at least {limits['long_headlines_min']} long headlines "
                          f"(have {lh_count})")
        for i, lh in enumerate(ad_group.long_headlines):
            if len(lh) > limits["long_headline_chars"]:
                issues.append(f"Long headline {i+1} exceeds "
                              f"{limits['long_headline_chars']} chars")

    # Image requirements (display/pmax)
    if "images_min" in limits:
        img_count = len(ad_group.images)
        if img_count < limits["images_min"]:
            issues.append(f"Need at least {limits['images_min']} image(s) "
                          f"(have {img_count})")
        if img_count > limits["images_max"]:
            issues.append(f"Max {limits['images_max']} images (have {img_count})")

    # Final URL
    if not ad_group.final_url:
        issues.append("Final URL is required")

    return issues


# ---------------------------------------------------------------------------
# Variant Generation
# ---------------------------------------------------------------------------

HEADLINE_PATTERNS = [
    "{seed}",
    "Best {seed}",
    "Top {seed}",
    "{seed} — Free Trial",
    "Try {seed} Today",
    "Get {seed} Now",
    "Affordable {seed}",
    "{seed} for Teams",
    "#1 {seed}",
    "{seed} — See Results",
    "Trusted {seed}",
    "{seed} Made Easy",
    "Fast {seed}",
    "{seed} That Works",
    "New: {seed}",
]

DESCRIPTION_PATTERNS = [
    "{seed} Start your free trial today and see results in days.",
    "Join thousands of businesses using our tools. {seed}",
    "{seed} Trusted by 10,000+ teams worldwide. Try it free.",
    "Save time and money. {seed} Get started in minutes.",
]


def generate_headline_variants(seed: str, count: int = 15) -> list:
    """Generate headline variants from a seed phrase."""
    char_limit = ASSET_LIMITS["search"]["headline_chars"]
    variants = []
    for i in range(min(count, len(HEADLINE_PATTERNS))):
        headline = HEADLINE_PATTERNS[i].format(seed=seed)
        if len(headline) > char_limit:
            headline = headline[:char_limit]
        variants.append(headline)
    return variants


def generate_description_variants(seed: str, count: int = 4) -> list:
    """Generate description variants from a seed phrase."""
    char_limit = ASSET_LIMITS["search"]["description_chars"]
    variants = []
    for i in range(min(count, len(DESCRIPTION_PATTERNS))):
        desc = DESCRIPTION_PATTERNS[i].format(seed=seed)
        if len(desc) > char_limit:
            desc = desc[:char_limit]
        variants.append(desc)
    return variants


# ---------------------------------------------------------------------------
# Campaign Builder
# ---------------------------------------------------------------------------

def create_campaign(name: str, campaign_type: str, daily_budget: float,
                    headlines: list, descriptions: list, final_url: str,
                    keywords: Optional[list] = None,
                    long_headlines: Optional[list] = None,
                    images_tag: Optional[str] = None) -> Campaign:
    """Build a full campaign structure."""
    if campaign_type not in CAMPAIGN_TYPES:
        raise ValueError(f"Unknown campaign type '{campaign_type}'. "
                         f"Valid: {', '.join(CAMPAIGN_TYPES)}")

    campaign = Campaign(
        campaign_id=f"GCAMP-{uuid.uuid4().hex[:8].upper()}",
        name=name,
        campaign_type=campaign_type,
        daily_budget=daily_budget,
        created_at=datetime.now(timezone.utc).isoformat(),
    )

    # Get images from TAGE catalog for display/pmax
    image_assets = []
    if campaign_type in ("display", "pmax") and images_tag:
        assets = prepare_image_assets(tag=images_tag)
        image_assets = assets["all"]
        if not image_assets:
            print(f"Warning: No Google-ready images found with tag '{images_tag}'.",
                  file=sys.stderr)

    ad_group = AdGroup(
        adgroup_id=f"GAG-{uuid.uuid4().hex[:8].upper()}",
        name=f"{name} — Ad Group 1",
        keywords=keywords or [],
        headlines=headlines,
        descriptions=descriptions,
        long_headlines=long_headlines or [],
        images=image_assets,
        final_url=final_url,
    )

    # Validate
    ad_group.issues = validate_ad_group(ad_group, campaign_type)
    ad_group.valid = len(ad_group.issues) == 0

    campaign.ad_groups = [asdict(ad_group)]
    return campaign


# ---------------------------------------------------------------------------
# Export — Google Ads Editor Bulk Upload CSV
# ---------------------------------------------------------------------------

def export_bulk_csv(campaign_dict: dict, output_path: str):
    """Export campaign as CSV for Google Ads Editor bulk upload."""
    rows = []
    camp = campaign_dict
    c_type = camp.get("campaign_type", "search")

    for ad_group in camp.get("ad_groups", []):
        base_row = {
            "Campaign": camp["name"],
            "Campaign Type": c_type.upper(),
            "Campaign Status": camp["status"],
            "Campaign Daily Budget": camp["daily_budget"],
            "Ad Group": ad_group["name"],
            "Final URL": ad_group.get("final_url", ""),
        }

        # Headlines and descriptions
        for i, h in enumerate(ad_group.get("headlines", [])[:15]):
            base_row[f"Headline {i+1}"] = h
        for i, d in enumerate(ad_group.get("descriptions", [])[:4]):
            base_row[f"Description {i+1}"] = d

        if c_type == "search":
            # One row per keyword
            for kw in ad_group.get("keywords", []):
                row = dict(base_row)
                row["Keyword"] = kw
                row["Match Type"] = ad_group.get("match_type", "BROAD")
                rows.append(row)
            if not ad_group.get("keywords"):
                rows.append(base_row)
        else:
            # Display/PMax — one row per image
            images = ad_group.get("images", [])
            if images:
                for img in images:
                    row = dict(base_row)
                    row["Image Filename"] = img.get("filename", "")
                    row["Image Path"] = img.get("file_path", "")
                    row["Image Category"] = img.get("category", "")
                    rows.append(row)
            else:
                rows.append(base_row)

            # Add long headlines
            for i, lh in enumerate(ad_group.get("long_headlines", [])[:5]):
                base_row[f"Long Headline {i+1}"] = lh

    if not rows:
        print("No ads to export.", file=sys.stderr)
        return

    # Collect all fieldnames across rows
    fieldnames = []
    seen = set()
    for row in rows:
        for key in row:
            if key not in seen:
                fieldnames.append(key)
                seen.add(key)

    with open(output_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"Exported {len(rows)} rows to {output_path}", file=sys.stderr)


# ---------------------------------------------------------------------------
# Output Formatters
# ---------------------------------------------------------------------------

def format_preview(campaign_dict: dict) -> str:
    """Format campaign as human-readable preview."""
    lines = []
    c = campaign_dict
    lines.append(f"Campaign: {c['name']}")
    lines.append(f"  Type: {c['campaign_type'].upper()}")
    lines.append(f"  Budget: ${c['daily_budget']:.2f}/day")
    lines.append(f"  Status: {c['status']}")
    lines.append(f"  Created: {c.get('created_at', 'N/A')}")

    for ag in c.get("ad_groups", []):
        status = "VALID" if ag.get("valid") else "INVALID"
        lines.append(f"\n  [{status}] Ad Group: {ag['name']}")
        lines.append(f"    Final URL: {ag.get('final_url', 'N/A')}")

        if ag.get("keywords"):
            lines.append(f"    Keywords ({len(ag['keywords'])}): "
                         f"{', '.join(ag['keywords'][:5])}"
                         f"{'...' if len(ag['keywords']) > 5 else ''}")

        lines.append(f"    Headlines ({len(ag.get('headlines', []))}):")
        for h in ag.get("headlines", [])[:5]:
            over = f" [{len(h)} chars]" if len(h) > 30 else ""
            lines.append(f"      - {h}{over}")
        if len(ag.get("headlines", [])) > 5:
            lines.append(f"      ... and {len(ag['headlines']) - 5} more")

        lines.append(f"    Descriptions ({len(ag.get('descriptions', []))}):")
        for d in ag.get("descriptions", []):
            lines.append(f"      - {d[:80]}{'...' if len(d) > 80 else ''}")

        if ag.get("long_headlines"):
            lines.append(f"    Long Headlines ({len(ag['long_headlines'])}):")
            for lh in ag["long_headlines"]:
                lines.append(f"      - {lh}")

        if ag.get("images"):
            imgs = ag["images"]
            landscape = sum(1 for i in imgs if i.get("category") == "landscape")
            square = sum(1 for i in imgs if i.get("category") == "square")
            portrait = sum(1 for i in imgs if i.get("category") == "portrait")
            lines.append(f"    Images ({len(imgs)}): "
                         f"{landscape} landscape, {square} square, {portrait} portrait")
            for img in imgs[:5]:
                lines.append(f"      - {img['filename']} "
                             f"({img.get('width', '?')}x{img.get('height', '?')}, "
                             f"{img.get('category', '?')})")
            if len(imgs) > 5:
                lines.append(f"      ... and {len(imgs) - 5} more")

        if ag.get("issues"):
            lines.append(f"    Issues ({len(ag['issues'])}):")
            for issue in ag["issues"]:
                lines.append(f"      - {issue}")

    return "\n".join(lines)


def format_specs() -> str:
    """Format Google Ads specs as readable text."""
    lines = [
        "Google Ads — Asset Specs & Limits",
        "=" * 45,
    ]

    for ctype, limits in ASSET_LIMITS.items():
        lines.append(f"\n{ctype.upper()} Campaign:")
        lines.append(f"  Headlines: {limits['headlines_min']}-{limits['headlines_max']} "
                     f"(max {limits['headline_chars']} chars each)")
        lines.append(f"  Descriptions: {limits['descriptions_min']}-"
                     f"{limits.get('descriptions_max', '?')} "
                     f"(max {limits['description_chars']} chars each)")
        if "long_headline_chars" in limits:
            lines.append(f"  Long headlines: max {limits['long_headline_chars']} chars")
        if "images_min" in limits:
            lines.append(f"  Images: {limits['images_min']}-{limits['images_max']}")
            lines.append(f"    Landscape: min {limits['landscape_min_width']}x"
                         f"{limits['landscape_min_height']}")
            lines.append(f"    Square: min {limits['square_min_width']}x"
                         f"{limits['square_min_height']}")

    lines.extend([
        "",
        "Image Requirements:",
        "  Max file size: 5 MB",
        "  Formats: JPG, PNG, GIF",
        "  Recommended landscape: 1200x628",
        "  Recommended square: 1200x1200",
    ])

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def cmd_create_campaign(args):
    """Create a campaign."""
    headlines = json.loads(args.headlines) if args.headlines else []
    descriptions = json.loads(args.descriptions) if args.descriptions else []
    keywords = json.loads(args.keywords) if args.keywords else []
    long_headlines = json.loads(args.long_headlines) if args.long_headlines else []

    campaign = create_campaign(
        name=args.name,
        campaign_type=args.type,
        daily_budget=args.daily_budget,
        headlines=headlines,
        descriptions=descriptions,
        final_url=args.final_url,
        keywords=keywords,
        long_headlines=long_headlines,
        images_tag=args.images_tag,
    )

    result = asdict(campaign)

    if args.output:
        with open(args.output, "w") as f:
            json.dump(result, f, indent=2, default=str)
        print(f"Campaign saved to {args.output}", file=sys.stderr)
    else:
        print(json.dumps(result, indent=2, default=str))


def cmd_generate_variants(args):
    """Generate headline and description variants."""
    headlines = generate_headline_variants(
        args.seed_headline, args.headline_count
    )
    descriptions = generate_description_variants(
        args.seed_description or "", args.description_count
    )

    result = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "headlines": headlines,
        "descriptions": descriptions,
    }

    if args.output:
        with open(args.output, "w") as f:
            json.dump(result, f, indent=2, default=str)
        print(f"Variants saved to {args.output}", file=sys.stderr)
    else:
        print(json.dumps(result, indent=2, default=str))


def cmd_validate(args):
    """Validate a campaign config."""
    with open(args.config, "r") as f:
        campaign = json.load(f)

    all_issues = []
    c_type = campaign.get("campaign_type", "search")

    if campaign.get("daily_budget", 0) <= 0:
        all_issues.append("Daily budget must be greater than 0")

    for ag in campaign.get("ad_groups", []):
        for issue in ag.get("issues", []):
            all_issues.append(f"Ad Group '{ag.get('name')}': {issue}")

    if all_issues:
        print(f"VALIDATION FAILED — {len(all_issues)} issue(s):\n")
        for i, issue in enumerate(all_issues, 1):
            print(f"  {i}. {issue}")
        sys.exit(1)
    else:
        print(f"VALIDATION PASSED — {c_type} campaign config is valid.")


def cmd_export_bulk(args):
    """Export campaign as bulk upload CSV."""
    with open(args.config, "r") as f:
        campaign = json.load(f)
    export_bulk_csv(campaign, args.output)


def cmd_preview(args):
    """Preview a campaign config."""
    with open(args.config, "r") as f:
        campaign = json.load(f)
    print(format_preview(campaign))


def cmd_specs(_args):
    """Show supported specs."""
    print(format_specs())


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Google Ad Ops — campaign and asset management",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Examples:\n"
               "  python google_ad_manager.py create-campaign --name 'Brand' "
               "--type search --daily-budget 100 --headlines '[\"AI Tools\"]' "
               "--descriptions '[\"Try it free.\"]' --final-url https://example.com\n"
               "  python google_ad_manager.py generate-variants "
               "--seed-headline 'AI Tools'\n"
               "  python google_ad_manager.py validate --config campaign.json\n"
    )

    sub = parser.add_subparsers(dest="command", required=True)

    # create-campaign
    p_create = sub.add_parser("create-campaign", help="Create a campaign")
    p_create.add_argument("--name", required=True, help="Campaign name")
    p_create.add_argument("--type", required=True, choices=CAMPAIGN_TYPES,
                          help="Campaign type")
    p_create.add_argument("--daily-budget", type=float, required=True,
                          help="Daily budget in dollars")
    p_create.add_argument("--keywords", help="Keywords JSON array (search)")
    p_create.add_argument("--headlines", help="Headlines JSON array")
    p_create.add_argument("--descriptions", help="Descriptions JSON array")
    p_create.add_argument("--long-headlines",
                          help="Long headlines JSON array (display/pmax)")
    p_create.add_argument("--images-tag",
                          help="TAGE image tag (display/pmax)")
    p_create.add_argument("--final-url", required=True, help="Landing page URL")
    p_create.add_argument("--output", help="Output JSON file path")

    # generate-variants
    p_var = sub.add_parser("generate-variants",
                           help="Generate headline/description variants")
    p_var.add_argument("--seed-headline", required=True,
                       help="Seed headline text")
    p_var.add_argument("--seed-description", default="",
                       help="Seed description text")
    p_var.add_argument("--headline-count", type=int, default=15,
                       help="Number of headline variants")
    p_var.add_argument("--description-count", type=int, default=4,
                       help="Number of description variants")
    p_var.add_argument("--output", help="Output JSON file path")

    # validate
    p_val = sub.add_parser("validate", help="Validate a campaign config")
    p_val.add_argument("--config", required=True, help="Campaign JSON file")

    # export-bulk
    p_export = sub.add_parser("export-bulk",
                              help="Export campaign for Google Ads Editor")
    p_export.add_argument("--config", required=True,
                          help="Campaign JSON file")
    p_export.add_argument("--output", required=True,
                          help="Output CSV file path")

    # preview
    p_preview = sub.add_parser("preview", help="Preview campaign structure")
    p_preview.add_argument("--config", required=True,
                           help="Campaign JSON file")

    # specs
    sub.add_parser("specs", help="Show Google Ads asset specs and limits")

    args = parser.parse_args()

    commands = {
        "create-campaign": cmd_create_campaign,
        "generate-variants": cmd_generate_variants,
        "validate": cmd_validate,
        "export-bulk": cmd_export_bulk,
        "preview": cmd_preview,
        "specs": cmd_specs,
    }

    try:
        commands[args.command](args)
    except (ValueError, FileNotFoundError) as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
