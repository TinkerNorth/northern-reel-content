# Hosting the trivia server

The public site serves the static files in `dist/` at `https://trivia.tinkernorth.com`
using **GitHub Pages** from `TinkerNorth/trivia-content`. The Android TV app reads
`/v1/catalog.json` (and relative `/v1/packs/*.json` and `/v1/media/*` assets), and
Google Play and the app link to `/privacy/`.

## GitHub Pages deployment

1. Repository: `https://github.com/TinkerNorth/trivia-content` (public).
2. Pages source: **GitHub Actions** (`.github/workflows/pages.yml`), which verifies
   `dist/.trivia-bundle.json` and publishes `dist/` on every push to `main`.
3. `dist/.nojekyll` ensures GitHub Pages serves static files verbatim, and
   `dist/CNAME` pins the custom domain to `trivia.tinkernorth.com`.
4. Custom domain `trivia.tinkernorth.com` is configured in the repository's Pages
   settings with **Enforce HTTPS** enabled.

## DNS (Route 53)

In the authoritative Route 53 hosted zone for `tinkernorth.com` (`Z2MLE0CB4LP53`):

- Record name: `trivia.tinkernorth.com`
- Record type: `CNAME`
- Value: `tinkernorth.github.io.`
- TTL: `300`

This matches the existing TinkerNorth GitHub Pages subdomains (`parchment.tinkernorth.com`,
`dish-cast.tinkernorth.com`, `jellyfin-cast.tinkernorth.com`, `go2rtc-cast.tinkernorth.com`).

## Publishing updates

After updating pack sources or `trivia-android/PRIVACY.md`, rebuild `dist/`, run the
local server check, and push to `main`:

```sh
python3 scripts/build_bundle.py
git add dist/
git commit -m "Update trivia packs"
git push origin main
```

Once the **Deploy Trivia content** workflow finishes, verify the live deployment:

```sh
python3 ../trivia-android/scripts/check_trivia_server.py --strict https://trivia.tinkernorth.com
```
