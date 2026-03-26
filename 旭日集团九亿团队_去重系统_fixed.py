import os, re, sqlite3, webbrowser, sys, time, json, pandas as pd, html, secrets
from datetime import datetime
from threading import Timer
from io import BytesIO
from flask import Flask, g, redirect, request, send_file, session, url_for, abort

app = Flask(__name__)
app.secret_key = 'xuri_jiuyi_group_ultimate_pro_max_2024'

# ===== 系统常量 =====
SYSTEM_NAME = '旭日集团九亿团队'
SYSTEM_VERSION = '自强不息最终版18.168.1'
SYSTEM_SUB = '专业数据管理平台'
OWNER_ACCOUNT = '小羽'

# ===== 安全配置 =====
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
    PERMANENT_SESSION_LIFETIME=3600,
)

# 登录失败限速（IP -> [时间戳列表]）
_login_attempts = {}
_LOGIN_MAX = 5
_LOGIN_WINDOW = 300
_LOGIN_LOCKOUT = 600

def _check_rate_limit(ip):
    now = time.time()
    attempts = _login_attempts.get(ip, [])
    attempts = [t for t in attempts if now - t < _LOGIN_WINDOW]
    _login_attempts[ip] = attempts
    if len(attempts) >= _LOGIN_MAX:
        remaining = int(_LOGIN_LOCKOUT - (now - attempts[0]))
        return False, max(0, remaining)
    return True, 0

def _record_failed_login(ip):
    now = time.time()
    _login_attempts.setdefault(ip, []).append(now)

def _clear_login_attempts(ip):
    _login_attempts.pop(ip, None)

def generate_csrf():
    if 'csrf_token' not in session:
        session['csrf_token'] = secrets.token_hex(32)
    return session['csrf_token']

def validate_csrf():
    token = request.form.get('_csrf') or request.headers.get('X-CSRF-Token', '')
    if not token or token != session.get('csrf_token'):
        abort(403)

def e(text):
    return html.escape(str(text)) if text is not None else ''

