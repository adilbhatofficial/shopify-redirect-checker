# Contributing

Reports and pull requests are welcome. For a bug, include a minimal **synthetic** CSV, the command, the actual result, and what you expected. Do not attach customer data, client domains, private exports, or store credentials.

Run `python3 -m unittest discover -v` before proposing a change. Add a test for changed behavior. When adding a Shopify-specific rule, link to official documentation and explain what cannot be determined offline. The checker should stay dependency-free and should never contact or write to a store.
