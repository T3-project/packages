"""Generate static, progressively enhanced application and download pages offline."""
from html import escape
import json
import shutil
from urllib.parse import quote

from registry import ROOT, filename

FORMATS = {"windows": "-setup.exe", "deb": ".deb", "rpm": ".rpm"}
PLATFORMS = {"arch": "Arch Linux", "windows": "Windows", "deb": "Debian / Ubuntu", "rpm": "Fedora / RPM"}
CATEGORIES = {"productivity": "Năng suất"}


def listing(plan, apps):
    result = []
    for name, entry in sorted(plan.items()):
        app = apps[name]
        item = entry["current"]
        result.append(dict(package=name, repository=app["repository"], display_name=app.get("display_name", name),
                           description=app.get("description", ""), category=app.get("category", "other"),
                           tier=app.get("tier"), paused=app.get("paused", False), arch=item,
                           installers=entry.get("installers", {})))
    return json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def links(entry):
    item = entry["arch"]
    name = entry["package"]
    repo = "https://github.com/" + entry["repository"]
    pkg = "arch/x86_64/" + filename(name, item["version"])
    output = [f'<section class="release"><h2>Rolling</h2><p>Arch Linux · {item["version"]}</p>',
              f'<a class="button" href="#install">Cài qua Pacman</a> '
              f'<a href="{pkg}">Tải gói Arch</a> · <a href="{pkg}.sig">Chữ ký</a>',
              f'<details><summary>SHA-256 của gói Arch</summary><code>{item["sha256"]}</code></details>']
    for channel in ("rolling", "stable"):
        verified = entry["installers"].get(channel)
        if not verified:
            if channel == "rolling":
                output.append("</section>")
            continue
        tag = "rolling" if channel == "rolling" else "v" + verified["version"]
        if channel == "stable":
            output.append(f'<section class="release"><h2>Stable · {tag}</h2>')
        for platform, asset in verified["files"].items():
            url = f'{repo}/releases/download/{tag}/{quote(asset["name"])}'
            output.append(f'<div class="file"><a href="{url}">{PLATFORMS[platform]} ↓</a>'
                          f'<small>{escape(verified["version"])} · {asset["bytes"] / 1048576:.1f} MiB</small></div>'
                          f'<details><summary>SHA-256</summary><code>{asset["sha256"]}</code></details>')
        output.append(f'<a href="{repo}/releases/tag/{tag}">Ghi chú phát hành ↗</a></section>')
    return "".join(output)


def render(site, plan, apps):
    payload = listing(plan, apps)
    (site / "catalog.json").write_text(payload)
    for asset in ("catalog.css", "catalog.js", "balanced.css"):
        shutil.copyfile(ROOT / asset, site / asset)
    shutil.copyfile(ROOT / "third_party/pleiades/LICENSE", site / "LICENSE-pleiades")
    shell = (ROOT / "index.html").read_text()
    def page(file, title, content, example):
        text = shell.replace("<!-- title -->", escape(title)).replace("<!-- example -->", example)
        (site / file).write_text(text.replace("<!-- content -->", content))
    cards = []
    categories = set()
    for entry in json.loads(payload):
        name = entry["package"]
        app = apps[name]
        title = escape(entry["display_name"])
        desc = escape(entry["description"])
        category = entry["category"]
        categories.add(category)
        paused = " · Tạm dừng cập nhật" if entry["paused"] else ""
        repo = "https://github.com/" + entry["repository"]
        commit = entry["arch"]["commit"]
        platforms = {"arch"} | {key for v in entry["installers"].values() for key in v["files"]}
        labels = " · ".join(v for k, v in PLATFORMS.items() if k in platforms)
        label = CATEGORIES.get(category, category.capitalize())
        icon = '<span class="icon" aria-hidden="true">' + title[:1].upper() + '</span>'
        picture = ""
        if "artwork" in app:
            base = f'https://raw.githubusercontent.com/{entry["repository"]}/{commit}/'
            icon = f'<img class="icon" src="{base}{app["artwork"]["icon"]}" alt="">'
            picture = (f'<img class="preview" src="{base}{app["artwork"]["preview"]}" '
                       f'alt="Giao diện {title}" loading="lazy">')
        cards.append(f'<article data-platform="{" ".join(sorted(platforms))}" data-category="{category}">'
                     f'<a class="card" href="{name}.html">{icon}<div><small>{label}{paused}</small>'
                     f'<h2>{title}</h2><p>{desc}</p><small>{labels}</small></div>'
                     '<span aria-hidden="true">→</span></a></article>')
        page(name + ".html", title,
             f'<a href="./">← Tất cả ứng dụng</a><div class="heading">{icon}<h1>{title}</h1></div>'
             f'<p>{desc}</p><p>{label} · x86_64{paused}</p><div class="downloads">{links(entry)}</div>'
             '<p>Đối chiếu SHA-256 trước khi cài. Gói Arch trên trang này do T3 ký. '
             'Bộ cài khác được tải từ GitHub Releases của ứng dụng.</p>'
             f'<p><a href="{repo}/tree/{commit}">Mã nguồn bản Arch</a> · <a href="{repo}/releases">Lịch sử phiên bản</a>'
             f' · <a href="{repo}/issues">Báo lỗi</a></p>{picture}', name)
    def options(values):
        return "".join(f'<option value="{k}">{v}</option>' for k, v in values.items())
    filters = ('<section id="filters" hidden><input type="search" aria-label="Tìm ứng dụng" placeholder="Tìm ứng dụng…">'
               '<select aria-label="Hệ điều hành"><option value="">Mọi hệ điều hành</option>'
               + options(PLATFORMS) + '</select><select aria-label="Danh mục"><option value="">Mọi danh mục</option>'
               + options({c: CATEGORIES.get(c, c.capitalize()) for c in sorted(categories)}) + '</select></section>')
    page("index.html", "T3 Packages", '<h1>Ứng dụng T3</h1><p>Tải bộ cài cho Windows và Linux x86_64.</p>'
         + filters + '<p role="status" hidden>Không tìm thấy ứng dụng phù hợp.</p><div class="cards">'
         + "".join(cards) + '</div>', sorted(plan)[0])
