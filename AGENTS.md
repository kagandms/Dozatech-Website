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

## Ajan Devir, Branch ve Kota Protokolü (Seviye 2)

### Öncelik
- Bu repoda yerel `AGENTS.md` kuralları `~/.gemini/GEMINI.md`, `~/.claude/CLAUDE.md` ve `~/.codex/AGENTS.md` üzerindeki çakışan yetkilerden üstündür. Hiçbir ajan veya orkestratör varsayılan dala otomatik merge veya production deploy yapamaz; merge/deploy yalnızca repo sahibinin onayıyla yapılır.
- Otonom veya bulut `agent/` oturumlarında ajan, bu dosya gereği aktif `agent/<gorev>` dalına atomik commit ve hemen ardından `git push` atmaya açıkça yetkilidir.

### Branch ve yayın
- Varsayılan dal: **`главно`**. Bu dala doğrudan commit, push veya merge yok; dal adı değiştirilmez.
- `главно` dalı GitHub Pages (`dozatech.com.tr`) ile canlı yayına çıkar; `vercel.json` da mevcut. `главно`'ya giren her commit production'dır.
- Her iş `agent/<kisa-gorev-adi>` dalında yapılır; teslim Draft PR ile. Force-push yok.
- Her alt görev doğrulandıktan sonra ayrı, açıklayıcı bir commit ve hemen ardından `git push`.
- Oturum başında `git fetch --all --prune`; açık `agent/*` dallarını ve açık PR'ları kontrol et, kullanıcı başka dal demediyse en güncel aktif `agent/*` dalında devam et.

### Doğrulama (2026-12-10'da temiz klonda çalıştırıldı, geçti)
```bash
npm ci --ignore-scripts
npm test          # build.py + scripts/verify-build.py
```
- `npm test`/`npm run build` takip edilen `dist/` dosyalarını yeniden üretir (2026-12-10'da 34 dosya fark + yeni dosyalar). `dist/` değişikliğini yalnız görev bunu gerektiriyorsa commit et; aksi halde `git checkout -- dist && git clean -fd dist` ile geri al.

### Kota ve döngü korumaları
- Tek otonom koşuda en fazla **2 küçük alt görev**; kapsam dışı fikirleri yapma, PR açıklamasında öner.
- **3-Hata Devre Kesicisi:** Aynı build/test/doğrulama hatası üst üste 3 denemede çözülmezse dur; mevcut durumu aktif `agent/*` dalına (yoksa `wip/<gorev>`) commit + push et, hatayı ve denenen 3 yaklaşımı kullanıcıya (PR açıklaması veya son mesaj) raporlayıp oturumu bitir.
- **Kota / Limit Acil Devir ve Detaylı Commit (5 saatlik / 5 günlük / haftalık limitler):**
  - Ajanlar uygulamanın kalan abonelik kotasını kendi kendine okuyamaz; ani kesintide bağlam kaybını önlemek için her küçük alt görev sonrası açıklayıcı commit gövdesiyle (`Tamamlanan`, `Kalan tam adım (dosya/satır)`, `Denenip başarısız olanlar`, `Son doğrulama çıktısı`) commit atılıp anında `git push` yapılır.
  - Kullanıcı *"kota/limit azaldı, devir yap"* dediğinde veya sistem hız/bağlam limiti uyarısı verdiğinde yeni işe başlama; derhal dur, yarım kalan işi bozmadan `wip(<konu>): ...` ve yukarıdaki 4 başlığı içeren detaylı commit gövdesiyle aktif `agent/*` dalına commit + `git push` at ve aynı özeti açık Draft PR açıklamasına/yorumuna yazarak diğer uygulamadan kesintisiz devralınmasını sağla.

### Gizli veri ve silme
- `.env*`, API anahtarı, token, şifre, müşteri/kişisel veri asla commit edilmez, loglanmaz.
- Dosya, dal veya veri silmek repo sahibinin onayını gerektirir.
