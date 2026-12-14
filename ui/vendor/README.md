# Offline UI Vendor Bundle (`ui/vendor/`)

- **Author:** [Nexterday](https://github.com/Nexterday)
- **Copyright:** © 2026 ETH Zurich
- **License:** GNU General Public License v3.0 (GPL-3.0)

## Purpose
This directory provides self-contained CSS (`bootstrap.min.css`) and JavaScript (`bootstrap.bundle.min.js`) assets so the SEB Server 3.0 Setup Wizard renders cleanly in **air-gapped or offline exam labs** with zero external CDN requests.

## Usage in `ui/index.html`
```html
<link rel="stylesheet" href="./vendor/bootstrap.min.css">
<script src="./vendor/bootstrap.bundle.min.js"></script>
```
