import sqlite3, os

DB_PATH = os.path.join(os.path.dirname(__file__), "canteen.db")

def _needs_reset():
    """Return True if the DB is missing critical columns for the multi-canteen schema."""
    if not os.path.exists(DB_PATH):
        return False
    conn = None
    try:
        conn = sqlite3.connect(DB_PATH)
        cur  = conn.cursor()
        cur.execute("PRAGMA table_info(canteens)")
        canteen_cols = {r[1] for r in cur.fetchall()}
        cur.execute("PRAGMA table_info(menu_items)")
        menu_cols    = {r[1] for r in cur.fetchall()}
        cur.execute("PRAGMA table_info(orders)")
        order_cols   = {r[1] for r in cur.fetchall()}
        cur.execute("PRAGMA table_info(canteen_staff)")
        staff_cols   = {r[1] for r in cur.fetchall()}
        cur.execute("PRAGMA table_info(vendor_requests)")
        vr_cols = {r[1] for r in cur.fetchall()}
        cur.execute("PRAGMA table_info(worker_alerts)")
        worker_alert_cols = {r[1] for r in cur.fetchall()}
        # check number of canteens
        cur.execute("SELECT COUNT(*) FROM canteens")
        canteen_count = cur.fetchone()[0]
        missing = (
            "manager_user_id" not in canteen_cols or
            "user_id"         not in staff_cols   or
            "canteen_id"      not in menu_cols     or
            "canteen_id"      not in order_cols    or
            "admin_approved"  not in vr_cols       or
            len(worker_alert_cols) == 0            or
            canteen_count < 3
        )
        return missing
    except Exception:
        return True
    finally:
        if conn:
            conn.close()

if _needs_reset():
    import time as _time
    for _attempt in range(5):
        try:
            os.remove(DB_PATH)
            break
        except PermissionError:
            _time.sleep(0.5)
    else:
        raise RuntimeError(
            "Cannot delete stale database:\n  {}\n\n"
            "Another process is holding it open.\n"
            "Fix: Open Task Manager -> find python.exe -> End Task, then run again.".format(DB_PATH)
        )

