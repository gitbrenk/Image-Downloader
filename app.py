import ctypes
import os
import queue
import re
import threading
import tkinter as tk
from collections import deque
from io import BytesIO
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk
from urllib.parse import unquote, urldefrag, urljoin, urlparse

import httpx
from bs4 import BeautifulSoup
from PIL import Image, ImageTk, UnidentifiedImageError

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) ImgDownloader/1.0"}


def largest_from_srcset(srcset):
    best, best_size = None, -1.0
    for candidate in srcset.split(","):
        parts = candidate.split()
        if not parts:
            continue
        size = float(parts[1][:-1]) if len(parts) > 1 else 1.0
        if size > best_size:
            best, best_size = parts[0], size
    return best


def save_path(out_dir, url, image):
    name = re.sub(r'[<>:"/\\|?*]', "_", unquote(Path(urlparse(url).path).name)) or "image"
    path = out_dir / name
    return path if path.suffix else path.with_suffix("." + image.format.lower())


def crawl(start_url, out_dir, min_w, min_h, depth, cross_domain, link_filter, log, ask, stop):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    host = None
    visited, seen_images = set(), set()
    pages = deque([(start_url, 1)])
    saved = 0
    skip_all = False

    def allowed(url):
        return urlparse(url).scheme in ("http", "https") and (cross_domain or urlparse(url).hostname == host)

    with httpx.Client(follow_redirects=True, timeout=20, headers=HEADERS) as client:
        while pages and not stop.is_set():
            url, level = pages.popleft()
            if url in visited:
                continue
            visited.add(url)
            try:
                # Stream so non-HTML links (e.g. full-size image files) are not downloaded just to be skipped.
                with client.stream("GET", url) as response:
                    response.raise_for_status()
                    if "text/html" not in response.headers.get("content-type", ""):
                        continue
                    response.read()
            except httpx.HTTPError as e:
                log(f"Page error: {url} ({str(e).splitlines()[0]})")
                continue
            if host is None:
                host = response.url.host
            log(f"Page (level {level}): {url}")
            soup = BeautifulSoup(response.text, "html.parser")

            for img in soup.find_all("img"):
                src = largest_from_srcset(img["srcset"]) if img.get("srcset") else img.get("src")
                if not src:
                    continue
                img_url = urldefrag(urljoin(str(response.url), src)).url
                if img_url in seen_images or not allowed(img_url):
                    continue
                seen_images.add(img_url)
                if stop.is_set():
                    break
                try:
                    data = client.get(img_url)
                    data.raise_for_status()
                    image = Image.open(BytesIO(data.content))
                except UnidentifiedImageError:
                    continue
                except (httpx.HTTPError, OSError) as e:
                    log(f"Image error: {img_url} ({str(e).splitlines()[0]})")
                    continue
                if image.width < min_w or image.height < min_h:
                    continue
                path = save_path(out_dir, img_url, image)
                if path.exists():
                    answer = "skip" if skip_all else ask(path.name)
                    skip_all = answer == "skip all" or skip_all
                    if answer != "replace":
                        continue
                path.write_bytes(data.content)
                saved += 1
                log(path)

            if level < depth:
                for a in soup.find_all("a", href=True):
                    link = urldefrag(urljoin(str(response.url), a["href"])).url
                    if link not in visited and allowed(link) and link_filter in link:
                        pages.append((link, level + 1))

    log(f"{'Stopped' if stop.is_set() else 'Done'}. {saved} images saved, {len(visited)} pages visited.")


READABLE = {ext for ext, fmt in Image.registered_extensions().items() if fmt in Image.OPEN}


def image_files(folder):
    folder = Path(folder)
    return sorted(p for p in folder.iterdir() if p.suffix.lower() in READABLE) if folder.is_dir() else []


def non_png_images(folder):
    # Images in the folder that are not PNG and have no PNG with the same name yet.
    return [p for p in image_files(folder) if p.suffix.lower() != ".png" and not p.with_suffix(".png").exists()]


