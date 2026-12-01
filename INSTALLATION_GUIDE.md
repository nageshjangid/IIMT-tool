# IIMT – Windows installation and operations guide

## 1. Requirements

- Windows 10 or Windows 11, local admin permission to set a Windows Firewall rule.
- Python 3.11 or newer from https://www.python.org/downloads/windows/ . During installation select **Add Python to PATH**.
- For the initial Python dependency installation, internet access is typically needed. After installation, IIMT itself is fully local and does not use cloud services.
- A host PC that stays powered on while employees access the app. Put the project in a permanent folder, e.g. `C:\IIMT` (not a temporary Downloads/ZIP folder).
- Office PCs on the `192.168.1.0/24` LAN, with the host reachable on TCP port `8000`.

## 2. Install

1. Extract the ZIP so that `C:\IIMT\start.bat` and `C:\IIMT\app.py` exist.
2. Double-click `install_windows.bat` once. It builds `.venv`, installs requirements, and initializes the SQLite database under `C:\IIMT\data\iimt.sqlite3`.
3. Double-click `start.bat`. **Keep its command window open**. Close it or press Ctrl+C to stop IIMT. Do not start two copies on the same port.
4. On the **hosting PC**, open `http://127.0.0.1:8000/setup` in a browser. Set your administrator username (3+ characters) and a long unique password (12+ characters). The first-time setup route is allowed only from the hosting PC and becomes unavailable after an account is created.
5. Log in at `http://127.0.0.1:8000/login`. Change the password under **Change Password** when necessary.

**Important:** Back up the `data` directory and the session secret file along with the SQLite database when moving machines. The secret controls session signatures; passwords remain inside the database as hashes.

## 3. Find your host LAN IP

On the host PC, open Command Prompt and run `ipconfig`. Under the active Ethernet or Wi-Fi adapter, find **IPv4 Address**, for example `192.168.1.100`. This example is NOT hardcoded. Use the address actually shown on your own PC. On another office PC, browse `http://YOUR-HOST-IP:8000` (e.g. `http://192.168.1.100:8000`). Replace the IP if your host changes.

For a predictable address, preferably configure a **DHCP reservation on your office router** for the host's MAC address, using an unused IP in `192.168.1.x`. This is often safer than setting a manual Windows IP. Alternatively on Windows: Settings > Network & Internet > Ethernet/Wi-Fi > IP assignment > Edit > Manual > IPv4. Enter an unused address, subnet mask `255.255.255.0` (prefix length 24), and use the gateway and DNS shown in `ipconfig /all`. Ask your network administrator to confirm these values and ensure no duplicate IP.

## 4. Firewall, LAN-only access

Run **PowerShell as Administrator** on the host and use:

```powershell
New-NetFirewallRule -DisplayName "IIMT Office LAN 8000" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8000 -RemoteAddress 192.168.1.0/24 -Profile Private
```

Set the Windows network profile to **Private** for your trusted office network. Do not forward port 8000 on your internet router. Do not open it on the Public firewall profile. The application also verifies the direct remote address belongs to `192.168.1.0/24` or localhost. It does not trust forwarded-header claims. If your company subnet is different, the restriction needs to be updated in `protect_lan()` in `app.py` and in the Firewall rule, with appropriate testing.

**Security note:** On a trusted LAN, ordinary HTTP sends information without transport encryption. For sensitive production deployment, have your IT security team deploy internal HTTPS with trusted certificates and configure secure cookies. The supplied version is intended for an isolated, trusted office LAN, not Internet or guest Wi-Fi access. All authenticated IIMT users have administrator-level app access; there is no separate read-only user role.

## 5. Daily work

- **Assets**: Use **Add asset**, select one of 15 categories and fill in fields; the ID is generated as `IIMT-000001` etc. Click any record to edit, retire, assign, return or record maintenance.
- **Employees**: Add an employee with a unique employee ID before assigning their devices. Deactivate former employees rather than removing them.
- **Assignments**: Open an Available asset, select an active employee and issue date. When returned, record the return date and remarks. Then you can assign to someone else. Every issue and return is stored as a distinct permanent record and appears in asset history and assignment-history report.
- **Vendors**: Use the Vendors page to record vendor contacts. The asset Vendor name field is free text, allowing legacy/vendor invoice spellings.
- **Reports**: Category, employee, warranty, and full assignment history reports have printable views and Excel download buttons. Select Print in Reports and use your browser's Print / Save as PDF.
- **Search**: The Assets page searches ID, asset name, serial number, model, hostname and location; select category/status for filters and use page controls.

