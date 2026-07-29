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
series, then writes the browser-ready analysis to `public/data/analysis.json`.

## Build

```powershell
npm run build
```

The deployable static site is generated in `dist/`.