def convert_to_png(folder, log, confirm, stop):
    converted = []
    for source in non_png_images(folder):
        if stop.is_set():
            break
        target = source.with_suffix(".png")
        try:
            with Image.open(source) as image:
                (image.convert("RGB") if image.mode == "CMYK" else image).save(target, save_all=True)
        except OSError as e:
            target.unlink(missing_ok=True)
            log(f"Convert error: {source.name} ({e})")
            continue
        converted.append(source)
        log(f"Converted {len(converted)}: {target.name}")

    summary = f"{'Stopped' if stop.is_set() else 'Done'}. {len(converted)} images converted to PNG"
    log(summary + ".")
    if converted and confirm(f"{len(converted)} images converted to PNG.\n\nDelete the original images?"):
        for source in converted:
            source.unlink()
        log(summary + f". {len(converted)} originals deleted.")


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Image Downloader")
        self.messages = queue.Queue()
        self.stop = threading.Event()
        self.worker = None

        self.url = tk.StringVar()
        self.folder = tk.StringVar(value=str(Path.home() / "Pictures"))
        self.min_w = tk.IntVar(value=800)
        self.min_h = tk.IntVar(value=800)
        self.depth = tk.IntVar(value=3)
        self.cross_domain = tk.BooleanVar(value=True)
        self.link_filter = tk.StringVar()

        form = ttk.Frame(self, padding=10)
        form.pack(fill="x")
        form.columnconfigure(1, weight=1)
        ttk.Label(form, text="URL").grid(row=0, column=0, sticky="w", pady=3)
        ttk.Entry(form, textvariable=self.url).grid(row=0, column=1, columnspan=2, sticky="ew")
        ttk.Label(form, text="Folder").grid(row=1, column=0, sticky="w", pady=3)
        ttk.Entry(form, textvariable=self.folder).grid(row=1, column=1, sticky="ew")
        ttk.Button(form, text="Browse...", command=self.browse).grid(row=1, column=2, padx=(5, 0))
        ttk.Label(form, text="Only follow links containing (optional)").grid(row=2, column=0, columnspan=3, sticky="w")
        ttk.Entry(form, textvariable=self.link_filter).grid(row=3, column=0, columnspan=3, sticky="ew", pady=(0, 3))

        options = ttk.Frame(form)
        options.grid(row=4, column=0, columnspan=3, sticky="w", pady=3)
        for label, var, low, high in (
            ("Min width (px)", self.min_w, 0, 10000),
            ("Min height (px)", self.min_h, 0, 10000),
            ("Depth", self.depth, 1, 10),
        ):
            ttk.Label(options, text=label).pack(side="left")
            ttk.Spinbox(options, textvariable=var, from_=low, to=high, width=6).pack(side="left", padx=(3, 12))
        ttk.Checkbutton(options, text="Allow cross-domain", variable=self.cross_domain).pack(side="left")

        buttons = ttk.Frame(form)
        buttons.grid(row=5, column=0, columnspan=3, sticky="w", pady=(6, 0))
        self.start_button = ttk.Button(buttons, text="Download", command=self.start)
        self.start_button.pack(side="left")
        self.stop_button = ttk.Button(buttons, text="Stop", command=self.stop.set, state="disabled")
        self.stop_button.pack(side="left", padx=5)
        ttk.Button(buttons, text="Open folder", command=self.open_folder).pack(side="left", padx=(20, 0))
        self.convert_button = ttk.Button(buttons, text="Convert to PNG", command=self.convert)
        self.convert_button.pack(side="left", padx=5)

        self.status = tk.StringVar()
        ttk.Label(self, textvariable=self.status, anchor="w").pack(side="bottom", fill="x", padx=10, pady=(0, 6))
        self.thumbs = scrolledtext.ScrolledText(self, height=24, width=100, cursor="arrow", state="disabled")
        self.thumbs.pack(fill="both", expand=True, padx=10, pady=(0, 6))
        self.thumb_images = []
        self.load_job = None

        self.folder.trace_add("write", lambda *_: self.refresh_folder())
        self.refresh_folder()
        self.poll()

    def refresh_folder(self):
        self.update_convert_button()
        self.show_folder()

    def show_folder(self):
        # Load existing thumbnails one per event-loop tick so the window stays responsive for large folders.
        if self.load_job:
            self.after_cancel(self.load_job)
        self.thumbs.config(state="normal")
        self.thumbs.delete("1.0", "end")
        self.thumbs.config(state="disabled")
        self.thumb_images.clear()
        self.load_job = self.after(1, self.load_next, iter(image_files(self.folder.get())))

    def load_next(self, files):
        path = next(files, None)
        if path is None:
            self.load_job = None
            return
        try:
            self.add_thumbnail(path)
        except (OSError, Image.DecompressionBombError):
            pass
        self.load_job = self.after(1, self.load_next, files)

    def browse(self):
        folder = filedialog.askdirectory(initialdir=self.folder.get())
        if folder:
            self.folder.set(folder)

    def start(self):
        try:
            args = (self.url.get().strip(), self.folder.get(), self.min_w.get(), self.min_h.get(),
                    self.depth.get(), self.cross_domain.get(), self.link_filter.get().strip())
        except tk.TclError:
            self.status.set("Min width, min height and depth must be whole numbers.")
            return
        self.run_worker(crawl, *args, self.messages.put, lambda name: self.call_ui(lambda: self.ask_replace(name)))

    def convert(self):
        confirm = lambda text: self.call_ui(lambda: messagebox.askyesno("Delete originals", text, parent=self))
        self.run_worker(convert_to_png, self.folder.get(), self.messages.put, confirm)

    def run_worker(self, target, *args):
        self.stop.clear()
        self.start_button.config(state="disabled")
        self.convert_button.config(state="disabled")
        self.stop_button.config(state="normal")
        self.worker = threading.Thread(target=target, args=(*args, self.stop), daemon=True)
        self.worker.start()

    def call_ui(self, fn):
        # Called from the worker thread: run fn on the UI thread and wait for its result.
        reply = queue.Queue()
        self.messages.put((fn, reply))
        return reply.get()

    def open_folder(self):
        folder = Path(self.folder.get())
        folder.mkdir(parents=True, exist_ok=True)
        os.startfile(folder)

    def update_convert_button(self):
        idle = self.worker is None and non_png_images(self.folder.get())
        self.convert_button.config(state="normal" if idle else "disabled")

    def ask_replace(self, name):
        dialog = tk.Toplevel(self)
        dialog.title("File exists")
        dialog.transient(self)
        dialog.resizable(False, False)
        answer = tk.StringVar(value="skip")
        ttk.Label(dialog, text=f"{name} already exists in the folder.", padding=15).pack()
        row = ttk.Frame(dialog, padding=(15, 0, 15, 15))
        row.pack()
        for label in ("Replace", "Skip", "Skip all"):
            ttk.Button(row, text=label, command=lambda a=label.lower(): (answer.set(a), dialog.destroy())).pack(
                side="left", padx=4)
        self.tk.call("tk::PlaceWindow", dialog, "widget", self)
        dialog.grab_set()
        self.wait_window(dialog)
        return answer.get()

    def poll(self):
        while not self.messages.empty():
            message = self.messages.get()
            if isinstance(message, Path):
                self.add_thumbnail(message)
                self.thumbs.see("end")
            elif isinstance(message, tuple):
                fn, reply = message
                reply.put(fn())
            else:
                self.status.set(message)
        if self.worker and not self.worker.is_alive():
            self.worker = None
            self.start_button.config(state="normal")
            self.stop_button.config(state="disabled")
            self.refresh_folder()
        self.after(100, self.poll)

    def add_thumbnail(self, path):
        with Image.open(path) as image:
            image.thumbnail((128, 128))
            photo = ImageTk.PhotoImage(image)
        self.thumb_images.append(photo)
        self.thumbs.config(state="normal")
        self.thumbs.image_create("end", image=photo, padx=4, pady=4)
        self.thumbs.config(state="disabled")


if __name__ == "__main__":
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
    App().mainloop()
