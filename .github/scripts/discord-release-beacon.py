"""Turn GitHub release notes into a native Discord embed."""
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

REPO = "LordYamoshi/Luma-releases"
RELEASES = f"https://github.com/{REPO}/releases"
FENCE = re.compile(r"^ {0,3}([~]{3,}|[`]{3,})(.*)$")
HEADING = re.compile(r"^ {0,3}#{1,6}\s+(.+?)\s*#*\s*$")
WRAPPER = re.compile(r"</?(?:details|summary)\b[^>]*>", re.IGNORECASE)
SUMMARY = re.compile(r"<summary\b[^>]*>.*?</summary\s*>", re.IGNORECASE | re.DOTALL)
IMAGE = re.compile(
    r'!\[([^\]\n]*)\]\(\s*(?:<([^<>\n]*)>|([^\s<>()]+))'
    r"""(?:[ \t]+(?:"[^"\n]*"|'[^'\n]*'))?\s*\)"""
)
IMAGE_HOST = re.compile(
    r"https://(?:(?:raw\.githubusercontent\.com/LordYamoshi/Luma-releases/|"
    r"lordyamoshi\.github\.io/Luma-releases/assets/screenshots/)"
    r"[A-Za-z0-9._/-]+\.(?:png|jpe?g|webp|gif)|"
    r"github\.com/user-attachments/assets/[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})", re.IGNORECASE,
)
ALERT = re.compile(r"^ {0,3}>\s*\[!([A-Z]+)\]\s*$", re.IGNORECASE)
QUOTE = re.compile(r"^ {0,3}> ?(.*)$")
TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$")


def units(value):
    return len(value.encode("utf-16-le")) // 2


def clean_notes(markdown):
    lines = markdown.splitlines()
    out, alerts, cover = [], {}, None
    install_level = None
    i = 0
    while i < len(lines):
        line = lines[i]
        i += 1
        fence = FENCE.match(line)
        if fence:
            mark, language = fence.groups()
            marker = mark if mark[0] == chr(96) else chr(96) * max(3, len(mark))
            block = [marker + language]
            while i < len(lines):
                code = lines[i]
                i += 1
                end = FENCE.match(code)
                if end and end[1].startswith(mark) and not end[2].strip():
                    break
                block.append(code)
            block.append(marker)
            if install_level is None:
                out.append(("\n".join(block), "code"))
            continue

        # GitHub sometimes wraps its collapsible changelog title across lines.
        if re.match(r"^\s*<(?:!--|summary\b)", line, re.IGNORECASE):
            closing = "-->" if line.lstrip().startswith("<!--") else "</summary>"
            if closing.lower() not in line.lower():
                while i < len(lines):
                    tail = lines[i]
                    i += 1
                    if closing.lower() in tail.lower():
                        break
            continue
        if not line.lstrip().startswith(chr(96)):
            line = re.sub(r"<!--.*?-->", "", line)
            line = WRAPPER.sub("", SUMMARY.sub("", line))

        header = ALERT.fullmatch(line)
        if header:
            body = []
            while i < len(lines):
                quote = QUOTE.match(lines[i])
                if not quote or ALERT.fullmatch(lines[i]):
                    break
                body.append(quote[1])
                i += 1
            kind = header[1].upper()
            if body and kind in ("WARNING", "IMPORTANT"):
                alerts.setdefault(kind, []).append("\n".join(body).strip())
            elif body and install_level is None:
                out.append((f"**{kind.title()}**\n" + "\n".join(body), "text"))
            continue

        heading = HEADING.match(line)
        if heading:
            level = len(line.lstrip().split()[0])
            title = heading[1]
            if install_level is not None and level <= install_level:
                install_level = None
            if re.fullmatch(r"install(?:ing|ation)?|downloads?", title, re.IGNORECASE):
                install_level = level
            if install_level is None:
                out.extend([("", "text"), (f"**{title}**", "heading")])
            continue
        if install_level is not None:
            continue
        if "|" in line and i < len(lines) and TABLE_SEP.fullmatch(lines[i]):
            i += 1
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                i += 1
            continue

        def image(match):
            nonlocal cover
            source = match[2] if match[2] is not None else match[3]
            if (cover is None and IMAGE_HOST.fullmatch(source)
                    and not {".", ".."}.intersection(urllib.parse.urlsplit(source).path.split("/"))):
                cover = source
            # Keep descriptive text only when an image is inline with other prose.
            return match[1] if line.strip() != match[0] else ""

        out.append((IMAGE.sub(image, line), "text"))

    return out, alerts, cover


def notes_excerpt(lines, limit):
    kept = []
    used = 0
    for line, kind in lines:
        if not line.strip() and (not kept or not kept[-1][0].strip() or kept[-1][1] == "heading"):
            continue
        size = units(line) + bool(kept)
        if used + size > limit:
            break
        kept.append((line, kind))
        used += size
    while kept and (not kept[-1][0].strip() or kept[-1][1] == "heading"):
        kept.pop()
    return "\n".join(line for line, _ in kept).strip()


