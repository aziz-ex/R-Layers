# Security Policy

## Supported Versions

Security fixes are applied to the latest release on the `main` branch.

| Version | Supported |
| --- | --- |
| 0.3.x | Yes |
| < 0.3.0 | No |

## Security Model

R-Layers is designed for local single-user operation:

- The local web server binds only to `127.0.0.1`, validates `Host` and `Origin` headers, and requires a per-process `X-Token` header for state-changing requests.
- Managed source downloads are restricted to HTTPS `github.com` repositories and isolated inside the registry's `apps/` directory; symlink escapes and path traversal are rejected.
- Desktop applications and native package managers are invoked with fixed argument lists (`shell=False`) and without automatic privilege elevation or silent agreement acceptance.
- Source verification checks Git commit and object integrity (`git status`, `ls-files -v`, `git fsck`), not upstream publisher signatures or desktop binaries.

## Reporting a Vulnerability

Please do not report security vulnerabilities in public issues.

Instead, open a private security advisory on GitHub:
https://github.com/aziz-ex/R-Layers/security/advisories/new

Include a clear description of the issue, steps to reproduce, and affected version/platform. You can expect an initial response within a reasonable timeframe and coordinated disclosure once a fix is ready.
