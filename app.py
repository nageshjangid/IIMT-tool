"""IIMT – IT inventory with LAN and secured tunnel modes. Python 3.11+.

Edit categories, field choices and report behavior in this file. SQLite remains local.
"""
import csv
import io
import ipaddress
import os
import secrets
import sqlite3
from datetime import date, datetime, timedelta
from functools import wraps
from pathlib import Path

from flask import (Flask, Response, abort, flash, g, redirect, render_template,
                   request, send_file, session, url_for)
from flask_wtf.csrf import CSRFProtect, CSRFError
from openpyxl import Workbook, load_workbook
from werkzeug.security import check_password_hash, generate_password_hash

BASE = Path(__file__).resolve().parent
DATA = Path(os.environ.get('IIMT_DATA_DIR', str(BASE / 'data')))
DATA.mkdir(parents=True, exist_ok=True)
BACKUPS = DATA.parent / 'backups' if DATA == BASE / 'data' else DATA / 'backups'
BACKUPS.mkdir(parents=True, exist_ok=True)
SECRET_FILE = DATA / '.session_secret'
if not SECRET_FILE.exists():
    try:
        with SECRET_FILE.open('x', encoding='utf-8') as f:
            f.write(secrets.token_hex(32))
    except FileExistsError:
        pass

CATEGORIES = [
    'Desktop computers', 'Laptops', 'Monitors', 'Printers and scanners',
    'Servers and storage devices', 'Network switches', 'Routers and firewalls',
    'Wireless access points', 'CCTV cameras', 'NVR/DVR devices',
    'EPABX/PBX systems', 'IP phones', 'IT accessories',
    'Software and license inventory', 'Consumables and miscellaneous IT equipment'
]
STATUSES = ['Available', 'Assigned', 'Under Repair', 'Retired', 'Lost']
EMP_STATUSES = ['Active', 'Inactive', 'Left']
ASSET_COLUMNS = ['asset_name','category','manufacturer','model','serial_number','purchase_date','purchase_cost','vendor_name','warranty_start','warranty_end','location','department','ip_address','mac_address','hostname','status','remarks','invoice_reference']
EMP_COLUMNS = ['employee_id','name','department','designation','email','contact_number','office_location','joining_date','employment_status']
VENDOR_COLUMNS = ['name','contact_person','email','phone','address','notes']
DATE_FIELDS = {'purchase_date','warranty_start','warranty_end','joining_date','issue_date','return_date','service_date'}

# LAN, localhost-only Cloudflare Tunnel, or cloud hosting behind Render HTTPS.
ACCESS_MODE = os.environ.get('IIMT_ACCESS_MODE', 'lan').strip().lower()
PUBLIC_HOSTNAME = os.environ.get('IIMT_PUBLIC_HOSTNAME', '').strip().lower()
RENDER_HOSTNAME = os.environ.get('RENDER_EXTERNAL_HOSTNAME', '').strip().lower()
if ACCESS_MODE not in ('lan', 'tunnel', 'cloud'):
    raise RuntimeError('IIMT_ACCESS_MODE must be lan, tunnel or cloud.')
if ACCESS_MODE == 'tunnel' and (not PUBLIC_HOSTNAME or ':' in PUBLIC_HOSTNAME or '/' in PUBLIC_HOSTNAME or PUBLIC_HOSTNAME in ('localhost','127.0.0.1')):
    raise RuntimeError('Set IIMT_PUBLIC_HOSTNAME to your public DNS hostname (e.g. inventory.example.com).')

if ACCESS_MODE == 'cloud' and not (PUBLIC_HOSTNAME or RENDER_HOSTNAME):
    raise RuntimeError('Cloud mode requires IIMT_PUBLIC_HOSTNAME (or a supported hosting platform hostname).')

app = Flask(__name__)
app.config.update(
    SECRET_KEY=SECRET_FILE.read_text(encoding='utf-8').strip(),
    DATABASE=str(DATA / 'iimt.sqlite3'),
    ACCESS_MODE=ACCESS_MODE,
    TRUSTED_HOSTS=([h for h in ['localhost', '127.0.0.1', PUBLIC_HOSTNAME] if h] if ACCESS_MODE == 'tunnel' else ([h for h in [PUBLIC_HOSTNAME, RENDER_HOSTNAME] if h] if ACCESS_MODE == 'cloud' else None)),
    SESSION_COOKIE_SECURE=(ACCESS_MODE in ('tunnel', 'cloud')),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    MAX_CONTENT_LENGTH=8 * 1024 * 1024,
    WTF_CSRF_TIME_LIMIT=3600,
)
csrf = CSRFProtect(app)


