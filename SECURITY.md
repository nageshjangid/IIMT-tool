# Security notes

In **LAN mode**, the original subnet restriction remains. **Tunnel mode** is intended only for Cloudflare Tunnel with mandatory **Cloudflare Access** identity restrictions. The `start_public.bat` script binds the Python server to localhost so it is not exposed directly on the internet or the LAN.

- There is no built-in role-based access: authenticated users have full administrative access.
- Never use a router port forward on TCP 8000.
- Before public access, use the hostname allowlist, Access Allow policies for specific users, Protect with Access and an upstream MFA-capable identity provider.
- Save database, backups, `.session_secret`, Cloudflare tunnel token and environment secrets only on the hosting PC — never in GitHub.
- The public hostname uses HTTPS at Cloudflare, while the local `cloudflared` to `127.0.0.1` hop uses HTTP over loopback.
- Remote access involves Cloudflare, an external service. This is not a security-certified internet-facing product; security review and regular patching are necessary.

See [PUBLIC_ACCESS_GUIDE.md](PUBLIC_ACCESS_GUIDE.md).
