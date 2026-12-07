#!/usr/bin/env python3
"""Builds terms.html and app-privacy.html from the app's legal texts
(holdout-app/app/assets/legal/*.md), so the website shows exactly what the
app shows. Run from the site folder after the texts change:

    python3 tools/legal_pages.py ../holdout-app/app/assets/legal

It also prints legal/Holdout-AGB-v<N>.pdf (N = currentTermsVersion in the
app), which the join confirmation email attaches. Needs Google Chrome.
"""
import html
import re
import subprocess
import sys
import tempfile
from pathlib import Path

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

PAGES = {
    "terms.html": ("Terms", "Terms of service for the Holdout app.", "terms.en.md", "agb.de.md",
                   "The German version (AGB) is binding. The English version is a translation for information only."),
    "app-privacy.html": ("App privacy", "Privacy policy for the Holdout app.", "privacy.en.md", "datenschutz.de.md",
                         "The German version (Datenschutzerklärung) is binding. The English version is a translation for information only."),
}
NAV = [("imprint.html", "Imprint"), ("privacy.html", "Website privacy"), ("app-privacy.html", "App privacy"), ("terms.html", "Terms")]


def inline(text: str) -> str:
    t = html.escape(text, quote=False)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<![*\w])\*(?!\s)(.+?)(?<!\s)\*(?!\w)", r"<em>\1</em>", t)
    t = re.sub(r"\b([\w.+-]+@holdout\.at)\b", r'<a href="mailto:\1">\1</a>', t)
    return t


def convert(md: str) -> str:
    out, para, items, rows = [], [], [], []

    def flush():
        if para:
            out.append(f"<p>{'<br>'.join(inline(p) for p in para)}</p>")
            para.clear()
        if items:
            out.append("<ul>" + "".join(f"<li>{inline(i)}</li>" for i in items) + "</ul>")
            items.clear()
        if rows:
            head, body = rows[0], [r for r in rows[1:] if not set("".join(r)) <= set("-: ")]
            t = "<thead><tr>" + "".join(f"<th>{inline(c)}</th>" for c in head) + "</tr></thead><tbody>"
            t += "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in body)
            out.append(f'<div class="table-scroll"><table>{t}</tbody></table></div>')
            rows.clear()

    for line in md.splitlines():
        s = line.rstrip()
        if not s:
            flush()
        elif s.startswith("|"):
            if para or items:
                flush()
            rows.append([c.strip() for c in s.strip("|").split("|")])
        elif m := re.match(r"(#{1,3}) (.*)", s):
            flush()
            level = {1: "h2", 2: "h3", 3: "h4"}[len(m.group(1))]
            out.append(f"<{level}>{inline(m.group(2))}</{level}>")
        elif s.startswith("- "):
            if para or rows:
                flush()
            items.append(s[2:])
        elif s == "---":
            flush()
        else:
            if items or rows:
                flush()
            para.append(s.strip())
    flush()
    # The first heading of each document is its title; the binding-version note follows from the page intro.
    body = "\n".join(out)
    return re.sub(r"<p><em>[^<]*(verbindlich|binding)[^<]*</em></p>\n?", "", body, count=1)


def page(file: str, title: str, desc: str, en: str, de: str, note: str) -> str:
    current = ' aria-current="page"'
    nav = "\n".join(
        f'        <a href="{href}"{current if href == file else ""}>{label}</a>' for href, label in NAV)
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'self'; font-src 'self'; img-src 'self'; script-src 'self'; base-uri 'none'; form-action 'none'">
  <meta name="referrer" content="no-referrer">
  <meta name="color-scheme" content="light dark">
  <meta name="theme-color" media="(prefers-color-scheme: light)" content="#F4F2EE">
  <meta name="theme-color" media="(prefers-color-scheme: dark)" content="#161513">
  <meta name="format-detection" content="telephone=no">
  <title>{title} – Holdout</title>
  <meta name="description" content="{desc}">
  <link rel="canonical" href="https://holdout.at/{file}">
  <link rel="icon" href="favicon.svg" type="image/svg+xml">
  <link rel="apple-touch-icon" href="assets/apple-touch-icon.png">
  <link rel="stylesheet" href="assets/styles.css?v=5">