def db():
    if 'db' not in g:
        g.db = sqlite3.connect(app.config['DATABASE'], timeout=15)
        g.db.row_factory = sqlite3.Row
        g.db.execute('PRAGMA foreign_keys=ON')
        g.db.execute('PRAGMA busy_timeout=15000')
    return g.db


@app.teardown_appcontext
def close_db(exc):
    con = g.pop('db', None)
    if con is not None:
        con.close()


def init_db():
    con = sqlite3.connect(app.config['DATABASE'])
    con.executescript('''
    PRAGMA journal_mode=WAL;
    PRAGMA foreign_keys=ON;
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL, created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS vendors (
        id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE,
        contact_person TEXT, email TEXT, phone TEXT, address TEXT, notes TEXT);
    CREATE TABLE IF NOT EXISTS employees (
        id INTEGER PRIMARY KEY, employee_id TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
        department TEXT, designation TEXT, email TEXT, contact_number TEXT,
        office_location TEXT, joining_date TEXT, employment_status TEXT NOT NULL DEFAULT 'Active');
    CREATE TABLE IF NOT EXISTS assets (
        id INTEGER PRIMARY KEY, asset_id TEXT UNIQUE, asset_name TEXT NOT NULL,
        category TEXT NOT NULL, manufacturer TEXT, model TEXT,
        serial_number TEXT UNIQUE, purchase_date TEXT, purchase_cost REAL,
        vendor_name TEXT, warranty_start TEXT, warranty_end TEXT,
        location TEXT, department TEXT, ip_address TEXT, mac_address TEXT,
        hostname TEXT, status TEXT NOT NULL DEFAULT 'Available',
        remarks TEXT, invoice_reference TEXT,
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS assignments (
        id INTEGER PRIMARY KEY, asset_id INTEGER NOT NULL REFERENCES assets(id) ON DELETE RESTRICT,
        employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE RESTRICT,
        issue_date TEXT NOT NULL, return_date TEXT, issue_remarks TEXT,
        return_remarks TEXT, created_at TEXT NOT NULL);
    CREATE UNIQUE INDEX IF NOT EXISTS one_open_assignment ON assignments(asset_id) WHERE return_date IS NULL;
    CREATE TABLE IF NOT EXISTS maintenance (
        id INTEGER PRIMARY KEY, asset_id INTEGER NOT NULL REFERENCES assets(id) ON DELETE RESTRICT,
        service_date TEXT NOT NULL, description TEXT NOT NULL, provider TEXT,
        cost REAL, remarks TEXT, created_at TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS idx_asset_category ON assets(category);
    CREATE INDEX IF NOT EXISTS idx_asset_status ON assets(status);
    CREATE INDEX IF NOT EXISTS idx_assignment_employee ON assignments(employee_id);
    ''')
    con.commit()
    con.close()


with app.app_context():
    init_db()


@app.before_request
def protect_network():
    # Do not trust X-Forwarded-For; only cloudflared on THIS PC may reach
    # the server in tunnel mode. start_public.bat binds Waitress to 127.0.0.1.
    if not app.config.get('TESTING'):
        try:
            client_ip = ipaddress.ip_address(request.remote_addr)
            if app.config['ACCESS_MODE'] == 'cloud':
                pass  # Cloud host checks and HTTPS are enforced separately.
            elif app.config['ACCESS_MODE'] == 'tunnel':
                if not client_ip.is_loopback:
                    abort(403, description='Tunnel mode accepts localhost connections only.')
            elif not (client_ip.is_loopback or client_ip in ipaddress.ip_network('192.168.1.0/24')):
                abort(403, description='This service is limited to the office LAN (192.168.1.0/24).')
        except ValueError:
            abort(403)
    g.user = None
    if session.get('uid'):
        g.user = db().execute('SELECT id,username FROM users WHERE id=?', (session['uid'],)).fetchone()
        if g.user is None:
            session.clear()


