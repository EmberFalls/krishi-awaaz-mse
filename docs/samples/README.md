# Provider payload samples

Save sanitized provider payloads here when they become available:

- `bolna_webhook_<description>.json` for a real webhook event.
- `bolna_execution_<description>.json` for a real execution-fetch response.

The offline sample tests load matching files and validate the outer execution
contract and extraction parser. Do not create synthetic files in this directory
and treat them as provider evidence.

Before saving or committing a sample, remove or replace all phone numbers,
access tokens, authorization headers, names, and transcripts or recordings of
real people. Keep only the fields and values needed to compare the provider
payload shape. Store no secrets in this directory.
