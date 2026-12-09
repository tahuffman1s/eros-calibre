# eros e-reader plugin for calibre

A calibre device driver for **eros** (E-Reader Operating System) on the PocketBook InkPad Lite. When eros is in USB drive mode (Rosie asks "Connect to computer?" when you plug it in), calibre sees the reader as "eros e-reader" and can send books, covers and metadata to it.

## Install

1. Download `eros-ereader-<version>.zip` from the [eros releases](https://github.com/tahuffman1s/eros-releases/releases), or build it with `sh build.sh` (the zip lands in `build/`).
2. In calibre: Preferences → Plugins → Load plugin from file, pick the zip, restart calibre.
3. Plug the reader in and tap **Connect** on it.

Licence: GPL-2.0 (calibre plugins are GPL).