@app.after_request
def security_headers(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    response.headers['Cache-Control'] = 'no-store'
    response.headers['Content-Security-Policy'] = "default-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'; script-src 'self' 'unsafe-inline'; style-src 'self'"
    if (app.config['ACCESS_MODE'] == 'cloud' or (app.config['ACCESS_MODE'] == 'tunnel' and request.host.split(':')[0].lower() == PUBLIC_HOSTNAME)):
        response.headers['Strict-Transport-Security'] = 'max-age=31536000'
    return response


@app.context_processor
def context():
    return {'categories': CATEGORIES, 'statuses': STATUSES, 'today': date.today().isoformat(), 'current_user': getattr(g,'user',None)}


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not g.user:
            return redirect(url_for('login', next=request.path))
        return view(*args, **kwargs)
    return wrapper


def clean(v, max_len=500):
    return str(v or '').strip()[:max_len]


def validate_date(value, label, required=False):
    if not value:
        if required: raise ValueError(f'{label} is required.')
        return None
    try: return date.fromisoformat(str(value).strip()).isoformat()
    except (ValueError, TypeError): raise ValueError(f'{label} must use YYYY-MM-DD.')


def validated(columns, source, kind):
    values = {}
    for key in columns:
        raw = source.get(key, '')
        values[key] = clean(raw, 2000 if key in {'remarks','notes','address'} else 255)
        if key in DATE_FIELDS:
            values[key] = validate_date(values[key], key.replace('_',' ').title())
    if kind == 'asset':
        if not values['asset_name']: raise ValueError('Asset name is required.')
        if values['category'] not in CATEGORIES: raise ValueError('Choose a valid category.')
        if values['status'] not in STATUSES: raise ValueError('Choose a valid status.')
        if not values['serial_number']: values['serial_number'] = None
        if values['purchase_cost']:
            try: values['purchase_cost'] = float(values['purchase_cost'])
            except ValueError: raise ValueError('Purchase cost must be numeric.')
            if not 0 <= values['purchase_cost'] <= 1e12: raise ValueError('Invalid purchase cost.')
        else: values['purchase_cost'] = None
        for fld in ('ip_address',):
            if values[fld]:
                try: ipaddress.ip_address(values[fld])
                except ValueError: raise ValueError('Invalid IP address.')
        if values['mac_address']:
            import re
            if not re.fullmatch(r'(?i)[0-9a-f]{2}([:-][0-9a-f]{2}){5}', values['mac_address']):
                raise ValueError('MAC address must look like AA:BB:CC:DD:EE:FF.')
        if values['warranty_start'] and values['warranty_end'] and values['warranty_start'] > values['warranty_end']:
            raise ValueError('Warranty end must not precede warranty start.')
    elif kind == 'employee':
        if not values['employee_id'] or not values['name']: raise ValueError('Employee ID and name are required.')
        if values['employment_status'] not in EMP_STATUSES: raise ValueError('Invalid employment status.')
    elif kind == 'vendor':
        if not values['name']: raise ValueError('Vendor name is required.')
    return values


def commit_insert(table, values):
    keys = list(values)
    return db().execute(f'INSERT INTO {table} ({",".join(keys)}) VALUES ({",".join("?" for _ in keys)})', tuple(values.values()))


def commit_update(table, values, ident):
    keys = list(values)
    return db().execute(f'UPDATE {table} SET {",".join(k+"=?" for k in keys)} WHERE id=?', (*values.values(), ident))


def timestamp(): return datetime.now().isoformat(timespec='seconds')


def get_row(table, ident):
    row = db().execute(f'SELECT * FROM {table} WHERE id=?',(ident,)).fetchone()
    if row is None: abort(404)
    return row


def paginate(query, params, count_query, page=1, page_size=20):
    total = db().execute(count_query, params).fetchone()[0]
    pages = max(1, (total + page_size - 1) // page_size)
    page = min(max(1,page),pages)
    rows = db().execute(query+' LIMIT ? OFFSET ?', (*params,page_size,(page-1)*page_size)).fetchall()
    return rows, page, pages, total


@app.route('/setup', methods=['GET','POST'])
def setup():
    if db().execute('SELECT 1 FROM users LIMIT 1').fetchone(): return redirect(url_for('login'))
    if app.config['ACCESS_MODE'] == 'cloud' and not app.config.get('TESTING'):
        abort(403, description='Create the administrator privately with: python manage_admin.py create')
    if (request.remote_addr not in ('127.0.0.1', '::1') or request.host.split(':')[0].lower() not in ('127.0.0.1', 'localhost')) and not app.config.get('TESTING'):
        abort(403, description='Administrator setup must be completed on the hosting PC using http://127.0.0.1:8000/setup.')
    if request.method == 'POST':
        username = clean(request.form.get('username'), 50)
        password = request.form.get('password','')
        if len(username) < 3 or len(password) < 12 or password != request.form.get('confirm'):
            flash('Use a username of at least 3 characters, a password of at least 12 characters, and matching confirmation.', 'danger')
        else:
            try:
                commit_insert('users',{'username':username,'password_hash':generate_password_hash(password),'created_at':timestamp()})
                db().commit(); flash('Administrator created. Sign in.', 'success')
                return redirect(url_for('login'))
            except sqlite3.IntegrityError: flash('That username already exists.','danger')
    return render_template('auth.html', mode='setup')


@app.route('/login', methods=['GET','POST'])
def login():
    if not db().execute('SELECT 1 FROM users LIMIT 1').fetchone():
        if app.config['ACCESS_MODE'] in ('tunnel', 'cloud'):
            abort(503, description='Administrator setup is required before signing in. In cloud mode, use the hosting provider private Bash console: python manage_admin.py create.')
        return redirect(url_for('setup'))
    if request.method == 'POST':
        user = db().execute('SELECT * FROM users WHERE username=?', (clean(request.form.get('username'),50),)).fetchone()
        if user and check_password_hash(user['password_hash'], request.form.get('password','')):
            session.clear(); session.permanent=True; session['uid']=user['id']
            candidate = request.args.get('next','')
            return redirect(candidate if candidate.startswith('/') and not candidate.startswith('//') else url_for('dashboard'))
        flash('Invalid username or password.','danger')
    return render_template('auth.html', mode='login')


@app.post('/logout')
@login_required
def logout():
    session.clear(); return redirect(url_for('login'))


@app.route('/password',methods=['GET','POST'])
@login_required
def password():
    if request.method == 'POST':
        old,new = request.form.get('old',''),request.form.get('new','')
        record=db().execute('SELECT password_hash FROM users WHERE id=?',(g.user['id'],)).fetchone()
        if not check_password_hash(record['password_hash'],old): flash('Current password is incorrect.','danger')
        elif len(new)<12 or new != request.form.get('confirm'): flash('New password must have at least 12 characters and match confirmation.','danger')
        else:
            db().execute('UPDATE users SET password_hash=? WHERE id=?',(generate_password_hash(new),g.user['id']))
            db().commit(); session.clear(); flash('Password changed. Please sign in.','success'); return redirect(url_for('login'))
    return render_template('auth.html',mode='password')


@app.get('/')
@login_required
def dashboard():
    counts={r['status']:r['n'] for r in db().execute('SELECT status,COUNT(*) n FROM assets GROUP BY status')}
    expiring=db().execute('SELECT * FROM assets WHERE warranty_end BETWEEN ? AND ? AND status != ? ORDER BY warranty_end LIMIT 10',(date.today().isoformat(),(date.today()+timedelta(days=30)).isoformat(),'Retired')).fetchall()
    expired=db().execute('SELECT COUNT(*) FROM assets WHERE warranty_end < ? AND status != ?',(date.today().isoformat(),'Retired')).fetchone()[0]
    recent=db().execute('SELECT * FROM assets ORDER BY id DESC LIMIT 8').fetchall()
    return render_template('dashboard.html',counts=counts,total=sum(counts.values()),expiring=expiring,expired=expired,recent=recent)


@app.get('/assets')
@login_required
def assets():
    category=clean(request.args.get('category'))
    status=clean(request.args.get('status'))
    q=clean(request.args.get('q'))
    where=[]; params=[]
    if category: where.append('category=?');params.append(category)
    if status: where.append('status=?');params.append(status)
    if q:
        where.append('(asset_id LIKE ? OR asset_name LIKE ? OR serial_number LIKE ? OR model LIKE ? OR hostname LIKE ? OR location LIKE ?)')
        params.extend(['%'+q+'%']*6)
    cond=' WHERE '+' AND '.join(where) if where else ''
    rows,page,pages,total=paginate('SELECT * FROM assets'+cond+' ORDER BY id DESC',tuple(params),'SELECT COUNT(*) FROM assets'+cond,int(request.args.get('page','1')) if request.args.get('page','1').isdigit() else 1)
    return render_template('assets.html',rows=rows,page=page,pages=pages,total=total,category=category,status=status,q=q)


@app.route('/assets/new',methods=['GET','POST'])
@login_required
def asset_new():
    if request.method=='POST':
        try:
            values=validated(ASSET_COLUMNS,request.form,'asset')
            if values['status']=='Assigned': raise ValueError('Use Assign on an existing asset to set Assigned status.')
            values.update(created_at=timestamp(),updated_at=timestamp())
            cur=commit_insert('assets',values)
            ident=cur.lastrowid
            db().execute('UPDATE assets SET asset_id=? WHERE id=?',(f'IIMT-{ident:06d}',ident)); db().commit()
            flash('Asset created.','success'); return redirect(url_for('asset_detail',ident=ident))
        except (ValueError,sqlite3.IntegrityError) as e: db().rollback();flash(str(e),'danger')
    return render_template('asset_form.html',asset=None)


@app.route('/assets/<int:ident>/edit',methods=['GET','POST'])
@login_required
def asset_edit(ident):
    asset=get_row('assets',ident)
    if request.method=='POST':
        try:
            values=validated(ASSET_COLUMNS,request.form,'asset')
            active=db().execute('SELECT id FROM assignments WHERE asset_id=? AND return_date IS NULL',(ident,)).fetchone()
            if active and values['status'] != 'Assigned': raise ValueError('Return the assigned asset before changing its status.')
            if not active and values['status']=='Assigned': raise ValueError('Use Assign to mark an asset Assigned.')
            values['updated_at']=timestamp()
            commit_update('assets',values,ident); db().commit()
            flash('Asset updated.','success'); return redirect(url_for('asset_detail',ident=ident))
        except (ValueError,sqlite3.IntegrityError) as e: db().rollback();flash(str(e),'danger')
    return render_template('asset_form.html',asset=asset)


@app.get('/assets/<int:ident>')
@login_required
def asset_detail(ident):
    asset=get_row('assets',ident)
    history=db().execute('''SELECT a.*,e.employee_id employee_code,e.name employee_name
    FROM assignments a JOIN employees e ON e.id=a.employee_id WHERE a.asset_id=? ORDER BY a.id DESC''',(ident,)).fetchall()
    maintenance=db().execute('SELECT * FROM maintenance WHERE asset_id=? ORDER BY service_date DESC,id DESC',(ident,)).fetchall()
    employees=db().execute("SELECT * FROM employees WHERE employment_status='Active' ORDER BY name").fetchall()
    return render_template('asset_detail.html',asset=asset,history=history,maintenance=maintenance,employees=employees)


@app.post('/assets/<int:ident>/retire')
@login_required
def retire(ident):
    get_row('assets',ident)
    if db().execute('SELECT 1 FROM assignments WHERE asset_id=? AND return_date IS NULL',(ident,)).fetchone():
        flash('Return the asset before retiring it.','danger')
    else:
        db().execute("UPDATE assets SET status='Retired',updated_at=? WHERE id=?",(timestamp(),ident));db().commit();flash('Asset retired.','success')
    return redirect(url_for('asset_detail',ident=ident))


@app.post('/assets/<int:ident>/assign')
@login_required
def assign(ident):
    asset=get_row('assets',ident)
    try:
        if asset['status']!='Available': raise ValueError('Only Available assets can be assigned.')
        employee_id=int(request.form.get('employee_id',''))
        emp=get_row('employees',employee_id)
        if emp['employment_status']!='Active': raise ValueError('Select an active employee.')
        issue_date=validate_date(request.form.get('issue_date'),'Issue date',True)
        commit_insert('assignments',{'asset_id':ident,'employee_id':employee_id,'issue_date':issue_date,
            'issue_remarks':clean(request.form.get('remarks'),2000),'created_at':timestamp()})
        db().execute("UPDATE assets SET status='Assigned',updated_at=? WHERE id=?",(timestamp(),ident));db().commit()
        flash('Asset assigned; permanent history entry recorded.','success')
    except (ValueError,sqlite3.IntegrityError) as e: db().rollback();flash(str(e),'danger')
    return redirect(url_for('asset_detail',ident=ident))


@app.post('/assets/<int:ident>/return')
@login_required
def return_asset(ident):
    get_row('assets',ident)
    record=db().execute('SELECT * FROM assignments WHERE asset_id=? AND return_date IS NULL',(ident,)).fetchone()
    try:
        if not record: raise ValueError('This asset has no current assignment.')
        returned=validate_date(request.form.get('return_date'),'Return date',True)
        if returned < record['issue_date']: raise ValueError('Return date cannot precede issue date.')
        db().execute('UPDATE assignments SET return_date=?,return_remarks=? WHERE id=?',
            (returned,clean(request.form.get('remarks'),2000),record['id']))
        db().execute("UPDATE assets SET status='Available',updated_at=? WHERE id=?",(timestamp(),ident));db().commit()
        flash('Asset returned. Assignment history retained.','success')
    except ValueError as e: db().rollback();flash(str(e),'danger')
    return redirect(url_for('asset_detail',ident=ident))


@app.post('/assets/<int:ident>/maintenance')
@login_required
def maintenance_add(ident):
    get_row('assets',ident)
    try:
        service_date=validate_date(request.form.get('service_date'),'Service date',True)
        description=clean(request.form.get('description'),2000)
        if not description: raise ValueError('Description is required.')
        cost=clean(request.form.get('cost'))
        cost=float(cost) if cost else None
        if cost is not None and not 0<=cost<=1e12: raise ValueError('Invalid maintenance cost.')
        commit_insert('maintenance',{'asset_id':ident,'service_date':service_date,'description':description,
            'provider':clean(request.form.get('provider')),'cost':cost,
            'remarks':clean(request.form.get('remarks'),2000),'created_at':timestamp()})
        db().commit();flash('Maintenance entry saved.','success')
    except ValueError as e: db().rollback();flash(str(e),'danger')
    return redirect(url_for('asset_detail',ident=ident))


@app.route('/employees',methods=['GET','POST'])
@login_required
def employees():
    if request.method=='POST':
        try:
            values=validated(EMP_COLUMNS,request.form,'employee'); commit_insert('employees',values);db().commit();flash('Employee saved.','success')
            return redirect(url_for('employees'))
        except (ValueError,sqlite3.IntegrityError) as e:db().rollback();flash(str(e),'danger')
    q=clean(request.args.get('q'))
    rows=db().execute('SELECT * FROM employees WHERE name LIKE ? OR employee_id LIKE ? OR department LIKE ? ORDER BY name',tuple(['%'+q+'%']*3)).fetchall()
    return render_template('people.html',kind='employees',rows=rows,record=None,q=q)


@app.route('/employees/<int:ident>/edit',methods=['GET','POST'])
@login_required
def employee_edit(ident):
    record=get_row('employees',ident)
    if request.method=='POST':
        try:
            values=validated(EMP_COLUMNS,request.form,'employee');commit_update('employees',values,ident);db().commit();flash('Employee updated.','success');return redirect(url_for('employees'))
        except (ValueError,sqlite3.IntegrityError) as e:db().rollback();flash(str(e),'danger')
    rows=db().execute('SELECT * FROM employees ORDER BY name').fetchall()
    return render_template('people.html',kind='employees',rows=rows,record=record,q='')


@app.route('/vendors',methods=['GET','POST'])
@login_required
def vendors():
    if request.method=='POST':
        try:
            values=validated(VENDOR_COLUMNS,request.form,'vendor');commit_insert('vendors',values);db().commit();flash('Vendor saved.','success');return redirect(url_for('vendors'))
        except (ValueError,sqlite3.IntegrityError) as e:db().rollback();flash(str(e),'danger')
    rows=db().execute('SELECT * FROM vendors ORDER BY name').fetchall()
    return render_template('people.html',kind='vendors',rows=rows,record=None,q='')


@app.route('/vendors/<int:ident>/edit',methods=['GET','POST'])
@login_required
def vendor_edit(ident):
    record=get_row('vendors',ident)
    if request.method=='POST':
        try:
            values=validated(VENDOR_COLUMNS,request.form,'vendor');commit_update('vendors',values,ident);db().commit();flash('Vendor updated.','success');return redirect(url_for('vendors'))
        except (ValueError,sqlite3.IntegrityError) as e:db().rollback();flash(str(e),'danger')
    rows=db().execute('SELECT * FROM vendors ORDER BY name').fetchall()
    return render_template('people.html',kind='vendors',rows=rows,record=record,q='')


@app.get('/reports')
@login_required
def reports():
    kind=request.args.get('type','category')
    if kind=='employee':
        rows=db().execute('''SELECT e.employee_id,e.name,e.department, a.asset_id,a.asset_name,a.category,s.issue_date
        FROM assignments s JOIN employees e ON e.id=s.employee_id JOIN assets a ON a.id=s.asset_id
        WHERE s.return_date IS NULL ORDER BY e.name,a.asset_name''').fetchall()
        columns=['employee_id','name','department','asset_id','asset_name','category','issue_date']; title='Employee-wise assigned assets'
    elif kind=='warranty':
        rows=db().execute("SELECT asset_id,asset_name,category,warranty_end,status,location FROM assets WHERE warranty_end IS NOT NULL AND status != 'Retired' ORDER BY warranty_end").fetchall()
        columns=['asset_id','asset_name','category','warranty_end','status','location'];title='Warranty expiry report'
    elif kind=='history':
        rows=db().execute('''SELECT a.asset_id,a.asset_name,e.employee_id,e.name,s.issue_date,s.return_date,s.issue_remarks,s.return_remarks
        FROM assignments s JOIN assets a ON a.id=s.asset_id JOIN employees e ON e.id=s.employee_id ORDER BY s.id DESC''').fetchall()
        columns=['asset_id','asset_name','employee_id','name','issue_date','return_date','issue_remarks','return_remarks'];title='Assignment history'
    else:
        kind='category';rows=db().execute('SELECT category,status,COUNT(*) asset_count,ROUND(SUM(COALESCE(purchase_cost,0)),2) total_cost FROM assets GROUP BY category,status ORDER BY category,status').fetchall()
        columns=['category','status','asset_count','total_cost'];title='Category-wise inventory'
    if request.args.get('format')=='xlsx': return excel_response(columns,rows,f'IIMT_{kind}_report.xlsx')
    return render_template('reports.html',rows=rows,columns=columns,title=title,kind=kind)


def excel_response(headers,rows,filename):
    book=Workbook();ws=book.active;ws.title='IIMT'
    ws.append(headers)
    for row in rows:
        ws.append([row.get(k) if isinstance(row,dict) else row[k] for k in headers])
    ws.freeze_panes='A2';ws.auto_filter.ref=ws.dimensions
    from openpyxl.styles import Font,PatternFill
    for cell in ws[1]: cell.font=Font(color='FFFFFF',bold=True);cell.fill=PatternFill('solid',fgColor='183153')
    for col in ws.columns:
        col_letter=col[0].column_letter
        ws.column_dimensions[col_letter].width=min(42,max(14,max(len(str(c.value or '')) for c in col)+2))
    bio=io.BytesIO();book.save(bio);bio.seek(0)
    return send_file(bio,as_attachment=True,download_name=filename,mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


@app.get('/export/<kind>')
@login_required
def export(kind):
    if kind=='assets':
        headers=['asset_id']+ASSET_COLUMNS;rows=db().execute('SELECT * FROM assets ORDER BY id').fetchall()
    elif kind=='employees': headers=EMP_COLUMNS;rows=db().execute('SELECT * FROM employees ORDER BY id').fetchall()
    elif kind=='vendors': headers=VENDOR_COLUMNS;rows=db().execute('SELECT * FROM vendors ORDER BY id').fetchall()
    else: abort(404)
    return excel_response(headers,rows,f'IIMT_{kind}.xlsx')


@app.get('/template/<kind>')
@login_required
def template_download(kind):
    if kind=='assets':headers=ASSET_COLUMNS
    elif kind=='employees':headers=EMP_COLUMNS
    else:abort(404)
    return excel_response(headers,[],f'IIMT_{kind}_import_template.xlsx')


@app.route('/import',methods=['GET','POST'])
@login_required
def import_excel():
    if request.method=='POST':
        kind=request.form.get('kind','')
        if kind not in ('assets','employees'): flash('Choose assets or employees.','danger');return redirect(url_for('import_excel'))
        upload=request.files.get('file')
        if not upload or not upload.filename.lower().endswith('.xlsx'): flash('Upload an .xlsx workbook.','danger');return redirect(url_for('import_excel'))
        try:
            book=load_workbook(upload.stream,read_only=True,data_only=True)
            sheet=book.active
            iterator=sheet.iter_rows(values_only=True)
            header=[str(v).strip() if v is not None else '' for v in next(iterator)]
            columns=ASSET_COLUMNS if kind=='assets' else EMP_COLUMNS
            if not set(columns).issubset(header): raise ValueError('Excel columns do not match the template. Download and use the correct template.')
            if sheet.max_row and sheet.max_row>2001: raise ValueError('Maximum 2,000 data rows per import.')
            added=0
            for line,raw in enumerate(iterator,start=2):
                if all(v is None or str(v).strip()=='' for v in raw): continue
                if added>=2000: raise ValueError('Maximum 2,000 non-empty rows per import.')
                data={key:raw[header.index(key)] if header.index(key)<len(raw) else '' for key in columns}
                for field in DATE_FIELDS.intersection(data):
                    if isinstance(data[field],(datetime,date)): data[field]=data[field].date().isoformat() if isinstance(data[field],datetime) else data[field].isoformat()
                if kind=='assets' and not data.get('status'):data['status']='Available'
                if kind=='employees' and not data.get('employment_status'):data['employment_status']='Active'
                try:
                    values=validated(columns,data,'asset' if kind=='assets' else 'employee')
                    if kind=='assets':
                        if values['status']=='Assigned': raise ValueError('Use assignment screen to assign assets.')
                        values.update(created_at=timestamp(),updated_at=timestamp())
                        cur=commit_insert('assets',values);db().execute('UPDATE assets SET asset_id=? WHERE id=?',(f'IIMT-{cur.lastrowid:06d}',cur.lastrowid))
                    else:commit_insert('employees',values)
                except (ValueError,sqlite3.IntegrityError) as e: raise ValueError(f'Row {line}: {e}')
                added+=1
            db().commit();flash(f'Imported {added} {kind} successfully.','success')
        except Exception as e:
            db().rollback();flash(f'Import failed; no rows were saved. {str(e)[:240]}','danger')
        return redirect(url_for('import_excel'))
    return render_template('import.html')


@app.route('/backup',methods=['GET','POST'])
@login_required
def backup():
    if request.method=='POST':
        name='iimt_backup_'+datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+secrets.token_hex(3)+'.sqlite3'
        dest=BACKUPS/name
        source=sqlite3.connect(app.config['DATABASE'])
        target=sqlite3.connect(dest)
        try: source.backup(target)
        finally:target.close();source.close()
        flash('Backup created. Download and keep a separate secure copy.','success')
        return send_file(dest,as_attachment=True,download_name=name,mimetype='application/octet-stream')
    files=sorted(BACKUPS.glob('iimt_backup_*.sqlite3'),reverse=True)[:15]
    return render_template('backup.html',files=files)


@app.get('/backup/download/<name>')
@login_required
def backup_download(name):
    if Path(name).name!=name or not name.startswith('iimt_backup_') or not name.endswith('.sqlite3'):abort(404)
    dest=BACKUPS/name
    if not dest.is_file():abort(404)
    return send_file(dest,as_attachment=True,download_name=name,mimetype='application/octet-stream')


@app.errorhandler(CSRFError)
def csrf_problem(error):
    return render_template('error.html',message='Security token expired or invalid. Refresh the page and try again.'),400


@app.errorhandler(403)
def forbidden(error): return render_template('error.html',message=str(error.description)),403


@app.errorhandler(404)
def missing(error):return render_template('error.html',message='Page not found.'),404


if __name__=='__main__':
    print('Development server only; use start.bat / waitress for normal LAN operation.')
    app.run(host='127.0.0.1',port=8000,debug=False)
