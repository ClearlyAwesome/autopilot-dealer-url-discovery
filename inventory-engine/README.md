# Auto Pilot inventory engine pilot

## Scope
Separate development-only inventory pipeline. Existing discovery workflows and production application remain unchanged. No paid requests, deployment, secret collection or scheduled live crawling in this phase.

## Source integration
Input: results/discoveries.csv, verified columns Sheet Row, Source ID, Dealership, Website, New Inventory URL, Used Inventory URL, Checked At UTC, Status. Treat URL counts as candidates, not verified dealers or vehicles. Preserve source IDs and provenance, reconcile duplicates, classify SRPs vs individual VDPs. A discovered URL is not authorization. Maintain independent source registry with evidence of permitted automation, scope and expiry; unknown sources are not fetched.

## Milestones
- [x] Inspect repository and discovery progress.
- [x] Add offline JSON-LD normalization prototype and synthetic tests.
- [ ] Build CSV import and canonical dealer IDs; select a stratified 100-dealer candidate cohort (major platforms plus independents).
- [ ] Add permission review and source registry; obtain approved samples from eligible sources; inspect existing audit failures.
- [ ] Build HTML JSON-LD extraction and feed adapters, platform detection, structured diagnostics and conservative retrieval for approved sources only. No evasion of CAPTCHA/WAF/robots restrictions. Explicit blocks stop retrieval pending permission; rate limits back off. Do not automatically switch transport after a block.
- [ ] Add VIN check-digit and vPIC validation, source-level observations, field quality checks, PostgreSQL staging, durable queue and freshness states. Never infer sale or removal from empty, blocked, partial or failed snapshots.
- [ ] Compare against approved dealer reports or licensed samples; request Foureyes sample and quote including consumer display rights, and HomeNet syndication options via existing partnership channels. No purchase or commercial commitment without approval.
- [ ] Pilot up to 100 approved dealers for 30 days, initially smaller batches. Expand to 1,000 then 10,000 only after quality and cost gates. Paid providers disabled by default; establish approved hard spend cap before enabling.
- [ ] Connect to Replit staging read-only search API after review; production release requires separate approval.

## Pilot quality gates
99% VIN precision and 95% VIN recall against same-day ground truth, 98% price accuracy, 95% of eligible sites refreshed within 24 hours, zero unexplained zero-inventory results treated as valid snapshots, zero repeated attempts against explicit blocks, source provenance on every record. Report blocked and unapproved sources separately and include all candidate dealers in coverage denominator. No production publication based on synthetic data.

## Current prototype
Node.js 20+ dependency-free offline normalization of already obtained structured JSON-LD payloads; no network access. Run `node inventory-engine/normalize.test.mjs`. Prototype validates VIN syntax only; it does not check VIN checksum, decode vehicles, extract HTML, establish source rights, confirm availability, handle pagination or create complete snapshots. Permission flag is a placeholder for a verified registry; not proof of permission. Classification accepts a challenge signal from a future detector. Duplicate conflicts are quarantined by omission and count for now. Do not use this module alone to declare current inventory.

## Baseline
2026-12-11 progress.json: 97,645 directory records checked, 7,287 new and 10,746 used URLs, 6,586 with both. These are not live inventory counts. The discovery repository is public; do not commit credentials, nonpublic feeds, or production data.

## December 11 follow-up
- GitHub offline run 48920316978 passed with Scrapy, Extruct, VIN checksum, structured HTML, photo permission, new/used classification, CSV intake and state geography checks. These are not live inventory tests.
- The source registry remains empty. Do not convert directory candidates into authorized collection sources without documented scope.
- Added a separate one-shot evaluation of the public read-only Ole Ben Franklin Motors inventory API, documented at https://olebenfranklinmotors.com/developers. The evaluation emits aggregate diagnostics only, no listing data, no photos, no leads, no retries, no scheduled recurrence. A successful read would establish technical accessibility, not a commercial republication license. Stop if blocked or rate limited.
- Remora's published agent inventory interface is a potential next integration; no bulk commercial rights established. No HomeNet outreach or paid provider dependencies.
