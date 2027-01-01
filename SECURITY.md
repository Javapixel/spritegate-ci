# Security and data

SpriteGate reads explicitly selected local PNG and JSON files and emits a local report or standard output. There are no network requests or telemetry. Reports include frame metrics and content-derived hashes; avoid sharing sensitive asset reports without permission. Pillow is used to decode input: use compatible patched versions and avoid feeding untrusted files into privileged CI jobs. The tool rejects oversized inputs and does not overwrite output files. This initial preview has not received an independent audit.

Please use GitHub private vulnerability reporting if available; otherwise open an issue describing the type of concern without publishable exploit or sensitive asset data.