## 6. Excel import and export

1. In **Excel Import / Export**, download either the **Asset template** or **Employee template**.
2. Do not change column names. Add records, one per row. For dates, enter `YYYY-MM-DD` (real Excel dates are accepted).
3. Category must match one of the navigation category names, e.g. `Laptops`. Asset `status` should be `Available`, `Under Repair`, `Retired`, or `Lost` (or blank for Available). Do not import an asset as Assigned; issue it from its asset detail screen so history is recorded. Employee status is `Active`, `Inactive`, or `Left` (or blank for Active).
4. Upload `.xlsx`, choose whether importing assets/employees, and click **Validate and import**. Maximum 2,000 data rows and 8 MB. If any row fails, the entire upload is rolled back and the failing row is identified. Asset serial numbers are unique when present; employee IDs must be unique.
5. Use the export buttons to download assets, employees, vendors or reports. The export includes a generated asset ID; **imports create new records only**, they do not update existing records. Use Edit to change existing assets.

## 7. Database backup

- Use **Backups > Create and download backup** while the system is running. It uses the SQLite backup API to make a consistent copy, even during active transactions. The backup is also saved locally in `C:\IIMT\backups`. Save a copy to an encrypted external drive, controlled backup share or another company-approved secure location. Backup contains password hashes and all employee data, so protect it.
- Back up daily and test restoration on a separate, isolated machine regularly. Check drive space.
- The directory `data` includes the live database and a hidden `.session_secret` file. Do **not** share or edit these files casually.

## 8. Restore a database (offline)

1. Warn users that IIMT will be unavailable. Close all IIMT `start.bat` windows with Ctrl+C and ensure no other host process is using the database.
2. Take a fresh downloadable backup if the app is still running.
3. Double-click `restore_backup.bat` and paste the **full path** of your `.sqlite3` backup (e.g. `D:\SecureBackups\iimt_backup_20261120_091500_a1b2c3.sqlite3`). The script checks SQLite integrity and expected database tables, and saves an automatic timestamped `pre_restore` copy before overwriting the live DB. If WAL/SHM files remain, it fails closed; resolve any active database process before attempting again.
4. Start IIMT again and check assets and login. Restoring returns data and login credentials to their state at the backup timestamp.
5. Do not replace `data\iimt.sqlite3` while the server is running. Do not restore files received from untrusted sources.

## 9. Troubleshooting

- **Python missing:** Install Python 3.11+ with Add to PATH; rerun `install_windows.bat`.
- **Packages failed:** Confirm internet for the one-time installation and that company proxy/antivirus allows pip downloads.
- **Browser cannot reach server:** Keep `start.bat` open, browse `http://127.0.0.1:8000` on host, check `ipconfig`, Windows Firewall, Private network profile, and same LAN Wi-Fi/Ethernet. Test `Test-NetConnection YOUR-HOST-IP -Port 8000` from a client PowerShell.
- **Forbidden 403:** The client address is outside `192.168.1.0/24`, or first-time admin setup is being attempted from another PC.
- **Port 8000 in use:** Stop duplicate IIMT instances; inspect `netstat -ano | findstr :8000`.
- **Login fails:** Verify username/password; no default administrator password is shipped. If all credentials are lost, restore from a backup with known credentials or have your developer implement a controlled offline recovery process.
- **Excel import fails:** Download a new template, check exact column headings, valid category/status names, unique serial/employee IDs, and date format. All rows are rolled back when one fails.
- **Database locked / backup issues:** Verify only one hosting instance is active and antivirus is not locking the `data` folder.

## 10. Future changes / source code

All readable source is included. `app.py` is the Flask backend, SQLite schema, validation and routes. `templates/` are the pages (Jinja2 HTML), `static/style.css` is the design and `static/app.js` handles the mobile menu. `tests/test_app.py` contains automated checks. `requirements.txt` lists packages. A database schema change on an already installed instance must be handled through a migration; editing `CREATE TABLE IF NOT EXISTS` alone does not update an existing table. Make a backup before changing any code.

To run tests on a developer machine after installation, from the project folder use `.venv\Scripts\python.exe -m unittest discover -s tests -v`.
