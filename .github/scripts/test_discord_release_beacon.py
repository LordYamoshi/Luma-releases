import importlib.util
import pathlib
import unittest


script = pathlib.Path(__file__).with_name("discord-release-beacon.py")
spec = importlib.util.spec_from_file_location("discord_beacon", script)
beacon = importlib.util.module_from_spec(spec)
spec.loader.exec_module(beacon)


def release(body, *, early=True, assets=None):
    if assets is None:
        assets = [
            "Luma-early-access-Setup.exe", "Luma.AppImage", "Linux-Luma.tar.gz",
            "Luma-full.nupkg",
        ]
    return dict(
        tag_name="v1.0.0-EA-RC2" if early else "v1.0.0",
        prerelease=early,
        published_at="2026-12-09T14:00:00Z",
        body=body,
        assets=[{"name": name, "state": "uploaded"} for name in assets],
    )


class ReleaseBeaconTests(unittest.TestCase):
    def test_renders_release_notes_for_discord(self):
        image = "https://raw.githubusercontent.com/LordYamoshi/Luma-releases/main/guide.webp"
        body = f"""![Guide]({image})

RC2 is here.

<details open>
<summary>
Full changelog
</summary>
### Guide
- Open Guide in-game.

![Other screenshot](https://raw.githubusercontent.com/LordYamoshi/Luma-releases/main/other.webp)
</details>

## Installing
| Platform | File |
| --- | --- |
| Windows | .exe |

> [!WARNING]
> Windows may warn about the installer.
> [!IMPORTANT]
> This is a test build.
"""
        payload = beacon.build_payload(release(body))
        embed = payload["embeds"][0]
        self.assertEqual(embed["title"], "Luma 1.0.0-EA-RC2")
        self.assertEqual(embed["color"], 0xF5A623)
        self.assertEqual(embed["image"]["url"], image)
        self.assertIn("**Guide**\n- Open Guide", embed["description"])
        self.assertIn("Read the full changelog on GitHub", embed["description"])
        for leak in ("<summary", "details>", "![", "## Installing", "| Windows |", "Other screenshot"):
            self.assertNotIn(leak, embed["description"])
        downloads, warning, important = embed["fields"]
        self.assertEqual(downloads["name"], "Downloads")
        self.assertIn("/releases/download/v1.0.0-EA-RC2/Luma-early-access-Setup.exe", downloads["value"])
        self.assertIn("AppImage", downloads["value"])
        self.assertIn(".tar.gz", downloads["value"])
        self.assertNotIn(".nupkg", downloads["value"])
        self.assertEqual(warning["value"], "Windows may warn about the installer.")
        self.assertEqual(important["value"], "This is a test build.")
        self.assertEqual(payload["allowed_mentions"], {"parse": []})

    def test_stable_and_untrusted_image(self):
        embed = beacon.build_payload(release(
            "![Cover](https://example.test/a.png)\n\n### New\n- Something", early=False,
        ))["embeds"][0]
        self.assertNotIn("image", embed)
        self.assertIn("Stable", embed["footer"]["text"])
        self.assertEqual(embed["color"], 0x57F287)

    def test_truncation_respects_fences_headings_and_discord_limits(self):
        fence = chr(96) * 3
        body = f"### Guide\n- Works\n\n### Media\n\n{fence}txt\n" + ("⭐🚀" * 2500) + f"\n{fence}"
        embed = beacon.build_payload(release(body))["embeds"][0]
        self.assertIn("**Guide**\n- Works", embed["description"])
        self.assertNotIn("**Media**", embed["description"])
        self.assertNotIn(fence, embed["description"])
        self.assertLessEqual(beacon.units(embed["description"]), 4096)
        self.assertTrue(all(beacon.units(f["value"]) <= 1024 for f in embed["fields"]))

    def test_preserves_short_code_and_skips_orphan_install_heading(self):
        fence = chr(96) * 3
        body = f"{fence}\n<details>\n> [!IMPORTANT]\n{fence}\n\n## Downloads\nSee above.\n\n## Fixes\n- Good."
        embed = beacon.build_payload(release(body))["embeds"][0]
        self.assertIn(f"{fence}\n<details>\n> [!IMPORTANT]\n{fence}", embed["description"])
        self.assertIn("**Fixes**\n- Good.", embed["description"])
        self.assertNotIn("See above", embed["description"])
        self.assertEqual(len(embed["fields"]), 1)

    def test_no_supported_download_does_not_send(self):
        self.assertIsNone(beacon.build_payload(release("Notes", assets=["updater.nupkg"])))


if __name__ == "__main__":
    unittest.main()
