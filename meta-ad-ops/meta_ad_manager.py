#!/usr/bin/env python3
"""
Meta Ad Ops — Campaign and creative management for Meta (Facebook/Instagram) Ads.

Creates campaign structures, assembles ad creatives with images from the
TAGE Image Library, validates against Meta ad specs, generates copy variants,
and exports for bulk upload or API push.

Usage:
    python meta_ad_manager.py create-campaign --name "Q3 Sale" --objective conversions ...
    python meta_ad_manager.py build-creatives --images-tag "hero" --platform feed ...
    python meta_ad_manager.py generate-variants --headline "Buy Now" --variants 5
    python meta_ad_manager.py validate --config campaign.json
    python meta_ad_manager.py export-bulk --config campaign.json --output bulk.csv
    python meta_ad_manager.py specs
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

OBJECTIVES = [
    "awareness", "traffic", "engagement", "leads",
    "app_promotion", "sales", "conversions",
]

CTAS = [
    "LEARN_MORE", "SHOP_NOW", "SIGN_UP", "BOOK_NOW", "CONTACT_US",
    "DOWNLOAD", "GET_OFFER", "GET_QUOTE", "SUBSCRIBE", "APPLY_NOW",
    "WATCH_MORE",
]

PLACEMENTS = [
    "feed", "stories", "reels", "right_column", "instant_articles",
    "marketplace", "search", "instagram_feed", "instagram_stories",
    "instagram_reels", "instagram_explore", "audience_network",
]

# Optimal aspect ratios by placement
PLACEMENT_RATIOS = {
    "feed": "1:1",
    "stories": "9:16",
    "reels": "9:16",
    "right_column": "1.91:1",
    "instant_articles": "1.91:1",
    "marketplace": "1:1",
    "search": "1.91:1",
    "instagram_feed": "1:1",
    "instagram_stories": "9:16",
    "instagram_reels": "9:16",
    "instagram_explore": "1:1",
    "audience_network": "1.91:1",
}

# Meta ad copy limits
COPY_LIMITS = {
    "headline": 40,
    "body": 125,        # primary text recommended
    "body_max": 2200,   # primary text absolute max
    "description": 30,  # link description
}


# ---------------------------------------------------------------------------
# Data Classes
# ---------------------------------------------------------------------------

@dataclass
class AdCreative:
    creative_id: str = ""
    image_filename: str = ""
    image_path: str = ""
    headline: str = ""
    body: str = ""
    description: str = ""
    cta: str = "LEARN_MORE"
    placement: str = "feed"
    recommended_ratio: str = "1:1"
    image_width: int = 0
    image_height: int = 0
    valid: bool = False
    issues: list = field(default_factory=list)


@dataclass
class AdSet:
    adset_id: str = ""
    name: str = ""
    daily_budget: float = 0.0
    audience: dict = field(default_factory=dict)
    placements: list = field(default_factory=list)
    creatives: list = field(default_factory=list)


@dataclass
class Campaign:
    campaign_id: str = ""
    name: str = ""
    objective: str = "conversions"
    status: str = "PAUSED"
    daily_budget: float = 0.0
    ad_sets: list = field(default_factory=list)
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


def get_meta_ready_images(tag: Optional[str] = None) -> list:
    """Get images from TAGE catalog that pass Meta validation."""
    images = load_tage_catalog()
    ready = [img for img in images if img.get("meta_ready", False)]

    if tag:
        ready = [img for img in ready
                 if tag.lower() in [t.lower() for t in img.get("tags", [])]]

    return ready


def categorize_images_by_ratio(images: list) -> dict:
    """Group images by their closest standard aspect ratio."""
    groups = {}
    for img in images:
        ratio = img.get("closest_standard_ratio", "custom")
        groups.setdefault(ratio, []).append(img)
    return groups


# ---------------------------------------------------------------------------
# Creative Assembly
# ---------------------------------------------------------------------------

def build_creative(image: dict, headline: str, body: str,
                   cta: str = "LEARN_MORE", placement: str = "feed",
                   description: str = "") -> AdCreative:
    """Assemble an ad creative from a TAGE image and copy."""
    creative = AdCreative(
        creative_id=f"CRE-{uuid.uuid4().hex[:8].upper()}",
        image_filename=image.get("filename", ""),
        image_path=image.get("file_path", ""),
        headline=headline,
        body=body,
        description=description,
        cta=cta,
        placement=placement,
        recommended_ratio=PLACEMENT_RATIOS.get(placement, "1:1"),
        image_width=image.get("width", 0),
        image_height=image.get("height", 0),
    )

    # Validate
    creative.issues = validate_creative(creative)
    creative.valid = len(creative.issues) == 0
    return creative


def validate_creative(creative: AdCreative) -> list:
    """Validate an ad creative against Meta specs."""
    issues = []

    if len(creative.headline) > COPY_LIMITS["headline"]:
        issues.append(f"Headline exceeds {COPY_LIMITS['headline']} chars "
                      f"({len(creative.headline)} chars)")

    if len(creative.body) > COPY_LIMITS["body_max"]:
        issues.append(f"Body exceeds {COPY_LIMITS['body_max']} chars "
                      f"({len(creative.body)} chars)")

    if creative.description and len(creative.description) > COPY_LIMITS["description"]:
        issues.append(f"Description exceeds {COPY_LIMITS['description']} chars "
                      f"({len(creative.description)} chars)")

    if creative.cta not in CTAS:
        issues.append(f"Unknown CTA '{creative.cta}' "
                      f"(valid: {', '.join(CTAS)})")

    if creative.placement not in PLACEMENTS:
        issues.append(f"Unknown placement '{creative.placement}' "
                      f"(valid: {', '.join(PLACEMENTS)})")

    if creative.image_width < 600 or creative.image_height < 600:
        issues.append(f"Image dimensions {creative.image_width}x{creative.image_height} "
                      f"below Meta minimum 600x600")

    return issues


# ---------------------------------------------------------------------------
# Ad Copy Variant Generation
# ---------------------------------------------------------------------------

VARIANT_TEMPLATES = {
    "professional": [
        "{headline} — Results That Speak for Themselves",
        "Discover {headline} Today",
        "Why Top Teams Choose {headline}",
        "{headline}: The Smarter Way Forward",
        "Unlock {headline} for Your Business",
    ],
    "urgent": [
        "{headline} — Limited Time Offer",
        "Don't Miss Out: {headline}",
        "Act Now: {headline} Available Today",
        "Last Chance for {headline}",
        "Time Is Running Out — {headline}",
    ],
    "casual": [
        "Ready for {headline}?",
        "Here's the deal: {headline}",
        "Let's talk about {headline}",
        "You'll love {headline}",
        "{headline} — game changer",
    ],
    "benefit": [
        "Save Time With {headline}",
        "Grow Faster: {headline}",
        "Cut Costs With {headline}",
        "Scale Easily: {headline}",
        "Get More Done — {headline}",
    ],
}

BODY_TEMPLATES = {
    "professional": [
        "{body} See why industry leaders trust us.",
        "{body} Join thousands of successful businesses.",
        "Proven results. {body}",
        "{body} Backed by data, built for scale.",
    ],
    "urgent": [
        "{body} Offer ends soon — act now.",
        "Limited availability. {body}",
        "{body} Don't wait — spots are filling fast.",
    ],
    "casual": [
        "{body} Seriously, give it a try.",
        "Here's the thing — {body}",
        "{body} It's a no-brainer.",
    ],
    "benefit": [
        "{body} Start seeing results in days, not months.",
        "More results, less effort. {body}",
        "{body} Your ROI will thank you.",
    ],
}


def generate_copy_variants(headline: str, body: str, count: int = 5,
                           tone: str = "professional") -> list:
    """Generate ad copy variants using templates."""
    h_templates = VARIANT_TEMPLATES.get(tone, VARIANT_TEMPLATES["professional"])
    b_templates = BODY_TEMPLATES.get(tone, BODY_TEMPLATES["professional"])

    variants = []
    for i in range(count):
        h_tmpl = h_templates[i % len(h_templates)]
        b_tmpl = b_templates[i % len(b_templates)]
        variants.append({
            "variant_id": f"VAR-{uuid.uuid4().hex[:6].upper()}",
            "headline": h_tmpl.format(headline=headline)[:COPY_LIMITS["headline"]],
            "body": b_tmpl.format(body=body)[:COPY_LIMITS["body"]],
            "tone": tone,
        })

    return variants


# ---------------------------------------------------------------------------
# Campaign Builder
# ---------------------------------------------------------------------------

def create_campaign(name: str, objective: str, daily_budget: float,
                    audience: dict, headline: str, body: str,
                    cta: str = "LEARN_MORE", images_tag: Optional[str] = None,
                    placements: Optional[list] = None,
                    description: str = "") -> Campaign:
    """Build a full campaign structure with TAGE images."""
    if objective not in OBJECTIVES:
        raise ValueError(f"Unknown objective '{objective}'. "
                         f"Valid: {', '.join(OBJECTIVES)}")

    campaign = Campaign(
        campaign_id=f"CAMP-{uuid.uuid4().hex[:8].upper()}",
        name=name,
        objective=objective,
        daily_budget=daily_budget,
        created_at=datetime.now(timezone.utc).isoformat(),
    )

    # Get images from TAGE catalog
    images = get_meta_ready_images(tag=images_tag) if images_tag else []

    if images_tag and not images:
        print(f"Warning: No Meta-ready images found with tag '{images_tag}'. "
              f"Campaign will have no image creatives.", file=sys.stderr)

    target_placements = placements or ["feed", "instagram_feed"]

    # Build creatives for each image x placement combination
    creatives = []
    if images:
        for img in images:
            for placement in target_placements:
                creative = build_creative(
                    image=img,
                    headline=headline,
                    body=body,
                    cta=cta,
                    placement=placement,
                    description=description,
                )
                creatives.append(asdict(creative))
    else:
        # Text-only creative (no images)
        for placement in target_placements:
            creative = AdCreative(
                creative_id=f"CRE-{uuid.uuid4().hex[:8].upper()}",
                headline=headline,
                body=body,
                cta=cta,
                placement=placement,
                description=description,
            )
            creative.issues = validate_creative(creative)
            creative.valid = len(creative.issues) == 0
            creatives.append(asdict(creative))

    ad_set = AdSet(
        adset_id=f"ASET-{uuid.uuid4().hex[:8].upper()}",
        name=f"{name} — Ad Set 1",
        daily_budget=daily_budget,
        audience=audience,
        placements=target_placements,
        creatives=creatives,
    )

    campaign.ad_sets = [asdict(ad_set)]
    return campaign


# ---------------------------------------------------------------------------
# Export — Meta Ads Manager Bulk Upload CSV
# ---------------------------------------------------------------------------

def export_bulk_csv(campaign_dict: dict, output_path: str):
    """Export campaign as CSV for Meta Ads Manager bulk upload."""
    rows = []
    camp = campaign_dict

    for ad_set in camp.get("ad_sets", []):
        for creative in ad_set.get("creatives", []):
            rows.append({
                "Campaign Name": camp["name"],
                "Campaign Objective": camp["objective"],
                "Campaign Status": camp["status"],
                "Ad Set Name": ad_set["name"],
                "Ad Set Daily Budget": ad_set["daily_budget"],
                "Ad Set Audience": json.dumps(ad_set.get("audience", {})),
                "Ad Name": creative.get("creative_id", ""),
                "Ad Headline": creative.get("headline", ""),
                "Ad Primary Text": creative.get("body", ""),
                "Ad Description": creative.get("description", ""),
                "Ad CTA": creative.get("cta", ""),
                "Ad Placement": creative.get("placement", ""),
                "Image Filename": creative.get("image_filename", ""),
                "Image Path": creative.get("image_path", ""),
            })

    if not rows:
        print("No creatives to export.", file=sys.stderr)
        return

    with open(output_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    print(f"Exported {len(rows)} ad rows to {output_path}", file=sys.stderr)


# ---------------------------------------------------------------------------
# Campaign Validation
# ---------------------------------------------------------------------------

def validate_campaign(campaign_dict: dict) -> list:
    """Validate a full campaign config."""
    issues = []

    if campaign_dict.get("objective") not in OBJECTIVES:
        issues.append(f"Invalid objective: {campaign_dict.get('objective')}")

    if campaign_dict.get("daily_budget", 0) <= 0:
        issues.append("Daily budget must be greater than 0")

    for ad_set in campaign_dict.get("ad_sets", []):
        if not ad_set.get("creatives"):
            issues.append(f"Ad set '{ad_set.get('name')}' has no creatives")
        for creative in ad_set.get("creatives", []):
            c_issues = creative.get("issues", [])
            for ci in c_issues:
                issues.append(f"Creative {creative.get('creative_id')}: {ci}")

    return issues


# ---------------------------------------------------------------------------
# Output Formatters
# ---------------------------------------------------------------------------

def format_preview(campaign_dict: dict) -> str:
    """Format campaign as human-readable preview."""
    lines = []
    c = campaign_dict
    lines.append(f"Campaign: {c['name']}")
    lines.append(f"  Objective: {c['objective']}")
    lines.append(f"  Budget: ${c['daily_budget']:.2f}/day")
    lines.append(f"  Status: {c['status']}")
    lines.append(f"  Created: {c.get('created_at', 'N/A')}")

    for ad_set in c.get("ad_sets", []):
        lines.append(f"\n  Ad Set: {ad_set['name']}")
        lines.append(f"    Budget: ${ad_set['daily_budget']:.2f}/day")
        lines.append(f"    Placements: {', '.join(ad_set.get('placements', []))}")

        audience = ad_set.get("audience", {})
        if audience:
            lines.append(f"    Audience: {json.dumps(audience)}")

        lines.append(f"    Creatives: {len(ad_set.get('creatives', []))}")
        for cr in ad_set.get("creatives", []):
            status = "VALID" if cr.get("valid") else "INVALID"
            img = cr.get("image_filename", "no image")
            lines.append(f"      [{status}] {cr['creative_id']} — "
                         f"{cr.get('placement', '?')} — {img}")
            lines.append(f"        Headline: {cr.get('headline', '')}")
            if cr.get("issues"):
                for issue in cr["issues"]:
                    lines.append(f"        ISSUE: {issue}")

    return "\n".join(lines)


def format_specs() -> str:
    """Format supported specs as readable text."""
    lines = [
        "Meta Ads — Supported Specs",
        "=" * 40,
        "",
        "Objectives:",
        *[f"  - {o}" for o in OBJECTIVES],
        "",
        "CTAs:",
        *[f"  - {c}" for c in CTAS],
        "",
        "Placements:",
        *[f"  - {p} (optimal: {PLACEMENT_RATIOS.get(p, '?')})" for p in PLACEMENTS],
        "",
        "Copy Limits:",
        f"  Headline: {COPY_LIMITS['headline']} chars",
        f"  Primary text: {COPY_LIMITS['body']} chars recommended, {COPY_LIMITS['body_max']} max",
        f"  Link description: {COPY_LIMITS['description']} chars",
        "",
        "Image Requirements:",
        "  Min dimensions: 600x600",
        "  Max file size: 30 MB",
        "  Formats: JPG, PNG",
        "  Recommended: 1080x1080 (feed), 1080x1920 (stories/reels)",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def cmd_create_campaign(args):
    """Create a campaign with TAGE images."""
    audience = json.loads(args.audience) if args.audience else {}

    campaign = create_campaign(
        name=args.name,
        objective=args.objective,
        daily_budget=args.daily_budget,
        audience=audience,
        headline=args.headline,
        body=args.body,
        cta=args.cta or "LEARN_MORE",
        images_tag=args.images_tag,
        description=args.description or "",
    )

    result = asdict(campaign)

    if args.output:
        with open(args.output, "w") as f:
            json.dump(result, f, indent=2, default=str)
        print(f"Campaign saved to {args.output}", file=sys.stderr)
    else:
        print(json.dumps(result, indent=2, default=str))


def cmd_build_creatives(args):
    """Build ad creatives from TAGE catalog images."""
    images = get_meta_ready_images(tag=args.images_tag)
    if not images:
        print(f"No Meta-ready images found"
              f"{f' with tag {args.images_tag}' if args.images_tag else ''}.",
              file=sys.stderr)
        sys.exit(1)

    creatives = []
    for img in images:
        creative = build_creative(
            image=img,
            headline=args.headline,
            body=args.body,
            cta=args.cta or "LEARN_MORE",
            placement=args.platform or "feed",
        )
        creatives.append(asdict(creative))

    result = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "creative_count": len(creatives),
        "creatives": creatives,
    }

    if args.output:
        with open(args.output, "w") as f:
            json.dump(result, f, indent=2, default=str)
        print(f"Creatives saved to {args.output}", file=sys.stderr)
    else:
        print(json.dumps(result, indent=2, default=str))


def cmd_generate_variants(args):
    """Generate ad copy variants."""
    variants = generate_copy_variants(
        headline=args.headline,
        body=args.body or "",
        count=args.variants,
        tone=args.tone or "professional",
    )

    result = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "variant_count": len(variants),
        "variants": variants,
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

    issues = validate_campaign(campaign)

    if issues:
        print(f"VALIDATION FAILED — {len(issues)} issue(s):\n")
        for i, issue in enumerate(issues, 1):
            print(f"  {i}. {issue}")
        sys.exit(1)
    else:
        print("VALIDATION PASSED — campaign config is valid.")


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
        description="Meta Ad Ops — campaign and creative management",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Examples:\n"
               "  python meta_ad_manager.py create-campaign --name 'Q3' "
               "--objective conversions --daily-budget 50 --headline 'Buy Now' "
               "--body 'Great product.' --images-tag hero\n"
               "  python meta_ad_manager.py generate-variants "
               "--headline 'AI Tools' --variants 5\n"
               "  python meta_ad_manager.py validate --config campaign.json\n"
    )

    sub = parser.add_subparsers(dest="command", required=True)

    # create-campaign
    p_create = sub.add_parser("create-campaign", help="Create a campaign")
    p_create.add_argument("--name", required=True, help="Campaign name")
    p_create.add_argument("--objective", default="conversions",
                          choices=OBJECTIVES, help="Campaign objective")
    p_create.add_argument("--daily-budget", type=float, required=True,
                          help="Daily budget in dollars")
    p_create.add_argument("--audience", help="Audience JSON string")
    p_create.add_argument("--images-tag",
                          help="TAGE image tag to pull creatives from")
    p_create.add_argument("--headline", required=True, help="Ad headline")
    p_create.add_argument("--body", required=True, help="Ad primary text")
    p_create.add_argument("--description", help="Link description")
    p_create.add_argument("--cta", choices=CTAS, default="LEARN_MORE",
                          help="Call to action button")
    p_create.add_argument("--output", help="Output JSON file path")

    # build-creatives
    p_build = sub.add_parser("build-creatives",
                             help="Build creatives from TAGE images")
    p_build.add_argument("--images-tag", help="TAGE image tag filter")
    p_build.add_argument("--platform", default="feed",
                         help="Target placement")
    p_build.add_argument("--headline", required=True, help="Ad headline")
    p_build.add_argument("--body", required=True, help="Ad body text")
    p_build.add_argument("--cta", choices=CTAS, default="LEARN_MORE",
                         help="CTA button")
    p_build.add_argument("--output", help="Output JSON file path")

    # generate-variants
    p_var = sub.add_parser("generate-variants",
                           help="Generate ad copy variants")
    p_var.add_argument("--headline", required=True, help="Seed headline")
    p_var.add_argument("--body", default="", help="Seed body text")
    p_var.add_argument("--variants", type=int, default=5,
                       help="Number of variants to generate")
    p_var.add_argument("--tone",
                       choices=["professional", "urgent", "casual", "benefit"],
                       default="professional", help="Copy tone")
    p_var.add_argument("--output", help="Output JSON file path")

    # validate
    p_val = sub.add_parser("validate", help="Validate a campaign config")
    p_val.add_argument("--config", required=True, help="Campaign JSON file")

    # export-bulk
    p_export = sub.add_parser("export-bulk",
                              help="Export campaign as bulk upload CSV")
    p_export.add_argument("--config", required=True,
                          help="Campaign JSON file")
    p_export.add_argument("--output", required=True,
                          help="Output CSV file path")

    # preview
    p_preview = sub.add_parser("preview", help="Preview campaign structure")
    p_preview.add_argument("--config", required=True,
                           help="Campaign JSON file")

    # specs
    sub.add_parser("specs", help="Show supported specs and limits")

    args = parser.parse_args()

    commands = {
        "create-campaign": cmd_create_campaign,
        "build-creatives": cmd_build_creatives,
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
