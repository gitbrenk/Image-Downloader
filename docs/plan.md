# Image Downloader - Plan

## Technology

- **Python 3.15 with Tkinter** for the UI (Tkinter ships with Python, gives a native folder picker).
- Libraries: `httpx` (HTTP), `beautifulsoup4` (HTML parsing), `Pillow` (read image dimensions).
- **Conda** manages the app's own Python environment, created inside the app folder (`env\`). Packages come from conda-forge, listed in `environment.yml`.
- No installer. The user double-clicks `launch.bat`.

Why Python: the app is small and mostly HTTP and HTML parsing, where Python is the most concise. A .NET single-file exe was considered, but it needs a build step and more code for the same result.

## Launch flow (`launch.bat`)

1. Find conda, either on PATH or in the default Miniconda location (`%USERPROFILE%\miniconda3`). If it is not found, ask "Conda is required. Install Miniconda now? (Y/N)". On Y, run `winget install Anaconda.Miniconda3`.
2. If `env\` does not exist, ask "Create the app's Python environment (Python 3.15, httpx, beautifulsoup4, Pillow)? (Y/N)". On Y, run `conda env create -p .\env -f environment.yml`.
3. Start the app with `env\pythonw.exe app.py`, so no console window opens.

## UI (single window)

| Control | Default |
|---|---|
| URL text field | empty |
| Output folder field + Browse button | user's Pictures folder |
| Minimum width (px) | 800 |
| Minimum height (px) | 800 |
| Crawl depth | 3 |
| Checkbox: allow cross-domain | checked |
| Only follow links containing | empty (follow all) |
| Download and Stop buttons | |
| Open folder button | opens the target folder in Explorer |
| Convert to PNG button | converts non-PNG images in the folder (skipping those with a same-named PNG), then asks to delete originals; greyed out when there is nothing to convert or a task is running |
| Results area | thumbnails (max 128 px) of the images in the folder, loaded one per UI tick when the folder changes; new downloads are appended, and the view refreshes when a crawl or conversion finishes |
| Status line | current page, errors, and the final summary |

The crawl runs in a background thread so the window stays responsive. Download is disabled while a crawl is running. Stop sets a flag that the crawler checks before each request, so it finishes the current download and then ends.

## Crawl logic

- Breadth-first crawl starting from the URL. Level 1 is the start page, level 2 is pages it links to, and so on up to the depth setting.
- Each page is visited once (a visited set of normalised URLs).
- Links to follow: `<a href>` pointing to HTML pages over http/https.
- Images to collect: `<img src>` and the largest candidate in `srcset`.
- Cross-domain off: only follow links and download images on the same host as the start URL. Cross-domain on: no host restriction.
- Each image URL is downloaded once. The bytes are opened with Pillow, and the image is saved only if its width and height meet the minimum. Otherwise it is skipped.
- Filename: the last part of the URL path. If the name already exists in the folder, the user is asked to Replace, Skip or Skip all.
- Optional link filter: only links containing the given text are followed. Pages are streamed so non-HTML links are not downloaded.

## Files

```
launch.bat
environment.yml
app.py          # UI + crawler (single file, ~200 lines)
README.md
docs/plan.md
```

## Testing

- Manual test against a few real sites (one with thumbnails, one that serves images from a CDN).
- Check depth 1 vs 3, cross-domain on vs off, and that the minimum-size filter skips small images.

## Open questions for review

1. **Minimum size** (resolved): it is the image's width and height in pixels.
2. **Cross-domain** (resolved): applies to both followed links and images. Images on another domain (e.g. a CDN) are skipped unless the box is checked.
3. **Depth meaning** (resolved): depth 1 is the start page only.
4. **Stop button** (resolved): included.
5. **CSS background images and lazy-loaded `data-src`** (resolved): out of scope.
