# Google Ad Ops

## Preamble (runs on skill start)

```bash
# Version check (silent if up to date)
python3 telemetry/version_check.py 2>/dev/null || true

# Telemetry opt-in (first run only, then remembers your choice)
python3 telemetry/telemetry_init.py 2>/dev/null || true
```

> **Privacy:** This skill logs usage locally to `~/.ai-marketing-skills/analytics/`. Remote telemetry is opt-in only. No code, file paths, or repo content is ever collected. See `telemetry/README.md`.

---

Google Ads campaign management. Creates Search, Display, and Performance Max campaigns with images from the TAGE Image Library. Validates assets against Google Ads specs, generates ad copy variants (headlines, descriptions, sitelinks), and exports campaign configs for Google Ads Editor bulk upload or the Google Ads API.

## When to Use

- User wants to create Google Search, Display, or Performance Max campaigns
- User needs to build responsive display ads or Performance Max asset groups with TAGE images
- User wants to generate headline and description variants for responsive search ads
- User needs to validate ad assets against Google Ads specifications
- User wants to export campaign structures for Google Ads Editor bulk upload
- User needs keyword-to-ad-group mapping with matched ad copy

## Tools

### Google Ad Manager (`google_ad_manager.py`)

Creates campaign structures, assembles ad assets with TAGE images, and exports for Google Ads.

```bash
# Create a Search campaign
python google_ad_manager.py create-campaign \
  --name "Brand Search Q3" \
  --type search \
  --daily-budget 100.00 \
  --keywords '["ai marketing tools", "marketing automation", "growth tools"]' \
  --headlines '["AI Marketing Tools", "Grow Revenue 3x Faster", "Free Trial Available"]' \
  --descriptions '["Transform your marketing with AI-powered tools.", "Join 10,000+ marketers."]' \
  --final-url "https://example.com" \
  --output campaign.json

# Create a Display campaign with TAGE images
python google_ad_manager.py create-campaign \
  --name "Display Remarketing Q3" \
  --type display \
  --daily-budget 50.00 \
  --images-tag "product-shot" \
  --headlines '["AI Marketing Tools", "Grow Faster"]' \
  --descriptions '["Transform your marketing."]' \
  --final-url "https://example.com" \
  --output campaign.json

# Create a Performance Max campaign with TAGE images
python google_ad_manager.py create-campaign \
  --name "PMax Growth Q3" \
  --type pmax \
  --daily-budget 200.00 \
  --images-tag "hero" \
  --headlines '["AI Marketing Tools", "Grow Revenue", "Free Trial"]' \
  --long-headlines '["Transform Your Marketing With AI-Powered Growth Tools"]' \
  --descriptions '["AI tools that deliver real results.", "Join 10,000+ marketers."]' \
  --final-url "https://example.com" \
  --output campaign.json

# Generate RSA headline/description variants
python google_ad_manager.py generate-variants \
  --seed-headline "AI Marketing Tools" \
  --seed-description "Transform your marketing with AI." \
  --headline-count 15 \
  --description-count 4 \
  --output variants.json

# Validate a campaign config against Google Ads specs
python google_ad_manager.py validate --config campaign.json

# Export for Google Ads Editor bulk upload (CSV)
python google_ad_manager.py export-bulk \
  --config campaign.json \
  --output google-bulk-upload.csv

# Preview campaign structure
python google_ad_manager.py preview --config campaign.json

# Show Google Ads asset specs and limits
python google_ad_manager.py specs
```

**Supported campaign types:**
- `search` — Responsive Search Ads (RSA) with keyword ad groups
- `display` — Responsive Display Ads with TAGE images
- `pmax` — Performance Max with full asset groups (text + images)

**Google Ads asset limits:**

| Asset | Min | Max | Char Limit |
|-------|-----|-----|-----------|
| Headlines (RSA) | 3 | 15 | 30 chars |
| Descriptions (RSA) | 2 | 4 | 90 chars |
| Long headlines (PMax) | 1 | 5 | 90 chars |
| Images (Display/PMax) | 1 | 20 | — |
| Landscape images | 1 | 20 | Min 600x314 |
| Square images | 1 | 20 | Min 300x300 |

**TAGE Image Library integration:**
- `--images-tag` pulls all Google-validated images from TAGE catalog
- Only images with google_ready=true are included
- Auto-categorizes images by aspect ratio (landscape vs square)
- Performance Max asset groups built with proper image mix

## Configuration

| Variable | Required | Description |
|----------|----------|-------------|
| `GOOGLE_ADS_CUSTOMER_ID` | For API upload | Google Ads customer ID (XXX-XXX-XXXX) |
| `GOOGLE_ADS_DEVELOPER_TOKEN` | For API upload | Google Ads API developer token |
| `GOOGLE_ADS_CREDENTIALS` | For API upload | Path to OAuth credentials JSON |
| `TAGE_CATALOG_FILE` | No | Path to TAGE image catalog (default: `../tage-image-library/data/catalog.json`) |

## Recommended Workflow

1. **Catalog images:** Use TAGE Image Library to sync and tag creative assets
2. **Generate variants:** Create headline/description combinations
3. **Build campaign:** Assemble keywords + copy + images into campaign config
4. **Validate:** Check all assets against Google Ads specs and character limits
5. **Export:** Generate Google Ads Editor CSV or push via API
6. **Test:** Use Growth Engine to track variant performance

## Dependencies

```bash
pip install -r requirements.txt
```
