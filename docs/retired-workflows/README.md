# Retired GitHub Actions workflows

Retired 2026-12-25 from main. These original YAMLs are retained byte-for-byte for review and recovery. They are outside .github/workflows, so GitHub Actions cannot schedule or execute them from main. Restore deliberately only if needed.

| Workflow | Retirement reason |
| --- | --- |
| archive-pilot.yml | Common Crawl historical-only pilot; remote index connectivity failures; historical candidates were never written into production. |
| dmv-acquire.yml | State licensing staging is already performed by national-seed.yml. |
| dmv-overture-match.yml | Cross matching is already performed by national-seed.yml. |
| national-diagnostics.yml | The same diagnostics run as part of integrity.yml. |
| parallel-integration.yml | One-off parallel research path duplicated by the normal discovery worker; its scripts and committed results remain. |

Active main workflows: discover.yml (directory URLs and phone observations), national-seed.yml (candidate and licensing staging), contact-research.yml (independent contact evidence), integrity.yml (read-only quality checks). No source scripts, datasets, reports, result files, workflow runs, or Actions artifacts were deleted. Existing Actions artifacts remain subject to their original retention periods. Historical experimental branches are not rewritten. The production app is not modified by this cleanup.
