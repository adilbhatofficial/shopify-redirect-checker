# Shopify Migration Redirect Checker

Catch redirect import mistakes before a Shopify migration goes live. This is an offline command-line review tool, not a live crawler or a Shopify uploader. It reads local files and never sends requests.

Requires Python 3.9 or newer. No dependencies to install.

```sh
python3 redirect_check.py sample-redirects.csv --active-paths sample-active-paths.txt
python3 redirect_check.py sample-redirects.csv --json
python3 -m unittest discover -v
```

The example intentionally prints a chain warning for `/old-bag` → `/retired-bag` → `/products/day-bag`. Update the first redirect to point directly to its final destination, then rerun the checker before importing. The files contain synthetic data only.

## Input

- Use a UTF-8 CSV with exactly the headers `Redirect from` and `Redirect to` in either order. A UTF-8 BOM is supported.
- Use a root-relative source (such as `/old-page`) and a root-relative or absolute HTTP(S) target. Surrounding whitespace is trimmed.
- Optionally provide a complete inventory of paths that currently resolve on the **destination store**, one root-relative path per line. Blank lines and comments beginning with `#` are ignored. An active source is an error; a local target absent from both the inventory and the redirect sources is a warning, not proof it is missing.
- Data rows with invalid field counts, malformed paths, conflicting mappings, reserved source paths, active sources, or loops are flagged as errors. Duplicate mappings, chains, target query strings and unverified local targets produce warnings. Line numbers refer to the physical start of each CSV record.

Exit status: **0** means no errors (warnings can still be present), **1** means the audit found errors, and **2** means the input cannot be opened or parsed, or the arguments are invalid. `--json` emits the same counts and diagnostics for CI or a review pipeline.

## Limitations

Matching is case-sensitive, strips trailing slashes for path comparisons, and does not decode percent-encoding, infer market-prefix behavior, or assume an absolute URL points to the same store. Reserved path checks are a practical subset, not a simulation of Shopify's router. Dynamic collection tag routes, markets, external destination health and current redirects are not independently verified. Use a complete inventory for coverage and verify representative paths on the actual storefront after importing.

Official reference: [Shopify Help Center: Creating and managing URL redirects](https://help.shopify.com/en/manual/online-store/menus-and-links/url-redirect).

Licensed under MIT. Independent project; not affiliated with Shopify.
