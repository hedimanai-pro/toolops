# Security Policy — ToolOps

## Supported Versions

| Version | Supported |
| :--- | :--- |
| 1.2.x | ✅ Active development |
| < 1.2.0 | ❌ Upgrade required, see the known issues below |

## Reporting a Vulnerability

**Please do not open a public issue for security vulnerabilities.**

Instead, report privately to:

- **Email:** hedi.manai.pro@gmail.com
- **Subject:** `[ToolOps Security] <brief description>`

Include in your report:

1. **Description** — What the vulnerability is
2. **Impact** — What an attacker could achieve
3. **Reproduction steps** — How to trigger the vulnerability
4. **Affected versions** — Which ToolOps versions are impacted
5. **Suggested fix** (optional) — If you have one

## Response Timeline

| Phase | Timeline |
| :--- | :--- |
| Acknowledgment | Within 48 hours |
| Initial assessment | Within 7 days |
| Fix released | Within 30 days (critical: 7 days) |
| Public disclosure | After fix is released |

## Security Best Practices for Users

1. **Keep ToolOps updated.** Security fixes are released in patch versions.
2. **Use SHA-256 hashed cache keys.** Sensitive data should never appear in plaintext cache keys. ToolOps v0.2.0+ hashes the keys of persistent caches automatically. Tool results are stored unencrypted: protect access to the cache store.
3. **Protect your PostgreSQL connection strings.** Never commit credentials to version control. Use environment variables.
4. **Validate inputs.** ToolOps decorators do not sanitize tool function inputs — that remains the responsibility of your tool implementation.
5. **Enable circuit breakers** for external API calls to prevent cascading failures.

## Known Security Considerations

- **Cache key leakage (pre-v0.2.0):** Cache keys were generated from plaintext argument serialization. In v0.2.0, all cache keys are SHA-256 hashed.
- **Log parameter exposure (pre-v0.2.0):** Tool arguments were logged in plaintext. Masking was introduced in v0.2.0 but only applied from v1.1.0, see below.
- **Log parameter exposure (v0.2.0 to v1.0.0):** Automatic masking was documented but not applied. Fixed in v1.1.0. Review the logs produced by these versions and rotate any exposed credential.
- **Shared cache entries (v0.2.0 to v1.0.0):** Parameters listed in `sensitive_params` were ignored by the cache key, so a result could be served to another credential. Fixed in v1.1.0.
- **Same-name tools (up to v1.0.0):** Tools with the same name in different modules shared their cache entries. Fixed in v1.1.0.
- **Objects as arguments (up to v1.1.1):** An object, including `self` in a decorated method, was identified by its text form, often its memory address. Python reuses addresses, so a call could receive the result of another object, such as another user's data. Large NumPy arrays could be confused in the same way. Fixed in v1.2.0. In earlier versions, set `cache_key_params` on every decorated method.
- **Secrets in lists (v1.1.0 and v1.1.1):** Secrets nested in lists were not masked in logs. Fixed in v1.2.0.
- **Your own `cache_key_params`:** ToolOps trusts this list. Include every parameter that changes the result, such as the user identifier.
- **Semantic cache content:** `SemanticCache` keeps the question text in process memory and sends it to the embedder. List sensitive text parameters in `sensitive_params`.
- **Error messages:** Exception messages raised by your tools are logged as is. Do not put secrets in them.
- **PostgreSQL tag invalidation:** Pre-v0.2.0 loaded all cache entries into memory for tag-based invalidation. Fixed in v0.2.0 with GIN index and server-side filtering.

## Attribution

Security fixes will be credited in the [CHANGELOG](CHANGELOG.md) unless the reporter requests anonymity.