@app.after_request
def set_security_headers(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'SAMEORIGIN'
    response.headers['X-XSS-Protection'] = '1; mode=block'
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    response.headers['Content-Security-Policy'] = (
        "default-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        "script-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; "
        "font-src 'self' data:;"
    )
    return response

# --- 1. 核心配置 ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'data.db')
TEMP_FOLDER = os.path.join(BASE_DIR, 'temp')
STATIC_FOLDER = os.path.join(BASE_DIR, 'static')
os.makedirs(TEMP_FOLDER, exist_ok=True)
os.makedirs(STATIC_FOLDER, exist_ok=True)

# --- 2. 震撼视觉 UI ---
UI_STYLE = """
<style>
    :root { 
        --primary: #818cf8; --gold: #fbbf24;
        --panel-bg: rgba(15, 23, 42, 0.88); --border: rgba(255, 255, 255, 0.12);
        --text: #f8fafc; --text-dim: #94a3b8;
        --danger: #ef4444; --success: #22c55e; --warn: #f59e0b;
        --teal: #2dd4bf;
    }
    * { font-family: "Microsoft YaHei", "PingFang SC", sans-serif; box-sizing: border-box; transition: background 0.2s, transform 0.2s, opacity 0.2s; }
    body { margin: 0; background: url('/static/main_bg.jpg') no-repeat center center fixed; background-size: cover; color: var(--text); display: flex; height: 100vh; overflow: hidden; }
    .login-body { background: url('/static/login_bg.jpg') no-repeat center center fixed !important; background-size: cover !important; justify-content: center; align-items: center; }

    /* ===== 侧边栏 ===== */
    .sidebar { width: 260px; background: rgba(10, 16, 35, 0.96); backdrop-filter: blur(24px); padding: 20px 16px; border-right: 1px solid var(--border); display: flex; flex-direction: column; gap: 6px; flex-shrink: 0; }
    .sidebar-logo { text-align: center; padding: 16px 0 20px; border-bottom: 1px solid var(--border); margin-bottom: 8px; }
    .sidebar-logo h2 { color: var(--gold); margin: 0; font-size: 16px; letter-spacing: 2px; }
    .sidebar-logo .ver { font-size: 9px; color: var(--teal); letter-spacing: 1px; margin: 3px 0 0; opacity: 0.8; }
    .sidebar-logo p { font-size: 10px; color: var(--text-dim); letter-spacing: 2px; margin: 4px 0 0; }
    .sidebar-user { background: rgba(251,191,36,0.08); border: 1px solid rgba(251,191,36,0.25); padding: 12px 14px; border-radius: 12px; margin-bottom: 8px; }
    .sidebar-user .label { font-size: 11px; color: var(--text-dim); }
    .sidebar-user .name { font-weight: bold; color: var(--gold); font-size: 15px; margin-top: 4px; }
    .sidebar-user .role-tag { font-size: 10px; color: var(--teal); margin-top: 2px; }
    .side-nav { color: var(--text-dim); text-decoration: none; padding: 12px 16px; border-radius: 10px; display: flex; justify-content: space-between; align-items: center; font-size: 13.5px; }
    .side-nav:hover { background: rgba(129,140,248,0.15); color: var(--primary); transform: translateX(4px); }
    .side-nav.active { background: rgba(129,140,248,0.2); color: var(--primary); font-weight: bold; }
    .side-nav .badge { padding: 3px 9px; border-radius: 20px; font-size: 11px; font-weight: bold; background: rgba(251,191,36,0.2); color: var(--gold); border: 1px solid rgba(251,191,36,0.4); }
    .side-nav .badge-blue { background: rgba(129,140,248,0.2); color: var(--primary); border-color: rgba(129,140,248,0.4); }
    .side-nav .badge-teal { background: rgba(45,212,191,0.2); color: var(--teal); border-color: rgba(45,212,191,0.4); }
    .side-divider { border-top: 1px solid var(--border); margin: 6px 0; }
    .side-logout { margin-top: auto; color: var(--danger) !important; }
    .side-logout:hover { background: rgba(239,68,68,0.1) !important; color: var(--danger) !important; }

    /* ===== 主区域 ===== */
    .main { flex: 1; padding: 24px 28px; overflow-y: auto; background: rgba(0,0,0,0.35); }

    /* ===== 面板 ===== */
    .panel { background: var(--panel-bg); backdrop-filter: blur(30px); padding: 22px 24px; border-radius: 18px; border: 1px solid var(--border); margin-bottom: 20px; box-shadow: 0 12px 40px rgba(0,0,0,0.45); }
    .panel-title { font-size: 16px; font-weight: bold; color: var(--gold); margin: 0 0 18px; display: flex; align-items: center; gap: 8px; }
    .panel-title .sub { font-size: 12px; font-weight: normal; color: var(--text-dim); margin-left: 4px; }
    .panel-teal { border-color: rgba(45,212,191,0.25); }
    .panel-teal .panel-title { color: var(--teal); }

    /* ===== 统计卡 ===== */
    .stats-row { display: flex; gap: 16px; margin-bottom: 20px; }
    .stat-card { flex: 1; background: rgba(255,255,255,0.04); border: 1px solid var(--border); border-radius: 14px; padding: 18px 20px; }
    .stat-card .num { font-size: 28px; font-weight: bold; }
    .stat-card .label { font-size: 12px; color: var(--text-dim); margin-top: 4px; }
    .stat-card.gold { border-color: rgba(251,191,36,0.3); }
    .stat-card.gold .num { color: var(--gold); }
    .stat-card.blue { border-color: rgba(129,140,248,0.3); }
    .stat-card.blue .num { color: var(--primary); }
    .stat-card.green { border-color: rgba(34,197,94,0.3); }
    .stat-card.green .num { color: var(--success); }
    .stat-card.teal { border-color: rgba(45,212,191,0.3); }
    .stat-card.teal .num { color: var(--teal); }

    /* ===== 确认横幅 ===== */
    .confirm-banner { background: rgba(251,191,36,0.08); border: 1.5px solid rgba(251,191,36,0.5); border-radius: 16px; padding: 18px 22px; margin-bottom: 20px; display: flex; justify-content: space-between; align-items: center; gap: 20px; }
    .confirm-banner .info h3 { margin: 0 0 6px; color: var(--gold); font-size: 15px; }
    .confirm-banner .info .meta { font-size: 13px; color: var(--text-dim); display: flex; gap: 16px; flex-wrap: wrap; }
    .confirm-banner .meta .hi { color: var(--success); font-weight: bold; }
    .confirm-banner .meta .warn { color: var(--warn); }
    .confirm-banner .actions { display: flex; gap: 10px; flex-shrink: 0; }

    /* ===== 提示横幅 ===== */
    .info-banner { background: rgba(45,212,191,0.06); border: 1px solid rgba(45,212,191,0.25); border-radius: 12px; padding: 12px 16px; margin-bottom: 16px; font-size: 12px; color: var(--teal); }
    .warn-banner { background: rgba(245,158,11,0.06); border: 1px solid rgba(245,158,11,0.3); border-radius: 12px; padding: 12px 16px; margin-bottom: 16px; font-size: 12px; color: var(--warn); }

    /* ===== 表格 ===== */
    table { width: 100%; border-collapse: collapse; }
    thead th { color: var(--text-dim); font-size: 11px; padding: 10px 14px; background: rgba(255,255,255,0.04); text-align: left; text-transform: uppercase; letter-spacing: 0.8px; border-bottom: 1px solid var(--border); }
    thead th:first-child { border-radius: 8px 0 0 0; }
    thead th:last-child { border-radius: 0 8px 0 0; }
    tbody td { padding: 12px 14px; border-bottom: 1px solid rgba(255,255,255,0.05); font-size: 13px; vertical-align: middle; }
    tbody tr:hover td { background: rgba(255,255,255,0.03); }
    tbody tr:last-child td { border-bottom: none; }
    .url-cell { max-width: 260px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-family: monospace; font-size: 12px; color: var(--primary); }
    .file-name { font-weight: 600; color: var(--text); }
    .time-cell { font-size: 12px; color: var(--text-dim); white-space: nowrap; }
    .num-new { color: var(--success); font-weight: bold; }
    .num-dup { color: var(--danger); }
    .num-total { color: var(--text-dim); }

    /* ===== 按钮 ===== */
    .btn { padding: 8px 16px; border-radius: 9px; cursor: pointer; text-decoration: none; color: white; border: none; font-weight: 600; display: inline-flex; align-items: center; gap: 6px; font-size: 12px; white-space: nowrap; }
    .btn:hover { transform: translateY(-2px); filter: brightness(1.15); box-shadow: 0 4px 12px rgba(0,0,0,0.3); }
    .btn:active { transform: translateY(0); }
    .btn-p { background: linear-gradient(135deg, #6366f1, #818cf8); }
    .btn-s { background: linear-gradient(135deg, #16a34a, #22c55e); }
    .btn-d { background: linear-gradient(135deg, #dc2626, #ef4444); }
    .btn-purple { background: linear-gradient(135deg, #7c3aed, #a78bfa); }
    .btn-gold { background: linear-gradient(135deg, #b45309, #fbbf24); color: #1a1a1a; }
    .btn-teal { background: linear-gradient(135deg, #0d9488, #2dd4bf); color: #0a1628; }
    .btn-outline { background: transparent; border: 1px solid var(--border); color: var(--text-dim); }
    .btn-outline:hover { background: rgba(255,255,255,0.08); color: var(--text); }
    .btn-lg { padding: 11px 22px; font-size: 13px; border-radius: 11px; }
    .export-group { display: flex; gap: 6px; align-items: center; }

    /* ===== 上传区 ===== */
    .upload-row { display: flex; gap: 10px; align-items: center; }
    .upload-row input[type=file] { flex: 2; }
    .upload-row select { flex: 1; }

    /* ===== 输入框 ===== */
    input, select { background: rgba(0,0,0,0.45); color: white; border: 1px solid var(--border); padding: 10px 14px; border-radius: 9px; outline: none; font-size: 13px; }
    input::placeholder { color: var(--text-dim); }
    input:focus, select:focus { border-color: var(--primary); box-shadow: 0 0 0 2px rgba(129,140,248,0.2); }
    select option { background: #1e2a3a; }

    /* ===== 员工管理卡 ===== */
    .emp-card { background: rgba(255,255,255,0.04); border: 1px solid var(--border); padding: 16px 20px; border-radius: 14px; display: grid; grid-template-columns: 52px 1fr auto; gap: 16px; align-items: center; margin-bottom: 10px; transition: border-color 0.2s; }
    .emp-card:hover { border-color: rgba(255,255,255,0.2); }
    .emp-avatar { width: 52px; height: 52px; border-radius: 50%; background: linear-gradient(135deg, rgba(129,140,248,0.3), rgba(45,212,191,0.2)); display: flex; align-items: center; justify-content: center; font-size: 22px; border: 1px solid rgba(129,140,248,0.3); }
    .emp-info .emp-name { font-size: 15px; font-weight: bold; color: var(--gold); margin-bottom: 4px; }
    .emp-info .emp-meta { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
    .emp-actions { display: flex; gap: 8px; flex-wrap: wrap; justify-content: flex-end; }
    .badge { padding: 3px 10px; border-radius: 6px; font-size: 11px; font-weight: bold; }
    .badge-gold { background: rgba(251,191,36,0.15); color: var(--gold); border: 1px solid rgba(251,191,36,0.4); }
    .badge-role { background: rgba(255,255,255,0.08); color: var(--text-dim); border: 1px solid var(--border); }
    .badge-teal { background: rgba(45,212,191,0.15); color: var(--teal); border: 1px solid rgba(45,212,191,0.4); }
    .badge-owner { background: rgba(251,191,36,0.2); color: var(--gold); border: 1px solid rgba(251,191,36,0.6); }
    .badge-admin { background: rgba(239,68,68,0.15); color: #fca5a5; border: 1px solid rgba(239,68,68,0.4); }
    .badge-staff { background: rgba(129,140,248,0.15); color: var(--primary); border: 1px solid rgba(129,140,248,0.4); }
    .badge-observer { background: rgba(45,212,191,0.1); color: var(--teal); border: 1px solid rgba(45,212,191,0.3); }

    /* ===== 搜索条 ===== */
    .search-bar { display: flex; gap: 10px; margin-bottom: 18px; }
    .search-bar input { flex: 1; }

    /* ===== 分页 ===== */
    .pagination { display: flex; gap: 8px; margin-top: 18px; align-items: center; }

    /* ===== 空状态 ===== */
    .empty-state { text-align: center; padding: 50px 20px; color: var(--text-dim); }
    .empty-state .icon { font-size: 40px; margin-bottom: 12px; }

    /* ===== 比对模式选择 ===== */
    .compare-mode-row { display: flex; gap: 10px; margin-top: 10px; }
    .compare-mode-row label { display: flex; align-items: center; gap: 8px; padding: 10px 16px; border: 1px solid var(--border); border-radius: 10px; cursor: pointer; font-size: 13px; color: var(--text-dim); transition: all 0.2s; flex: 1; }
    .compare-mode-row label:hover { border-color: var(--teal); color: var(--teal); background: rgba(45,212,191,0.06); }
    .compare-mode-row input[type=radio] { accent-color: var(--teal); width: 15px; height: 15px; }
    .compare-mode-row input[type=radio]:checked + span { color: var(--teal); font-weight: bold; }
    .compare-mode-row label:has(input:checked) { border-color: var(--teal); background: rgba(45,212,191,0.08); color: var(--teal); }

    /* ===== 表单区块 ===== */
    .form-section { background: rgba(129,140,248,0.06); border: 1px solid rgba(129,140,248,0.2); padding: 20px; border-radius: 14px; margin-bottom: 24px; }
    .form-section-title { font-size: 13px; font-weight: bold; color: var(--primary); margin-bottom: 14px; }
    .form-grid { display: flex; gap: 10px; flex-wrap: wrap; }
    .form-grid input, .form-grid select { flex: 1; min-width: 120px; }
    .role-hint { font-size: 11px; color: var(--text-dim); margin-top: 8px; line-height: 1.6; }
    .role-hint span { color: var(--gold); }
</style>
"""

# ===== 角色权限定义 =====
ROLE_CONFIG = {
    '缔造者': {'label': '缔造者', 'badge': 'badge-owner', 'icon': '👑', 'level': 100},
    '管理员': {'label': '管理员', 'badge': 'badge-admin', 'icon': '🛡️', 'level': 80},
    '成员':   {'label': '成员',   'badge': 'badge-staff',  'icon': '👤', 'level': 50},
    '视察者': {'label': '视察者', 'badge': 'badge-observer','icon': '👁️', 'level': 20},
}

# 可查看底库数据的角色（缔造者、管理员）
LIBRARY_ROLES = {'缔造者', '管理员'}

def can_view_library():
    """当前用户是否有权限查看底库数据"""
    return session.get('role', '') in LIBRARY_ROLES

def require_library_access():
    """非底库权限返回 403，否则返回 None（正常继续）"""
    if not can_view_library():
        return (
            "<div style='font-family:Microsoft YaHei,sans-serif;color:#ef4444;"
            "background:#0f172a;height:100vh;display:flex;align-items:center;"
            "justify-content:center;flex-direction:column;gap:12px;'>"
            "<div style='font-size:48px;'>🔒</div>"
            "<div style='font-size:18px;font-weight:bold;'>权限不足</div>"
            "<div style='color:#94a3b8;font-size:13px;'>当前账号无权查看底库数据</div>"
            "<a href='/' style='margin-top:12px;color:#818cf8;font-size:13px;text-decoration:none;'>← 返回控制台</a>"
            "</div>",
            403
        )
    return None

def get_role_badge(role):
    cfg = ROLE_CONFIG.get(role, {'badge': 'badge-role', 'icon': '👤'})
    return f'<span class="badge {cfg["badge"]}">{cfg["icon"]} {role}</span>'

# --- 3. 数据库与逻辑引擎 ---
def get_db():
    if 'db' not in g:
        conn = sqlite3.connect(DB_PATH, timeout=60, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        # WAL 模式：提升并发读写性能，减少锁冲突
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA cache_size=-16000")  # 16MB 缓存
        conn.execute("PRAGMA temp_store=MEMORY")
        g.db = conn
    return g.db

@app.teardown_appcontext
def close_db(e):
    db = g.pop('db', None)
    if db is not None:
        db.close()

def init_db():
    with app.app_context():
        db = get_db()
        db.executescript('''
            CREATE TABLE IF NOT EXISTS master_data (
                content TEXT PRIMARY KEY,
                category TEXT,
                original TEXT,
                file_id INTEGER
            );
            CREATE TABLE IF NOT EXISTS files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT,
                original_rows INTEGER,
                new_rows INTEGER,
                duplicate_rows INTEGER,
                upload_time TEXT,
                operator TEXT,
                compare_mode TEXT DEFAULT 'added_only'
            );
            CREATE TABLE IF NOT EXISTS users (
                username TEXT PRIMARY KEY,
                password TEXT,
                role TEXT,
                created_at TEXT,
                created_by TEXT
            );
            CREATE TABLE IF NOT EXISTS logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT,
                action TEXT,
                log_time TEXT
            );
            CREATE TABLE IF NOT EXISTS added_customers (
                content TEXT PRIMARY KEY,
                category TEXT,
                original TEXT,
                file_id INTEGER
            );
            CREATE TABLE IF NOT EXISTS added_customer_files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT,
                original_rows INTEGER,
                imported_rows INTEGER,
                duplicate_rows INTEGER,
                upload_time TEXT,
                operator TEXT
            );

            -- 重复值明细表（主库上传历史）
            CREATE TABLE IF NOT EXISTS file_duplicates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                file_id INTEGER,
                content TEXT,
                category TEXT,
                original TEXT,
                source TEXT
            );
            -- 重复值明细表（已添加客户库上传历史）
            CREATE TABLE IF NOT EXISTS added_file_duplicates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                file_id INTEGER,
                content TEXT,
                category TEXT,
                original TEXT,
                source TEXT
            );

            -- 性能索引
            CREATE INDEX IF NOT EXISTS idx_master_category ON master_data(category);
            CREATE INDEX IF NOT EXISTS idx_master_file_id ON master_data(file_id);
            CREATE INDEX IF NOT EXISTS idx_master_content ON master_data(content);
            CREATE INDEX IF NOT EXISTS idx_added_category ON added_customers(category);
            CREATE INDEX IF NOT EXISTS idx_added_file_id ON added_customers(file_id);
            CREATE INDEX IF NOT EXISTS idx_added_content ON added_customers(content);
            CREATE INDEX IF NOT EXISTS idx_logs_time ON logs(id DESC);
            CREATE INDEX IF NOT EXISTS idx_file_dup_fid ON file_duplicates(file_id);
            CREATE INDEX IF NOT EXISTS idx_added_dup_fid ON added_file_duplicates(file_id);
        ''')
        # 兼容旧数据库：补充缺失列
        for alter_sql in [
            "ALTER TABLE files ADD COLUMN compare_mode TEXT DEFAULT 'added_only'",
            "ALTER TABLE users ADD COLUMN created_at TEXT",
            "ALTER TABLE users ADD COLUMN created_by TEXT",
        ]:
            try:
                db.execute(alter_sql)
                db.commit()
            except Exception:
                pass
        # 初始化缔造者账号
        now_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        db.execute(
            "INSERT OR IGNORE INTO users VALUES (?, ?, ?, ?, ?)",
            (OWNER_ACCOUNT, "Aa168999", "缔造者", now_str, "系统初始化")
        )
        db.commit()

def log_action(action):
    if 'user' in session:
        db = get_db()
        db.execute("INSERT INTO logs (username, action, log_time) VALUES (?, ?, ?)",
                   (session['user'], action, datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
        db.commit()

# ============================================================
# 核心去重识别引擎 — 主库版本（仅美国/加拿大号码 + 链接）
# ============================================================
# 美国/加拿大 NANP 规则：
#   - 10位数字（不含国家码），或 1+10位
#   - 区号首位 2-9，第二位 0-8
#   - 局号首位 2-9
#   - 格式：(NXX) NXX-XXXX / NXX-NXX-XXXX / +1XXXXXXXXXX 等
_NANP_RE = re.compile(
    r'^(?:\+?1[\s.\-()]?)?'       # 可选 +1 / 1 国家码
    r'(?:\(([2-9][0-8]\d)\)|([2-9][0-8]\d))'  # 区号 NXX
    r'[\s.\-()]?'
    r'([2-9]\d{2})'               # 局号 NXX
    r'[\s.\-()]?'
    r'(\d{4})$'                   # 用户号
)

def _normalize_nanp(raw):
    """提取美国/加拿大号码，返回标准化11位字符串（含国家码1）或None。"""
    s = str(raw).strip()
    # 去除所有非数字和 +
    cleaned = re.sub(r'[^\d]', '', s.replace('+', ''))
    # 统一处理：11位含1前缀，或10位补1前缀
    if len(cleaned) == 11 and cleaned[0] == '1':
        digits10 = cleaned[1:]
    elif len(cleaned) == 10:
        digits10 = cleaned
    else:
        return None
    ac = digits10[0]   # 区号首位
    ac2 = digits10[1]  # 区号第二位
    ex = digits10[3]   # 局号首位
    if ac < '2' or ac > '9':
        return None
    if ac2 > '8':
        return None
    if ex < '2' or ex > '9':
        return None
    # 保留区号1，存储为11位
    return '1' + digits10

def smart_detect(x, force_type=None):
    """主库识别：仅美国/加拿大手机号 + 链接（不含 Telegram）"""
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return None
    raw = str(x).strip()
    if len(raw) < 5:
        return None

    # 链接识别
    if re.search(r'(https?://|www\.)', raw, re.I):
        if force_type in [None, 'auto', 'link']:
            return raw, "🔗 链接", raw

    # 美国/加拿大号码识别
    if force_type in [None, 'auto', 'phone']:
        normalized = _normalize_nanp(raw)
        if normalized:
            return normalized, "📱 号码", raw

    return None

# ============================================================
# 已添加客户库识别引擎（含 Telegram 账号识别）
# ============================================================
# Telegram 用户名规则：以 @ 开头，5-32位字母数字下划线
# 或 t.me/xxx / telegram.me/xxx 链接
_TG_USERNAME_RE = re.compile(
    r'^@([a-zA-Z][a-zA-Z0-9_]{4,31})$'
)
_TG_LINK_RE = re.compile(
    r'(?:https?://)?(?:t\.me|telegram\.me|telegram\.dog)/([a-zA-Z][a-zA-Z0-9_]{4,31})(?:\?.*)?$',
    re.I
)

def _normalize_telegram(raw):
    """识别 Telegram 账号，返回 (标准化key, 原始) 或 None。"""
    s = str(raw).strip()
    # 纯 @username
    m = _TG_USERNAME_RE.match(s)
    if m:
        key = '@' + m.group(1).lower()
        return key, s
    # t.me/username 链接
    m = _TG_LINK_RE.match(s)
    if m:
        key = '@' + m.group(1).lower()
        return key, s
    return None

def smart_detect_added(x, force_type=None):
    """已添加客户库识别：美国/加拿大号码 + 链接 + Telegram 账号"""
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return None
    raw = str(x).strip()
    if len(raw) < 3:
        return None

    # Telegram 账号（优先识别，避免被链接规则误吞）
    if force_type in [None, 'auto', 'telegram']:
        tg = _normalize_telegram(raw)
        if tg:
            key, orig = tg
            return key, "📲 Telegram", orig

    # 链接识别
    if re.search(r'(https?://|www\.)', raw, re.I):
        if force_type in [None, 'auto', 'link']:
            return raw, "🔗 链接", raw

    # 美国/加拿大号码识别
    if force_type in [None, 'auto', 'phone']:
        normalized = _normalize_nanp(raw)
        if normalized:
            return normalized, "📱 号码", raw

    return None

# ============================================================
# 去重核心：使用 SQL 查重，避免全量加载到内存
# ============================================================

# SQLite 绑定参数上限为 999，超出会抛异常。
# 所有 IN (?) 查询必须分块执行，每块最多 _SQL_CHUNK 个参数。
_SQL_CHUNK = 900

def _in_query_chunked(db, sql_template, keys):
    """
    对超大 key 列表执行分块 IN 查询，避免 SQLite SQLITE_MAX_VARIABLE_NUMBER(999) 限制。
    sql_template: 形如 "SELECT content FROM xxx WHERE content IN"
    keys: list[str]
    返回所有匹配 content 的集合。
    """
    result = set()
    for i in range(0, len(keys), _SQL_CHUNK):
        chunk = keys[i:i + _SQL_CHUNK]
        ph = ','.join('?' * len(chunk))
        result.update(r[0] for r in db.execute(f"{sql_template} ({ph})", chunk).fetchall())
    return result

def _delete_chunked(db, sql_template, keys):
    """
    对超大 key 列表执行分块 DELETE IN，避免 SQLite 参数上限。
    sql_template: 形如 "DELETE FROM xxx WHERE content IN"
    """
    for i in range(0, len(keys), _SQL_CHUNK):
        chunk = keys[i:i + _SQL_CHUNK]
        ph = ','.join('?' * len(chunk))
        db.execute(f"{sql_template} ({ph})", chunk)

def dedup_df_against_db(df_col, db, compare_mode):
    """
    主库去重：始终检查 master_data（防止主库内重复），
    compare_mode='added_and_master' 时额外检查 added_customers。
    df_col: DataFrame 中代表 content key 的 Series（已标准化）
    返回布尔 mask（True = 是新数据）
    """
    # 标准化：去除首尾空白，统一为 str
    keys = [str(k).strip() for k in df_col.tolist()]
    if not keys:
        return pd.Series([], dtype=bool)

    # 主库始终与 master_data 比对（防止重复入库）
    master_dups = _in_query_chunked(
        db, "SELECT content FROM master_data WHERE content IN", keys
    )
    if compare_mode == 'added_and_master':
        added_dups = _in_query_chunked(
            db, "SELECT content FROM added_customers WHERE content IN", keys
        )
        dup_set = master_dups | added_dups
    else:
        dup_set = master_dups

    return ~pd.Series(keys, index=df_col.index).isin(dup_set)

def get_dup_details(tdf, db, compare_mode, max_items=300):
    """
    获取重复数据详情：每条重复值 -> 来源库（已添加客户库 / 主库 / 两者）
    分块查询，无参数上限限制。
    返回列表：[{'original': ..., 'category': ..., 'source': ..., 'content': ...}, ...]
    最多返回 max_items 条，避免 session 过大。
    """
    keys = [str(k).strip() for k in tdf['c'].tolist()]
    if not keys:
        return []

    # 主库始终与 master_data 比对
    master_dups = _in_query_chunked(
        db, "SELECT content FROM master_data WHERE content IN", keys
    )
    added_dups = set()
    if compare_mode == 'added_and_master':
        added_dups = _in_query_chunked(
            db, "SELECT content FROM added_customers WHERE content IN", keys
        )

    dup_set = master_dups | added_dups
    details = []
    for row in tdf.itertuples(index=False):
        key = str(row.c).strip()
        if key in dup_set:
            in_added = key in added_dups
            in_master = key in master_dups
            if in_added and in_master:
                source = '已添加客户库 + 主库'
                source_color = '#f59e0b'
            elif in_added:
                source = '已添加客户库'
                source_color = '#2dd4bf'
            else:
                source = '主库'
                source_color = '#818cf8'
            details.append({
                'original': str(row.o),
                'category': str(row.cat),
                'source': source,
                'source_color': source_color,
                'content': key
            })
            if len(details) >= max_items:
                break
    return details

def get_dup_details_added(tdf, db, max_items=300):
    """
    已添加客户库上传时的重复详情（仅与已添加客户库比对）。
    分块查询，无参数上限限制。
    """
    keys = [str(k).strip() for k in tdf['c'].tolist()]
    if not keys:
        return []

    exist_set = _in_query_chunked(
        db, "SELECT content FROM added_customers WHERE content IN", keys
    )
    details = []
    for row in tdf.itertuples(index=False):
        key = str(row.c).strip()
        if key in exist_set:
            details.append({
                'original': str(row.o),
                'category': str(row.cat),
                'source': '已添加客户库',
                'source_color': '#2dd4bf',
                'content': key
            })
            if len(details) >= max_items:
                break
    return details

def parse_file_to_records(f, mode, detect_fn):
    """
    解析上传文件，返回文件内去重后的有效记录列表。
    detect_fn: smart_detect 或 smart_detect_added

    原则：
    - 跳过空值、NaN、纯空白
    - 文件内按标准化 key 去重（防止同一文件内重复）
    - key 统一 strip()，保证与数据库比对一致
    - 导出用 original 字段 = 文件中的原始文本，绝不做任何额外变换
      （手机号保存用户输入原始格式，链接完全原样保留，一字不改）
    """
    fname = f.filename.lower() if hasattr(f, 'filename') else ''
    if fname.endswith(('.xlsx', '.xls')):
        df_raw = pd.read_excel(f, header=None, dtype=str)
        raw_list = df_raw.values.flatten().tolist()
    else:
        content = f.read().decode('utf-8', errors='ignore')
        # 支持更多分隔符：换行、逗号、竖线、制表符等
        raw_list = re.split(r'[\r\n,，|；;\t]+', content)

    valid = []
    seen_keys = set()
    for x in raw_list:
        # 跳过 None / NaN / 空字符串 / 纯空白
        if x is None:
            continue
        if isinstance(x, float):
            continue  # Excel 空单元格读出为 float NaN

        # x_orig：文件中的原始文本，不做任何修改，用于最终导出
        x_orig = str(x)

        # xs：仅用于识别和去重，去除首尾空白
        xs = x_orig.strip()
        if not xs or xs.lower() in ('nan', 'none', 'null', '#n/a', 'n/a'):
            continue

        res = detect_fn(xs, mode)
        if res:
            key, cat, _orig_unused = res
            # 去重 key：统一 strip，保证与数据库 content 完全一致
            key = str(key).strip()
            if key and key not in seen_keys:
                seen_keys.add(key)
                # original 存储 x_orig（原始文本），链接/号码格式零修改
                valid.append({'c': key, 'cat': cat, 'o': x_orig})
    return valid

def build_sidebar(active, user, added_count, p_c, l_c):
    role = session.get('role', '成员')
    role_icon = ROLE_CONFIG.get(role, {}).get('icon', '👤')
    is_lib = role in LIBRARY_ROLES
    is_owner = (user == OWNER_ACCOUNT)

    # 底库导航（仅缔造者/管理员可见）
    lib_nav = f"""
        <a href="/view/phone" class="side-nav {'active' if active=='phone' else ''}">📱 号码资源库 <span class="badge">{p_c}</span></a>
        <a href="/view/link" class="side-nav {'active' if active=='link' else ''}">🔗 链接过滤库 <span class="badge badge-blue">{l_c}</span></a>
        <div class="side-divider"></div>
        <a href="/added-customers" class="side-nav {'active' if active=='added' else ''}">🗄️ 已添加客户库 <span class="badge badge-teal">{added_count}</span></a>
        <div class="side-divider"></div>
        <a href="/logs" class="side-nav {'active' if active=='logs' else ''}">📜 系统操作日志</a>""" if is_lib else ""

    # 员工管理（仅缔造者可见）
    _u_cls = 'active' if active == 'users' else ''
    admin_nav = f'<a href="/admin/users" class="side-nav {_u_cls}">🏢 员工管理系统</a>' if is_owner else ""

    return f"""
    <div class="sidebar">
        <div class="sidebar-logo">
            <h2>⛅ {SYSTEM_NAME}</h2>
            <div class="ver">{SYSTEM_VERSION}</div>
            <p>{SYSTEM_SUB}</p>
        </div>
        <div class="sidebar-user">
            <div class="label">当前操作员</div>
            <div class="name">{role_icon} {user}</div>
            <div class="role-tag">{role}</div>
        </div>
        <a href="/" class="side-nav {'active' if active=='home' else ''}">{'📊 全局控制看板' if is_lib else '📤 数据去重上传'}</a>
        {lib_nav}
        {admin_nav}
        <a href="/logout" class="side-nav side-logout">⏻ 退出接入</a>
    </div>"""

# --- 4. 主控面板 ---
@app.route('/')
def index():
    if 'user' not in session:
        return redirect('/login')

    db = get_db()
    is_lib = can_view_library()

    # 底库数据仅管理员/缔造者查询
    if is_lib:
        p_c = db.execute("SELECT COUNT(*) as c FROM master_data WHERE category LIKE '%号码%'").fetchone()['c']
        l_c = db.execute("SELECT COUNT(*) as c FROM master_data WHERE category LIKE '%链接%'").fetchone()['c']
        total_c = p_c + l_c
        added_count = db.execute("SELECT COUNT(*) as c FROM added_customers").fetchone()['c']
        files = db.execute("SELECT * FROM files ORDER BY id DESC LIMIT 20").fetchall()
    else:
        p_c = l_c = total_c = added_count = 0
        files = []

    m = session.get('temp_meta')
    confirm_html = ""
    if m:
        mode_label = "主库+已添加客户库" if m.get('compare_mode') == 'added_and_master' else "主库"
        dup_count = m.get('dup_count', 0)
        # 从临时文件读取重复详情（不存 session，避免 cookie 超限）
        _dup_path = os.path.join(TEMP_FOLDER, f"{m['fid']}_dup.json")
        try:
            with open(_dup_path, 'r', encoding='utf-8') as _df:
                dup_details = json.load(_df)
        except Exception:
            dup_details = []

        # 构建重复明细面板
        dup_detail_html = ""
        if dup_details:
            dup_rows = ""
            for d in dup_details:
                dup_rows += f"""
                <tr>
                    <td style="font-family:monospace; font-size:12px; color:var(--text); max-width:320px; word-break:break-all;">{e(d['original'])}</td>
                    <td style="font-size:11px; color:var(--text-dim); white-space:nowrap;">{e(d['category'])}</td>
                    <td style="font-size:11px; white-space:nowrap;"><span style="background:rgba(0,0,0,0.3); border:1px solid {e(d['source_color'])}; color:{e(d['source_color'])}; padding:2px 8px; border-radius:5px; font-size:10px;">{e(d['source'])}</span></td>
                </tr>"""
            truncated_note = ""
            if dup_count > len(dup_details):
                truncated_note = f'<div style="font-size:11px; color:var(--text-dim); text-align:center; padding:10px 0;">（仅展示前 {len(dup_details)} 条，共 {dup_count} 条重复）</div>'
            dup_detail_html = f"""
            <div style="margin-top:14px; border:1px solid rgba(239,68,68,0.3); border-radius:12px; overflow:hidden;">
                <div style="background:rgba(239,68,68,0.08); padding:10px 16px; display:flex; justify-content:space-between; align-items:center; cursor:pointer; user-select:none;"
                     onclick="var p=document.getElementById('dup_table_wrap'); p.style.display=p.style.display==='none'?'block':'none'; this.querySelector('.toggle-icon').textContent=p.style.display==='none'?'▶ 展开':'▼ 收起'">
                    <span style="font-size:13px; font-weight:bold; color:var(--danger);">🔴 重复值明细 — 共 {dup_count} 条</span>
                    <span class="toggle-icon" style="font-size:12px; color:var(--text-dim);">▶ 展开</span>
                </div>
                <div id="dup_table_wrap" style="display:none; max-height:360px; overflow-y:auto;">
                    <table style="margin:0;">
                        <thead>
                            <tr>
                                <th>原始数据</th>
                                <th>分类</th>
                                <th>重复来源库</th>
                            </tr>
                        </thead>
                        <tbody>{dup_rows}</tbody>
                    </table>
                    {truncated_note}
                </div>
            </div>"""

        confirm_html = f"""
        <div class="confirm-banner" style="flex-direction:column; align-items:stretch;">
            <div style="display:flex; justify-content:space-between; align-items:center; gap:20px;">
                <div class="info">
                    <h3>⚡ 扫描完成：{e(m['filename'])}</h3>
                    <div class="meta">
                        <span>扫描总计 <b>{m['total']}</b></span>
                        <span class="warn">重复剔除 {m['dup_count']}</span>
                        <span class="hi">✅ 有效数据 {m['new_count']}</span>
                    </div>
                </div>
                <div class="actions">
                    <a href="/confirm" class="btn btn-s btn-lg">✅ 确认提交</a>
                    <a href="/cancel" class="btn btn-outline btn-lg">✕ 放弃</a>
                </div>
            </div>
            {dup_detail_html}
        </div>"""

    err_html = ""
    err_msg = session.pop('upload_error', None)
    if err_msg:
        err_html = f'<div class="warn-banner">⚠️ {e(err_msg)}</div>'

    sidebar = build_sidebar('home', session['user'], added_count, p_c, l_c)

    # ===== 成员视图：仅上传面板 =====
    if not is_lib:
        upload_panel = f"""
        <div class="panel">
            <div class="panel-title">📤 数据去重上传 <span class="sub">· 自动识别美国/加拿大号码及链接</span></div>
            <form action="/upload" method="post" enctype="multipart/form-data">
                <div class="upload-row">
                    <input type="file" name="file" accept=".xlsx,.xls,.csv,.txt" required style="flex:3;">
                    <select name="mode" style="flex:1.2;">
                        <option value="auto">🔍 自动识别模式</option>
                        <option value="phone">📱 仅手机号码</option>
                        <option value="link">🔗 仅链接地址</option>
                    </select>
                    <button class="btn btn-gold btn-lg" type="submit" style="flex:1.2; justify-content:center;">
                        🚀 开始扫描
                    </button>
                </div>
                <input type="hidden" name="compare_mode" value="added_only">
                <div style="margin-top:10px; font-size:12px; color:var(--text-dim);">
                    ✅ 支持 .xlsx .xls .csv .txt 格式 &nbsp;·&nbsp; 识别范围：美国·加拿大号码 + 链接
                </div>
            </form>
        </div>"""
        return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>{SYSTEM_NAME} · {SYSTEM_VERSION}</title>{UI_STYLE}</head>
<body>
{sidebar}
<div class="main">
    {err_html}
    {confirm_html}
    {upload_panel}
</div>
</body></html>"""

    # ===== 管理员/缔造者视图：完整面板 =====
    rows = ""
    for f in files:
        try:
            mode_tag = f['compare_mode'] or 'added_only'
        except Exception:
            mode_tag = 'added_only'
        mode_label = '<span style="color:var(--teal);font-size:11px;">+客户库</span>' if mode_tag == 'added_and_master' else ''
        rows += f"""
        <tr>
            <td class="time-cell">{e(f['upload_time'])}</td>
            <td class="file-name">{e(f['filename'])}</td>
            <td style="color:var(--text-dim);font-size:12px;">{e(f['operator'])}</td>
            <td class="num-total">{f['original_rows']}</td>
            <td class="num-dup">-{f['duplicate_rows']}</td>
            <td class="num-new">+{f['new_rows']} {mode_label}</td>
            <td>
                <div class="export-group">
                    <a href='/out_ext/{f['id']}/xlsx' class='btn btn-s'>XLSX</a>
                    <a href='/out_ext/{f['id']}/csv' class='btn btn-p'>CSV</a>
                    <a href='/out_ext/{f['id']}/txt' class='btn btn-purple'>TXT</a>
                    {'<a href="/dup_view/' + str(f['id']) + '" class="btn" style="background:rgba(239,68,68,0.15);color:#ef4444;border:1px solid rgba(239,68,68,0.4);">🔴 重复值</a>' if f['duplicate_rows'] > 0 else ''}
                    <a href='/del_f/{f['id']}' class='btn btn-d' onclick="return confirm('彻底删除该批次？')">×</a>
                </div>
            </td>
        </tr>"""

    empty_rows = '<tr><td colspan="7"><div class="empty-state"><div class="icon">📂</div>暂无处理记录，请上传文件开始</div></td></tr>' if not files else ''

    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>{SYSTEM_NAME} · {SYSTEM_VERSION}</title>{UI_STYLE}</head>
<body>
{sidebar}
<div class="main">
    {err_html}
    {confirm_html}

    <div class="stats-row">
        <div class="stat-card gold">
            <div class="num">{total_c:,}</div>
            <div class="label">📦 主库总存量</div>
        </div>
        <div class="stat-card">
            <div class="num" style="color:var(--warn)">{p_c:,}</div>
            <div class="label">📱 号码总数</div>
        </div>
        <div class="stat-card blue">
            <div class="num">{l_c:,}</div>
            <div class="label">🔗 链接总数</div>
        </div>
        <div class="stat-card teal">
            <div class="num">{added_count:,}</div>
            <div class="label">🗄️ 已添加客户</div>
        </div>
    </div>

    <div class="panel">
        <div class="panel-title">📤 智能比对入库 <span class="sub">· 自动识别链接/号码（仅美国·加拿大），实时去重</span></div>
        <div class="info-banner">📦 主库当前共 <b>{total_c:,}</b> 条，上传文件将自动与主库比对去重；选择"同时比对"模式可额外排除已添加客户库（共 <b>{added_count:,}</b> 条）</div>
        <form action="/upload" method="post" enctype="multipart/form-data">
            <div class="upload-row">
                <input type="file" name="file" accept=".xlsx,.xls,.csv,.txt" required style="flex:3;">
                <select name="mode" style="flex:1.2;">
                    <option value="auto">🔍 自动识别模式</option>
                    <option value="phone">📱 仅手机号码</option>
                    <option value="link">🔗 仅链接地址</option>
                </select>
                <button class="btn btn-gold btn-lg" type="submit" style="flex:1.2; justify-content:center;">
                    🚀 开始扫描任务
                </button>
            </div>
            <div class="compare-mode-row">
                <label>
                    <input type="radio" name="compare_mode" value="added_only" checked>
                    <span>📦 仅与主库比对去重（推荐）</span>
                </label>
                <label>
                    <input type="radio" name="compare_mode" value="added_and_master">
                    <span>📦+🗄️ 与主库 + 已添加客户库同时比对</span>
                </label>
            </div>
            <div style="margin-top:10px; font-size:12px; color:var(--text-dim);">
                ✅ 支持 .xlsx .xls .csv .txt 格式 &nbsp;·&nbsp; 识别范围：美国·加拿大号码 + 链接 &nbsp;·&nbsp; 导出时保留原始数据不做修改
            </div>
        </form>
    </div>

    <div class="panel">
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px;">
            <div class="panel-title" style="margin-bottom:0;">🕒 历史处理记录 <span class="sub">· 最近 20 条 · 点击导出按钮下载原始数据</span></div>
            <a href="/files" class="btn btn-outline" style="font-size:12px;">📋 查看全部记录</a>
        </div>
        <table>
            <thead>
                <tr>
                    <th>时间</th>
                    <th>原始文件名</th>
                    <th>操作员</th>
                    <th>总数</th>
                    <th>重复剔除</th>
                    <th>净入库</th>
                    <th>原件导出</th>
                </tr>
            </thead>
            <tbody>{rows}{empty_rows}</tbody>
        </table>
    </div>
</div>
</body></html>"""

# --- 5. 员工管理系统 ---
@app.route('/admin/users', methods=['GET', 'POST'])
def manage_users():
    if session.get('user') != OWNER_ACCOUNT:
        return "权限不足 — 仅限缔造者操作", 403
    db = get_db()
    msg = ''
    msg_color = 'var(--success)'

    if request.method == 'POST':
        action = request.form.get('action', 'add')
        if action == 'add':
            u = request.form.get('u', '').strip()
            p = request.form.get('p', '').strip()
            r = request.form.get('r', '成员')
            if not u or not p:
                msg = '⚠️ 账号和密码不能为空'; msg_color = 'var(--warn)'
            elif u == OWNER_ACCOUNT:
                msg = '⛔ 禁止修改缔造者账号'; msg_color = 'var(--danger)'
            elif r not in ROLE_CONFIG:
                msg = '⚠️ 无效角色'; msg_color = 'var(--warn)'
            elif len(p) < 6:
                msg = '⚠️ 密码长度不能少于6位'; msg_color = 'var(--warn)'
            else:
                now_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                db.execute(
                    "INSERT OR REPLACE INTO users VALUES (?, ?, ?, ?, ?)",
                    (u, p, r, now_str, session['user'])
                )
                db.commit()
                log_action(f"员工管理：新增/更新成员 {u}，角色 {r}")
                msg = f'✅ 成员 [{u}] 已成功配置，角色：{r}'
        elif action == 'reset_pwd':
            u = request.form.get('target_user', '').strip()
            new_p = request.form.get('new_pwd', '').strip()
            if u == OWNER_ACCOUNT:
                msg = '⛔ 禁止修改缔造者密码'; msg_color = 'var(--danger)'
            elif len(new_p) < 6:
                msg = '⚠️ 新密码长度不能少于6位'; msg_color = 'var(--warn)'
            else:
                db.execute("UPDATE users SET password=? WHERE username=?", (new_p, u))
                db.commit()
                log_action(f"员工管理：重置密码 {u}")
                msg = f'✅ 成员 [{u}] 密码已重置'

    users = db.execute("SELECT * FROM users ORDER BY CASE role WHEN '缔造者' THEN 0 WHEN '管理员' THEN 1 WHEN '成员' THEN 2 ELSE 3 END").fetchall()
    p_c = db.execute("SELECT COUNT(*) as c FROM master_data WHERE category LIKE '%号码%'").fetchone()['c']
    l_c = db.execute("SELECT COUNT(*) as c FROM master_data WHERE category LIKE '%链接%'").fetchone()['c']
    added_count = db.execute("SELECT COUNT(*) as c FROM added_customers").fetchone()['c']

    msg_html = f'<div style="background:rgba(0,0,0,0.3); border:1px solid {msg_color}; border-radius:10px; padding:12px 16px; margin-bottom:16px; font-size:13px; color:{msg_color};">{msg}</div>' if msg else ''

    user_list_html = ""
    for u in users:
        is_owner = (u['username'] == OWNER_ACCOUNT)
        role_badge = get_role_badge(u['role'])
        created_info = f"<span style='font-size:11px; color:var(--text-dim);'>注册时间：{u['created_at'] or '早期账号'}</span>" if u['created_at'] else ''
        created_by_info = f"<span style='font-size:11px; color:var(--text-dim); margin-left:8px;'>由 {u['created_by']} 创建</span>" if u['created_by'] and not is_owner else ''

        action_btns = ""
        if not is_owner:
            action_btns = f"""
            <div class="emp-actions">
                <button class="btn btn-outline" style="font-size:11px;"
                    onclick="document.getElementById('rpw_{e(u['username'])}').style.display='flex'">
                    🔑 重置密码
                </button>
                <a href="/admin/del_user/{e(u['username'])}" class="btn btn-d"
                    style="font-size:11px;"
                    onclick="return confirm('确定移除成员【{e(u['username'])}】？此操作不可撤销。')">
                    ✕ 移除成员
                </a>
            </div>
            <div id="rpw_{e(u['username'])}" style="display:none; gap:8px; margin-top:10px; align-items:center; flex-wrap:wrap;">
                <form method="post" style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
                    <input type="hidden" name="action" value="reset_pwd">
                    <input type="hidden" name="target_user" value="{e(u['username'])}">
                    <input name="new_pwd" type="password" placeholder="输入新密码（≥6位）" style="width:180px; flex:none;">
                    <button class="btn btn-s" type="submit" style="font-size:11px;">确认重置</button>
                    <button type="button" class="btn btn-outline" style="font-size:11px;"
                        onclick="document.getElementById('rpw_{e(u['username'])}').style.display='none'">取消</button>
                </form>
            </div>"""

        user_list_html += f"""
        <div class="emp-card">
            <div class="emp-avatar">{'👑' if is_owner else ROLE_CONFIG.get(u['role'], {}).get('icon', '👤')}</div>
            <div class="emp-info">
                <div class="emp-name">{e(u['username'])} {'<span style="font-size:11px; color:var(--teal);">· 系统最高权限</span>' if is_owner else ''}</div>
                <div class="emp-meta">
                    {role_badge}
                    {created_info}
                    {created_by_info}
                </div>
                {action_btns}
            </div>
        </div>"""

    # 角色说明
    role_desc = "".join([
        f"<span style='margin-right:16px;'>{cfg['icon']} <b style='color:var(--gold);'>{r}</b>：Lv{cfg['level']}</span>"
        for r, cfg in ROLE_CONFIG.items()
    ])

    sidebar = build_sidebar('users', session['user'], added_count, p_c, l_c)

    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>员工管理系统 · {SYSTEM_NAME}</title>{UI_STYLE}</head>
<body>
{sidebar}
<div class="main">
    <div class="panel" style="max-width:860px;">
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:22px; border-bottom:1px solid var(--border); padding-bottom:16px;">
            <div>
                <div class="panel-title" style="margin-bottom:4px;">🏢 员工管理系统</div>
                <div style="font-size:12px; color:var(--text-dim);">当前共 {len(users)} 名在职员工 · 仅缔造者可操作</div>
            </div>
            <a href="/" class="btn btn-outline">← 返回控制台</a>
        </div>

        {msg_html}

        <div class="form-section">
            <div class="form-section-title">+ 新增 / 更新员工账号</div>
            <form method="post">
                <input type="hidden" name="action" value="add">
                <div class="form-grid">
                    <input name="u" placeholder="员工账号（唯一标识）" required>
                    <input name="p" type="password" placeholder="登录密码（≥6位）" required>
                    <select name="r">
                        {''.join(f'<option value="{r}">{cfg["icon"]} {r}</option>' for r, cfg in ROLE_CONFIG.items() if r != "缔造者")}
                    </select>
                    <button class="btn btn-s" type="submit">✅ 确认录入</button>
                </div>
                <div class="role-hint">
                    角色说明：
                    <span>👑 缔造者</span> — 系统最高权限（唯一） &nbsp;·&nbsp;
                    <span>🛡️ 管理员</span> — 高级管理权限 &nbsp;·&nbsp;
                    <span>👤 成员</span> — 标准操作权限 &nbsp;·&nbsp;
                    <span>👁️ 视察者</span> — 只读查看权限
                </div>
            </form>
        </div>

        <div style="font-size:12px; color:var(--text-dim); margin-bottom:14px; letter-spacing:0.5px;">
            👥 在职员工名册 ({len(users)} 人)
        </div>
        {user_list_html}
    </div>
</div>
</body></html>"""

@app.route('/admin/del_user/<uname>')
def del_user(uname):
    if session.get('user') != OWNER_ACCOUNT or uname == OWNER_ACCOUNT:
        return "禁止操作", 403
    db = get_db()
    db.execute("DELETE FROM users WHERE username=?", (uname,))
    db.commit()
    log_action(f"员工管理：移除成员 {uname}")
    return redirect('/admin/users')

# --- 6. 上传与入库（主系统）---
@app.route('/upload', methods=['POST'])
def upload():
    if 'user' not in session:
        return redirect('/login')
    f = request.files.get('file')
    mode = request.form.get('mode', 'auto')
    compare_mode = request.form.get('compare_mode', 'added_only')
    if not f or not f.filename:
        return redirect('/')
    try:
        # 主库：使用主库识别引擎（不含 Telegram）
        valid = parse_file_to_records(f, mode, smart_detect)

        if not valid:
            session['upload_error'] = "未识别到美国/加拿大号码或有效链接，请检查文件内容和识别模式"
            return redirect('/')

        tdf = pd.DataFrame(valid)
        db = get_db()

        # 去重：数据库级别校验（零差错）
        is_new_mask = dedup_df_against_db(tdf['c'], db, compare_mode)
        new_df = tdf[is_new_mask]
        dup_df = tdf[~is_new_mask]

        # 收集重复详情（最多 300 条，写入临时文件避免 session cookie 超限）
        dup_details = get_dup_details(dup_df, db, compare_mode, max_items=300)

        fid = int(time.time() * 1000)  # 毫秒级，避免同秒冲突
        tdf.to_csv(os.path.join(TEMP_FOLDER, f"{fid}.csv"), index=False, encoding='utf-8-sig')
        # dup_details 单独存文件，不放入 session（防止超出 4KB cookie 上限导致上传结果消失）
        with open(os.path.join(TEMP_FOLDER, f"{fid}_dup.json"), 'w', encoding='utf-8') as _df:
            json.dump(dup_details, _df, ensure_ascii=False)
        session['temp_meta'] = {
            'fid': fid,
            'filename': f.filename,
            'total': len(tdf),
            'new_count': len(new_df),
            'dup_count': len(tdf) - len(new_df),
            'compare_mode': compare_mode,
        }
        return redirect('/')
    except Exception as ex:
        session['upload_error'] = f"处理出错：{ex}"
        return redirect('/')

@app.route('/confirm')
def confirm():
    if 'user' not in session:
        return redirect('/login')
    m = session.pop('temp_meta', None)
    if m:
        tp = os.path.join(TEMP_FOLDER, f"{m['fid']}.csv")
        if os.path.exists(tp):
            db = get_db()
            df = pd.read_csv(tp, dtype=str)
            compare_mode = m.get('compare_mode', 'added_only')

            # 二次校验：防止在扫描到确认期间数据库发生变化导致重复写入
            is_new_mask = dedup_df_against_db(df['c'], db, compare_mode)
            real_new = df[is_new_mask].reset_index(drop=True)

            db.execute(
                "INSERT INTO files (filename, original_rows, new_rows, duplicate_rows, upload_time, operator, compare_mode) VALUES (?,?,?,?,?,?,?)",
                (m['filename'], m['total'], len(real_new), m['total'] - len(real_new),
                 datetime.now().strftime('%m-%d %H:%M'), session['user'], compare_mode)
            )
            last_id = db.execute("SELECT last_insert_rowid()").fetchone()[0]

            # 使用 itertuples（比 iterrows 快 5~10 倍）批量写入；key 统一 strip 保证一致性
            records = [(str(row.c).strip(), row.cat, row.o, last_id) for row in real_new.itertuples(index=False)]
            db.executemany("INSERT OR IGNORE INTO master_data VALUES (?,?,?,?)", records)

            # 保存全量重复值明细到 file_duplicates（供历史页查看，无条数上限）
            dup_df_all = df[~is_new_mask]
            if len(dup_df_all) > 0:
                all_dup_details = get_dup_details(dup_df_all, db, compare_mode, max_items=999999)
                dup_recs = [
                    (last_id, d['content'], d['category'], d['original'], d['source'])
                    for d in all_dup_details
                ]
                db.executemany(
                    "INSERT INTO file_duplicates (file_id,content,category,original,source) VALUES (?,?,?,?,?)",
                    dup_recs
                )

            # 入库后清理已添加客户库中相同数据（分块删除，无参数上限限制）
            imported_keys = [str(row.c).strip() for row in real_new.itertuples(index=False)]
            if imported_keys:
                _delete_chunked(db, "DELETE FROM added_customers WHERE content IN", imported_keys)

            db.commit()
            try:
                os.remove(tp)
            except Exception:
                pass
            try:
                os.remove(os.path.join(TEMP_FOLDER, f"{m['fid']}_dup.json"))
            except Exception:
                pass
            log_action(f"入库文件: {m['filename']}，净入库 {len(real_new)} 条，比对模式: {compare_mode}，清理客户库 {len(imported_keys)} 条")
    return redirect('/')

# --- 7. 导出 ---
@app.route('/out_ext/<fid>/<fmt>')
def out_ext(fid, fmt):
    if 'user' not in session:
        return redirect('/login')
    blocked = require_library_access()
    if blocked:
        return blocked
    db = get_db()
    f_info = db.execute("SELECT filename FROM files WHERE id=?", (fid,)).fetchone()
    base_name = os.path.splitext(f_info['filename'])[0] if f_info else "export"

    rows = db.execute(
        "SELECT original, category FROM master_data WHERE file_id=? ORDER BY rowid",
        (fid,)
    ).fetchall()

    out = BytesIO()

    if fmt == 'xlsx':
        data = [{'原始数据（导入原样）': r['original'], '分类': r['category']} for r in rows]
        df = pd.DataFrame(data)
        with pd.ExcelWriter(out, engine='openpyxl') as writer:
            df.to_excel(writer, index=False, sheet_name='去重结果')
        mime = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    elif fmt == 'csv':
        data = [{'原始数据': r['original'], '分类': r['category']} for r in rows]
        df = pd.DataFrame(data)
        out.write('\ufeff'.encode('utf-8'))
        out.write(df.to_csv(index=False, lineterminator='\n').encode('utf-8'))
        mime = 'text/csv'
    else:
        lines = [r['original'] for r in rows]
        out.write('\n'.join(lines).encode('utf-8'))
        mime = 'text/plain'

    out.seek(0)
    safe_name = re.sub(r'[\\/:*?"<>|]', '_', base_name)
    return send_file(out, as_attachment=True,
                     download_name=f"去重后_{safe_name}.{fmt}",
                     mimetype=mime)

# --- 7b. 重复值历史查看 ---

def _source_badge(source):
    colors = {
        '已添加客户库': '#2dd4bf',
        '主库': '#f59e0b',
        '两者': '#f97316',
    }
    c = colors.get(source, '#6b7280')
    return (f'<span style="background:rgba(0,0,0,0.3);border:1px solid {c};'
            f'color:{c};padding:2px 8px;border-radius:5px;font-size:10px;">{e(source)}</span>')

@app.route('/dup_view/<int:fid>')
def dup_view(fid):
    if 'user' not in session:
        return redirect('/login')
    blocked = require_library_access()
    if blocked:
        return blocked
    db = get_db()
    f_info = db.execute("SELECT * FROM files WHERE id=?", (fid,)).fetchone()
    if not f_info:
        return "批次不存在", 404

    p = request.args.get('p', 1, type=int)
    per = 100
    offset = (p - 1) * per
    total = db.execute("SELECT COUNT(*) as c FROM file_duplicates WHERE file_id=?", (fid,)).fetchone()['c']
    rows_db = db.execute(
        "SELECT original, category, source FROM file_duplicates WHERE file_id=? ORDER BY id LIMIT ? OFFSET ?",
        (fid, per, offset)
    ).fetchall()

    p_c = db.execute("SELECT COUNT(*) as c FROM master_data WHERE category LIKE '%号码%'").fetchone()['c']
    l_c = db.execute("SELECT COUNT(*) as c FROM master_data WHERE category LIKE '%链接%'").fetchone()['c']
    added_count = db.execute("SELECT COUNT(*) as c FROM added_customers").fetchone()['c']
    sidebar = build_sidebar('home', session['user'], added_count, p_c, l_c)

    if total == 0:
        body = '<div class="empty-state"><div class="icon">📭</div>该批次暂无重复值记录（此功能仅记录升级后新上传的文件）</div>'
    else:
        t_rows = ""
        for r in rows_db:
            t_rows += f"""<tr>
                <td style="font-family:monospace;font-size:12px;word-break:break-all;max-width:380px;">{e(r['original'])}</td>
                <td style="font-size:11px;color:var(--text-dim);white-space:nowrap;">{e(r['category'])}</td>
                <td style="white-space:nowrap;">{_source_badge(r['source'])}</td>
            </tr>"""
        pages = max(1, -(-total // per))
        pager = ""
        if pages > 1:
            if p > 1:
                pager += f'<a href="/dup_view/{fid}?p={p-1}" class="btn btn-outline">← 上一页</a> '
            pager += f'<span style="font-size:13px;color:var(--text-dim);">第 {p}/{pages} 页</span>'
            if p < pages:
                pager += f' <a href="/dup_view/{fid}?p={p+1}" class="btn btn-outline">下一页 →</a>'
        body = f"""
        <div class="panel">
            <div class="panel-title">🔴 重复值明细
                <span class="sub">· {e(f_info['filename'])} · 共 {total:,} 条重复</span>
                <div style="float:right;display:flex;gap:8px;">
                    <a href="/dup_dl/{fid}/xlsx" class="btn btn-s">下载 XLSX</a>
                    <a href="/dup_dl/{fid}/txt" class="btn btn-purple">下载 TXT</a>
                    <a href="/" class="btn btn-outline">← 返回</a>
                </div>
            </div>
            <table>
                <thead><tr><th>原始数据</th><th>分类</th><th>重复来源库</th></tr></thead>
                <tbody>{t_rows}</tbody>
            </table>
            <div style="margin-top:14px;display:flex;gap:10px;align-items:center;">{pager}</div>
        </div>"""

    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>重复值明细 · {SYSTEM_NAME}</title>{UI_STYLE}</head>
<body>{sidebar}<div class="main">{body}</div></body></html>"""

@app.route('/dup_dl/<int:fid>/<fmt>')
def dup_dl(fid, fmt):
    if 'user' not in session:
        return redirect('/login')
    blocked = require_library_access()
    if blocked:
        return blocked
    db = get_db()
    f_info = db.execute("SELECT filename FROM files WHERE id=?", (fid,)).fetchone()
    base_name = os.path.splitext(f_info['filename'])[0] if f_info else "重复值"
    rows_db = db.execute(
        "SELECT original, category, source FROM file_duplicates WHERE file_id=? ORDER BY id",
        (fid,)
    ).fetchall()
    out = BytesIO()
    if fmt == 'xlsx':
        data = [{'原始数据': r['original'], '分类': r['category'], '重复来源库': r['source']} for r in rows_db]
        df_out = pd.DataFrame(data)
        with pd.ExcelWriter(out, engine='openpyxl') as writer:
            df_out.to_excel(writer, index=False, sheet_name='重复值明细')
        mime = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    else:
        lines = [r['original'] for r in rows_db]
        out.write('\n'.join(lines).encode('utf-8'))
        mime = 'text/plain'
    out.seek(0)
    safe_name = re.sub(r'[\\/:*?"<>|]', '_', base_name)
    return send_file(out, as_attachment=True,
                     download_name=f"重复值_{safe_name}.{fmt}", mimetype=mime)

@app.route('/added-customers/dup_view/<int:fid>')
def added_dup_view(fid):
    if 'user' not in session:
        return redirect('/login')
    blocked = require_library_access()
    if blocked:
        return blocked
    db = get_db()
    f_info = db.execute("SELECT * FROM added_customer_files WHERE id=?", (fid,)).fetchone()
    if not f_info:
        return "批次不存在", 404

    p = request.args.get('p', 1, type=int)
    per = 100
    offset = (p - 1) * per
    total = db.execute("SELECT COUNT(*) as c FROM added_file_duplicates WHERE file_id=?", (fid,)).fetchone()['c']
    rows_db = db.execute(
        "SELECT original, category, source FROM added_file_duplicates WHERE file_id=? ORDER BY id LIMIT ? OFFSET ?",
        (fid, per, offset)
    ).fetchall()

    p_c = db.execute("SELECT COUNT(*) as c FROM master_data WHERE category LIKE '%号码%'").fetchone()['c']
    l_c = db.execute("SELECT COUNT(*) as c FROM master_data WHERE category LIKE '%链接%'").fetchone()['c']
    added_count = db.execute("SELECT COUNT(*) as c FROM added_customers").fetchone()['c']
    sidebar = build_sidebar('added', session['user'], added_count, p_c, l_c)

    if total == 0:
        body = '<div class="empty-state"><div class="icon">📭</div>该批次暂无重复值记录（此功能仅记录升级后新上传的文件）</div>'
    else:
        t_rows = ""
        for r in rows_db:
            t_rows += f"""<tr>
                <td style="font-family:monospace;font-size:12px;word-break:break-all;max-width:380px;">{e(r['original'])}</td>
                <td style="font-size:11px;color:var(--text-dim);white-space:nowrap;">{e(r['category'])}</td>
                <td style="white-space:nowrap;">{_source_badge(r['source'])}</td>
            </tr>"""
        pages = max(1, -(-total // per))
        pager = ""
        if pages > 1:
            if p > 1:
                pager += f'<a href="/added-customers/dup_view/{fid}?p={p-1}" class="btn btn-outline">← 上一页</a> '
            pager += f'<span style="font-size:13px;color:var(--text-dim);">第 {p}/{pages} 页</span>'
            if p < pages:
                pager += f' <a href="/added-customers/dup_view/{fid}?p={p+1}" class="btn btn-outline">下一页 →</a>'
        body = f"""
        <div class="panel">
            <div class="panel-title">🔴 重复值明细
                <span class="sub">· {e(f_info['filename'])} · 共 {total:,} 条重复</span>
                <div style="float:right;display:flex;gap:8px;">
                    <a href="/added-customers/dup_dl/{fid}/xlsx" class="btn btn-s">下载 XLSX</a>
                    <a href="/added-customers/dup_dl/{fid}/txt" class="btn btn-purple">下载 TXT</a>
                    <a href="/added-customers" class="btn btn-outline">← 返回</a>
                </div>
            </div>
            <table>
                <thead><tr><th>原始数据</th><th>分类</th><th>重复来源库</th></tr></thead>
                <tbody>{t_rows}</tbody>
            </table>
            <div style="margin-top:14px;display:flex;gap:10px;align-items:center;">{pager}</div>
        </div>"""

    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>重复值明细 · {SYSTEM_NAME}</title>{UI_STYLE}</head>
<body>{sidebar}<div class="main">{body}</div></body></html>"""

@app.route('/added-customers/dup_dl/<int:fid>/<fmt>')
def added_dup_dl(fid, fmt):
    if 'user' not in session:
        return redirect('/login')
    blocked = require_library_access()
    if blocked:
        return blocked
    db = get_db()
    f_info = db.execute("SELECT filename FROM added_customer_files WHERE id=?", (fid,)).fetchone()
    base_name = os.path.splitext(f_info['filename'])[0] if f_info else "重复值"
    rows_db = db.execute(
        "SELECT original, category, source FROM added_file_duplicates WHERE file_id=? ORDER BY id",
        (fid,)
    ).fetchall()
    out = BytesIO()
    if fmt == 'xlsx':
        data = [{'原始数据': r['original'], '分类': r['category'], '重复来源库': r['source']} for r in rows_db]
        df_out = pd.DataFrame(data)
        with pd.ExcelWriter(out, engine='openpyxl') as writer:
            df_out.to_excel(writer, index=False, sheet_name='重复值明细')
        mime = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    else:
        lines = [r['original'] for r in rows_db]
        out.write('\n'.join(lines).encode('utf-8'))
        mime = 'text/plain'
    out.seek(0)
    safe_name = re.sub(r'[\\/:*?"<>|]', '_', base_name)
    return send_file(out, as_attachment=True,
                     download_name=f"重复值_{safe_name}.{fmt}", mimetype=mime)

# --- 8. 资源库查看 ---
@app.route('/view/<t>')
def view(t):
    if 'user' not in session:
        return redirect('/login')
    blocked = require_library_access()
    if blocked:
        return blocked
    p = request.args.get('p', 1, type=int)
    q = request.args.get('q', '')
    db = get_db()
    cat = "📱 号码" if t == 'phone' else "🔗 链接"
    title = "号码资源库" if t == 'phone' else "链接过滤库"
    icon = "📱" if t == 'phone' else "🔗"
    offset = (p - 1) * 50

    p_c = db.execute("SELECT COUNT(*) as c FROM master_data WHERE category LIKE '%号码%'").fetchone()['c']
    l_c = db.execute("SELECT COUNT(*) as c FROM master_data WHERE category LIKE '%链接%'").fetchone()['c']
    added_count = db.execute("SELECT COUNT(*) as c FROM added_customers").fetchone()['c']

    # 参数化查询，防止SQL注入
    params = [f'%{cat}%']
    where = "WHERE category LIKE ?"
    if q:
        where += " AND (content LIKE ? OR original LIKE ?)"
        params += [f'%{q}%', f'%{q}%']

    data = db.execute(f"SELECT * FROM master_data {where} ORDER BY rowid DESC LIMIT 50 OFFSET ?",
                      params + [offset]).fetchall()
    total = db.execute(f"SELECT COUNT(*) as c FROM master_data {where}", params).fetchone()['c']

    rows = ""
    for d in data:
        orig = e(d['original'] or d['content'])
        rows += f"""
        <tr>
            <td style="font-family:monospace; font-size:12px; color:var(--primary); max-width:500px; word-break:break-all;">{orig}</td>
            <td style="font-size:11px; color:var(--text-dim); white-space:nowrap;">{e(d['category'])}</td>
        </tr>"""

    empty = f'<tr><td colspan="2"><div class="empty-state"><div class="icon">{icon}</div>暂无数据</div></td></tr>' if not data else ''

    prev_url = f"/view/{t}?p={max(1, p-1)}&q={e(q)}"
    next_url = f"/view/{t}?p={p+1}&q={e(q)}"
    total_pages = max(1, (total + 49) // 50)

    sidebar = build_sidebar('phone' if t == 'phone' else 'link', session['user'], added_count, p_c, l_c)

    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>{title} · {SYSTEM_NAME}</title>{UI_STYLE}</head>
<body>
{sidebar}
<div class="main">
    <div class="panel">
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:18px;">
            <div class="panel-title" style="margin-bottom:0;">{icon} {title} <span class="sub">· 共 {total:,} 条</span></div>
        </div>
        <form class="search-bar" method="get">
            <input name="q" placeholder="搜索关键词（支持原始数据）..." value="{e(q)}" style="flex:1;">
            <button class="btn btn-p" type="submit">🔍 查询</button>
            {'<a href="/view/'+t+'" class="btn btn-outline">清除</a>' if q else ''}
        </form>
        <table>
            <thead><tr><th>原始数据（导入原样）</th><th>分类</th></tr></thead>
            <tbody>{rows}{empty}</tbody>
        </table>
        <div class="pagination">
            {'<a href="'+prev_url+'" class="btn btn-outline">← 上页</a>' if p > 1 else '<span class="btn btn-outline" style="opacity:0.4;cursor:default;">← 上页</span>'}
            <span style="color:var(--text-dim); font-size:13px; padding:0 10px;">第 {p} / {total_pages} 页</span>
            {'<a href="'+next_url+'" class="btn btn-outline">下页 →</a>' if p < total_pages else '<span class="btn btn-outline" style="opacity:0.4;cursor:default;">下页 →</span>'}
        </div>
    </div>
</div>
</body></html>"""

# --- 9. 已添加客户库（独立系统）---
@app.route('/added-customers')
def added_customers():
    if 'user' not in session:
        return redirect('/login')
    blocked = require_library_access()
    if blocked:
        return blocked

    db = get_db()
    total = db.execute("SELECT COUNT(*) as c FROM added_customers").fetchone()['c']
    phone_c = db.execute("SELECT COUNT(*) as c FROM added_customers WHERE category LIKE '%号码%'").fetchone()['c']
    link_c = db.execute("SELECT COUNT(*) as c FROM added_customers WHERE category LIKE '%链接%'").fetchone()['c']
    tg_c = db.execute("SELECT COUNT(*) as c FROM added_customers WHERE category LIKE '%Telegram%'").fetchone()['c']
    files = db.execute("SELECT * FROM added_customer_files ORDER BY id DESC LIMIT 30").fetchall()

    p_c = db.execute("SELECT COUNT(*) as c FROM master_data WHERE category LIKE '%号码%'").fetchone()['c']
    l_c = db.execute("SELECT COUNT(*) as c FROM master_data WHERE category LIKE '%链接%'").fetchone()['c']

    msg_html = ""
    msg = session.pop('ac_msg', None)
    if msg:
        color = "var(--success)" if msg.get('ok') else "var(--danger)"
        dup_details_ac = msg.get('dup_details', [])
        dup_count_ac = msg.get('dup_count', 0)
        # 构建重复明细（仅在成功且有重复时显示）
        ac_dup_detail_html = ""
        if msg.get('ok') and dup_details_ac:
            ac_dup_rows = ""
            for d in dup_details_ac:
                ac_dup_rows += f"""
                <tr>
                    <td style="font-family:monospace; font-size:12px; color:var(--text); max-width:400px; word-break:break-all;">{e(d['original'])}</td>
                    <td style="font-size:11px; color:var(--text-dim); white-space:nowrap;">{e(d['category'])}</td>
                    <td style="font-size:11px; white-space:nowrap;"><span style="background:rgba(0,0,0,0.3); border:1px solid {e(d['source_color'])}; color:{e(d['source_color'])}; padding:2px 8px; border-radius:5px; font-size:10px;">{e(d['source'])}</span></td>
                </tr>"""
            ac_truncated = ""
            if dup_count_ac > len(dup_details_ac):
                ac_truncated = f'<div style="font-size:11px; color:var(--text-dim); text-align:center; padding:10px 0;">（仅展示前 {len(dup_details_ac)} 条，共 {dup_count_ac} 条重复）</div>'
            ac_dup_detail_html = f"""
            <div style="margin-top:12px; border:1px solid rgba(239,68,68,0.3); border-radius:12px; overflow:hidden;">
                <div style="background:rgba(239,68,68,0.08); padding:10px 16px; display:flex; justify-content:space-between; align-items:center; cursor:pointer; user-select:none;"
                     onclick="var p=document.getElementById('ac_dup_wrap'); p.style.display=p.style.display==='none'?'block':'none'; this.querySelector('.toggle-icon').textContent=p.style.display==='none'?'▶ 展开':'▼ 收起'">
                    <span style="font-size:13px; font-weight:bold; color:var(--danger);">🔴 重复值明细 — 共 {dup_count_ac} 条</span>
                    <span class="toggle-icon" style="font-size:12px; color:var(--text-dim);">▶ 展开</span>
                </div>
                <div id="ac_dup_wrap" style="display:none; max-height:360px; overflow-y:auto;">
                    <table style="margin:0;">
                        <thead><tr><th>原始数据</th><th>分类</th><th>重复来源库</th></tr></thead>
                        <tbody>{ac_dup_rows}</tbody>
                    </table>
                    {ac_truncated}
                </div>
            </div>"""
        msg_html = f'<div style="background:rgba(0,0,0,0.3); border:1px solid {color}; border-radius:12px; padding:12px 16px; margin-bottom:16px; font-size:13px; color:{color};">{e(msg["text"])}{ac_dup_detail_html}</div>'

    # 清空按钮（无反斜杠，预先生成避免 f-string 语法错误）
    _clear_btn = ('<a href="/added-customers/clear" class="btn btn-d"'
                  ' onclick="return confirm(\'清空所有已添加客户数据？此操作不可撤销！\')">🗑️ 清空全部</a>'
                  if total > 0 and session.get('user') == OWNER_ACCOUNT else '')

    rows = ""
    for f in files:
        rows += f"""
        <tr>
            <td class="time-cell">{e(f['upload_time'])}</td>
            <td class="file-name">{e(f['filename'])}</td>
            <td style="color:var(--text-dim);font-size:12px;">{e(f['operator'])}</td>
            <td class="num-total">{f['original_rows']}</td>
            <td class="num-dup">-{f['duplicate_rows']}</td>
            <td class="num-new">+{f['imported_rows']}</td>
            <td>
                <a href='/added-customers/export/{f['id']}/xlsx' class='btn btn-s'>XLSX</a>
                <a href='/added-customers/export/{f['id']}/txt' class='btn btn-purple'>TXT</a>
                {'<a href="/added-customers/dup_view/' + str(f['id']) + '" class="btn" style="background:rgba(239,68,68,0.15);color:#ef4444;border:1px solid rgba(239,68,68,0.4);">🔴 重复值</a>' if f['duplicate_rows'] > 0 else ''}
                <a href='/added-customers/del/{f['id']}' class='btn btn-d' onclick="return confirm('删除该批次数据？')">×</a>
            </td>
        </tr>"""

    empty_rows = '<tr><td colspan="7"><div class="empty-state"><div class="icon">🗄️</div>暂无已添加客户数据，请上传文件</div></td></tr>' if not files else ''
    sidebar = build_sidebar('added', session['user'], total, p_c, l_c)

    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>已添加客户库 · {SYSTEM_NAME}</title>{UI_STYLE}</head>
<body>
{sidebar}
<div class="main">
    {msg_html}

    <div class="stats-row">
        <div class="stat-card teal">
            <div class="num">{total:,}</div>
            <div class="label">🗄️ 客户库总量</div>
        </div>
        <div class="stat-card">
            <div class="num" style="color:var(--warn)">{phone_c:,}</div>
            <div class="label">📱 号码数量</div>
        </div>
        <div class="stat-card blue">
            <div class="num">{link_c:,}</div>
            <div class="label">🔗 链接数量</div>
        </div>
        <div class="stat-card green">
            <div class="num">{tg_c:,}</div>
            <div class="label">📲 Telegram账号</div>
        </div>
    </div>

    <div class="panel panel-teal">
        <div class="panel-title">🗄️ 上传已添加客户资料 <span class="sub">· 此库为优先比对源，支持识别Telegram账号</span></div>
        <div class="info-banner">
            ⚡ 上传到此库的数据作为<b>优先过滤源</b>，主系统自动排除已添加客户。<br>
            📲 本库额外支持 <b>Telegram账号识别</b>（@用户名 / t.me/链接），主库不含此功能。
        </div>
        <form action="/added-customers/upload" method="post" enctype="multipart/form-data">
            <div class="upload-row">
                <input type="file" name="file" accept=".xlsx,.xls,.csv,.txt" required style="flex:3;">
                <select name="mode" style="flex:1.2;">
                    <option value="auto">🔍 自动识别模式</option>
                    <option value="phone">📱 仅手机号码</option>
                    <option value="link">🔗 仅链接地址</option>
                    <option value="telegram">📲 仅Telegram账号</option>
                </select>
                <button class="btn btn-teal btn-lg" type="submit" style="flex:1.2; justify-content:center;">
                    📥 导入到客户库
                </button>
            </div>
            <div style="margin-top:10px; font-size:12px; color:var(--text-dim);">
                ✅ 支持 .xlsx .xls .csv .txt &nbsp;·&nbsp; 识别范围：美国·加拿大号码 + 链接 + Telegram账号(@xxx / t.me/xxx) &nbsp;·&nbsp; 自动去重
            </div>
        </form>
    </div>

    <div class="panel">
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:16px;">
            <div class="panel-title" style="margin-bottom:0;">📋 已上传批次记录</div>
            {_clear_btn}
        </div>
        <table>
            <thead>
                <tr>
                    <th>时间</th>
                    <th>文件名</th>
                    <th>操作员</th>
                    <th>扫描总数</th>
                    <th>重复跳过</th>
                    <th>实际导入</th>
                    <th>操作</th>
                </tr>
            </thead>
            <tbody>{rows}{empty_rows}</tbody>
        </table>
    </div>

    <div class="panel">
        <div class="panel-title">🔍 数据检索 <span class="sub">· 搜索已添加客户库中的数据</span></div>
        <a href="/added-customers/view" class="btn btn-teal">📋 浏览全部数据</a>
    </div>
</div>
</body></html>"""

@app.route('/added-customers/upload', methods=['POST'])
def added_customers_upload():
    if 'user' not in session:
        return redirect('/login')
    blocked = require_library_access()
    if blocked:
        return blocked
    f = request.files.get('file')
    mode = request.form.get('mode', 'auto')
    if not f or not f.filename:
        return redirect('/added-customers')
    try:
        # 已添加客户库：使用扩展识别引擎（含 Telegram）
        valid = parse_file_to_records(f, mode, smart_detect_added)

        if not valid:
            session['ac_msg'] = {'ok': False, 'text': '未识别到有效内容（号码/链接/Telegram账号），请检查文件内容'}
            return redirect('/added-customers')

        db = get_db()
        tdf = pd.DataFrame(valid)

        # 数据库级去重（分块 IN 查询，无参数上限限制）
        keys = [str(k).strip() for k in tdf['c'].tolist()]
        exist_set = _in_query_chunked(
            db, "SELECT content FROM added_customers WHERE content IN", keys
        )
        is_new_mask = ~tdf['c'].astype(str).str.strip().isin(exist_set)
        new_df = tdf[is_new_mask].reset_index(drop=True)
        dup_df = tdf[~is_new_mask]
        dup_count = len(dup_df)

        # 收集重复详情（session 用，最多 300 条）
        dup_details = get_dup_details_added(dup_df, db, max_items=300)

        db.execute(
            "INSERT INTO added_customer_files (filename, original_rows, imported_rows, duplicate_rows, upload_time, operator) VALUES (?,?,?,?,?,?)",
            (f.filename, len(tdf), len(new_df), dup_count,
             datetime.now().strftime('%m-%d %H:%M'), session['user'])
        )
        last_id = db.execute("SELECT last_insert_rowid()").fetchone()[0]

        records = [(str(row.c).strip(), row.cat, row.o, last_id) for row in new_df.itertuples(index=False)]
        db.executemany("INSERT OR IGNORE INTO added_customers VALUES (?,?,?,?)", records)

        # 保存全量重复值明细到 added_file_duplicates（供历史页查看，无条数上限）
        if len(dup_df) > 0:
            all_dup_details_ac = get_dup_details_added(dup_df, db, max_items=999999)
            dup_recs_ac = [
                (last_id, d['content'], d['category'], d['original'], d['source'])
                for d in all_dup_details_ac
            ]
            db.executemany(
                "INSERT INTO added_file_duplicates (file_id,content,category,original,source) VALUES (?,?,?,?,?)",
                dup_recs_ac
            )

        db.commit()
        log_action(f"导入已添加客户: {f.filename}，导入 {len(new_df)} 条，跳过重复 {dup_count} 条")
        session['ac_msg'] = {
            'ok': True,
            'text': f"✅ 成功导入 {len(new_df):,} 条，跳过重复 {dup_count:,} 条",
            'dup_details': dup_details,
            'dup_count': dup_count
        }
        return redirect('/added-customers')
    except Exception as ex:
        session['ac_msg'] = {'ok': False, 'text': f'处理出错：{ex}'}
        return redirect('/added-customers')

@app.route('/added-customers/del/<int:fid>')
def added_customers_del(fid):
    if 'user' not in session:
        return redirect('/login')
    blocked = require_library_access()
    if blocked:
        return blocked
    db = get_db()
    db.execute("DELETE FROM added_customers WHERE file_id=?", (fid,))
    db.execute("DELETE FROM added_file_duplicates WHERE file_id=?", (fid,))
    db.execute("DELETE FROM added_customer_files WHERE id=?", (fid,))
    db.commit()
    log_action(f"删除已添加客户批次 ID: {fid}")
    session['ac_msg'] = {'ok': True, 'text': '✅ 该批次数据已删除'}
    return redirect('/added-customers')

@app.route('/added-customers/clear')
def added_customers_clear():
    if session.get('user') != OWNER_ACCOUNT:
        return "权限不足", 403
    db = get_db()
    db.execute("DELETE FROM added_customers")
    db.execute("DELETE FROM added_customer_files")
    db.commit()
    log_action("清空全部已添加客户库")
    session['ac_msg'] = {'ok': True, 'text': '✅ 已添加客户库已全部清空'}
    return redirect('/added-customers')

@app.route('/added-customers/export/<int:fid>/<fmt>')
def added_customers_export(fid, fmt):
    if 'user' not in session:
        return redirect('/login')
    blocked = require_library_access()
    if blocked:
        return blocked
    db = get_db()
    f_info = db.execute("SELECT filename FROM added_customer_files WHERE id=?", (fid,)).fetchone()
    base_name = os.path.splitext(f_info['filename'])[0] if f_info else "export"
    rows = db.execute(
        "SELECT original, category FROM added_customers WHERE file_id=? ORDER BY rowid",
        (fid,)
    ).fetchall()
    out = BytesIO()
    if fmt == 'xlsx':
        data = [{'原始数据': r['original'], '分类': r['category']} for r in rows]
        df = pd.DataFrame(data)
        with pd.ExcelWriter(out, engine='openpyxl') as writer:
            df.to_excel(writer, index=False, sheet_name='已添加客户')
        mime = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    else:
        lines = [r['original'] for r in rows]
        out.write('\n'.join(lines).encode('utf-8'))
        mime = 'text/plain'
    out.seek(0)
    safe_name = re.sub(r'[\\/:*?"<>|]', '_', base_name)
    return send_file(out, as_attachment=True,
                     download_name=f"已添加客户_{safe_name}.{fmt}",
                     mimetype=mime)

@app.route('/added-customers/view')
def added_customers_view():
    if 'user' not in session:
        return redirect('/login')
    blocked = require_library_access()
    if blocked:
        return blocked
    p = request.args.get('p', 1, type=int)
    q = request.args.get('q', '')
    db = get_db()
    offset = (p - 1) * 50
    total_all = db.execute("SELECT COUNT(*) as c FROM added_customers").fetchone()['c']

    p_c = db.execute("SELECT COUNT(*) as c FROM master_data WHERE category LIKE '%号码%'").fetchone()['c']
    l_c = db.execute("SELECT COUNT(*) as c FROM master_data WHERE category LIKE '%链接%'").fetchone()['c']

    # 参数化查询，防止 SQL 注入
    where = "WHERE 1=1"
    params = []
    if q:
        where += " AND (content LIKE ? OR original LIKE ?)"
        params += [f'%{q}%', f'%{q}%']

    data = db.execute(
        f"SELECT * FROM added_customers {where} ORDER BY rowid DESC LIMIT 50 OFFSET ?",
        params + [offset]
    ).fetchall()
    total = db.execute(f"SELECT COUNT(*) as c FROM added_customers {where}", params).fetchone()['c']

    rows = ""
    for d in data:
        orig = e(d['original'] or d['content'])
        cat = e(d['category'])
        rows += f"""
        <tr>
            <td style="font-family:monospace; font-size:12px; color:var(--teal); max-width:500px; word-break:break-all;">{orig}</td>
            <td style="font-size:11px; color:var(--text-dim); white-space:nowrap;">{cat}</td>
        </tr>"""

    empty = '<tr><td colspan="2"><div class="empty-state"><div class="icon">🗄️</div>暂无数据</div></td></tr>' if not data else ''
    prev_url = f"/added-customers/view?p={max(1, p-1)}&q={e(q)}"
    next_url = f"/added-customers/view?p={p+1}&q={e(q)}"
    total_pages = max(1, (total + 49) // 50)

    sidebar = build_sidebar('added', session['user'], total_all, p_c, l_c)

    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>已添加客户数据 · {SYSTEM_NAME}</title>{UI_STYLE}</head>
<body>
{sidebar}
<div class="main">
    <div class="panel">
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:18px;">
            <div class="panel-title" style="margin-bottom:0; color:var(--teal);">🗄️ 已添加客户数据 <span class="sub">· 共 {total:,} 条</span></div>
            <a href="/added-customers" class="btn btn-outline">← 返回客户库</a>
        </div>
        <form class="search-bar" method="get">
            <input name="q" placeholder="搜索关键词..." value="{e(q)}" style="flex:1;">
            <button class="btn btn-teal" type="submit">🔍 查询</button>
            {'<a href="/added-customers/view" class="btn btn-outline">清除</a>' if q else ''}
        </form>
        <table>
            <thead><tr><th>原始数据</th><th>分类</th></tr></thead>
            <tbody>{rows}{empty}</tbody>
        </table>
        <div class="pagination">
            {'<a href="'+prev_url+'" class="btn btn-outline">← 上页</a>' if p > 1 else '<span class="btn btn-outline" style="opacity:0.4;cursor:default;">← 上页</span>'}
            <span style="color:var(--text-dim); font-size:13px; padding:0 10px;">第 {p} / {total_pages} 页</span>
            {'<a href="'+next_url+'" class="btn btn-outline">下页 →</a>' if p < total_pages else '<span class="btn btn-outline" style="opacity:0.4;cursor:default;">下页 →</span>'}
        </div>
    </div>
</div>
</body></html>"""

# --- 10. 日志 ---
@app.route('/logs')
def logs_view():
    if 'user' not in session:
        return redirect('/login')
    blocked = require_library_access()
    if blocked:
        return blocked
    db = get_db()
    logs = db.execute("SELECT * FROM logs ORDER BY id DESC LIMIT 100").fetchall()
    p_c = db.execute("SELECT COUNT(*) as c FROM master_data WHERE category LIKE '%号码%'").fetchone()['c']
    l_c = db.execute("SELECT COUNT(*) as c FROM master_data WHERE category LIKE '%链接%'").fetchone()['c']
    added_count = db.execute("SELECT COUNT(*) as c FROM added_customers").fetchone()['c']
    rows = "".join([
        f"<tr><td class='time-cell'>{e(l['log_time'])}</td><td style='color:var(--gold);font-weight:bold;'>{e(l['username'])}</td><td>{e(l['action'])}</td></tr>"
        for l in logs
    ])
    empty = '<tr><td colspan="3"><div class="empty-state"><div class="icon">📜</div>暂无日志记录</div></td></tr>' if not logs else ''
    sidebar = build_sidebar('logs', session['user'], added_count, p_c, l_c)

    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>操作日志 · {SYSTEM_NAME}</title>{UI_STYLE}</head>
<body>
{sidebar}
<div class="main">
    <div class="panel">
        <div class="panel-title">📜 系统操作日志 <span class="sub">· 最近 100 条</span></div>
        <table>
            <thead><tr><th>时间</th><th>操作员</th><th>操作内容</th></tr></thead>
            <tbody>{rows}{empty}</tbody>
        </table>
    </div>
</div>
</body></html>"""

# --- 11. 登录 ---
@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'user' in session:
        return redirect('/')

    csrf = generate_csrf()
    err = ''
    if request.method == 'POST':
        validate_csrf()
        ip = request.remote_addr or '0.0.0.0'
        allowed, wait_sec = _check_rate_limit(ip)
        if not allowed:
            err = f'<div style="color:var(--danger); font-size:13px; margin-bottom:12px;">登录尝试过于频繁，请 {wait_sec} 秒后再试</div>'
        else:
            u = request.form.get('u', '').strip()
            p = request.form.get('p', '')
            user = get_db().execute("SELECT * FROM users WHERE username=? AND password=?", (u, p)).fetchone()
            if user:
                _clear_login_attempts(ip)
                session.permanent = True
                session['user'], session['role'] = user['username'], user['role']
                log_action("登录系统")
                return redirect('/')
            _record_failed_login(ip)
            allowed2, wait2 = _check_rate_limit(ip)
            if not allowed2:
                err = f'<div style="color:var(--danger); font-size:13px; margin-bottom:12px;">多次失败，账号已锁定 {wait2} 秒</div>'
            else:
                err = '<div style="color:var(--danger); font-size:13px; margin-bottom:12px;">账号或密码错误</div>'

    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>系统接入 · {SYSTEM_NAME}</title>{UI_STYLE}</head>
<body class="login-body">
    <form method="post" class="panel" style="width:400px; text-align:center; border-top:3px solid var(--gold); position:relative; z-index:1;">
        <input type="hidden" name="_csrf" value="{csrf}">
        <div style="font-size:11px; color:var(--text-dim); letter-spacing:3px; margin-bottom:8px;">SYSTEM ACCESS</div>
        <h2 style="color:var(--gold); letter-spacing:2px; margin:0 0 4px; font-size:20px;">⛅ {SYSTEM_NAME}</h2>
        <div style="font-size:10px; color:var(--teal); letter-spacing:1px; margin-bottom:24px;">{SYSTEM_VERSION}</div>
        {err}
        <input name="u" placeholder="员工账号" style="width:100%; margin-bottom:12px; display:block;" autocomplete="username">
        <input name="p" type="password" placeholder="登录密码" style="width:100%; margin-bottom:20px; display:block;" autocomplete="current-password">
        <button class="btn btn-p" style="width:100%; justify-content:center; padding:12px; font-size:14px;" type="submit">🔐 启动接入</button>
    </form>
</body></html>"""

# --- 12. 全部文件分页查看 ---
@app.route('/files')
def files_list():
    if 'user' not in session:
        return redirect('/login')
    blocked = require_library_access()
    if blocked:
        return blocked

    db = get_db()
    p = max(1, int(request.args.get('p', 1)))
    per_page = 30
    offset = (p - 1) * per_page

    total_files = db.execute("SELECT COUNT(*) as c FROM files").fetchone()['c']
    files = db.execute("SELECT * FROM files ORDER BY id DESC LIMIT ? OFFSET ?", (per_page, offset)).fetchall()
    total_pages = max(1, (total_files + per_page - 1) // per_page)

    p_c = db.execute("SELECT COUNT(*) as c FROM master_data WHERE category LIKE '%号码%'").fetchone()['c']
    l_c = db.execute("SELECT COUNT(*) as c FROM master_data WHERE category LIKE '%链接%'").fetchone()['c']
    added_count = db.execute("SELECT COUNT(*) as c FROM added_customers").fetchone()['c']

    rows = ""
    for f in files:
        try:
            mode_tag = f['compare_mode'] or 'added_only'
        except Exception:
            mode_tag = 'added_only'
        mode_label = '<span style="color:var(--teal);font-size:11px;">+客户库</span>' if mode_tag == 'added_and_master' else ''
        rows += f"""
        <tr>
            <td class="time-cell">{e(f['upload_time'])}</td>
            <td class="file-name">{e(f['filename'])}</td>
            <td style="color:var(--text-dim);font-size:12px;">{e(f['operator'])}</td>
            <td class="num-total">{f['original_rows']}</td>
            <td class="num-dup">-{f['duplicate_rows']}</td>
            <td class="num-new">+{f['new_rows']} {mode_label}</td>
            <td>
                <div class="export-group">
                    <a href='/out_ext/{f["id"]}/xlsx' class='btn btn-s'>XLSX</a>
                    <a href='/out_ext/{f["id"]}/csv' class='btn btn-p'>CSV</a>
                    <a href='/out_ext/{f["id"]}/txt' class='btn btn-purple'>TXT</a>
                    <a href='/del_f/{f["id"]}' class='btn btn-d' onclick="return confirm('彻底删除该批次？')">×</a>
                </div>
            </td>
        </tr>"""

    empty = '<tr><td colspan="7"><div class="empty-state"><div class="icon">📂</div>暂无处理记录</div></td></tr>' if not files else ''

    prev_url = f"/files?p={max(1, p - 1)}"
    next_url = f"/files?p={p + 1}"
    sidebar = build_sidebar('home', session['user'], added_count, p_c, l_c)

    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>全部批次记录 · {SYSTEM_NAME}</title>{UI_STYLE}</head>
<body>
{sidebar}
<div class="main">
    <div class="panel">
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:18px;">
            <div>
                <div class="panel-title" style="margin-bottom:4px;">📋 全部处理批次记录</div>
                <div style="font-size:12px; color:var(--text-dim);">共 {total_files:,} 条批次记录，每页显示 {per_page} 条</div>
            </div>
            <a href="/" class="btn btn-outline">← 返回主页</a>
        </div>
        <table>
            <thead>
                <tr>
                    <th>时间</th>
                    <th>原始文件名</th>
                    <th>操作员</th>
                    <th>扫描总数</th>
                    <th>重复剔除</th>
                    <th>净入库</th>
                    <th>操作</th>
                </tr>
            </thead>
            <tbody>{rows}{empty}</tbody>
        </table>
        <div class="pagination" style="margin-top:20px; display:flex; align-items:center; gap:10px;">
            {'<a href="'+prev_url+'" class="btn btn-outline">← 上页</a>' if p > 1 else '<span class="btn btn-outline" style="opacity:0.4;cursor:default;">← 上页</span>'}
            <span style="color:var(--text-dim); font-size:13px;">第 {p} / {total_pages} 页</span>
            {'<a href="'+next_url+'" class="btn btn-outline">下页 →</a>' if p < total_pages else '<span class="btn btn-outline" style="opacity:0.4;cursor:default;">下页 →</span>'}
        </div>
    </div>
</div>
</body></html>"""

# --- 其他路由 ---
@app.route('/del_f/<int:fid>')
def del_f(fid):
    if 'user' not in session:
        return redirect('/login')
    blocked = require_library_access()
    if blocked:
        return blocked
    if session.get('user') != OWNER_ACCOUNT:
        return "禁止", 403
    db = get_db()
    db.execute("DELETE FROM master_data WHERE file_id=?", (fid,))
    db.execute("DELETE FROM file_duplicates WHERE file_id=?", (fid,))
    db.execute("DELETE FROM files WHERE id=?", (fid,))
    db.commit()
    log_action(f"删除批次 ID: {fid}")
    return redirect('/')

@app.route('/logout')
def logout():
    log_action("退出系统")
    session.clear()
    return redirect('/login')

@app.route('/cancel')
def cancel():
    m = session.pop('temp_meta', None)
    if m:
        try:
            os.remove(os.path.join(TEMP_FOLDER, f"{m['fid']}_dup.json"))
        except Exception:
            pass
    return redirect('/')

if __name__ == '__main__':
    init_db()
    Timer(1.2, lambda: webbrowser.open("http://127.0.0.1:5000")).start()
    app.run(host='0.0.0.0', port=5000, debug=False)
