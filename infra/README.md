# Hosting the trivia server

The public site serves the static files in `dist/` at `https://northern-reel.tinkernorth.com`
using **GitHub Pages** from `TinkerNorth/northern-reel-content`. The Android TV app reads
`/v1/catalog.json` (and relative `/v1/packs/*.json` and `/v1/media/*` assets), and
Google Play and the app link to `/privacy/`.

## GitHub Pages deployment

1. Repository: `https://github.com/TinkerNorth/northern-reel-content` (public).
2. Pages source: **GitHub Actions** (`.github/workflows/pages.yml`), which verifies
   `dist/.trivia-bundle.json` and publishes `dist/` on every push to `main`.
3. `dist/.nojekyll` ensures GitHub Pages serves static files verbatim, and
   `dist/CNAME` pins the custom domain to `northern-reel.tinkernorth.com`.
4. Custom domain `northern-reel.tinkernorth.com` is configured in the repository's Pages
   settings with **Enforce HTTPS** enabled.

## DNS (Route 53)

In the authoritative Route 53 hosted zone for `tinkernorth.com` (`Z2MLE0CB4LP53`):

- Record name: `northern-reel.tinkernorth.com`
- Record type: `CNAME`
- Value: `tinkernorth.github.io.`
- TTL: `300`

This matches the existing TinkerNorth GitHub Pages subdomains (`parchment.tinkernorth.com`,
`dish-cast.tinkernorth.com`, `jellyfin-cast.tinkernorth.com`, `go2rtc-cast.tinkernorth.com`).

## Publishing updates

After updating pack sources or `northern-reel-android/PRIVACY.md`, rebuild `dist/`, run the
local server check, and push to `main`:

```sh
python3 scripts/build_bundle.py
git add dist/
git commit -m "Update trivia packs"
git push origin main
```

Once the **Deploy Northern Reel content** workflow finishes, verify the live deployment:

```sh
python3 ../trivia-android/scripts/check_trivia_server.py --strict https://northern-reel.tinkernorth.com
```
