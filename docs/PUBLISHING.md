# Preparing a public ClipCrop release

ClipCrop uses the [MIT License](../LICENSE) with Rohan Choudhary as the named copyright holder. Python and frontend dependencies retain their individual licenses.

## Create the public source ZIP

```text
python scripts/export_source.py ../ClipCrop-source.zip
```

Extract the ZIP to an empty directory for review. It contains source, public documentation, the landing site, demo records, and `config.example.json`. The build excludes live `config.json`, data, assets, logs, transaction journals, backups, and the generated task board. A workspace backup can contain live configuration, records, and assets. Use the source ZIP for publication.

Review code, instructions, and screenshots in the extracted tree for private material and any third-party content without a distribution basis. The file allowlist separates known runtime paths. It cannot recognize personal information embedded in source text. Create the public repository from the reviewed extraction and run its CI checks. Keep owner keys and credential files in your private local environment.

## Preview or deploy the landing site

```text
python -m http.server 4173 --bind 127.0.0.1 --directory site
```

Open [the local landing page](http://127.0.0.1:4173). Deploy only the static files in `site/` to a static host. Keep the dashboard and its API local. The site links to its [privacy policy](../site/privacy.html) and [terms and license](../site/terms.html).

Once you choose a public host and project URL, add the operator's privacy contact and the host's request-log purpose, sharing, and retention details to the published privacy page. Enable a private vulnerability reporting channel or provide another private contact. Link the public repo or release page from the landing page when it exists. Confirm the deployed policy matches any tracking, forms, or analytics you add.
