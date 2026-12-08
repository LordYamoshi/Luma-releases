import json
import re
import sys
from datetime import datetime
from html import escape
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

REPO = "https://github.com/LordYamoshi/Luma-releases"
START = "    <!-- release-versions:start -->"
END = "    <!-- release-versions:end -->"


def current(releases, prerelease):
    public = (
        release for release in releases
        if not release["draft"] and release["prerelease"] is prerelease
        and release["published_at"]
    )
    return max(public, key=lambda r: (datetime.fromisoformat(r["published_at"]), r["id"]), default=None)


def svg(label, version, color):
    left = len(label) * 7 + 18
    right = len(version) * 7 + 18
    width = left + right
    title = f"{label}: {escape(version)}"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="20" role="img" aria-label="{title}">'
        f'<title>{title}</title><rect width="{width}" height="20" rx="3" fill="{color}"/>'
        f'<path d="M3 0H{left}V20H3a3 3 0 0 1-3-3V3a3 3 0 0 1 3-3" fill="#343040"/>'
        '<g text-anchor="middle" fill="#fff" font-family="Verdana,Arial,sans-serif" font-size="11">'
        f'<text x="{left / 2:g}" y="14">{label}</text>'
        f'<text x="{left + right / 2:g}" y="14">{escape(version)}</text></g></svg>\n'
    )


def refresh_discord_badge():
    path = Path("assets/badges/discord.svg")
    request = Request(
        "https://discord.com/api/v10/invites/pSjsdYhJRv?with_counts=true",
        headers={"Accept": "application/json", "User-Agent": f"LumaREADME ({REPO}, 1.0)"},
    )
    try:
        with urlopen(request, timeout=10) as response:
            invite = json.load(response)
        count = invite["approximate_member_count"]
        if invite["guild"]["id"] != "1579621893177217045" or type(count) is not int or count < 0:
            raise ValueError("Unexpected Discord invite or member count")
    except (OSError, KeyError, TypeError, ValueError):
        if not path.is_file():
            raise
        print("Discord count unavailable; keeping the last verified badge.")
        return
    text = f"{count:,} {'member' if count == 1 else 'members'}"
    path.write_bytes(svg("Discord", text, "#4C56CE").encode("utf-8"))
    print(f"Discord: {text}")


def main():
    releases = [release for page in json.load(sys.stdin) for release in page]
    readme = Path("README.md")
    raw = readme.read_bytes()
    newline = "\r\n" if b"\r\n" in raw else "\n"
    body = raw.decode("utf-8").replace("\r\n", "\n")
    pattern = re.compile(re.escape(START) + r"\n.*?\n" + re.escape(END), re.S)
    if len(pattern.findall(body)) != 1:
        raise SystemExit("Expected one release badge block in README.md")

    lines = [START]
    files = {}
    for slug, label, prerelease, color in (
        ("stable", "Stable", False, "#226951"),
        ("early-access", "Early Access", True, "#9A5011"),
    ):
        release = current(releases, prerelease)
        if release:
            tag = release["tag_name"]
            version = re.sub(r"^[vV](?=[0-9])", "", tag)
            if not re.fullmatch(r"[0-9A-Za-z][0-9A-Za-z.+_-]{0,63}", version):
                raise SystemExit(f"Unexpected version format for {label}")
            link = f"{REPO}/releases/tag/{quote(tag, safe='')}"
        else:
            version, link, color = "N/A", f"{REPO}/releases", "#595567"
        lines.append(
            f'    <a href="{link}"><img alt="{label}: {version}" '
            f'src="assets/badges/{slug}.svg"></a>'
        )
        files[Path(f"assets/badges/{slug}.svg")] = svg(label, version, color)
        print(f"{label}: {version}")

    lines.append(END)
    updated = pattern.sub(lambda _: "\n".join(lines), body)
    readme.write_bytes(updated.replace("\n", newline).encode("utf-8"))
    for path, content in files.items():
        path.write_bytes(content.encode("utf-8"))


if __name__ == "__main__":
    main()
    refresh_discord_badge()
