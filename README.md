# FedSpeak Decoder

An interactive Stanford CS109 project that measures the information surprisal of
FOMC statements and compares similar language with historical changes in the
2-year Treasury yield.

## Reproduce the dataset

Run:

```powershell
python scripts/fetch_analyze.py
```

The script downloads official Federal Reserve statements and the FRED `DGS2`
series, then writes the browser-ready analysis to `public/data/analysis.json`
and the direct-file fallback `public/data/analysis-data.js`.

To refresh only the direct-file fallback from the existing JSON, run:

```powershell
npm run embed-data
```

## Open locally

Double-click `index.html`. The embedded data fallback allows the full site to
work under a `file://` URL. For HTTP testing, you can also run a local static
server from the project root; the same files work without modification.

## Build

```powershell
npm run build
```

The deployable static site is generated in `dist/`.
