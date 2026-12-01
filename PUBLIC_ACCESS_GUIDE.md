# IIMT — Secure public URL from any laptop (Windows 10/11)

This exposes **an HTTPS hostname**, not the raw Python/Waitress port. Only staff allowed by **Cloudflare Access** should reach the IIMT login. Browser clients do **not** need Tailscale or other software.

## Prerequisites

- Your **office hosting PC** remains powered on, online and signed in to a Windows account able to run IIMT.
- A domain managed by Cloudflare (domain registration may cost money; evaluate available Cloudflare plans and commercial terms).
- A Cloudflare account and Cloudflare Zero Trust / Access configured for your organization.
- Python dependencies installed using `install_windows.bat`; `cloudflared` installed on the office PC following Cloudflare's current Windows instructions.

## 1. Protect your existing inventory

1. While IIMT is running, use **Backups** in the dashboard to create a backup and save a copy **outside** `C:\IIMT`.
2. Stop the running IIMT by pressing `Ctrl+C` in its Command Prompt.
3. Copy the entire `C:\IIMT` folder to an offline backup. Do **not** replace your live `data/` or `backups/` directories with the new ZIP.
4. Copy the updated project files (including `app.py`, templates and `start_public.bat`) into `C:\IIMT`. Your existing SQLite database and administrator account remain unchanged. No database migration is needed.
5. Start the app locally with `start.bat` and confirm administrator login. If the admin account has not been created yet, use `http://127.0.0.1:8000/setup` **before** making the public hostname available.
6. Stop `start.bat` before switching to public mode — **do not run both at the same time**.

## 2. Create the tunnel and Access policy (BEFORE publishing)

1. In **Cloudflare Zero Trust**, configure an identity provider / one-time PIN login, and create a **self-hosted Access application** for a planned hostname such as `inventory.example.com`.
2. Add an **Allow** policy only for named company email accounts or an authorized identity group. **Never Allow Everyone** and do not use a Bypass policy.
3. Create a **Cloudflare Tunnel** on the Cloudflare dashboard and add a published application route for `inventory.example.com` to **`http://127.0.0.1:8000`**.
4. Enable **Protect with Access** (Access token validation) on the tunnel hostname, using Cloudflare's current dashboard instructions, so requests cannot bypass Access if misconfigured. Also enable *Require Access protection* where available.
5. Install `cloudflared` on your office Windows PC using the official setup instructions. Configure the remotely-managed tunnel as a Windows service as directed by Cloudflare. Treat the tunnel token as a password: **never paste it into GitHub, scripts, screenshots or this chat**.
6. Do **not** open inbound port 8000 to the public internet, and do **not** configure router port forwarding.

Official documentation:
- <https://developers.cloudflare.com/tunnel/get-started/>
- <https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/self-hosted-public-app/>
- <https://developers.cloudflare.com/tunnel/features/locally-managed-tunnels/as-a-service/windows/>

## 3. Start IIMT in public-URL mode

In a Windows Command Prompt on the office PC (substitute your real hostname):

```bat
cd /d C:\IIMT
set "IIMT_PUBLIC_HOSTNAME=inventory.example.com"
start_public.bat
```

The server listens at **`127.0.0.1:8000`**, not at a public IP address or office LAN interface. Leave the IIMT console running. Make sure the Cloudflare tunnel is connected in its Windows service status.

If you want the hostname available at every restart, create a local batch shortcut that sets `IIMT_PUBLIC_HOSTNAME` and runs `start_public.bat`; **do not commit your service tunnel token or any credentials**. Consider Windows Task Scheduler for reliability.

Visit `https://inventory.example.com` from a mobile hotspot or laptop off the office LAN. You should see **Cloudflare Access login first**, then **IIMT login**. Test denied access with an email not in your allow list.

## 4. Security checks before company use

- Confirm `http://OFFICE-LAN-IP:8000` is **not reachable** while `start_public.bat` is running; a different service or old IIMT instance on port 8000 indicates incorrect configuration.
- Confirm Cloudflare Access denies unapproved identities; confirm IIMT denies invalid passwords.
- Do not publish until first-time admin setup is completed locally. The setup page blocks the tunnel public hostname even if no administrator exists.
- Use a unique, long password and MFA on the Cloudflare identity account. Consider enabling MFA on your upstream identity provider.
- Limit access to authorized company users; IIMT has no separate read-only staff permissions. Disable remote access promptly if an employee leaves.
- Back up your SQLite database regularly and restore it offline. Apply Windows/Python/Flask/cloudflared security updates.
- **Security limitation:** The app has no full security audit or robust distributed login rate limiting; the additional Cloudflare Access identity gate is essential. Review security before storing particularly sensitive data.

## Troubleshooting

| Symptom | Check |
|---|---|
| Access hostname not reachable | Domain DNS, tunnel status, internet connection, cloudflared service |
| Cloudflare gateway denies entry | Access Allow policy and your sign-in identity |
| 502/Bad gateway | `start_public.bat` is running and tunnel origin is `http://127.0.0.1:8000` |
| `IIMT_PUBLIC_HOSTNAME` missing | Use the `set` command shown above, in the **same** Command Prompt before calling `start_public.bat` |
| HTTP 400 for hostname | The configured `IIMT_PUBLIC_HOSTNAME` differs from tunnel published hostname |
| Cannot access by LAN IP | Expected in public mode; switch back to `start.bat` for original LAN mode |
| Secure-cookie login does not stay signed in | Open **HTTPS public hostname**, not plain HTTP localhost for normal remote use |

Cloudflare is a third-party relay, so unlike the original LAN-only setup, traffic is processed through that service even though the SQLite database stays on the office PC. Pricing and account policies may change.
