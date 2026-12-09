# Website feature updates

The website reads the public GitHub release feed and merges feature updates from the oldest to the newest release in the most recent 30 releases. No private source access or credentials are required.

For reliable website copy, add a complete feature catalog (recommended) or a partial update to the release description using this hidden Markdown comment:

```markdown
<!-- luma-features
{
  "features": [
    {
      "id": "orbit",
      "title": "Orbit",
      "description": "Arrange your games, folders and home pages."
    }
  ]
}
-->
```

Use a stable ID for an existing feature. A new ID adds a new text feature section. Descriptions are plain text. Describe what people can do with each feature, not what changed in a release. Case Studio, Game Info and Guide use copy maintained alongside their screenshots. Publish a full catalog periodically (ideally on every release) to avoid losing older updates when they fall outside the 30-release window. The site also recognizes the current RC1 release-note format as a fallback. Only describe shipped functionality, not planned features.

The site does not currently support automatic feature deletion or screenshot syncing. If the GitHub request fails, it displays its bundled fallback copy and links. Stable and Early Access descriptions are currently combined; the newest published update wins.
