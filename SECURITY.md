# Security policy

Report vulnerabilities privately through GitHub: **Security > Report a vulnerability** on this repository.
Do not open a public issue.

Protections: Argon2id hashing for passwords, security answers and recovery codes; CSRF checks; rate limiting;
server-side permission checks; LAN-only access and host validation by default; strict content security policy;
audit log. No software is completely secure. Traffic is unencrypted unless you set up HTTPS, files are not
encrypted at rest, and this project has not had an independent security audit.
