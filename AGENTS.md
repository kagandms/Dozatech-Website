# Agent Instructions — DOZATECH Website

## Environment & Dependencies
- Node.js 20 (`npm ci --ignore-scripts`, `package-lock.json`) for Tailwind CSS 3 + Python 3.11+ for static build (`build.py`).
- Default / production branch: `главно` (hosted on Vercel at `https://dozatech.com.tr`).

## Commands
| Task | Command |
|------|---------|
| Build static site into `dist/` | `npm run build` |
| Build & verify routes (CI check) | `npm test` |
| Preview built site locally (`:4173`) | `npm run preview` |

## External References
| Need | File |
|------|------|
| Overview & production domain info | `README.md` |
| Business context | `docs/business-context.md` |
| SEO roadmap | `docs/seo-roadmap.md` |
| Domain release notes | `docs/vercel-domain-release-note.md` |
| CI workflow | `.github/workflows/main.yml` |

## Key Conventions & Invariants
- Edit source templates/assets (`src/`, root `.html`, `assets/`) and regenerate `dist/` with `npm run build`; do not hand-edit generated output in `dist/`.
- Run `npm test` (`build.py` + `scripts/verify-build.py`) before committing; CI validates the full build and route checks.
- Preserve `vercel.json` security headers (HSTS, CSP, frame/content policies), `www` → apex redirects, `CNAME`, and `robots.txt`.
- Keep user-facing copy in Turkish and aligned with DOZATECH's industrial hygiene/dosing domain.