</head>
<body>
  <a class="skip" href="#main">Skip to content</a>

  <header class="site-header">
    <div class="wrap">
      <a class="logo" href="index.html" aria-label="Holdout, home">holdout<i>.</i></a>
      <span class="tag">Coming soon · Austria</span>
    </div>
  </header>

  <main id="main" class="wrap">
    <div class="legal legal-doc">
      <h1>{title}<span class="dot">.</span></h1>
      <p class="legal-meta">{note} <a href="#en">English</a> · <a href="#de">Deutsch</a></p>
      <section id="en" lang="en">
{en}
      </section>
      <section id="de" lang="de">
{de}
      </section>
      <p class="back"><a href="index.html">Back to Holdout</a></p>
    </div>
  </main>

  <footer class="site-footer">
    <div class="wrap">
      <p>© 2026 Holdout · Moritz Rast, Vienna, Austria</p>
      <nav aria-label="Legal">
{nav}
      </nav>
    </div>
  </footer>
</body>
</html>
"""


def terms_version(src: Path) -> int:
    """The version the app sends when someone accepts (app/lib/data/models.dart)."""
    models = (src / "../../lib/data/models.dart").resolve().read_text()
    return int(re.search(r"const currentTermsVersion = (\d+);", models).group(1))


def pdf_html(de: str, en: str, version: int) -> str:
    """Print layout of the terms for the confirmation email: German (binding) first, then English."""
    font = Path("assets/fonts/inter.woff2").resolve().as_uri()
    return f"""<!doctype html>
<html lang="de"><head><meta charset="utf-8"><title>Holdout – AGB / Terms (Version {version})</title>
<style>
@font-face {{ font-family: Inter; src: url("{font}") format("woff2"); font-weight: 100 900; }}
@page {{ size: A4; margin: 22mm 20mm 20mm; }}
body {{ font-family: Inter, sans-serif; font-size: 9.5pt; line-height: 1.5; color: #111110; }}
.logo {{ font-size: 20pt; font-weight: 800; letter-spacing: -0.04em; }}
.logo i {{ font-style: normal; color: #FF5A1F; }}
.meta {{ color: #5E5E5A; font-size: 8.5pt; margin: 2pt 0 14pt; }}
h2 {{ font-size: 15pt; letter-spacing: -0.02em; margin: 0 0 8pt; }}
h3 {{ font-size: 10.5pt; margin: 14pt 0 4pt; break-after: avoid; }}
h4 {{ font-size: 9.5pt; margin: 10pt 0 3pt; break-after: avoid; }}
p, li {{ margin: 0 0 5pt; orphans: 3; widows: 3; }}
ul {{ padding-left: 14pt; margin: 0 0 6pt; }}
table {{ border-collapse: collapse; width: 100%; margin: 4pt 0 8pt; font-size: 8.5pt; }}
th, td {{ text-align: left; vertical-align: top; padding: 4pt 6pt; border-bottom: 0.5pt solid #E2E2DF; }}
th {{ color: #5E5E5A; font-weight: 600; }}
a {{ color: inherit; text-decoration: none; }}
.lang {{ break-before: page; }}
</style></head><body>
<div class="logo">holdout<i>.</i></div>
<p class="meta">Version {version} · Moritz Rast, Lugeck 1-2/4, 1010 Wien · support@holdout.at · holdout.at<br>
Die deutsche Fassung ist verbindlich. The German version is binding; the English version is a translation for information only.</p>
<section lang="de">{de}</section>
<section class="lang" lang="en">{en}</section>
</body></html>"""


def write_pdf(src: Path) -> None:
    version = terms_version(src)
    out = Path(f"legal/Holdout-AGB-v{version}.pdf").resolve()
    out.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        page_file = Path(tmp) / "terms.html"
        page_file.write_text(pdf_html(convert((src / "agb.de.md").read_text()), convert((src / "terms.en.md").read_text()), version))
        subprocess.run([CHROME, "--headless", "--disable-gpu", "--no-pdf-header-footer", f"--user-data-dir={tmp}/profile",
                        f"--print-to-pdf={out}", page_file.as_uri()], check=True, capture_output=True)
    print("wrote", out.relative_to(Path.cwd()))


def main():
    src = Path(sys.argv[1])
    for file, (title, desc, en, de, note) in PAGES.items():
        Path(file).write_text(page(file, title, desc, convert((src / en).read_text()), convert((src / de).read_text()), note))
        print("wrote", file)
    # One PDF per terms version; older ones stay, so earlier joiners' emails keep matching what they accepted.
    write_pdf(src)


if __name__ == "__main__":
    main()
