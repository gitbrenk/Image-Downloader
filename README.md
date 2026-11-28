# Image Downloader

Downloads images from a web page and the pages it links to.

## Run

Double-click `launch.bat`. On first run it offers to install Miniconda (if missing) and to create the app's Python environment in `env\`.

## Options

- **URL**: the start page.
- **Folder**: where images are saved.
- **Min width / height**: images smaller than this (in pixels) are skipped.
- **Depth**: 1 is the start page only, 3 by default.
- **Allow cross-domain**: also follow links and download images on other domains (e.g. CDNs).
- **Only follow links containing**: optional. Keeps the crawl focused, e.g. enter a gallery id to stay within that gallery's pages.

If a file with the same name already exists, you are asked to Replace, Skip or Skip all.

**Open folder** opens the target folder. **Convert to PNG** converts every non-PNG image in the target folder (not only downloaded ones) to PNG, then asks whether to delete the originals.

SVG images, CSS background images and lazy-loaded `data-src` images are not downloaded.