def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    conn = get_connection(); cur = conn.cursor()
    cur.executescript("""
        CREATE TABLE IF NOT EXISTS roles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            role_name TEXT UNIQUE NOT NULL
        );
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role_id INTEGER REFERENCES roles(id),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS canteens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            location TEXT,
            manager_user_id INTEGER REFERENCES users(id),
            contact TEXT,
            status TEXT DEFAULT 'active',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS menu_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            canteen_id INTEGER REFERENCES canteens(id),
            item_name TEXT NOT NULL,
            price REAL NOT NULL,
            description TEXT,
            available INTEGER DEFAULT 1,
            quantity INTEGER DEFAULT 0,
            category TEXT DEFAULT 'General',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS inventory (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            canteen_id INTEGER REFERENCES canteens(id),
            item_name TEXT NOT NULL,
            quantity INTEGER DEFAULT 0,
            unit TEXT DEFAULT 'pcs',
            low_stock_threshold INTEGER DEFAULT 10,
            last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(canteen_id, item_name)
        );
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            canteen_id INTEGER REFERENCES canteens(id),
            user_id INTEGER REFERENCES users(id),
            token_number INTEGER NOT NULL,
            order_time TIMESTAMP NOT NULL,
            total_amount REAL NOT NULL,
            status TEXT DEFAULT 'pending',
            payment_status TEXT DEFAULT 'unpaid',
            payment_method TEXT,
            payment_time TIMESTAMP,
            paid_by_cashier TEXT,
            cancel_reason TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER REFERENCES orders(id),
            menu_item_id INTEGER REFERENCES menu_items(id),
            quantity INTEGER NOT NULL,
            price REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            canteen_id INTEGER REFERENCES canteens(id),
            user_id INTEGER REFERENCES users(id),
            rating INTEGER,
            comments TEXT,
            feedback_time TIMESTAMP NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS vendor_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            canteen_id INTEGER REFERENCES canteens(id),
            item_name TEXT NOT NULL,
            quantity_requested INTEGER NOT NULL,
            unit TEXT DEFAULT 'pcs',
            estimated_cost REAL DEFAULT 0,
            vendor_name TEXT,
            notes TEXT,
            status TEXT DEFAULT 'pending_admin',
            manager_action TEXT,
            manager_note TEXT,
            action_at TIMESTAMP,
            admin_approved INTEGER DEFAULT 0,
            admin_note TEXT,
            admin_action_at TIMESTAMP,
            payment_status TEXT DEFAULT 'unpaid',
            payment_amount REAL DEFAULT 0,
            payment_method TEXT,
            payment_at TIMESTAMP,
            payment_by TEXT,
            requested_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            fulfilled_at TIMESTAMP,
            requested_by TEXT DEFAULT 'manager'
        );
        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER REFERENCES users(id),
            role TEXT,
            message TEXT NOT NULL,
            type TEXT DEFAULT 'info',
            is_read INTEGER DEFAULT 0,
            order_id INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS policies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT,
            policy_type TEXT DEFAULT 'general',
            status TEXT DEFAULT 'active',
            effective_date TEXT,
            created_by TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS vendor_contracts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER REFERENCES users(id),
            contract_type TEXT DEFAULT 'supply',
            items_supplied TEXT,
            start_date TEXT,
            end_date TEXT,
            status TEXT DEFAULT 'pending',
            notes TEXT,
            approved_by TEXT,
            approval_date TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS canteen_staff (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER REFERENCES users(id) UNIQUE,
            canteen_id INTEGER REFERENCES canteens(id),
            salary REAL DEFAULT 0,
            days_present INTEGER DEFAULT 0,
            total_working_days INTEGER DEFAULT 0,
            status TEXT DEFAULT 'active',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS attendance_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER REFERENCES users(id),
            work_date TEXT NOT NULL,
            present INTEGER DEFAULT 1,
            marked_by TEXT,
            marked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, work_date)
        );
        CREATE TABLE IF NOT EXISTS attendance_settings (
            id INTEGER PRIMARY KEY DEFAULT 1,
            total_working_days INTEGER DEFAULT 0,
            updated_by TEXT,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS announcements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            canteen_id INTEGER REFERENCES canteens(id),
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            target_type TEXT DEFAULT 'role',
            target_role TEXT DEFAULT 'all',
            target_user_id INTEGER REFERENCES users(id),
            created_by TEXT,
            status TEXT DEFAULT 'active',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS registration_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL,
            canteen_id INTEGER REFERENCES canteens(id),
            extra_info TEXT,
            status TEXT DEFAULT 'pending',
            reviewed_by TEXT,
            reviewed_at TIMESTAMP,
            rejection_reason TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS admin_audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            action TEXT NOT NULL,
            entity TEXT,
            entity_id INTEGER,
            performed_by TEXT,
            details TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS stock_reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            canteen_id INTEGER REFERENCES canteens(id),
            worker_user_id INTEGER REFERENCES users(id),
            report_date TEXT NOT NULL,
            items_unavailable TEXT,
            items_excess TEXT,
            notes TEXT,
            status TEXT DEFAULT 'submitted',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS worker_alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            canteen_id INTEGER REFERENCES canteens(id),
            worker_user_id INTEGER REFERENCES users(id),
            alert_type TEXT NOT NULL,
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            severity TEXT DEFAULT 'normal',
            status TEXT DEFAULT 'open',
            resolved_by TEXT,
            resolved_at TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS canteen_reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            canteen_id INTEGER REFERENCES canteens(id),
            report_date TEXT,
            total_orders INTEGER DEFAULT 0,
            total_revenue REAL DEFAULT 0,
            avg_order_value REAL DEFAULT 0,
            cancellation_rate REAL DEFAULT 0,
            feedback_avg REAL DEFAULT 0,
            generated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)

    # ── Schema migrations for existing databases ──────────────────────────────
    migrations = [
        ("canteens",         "manager_user_id",   "INTEGER REFERENCES users(id)"),
        ("canteens",         "status",             "TEXT DEFAULT 'active'"),
        ("canteens",         "created_at",         "TIMESTAMP DEFAULT CURRENT_TIMESTAMP"),
        ("menu_items",       "canteen_id",         "INTEGER REFERENCES canteens(id)"),
        ("inventory",        "canteen_id",         "INTEGER REFERENCES canteens(id)"),
        ("orders",           "canteen_id",         "INTEGER REFERENCES canteens(id)"),
        ("feedback",         "canteen_id",         "INTEGER REFERENCES canteens(id)"),
        ("vendor_requests",  "canteen_id",         "INTEGER REFERENCES canteens(id)"),
        ("canteen_staff",    "canteen_id",         "INTEGER REFERENCES canteens(id)"),
        ("canteen_staff",    "days_present",       "INTEGER DEFAULT 0"),
        ("canteen_staff",    "total_working_days", "INTEGER DEFAULT 0"),
        ("vendor_contracts", "user_id",            "INTEGER REFERENCES users(id)"),
        ("announcements",    "canteen_id",         "INTEGER REFERENCES canteens(id)"),
        ("announcements",    "target_type",        "TEXT DEFAULT 'role'"),
        ("announcements",    "target_role",        "TEXT DEFAULT 'all'"),
        ("announcements",    "target_user_id",     "INTEGER REFERENCES users(id)"),
        ("orders",           "is_offline",          "INTEGER DEFAULT 0"),
        ("orders",           "customer_name",       "TEXT"),
        ("canteen_staff",    "canteen_id",          "INTEGER REFERENCES canteens(id)"),
    ]
    for table, column, col_def in migrations:
        try:
            cur.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_def}")
        except sqlite3.OperationalError:
            pass  # Column already exists

    # ── Roles ─────────────────────────────────────────────────────────────────
    roles = ['user','student','staff','admin','cashier','canteen_manager','college_admin','vendor','canteen_worker']
    for r in roles:
        cur.execute("INSERT OR IGNORE INTO roles (role_name) VALUES (?)", (r,))

    def get_role_id(rn):
        cur.execute("SELECT id FROM roles WHERE role_name=?", (rn,))
        row = cur.fetchone(); return row[0] if row else None

    def get_uid(uname):
        cur.execute("SELECT id FROM users WHERE username=?", (uname,))
        row = cur.fetchone(); return row[0] if row else None

    def get_canteen_id(cname):
        cur.execute("SELECT id FROM canteens WHERE name=?", (cname,))
        row = cur.fetchone(); return row[0] if row else None

    # ── Seed users ─────────────────────────────────────────────────────────────
    # Format: (username, password, role)
    users_to_seed = [
        # System accounts
        ('college_admin',    'college123',   'college_admin'),
        ('admin',            'admin123',     'admin'),
        ('CB.PS.I5DAS22136', 'Pass2024',     'student'),
        ('Priya Sharma',     'Staff2024',    'staff'),

        # ── Canteen 1 – Main Block ──────────────────────────────────────────
        # Manager (1)
        ('Arjun Mehta',      'arjun123',     'canteen_manager'),
        # Cashiers (3)
        ('cashier_m1',       'cashm1@123',   'cashier'),
        ('cashier_m2',       'cashm2@123',   'cashier'),
        ('cashier_m3',       'cashm3@123',   'cashier'),
        # Vendors (3)
        ('vendor_m1',        'vendm1@123',   'vendor'),
        ('vendor_m2',        'vendm2@123',   'vendor'),
        ('vendor_m3',        'vendm3@123',   'vendor'),
        # Workers (5)
        ('worker_m1',        'wrkm1@123',    'canteen_worker'),
        ('worker_m2',        'wrkm2@123',    'canteen_worker'),
        ('worker_m3',        'wrkm3@123',    'canteen_worker'),
        ('worker_m4',        'wrkm4@123',    'canteen_worker'),
        ('worker_m5',        'wrkm5@123',    'canteen_worker'),

        # ── Canteen 2 – Science Block ───────────────────────────────────────
        # Manager (1)
        ('Priya Nair',       'priya123',     'canteen_manager'),
        # Cashiers (3)
        ('cashier_s1',       'cashs1@123',   'cashier'),
        ('cashier_s2',       'cashs2@123',   'cashier'),
        ('cashier_s3',       'cashs3@123',   'cashier'),
        # Vendors (3)
        ('vendor_s1',        'vends1@123',   'vendor'),
        ('vendor_s2',        'vends2@123',   'vendor'),
        ('vendor_s3',        'vends3@123',   'vendor'),
        # Workers (5)
        ('worker_s1',        'wrks1@123',    'canteen_worker'),
        ('worker_s2',        'wrks2@123',    'canteen_worker'),
        ('worker_s3',        'wrks3@123',    'canteen_worker'),
        ('worker_s4',        'wrks4@123',    'canteen_worker'),
        ('worker_s5',        'wrks5@123',    'canteen_worker'),

        # ── Canteen 3 – Sports Block ────────────────────────────────────────
        # Manager (1)
        ('Ravi Kumar',       'ravi123',      'canteen_manager'),
        # Cashiers (3)
        ('cashier_sp1',      'cashsp1@123',  'cashier'),
        ('cashier_sp2',      'cashsp2@123',  'cashier'),
        ('cashier_sp3',      'cashsp3@123',  'cashier'),
        # Vendors (3)
        ('vendor_sp1',       'vendsp1@123',  'vendor'),
        ('vendor_sp2',       'vendsp2@123',  'vendor'),
        ('vendor_sp3',       'vendsp3@123',  'vendor'),
        # Workers (5)
        ('worker_sp1',       'wrksp1@123',   'canteen_worker'),
        ('worker_sp2',       'wrksp2@123',   'canteen_worker'),
        ('worker_sp3',       'wrksp3@123',   'canteen_worker'),
        ('worker_sp4',       'wrksp4@123',   'canteen_worker'),
        ('worker_sp5',       'wrksp5@123',   'canteen_worker'),
    ]

    for uname, pwd, role in users_to_seed:
        cur.execute("INSERT OR IGNORE INTO users (username,password,role_id) VALUES (?,?,?)",
                    (uname, pwd, get_role_id(role)))

    conn.commit()

    # ── Seed 3 canteens ────────────────────────────────────────────────────────
    canteen_defs = [
        (1, 'Main Block Canteen',    'Block A, Ground Floor',  'Arjun Mehta',  '9876543210'),
        (2, 'Science Block Canteen', 'Block C, First Floor',   'Priya Nair',   '9876543211'),
        (3, 'Sports Block Canteen',  'Sports Complex, GF',     'Ravi Kumar',   '9876543212'),
    ]
    for cid, cname, cloc, mgr_uname, ccontact in canteen_defs:
        mgr_uid = get_uid(mgr_uname)
        cur.execute("""INSERT OR IGNORE INTO canteens (id,name,location,manager_user_id,contact,status)
            VALUES (?,?,?,?,?,'active')""", (cid, cname, cloc, mgr_uid, ccontact))
        cur.execute("UPDATE canteens SET location=?,manager_user_id=?,contact=? WHERE id=?",
                    (cloc, mgr_uid, ccontact, cid))

    conn.commit()

    # ── Seed policies ──────────────────────────────────────────────────────────
    for title, desc, ptype in [
        ('Hygiene Standard Policy', 'All operations must follow ISO food safety standards.', 'hygiene'),
        ('No Plastic Policy', 'Single-use plastics are banned in all canteen operations.', 'environment'),
        ('Student Discount Policy', 'Students eligible for 10% discount on meals above Rs.100.', 'pricing'),
    ]:
        cur.execute("INSERT OR IGNORE INTO policies (title,description,policy_type,created_by) VALUES (?,?,?,'college_admin')",
                    (title, desc, ptype))

    # ── Seed canteen_staff ─────────────────────────────────────────────────────
    staff_assignments = [
        # Managers
        ('Arjun Mehta',   25000, 'Main Block Canteen'),
        ('Priya Nair',    25000, 'Science Block Canteen'),
        ('Ravi Kumar',    25000, 'Sports Block Canteen'),
        # Canteen 1 Cashiers
        ('cashier_m1',    18000, 'Main Block Canteen'),
        ('cashier_m2',    18000, 'Main Block Canteen'),
        ('cashier_m3',    18000, 'Main Block Canteen'),
        # Canteen 2 Cashiers
        ('cashier_s1',    18000, 'Science Block Canteen'),
        ('cashier_s2',    18000, 'Science Block Canteen'),
        ('cashier_s3',    18000, 'Science Block Canteen'),
        # Canteen 3 Cashiers
        ('cashier_sp1',   18000, 'Sports Block Canteen'),
        ('cashier_sp2',   18000, 'Sports Block Canteen'),
        ('cashier_sp3',   18000, 'Sports Block Canteen'),
        # Canteen 1 Workers
        ('worker_m1',     10000, 'Main Block Canteen'),
        ('worker_m2',     10000, 'Main Block Canteen'),
        ('worker_m3',     10000, 'Main Block Canteen'),
        ('worker_m4',     10000, 'Main Block Canteen'),
        ('worker_m5',     10000, 'Main Block Canteen'),
        # Canteen 2 Workers
        ('worker_s1',     10000, 'Science Block Canteen'),
        ('worker_s2',     10000, 'Science Block Canteen'),
        ('worker_s3',     10000, 'Science Block Canteen'),
        ('worker_s4',     10000, 'Science Block Canteen'),
        ('worker_s5',     10000, 'Science Block Canteen'),
        # Canteen 3 Workers
        ('worker_sp1',    10000, 'Sports Block Canteen'),
        ('worker_sp2',    10000, 'Sports Block Canteen'),
        ('worker_sp3',    10000, 'Sports Block Canteen'),
        ('worker_sp4',    10000, 'Sports Block Canteen'),
        ('worker_sp5',    10000, 'Sports Block Canteen'),
        # Vendors (no canteen binding)
        ('vendor_m1',     15000, None),
        ('vendor_m2',     15000, None),
        ('vendor_m3',     15000, None),
        ('vendor_s1',     15000, None),
        ('vendor_s2',     15000, None),
        ('vendor_s3',     15000, None),
        ('vendor_sp1',    15000, None),
        ('vendor_sp2',    15000, None),
        ('vendor_sp3',    15000, None),
        # Staff
        ('Priya Sharma',  12000, None),
    ]

    for uname, salary, cname in staff_assignments:
        uid  = get_uid(uname)
        cid  = get_canteen_id(cname) if cname else None
        if uid:
            cur.execute("INSERT OR IGNORE INTO canteen_staff (user_id,canteen_id,salary) VALUES (?,?,?)", (uid, cid, salary))
            cur.execute("UPDATE canteen_staff SET canteen_id=? WHERE user_id=?", (cid, uid))

    # ── Vendor contracts ───────────────────────────────────────────────────────
    vendor_contract_items = [
        ('vendor_m1',  'Rice, Vegetables, Dairy Products'),
        ('vendor_m2',  'Chicken, Mutton, Eggs'),
        ('vendor_m3',  'Masala Dosa Mix, Idli Batter, Sambar'),
        ('vendor_s1',  'Noodles, Pasta, Bread'),
        ('vendor_s2',  'Cold Drinks, Juices, Packaged Foods'),
        ('vendor_s3',  'Eggs, Flour, Oil'),
        ('vendor_sp1', 'Protein Powder, Energy Drinks, Granola'),
        ('vendor_sp2', 'Fresh Fruits, Vegetables, Sprouts'),
        ('vendor_sp3', 'Whole Grains, Oats, Nuts, Seeds'),
    ]
    for uname, items_str in vendor_contract_items:
        uid = get_uid(uname)
        if uid:
            cur.execute("""INSERT OR IGNORE INTO vendor_contracts
                (user_id,contract_type,items_supplied,start_date,end_date,status,approved_by)
                VALUES (?,?,?,?,?,?,?)""",
                (uid, 'supply', items_str, '2025-01-01', '2025-12-31', 'approved', 'college_admin'))

    # ── Deduplicate announcements (migration for existing DBs) ────────────────
    cur.execute("""
        DELETE FROM announcements WHERE id NOT IN (
            SELECT MIN(id) FROM announcements
            GROUP BY title, target_type,
                     COALESCE(target_role,''),
                     COALESCE(CAST(target_user_id AS TEXT),''),
                     COALESCE(CAST(canteen_id AS TEXT),'')
        )
    """)

    # ── Attendance settings ────────────────────────────────────────────────────
    cur.execute("INSERT OR IGNORE INTO attendance_settings (id,total_working_days,updated_by) VALUES (1,0,'system')")

    # ── Seed announcements (role-specific, no duplicates) ─────────────────────
    # Delete exact duplicates first (same title+target), keeping the lowest id
    cur.execute("""
        DELETE FROM announcements WHERE id NOT IN (
            SELECT MIN(id) FROM announcements
            GROUP BY title, target_type, COALESCE(target_role,''), COALESCE(target_user_id,-1), COALESCE(canteen_id,-1)
        )
    """)
    seed_announcements = [
        ('Welcome to New Semester',  'All canteens operate 7AM-8PM. Special meals available this week.', 'role', 'student'),
        ('Welcome to New Semester',  'All canteens operate 7AM-8PM. Special meals available this week.', 'role', 'staff'),
        ('Staff Meeting Notice',     'All canteen staff meeting Friday 4PM in the main hall.',            'role', 'canteen_manager'),
        ('Cashier Briefing',         'Please report to counter 15 mins before shift. Carry your ID.',    'role', 'cashier'),
        ('Vendor Update',            'New delivery slots available. Check your request dashboard.',       'role', 'vendor'),
    ]
    for title, msg, ttype, trole in seed_announcements:
        cur.execute("""INSERT OR IGNORE INTO announcements
            (canteen_id,title,message,target_type,target_role,created_by)
            SELECT NULL,?,?,?,?,'college_admin'
            WHERE NOT EXISTS (
                SELECT 1 FROM announcements
                WHERE title=? AND target_type=? AND target_role=? AND status='active'
            )""",
            (title, msg, ttype, trole, title, ttype, trole))

    # ══════════════════════════════════════════════════════════════════════════
    # ── MENU ITEMS: 30 per category per canteen (5 categories = 150/canteen) ──
    # Categories: Beverages, Main Course, Breakfast, Snacks, Healthy
    # Some items are shared across all 3 canteens (marked with *)
    # ══════════════════════════════════════════════════════════════════════════

    # Add UNIQUE index to prevent duplicate items per canteen
    try:
        cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_canteen_item ON menu_items(canteen_id, item_name)")
    except Exception:
        pass

    # Add UNIQUE index on announcements to prevent duplicates
    try:
        cur.execute("""CREATE UNIQUE INDEX IF NOT EXISTS uq_announcement
            ON announcements(title, target_type, COALESCE(target_role,''), COALESCE(target_user_id,-1), COALESCE(canteen_id,-1))""")
    except Exception:
        pass

    # ─────────────────────────────────────────────────────────────────────────
    # CANTEEN 1 – Main Block Canteen
    # ─────────────────────────────────────────────────────────────────────────
    canteen1_items = [
        # ── Beverages (30) ───────────────────────────────────────────────────
        ('Filter Coffee',            20.0, 'Hot South Indian filter coffee',                    1, 100, 'Beverages'),
        ('Masala Tea',               15.0, 'Refreshing masala chai with ginger',                1, 100, 'Beverages'),
        ('Lassi',                    40.0, 'Chilled sweet or salted yoghurt drink',             1,  50, 'Beverages'),
        ('Badam Milk',               45.0, 'Warm almond-infused sweetened milk',               1,  40, 'Beverages'),
        ('Mango Juice',              35.0, 'Fresh mango pulp juice',                            1,  60, 'Beverages'),
        ('Water Bottle (500ml)',     10.0, 'Packaged drinking water 500ml',                     1, 200, 'Beverages'),
        ('Mineral Water (1L)',       15.0, 'Packaged mineral water 1L',                         1, 100, 'Beverages'),
        ('Sugarcane Juice',          25.0, 'Fresh-pressed sugarcane juice with lemon',          1,  50, 'Beverages'),
        ('Rose Milk',                30.0, 'Chilled milk with rose syrup',                      1,  40, 'Beverages'),
        ('Iced Tea',                 30.0, 'Chilled lemon iced tea',                            1,  50, 'Beverages'),
        ('Black Coffee',             20.0, 'Strong black coffee',                               1,  60, 'Beverages'),
        ('Hot Chocolate',            40.0, 'Rich warm chocolate drink with milk',               1,  30, 'Beverages'),
        ('Jaljeera',                 20.0, 'Spiced cumin drink with mint and lemon',            1,  50, 'Beverages'),
        ('Nimbu Pani',               20.0, 'Fresh lemonade with salt or sugar',                 1,  60, 'Beverages'),
        ('Kokum Sharbat',            25.0, 'Tangy kokum cooler with cumin',                     1,  40, 'Beverages'),
        ('Tamarind Water',           20.0, 'Tangy tamarind cooler with spices',                 1,  45, 'Beverages'),
        ('Aam Panna',                25.0, 'Raw mango cooler with mint',                        1,  40, 'Beverages'),
        ('Chaas',                    15.0, 'Thin spiced buttermilk',                            1,  70, 'Beverages'),
        ('Ginger Ale',               25.0, 'Fresh ginger cooler with lemon soda',               1,  40, 'Beverages'),
        ('Pineapple Juice',          35.0, 'Fresh pineapple juice',                             1,  40, 'Beverages'),
        ('Watermelon Juice',         30.0, 'Fresh watermelon juice with mint',                  1,  50, 'Beverages'),
        ('Guava Juice',              30.0, 'Fresh guava juice with chili salt',                 1,  40, 'Beverages'),
        ('Pomegranate Juice',        40.0, 'Fresh pomegranate juice',                           1,  30, 'Beverages'),
        ('Orange Juice',             35.0, 'Freshly squeezed orange juice',                     1,  50, 'Beverages'),
        ('Papaya Shake',             40.0, 'Thick papaya milkshake',                            1,  30, 'Beverages'),
        ('Sapota Shake',             40.0, 'Sweet chikoo (sapodilla) milkshake',                1,  25, 'Beverages'),
        ('Lichi Drink',              30.0, 'Sweet lychee flavoured cooler',                     1,  35, 'Beverages'),
        ('Beet Carrot Juice',        35.0, 'Healthy beetroot and carrot blend',                 1,  30, 'Beverages'),
        ('Wheatgrass Shot',          20.0, 'Fresh wheatgrass juice shot',                       1,  30, 'Beverages'),
        ('Tender Coconut Shake',     45.0, 'Blend of tender coconut water and flesh',           1,  25, 'Beverages'),

        # ── Main Course (30) ─────────────────────────────────────────────────
        ('Chicken Biryani',         120.0, 'Aromatic basmati rice with tender chicken',         1,  50, 'Main Course'),
        ('Paneer Butter Masala',    140.0, 'Rich and creamy paneer in tomato gravy',            1,  20, 'Main Course'),
        ('Mutton Curry',            180.0, 'Slow-cooked mutton in spicy gravy',                 1,  15, 'Main Course'),
        ('Dal Makhani',              80.0, 'Creamy black lentils with butter',                  1,  30, 'Main Course'),
        ('Jeera Rice',               50.0, 'Fragrant cumin-seasoned basmati rice',              1,  40, 'Main Course'),
        ('Rajma Chawal',             90.0, 'Red kidney beans curry with steamed rice',          1,  25, 'Main Course'),
        ('Chicken Curry',           130.0, 'Spicy home-style chicken curry',                    1,  20, 'Main Course'),
        ('Mix Veg Curry',            70.0, 'Seasonal vegetables in spiced gravy',               1,  35, 'Main Course'),
        ('Plain Rice',               40.0, 'Steamed plain basmati rice',                        1,  60, 'Main Course'),
        ('Dal Tadka',                45.0, 'Tempered yellow lentils with ghee',                 1,  50, 'Main Course'),
        ('Butter Naan',              30.0, 'Fluffy butter-brushed naan bread',                  1,  40, 'Main Course'),
        ('Garlic Roti',              25.0, 'Whole-wheat garlic roti',                           1,  50, 'Main Course'),
        ('Veg Biryani',              90.0, 'Fragrant rice with mixed vegetables',               1,  30, 'Main Course'),
        ('Fish Curry',              160.0, 'Coastal style fish curry in coconut gravy',         1,  15, 'Main Course'),
        ('Egg Masala',               80.0, 'Hard-boiled eggs in spiced onion gravy',            1,  25, 'Main Course'),
        ('Chana Masala',             70.0, 'Spiced chickpea curry',                             1,  30, 'Main Course'),
        ('Aloo Gobi',                65.0, 'Potato and cauliflower dry sabzi',                  1,  30, 'Main Course'),
        ('Palak Paneer',            120.0, 'Cottage cheese in spiced spinach gravy',            1,  20, 'Main Course'),
        ('Chole Bhature',           100.0, 'Spicy chickpeas with puffed fried bread',           1,  20, 'Main Course'),
        ('Kadai Chicken',           150.0, 'Stir-fried chicken with capsicum and spices',       1,  15, 'Main Course'),
        ('Mutton Biryani',          180.0, 'Dum-cooked mutton biryani with raita',              1,  10, 'Main Course'),
        ('Paneer Tikka Masala',     150.0, 'Grilled paneer cubes in rich masala gravy',         1,  15, 'Main Course'),
        ('Sambar Rice',              60.0, 'Steamed rice mixed with lentil sambar',             1,  35, 'Main Course'),
        ('Rasam Rice',               50.0, 'Peppery rasam mixed with rice',                     1,  30, 'Main Course'),
        ('Dahi Rice',                45.0, 'Cooling curd rice with tempered mustard',           1,  40, 'Main Course'),
        ('Lemon Rice',               50.0, 'Tangy lemon-flavoured rice with peanuts',          1,  35, 'Main Course'),
        ('Tamarind Rice',            50.0, 'Tangy tamarind rice with peanuts',                  1,  30, 'Main Course'),
        ('Kootu',                    55.0, 'Mixed vegetables cooked with lentils and coconut',  1,  25, 'Main Course'),
        ('Aviyal',                   60.0, 'Kerala mixed vegetable curry in coconut',           1,  20, 'Main Course'),
        ('Meen Pollichathu',        170.0, 'Kerala-style fish wrapped in banana leaf',          1,  10, 'Main Course'),

        # ── Breakfast (30) ───────────────────────────────────────────────────
        ('Masala Dosa',              60.0, 'Crispy dosa with spicy potato filling',             1,  30, 'Breakfast'),
        ('Idli (3 pcs)',             40.0, 'Soft steamed rice cakes with sambar',               1,  40, 'Breakfast'),
        ('Medu Vada (2 pcs)',        35.0, 'Crispy lentil fritters with coconut chutney',       1,  30, 'Breakfast'),
        ('Upma',                     30.0, 'Semolina porridge with vegetables',                 1,  45, 'Breakfast'),
        ('Pongal',                   40.0, 'Rice and lentil porridge with ghee',                1,  30, 'Breakfast'),
        ('Rava Dosa',                55.0, 'Crispy semolina crepe with chutney',                1,  25, 'Breakfast'),
        ('Uttapam',                  50.0, 'Thick rice pancake with onion and tomato',          1,  20, 'Breakfast'),
        ('Chapati (2 pcs)',          45.0, 'Soft wheat rotis with dal',                         1,  50, 'Breakfast'),
        ('Parotta',                  40.0, 'Flaky layered flatbread',                           1,  35, 'Breakfast'),
        ('Set Dosa (3 pcs)',         50.0, 'Soft thick dosa set with chutney and sambar',       1,  25, 'Breakfast'),
        ('Appam',                    45.0, 'Lacy rice flour crepe with coconut milk',           1,  20, 'Breakfast'),
        ('Puttu with Kadala',        55.0, 'Steamed rice cake with black chickpea curry',       1,  20, 'Breakfast'),
        ('Kichdi',                   40.0, 'Soft rice and lentil comfort porridge',             1,  30, 'Breakfast'),
        ('Poori (2 pcs)',            45.0, 'Puffed fried bread with potato masala',             1,  25, 'Breakfast'),
        ('Akki Roti',                40.0, 'Rice flour flatbread with onion and herbs',         1,  20, 'Breakfast'),
        ('Thayir Vadai',             40.0, 'Vada soaked in seasoned curd',                      1,  20, 'Breakfast'),
        ('Rava Idli',                40.0, 'Soft semolina idli with sambar and chutney',        1,  30, 'Breakfast'),
        ('Pesarattu',                45.0, 'Green moong dal dosa with upma filling',            1,  20, 'Breakfast'),
        ('Onion Dosa',               55.0, 'Crispy dosa topped with sautéed onions',            1,  20, 'Breakfast'),
        ('Egg Dosa',                 65.0, 'Dosa with egg spread on top',                       1,  20, 'Breakfast'),
        ('Kanda Poha',               30.0, 'Flattened rice with onion and coriander',           1,  40, 'Breakfast'),
        ('Sooji Halwa',              35.0, 'Semolina pudding with ghee and dry fruits',         1,  25, 'Breakfast'),
        ('Sheera',                   35.0, 'Sweet semolina halwa with saffron',                 1,  20, 'Breakfast'),
        ('Vermicelli Upma',          30.0, 'Sevai upma with vegetables',                        1,  30, 'Breakfast'),
        ('Bread Omelette',           45.0, 'Egg omelette with toasted bread slices',            1,  35, 'Breakfast'),
        ('Egg Bhurji',               55.0, 'Scrambled spiced eggs with onion and tomato',       1,  25, 'Breakfast'),
        ('Omelette',                 45.0, 'Two-egg masala omelette',                           1,  35, 'Breakfast'),
        ('Idiyappam',                45.0, 'Steamed rice noodles with coconut milk',            1,  20, 'Breakfast'),
        ('Kuzhi Paniyaram',          35.0, 'Crispy and soft rice-lentil balls',                 1,  25, 'Breakfast'),
        ('Wheat Dosa',               40.0, 'Thin wheat flour dosa with chutney',                1,  25, 'Breakfast'),

        # ── Snacks (30) ──────────────────────────────────────────────────────
        ('Samosa (2 pcs)',           30.0, 'Crispy pastry with spiced potato filling',          1,  60, 'Snacks'),
        ('Onion Bajji',              25.0, 'Crispy onion fritters in besan batter',             1,  50, 'Snacks'),
        ('Maggi Noodles',            40.0, 'Masala instant noodles with vegetables',            1,  40, 'Snacks'),
        ('Pani Puri (6 pcs)',        30.0, 'Hollow puris filled with spiced water',             1,  50, 'Snacks'),
        ('Biscuits',                 10.0, 'Parle-G biscuits pack',                             1, 150, 'Snacks'),
        ('Murukku',                  20.0, 'Crispy spiral rice flour snack',                    1,  80, 'Snacks'),
        ('Mixture',                  25.0, 'Crunchy South Indian savoury mix',                  1,  70, 'Snacks'),
        ('Aloo Chaat',               40.0, 'Tangy boiled potato chaat',                         1,  40, 'Snacks'),
        ('Bhel Puri',                25.0, 'Puffed rice with tangy chutneys',                   1,  50, 'Snacks'),
        ('Sev Puri',                 30.0, 'Crispy puris topped with potato and sev',           1,  40, 'Snacks'),
        ('Dahi Puri',                35.0, 'Puris filled with yogurt and chutneys',             1,  35, 'Snacks'),
        ('Kachori (2 pcs)',          35.0, 'Flaky pastry with spiced lentil filling',           1,  40, 'Snacks'),
        ('Dahi Vada',                45.0, 'Lentil dumplings in sweet and spiced yogurt',       1,  25, 'Snacks'),
        ('Aloo Tikki',               30.0, 'Spiced potato patties with chutney',                1,  40, 'Snacks'),
        ('Sandwich',                 35.0, 'Vegetable sandwich with chutney',                   1,  40, 'Snacks'),
        ('Toast',                    20.0, 'Buttered toasted bread slices',                     1,  50, 'Snacks'),
        ('Bread Butter Jam',         20.0, 'Toasted bread with butter and jam',                 1,  60, 'Snacks'),
        ('Pepper Chakli',            20.0, 'Crispy pepper-flavoured chakli',                    1,  60, 'Snacks'),
        ('Namkeen',                  20.0, 'Mixed salted snack pack',                           1,  80, 'Snacks'),
        ('Masala Peanuts',           15.0, 'Spiced roasted peanuts',                            1, 100, 'Snacks'),
        ('Popcorn',                  20.0, 'Salted or masala popcorn',                          1,  60, 'Snacks'),
        ('Chips',                    20.0, 'Salted potato chips packet',                        1, 100, 'Snacks'),
        ('Banana Chips',             25.0, 'Crispy Kerala banana chips',                        1,  80, 'Snacks'),
        ('Jackfruit Chips',          30.0, 'Crispy raw jackfruit chips',                        1,  50, 'Snacks'),
        ('Corn Cutlet',              35.0, 'Sweet corn and potato cutlet',                      1,  30, 'Snacks'),
        ('Paneer Tikka (4 pcs)',     80.0, 'Tandoor-style grilled paneer cubes',                1,  20, 'Snacks'),
        ('Veg Spring Roll',          50.0, 'Crispy roll with mixed vegetable filling',          1,  25, 'Snacks'),
        ('Egg Puff',                 30.0, 'Flaky pastry puff with spiced egg filling',         1,  35, 'Snacks'),
        ('Chicken Puff',             40.0, 'Flaky pastry puff with spiced chicken',             1,  30, 'Snacks'),
        ('Masala Papad',             20.0, 'Roasted papad with onion tomato topping',           1,  70, 'Snacks'),

        # ── Healthy (30) ─────────────────────────────────────────────────────
        ('Sprouts Chaat',            40.0, 'Mixed bean sprouts with spices and lemon',          1,  30, 'Healthy'),
        ('Oats Porridge',            35.0, 'Rolled oats cooked with milk and honey',            1,  25, 'Healthy'),
        ('Boiled Egg Plate',         30.0, 'Two boiled eggs with pepper and salt',              1,  40, 'Healthy'),
        ('Vegetable Soup',           40.0, 'Clear vegetable soup with herbs',                   1,  30, 'Healthy'),
        ('Ragi Dosa',                45.0, 'Finger millet dosa with chutney',                   1,  25, 'Healthy'),
        ('Banana',                   10.0, 'Fresh banana',                                      1, 100, 'Healthy'),
        ('Fruit Salad',              50.0, 'Mixed fresh seasonal fruits bowl',                  1,  25, 'Healthy'),
        ('Green Salad',              35.0, 'Cucumber, tomato and onion salad',                  1,  30, 'Healthy'),
        ('Palak Soup',               40.0, 'Creamy spinach soup',                               1,  25, 'Healthy'),
        ('Tomato Soup',              35.0, 'Tangy tomato soup with croutons',                   1,  30, 'Healthy'),
        ('Moong Dal Khichdi',        55.0, 'Comforting moong lentil rice porridge',             1,  30, 'Healthy'),
        ('Methi Rice',               55.0, 'Fenugreek-flavoured rice',                          1,  25, 'Healthy'),
        ('Foxtail Millet Pongal',    50.0, 'Millet porridge with pepper and cumin',             1,  20, 'Healthy'),
        ('Brown Rice',               50.0, 'Steamed whole-grain brown rice',                    1,  25, 'Healthy'),
        ('Jowar Roti',               35.0, 'Sorghum flatbread',                                 1,  25, 'Healthy'),
        ('Bajra Roti',               35.0, 'Pearl millet flatbread',                            1,  20, 'Healthy'),
        ('Stuffed Capsicum',         60.0, 'Bell pepper stuffed with spiced paneer',            1,  15, 'Healthy'),
        ('Grilled Vegetables',       60.0, 'Assorted grilled seasonal vegetables',              1,  20, 'Healthy'),
        ('Boiled Corn',              25.0, 'Salted boiled sweet corn',                          1,  40, 'Healthy'),
        ('Steamed Broccoli',         40.0, 'Lightly salted steamed broccoli florets',           1,  20, 'Healthy'),
        ('Raita',                    30.0, 'Chilled curd with vegetables and cumin',            1,  35, 'Healthy'),
        ('Mixed Nuts Cup',           40.0, 'Assorted mixed nuts serving',                       1,  40, 'Healthy'),
        ('Pumpkin Soup',             40.0, 'Smooth pumpkin and ginger soup',                    1,  20, 'Healthy'),
        ('Lentil Soup',              40.0, 'Thick mixed lentil soup',                           1,  25, 'Healthy'),
        ('Carrot Soup',              35.0, 'Sweet carrot and ginger soup',                      1,  20, 'Healthy'),
        ('Ash Gourd Juice',          25.0, 'Fresh ash gourd juice with cumin',                  1,  30, 'Healthy'),
        ('Aloe Vera Juice',          30.0, 'Fresh aloe vera juice with lemon',                  1,  25, 'Healthy'),
        ('Neem Leaf Chutney',        20.0, 'Medicinal neem chutney with coconut',               1,  20, 'Healthy'),
        ('Ragi Malt',                30.0, 'Finger millet health drink with milk',              1,  30, 'Healthy'),
        ('Sattu Drink',              25.0, 'Roasted gram flour drink with jaggery',             1,  30, 'Healthy'),
    ]

    # ─────────────────────────────────────────────────────────────────────────
    # CANTEEN 2 – Science Block Canteen
    # ─────────────────────────────────────────────────────────────────────────
    canteen2_items = [
        # ── Beverages (30) ───────────────────────────────────────────────────
        ('Cold Drink',               25.0, 'Chilled soft drink (Pepsi/Sprite)',                 1,  80, 'Beverages'),
        ('Lemon Juice',              20.0, 'Fresh squeezed lemonade',                           1,  60, 'Beverages'),
        ('Buttermilk',               15.0, 'Chilled spiced buttermilk',                         1,  70, 'Beverages'),
        ('Green Tea',                20.0, 'Hot or iced green tea with honey',                  1,  60, 'Beverages'),
        ('Cold Coffee',              50.0, 'Chilled blended coffee with milk',                  1,  40, 'Beverages'),
        ('Water Bottle (500ml)',     10.0, 'Packaged drinking water 500ml',                     1, 200, 'Beverages'),
        ('Mineral Water (1L)',       15.0, 'Packaged mineral water 1L',                         1, 100, 'Beverages'),
        ('Espresso',                 30.0, 'Double shot espresso',                              1,  40, 'Beverages'),
        ('Cappuccino',               50.0, 'Frothy coffee with steamed milk',                   1,  30, 'Beverages'),
        ('Americano',                35.0, 'Espresso diluted with hot water',                   1,  30, 'Beverages'),
        ('Latte',                    55.0, 'Espresso with steamed milk foam',                   1,  25, 'Beverages'),
        ('Mocha',                    60.0, 'Coffee and chocolate blend with milk',              1,  25, 'Beverages'),
        ('Hazelnut Coffee',          65.0, 'Hazelnut-flavoured cold coffee',                    1,  20, 'Beverages'),
        ('Strawberry Milkshake',     55.0, 'Thick strawberry milkshake',                        1,  25, 'Beverages'),
        ('Chocolate Milkshake',      60.0, 'Thick chocolate milkshake',                         1,  25, 'Beverages'),
        ('Vanilla Milkshake',        55.0, 'Creamy vanilla milkshake',                          1,  25, 'Beverages'),
        ('Mango Milkshake',          55.0, 'Thick mango milkshake',                             1,  30, 'Beverages'),
        ('Rose Sherbet',             25.0, 'Chilled rose-flavoured sweet drink',                1,  50, 'Beverages'),
        ('Watermelon Cooler',        30.0, 'Fresh watermelon juice with mint',                  1,  50, 'Beverages'),
        ('Kiwi Juice',               40.0, 'Fresh kiwi fruit juice',                            1,  30, 'Beverages'),
        ('Mixed Fruit Juice',        40.0, 'Blend of seasonal fresh fruits',                    1,  35, 'Beverages'),
        ('Grape Juice',              35.0, 'Fresh grape juice',                                 1,  35, 'Beverages'),
        ('Apple Juice',              35.0, 'Fresh apple juice',                                 1,  40, 'Beverages'),
        ('Pomegranate Cooler',       40.0, 'Fresh pomegranate with lemon soda',                 1,  30, 'Beverages'),
        ('Mint Lemonade',            25.0, 'Fresh mint and lemon cooler',                       1,  50, 'Beverages'),
        ('Ginger Lemon Tea',         20.0, 'Hot ginger-lemon tea with honey',                   1,  50, 'Beverages'),
        ('Chamomile Tea',            25.0, 'Soothing chamomile herbal tea',                     1,  30, 'Beverages'),
        ('Peppermint Tea',           20.0, 'Refreshing peppermint herbal tea',                  1,  35, 'Beverages'),
        ('Lemon Grass Tea',          20.0, 'Aromatic lemongrass herbal tea',                    1,  35, 'Beverages'),
        ('Saffron Milk',             45.0, 'Warm milk with saffron and cardamom',               1,  25, 'Beverages'),

        # ── Main Course (30) ─────────────────────────────────────────────────
        ('Veg Fried Rice',           80.0, 'Stir-fried rice with mixed vegetables',             1,  40, 'Main Course'),
        ('Chapati (2 pcs)',          45.0, 'Soft wheat rotis with dal',                         1,  50, 'Main Course'),
        ('Egg Rice',                 90.0, 'Fried rice with egg and vegetables',                1,  35, 'Main Course'),
        ('Curd Rice',                50.0, 'Cooling rice mixed with fresh curd',                1,  40, 'Main Course'),
        ('Noodles',                  70.0, 'Stir-fried noodles with vegetables and soy',        1,  30, 'Main Course'),
        ('Paneer Fried Rice',       100.0, 'Fried rice with paneer cubes and peppers',          1,  25, 'Main Course'),
        ('Schezwan Rice',            85.0, 'Spicy Indo-Chinese fried rice',                     1,  30, 'Main Course'),
        ('Pav Bhaji',                70.0, 'Spiced mashed vegetables with buttered buns',       1,  35, 'Main Course'),
        ('Plain Rice',               40.0, 'Steamed plain basmati rice',                        1,  60, 'Main Course'),
        ('Dal Tadka',                45.0, 'Tempered yellow lentils with ghee',                 1,  50, 'Main Course'),
        ('Hakka Noodles',            75.0, 'Classic Indo-Chinese hakka noodles',                1,  30, 'Main Course'),
        ('Veg Manchurian',           80.0, 'Deep-fried veggie balls in manchurian sauce',       1,  25, 'Main Course'),
        ('Chilli Paneer',           110.0, 'Stir-fried paneer in spicy chilli sauce',           1,  20, 'Main Course'),
        ('Chilli Chicken',          120.0, 'Stir-fried chicken in spicy chilli sauce',          1,  20, 'Main Course'),
        ('Chicken Fried Rice',      100.0, 'Fried rice with chicken pieces',                    1,  25, 'Main Course'),
        ('Mushroom Masala',          90.0, 'Spiced mushroom curry',                             1,  20, 'Main Course'),
        ('Mushroom Noodles',         80.0, 'Stir-fried noodles with mushrooms',                 1,  20, 'Main Course'),
        ('Corn Fried Rice',          85.0, 'Fried rice with sweet corn',                        1,  25, 'Main Course'),
        ('Tofu Fried Rice',          90.0, 'Fried rice with marinated tofu',                    1,  20, 'Main Course'),
        ('Pasta Arrabiata',          80.0, 'Penne in spicy tomato sauce',                       1,  20, 'Main Course'),
        ('Mac and Cheese',           90.0, 'Macaroni in creamy cheese sauce',                   1,  15, 'Main Course'),
        ('Veg Burger',               75.0, 'Aloo tikki burger with salad and sauce',             1,  30, 'Main Course'),
        ('Cheese Burger',            90.0, 'Veggie patty burger with cheese',                   1,  25, 'Main Course'),
        ('Club Sandwich',            80.0, 'Triple-layer sandwich with veggies',                1,  20, 'Main Course'),
        ('Wrap',                     70.0, 'Chapati wrap with paneer and vegetables',            1,  25, 'Main Course'),
        ('Pizza Slice',             100.0, 'Single slice of margherita pizza',                  1,  20, 'Main Course'),
        ('Calzone',                 110.0, 'Folded pizza with cheese and vegetables',           1,  15, 'Main Course'),
        ('Quesadilla',               85.0, 'Grilled tortilla with cheese and veggies',          1,  15, 'Main Course'),
        ('Jacket Potato',            65.0, 'Baked potato with cheese and herbs',                1,  20, 'Main Course'),
        ('Corn Soup',                50.0, 'Creamy sweet corn soup',                            1,  30, 'Main Course'),

        # ── Breakfast (30) ───────────────────────────────────────────────────
        ('Poha',                     35.0, 'Light flattened rice with spices and peanuts',      1,  50, 'Breakfast'),
        ('Aloo Paratha',             55.0, 'Stuffed potato flatbread with butter',              1,  30, 'Breakfast'),
        ('Cornflakes',               40.0, 'Cornflakes with chilled milk',                      1,  40, 'Breakfast'),
        ('Bread Butter',             20.0, 'Toasted bread with butter and jam',                 1,  60, 'Breakfast'),
        ('Rava Idli',                40.0, 'Soft semolina idli with sambar and chutney',        1,  30, 'Breakfast'),
        ('Bread Pakora',             30.0, 'Battered and fried bread slices with chutney',      1,  45, 'Breakfast'),
        ('Besan Chilla',             40.0, 'Gram flour crepe with onions and coriander',        1,  30, 'Breakfast'),
        ('Stuffed Paratha',          60.0, 'Mixed stuffed flatbread with pickle and curd',      1,  20, 'Breakfast'),
        ('Methi Paratha',            50.0, 'Fenugreek-flavoured flatbread',                     1,  20, 'Breakfast'),
        ('Gobi Paratha',             55.0, 'Cauliflower-stuffed flatbread',                     1,  20, 'Breakfast'),
        ('Paneer Paratha',           65.0, 'Cottage cheese-stuffed flatbread',                  1,  20, 'Breakfast'),
        ('Egg Paratha',              55.0, 'Egg-layered crispy flatbread',                      1,  25, 'Breakfast'),
        ('French Toast',             40.0, 'Egg-dipped and pan-fried bread with sugar',         1,  25, 'Breakfast'),
        ('Waffles',                  60.0, 'Crispy waffles with maple syrup',                   1,  15, 'Breakfast'),
        ('Pancakes (3 pcs)',         60.0, 'Fluffy pancakes with maple syrup',                  1,  20, 'Breakfast'),
        ('Egg Sandwich',             50.0, 'Fried egg and cheese sandwich',                     1,  25, 'Breakfast'),
        ('Cheese Toast',             45.0, 'Toasted bread with melted cheese',                  1,  35, 'Breakfast'),
        ('Scrambled Eggs',           50.0, 'Creamy scrambled eggs with toast',                  1,  30, 'Breakfast'),
        ('Boiled Eggs Toast',        40.0, 'Boiled eggs served with buttered toast',            1,  30, 'Breakfast'),
        ('Omelette Roll',            50.0, 'Masala omelette rolled in roti',                    1,  25, 'Breakfast'),
        ('Muesli',                   55.0, 'Mixed muesli with milk and fresh fruits',           1,  25, 'Breakfast'),
        ('Granola Bowl',             60.0, 'Granola with yogurt and honey',                     1,  20, 'Breakfast'),
        ('Chia Pudding Cup',         65.0, 'Chia seeds soaked with milk and honey',             1,  20, 'Breakfast'),
        ('Avocado Toast',            70.0, 'Multigrain toast with mashed avocado',              1,  20, 'Breakfast'),
        ('Peanut Butter Toast',      40.0, 'Multigrain toast with peanut butter',               1,  30, 'Breakfast'),
        ('Fruit Parfait',            55.0, 'Layers of yogurt, granola and fruit',               1,  20, 'Breakfast'),
        ('Masala Omelette',          50.0, 'Spiced egg omelette with herbs',                    1,  30, 'Breakfast'),
        ('Spanish Omelette',         60.0, 'Thick potato and egg omelette',                     1,  20, 'Breakfast'),
        ('Breakfast Burrito',        75.0, 'Scrambled eggs and veggies in tortilla wrap',       1,  15, 'Breakfast'),
        ('Egg Benedict',             80.0, 'Poached eggs on toast with hollandaise sauce',      1,  15, 'Breakfast'),

        # ── Snacks (30) ──────────────────────────────────────────────────────
        ('Veg Puff',                 25.0, 'Flaky pastry with spiced vegetable filling',        1,  60, 'Snacks'),
        ('French Fries',             60.0, 'Crispy salted potato fries',                        1,  40, 'Snacks'),
        ('Cheese Crackers Pack',      45.0, 'Assorted cheese crackers snack pack',               1,  35, 'Snacks'),
        ('Biscuits',                 10.0, 'Parle-G biscuits pack',                             1, 150, 'Snacks'),
        ('Corn Salad',               40.0, 'Steamed corn with lemon and spices',                1,  35, 'Snacks'),
        ('Nachos with Salsa',        65.0, 'Crispy nachos with tomato salsa dip',               1,  30, 'Snacks'),
        ('Loaded Nachos',            85.0, 'Nachos with cheese, jalapeno and sour cream',       1,  20, 'Snacks'),
        ('Onion Rings',              50.0, 'Crispy beer-battered onion rings',                  1,  30, 'Snacks'),
        ('Mozzarella Sticks',        70.0, 'Fried mozzarella sticks with marinara',             1,  20, 'Snacks'),
        ('Cheese Puffs',             30.0, 'Puffed corn snack with cheese flavour',             1,  80, 'Snacks'),
        ('Potato Wedges',            55.0, 'Spiced baked potato wedges',                        1,  35, 'Snacks'),
        ('Wafer Biscuits',           20.0, 'Chocolate cream wafer biscuits',                    1, 100, 'Snacks'),
        ('Oreo Pack',                20.0, 'Chocolate sandwich biscuits',                       1, 100, 'Snacks'),
        ('Granola Bar',              30.0, 'Oats and honey granola bar',                        1,  50, 'Snacks'),
        ('Protein Bar',              50.0, 'High-protein chocolate nut bar',                    1,  40, 'Snacks'),
        ('Energy Bar',               45.0, 'Date and nut energy bar',                           1,  40, 'Snacks'),
        ('Cashew Pack',              40.0, 'Roasted salted cashew nuts',                        1,  50, 'Snacks'),
        ('Almond Pack',              35.0, 'Roasted unsalted almonds',                          1,  50, 'Snacks'),
        ('Pistachio Pack',           45.0, 'Shelled salted pistachios',                         1,  40, 'Snacks'),
        ('Walnut Pack',              40.0, 'Fresh walnuts in shell',                            1,  35, 'Snacks'),
        ('Fruit and Nut Bar',        35.0, 'Mixed dried fruit and nut bar',                     1,  50, 'Snacks'),
        ('Dates Pack',               25.0, 'Soft medjool dates',                                1,  40, 'Snacks'),
        ('Dark Chocolate',           40.0, '70% dark chocolate bar',                            1,  40, 'Snacks'),
        ('Nougat Bar',               30.0, 'Soft nougat with nuts',                             1,  50, 'Snacks'),
        ('Laddoo (2 pcs)',           30.0, 'Besan or boondi laddoo',                            1,  40, 'Snacks'),
        ('Barfi (2 pcs)',            35.0, 'Milk-based Indian sweet',                           1,  30, 'Snacks'),
        ('Halwa Cup',                35.0, 'Carrot or sooji halwa cup',                         1,  25, 'Snacks'),
        ('Gulab Jamun (2 pcs)',      35.0, 'Soft milk-solid dumplings in sugar syrup',          1,  30, 'Snacks'),
        ('Jalebi (4 pcs)',           25.0, 'Crispy spirals soaked in sugar syrup',              1,  40, 'Snacks'),
        ('Rasgulla (2 pcs)',         35.0, 'Spongy cottage cheese balls in sugar syrup',        1,  25, 'Snacks'),

        # ── Healthy (30) ─────────────────────────────────────────────────────
        ('Moong Dal Chilla',         45.0, 'Protein-rich moong dal crepe',                      1,  25, 'Healthy'),
        ('Cucumber Sandwich',        35.0, 'Fresh cucumber and cheese sandwich',                1,  30, 'Healthy'),
        ('Fruit Yogurt',             50.0, 'Creamy yogurt with fresh seasonal fruits',          1,  30, 'Healthy'),
        ('Steamed Corn',             30.0, 'Salted steamed sweet corn',                         1,  40, 'Healthy'),
        ('Banana',                   10.0, 'Fresh banana',                                      1, 100, 'Healthy'),
        ('Greek Yogurt',             60.0, 'Thick Greek yogurt with honey and nuts',            1,  30, 'Healthy'),
        ('Overnight Oats',           55.0, 'Chilled oats with fruits and seeds',                1,  20, 'Healthy'),
        ('Smoothie Bowl',            75.0, 'Thick smoothie topped with granola and fruits',     1,  15, 'Healthy'),
        ('Acai Bowl',                80.0, 'Acai blend with granola and berries',               1,  12, 'Healthy'),
        ('Detox Water',              20.0, 'Cucumber lemon mint infused water',                 1,  40, 'Healthy'),
        ('Spinach Smoothie',         50.0, 'Spinach, banana and honey blend',                   1,  20, 'Healthy'),
        ('Kale Salad',               60.0, 'Kale with lemon vinaigrette and nuts',              1,  15, 'Healthy'),
        ('Quinoa Bowl',              80.0, 'Quinoa with roasted vegetables',                    1,  15, 'Healthy'),
        ('Chickpea Salad',           55.0, 'Spiced chickpea and vegetable salad',               1,  20, 'Healthy'),
        ('Bean Salad',               50.0, 'Mixed bean salad with lemon dressing',              1,  20, 'Healthy'),
        ('Tofu Salad',               60.0, 'Marinated tofu with greens and sesame',             1,  15, 'Healthy'),
        ('Edamame',                  50.0, 'Steamed salted edamame beans',                      1,  20, 'Healthy'),
        ('Celery Sticks',            25.0, 'Fresh celery with hummus dip',                      1,  25, 'Healthy'),
        ('Carrot Sticks',            20.0, 'Fresh carrot sticks with hummus',                   1,  30, 'Healthy'),
        ('Hummus Cup',               40.0, 'Creamy hummus with pita crackers',                  1,  25, 'Healthy'),
        ('Low-fat Paneer',           50.0, 'Low-fat cottage cheese cubes',                      1,  20, 'Healthy'),
        ('Soy Milk',                 35.0, 'Unsweetened soy milk',                              1,  30, 'Healthy'),
        ('Almond Milk',              40.0, 'Unsweetened almond milk',                           1,  25, 'Healthy'),
        ('Probiotic Drink',          35.0, 'Fermented probiotic yogurt drink',                  1,  30, 'Healthy'),
        ('Vitamin Water',            30.0, 'Vitamins-enriched flavoured water',                 1,  40, 'Healthy'),
        ('Cucumber Raita',           30.0, 'Chilled cucumber and cumin yogurt',                 1,  30, 'Healthy'),
        ('Beet Salad',               45.0, 'Roasted beetroot with feta and walnuts',            1,  20, 'Healthy'),
        ('Broccoli Salad',           50.0, 'Steamed broccoli with lemon and almonds',           1,  15, 'Healthy'),
        ('Pea Soup',                 40.0, 'Thick pea and mint soup',                           1,  20, 'Healthy'),
        ('Barley Water',             20.0, 'Chilled lemon barley water',                        1,  35, 'Healthy'),
    ]

    # ─────────────────────────────────────────────────────────────────────────
    # CANTEEN 3 – Sports Block Canteen
    # ─────────────────────────────────────────────────────────────────────────
    canteen3_items = [
        # ── Beverages (30) ───────────────────────────────────────────────────
        ('Protein Shake',            70.0, 'Banana-milk protein shake with whey',               1,  40, 'Beverages'),
        ('Energy Drink',             60.0, 'Sports hydration electrolyte drink',                 1,  30, 'Beverages'),
        ('Banana Shake',             50.0, 'Thick banana milkshake with honey',                  1,  40, 'Beverages'),
        ('Coconut Water',            30.0, 'Fresh tender coconut water',                         1,  50, 'Beverages'),
        ('Turmeric Milk',            35.0, 'Warm golden milk with turmeric and pepper',          1,  40, 'Beverages'),
        ('Water Bottle (500ml)',     10.0, 'Packaged drinking water 500ml',                      1, 200, 'Beverages'),
        ('Mineral Water (1L)',       15.0, 'Packaged mineral water 1L',                          1, 100, 'Beverages'),
        ('Isotonic Drink',           55.0, 'Electrolyte-balanced sports drink',                  1,  30, 'Beverages'),
        ('Pre-Workout Shake',        75.0, 'Caffeine and creatine pre-workout blend',             1,  20, 'Beverages'),
        ('Post-Workout Shake',       70.0, 'Whey protein recovery shake',                        1,  25, 'Beverages'),
        ('Mass Gainer Shake',        80.0, 'High-calorie mass gainer with oats',                 1,  15, 'Beverages'),
        ('Creatine Water',           50.0, 'Water with creatine supplement',                     1,  20, 'Beverages'),
        ('BCAA Drink',               55.0, 'Branched-chain amino acid drink',                    1,  20, 'Beverages'),
        ('Chocolate Protein Shake',  75.0, 'Chocolate-flavoured protein shake',                  1,  25, 'Beverages'),
        ('Vanilla Protein Shake',    70.0, 'Vanilla-flavoured whey protein shake',               1,  20, 'Beverages'),
        ('Strawberry Protein Shake', 70.0, 'Strawberry-flavoured protein shake',                 1,  20, 'Beverages'),
        ('Beetroot Juice',           35.0, 'Fresh beetroot juice for endurance',                  1,  30, 'Beverages'),
        ('Cherry Tart Juice',        40.0, 'Tart cherry juice for muscle recovery',               1,  25, 'Beverages'),
        ('Turmeric Latte',           45.0, 'Golden turmeric latte with oat milk',                 1,  25, 'Beverages'),
        ('Matcha Latte',             55.0, 'Japanese matcha with steamed milk',                   1,  20, 'Beverages'),
        ('Avocado Smoothie',         65.0, 'Creamy avocado and banana smoothie',                  1,  15, 'Beverages'),
        ('Spinach Protein Smoothie', 60.0, 'Spinach, protein and banana blend',                   1,  20, 'Beverages'),
        ('Hemp Seed Shake',          65.0, 'Hemp seed and almond milk shake',                     1,  15, 'Beverages'),
        ('Collagen Water',           50.0, 'Collagen-infused flavoured water',                    1,  20, 'Beverages'),
        ('Oat Milk Shake',           45.0, 'Oat milk with banana and honey',                      1,  25, 'Beverages'),
        ('Kefir Drink',              40.0, 'Fermented milk kefir drink',                          1,  20, 'Beverages'),
        ('Aloe Sport Drink',         35.0, 'Aloe vera-infused sports drink',                      1,  25, 'Beverages'),
        ('Lemon Electrolyte Water',  30.0, 'Lemon-flavoured electrolyte water',                   1,  30, 'Beverages'),
        ('Ginger Turmeric Shot',     30.0, 'Anti-inflammatory ginger turmeric shot',              1,  30, 'Beverages'),
        ('Cacao Smoothie',           60.0, 'Raw cacao and banana smoothie',                       1,  15, 'Beverages'),

        # ── Main Course (30) ─────────────────────────────────────────────────
        ('Grilled Chicken',         150.0, 'Herb-marinated grilled chicken breast',               1,  20, 'Main Course'),
        ('Brown Rice Bowl',          70.0, 'Brown rice with stir-fried vegetables',               1,  25, 'Main Course'),
        ('Quinoa Salad Bowl',        90.0, 'Quinoa with roasted vegetables and dressing',         1,  20, 'Main Course'),
        ('Egg Curry',                90.0, 'Hard-boiled eggs in spiced tomato gravy',             1,  25, 'Main Course'),
        ('Tuna Sandwich',           100.0, 'Tuna salad in wholegrain bread',                      1,  20, 'Main Course'),
        ('Chicken Sandwich',         90.0, 'Grilled chicken with veggies in sandwich',            1,  25, 'Main Course'),
        ('Pasta',                    80.0, 'Creamy pasta with vegetables in white sauce',          1,  30, 'Main Course'),
        ('Plain Rice',               40.0, 'Steamed plain basmati rice',                          1,  60, 'Main Course'),
        ('Dal Tadka',                45.0, 'Tempered yellow lentils with ghee',                   1,  50, 'Main Course'),
        ('Grilled Fish',            140.0, 'Herb-crusted grilled fish fillet',                    1,  15, 'Main Course'),
        ('Grilled Prawns',          170.0, 'Garlic butter grilled prawns',                        1,  10, 'Main Course'),
        ('Boiled Chicken Bowl',     100.0, 'Boiled chicken with steamed vegetables',              1,  20, 'Main Course'),
        ('High-Protein Rice Bowl',  110.0, 'Brown rice with chicken and legumes',                 1,  15, 'Main Course'),
        ('Egg White Omelette',       60.0, 'Egg white omelette with veggies',                     1,  20, 'Main Course'),
        ('Turkey Wrap',             100.0, 'Sliced turkey in wholegrain wrap',                    1,  15, 'Main Course'),
        ('Salmon Bowl',             160.0, 'Grilled salmon with quinoa',                          1,  10, 'Main Course'),
        ('Protein Rice Bowl',       120.0, 'Brown rice with chicken, beans and greens',           1,  15, 'Main Course'),
        ('Veg Protein Bowl',         90.0, 'Tofu, edamame and quinoa bowl',                       1,  15, 'Main Course'),
        ('Legume Bowl',              80.0, 'Mixed lentils and beans with brown rice',             1,  20, 'Main Course'),
        ('Power Grain Bowl',        100.0, 'Farro, quinoa and roasted chickpeas',                 1,  15, 'Main Course'),
        ('Chicken Pita',             90.0, 'Grilled chicken in pita with tzatziki',               1,  20, 'Main Course'),
        ('Falafel Wrap',             80.0, 'Crispy falafel in wrap with hummus',                  1,  15, 'Main Course'),
        ('Steak Salad',             140.0, 'Thin-sliced beef steak over greens',                  1,  10, 'Main Course'),
        ('Chicken Caesar Salad',    100.0, 'Romaine, grilled chicken, parmesan',                  1,  15, 'Main Course'),
        ('Niçoise Salad',           110.0, 'Tuna, egg, olives, greens salad',                     1,  10, 'Main Course'),
        ('Roasted Chicken Leg',     120.0, 'Spiced roasted chicken leg with gravy',               1,  15, 'Main Course'),
        ('Baked Fish',              130.0, 'Oven-baked fish with lemon herbs',                    1,  12, 'Main Course'),
        ('Meatball Sub',            100.0, 'Spiced meatballs in sub roll with sauce',             1,  15, 'Main Course'),
        ('Chicken Taco Bowl',       110.0, 'Spiced chicken with rice, beans and salsa',           1,  15, 'Main Course'),
        ('Lentil Power Bowl',        85.0, 'Mixed lentils with roasted veggies and tahini',       1,  20, 'Main Course'),

        # ── Breakfast (30) ───────────────────────────────────────────────────
        ('Peanut Butter Toast',      40.0, 'Multigrain toast with peanut butter',                 1,  30, 'Breakfast'),
        ('Eggs Benedict',            80.0, 'Poached eggs on toast with hollandaise sauce',        1,  15, 'Breakfast'),
        ('Muesli Bowl',              55.0, 'Mixed muesli with milk and fresh fruits',             1,  25, 'Breakfast'),
        ('Avocado Toast',            70.0, 'Multigrain toast with mashed avocado',                1,  20, 'Breakfast'),
        ('Pancakes (3 pcs)',         60.0, 'Fluffy pancakes with maple syrup',                    1,  20, 'Breakfast'),
        ('Scrambled Eggs',           50.0, 'Creamy scrambled eggs with toast',                    1,  30, 'Breakfast'),
        ('Granola Bar',              30.0, 'Oats and honey granola bar',                          1,  50, 'Breakfast'),
        ('High-Protein Oats',        60.0, 'Oats cooked with whey protein',                       1,  20, 'Breakfast'),
        ('Egg White Scramble',       55.0, 'Egg whites with spinach and mushrooms',               1,  20, 'Breakfast'),
        ('Smoked Salmon Bagel',      90.0, 'Bagel with smoked salmon and cream cheese',           1,  15, 'Breakfast'),
        ('Protein Pancakes',         70.0, 'Protein-powder pancakes with berries',                1,  15, 'Breakfast'),
        ('Overnight Protein Oats',   60.0, 'Chilled oats with protein and seeds',                 1,  20, 'Breakfast'),
        ('Cottage Cheese Bowl',      50.0, 'Cottage cheese with fruits and honey',                1,  20, 'Breakfast'),
        ('Turkey Egg Wrap',          75.0, 'Sliced turkey and egg in wholegrain wrap',            1,  15, 'Breakfast'),
        ('Sweet Potato Toast',       55.0, 'Sliced baked sweet potato with toppings',             1,  15, 'Breakfast'),
        ('Quinoa Porridge',          65.0, 'Warm quinoa with almond milk and honey',              1,  15, 'Breakfast'),
        ('Buckwheat Pancakes',       65.0, 'Gluten-free buckwheat pancakes',                      1,  15, 'Breakfast'),
        ('Acai Smoothie Bowl',       80.0, 'Thick acai smoothie with granola',                    1,  12, 'Breakfast'),
        ('Berry Yogurt Bowl',        60.0, 'Greek yogurt with mixed berries and granola',         1,  20, 'Breakfast'),
        ('Power Smoothie Bowl',      70.0, 'Spinach, banana and protein smoothie bowl',           1,  15, 'Breakfast'),
        ('Nut Butter Oats',          55.0, 'Oats with almond butter and banana',                  1,  20, 'Breakfast'),
        ('Hard-Boiled Egg Plate',    30.0, 'Three hard-boiled eggs with seasoning',               1,  40, 'Breakfast'),
        ('Fruit Nut Bowl',           55.0, 'Fresh fruits with mixed nuts and seeds',              1,  20, 'Breakfast'),
        ('Chia Seed Pudding',        60.0, 'Chia seeds with coconut milk and berries',            1,  20, 'Breakfast'),
        ('Keto Omelette',            65.0, 'Low-carb omelette with cheese and veggies',           1,  15, 'Breakfast'),
        ('Vegan Breakfast Bowl',     70.0, 'Tofu scramble with greens and seeds',                 1,  12, 'Breakfast'),
        ('Almond Flour Pancakes',    70.0, 'Grain-free almond flour pancakes',                    1,  12, 'Breakfast'),
        ('Smashed Avocado Eggs',     75.0, 'Avocado toast with poached eggs',                     1,  12, 'Breakfast'),
        ('Post-Workout Omelette',    60.0, 'Egg omelette with protein and veggies',               1,  15, 'Breakfast'),
        ('Green Protein Smoothie',   65.0, 'Spinach, spirulina and banana smoothie',              1,  15, 'Breakfast'),

        # ── Snacks (30) ──────────────────────────────────────────────────────
        ('Grilled Sandwich',         60.0, 'Toasted sandwich with veggies and cheese',            1,  40, 'Snacks'),
        ('Protein Bar',              50.0, 'High-protein chocolate nut bar',                      1,  40, 'Snacks'),
        ('Trail Mix',                45.0, 'Mixed nuts, seeds and dried fruits',                  1,  50, 'Snacks'),
        ('Rice Cakes',               35.0, 'Crispy rice cakes with hummus',                       1,  35, 'Snacks'),
        ('Roasted Chana',            20.0, 'Spiced roasted chickpeas',                            1,  60, 'Snacks'),
        ('Biscuits',                 10.0, 'Parle-G biscuits pack',                               1, 150, 'Snacks'),
        ('Peanut Butter Cups',       40.0, 'Dark chocolate peanut butter cups',                   1,  30, 'Snacks'),
        ('Almond Butter Bites',      45.0, 'Almond butter bliss balls',                           1,  25, 'Snacks'),
        ('Protein Balls',            40.0, 'Oats and protein power balls',                        1,  30, 'Snacks'),
        ('Energy Bites',             35.0, 'Date, oat and nut energy bites',                      1,  30, 'Snacks'),
        ('Keto Bar',                 55.0, 'Low-carb high-fat keto bar',                          1,  25, 'Snacks'),
        ('Collagen Bites',           50.0, 'Collagen-enriched fruit bites',                       1,  20, 'Snacks'),
        ('Pumpkin Seeds',            25.0, 'Roasted salted pumpkin seeds',                        1,  50, 'Snacks'),
        ('Sunflower Seeds',          20.0, 'Roasted sunflower seeds',                             1,  50, 'Snacks'),
        ('Flaxseed Cracker',         30.0, 'Crispy flaxseed crackers',                            1,  35, 'Snacks'),
        ('Quinoa Puffs',             35.0, 'Light puffed quinoa snack',                           1,  35, 'Snacks'),
        ('Soy Crisps',               30.0, 'Baked soy protein crisps',                            1,  40, 'Snacks'),
        ('Roasted Almonds',          35.0, 'Sea salt roasted almonds pack',                       1,  50, 'Snacks'),
        ('Mixed Nuts',               40.0, 'Assorted roasted mixed nuts',                         1,  50, 'Snacks'),
        ('Walnuts Pack',             40.0, 'Fresh walnuts in shell',                              1,  35, 'Snacks'),
        ('Cashew Butter Cracker',    35.0, 'Whole grain cracker with cashew butter',              1,  25, 'Snacks'),
        ('Dried Mango Slices',       30.0, 'Unsweetened dried mango slices',                      1,  35, 'Snacks'),
        ('Dried Apricots',           30.0, 'Soft dried apricots',                                 1,  35, 'Snacks'),
        ('Dark Chocolate Almonds',   45.0, 'Almonds coated in dark chocolate',                    1,  25, 'Snacks'),
        ('Yogurt Parfait',           55.0, 'Layered yogurt granola and berry cup',                1,  20, 'Snacks'),
        ('Banana Chips Pack',        25.0, 'Crispy unsweetened banana chips',                     1,  40, 'Snacks'),
        ('Apple Slices Cup',         30.0, 'Fresh apple slices with peanut butter',               1,  25, 'Snacks'),
        ('Celery Peanut Butter',     30.0, 'Celery sticks with peanut butter dip',                1,  20, 'Snacks'),
        ('Tuna Crackers',            50.0, 'Tuna with whole grain crackers',                      1,  20, 'Snacks'),
        ('Cheese Crackers',          35.0, 'Multigrain crackers with cheese cubes',               1,  30, 'Snacks'),

        # ── Healthy (30) ─────────────────────────────────────────────────────
        ('Fruit Bowl',               55.0, 'Fresh seasonal mixed fruits',                         1,  25, 'Healthy'),
        ('Sprout Salad',             45.0, 'Fresh sprout and veggie salad with lemon',            1,  35, 'Healthy'),
        ('Boiled Eggs (2 pcs)',       30.0, 'Protein-rich boiled eggs with seasoning',            1,  50, 'Healthy'),
        ('Greek Yogurt',             60.0, 'Thick Greek yogurt with honey and nuts',              1,  30, 'Healthy'),
        ('Chia Pudding',             65.0, 'Chia seeds soaked in almond milk with fruits',        1,  20, 'Healthy'),
        ('Banana',                   10.0, 'Fresh banana',                                        1, 100, 'Healthy'),
        ('Protein Salad',            80.0, 'Grilled chicken and leafy greens salad',              1,  15, 'Healthy'),
        ('Kale Smoothie',            55.0, 'Kale, banana and apple green smoothie',               1,  20, 'Healthy'),
        ('Anti-Oxidant Bowl',        70.0, 'Mixed berries, seeds and nuts bowl',                  1,  15, 'Healthy'),
        ('Recovery Bowl',            85.0, 'Post-workout rice, chicken and veggies',              1,  15, 'Healthy'),
        ('Spirulina Bowl',           70.0, 'Smoothie bowl with spirulina and banana',             1,  12, 'Healthy'),
        ('Flaxseed Yogurt',          50.0, 'Yogurt with flaxseeds and honey',                     1,  20, 'Healthy'),
        ('Hemp Protein Porridge',    60.0, 'Hemp-enriched oat porridge',                          1,  15, 'Healthy'),
        ('Tofu Scramble',            60.0, 'Stir-fried tofu with turmeric and veggies',           1,  15, 'Healthy'),
        ('Egg and Veggie Bowl',      65.0, 'Scrambled eggs with seasonal vegetables',             1,  20, 'Healthy'),
        ('Lean Chicken Plate',      100.0, 'Steamed chicken breast with brown rice',              1,  15, 'Healthy'),
        ('Salmon Bites',            100.0, 'Bite-sized grilled salmon pieces',                    1,  10, 'Healthy'),
        ('Immunity Shots Kit',       50.0, 'Set of 3 wellness shots (ginger, turmeric, wheatgrass)',1,15,'Healthy'),
        ('Omega Salad',              70.0, 'Walnuts, flaxseed and greens salad',                  1,  12, 'Healthy'),
        ('Fiber Bowl',               60.0, 'Psyllium husk, oats and fruits bowl',                 1,  15, 'Healthy'),
        ('Probiotic Yogurt',         45.0, 'Live culture probiotic yogurt cup',                   1,  25, 'Healthy'),
        ('Vitamin C Plate',          50.0, 'Orange, kiwi and strawberry fruit plate',             1,  20, 'Healthy'),
        ('Iron-Rich Bowl',           55.0, 'Spinach, lentils and beetroot bowl',                  1,  15, 'Healthy'),
        ('Calcium Plate',            45.0, 'Milk, cheese and broccoli combo plate',               1,  15, 'Healthy'),
        ('Protein Plate',           110.0, 'Chicken, eggs and legumes combo',                     1,  15, 'Healthy'),
        ('Weight-Loss Bowl',         70.0, 'Cabbage, cucumber and lemon salad bowl',              1,  15, 'Healthy'),
        ('Muscle Meal',             130.0, 'Brown rice, chicken and steamed broccoli',            1,  10, 'Healthy'),
        ('Clean Bulk Plate',        120.0, 'Oats, eggs and chicken high-calorie plate',           1,  10, 'Healthy'),
        ('Detox Bowl',               60.0, 'Celery, cucumber, lemon and ginger bowl',             1,  15, 'Healthy'),
        ('Longevity Bowl',           75.0, 'Mixed berries, walnuts, oats and honey',              1,  12, 'Healthy'),
    ]

    # ── Insert all menu items ─────────────────────────────────────────────────
    for cid, items in [(1, canteen1_items), (2, canteen2_items), (3, canteen3_items)]:
        for item in items:
            cur.execute("""INSERT OR IGNORE INTO menu_items
                (canteen_id,item_name,price,description,available,quantity,category)
                VALUES (?,?,?,?,?,?,?)""", (cid,) + item)

    # ── Seed inventory per canteen ─────────────────────────────────────────────
    base_inv = [
        ('Rice',50,'kg',10),('Oil',20,'ltr',5),('Sugar',15,'kg',5),
        ('Milk',30,'ltr',5),('Flour',25,'kg',8),
    ]
    c1_inv = base_inv + [('Chicken',15,'kg',5),('Dosa Mix',20,'pcs',10),('Samosa Stock',40,'pcs',15),('Paneer',10,'kg',3)]
    c2_inv = base_inv + [('Eggs',60,'pcs',20),('Noodles',20,'pcs',10),('Curd',15,'kg',5)]
    c3_inv = base_inv + [('Bread',20,'pcs',10),('Fruits',10,'kg',3),('Protein Powder',5,'kg',2)]

    for cid, inv_list in [(1, c1_inv), (2, c2_inv), (3, c3_inv)]:
        for item_name, qty, unit, threshold in inv_list:
            cur.execute("""INSERT OR IGNORE INTO inventory (canteen_id,item_name,quantity,unit,low_stock_threshold)
                VALUES (?,?,?,?,?)""", (cid, item_name, qty, unit, threshold))

    conn.commit(); conn.close()

init_db()
