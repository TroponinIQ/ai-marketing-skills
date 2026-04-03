# Meta Ad Ops

## Preamble (runs on skill start)

```bash
# Version check (silent if up to date)
python3 telemetry/version_check.py 2>/dev/null || true

# Telemetry opt-in (first run only, then remembers your choice)
python3 telemetry/telemetry_init.py 2>/dev/null || true
```

> **Privacy:** This skill logs usage locally to `~/.ai-marketing-skills/analytics/`. Remote telemetry is opt-in only. No code, file paths, or repo content is ever collected. See `telemetry/README.md`.

---

Meta (Facebook/Instagram) ad campaign management. Creates campaigns, ad sets, and ad creatives with images from the TAGE Image Library. Validates creatives against Meta's ad specs, generates ad copy variants, and exports campaign configs ready for upload to Meta Ads Manager or the Marketing API.

## When to Use

- User wants to create Meta/Facebook/Instagram ad campaigns
- User needs to build ad creatives using images from the TAGE Image Library
- User wants to generate multiple ad copy variants for A/B testing
- User needs to validate ad creatives against Meta's specs before launching
- User wants to export campaign structures for Meta Ads Manager bulk upload
- User needs to plan ad sets with audience targeting and budget allocation

## Tools

### Meta Ad Manager (`meta_ad_manager.py`)

Creates campaign structures, assembles ad creatives with TAGE images, and exports for Meta Ads.

```bash
# Create a campaign with ad creatives from TAGE Image Library
python meta_ad_manager.py create-campaign \
  --name "Summer Sale Q3" \
  --objective conversions \
  --daily-budget 50.00 \
  --audience '{"age_min": 25, "age_max": 55, "interests": ["digital marketing"]}' \
  --images-tag "summer-sale" \
  --headline "Transform Your Marketing" \
  --body "AI-powered tools that deliver real results." \
  --cta "LEARN_MORE" \
  --output campaign.json

# Generate multiple ad copy variants for testing
python meta_ad_manager.py generate-variants \
  --headline "Transform Your Marketing" \
  --body "AI-powered tools that deliver real results." \
  --variants 5 \
  --tone professional \
  --output variants.json

# Build ad creatives from TAGE catalog images
python meta_ad_manager.py build-creatives \
  --images-tag "product-shot" \
  --platform feed \
  --headline "Your headline here" \
  --body "Your body copy" \
  --cta "SHOP_NOW" \
  --output creatives.json

# Validate a campaign config against Meta specs
python meta_ad_manager.py validate --config campaign.json

# Export campaign for Meta Ads Manager bulk upload (CSV)
python meta_ad_manager.py export-bulk \
  --config campaign.json \
  --output meta-bulk-upload.csv

# Preview campaign structure
python meta_ad_manager.py preview --config campaign.json

# List supported objectives, CTAs, and placements
python meta_ad_manager.py specs
```

**Supported campaign objectives:**
`awareness`, `traffic`, `engagement`, `leads`, `app_promotion`, `sales`, `conversions`

**Supported CTAs:**
`LEARN_MORE`, `SHOP_NOW`, `SIGN_UP`, `BOOK_NOW`, `CONTACT_US`, `DOWNLOAD`, `GET_OFFER`, `GET_QUOTE`, `SUBSCRIBE`, `APPLY_NOW`, `WATCH_MORE`

**Supported placements:**
`feed`, `stories`, `reels`, `right_column`, `instant_articles`, `marketplace`, `search`, `instagram_feed`, `instagram_stories`, `instagram_reels`, `instagram_explore`, `audience_network`

**TAGE Image Library integration:**
- `--images-tag` pulls all images from TAGE catalog matching that tag
- Only images passing Meta validation (meta_ready=true) are included
- Images auto-cropped/recommended for placement-optimal ratios
- Multiple images = automatic carousel ad format

## Configuration

| Variable | Required | Description |
|----------|----------|-------------|
| `META_AD_ACCOUNT_ID` | For API upload | Meta Ads account ID (act_XXXXXXXXX) |
| `META_ACCESS_TOKEN` | For API upload | Meta Marketing API access token |
| `TAGE_CATALOG_FILE` | No | Path to TAGE image catalog (default: `../tage-image-library/data/catalog.json`) |

## Recommended Workflow

1. **Catalog images:** Use TAGE Image Library to sync and tag creative assets
2. **Generate variants:** Create multiple headline/body copy combinations
3. **Build creatives:** Assemble images + copy into ad creative configs
4. **Validate:** Check all creatives against Meta specs
5. **Export:** Generate bulk upload CSV or push via API
6. **Test:** Use Growth Engine to track variant performance

## Dependencies

```bash
pip install -r requirements.txt
```
