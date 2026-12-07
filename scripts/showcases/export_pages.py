"""
Export the 3D views of the showcases to HTML pages, for the website.

Each showcase is run as a script, with VolumeModel.babylonjs saving its page in the output folder instead of opening
it in a web browser. The files written by the showcases (STEP exports...) go to a temporary folder. An index page
lists the pages of each showcase, and a sitemap lists the pages for search engines.

Usage: python scripts/showcases/export_pages.py OUTPUT_FOLDER [BASE_URL]

BASE_URL is the URL of the output folder on the website, for the sitemap: https://design3d.app/showcases/ by default.
"""

import html
import os
import re
import runpy
import sys
import tempfile
import time
import unicodedata

import matplotlib

# Non-interactive backend: the plots of the showcases must not open windows
matplotlib.use("Agg")

from design3d.core import VolumeModel  # noqa: E402

SHOWCASES_FOLDER = os.path.dirname(os.path.abspath(__file__))

# Title of each showcase and its script, relative to this folder
SHOWCASES = {
    "63/20 kV substation on real plots": "substation/substation.py",
    "Double-deck high-speed train": "high_speed_train/high_speed_train.py",
    "Motorcycle": "motorcycle_design.py",
}

# Visit statistics with GoatCounter, like the pages of the documentation (html_js_files in docs/source/conf.py)
ANALYTICS_SCRIPT = (
    '<script data-goatcounter="https://design3d.goatcounter.com/count" async src="https://gc.zgo.at/count.js">'
    "</script>\n"
)


def add_analytics(page: str) -> str:
    """Add the script of the visit statistics at the end of the head of an HTML page."""
    return page.replace("</head>", ANALYTICS_SCRIPT + "</head>", 1)


def slug(name: str) -> str:
    """File name of a page from the name of its model: ASCII, lowercase, words joined by hyphens."""
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-") or "model"


def export_showcase(script: str, output_folder: str) -> list[tuple[str, str]]:
    """
    Run a showcase and save the pages of its 3D views.

    :return: the name of the model and the file name of each page, in the order of the views.
    """
    pages = []

    def save_page(model, *args, **kwargs):
        file_name = f"{slug(model.name)}.html"
        file_path = os.path.join(output_folder, file_name)
        model.save_babylonjs_to_file(file_path, merge_meshes=kwargs.get("merge_meshes", True))
        with open(file_path, encoding="utf-8") as file:
            page = file.read()
        with open(file_path, "w", encoding="utf-8") as file:
            file.write(add_analytics(page))
        pages.append((model.name, file_name))
        return file_name

    script_path = os.path.join(SHOWCASES_FOLDER, script)
    original_babylonjs = VolumeModel.babylonjs
    original_cwd = os.getcwd()
    VolumeModel.babylonjs = save_page
    # Like the python interpreter, make the modules next to the script importable
    sys.path.insert(0, os.path.dirname(script_path))
    try:
        with tempfile.TemporaryDirectory() as work_folder:
            os.chdir(work_folder)
            runpy.run_path(script_path, run_name="__main__")
    finally:
        os.chdir(original_cwd)
        sys.path.pop(0)
        VolumeModel.babylonjs = original_babylonjs
        matplotlib.pyplot.close("all")
    return pages


def index_page(showcases_pages: dict[str, list[tuple[str, str]]]) -> str:
    """HTML page listing the 3D views of each showcase."""
    sections = []
    for title, pages in showcases_pages.items():
        script = SHOWCASES[title]
        links = "\n".join(f'      <li><a href="{file_name}">{html.escape(name)}</a></li>' for name, file_name in pages)
        sections.append(
            f"    <h2>{html.escape(title)}</h2>\n"
            f'    <p><a href="https://github.com/masfaraud/design3d/tree/master/scripts/showcases/{script}">'
            f"Source code</a></p>\n    <ul>\n{links}\n    </ul>"
        )
    body = "\n".join(sections)
    return f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>design3d showcases</title>
    <style>
      body {{ font-family: system-ui, sans-serif; max-width: 48rem; margin: 2rem auto; padding: 0 1rem; }}
      h2 {{ margin-top: 2rem; }}
    </style>
  </head>
  <body>
    <h1>design3d showcases</h1>
    <p>Interactive 3D views of the showcases, built by their Python scripts with
    <a href="https://github.com/masfaraud/design3d">design3d</a>. Click a part, or use the scene tree on the left,
    to inspect the model.</p>
{body}
  </body>
</html>
"""


def sitemap(base_url: str, file_names: list[str]) -> str:
    """Sitemap of the pages, for search engines."""
    urls = "".join(f"  <url><loc>{html.escape(base_url + file_name)}</loc></url>\n" for file_name in file_names)
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n'
    )


def main(output_folder: str, base_url: str = "https://design3d.app/showcases/"):
    output_folder = os.path.abspath(output_folder)
    os.makedirs(output_folder, exist_ok=True)
    showcases_pages = {}
    for title, script in SHOWCASES.items():
        start = time.time()
        showcases_pages[title] = export_showcase(script, output_folder)
        print(f"{title}: {len(showcases_pages[title])} pages in {time.time() - start:.0f} s")
    with open(os.path.join(output_folder, "index.html"), "w", encoding="utf-8") as file:
        file.write(add_analytics(index_page(showcases_pages)))
    file_names = [""] + [file_name for pages in showcases_pages.values() for _, file_name in pages]
    with open(os.path.join(output_folder, "sitemap.xml"), "w", encoding="utf-8") as file:
        file.write(sitemap(base_url, file_names))


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    main(*sys.argv[1:])