def alert_excerpt(lines, link):
    full = notes_excerpt(lines, float("inf"))
    if not full:
        return link
    if units(full) <= 1024:
        return full
    limit = 1024 - units(link) - units("…\n\n")
    excerpt = notes_excerpt(lines, limit)
    if not excerpt:
        # A long first paragraph still needs a visible warning. Use plain text
        # for the partial line so we cannot leave a link or emphasis half-open.
        first = next((line for line, kind in lines if kind == "text" and line.strip()), "")
        first = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", first)
        chars, used = [], 0
        for char in first.strip():
            escaped = "\\" + char if char in r"\*_~`|[]<>" else char
            size = units(escaped)
            if used + size > limit:
                break
            chars.append(escaped)
            used += size
        excerpt = "".join(chars).rstrip()
        space = excerpt.rfind(" ")
        if space > len(excerpt) * 0.8:
            excerpt = excerpt[:space].rstrip()
    return f"{excerpt}…\n\n{link}" if excerpt else link


def build_payload(release):
    tag = release["tag_name"]
    if not re.fullmatch(r"[vV]?[0-9][A-Za-z0-9.+-]{0,79}", tag):
        raise SystemExit("Unexpected release tag.")
    version = tag[1:] if tag[0] in "vV" else tag
    safe_tag = urllib.parse.quote(tag, safe="")
    url = f"{RELEASES}/tag/{safe_tag}"
    channel = "Early Access" if release["prerelease"] else "Stable"
    groups = (
        ("Windows", "Setup (.exe)", lambda n: n.endswith(".exe") and "setup" in n),
        ("Linux", "AppImage", lambda n: n.endswith(".appimage")),
        ("Linux (manual)", ".tar.gz", lambda n: "linux" in n and n.endswith(".tar.gz")),
    )
    assets = sorted({a["name"] for a in release.get("assets", []) if a.get("state") == "uploaded"
                     and isinstance(a.get("name"), str) and not re.search(r"[/\\\x00-\x1f]", a["name"])},
                    key=lambda n: (n.lower(), n))
    downloads, extra = [], False
    for platform, label, match in groups:
        candidates = [name for name in assets if match(name.lower())]
        if not candidates:
            continue
        extra |= len(candidates) > 1
        asset = urllib.parse.quote(candidates[0], safe="")
        line = f"**{platform}:** [{label}]({RELEASES}/download/{safe_tag}/{asset})"
        downloads.append(line if units(line) <= 260 else f"**{platform}:** [See this file on GitHub]({url})")
    if not downloads:
        return None
    if extra:
        downloads.append(f"[See other builds on GitHub]({url})")

    lines, alerts, cover = clean_notes(release.get("body") or "")
    description = notes_excerpt(lines, 2450)
    link = f"[Read the full changelog on GitHub]({url})"
    fields = [{"name": "Downloads", "value": "\n".join(downloads)}]
    for kind, label in (("WARNING", "\u26a0\ufe0f Warning"), ("IMPORTANT", "\u2757 Important")):
        if alerts.get(kind):
            lines = clean_notes("\n\n".join(alerts[kind]))[0]
            fields.append({"name": label, "value": alert_excerpt(lines, link)})
    embed = {
        "title": f"Luma {version}",
        "url": url,
        "description": f"{description}\n\n{link}" if description else link,
        "color": 0xF5A623 if release["prerelease"] else 0x57F287,
        "fields": fields,
        "footer": {"text": f"{channel} \u2022 Release Beacon"},
        "timestamp": release["published_at"],
    }
    if cover:
        embed["image"] = {"url": cover}
    return {"embeds": [embed], "allowed_mentions": {"parse": []}}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def main():
    with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as file:
        event = json.load(file)
    if event.get("action") != "published" or event.get("repository", {}).get("full_name") != REPO:
        raise SystemExit("Not a Luma release publication.")
    release = event["release"]
    if release["draft"] or not release["published_at"]:
        raise SystemExit("Release is not public.")
    payload = build_payload(release)
    if payload is None:
        print("No supported installer attached; no announcement sent.")
        return
    hook = os.environ.get("DISCORD_WEBHOOK", "")
    if not re.fullmatch(r"https://discord\.com/api/webhooks/\d+/[A-Za-z0-9_-]+", hook):
        raise SystemExit("Set the LUMA_RELEASE_BEACON_WEBHOOK Actions secret.")
    request = urllib.request.Request(hook + "?wait=true", data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
    try:
        opener = urllib.request.build_opener(NoRedirect())
        opener.addheaders = [("User-Agent", f"DiscordBot (https://github.com/{REPO}, 1.0)")]
        with opener.open(request, timeout=15) as result:
            message = json.load(result)
            message_id, channel_id = message.get("id"), message.get("channel_id")
            if not all(isinstance(value, str) and re.fullmatch(r"[0-9]{16,22}", value)
                       for value in (message_id, channel_id)):
                raise SystemExit("Discord did not confirm the post.")
            print(f"Discord confirmed channel/message: {channel_id}/{message_id}")
            returned = message.get("embeds", [])
            expected = payload["embeds"][0]
            if (not returned or returned[0].get("title") != expected["title"]
                    or returned[0].get("description") != expected["description"]
                    or returned[0].get("image", {}).get("url") != expected.get("image", {}).get("url")):
                raise SystemExit("Discord accepted the message but did not confirm the complete embed; do not retry.")
    except urllib.error.HTTPError as error:
        raise SystemExit(f"Discord rejected the announcement: HTTP {error.code}.") from None
    except (urllib.error.URLError, TimeoutError, ValueError):
        raise SystemExit("Discord delivery could not be verified. Check the channel before retrying.") from None
    print("Discord confirmed the announcement.")


if __name__ == "__main__":
    main()
