# Firmware library updates

**Firmware › Library updates** checks `data/library_manifest.json` on this repository's main branch, independently of
app releases.

* The app's own catalogue is never changed. An update only adds or revises public source records; a bundled file's
  pinned SHA-256 is never replaced (a different hash shows as a separate record).
* Every downloadable record must carry its SHA-256 and size and an approved HTTPS host.
* Manifests can be signed (Ed25519). Trusted public keys go in `data/library_keys.json`; it is empty, so manifests show
  as **unsigned** and installing one asks for a confirm. Hashes are still checked.
* Each installed version is kept in its own folder with history; **Roll back** returns to the previous version or to
  the bundled catalogue. Nothing is overwritten in place, and an offline check or a bad file leaves everything as it was.
* **Download files** fetches the pinned public files into the local cache after their hash matched. Nothing is flashed.
* **Export library / Import bundle** move a catalogue and its cached files between computers, with every file hash
  checked on import.
* Private imports (your own backups, stock files) stay in the separate local library and are never published.

To publish a new catalogue: edit `data/firmware_sources.json`, run
`python3 -c "import sys,json;sys.path.insert(0,'src');import fw_updates as u;print(json.dumps(u.bundled_manifest('YYYY.MM.DD'),indent=1,sort_keys=True))" > data/library_manifest.json`
and merge it to main.
