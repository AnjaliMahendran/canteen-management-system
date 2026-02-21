from flask import Flask, render_template, request, redirect, session, jsonify
import json, numpy as np

class _NumpySafeEncoder(json.JSONEncoder):
    """Converts numpy int64/float64 → native Python int/float so jsonify never breaks."""
    def default(self, obj):
        if isinstance(obj, np.integer): return int(obj)
        if isinstance(obj, np.floating): return float(obj)
        if isinstance(obj, np.ndarray): return obj.tolist()
        return super().default(obj)
from db import get_connection
from datetime import datetime
import random, re, threading, time

app = Flask(__name__)
app.json_encoder = _NumpySafeEncoder
app.secret_key = "canteen_secret_2024"
ORDER_CANCEL_TIMEOUT = 2   # minutes - 2 for testing, 30 for production

USER_ROLES  = ["user","student","staff"]
ADMIN_ROLES = ["admin","cashier","canteen_manager","college_admin","canteen_worker"]

def is_logged_in(): return "user" in session
def is_user():    return is_logged_in() and session.get("role") in USER_ROLES
def is_admin():   return is_logged_in() and session.get("role") in ADMIN_ROLES
def is_manager(): return is_logged_in() and session.get("role") == "canteen_manager"
def is_cashier(): return is_logged_in() and session.get("role") == "cashier"
def is_vendor():  return is_logged_in() and session.get("role") == "vendor"
def is_college_admin(): return is_logged_in() and session.get("role") == "college_admin"
def is_worker():  return is_logged_in() and session.get("role") == "canteen_worker"

def ensure_user_id(cur):
    if not session.get("user_id"):
        cur.execute("SELECT id FROM users WHERE username=?", (session["user"],))
        row = cur.fetchone()
        if row: session["user_id"] = row[0]

def push_notification(user_id, role, message, ntype, order_id=None):
    try:
        conn = get_connection(); cur = conn.cursor()
        cur.execute("INSERT INTO notifications (user_id,role,message,type,order_id) VALUES (?,?,?,?,?)",
                    (user_id, role, message, ntype, order_id))
        conn.commit(); conn.close()
    except: pass

# ── Background auto-cancel thread ───────────────
def auto_cancel_worker():
    while True:
        try:
            conn = get_connection(); cur = conn.cursor()
            cur.execute(f"""SELECT id, user_id, token_number FROM orders
                WHERE status='pending'
                AND datetime(order_time) < datetime('now','-{ORDER_CANCEL_TIMEOUT} minutes')""")
            overdue = cur.fetchall()
            for o in overdue:
                cur.execute(f"""UPDATE orders SET status='auto_cancelled',
                    cancel_reason='Not collected within {ORDER_CANCEL_TIMEOUT} minutes',
                    updated_at=CURRENT_TIMESTAMP WHERE id=?""", (o["id"],))
                # Notify student
                cur.execute("INSERT INTO notifications (user_id,role,message,type,order_id) VALUES (?,?,?,?,?)",
                    (o["user_id"], "student",
                     f"⚠️ Your order #{o['token_number']} was auto-cancelled (not collected in {ORDER_CANCEL_TIMEOUT} mins).",
                     "urgent", o["id"]))
                # Notify manager
                cur.execute("INSERT INTO notifications (user_id,role,message,type,order_id) VALUES (?,?,?,?,?)",
                    (None, "canteen_manager",
                     f"🗑️ Order #{o['token_number']} auto-cancelled (not collected).",
                     "warning", o["id"]))
            if overdue:
                conn.commit()
            conn.close()
        except: pass
        time.sleep(30)

cancel_thread = threading.Thread(target=auto_cancel_worker, daemon=True)
cancel_thread.start()

# ═══════════════════════════════════════════════
#  AUTH / LANDING
# ═══════════════════════════════════════════════
@app.route("/")
def home(): return render_template("index.html")

@app.route("/user")
def user_select(): return render_template("user_select.html")

@app.route("/admin")
def admin_select(): return render_template("admin_select.html")

@app.route("/login/<role>", methods=["GET","POST"])
def login(role):
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"].strip()
        try:
            conn = get_connection(); cur = conn.cursor()
            cur.execute("""SELECT u.username,r.role_name,u.id FROM users u
                JOIN roles r ON u.role_id=r.id WHERE u.username=? AND u.password=? AND r.role_name=?""",
                (username, password, role))
            user = cur.fetchone(); conn.close()
            if user:
                session["user"]    = user["username"]
                session["role"]    = user["role_name"]
                session["user_id"] = user["id"]
                # Set canteen_id for manager/cashier so they only see their canteen's data
                if role in ("canteen_manager", "cashier", "canteen_worker"):
                    conn2 = get_connection(); cur2 = conn2.cursor()
                    if role == "canteen_manager":
                        cur2.execute("SELECT id FROM canteens WHERE manager_user_id=?", (user["id"],))
                    else:
                        cur2.execute("SELECT canteen_id as id FROM canteen_staff WHERE user_id=?", (user["id"],))
                    crow = cur2.fetchone(); conn2.close()
                    session["canteen_id"] = crow["id"] if crow else None
                if role in USER_ROLES:           return redirect("/user/menu")
                elif role=="canteen_manager":    return redirect("/manager/dashboard")
                elif role=="cashier":            return redirect("/cashier/dashboard")
                elif role=="vendor":             return redirect("/vendor/dashboard")
                elif role=="college_admin":      return redirect("/college_admin/dashboard")
                elif role=="canteen_worker":     return redirect("/worker/dashboard")
                else:                            return redirect("/dashboard")
            return render_template("login.html", role=role, error="Invalid username or password.")
        except Exception as e:
            return render_template("login.html", role=role, error=f"Error: {e}")
    return render_template("login.html", role=role)

@app.route("/register", methods=["GET","POST"])
@app.route("/register/student", methods=["GET","POST"])
def register_student():
    if request.method == "POST":
        username = request.form["username"].strip().upper()
        password = request.form["password"].strip()
        confirm  = request.form["confirm_password"].strip()
        if not re.match(r'^CB\.PS\.[A-Z0-9]{2}[A-Z]{3}\d{5}$', username):
            return render_template("register.html", error="Username must follow format: CB.PS.I5DAS22136", username=username)
        if len(password)<6: return render_template("register.html", error="Password min 6 chars.", username=username)
        if password!=confirm: return render_template("register.html", error="Passwords do not match.", username=username)
        try:
            conn=get_connection(); cur=conn.cursor()
            cur.execute("SELECT id FROM users WHERE username=?", (username,))
            if cur.fetchone(): conn.close(); return render_template("register.html", error="Already registered.", username=username)
            cur.execute("SELECT id FROM roles WHERE role_name='student'")
            row=cur.fetchone()
            cur.execute("INSERT INTO users (username,password,role_id) VALUES (?,?,?)", (username,password,row[0]))
            conn.commit(); conn.close()
            return render_template("register.html", success=True, registered_user=username)
        except Exception as e:
            return render_template("register.html", error=f"Failed: {e}", username=username)
    return render_template("register.html")

@app.route("/register/staff", methods=["GET","POST"])
def register_staff():
    if request.method=="POST":
        fullname=request.form["fullname"].strip()
        department=request.form.get("department","").strip()
        password=request.form["password"].strip()
        confirm=request.form["confirm_password"].strip()
        if not department: return render_template("register_staff.html", error="Select department.", fullname=fullname, department=department)
        if len(password)<6: return render_template("register_staff.html", error="Password min 6 chars.", fullname=fullname, department=department)
        if password!=confirm: return render_template("register_staff.html", error="Passwords do not match.", fullname=fullname, department=department)
        try:
            conn=get_connection(); cur=conn.cursor()
            cur.execute("SELECT id FROM users WHERE username=?", (fullname,))
            if cur.fetchone(): conn.close(); return render_template("register_staff.html", error="Already registered.", fullname=fullname, department=department)
            cur.execute("SELECT id FROM roles WHERE role_name='staff'")
            role=cur.fetchone()
            cur.execute("INSERT INTO users (username,password,role_id) VALUES (?,?,?)", (fullname,password,role[0]))
            conn.commit(); conn.close()
            return render_template("register_staff.html", success=True, registered_user=fullname)
        except Exception as e:
            return render_template("register_staff.html", error=f"Failed: {e}", fullname=fullname, department=department)
    return render_template("register_staff.html")

# ── Registration for admin roles (approval workflow) ─────────────────────────
@app.route("/register/admin_role", methods=["GET","POST"])
def register_admin_role():
    """Registration page for cashier, canteen_manager, vendor, canteen_worker — requires college admin approval."""
    allowed_roles = ["cashier", "canteen_manager", "vendor", "canteen_worker"]
    role = request.args.get("role", "cashier")
    if role not in allowed_roles: role = "cashier"
    conn = get_connection(); cur = conn.cursor()
    cur.execute("SELECT id,name FROM canteens WHERE status='active' ORDER BY id")
    canteens = cur.fetchall()
    conn.close()

    if request.method == "POST":
        role = request.form.get("role", "cashier")
        if role not in allowed_roles: return redirect("/register/admin_role")
        username   = request.form.get("username", "").strip()
        password   = request.form.get("password", "").strip()
        confirm    = request.form.get("confirm_password", "").strip()
        canteen_id = request.form.get("canteen_id", "")
        extra_info = request.form.get("extra_info", "").strip()

        if not username or len(username) < 3:
            return render_template("register_admin_role.html", error="Username must be at least 3 characters.", role=role, canteens=canteens)
        if len(password) < 6:
            return render_template("register_admin_role.html", error="Password must be at least 6 characters.", role=role, canteens=canteens)
        if password != confirm:
            return render_template("register_admin_role.html", error="Passwords do not match.", role=role, canteens=canteens)

        try:
            conn = get_connection(); cur = conn.cursor()
            # Check no existing user with same username
            cur.execute("SELECT id FROM users WHERE username=?", (username,))
            if cur.fetchone():
                conn.close()
                return render_template("register_admin_role.html", error="Username already taken. Choose another.", role=role, canteens=canteens)
            # Check no duplicate pending request
            cur.execute("SELECT id FROM registration_requests WHERE username=? AND status='pending'", (username,))
            if cur.fetchone():
                conn.close()
                return render_template("register_admin_role.html", error="A pending request for this username already exists.", role=role, canteens=canteens)
            # Insert into pending requests
            cur.execute("""INSERT INTO registration_requests (username,password,role,canteen_id,extra_info)
                VALUES (?,?,?,?,?)""",
                (username, password, role, canteen_id or None, extra_info))
            req_id = cur.lastrowid
            # Notify college admin
            cur.execute("INSERT INTO notifications (role,message,type) VALUES (?,?,?)",
                ("college_admin",
                 f"🆕 New {role.replace('_',' ').title()} registration request from '{username}' — awaiting your approval.",
                 "info"))
            conn.commit(); conn.close()
            return render_template("register_admin_role.html", success=True, role=role,
                                   canteens=canteens, username=username)
        except Exception as e:
            return render_template("register_admin_role.html", error=f"Error: {e}", role=role, canteens=canteens)

    return render_template("register_admin_role.html", role=role, canteens=canteens)

# ── College Admin: View & approve/reject registration requests ────────────────
@app.route("/college_admin/registrations")
def ca_registrations():
    if not is_college_admin(): return redirect("/")
    conn = get_connection(); cur = conn.cursor()
    sf = request.args.get("status", "pending")
    if sf != "all":
        cur.execute("""SELECT rr.*,c.name as canteen_name FROM registration_requests rr
            LEFT JOIN canteens c ON rr.canteen_id=c.id
            WHERE rr.status=? ORDER BY rr.created_at DESC""", (sf,))
    else:
        cur.execute("""SELECT rr.*,c.name as canteen_name FROM registration_requests rr
            LEFT JOIN canteens c ON rr.canteen_id=c.id
            ORDER BY rr.created_at DESC""")
    requests_list = cur.fetchall()
    cur.execute("SELECT COUNT(*) as c FROM registration_requests WHERE status='pending'")
    pending_count = cur.fetchone()["c"]
    conn.close()
    return render_template("ca_registrations.html", user=session["user"],
        requests=requests_list, status_filter=sf, pending_count=pending_count)

@app.route("/college_admin/registrations/<int:rid>/approve", methods=["POST"])
def ca_approve_registration(rid):
    if not is_college_admin(): return redirect("/")
    conn = get_connection(); cur = conn.cursor()
    cur.execute("SELECT * FROM registration_requests WHERE id=? AND status='pending'", (rid,))
    req = cur.fetchone()
    if req:
        # Check username not taken in the meantime
        cur.execute("SELECT id FROM users WHERE username=?", (req["username"],))
        if cur.fetchone():
            conn.close()
            return redirect("/college_admin/registrations?error=username_taken")
        # Create the user
        cur.execute("SELECT id FROM roles WHERE role_name=?", (req["role"],))
        role_row = cur.fetchone()
        if role_row:
            cur.execute("INSERT INTO users (username,password,role_id) VALUES (?,?,?)",
                (req["username"], req["password"], role_row["id"]))
            new_uid = cur.lastrowid
            # Add to canteen_staff if applicable
            if req["role"] in ("cashier","canteen_manager","canteen_worker") and req["canteen_id"]:
                salary = 25000 if req["role"]=="canteen_manager" else (10000 if req["role"]=="canteen_worker" else 18000)
                cur.execute("INSERT OR IGNORE INTO canteen_staff (user_id,canteen_id,salary) VALUES (?,?,?)",
                    (new_uid, req["canteen_id"], salary))
            # If canteen_manager, assign as manager of canteen
            if req["role"] == "canteen_manager" and req["canteen_id"]:
                cur.execute("UPDATE canteens SET manager_user_id=? WHERE id=?",
                    (new_uid, req["canteen_id"]))
            # If vendor, create a vendor contract
            if req["role"] == "vendor":
                cur.execute("""INSERT OR IGNORE INTO vendor_contracts
                    (user_id,contract_type,items_supplied,start_date,end_date,status,approved_by)
                    VALUES (?,?,?,DATE('now'),DATE('now','+1 year'),'approved',?)""",
                    (new_uid, 'supply', req["extra_info"] or 'General supplies', session["user"]))
            # Mark request approved
            cur.execute("""UPDATE registration_requests SET status='approved',
                reviewed_by=?,reviewed_at=CURRENT_TIMESTAMP WHERE id=?""",
                (session["user"], rid))
            # Notify the new user
            cur.execute("INSERT INTO notifications (user_id,role,message,type) VALUES (?,?,?,?)",
                (new_uid, req["role"],
                 f"✅ Your {req['role'].replace('_',' ').title()} account '{req['username']}' has been approved! You can now log in.",
                 "success"))
            conn.commit()
            log_audit("APPROVE_REGISTRATION", "registration_requests", rid,
                      f"Approved {req['role']} '{req['username']}'")
    conn.close()
    return redirect("/college_admin/registrations")

@app.route("/college_admin/registrations/<int:rid>/reject", methods=["POST"])
def ca_reject_registration(rid):
    if not is_college_admin(): return redirect("/")
    reason = request.form.get("reason", "Not approved")
    conn = get_connection(); cur = conn.cursor()
    cur.execute("""UPDATE registration_requests SET status='rejected',
        reviewed_by=?,reviewed_at=CURRENT_TIMESTAMP,rejection_reason=? WHERE id=?""",
        (session["user"], reason, rid))
    cur.execute("SELECT username,role FROM registration_requests WHERE id=?", (rid,))
    req = cur.fetchone()
    if req:
        log_audit("REJECT_REGISTRATION","registration_requests",rid,
                  f"Rejected {req['role']} '{req['username']}': {reason}")
    conn.commit(); conn.close()
    return redirect("/college_admin/registrations")


def dashboard():
    if not is_logged_in(): return redirect("/")
    if session.get("role")=="canteen_manager": return redirect("/manager/dashboard")
    if session.get("role")=="cashier":         return redirect("/cashier/dashboard")
    if session.get("role")=="vendor":          return redirect("/vendor/dashboard")
    if session.get("role") in ADMIN_ROLES:     return redirect("/admin/menu_management")
    return render_template("dashboard.html", user=session["user"], role=session["role"])

@app.route("/logout")
def logout():
    session.clear(); return redirect("/")

# ── Notifications API ────────────────────────────
@app.route("/api/notifications")
def get_notifications():
    if not is_logged_in(): return jsonify({"notifications":[]})
    try:
        conn = get_connection(); cur = conn.cursor()
        role = session.get("role")
        uid  = session.get("user_id")
        cur.execute("""SELECT id,message,type,order_id,created_at FROM notifications
            WHERE is_read=0 AND (user_id=? OR (role=? AND user_id IS NULL))
            ORDER BY created_at DESC LIMIT 20""", (uid, role))
        notifs = [dict(r) for r in cur.fetchall()]
        conn.close()
        return jsonify({"notifications": notifs})
    except Exception as e:
        return jsonify({"notifications":[], "error": str(e)})

@app.route("/api/notifications/read", methods=["POST"])
def mark_notifications_read():
    if not is_logged_in(): return jsonify({"ok":False})
    try:
        conn = get_connection(); cur = conn.cursor()
        uid  = session.get("user_id")
        role = session.get("role")
        cur.execute("UPDATE notifications SET is_read=1 WHERE user_id=? OR (role=? AND user_id IS NULL)", (uid, role))
        conn.commit(); conn.close()
        return jsonify({"ok":True})
    except Exception as e:
        return jsonify({"ok":False, "error": str(e)})

@app.route("/api/order_alert/<int:order_id>")
def order_alert(order_id):
    """Called by student page every 30s to get countdown + status"""
    if not is_user(): return jsonify({"error":"Unauthorized"}),401
    try:
        conn = get_connection(); cur = conn.cursor()
        cur.execute("SELECT order_time,status,payment_status,token_number FROM orders WHERE id=? AND user_id=?",
            (order_id, session.get("user_id")))
        row = cur.fetchone(); conn.close()
        if row:
            ot = datetime.strptime(str(row["order_time"])[:19],"%Y-%m-%d %H:%M:%S")
            elapsed   = (datetime.now() - ot).total_seconds()
            limit_sec = ORDER_CANCEL_TIMEOUT * 60
            remaining = max(0, limit_sec - elapsed)
            pct       = max(0, (remaining / limit_sec) * 100)
            return jsonify({
                "status":         row["status"],
                "payment_status": row["payment_status"],
                "token_number":   row["token_number"],
                "remaining_sec":  int(remaining),
                "remaining_min":  round(remaining/60, 1),
                "percent":        round(pct, 1),
                "warning":        remaining <= 60,
                "urgent":         remaining <= 30,
                "cancelled":      row["status"] in ("auto_cancelled","cancelled")
            })
        return jsonify({"error":"Order not found"}),404
    except Exception as e:
        return jsonify({"error":str(e)}),500

@app.route("/api/menu_updates")
def menu_updates():
    try:
        conn = get_connection(); cur = conn.cursor()
        cid = request.args.get("canteen_id")
        if cid and cid != "all":
            cur.execute("SELECT id,item_name,price,description,available,quantity,category,canteen_id FROM menu_items WHERE canteen_id=? ORDER BY category,item_name", (cid,))
        else:
            cur.execute("SELECT id,item_name,price,description,available,quantity,category,canteen_id FROM menu_items ORDER BY category,item_name")
        rows = cur.fetchall(); conn.close()
        return jsonify({"items":[{
            "id":r["id"],"item_name":r["item_name"],"price":float(r["price"]),
            "description":r["description"],"available":bool(r["available"]),
            "quantity":r["quantity"],"category":r["category"],"canteen_id":r["canteen_id"]
        } for r in rows]})
    except Exception as e:
        return jsonify({"items":[],"error":str(e)})

# ═══════════════════════════════════════════════
#  USER / STUDENT / STAFF ROUTES
# ═══════════════════════════════════════════════
@app.route("/user/menu")
def user_menu():
    if not is_user(): return redirect("/")
    conn = get_connection(); cur = conn.cursor()
    # Require canteen selection – default None shows canteen picker, not all items
    selected_cid = request.args.get("canteen_id", None)
    cur.execute("SELECT id,name,location,status FROM canteens WHERE status='active' ORDER BY id")
    canteens = cur.fetchall()
    items = []
    selected_canteen = None
    if selected_cid and selected_cid != "all":
        cur.execute("""SELECT mi.id,mi.item_name,mi.price,mi.description,mi.available,mi.quantity,
            mi.category,mi.canteen_id,c.name as canteen_name
            FROM menu_items mi JOIN canteens c ON mi.canteen_id=c.id
            WHERE mi.canteen_id=? AND mi.available=1 ORDER BY mi.category,mi.item_name""", (selected_cid,))
        items = cur.fetchall()
        for c in canteens:
            if str(c["id"]) == str(selected_cid):
                selected_canteen = c; break
    uid = session.get("user_id"); role = session.get("role","student")
    cur.execute("""SELECT DISTINCT id, canteen_id, title, message, target_type, target_role,
        target_user_id, created_by, status, created_at
        FROM announcements WHERE status='active'
        AND (
            (target_type='role' AND (target_role='all' OR target_role=?))
            OR (target_type='user' AND target_user_id=?)
        )
        ORDER BY created_at DESC LIMIT 10""", (role, uid))
    announcements = cur.fetchall()
    conn.close()
    return render_template("user_menu.html", user=session["user"], menu_items=items,
                           cancel_timeout=ORDER_CANCEL_TIMEOUT, announcements=announcements,
                           canteens=canteens, selected_cid=selected_cid,
                           selected_canteen=selected_canteen)

@app.route("/user/place_order", methods=["POST"])
def place_order():
    if not is_user(): return jsonify({"error":"Not logged in"}),401
    order_items = request.json.get("items",[])
    if not order_items: return jsonify({"error":"No items"}),400
    try:
        conn = get_connection(); cur = conn.cursor()
        ensure_user_id(cur)
        # Determine canteen from first item (all items should be from same canteen)
        cur.execute("SELECT canteen_id FROM menu_items WHERE id=?", (order_items[0]["item_id"],))
        crow = cur.fetchone()
        order_canteen_id = crow["canteen_id"] if crow else None
        token_number = random.randint(1000,9999)
        order_time   = datetime.now()
        total_amount = 0
        for item in order_items:
            cur.execute("SELECT price,quantity,available FROM menu_items WHERE id=?", (item["item_id"],))
            row = cur.fetchone()
            if row:
                if not row["available"]: return jsonify({"error":f"Item not available"}),400
                if row["quantity"] < item["quantity"]: return jsonify({"error":f"Only {row['quantity']} left in stock"}),400
                total_amount += row["price"] * item["quantity"]
        cur.execute("INSERT INTO orders (canteen_id,user_id,token_number,order_time,total_amount,status,payment_status) VALUES (?,?,?,?,?,'pending','unpaid')",
            (order_canteen_id,session["user_id"],token_number,order_time,total_amount))
        order_id = cur.lastrowid
        for item in order_items:
            cur.execute("SELECT price FROM menu_items WHERE id=?", (item["item_id"],))
            row = cur.fetchone()
            if row:
                cur.execute("INSERT INTO order_items (order_id,menu_item_id,quantity,price) VALUES (?,?,?,?)",
                    (order_id,item["item_id"],item["quantity"],row["price"]))
                cur.execute("UPDATE menu_items SET quantity=quantity-?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                    (item["quantity"],item["item_id"]))
        conn.commit()
        cur.execute("""SELECT oi.quantity,mi.item_name,oi.price FROM order_items oi
            JOIN menu_items mi ON oi.menu_item_id=mi.id WHERE oi.order_id=?""", (order_id,))
        details = [dict(r) for r in cur.fetchall()]
        conn.close()
        return jsonify({"success":True,"order_id":order_id,"token_number":token_number,
            "order_time":order_time.strftime("%I:%M %p"),"total_amount":float(total_amount),
            "order_details":details,"cancel_timeout":ORDER_CANCEL_TIMEOUT})
    except Exception as e:
        return jsonify({"error":str(e)}),500

@app.route("/user/feedback", methods=["GET","POST"])
def user_feedback():
    if not is_user(): return redirect("/login/student")
    if request.method=="POST":
        try:
            conn=get_connection(); cur=conn.cursor()
            ensure_user_id(cur)
            cur.execute("INSERT INTO feedback (user_id,rating,comments,feedback_time) VALUES (?,?,?,?)",
                (session["user_id"],request.form.get("rating"),request.form.get("comments"),datetime.now()))
            conn.commit(); conn.close()
            return render_template("feedback.html", user=session["user"], submitted=True)
        except Exception as e:
            return render_template("feedback.html", user=session["user"], error=str(e))
    return render_template("feedback.html", user=session["user"])

@app.route("/user/my_orders")
def my_orders():
    if not is_user(): return redirect("/login/student")
    try:
        conn=get_connection(); cur=conn.cursor()
        ensure_user_id(cur)
        cur.execute("""SELECT o.id,o.token_number,o.order_time,o.total_amount,o.status,
            o.payment_status,o.payment_method,
            GROUP_CONCAT(mi.item_name||' x'||oi.quantity,', ') as items
            FROM orders o
            LEFT JOIN order_items oi ON oi.order_id=o.id
            LEFT JOIN menu_items mi ON oi.menu_item_id=mi.id
            WHERE o.user_id=? GROUP BY o.id ORDER BY o.order_time DESC LIMIT 20""",
            (session["user_id"],))
        orders=cur.fetchall(); conn.close()
        return render_template("my_orders.html", user=session["user"], orders=orders)
    except Exception as e:
        return f"Error: {e}"

@app.route("/user/bill/<int:order_id>")
def student_view_bill(order_id):
    if not is_user(): return redirect("/login/student")
    conn=get_connection(); cur=conn.cursor()
    ensure_user_id(cur)
    cur.execute("SELECT o.*,u.username FROM orders o JOIN users u ON o.user_id=u.id WHERE o.id=? AND o.user_id=?",
        (order_id, session["user_id"]))
    order=cur.fetchone()
    if not order: conn.close(); return redirect("/user/my_orders")
    cur.execute("""SELECT mi.item_name,oi.quantity,oi.price,(oi.quantity*oi.price) as subtotal
        FROM order_items oi JOIN menu_items mi ON oi.menu_item_id=mi.id WHERE oi.order_id=?""", (order_id,))
    items=cur.fetchall(); conn.close()
    return render_template("bill_print.html", order=order, items=items, viewer="student")

# ═══════════════════════════════════════════════
#  CANTEEN MANAGER MODULE
# ═══════════════════════════════════════════════
@app.route("/manager/dashboard")
def manager_dashboard():
    if not is_manager(): return redirect("/")
    conn=get_connection(); cur=conn.cursor()
    cid = session.get("canteen_id")
    cur.execute("SELECT COUNT(*) as c FROM orders WHERE status='pending' AND canteen_id=?", (cid,))
    pending=cur.fetchone()["c"]
    cur.execute("SELECT COUNT(*) as c FROM orders WHERE DATE(order_time)=DATE('now') AND canteen_id=?", (cid,))
    today_ord=cur.fetchone()["c"]
    cur.execute("SELECT COALESCE(SUM(total_amount),0) as r FROM orders WHERE DATE(order_time)=DATE('now') AND payment_status='paid' AND canteen_id=?", (cid,))
    today_rev=cur.fetchone()["r"]
    cur.execute("SELECT COUNT(*) as c FROM inventory WHERE quantity<=low_stock_threshold AND canteen_id=?", (cid,))
    low_stock=cur.fetchone()["c"]
    cur.execute("SELECT COUNT(*) as c FROM menu_items WHERE available=1 AND canteen_id=?", (cid,))
    active_menu=cur.fetchone()["c"]
    cur.execute(f"SELECT COUNT(*) as c FROM orders WHERE status='pending' AND datetime(order_time)<datetime('now','-{ORDER_CANCEL_TIMEOUT} minutes') AND canteen_id=?", (cid,))
    overdue=cur.fetchone()["c"]
    cur.execute("SELECT COUNT(*) as c FROM vendor_requests WHERE status='pending_admin' AND canteen_id=?", (cid,))
    pending_vendors=cur.fetchone()["c"]
    cur.execute("SELECT COUNT(*) as c FROM vendor_requests WHERE status='pending_admin' AND canteen_id=?", (cid,))
    pending_vendor_reqs=cur.fetchone()["c"]
    cur.execute("""SELECT o.id,o.token_number,u.username,o.order_time,o.total_amount,o.status,
        o.payment_status,ROUND((JULIANDAY('now')-JULIANDAY(o.order_time))*24*60,1) as mins_ago
        FROM orders o JOIN users u ON o.user_id=u.id WHERE o.canteen_id=? ORDER BY o.order_time DESC LIMIT 10""", (cid,))
    recent_orders=cur.fetchall()
    cur.execute("SELECT * FROM inventory WHERE quantity<=low_stock_threshold AND canteen_id=? ORDER BY quantity ASC", (cid,))
    low_items=cur.fetchall()
    cur.execute("""SELECT id,message,type,order_id,created_at FROM notifications
        WHERE is_read=0 AND (role='canteen_manager' AND user_id IS NULL)
        ORDER BY created_at DESC LIMIT 10""")
    manager_notifs=cur.fetchall()
    uid=session.get("user_id")
    cur.execute("""SELECT DISTINCT id, canteen_id, title, message, target_type, target_role,
        target_user_id, created_by, status, created_at
        FROM announcements WHERE status='active'
        AND (
            ((canteen_id=? OR canteen_id IS NULL)
             AND target_type='role' AND (target_role='all' OR target_role='canteen_manager'))
            OR (target_type='user' AND target_user_id=?)
        )
        ORDER BY created_at DESC LIMIT 10""", (cid, uid))
    announcements=cur.fetchall()
    cur.execute("""SELECT cs.id,cs.user_id,u.username,r.role_name,cs.days_present,cs.total_working_days,
        COALESCE((SELECT 1 FROM attendance_log al WHERE al.user_id=cs.user_id
                  AND al.work_date=DATE('now','localtime')),0) as marked_today
        FROM canteen_staff cs
        JOIN users u ON cs.user_id=u.id
        JOIN roles r ON u.role_id=r.id
        WHERE cs.status='active' AND cs.canteen_id=?
        ORDER BY r.role_name,u.username""", (cid,))
    staff_list=cur.fetchall()
    cur.execute("SELECT total_working_days FROM attendance_settings WHERE id=1")
    att_settings=cur.fetchone()
    att_total=att_settings["total_working_days"] if att_settings else 0
    # Get canteen name for display
    cur.execute("SELECT name FROM canteens WHERE id=?", (cid,))
    canteen_row=cur.fetchone()
    canteen_name=canteen_row["name"] if canteen_row else "My Canteen"
    conn.close()
    return render_template("manager_dashboard.html", user=session["user"],
        pending_orders=pending, today_orders=today_ord, today_revenue=today_rev,
        low_stock=low_stock, active_menu=active_menu, overdue=overdue,
        pending_vendors=pending_vendors, pending_vendor_reqs=pending_vendor_reqs, recent_orders=recent_orders,
        low_items=low_items, cancel_timeout=ORDER_CANCEL_TIMEOUT,
        manager_notifs=manager_notifs, announcements=announcements,
        staff_list=staff_list, att_total=att_total,
        canteen_name=canteen_name,
        now_date=datetime.now().strftime('%Y-%m-%d'))

# ── Menu (with quantity) ─────────────────────────
@app.route("/manager/menu")
def manager_menu():
    if not is_manager(): return redirect("/")
    conn=get_connection(); cur=conn.cursor()
    cid=session.get("canteen_id")
    cur.execute("SELECT * FROM menu_items WHERE canteen_id=? ORDER BY category,item_name", (cid,))
    items=cur.fetchall(); conn.close()
    return render_template("manager_menu.html", user=session["user"], menu_items=items)

@app.route("/manager/menu/add", methods=["POST"])
def manager_add_item():
    if not is_manager(): return redirect("/")
    conn=get_connection(); cur=conn.cursor()
    cid = session.get("canteen_id")
    item_name = request.form.get("item_name","").strip()
    # Check for duplicate item in same canteen
    cur.execute("SELECT id FROM menu_items WHERE canteen_id=? AND item_name=?", (cid, item_name))
    if cur.fetchone():
        conn.close()
        cur2 = conn
        conn2=get_connection(); cur2=conn2.cursor()
        cur2.execute("SELECT * FROM menu_items WHERE canteen_id=? ORDER BY category,item_name", (cid,))
        items=cur2.fetchall(); conn2.close()
        return render_template("manager_menu.html", user=session["user"], menu_items=items,
                               error=f'Item "{item_name}" already exists in this canteen. Edit the existing item instead.')
    cur.execute("INSERT INTO menu_items (canteen_id,item_name,price,description,available,quantity,category) VALUES (?,?,?,?,1,?,?)",
        (cid, item_name, float(request.form.get("price",0)),
         request.form.get("description",""), int(request.form.get("quantity",0)),
         request.form.get("category","General")))
    conn.commit(); conn.close(); return redirect("/manager/menu")

@app.route("/manager/menu/toggle/<int:item_id>")
def manager_toggle_item(item_id):
    if not is_manager(): return redirect("/")
    conn=get_connection(); cur=conn.cursor()
    cur.execute("UPDATE menu_items SET available=CASE WHEN available=1 THEN 0 ELSE 1 END,updated_at=CURRENT_TIMESTAMP WHERE id=?", (item_id,))
    conn.commit(); conn.close(); return redirect("/manager/menu")

@app.route("/manager/menu/delete/<int:item_id>")
def manager_delete_item(item_id):
    if not is_manager(): return redirect("/")
    conn=get_connection(); cur=conn.cursor()
    cur.execute("UPDATE menu_items SET available=0,quantity=0,updated_at=CURRENT_TIMESTAMP WHERE id=?", (item_id,))
    conn.commit(); conn.close(); return redirect("/manager/menu")

@app.route("/manager/menu/edit/<int:item_id>", methods=["POST"])
def manager_edit_item(item_id):
    if not is_manager(): return redirect("/")
    conn=get_connection(); cur=conn.cursor()
    cur.execute("""UPDATE menu_items SET item_name=?,price=?,description=?,category=?,
                   quantity=?,updated_at=CURRENT_TIMESTAMP WHERE id=?""",
        (request.form.get("item_name"), float(request.form.get("price",0)),
         request.form.get("description",""), request.form.get("category","General"),
         int(request.form.get("quantity",0)), item_id))
    conn.commit(); conn.close(); return redirect("/manager/menu")

# ── Orders ──────────────────────────────────────
@app.route("/manager/orders")
def manager_orders():
    if not is_manager(): return redirect("/")
    sf=request.args.get("status","all")
    cid=session.get("canteen_id")
    conn=get_connection(); cur=conn.cursor()
    q="""SELECT o.id,o.token_number,u.username,o.order_time,o.total_amount,o.status,
         o.payment_status,o.payment_method,o.paid_by_cashier,o.cancel_reason,
         ROUND((JULIANDAY('now')-JULIANDAY(o.order_time))*24*60,1) as mins_ago
         FROM orders o JOIN users u ON o.user_id=u.id WHERE o.canteen_id=?"""
    if sf!="all": cur.execute(q+" AND o.status=? ORDER BY o.order_time DESC LIMIT 100",(cid,sf,))
    else: cur.execute(q+" ORDER BY o.order_time DESC LIMIT 100",(cid,))
    orders=cur.fetchall(); conn.close()
    return render_template("manager_orders.html", user=session["user"], orders=orders,
        status_filter=sf, cancel_timeout=ORDER_CANCEL_TIMEOUT)

@app.route("/manager/orders/<int:order_id>/items")
def manager_order_items(order_id):
    if not is_manager(): return jsonify({"error":"Unauthorized"}),401
    conn=get_connection(); cur=conn.cursor()
    cur.execute("""SELECT mi.item_name,oi.quantity,oi.price,(oi.quantity*oi.price) as subtotal
        FROM order_items oi JOIN menu_items mi ON oi.menu_item_id=mi.id WHERE oi.order_id=?""", (order_id,))
    items=[dict(r) for r in cur.fetchall()]
    cur.execute("SELECT o.*,u.username FROM orders o JOIN users u ON o.user_id=u.id WHERE o.id=?", (order_id,))
    order=dict(cur.fetchone()); conn.close()
    return jsonify({"items":items,"order":order})

@app.route("/manager/orders/<int:order_id>/complete", methods=["POST"])
def manager_complete_order(order_id):
    if not is_manager(): return redirect("/")
    conn=get_connection(); cur=conn.cursor()
    cur.execute("UPDATE orders SET status='completed',updated_at=CURRENT_TIMESTAMP WHERE id=?", (order_id,))
    conn.commit(); conn.close(); return redirect(request.referrer or "/manager/orders")

@app.route("/manager/orders/<int:order_id>/cancel", methods=["POST"])
def manager_cancel_order(order_id):
    if not is_manager(): return redirect("/")
    reason=request.form.get("reason","Cancelled by manager")
    conn=get_connection(); cur=conn.cursor()
    cur.execute("SELECT user_id,token_number FROM orders WHERE id=?", (order_id,))
    o=cur.fetchone()
    cur.execute("UPDATE orders SET status='cancelled',cancel_reason=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
        (reason,order_id))
    if o:
        cur.execute("INSERT INTO notifications (user_id,role,message,type,order_id) VALUES (?,?,?,?,?)",
            (o["user_id"],"student",f"❌ Your order #{o['token_number']} was cancelled: {reason}","urgent",order_id))
    conn.commit(); conn.close(); return redirect(request.referrer or "/manager/orders")

@app.route("/manager/orders/auto_cancel", methods=["POST"])
def manager_auto_cancel():
    if not is_manager(): return jsonify({"error":"Unauthorized"}),401
    conn=get_connection(); cur=conn.cursor()
    cur.execute(f"""SELECT id,user_id,token_number FROM orders WHERE status='pending'
        AND datetime(order_time)<datetime('now','-{ORDER_CANCEL_TIMEOUT} minutes')""")
    overdue=cur.fetchall()
    for o in overdue:
        cur.execute(f"""UPDATE orders SET status='auto_cancelled',
            cancel_reason='Not collected within {ORDER_CANCEL_TIMEOUT} minutes',
            updated_at=CURRENT_TIMESTAMP WHERE id=?""", (o["id"],))
        cur.execute("INSERT INTO notifications (user_id,role,message,type,order_id) VALUES (?,?,?,?,?)",
            (o["user_id"],"student",f"⚠️ Order #{o['token_number']} auto-cancelled (not collected).","urgent",o["id"]))
        cur.execute("INSERT INTO notifications (user_id,role,message,type,order_id) VALUES (?,?,?,?,?)",
            (None,"canteen_manager",f"🗑️ Order #{o['token_number']} auto-cancelled.","warning",o["id"]))
    cancelled=len(overdue); conn.commit(); conn.close()
    return jsonify({"success":True,"cancelled":cancelled,
        "message":f"{cancelled} order(s) auto-cancelled after {ORDER_CANCEL_TIMEOUT} minutes"})

@app.route("/manager/orders/<int:order_id>/bill")
def manager_print_bill(order_id):
    if not is_manager(): return redirect("/")
    conn=get_connection(); cur=conn.cursor()
    cur.execute("SELECT o.*,u.username FROM orders o JOIN users u ON o.user_id=u.id WHERE o.id=?", (order_id,))
    order=cur.fetchone()
    cur.execute("""SELECT mi.item_name,oi.quantity,oi.price,(oi.quantity*oi.price) as subtotal
        FROM order_items oi JOIN menu_items mi ON oi.menu_item_id=mi.id WHERE oi.order_id=?""", (order_id,))
    items=cur.fetchall(); conn.close()
    return render_template("bill_print.html", order=order, items=items, viewer="manager")

# ── Inventory ────────────────────────────────────
@app.route("/manager/inventory")
def manager_inventory():
    if not is_manager(): return redirect("/")
    conn=get_connection(); cur=conn.cursor()
    cid=session.get("canteen_id")
    cur.execute("SELECT * FROM inventory WHERE canteen_id=? ORDER BY CASE WHEN quantity<=low_stock_threshold THEN 0 ELSE 1 END,item_name", (cid,))
    inventory=cur.fetchall(); conn.close()
    return render_template("manager_inventory.html", user=session["user"], inventory=inventory)

@app.route("/manager/inventory/add", methods=["POST"])
def manager_add_inventory():
    if not is_manager(): return redirect("/")
    conn=get_connection(); cur=conn.cursor()
    cur.execute("INSERT OR IGNORE INTO inventory (canteen_id,item_name,quantity,unit,low_stock_threshold) VALUES (?,?,?,?,?)",
        (session.get("canteen_id"), request.form.get("item_name"),int(request.form.get("quantity",0)),
         request.form.get("unit","pcs"),int(request.form.get("threshold",10))))
    conn.commit(); conn.close(); return redirect("/manager/inventory")

@app.route("/manager/inventory/update/<int:item_id>", methods=["POST"])
def manager_update_inventory(item_id):
    if not is_manager(): return redirect("/")
    conn=get_connection(); cur=conn.cursor()
    cur.execute("UPDATE inventory SET quantity=?,low_stock_threshold=?,last_updated=CURRENT_TIMESTAMP WHERE id=?",
        (int(request.form.get("quantity",0)),int(request.form.get("threshold",10)),item_id))
    conn.commit(); conn.close(); return redirect("/manager/inventory")

@app.route("/manager/inventory/delete/<int:item_id>")
def manager_delete_inventory(item_id):
    if not is_manager(): return redirect("/")
    conn=get_connection(); cur=conn.cursor()
    cur.execute("DELETE FROM inventory WHERE id=?", (item_id,))
    conn.commit(); conn.close(); return redirect("/manager/inventory")

# ── VENDOR PAGE (Manager) ────────────────────────
@app.route("/manager/vendors")
def manager_vendors():
    if not is_manager(): return redirect("/")
    sf=request.args.get("status","all")
    cid=session.get("canteen_id")
    conn=get_connection(); cur=conn.cursor()
    if sf!="all":
        cur.execute("SELECT * FROM vendor_requests WHERE canteen_id=? AND status=? ORDER BY requested_at DESC", (cid,sf,))
    else:
        cur.execute("SELECT * FROM vendor_requests WHERE canteen_id=? ORDER BY requested_at DESC", (cid,))
    requests=cur.fetchall()
    cur.execute("SELECT COUNT(*) as c FROM vendor_requests WHERE canteen_id=? AND status='pending_admin'", (cid,)); pending_count=cur.fetchone()["c"]
    cur.execute("SELECT COUNT(*) as c FROM vendor_requests WHERE canteen_id=? AND status='admin_approved'", (cid,)); approved_count=cur.fetchone()["c"]
    cur.execute("SELECT COUNT(*) as c FROM vendor_requests WHERE canteen_id=? AND status='fulfilled'", (cid,)); fulfilled_count=cur.fetchone()["c"]
    cur.execute("SELECT COALESCE(SUM(estimated_cost*quantity_requested),0) as t FROM vendor_requests WHERE canteen_id=? AND status='fulfilled'", (cid,))
    total_cost=cur.fetchone()["t"]; conn.close()
    return render_template("manager_vendors.html", user=session["user"],
        requests=requests, status_filter=sf, pending_count=pending_count,
        approved_count=approved_count, fulfilled_count=fulfilled_count, total_cost=total_cost)

@app.route("/manager/vendors/add", methods=["POST"])
def manager_add_vendor_request():
    if not is_manager(): return redirect("/")
    conn=get_connection(); cur=conn.cursor()
    iname = request.form.get("item_name","")
    qty   = int(request.form.get("quantity",0))
    unit  = request.form.get("unit","pcs")
    cur.execute(
        "INSERT INTO vendor_requests (canteen_id,item_name,quantity_requested,unit,estimated_cost,vendor_name,notes,requested_by,status) VALUES (?,?,?,?,?,?,?,?,?)",
        (session.get("canteen_id"), iname, qty, unit,
         float(request.form.get("estimated_cost",0)),
         request.form.get("vendor_name",""), request.form.get("notes",""),
         "manager", "pending_admin"))
    # Notify college admin
    cur.execute("INSERT INTO notifications (role,message,type) VALUES (?,?,?)",
        ("college_admin",
         f"📦 Vendor request from {session['user']}: {iname} x{qty} {unit} — awaiting approval",
         "info"))
    conn.commit(); conn.close(); return redirect("/manager/vendors")

@app.route("/manager/vendors/<int:req_id>/delete", methods=["POST"])
def manager_delete_vendor(req_id):
    if not is_manager(): return redirect("/")
    conn=get_connection(); cur=conn.cursor()
    cur.execute("DELETE FROM vendor_requests WHERE id=? AND status IN ('pending_admin','rejected_admin')", (req_id,))
    conn.commit(); conn.close(); return redirect("/manager/vendors")

# ── Reports (with vendor sales) ──────────────────
@app.route("/manager/reports")
def manager_reports():
    if not is_manager(): return redirect("/")
    cid=session.get("canteen_id")
    conn=get_connection(); cur=conn.cursor()
    cur.execute("""SELECT COUNT(*) as total,COALESCE(SUM(total_amount),0) as revenue,
        SUM(CASE WHEN status='completed' THEN 1 ELSE 0 END) as completed,
        SUM(CASE WHEN status='pending' THEN 1 ELSE 0 END) as pending,
        SUM(CASE WHEN status IN ('cancelled','auto_cancelled') THEN 1 ELSE 0 END) as cancelled,
        SUM(CASE WHEN payment_status='paid' THEN total_amount ELSE 0 END) as paid_revenue
        FROM orders WHERE DATE(order_time)=DATE('now') AND canteen_id=?""", (cid,))
    today=cur.fetchone()
    cur.execute("""SELECT mi.item_name,SUM(oi.quantity) as total_qty,SUM(oi.quantity*oi.price) as revenue
        FROM order_items oi JOIN menu_items mi ON oi.menu_item_id=mi.id
        JOIN orders o ON oi.order_id=o.id WHERE DATE(o.order_time)=DATE('now') AND o.status='completed' AND o.canteen_id=?
        GROUP BY mi.item_name ORDER BY total_qty DESC LIMIT 5""", (cid,))
    top_items=cur.fetchall()
    cur.execute("""SELECT DATE(order_time) as day,COALESCE(SUM(total_amount),0) as revenue,COUNT(*) as orders
        FROM orders WHERE order_time>=DATE('now','-7 days') AND status='completed' AND canteen_id=?
        GROUP BY DATE(order_time) ORDER BY day""", (cid,))
    weekly=cur.fetchall()
    cur.execute("SELECT * FROM inventory WHERE canteen_id=? ORDER BY quantity ASC", (cid,))
    inventory=cur.fetchall()
    cur.execute("""SELECT f.rating,f.comments,u.username,f.feedback_time
        FROM feedback f JOIN users u ON f.user_id=u.id WHERE f.canteen_id=? ORDER BY f.feedback_time DESC LIMIT 5""", (cid,))
    feedbacks=cur.fetchall()
    cur.execute("""SELECT item_name,quantity_requested,unit,estimated_cost,vendor_name,
        status,requested_by,requested_at,fulfilled_at
        FROM vendor_requests WHERE canteen_id=? ORDER BY requested_at DESC LIMIT 30""", (cid,))
    vendor_orders=cur.fetchall()
    cur.execute("SELECT COUNT(*) as c,COALESCE(SUM(estimated_cost*quantity_requested),0) as t FROM vendor_requests WHERE canteen_id=? AND status='fulfilled'", (cid,))
    vendor_summary=cur.fetchone()
    cur.execute("SELECT name FROM canteens WHERE id=?", (cid,))
    crow=cur.fetchone(); canteen_name=crow["name"] if crow else "My Canteen"
    conn.close()
    return render_template("manager_reports.html", user=session["user"],
        today=today, top_items=top_items, weekly=weekly, inventory=inventory,
        feedbacks=feedbacks, vendor_orders=vendor_orders, vendor_summary=vendor_summary,
        canteen_name=canteen_name)

@app.route("/manager/feedback")
def manager_feedback():
    if not is_manager(): return redirect("/")
    cid=session.get("canteen_id")
    conn=get_connection(); cur=conn.cursor()
    cur.execute("""SELECT f.id,f.rating,f.comments,u.username,f.feedback_time
        FROM feedback f JOIN users u ON f.user_id=u.id WHERE f.canteen_id=? ORDER BY f.feedback_time DESC""", (cid,))
    feedbacks=cur.fetchall()
    cur.execute("SELECT ROUND(AVG(rating),1) as avg FROM feedback WHERE canteen_id=?", (cid,))
    avg_rating=cur.fetchone()["avg"] or 0; conn.close()
    return render_template("manager_feedback.html", user=session["user"], feedbacks=feedbacks, avg_rating=avg_rating)

# ═══════════════════════════════════════════════
#  VENDOR MODULE (separate login)
# ═══════════════════════════════════════════════
@app.route("/vendor/dashboard")
def vendor_dashboard():
    if not is_vendor(): return redirect("/")
    conn=get_connection(); cur=conn.cursor()
    # Vendor sees only admin-approved requests (ready for them to act on)
    cur.execute("SELECT COUNT(*) as c FROM vendor_requests WHERE status='admin_approved'"); approved=cur.fetchone()["c"]
    cur.execute("SELECT COUNT(*) as c FROM vendor_requests WHERE status='vendor_delivering'"); delivering=cur.fetchone()["c"]
    cur.execute("SELECT COUNT(*) as c FROM vendor_requests WHERE status='fulfilled'"); fulfilled=cur.fetchone()["c"]
    cur.execute("SELECT COALESCE(SUM(payment_amount),0) as t FROM vendor_requests WHERE status='fulfilled'")
    total_val=cur.fetchone()["t"]
    cur.execute("""SELECT vr.*,c.name as canteen_name FROM vendor_requests vr
        LEFT JOIN canteens c ON vr.canteen_id=c.id
        WHERE vr.status IN ('admin_approved','vendor_delivering','fulfilled')
        ORDER BY vr.requested_at DESC LIMIT 10""")
    recent=cur.fetchall()
    uid = session.get("user_id")
    cur.execute("""SELECT DISTINCT id, canteen_id, title, message, target_type, target_role,
        target_user_id, created_by, status, created_at
        FROM announcements WHERE status='active'
        AND (
            (target_type='role' AND (target_role='all' OR target_role='vendor'))
            OR (target_type='user' AND target_user_id=?)
        )
        ORDER BY created_at DESC LIMIT 10""", (uid,))
    vendor_announcements = cur.fetchall()
    conn.close()
    return render_template("vendor_dashboard.html", user=session["user"], announcements=vendor_announcements,
        approved=approved, delivering=delivering, fulfilled=fulfilled, total_val=total_val, recent=recent)

@app.route("/vendor/requests")
def vendor_requests():
    if not is_vendor(): return redirect("/")
    sf=request.args.get("status","all")
    conn=get_connection(); cur=conn.cursor()
    if sf!="all":
        cur.execute("""SELECT vr.*,c.name as canteen_name FROM vendor_requests vr
            LEFT JOIN canteens c ON vr.canteen_id=c.id
            WHERE vr.status=? ORDER BY vr.requested_at DESC""", (sf,))
    else:
        cur.execute("""SELECT vr.*,c.name as canteen_name FROM vendor_requests vr
            LEFT JOIN canteens c ON vr.canteen_id=c.id
            WHERE vr.status IN ('admin_approved','vendor_delivering','fulfilled')
            ORDER BY vr.requested_at DESC""")
    reqs=cur.fetchall(); conn.close()
    return render_template("vendor_requests.html", user=session["user"], requests=reqs, status_filter=sf)

@app.route("/vendor/supply/<int:req_id>/accept_deliver", methods=["POST"])
def vendor_accept_deliver(req_id):
    """Vendor accepts to deliver an admin-approved request."""
    if not is_vendor(): return redirect("/")
    conn=get_connection(); cur=conn.cursor()
    cur.execute("SELECT * FROM vendor_requests WHERE id=? AND status='admin_approved'", (req_id,))
    req=cur.fetchone()
    if req:
        cur.execute("UPDATE vendor_requests SET status='vendor_delivering',vendor_name=? WHERE id=?",
            (session["user"], req_id))
        # Notify canteen manager
        cur.execute("INSERT INTO notifications (role,message,type) VALUES (?,?,?)",
            ("canteen_manager", f"🚚 Vendor {session['user']} accepted delivery for: {req['item_name']}", "info"))
        conn.commit()
    conn.close(); return redirect("/vendor/requests")

@app.route("/vendor/supply/<int:req_id>/mark_delivered", methods=["POST"])
def vendor_mark_delivered(req_id):
    """Vendor marks item delivered and submits payment details."""
    if not is_vendor(): return redirect("/")
    conn=get_connection(); cur=conn.cursor()
    cur.execute("SELECT * FROM vendor_requests WHERE id=? AND status IN ('admin_approved','vendor_delivering')", (req_id,))
    req=cur.fetchone()
    if req:
        payment_amount  = float(request.form.get("payment_amount", req["estimated_cost"] or 0))
        payment_method  = request.form.get("payment_method","cash")
        # Update inventory for the canteen
        cur.execute("UPDATE inventory SET quantity=quantity+?,last_updated=CURRENT_TIMESTAMP WHERE canteen_id=? AND item_name=?",
            (req["quantity_requested"], req["canteen_id"], req["item_name"]))
        cur.execute("""UPDATE vendor_requests SET status='fulfilled',fulfilled_at=CURRENT_TIMESTAMP,
            vendor_name=?,payment_amount=?,payment_method=?,payment_at=CURRENT_TIMESTAMP,payment_by=?
            WHERE id=?""",
            (session["user"], payment_amount, payment_method, session["user"], req_id))
        # Notify admin and manager about fulfillment
        cur.execute("INSERT INTO notifications (role,message,type) VALUES (?,?,?)",
            ("college_admin", f"✅ Request fulfilled by {session['user']}: {req['item_name']} x{req['quantity_requested']}. Payment: ₹{payment_amount} via {payment_method}", "success"))
        cur.execute("INSERT INTO notifications (role,message,type) VALUES (?,?,?)",
            ("canteen_manager", f"📦 {req['item_name']} x{req['quantity_requested']} delivered & inventory updated. Payment: ₹{payment_amount}", "success"))
        conn.commit()
    conn.close(); return redirect("/vendor/requests")

# ═══════════════════════════════════════════════
#  CASHIER MODULE
# ═══════════════════════════════════════════════
@app.route("/cashier/dashboard")
def cashier_dashboard():
    if not is_cashier(): return redirect("/")
    cid=session.get("canteen_id")
    conn=get_connection(); cur=conn.cursor()
    cur.execute("""SELECT o.id,o.token_number,u.username,o.order_time,o.total_amount,
        o.status,o.payment_status,o.payment_method,o.paid_by_cashier
        FROM orders o JOIN users u ON o.user_id=u.id
        WHERE o.canteen_id=? AND o.payment_status='unpaid' AND o.status NOT IN ('cancelled','auto_cancelled')
        ORDER BY o.order_time DESC""", (cid,))
    unpaid_orders=cur.fetchall()
    cur.execute("""SELECT COUNT(*) as c,COALESCE(SUM(total_amount),0) as r
        FROM orders WHERE canteen_id=? AND payment_status='paid' AND DATE(payment_time)=DATE('now')""", (cid,))
    today=cur.fetchone()
    uid=session.get("user_id")
    cur.execute("""SELECT DISTINCT id, canteen_id, title, message, target_type, target_role,
        target_user_id, created_by, status, created_at
        FROM announcements WHERE status='active'
        AND (
            ((canteen_id=? OR canteen_id IS NULL)
             AND target_type='role' AND (target_role='all' OR target_role='cashier'))
            OR (target_type='user' AND target_user_id=?)
        )
        ORDER BY created_at DESC LIMIT 10""", (cid, uid))
    announcements=cur.fetchall()
    cur.execute("SELECT days_present,total_working_days FROM canteen_staff WHERE user_id=?", (uid,))
    my_att=cur.fetchone()
    cur.execute("SELECT 1 FROM attendance_log WHERE user_id=? AND work_date=DATE('now','localtime')", (uid,))
    marked_today=cur.fetchone() is not None
    conn.close()
    return render_template("cashier_dashboard.html", user=session["user"],
        unpaid_orders=unpaid_orders, today_collected=today["c"], today_revenue=today["r"],
        announcements=announcements, my_att=my_att, marked_today=marked_today,
        now_date=datetime.now().strftime('%Y-%m-%d'))

@app.route("/cashier/order/<int:order_id>/pay", methods=["POST"])
def cashier_pay_order(order_id):
    if not is_cashier(): return redirect("/")
    method=request.form.get("method","cash")
    conn=get_connection(); cur=conn.cursor()
    cur.execute("SELECT user_id,token_number FROM orders WHERE id=?", (order_id,))
    o=cur.fetchone()
    cur.execute("""UPDATE orders SET payment_status='paid',payment_method=?,
        payment_time=CURRENT_TIMESTAMP,paid_by_cashier=?,updated_at=CURRENT_TIMESTAMP WHERE id=?""",
        (method,session["user"],order_id))
    if o:
        cur.execute("INSERT INTO notifications (user_id,role,message,type,order_id) VALUES (?,?,?,?,?)",
            (o["user_id"],"student",f"✅ Payment received for Order #{o['token_number']} via {method.upper()}","success",order_id))
    conn.commit(); conn.close(); return redirect("/cashier/dashboard")

@app.route("/cashier/order/<int:order_id>/bill")
def cashier_print_bill(order_id):
    if not is_cashier(): return redirect("/")
    conn=get_connection(); cur=conn.cursor()
    cur.execute("SELECT o.*,u.username FROM orders o JOIN users u ON o.user_id=u.id WHERE o.id=?", (order_id,))
    order=cur.fetchone()
    cur.execute("""SELECT mi.item_name,oi.quantity,oi.price,(oi.quantity*oi.price) as subtotal
        FROM order_items oi JOIN menu_items mi ON oi.menu_item_id=mi.id WHERE oi.order_id=?""", (order_id,))
    items=cur.fetchall(); conn.close()
    return render_template("bill_print.html", order=order, items=items, viewer="cashier")

@app.route("/cashier/history")
def cashier_history():
    if not is_cashier(): return redirect("/")
    cid=session.get("canteen_id")
    conn=get_connection(); cur=conn.cursor()
    cur.execute("SELECT name FROM canteens WHERE id=?", (cid,))
    canteen_row=cur.fetchone()
    canteen_name=canteen_row["name"] if canteen_row else "Your Canteen"
    cur.execute("""SELECT o.id,o.token_number,
        COALESCE(o.customer_name, u.username) as username,
        o.order_time,o.total_amount,
        o.payment_status,o.payment_method,o.paid_by_cashier,o.payment_time,
        COALESCE(o.is_offline,0) as is_offline
        FROM orders o LEFT JOIN users u ON o.user_id=u.id
        WHERE o.canteen_id=? AND o.payment_status='paid' ORDER BY o.payment_time DESC LIMIT 100""", (cid,))
    orders=cur.fetchall(); conn.close()
    return render_template("cashier_history.html", user=session["user"], orders=orders, canteen_name=canteen_name)

@app.route("/cashier/offline_order", methods=["GET","POST"])
def cashier_offline_order():
    if not is_cashier(): return redirect("/")
    cid=session.get("canteen_id")
    conn=get_connection(); cur=conn.cursor()
    if request.method=="POST":
        customer_name=request.form.get("customer_name","Walk-in Customer").strip() or "Walk-in Customer"
        payment_method=request.form.get("payment_method","cash")
        item_ids=request.form.getlist("item_id[]")
        quantities=request.form.getlist("quantity[]")
        # Build order items
        order_items=[]
        total=0.0
        for iid,qty in zip(item_ids,quantities):
            try:
                qty=int(qty)
                if qty<=0: continue
            except: continue
            cur.execute("SELECT id,price,item_name FROM menu_items WHERE id=? AND canteen_id=? AND available=1",(iid,cid))
            mi=cur.fetchone()
            if not mi: continue
            order_items.append({"id":mi["id"],"price":mi["price"],"name":mi["item_name"],"qty":qty})
            total+=mi["price"]*qty
        if not order_items:
            cur.execute("SELECT id,item_name,price,category FROM menu_items WHERE canteen_id=? AND available=1 ORDER BY category,item_name",(cid,))
            menu=cur.fetchall(); conn.close()
            return render_template("cashier_offline_order.html",user=session["user"],menu=menu,error="Please select at least one item.")
        # Generate token
        cur.execute("SELECT MAX(token_number) FROM orders WHERE canteen_id=? AND DATE(order_time)=DATE('now','localtime')",(cid,))
        r=cur.fetchone(); last_token=r[0] if r and r[0] else 0
        token=last_token+1
        # Find or use a system "offline" user_id (the cashier's own user id as placeholder)
        cashier_user_id=session.get("user_id")
        cur.execute("""INSERT INTO orders (canteen_id,user_id,token_number,order_time,total_amount,
            status,payment_status,payment_method,payment_time,paid_by_cashier,is_offline,customer_name)
            VALUES (?,?,?,CURRENT_TIMESTAMP,?,'completed','paid',?,CURRENT_TIMESTAMP,?,1,?)""",
            (cid,cashier_user_id,token,total,payment_method,session["user"],customer_name))
        order_id=cur.lastrowid
        for oi in order_items:
            cur.execute("INSERT INTO order_items (order_id,menu_item_id,quantity,price) VALUES (?,?,?,?)",
                (order_id,oi["id"],oi["qty"],oi["price"]))
        conn.commit(); conn.close()
        return redirect(f"/cashier/offline_bill/{order_id}")
    cur.execute("SELECT id,item_name,price,category FROM menu_items WHERE canteen_id=? AND available=1 ORDER BY category,item_name",(cid,))
    menu=cur.fetchall(); conn.close()
    return render_template("cashier_offline_order.html",user=session["user"],menu=menu,error=None)

@app.route("/cashier/offline_bill/<int:order_id>")
def cashier_offline_bill(order_id):
    if not is_cashier(): return redirect("/")
    conn=get_connection(); cur=conn.cursor()
    cur.execute("SELECT o.*,o.customer_name as username FROM orders o WHERE o.id=?",(order_id,))
    order=cur.fetchone()
    cur.execute("""SELECT mi.item_name,oi.quantity,oi.price,(oi.quantity*oi.price) as subtotal
        FROM order_items oi JOIN menu_items mi ON oi.menu_item_id=mi.id WHERE oi.order_id=?""",(order_id,))
    items=cur.fetchall(); conn.close()
    return render_template("bill_print.html",order=order,items=items,viewer="cashier")

# ═══════════════════════════════════════════════
#  ADMIN ROUTES
# ═══════════════════════════════════════════════
@app.route("/admin/menu_management")
def admin_menu_management():
    if not is_admin(): return redirect("/")
    conn=get_connection(); cur=conn.cursor()
    cur.execute("SELECT id,item_name,price,description,available FROM menu_items ORDER BY item_name")
    items=cur.fetchall(); conn.close()
    return render_template("admin_menu.html", user=session["user"], menu_items=items)

@app.route("/admin/add_item", methods=["POST"])
def admin_add_item():
    if not is_admin(): return redirect("/")
    conn=get_connection(); cur=conn.cursor()
    cur.execute("INSERT INTO menu_items (item_name,price,description,available) VALUES (?,?,?,1)",
        (request.form.get("item_name"),request.form.get("price"),request.form.get("description")))
    conn.commit(); conn.close(); return redirect("/admin/menu_management")

@app.route("/admin/toggle_item/<int:item_id>")
def admin_toggle_item(item_id):
    if not is_admin(): return redirect("/")
    conn=get_connection(); cur=conn.cursor()
    cur.execute("UPDATE menu_items SET available=CASE WHEN available=1 THEN 0 ELSE 1 END WHERE id=?", (item_id,))
    conn.commit(); conn.close(); return redirect("/admin/menu_management")

@app.route("/admin/delete_item/<int:item_id>")
def admin_delete_item(item_id):
    if not is_admin(): return redirect("/")
    conn=get_connection(); cur=conn.cursor()
    cur.execute("DELETE FROM menu_items WHERE id=?", (item_id,))
    conn.commit(); conn.close(); return redirect("/admin/menu_management")

@app.route("/admin/orders")
def admin_orders():
    if not is_admin(): return redirect("/")
    conn=get_connection(); cur=conn.cursor()
    cur.execute("""SELECT o.id,o.token_number,
        COALESCE(o.customer_name, u.username) as username,
        o.order_time,o.total_amount,o.status,
        COALESCE(o.is_offline,0) as is_offline,
        o.payment_status, o.payment_method
        FROM orders o LEFT JOIN users u ON o.user_id=u.id
        ORDER BY o.order_time DESC LIMIT 100""")
    orders=cur.fetchall(); conn.close()
    return render_template("admin_orders.html", user=session["user"], orders=orders)

@app.route("/admin/update_order_status/<int:order_id>/<status>")
def admin_update_order_status(order_id, status):
    if not is_admin(): return redirect("/")
    conn=get_connection(); cur=conn.cursor()
    cur.execute("UPDATE orders SET status=? WHERE id=?", (status,order_id))
    conn.commit(); conn.close(); return redirect("/admin/orders")


# ═══════════════════════════════════════════════
#  COLLEGE ADMIN (Admin 1) MODULE
# ═══════════════════════════════════════════════

def log_audit(action, entity, entity_id, details=""):
    try:
        conn = get_connection(); cur = conn.cursor()
        cur.execute("INSERT INTO admin_audit_log (action,entity,entity_id,performed_by,details) VALUES (?,?,?,?,?)",
                    (action, entity, entity_id, session.get("user","system"), details))
        conn.commit(); conn.close()
    except: pass

def ca_notify_role(role, message, ntype="info"):
    try:
        conn = get_connection(); cur = conn.cursor()
        cur.execute("INSERT INTO notifications (role,message,type) VALUES (?,?,?)", (role, message, ntype))
        conn.commit(); conn.close()
    except: pass

# ─── Dashboard ───────────────────────────────────
@app.route("/college_admin/dashboard")
def ca_dashboard():
    if not is_college_admin(): return redirect("/")
    conn = get_connection(); cur = conn.cursor()
    cur.execute("SELECT COUNT(*) as c, COALESCE(SUM(total_amount),0) as r FROM orders WHERE payment_status='paid' AND DATE(order_time)=DATE('now')")
    today = cur.fetchone()
    cur.execute("SELECT COUNT(*) as c FROM orders WHERE DATE(order_time)=DATE('now')")
    today_orders = cur.fetchone()["c"]
    cur.execute("SELECT COUNT(*) as c FROM orders WHERE status='pending'")
    pending_orders = cur.fetchone()["c"]
    cur.execute("SELECT COUNT(*) as c FROM vendor_contracts WHERE status='pending'")
    pending_vendors = cur.fetchone()["c"]
    cur.execute("SELECT COUNT(*) as c FROM vendor_requests WHERE status='pending_admin'")
    pending_vendor_reqs = cur.fetchone()["c"]
    cur.execute("SELECT COUNT(*) as c FROM policies WHERE status='active'")
    active_policies = cur.fetchone()["c"]
    cur.execute("SELECT COUNT(*) as c FROM canteen_staff WHERE status='active'")
    total_staff = cur.fetchone()["c"]
    cur.execute("SELECT COUNT(*) as c FROM feedback WHERE DATE(feedback_time)=DATE('now')")
    today_feedback = cur.fetchone()["c"]
    cur.execute("SELECT COALESCE(AVG(rating),0) as avg FROM feedback")
    avg_rating = round(cur.fetchone()["avg"], 1)
    cur.execute("SELECT COUNT(*) as c FROM announcements WHERE status='active'")
    active_announcements = cur.fetchone()["c"]
    cur.execute("""SELECT mi.category, COALESCE(SUM(oi.quantity*oi.price),0) as rev
        FROM order_items oi JOIN menu_items mi ON oi.menu_item_id=mi.id
        JOIN orders o ON oi.order_id=o.id WHERE payment_status='paid'
        GROUP BY mi.category""")
    category_rev = cur.fetchall()
    cur.execute("SELECT * FROM admin_audit_log ORDER BY created_at DESC LIMIT 8")
    audit_log = cur.fetchall()
    # All 3 canteens with manager name and today's stats
    cur.execute("""SELECT c.*,u.username as manager_username,
        (SELECT COUNT(*) FROM orders o WHERE o.canteen_id=c.id AND DATE(o.order_time)=DATE('now')) as today_orders,
        (SELECT COALESCE(SUM(o.total_amount),0) FROM orders o WHERE o.canteen_id=c.id AND o.payment_status='paid' AND DATE(o.order_time)=DATE('now')) as today_revenue
        FROM canteens c LEFT JOIN users u ON c.manager_user_id=u.id ORDER BY c.id""")
    canteens = cur.fetchall()
    cur.execute("""SELECT id,message,type,created_at FROM notifications
        WHERE is_read=0 AND (role='college_admin' AND user_id IS NULL)
        ORDER BY created_at DESC LIMIT 10""")
    notifs = cur.fetchall()
    conn.close()
    return render_template("ca_dashboard.html", user=session["user"],
        today_revenue=today["r"], today_orders=today_orders,
        pending_orders=pending_orders, pending_vendors=pending_vendors,
        pending_vendor_reqs=pending_vendor_reqs,
        active_policies=active_policies, total_staff=total_staff,
        today_feedback=today_feedback, avg_rating=avg_rating,
        active_announcements=active_announcements, category_rev=category_rev,
        audit_log=audit_log, canteens=canteens, notifs=notifs)

# ─── Canteen (single) ─────────────────────────────
@app.route("/college_admin/canteens")
def ca_canteens():
    if not is_college_admin(): return redirect("/")
    conn = get_connection(); cur = conn.cursor()
    cur.execute("""SELECT c.*,u.username as manager_username,
        (SELECT COUNT(*) FROM orders o WHERE o.canteen_id=c.id AND DATE(o.order_time)=DATE('now')) as today_orders,
        (SELECT COALESCE(SUM(o.total_amount),0) FROM orders o WHERE o.canteen_id=c.id AND o.payment_status='paid' AND DATE(o.order_time)=DATE('now')) as today_revenue,
        (SELECT COUNT(*) FROM orders o WHERE o.canteen_id=c.id AND o.payment_status='paid') as overall_orders,
        (SELECT COALESCE(SUM(o.total_amount),0) FROM orders o WHERE o.canteen_id=c.id AND o.payment_status='paid') as overall_revenue,
        (SELECT COUNT(*) FROM feedback f WHERE f.canteen_id=c.id) as fb_count,
        (SELECT COALESCE(ROUND(AVG(f.rating),1),0) FROM feedback f WHERE f.canteen_id=c.id) as fb_avg
        FROM canteens c LEFT JOIN users u ON c.manager_user_id=u.id ORDER BY c.id""")
    canteens = cur.fetchall()
    cur.execute("SELECT u.id,u.username FROM users u JOIN roles r ON u.role_id=r.id WHERE r.role_name='canteen_manager'")
    managers = cur.fetchall()
    conn.close()
    return render_template("ca_canteens.html", user=session["user"], canteens=canteens, managers=managers)

@app.route("/college_admin/canteens/edit/<int:cid>", methods=["POST"])
def ca_edit_canteen(cid):
    if not is_college_admin(): return redirect("/")
    if not request.form.get("confirm_action"): return redirect("/college_admin/canteens")
    conn = get_connection(); cur = conn.cursor()
    cur.execute("UPDATE canteens SET name=?,location=?,manager_user_id=?,contact=?,status=? WHERE id=?",
                (request.form["name"], request.form["location"],
                 request.form.get("manager_user_id") or None,
                 request.form.get("contact",""), request.form.get("status","active"), cid))
    conn.commit(); conn.close()
    log_audit("EDIT_CANTEEN", "canteens", cid, "Updated canteen details")
    return redirect("/college_admin/canteens")

# ─── Policies ────────────────────────────────────
@app.route("/college_admin/policies")
def ca_policies():
    if not is_college_admin(): return redirect("/")
    conn = get_connection(); cur = conn.cursor()
    cur.execute("SELECT * FROM policies ORDER BY created_at DESC")
    policies = cur.fetchall(); conn.close()
    return render_template("ca_policies.html", user=session["user"], policies=policies)

@app.route("/college_admin/policies/add", methods=["POST"])
def ca_add_policy():
    if not is_college_admin(): return redirect("/")
    if not request.form.get("confirm_action"): return redirect("/college_admin/policies")
    conn = get_connection(); cur = conn.cursor()
    cur.execute("INSERT INTO policies (title,description,policy_type,effective_date,created_by) VALUES (?,?,?,?,'college_admin')",
                (request.form["title"], request.form["description"],
                 request.form.get("policy_type","general"), request.form.get("effective_date","")))
    pid = cur.lastrowid; conn.commit(); conn.close()
    log_audit("ADD_POLICY", "policies", pid, request.form["title"])
    ca_notify_role("canteen_manager", f"📋 New policy: {request.form['title']}. Please review.", "info")
    return redirect("/college_admin/policies")

@app.route("/college_admin/policies/toggle/<int:pid>", methods=["POST"])
def ca_toggle_policy(pid):
    if not is_college_admin(): return redirect("/")
    if not request.form.get("confirm_action"): return redirect("/college_admin/policies")
    conn = get_connection(); cur = conn.cursor()
    cur.execute("SELECT title,status FROM policies WHERE id=?", (pid,))
    p = cur.fetchone()
    new_status = "inactive" if p["status"]=="active" else "active"
    cur.execute("UPDATE policies SET status=?,updated_at=CURRENT_TIMESTAMP WHERE id=?", (new_status, pid))
    conn.commit(); conn.close()
    log_audit("TOGGLE_POLICY", "policies", pid, f"{p['title']} -> {new_status}")
    ca_notify_role("canteen_manager", f"📋 Policy '{p['title']}' is now {new_status}.", "warning")
    return redirect("/college_admin/policies")

@app.route("/college_admin/policies/delete/<int:pid>", methods=["POST"])
def ca_delete_policy(pid):
    if not is_college_admin(): return redirect("/")
    if not request.form.get("confirm_action"): return redirect("/college_admin/policies")
    conn = get_connection(); cur = conn.cursor()
    cur.execute("SELECT title FROM policies WHERE id=?", (pid,))
    p = cur.fetchone()
    cur.execute("DELETE FROM policies WHERE id=?", (pid,))
    conn.commit(); conn.close()
    log_audit("DELETE_POLICY", "policies", pid, p["title"] if p else "")
    return redirect("/college_admin/policies")

# ─── Pricing: direct per-item price editing (Change 2) ────────────────────────
@app.route("/college_admin/pricing")
def ca_pricing():
    if not is_college_admin(): return redirect("/")
    conn = get_connection(); cur = conn.cursor()
    selected_cid = request.args.get("canteen_id", "all")
    cur.execute("SELECT id,name FROM canteens WHERE status='active' ORDER BY id")
    canteens = cur.fetchall()
    if selected_cid != "all":
        cur.execute("""SELECT mi.*,c.name as canteen_name FROM menu_items mi
            JOIN canteens c ON mi.canteen_id=c.id WHERE mi.canteen_id=?
            ORDER BY mi.category, mi.item_name""", (selected_cid,))
    else:
        cur.execute("""SELECT mi.*,c.name as canteen_name FROM menu_items mi
            JOIN canteens c ON mi.canteen_id=c.id ORDER BY c.id, mi.category, mi.item_name""")
    menu_items = cur.fetchall(); conn.close()
    return render_template("ca_pricing.html", user=session["user"], menu_items=menu_items,
                           canteens=canteens, selected_cid=selected_cid)

@app.route("/college_admin/pricing/bulk_update", methods=["POST"])
def ca_bulk_update_price():
    if not is_college_admin(): return redirect("/")
    item_name = request.form.get("item_name","").strip()
    new_price  = request.form.get("price","").strip()
    new_avail  = request.form.get("available","").strip()
    bulk_canteen_ids = request.form.getlist("bulk_canteen_ids")
    if not item_name: return redirect("/college_admin/pricing")
    conn = get_connection(); cur = conn.cursor()
    # Build canteen scope
    use_all = "all" in bulk_canteen_ids or not bulk_canteen_ids
    if new_price:
        if use_all:
            cur.execute("UPDATE menu_items SET price=?,updated_at=CURRENT_TIMESTAMP WHERE item_name=?",
                (float(new_price), item_name))
            scope_desc = "all canteens"
        else:
            ph = ",".join("?" * len(bulk_canteen_ids))
            cur.execute(f"UPDATE menu_items SET price=?,updated_at=CURRENT_TIMESTAMP WHERE item_name=? AND canteen_id IN ({ph})",
                [float(new_price), item_name] + bulk_canteen_ids)
            scope_desc = f"canteen(s) {', '.join(bulk_canteen_ids)}"
        ca_notify_role("canteen_manager", f"💰 Bulk price update: {item_name} -> Rs.{new_price} ({scope_desc})", "warning")
        log_audit("BULK_UPDATE_PRICE","menu_items",0,f"{item_name} -> Rs.{new_price} ({scope_desc})")
    if new_avail in ("0","1"):
        avail_val = int(new_avail)
        if use_all:
            cur.execute("UPDATE menu_items SET available=?,updated_at=CURRENT_TIMESTAMP WHERE item_name=?",
                (avail_val, item_name))
        else:
            ph = ",".join("?" * len(bulk_canteen_ids))
            cur.execute(f"UPDATE menu_items SET available=?,updated_at=CURRENT_TIMESTAMP WHERE item_name=? AND canteen_id IN ({ph})",
                [avail_val, item_name] + bulk_canteen_ids)
        log_audit("BULK_TOGGLE_AVAIL","menu_items",0,f"{item_name} -> {'on' if avail_val else 'off'}")
    conn.commit(); conn.close()
    return redirect("/college_admin/pricing")

@app.route("/college_admin/pricing/update_with_scope", methods=["POST"])
def ca_update_item_price_scoped():
    """Update a menu item price, applying to selected canteens by item_name."""
    if not is_college_admin(): return redirect("/")
    item_id   = int(request.form.get("item_id", 0))
    item_name = request.form.get("item_name", "").strip()
    new_price = float(request.form.get("price", 0))
    canteen_ids = request.form.getlist("canteen_ids")
    conn = get_connection(); cur = conn.cursor()
    cur.execute("SELECT item_name, price, canteen_id FROM menu_items WHERE id=?", (item_id,))
    item = cur.fetchone()
    if not item:
        conn.close(); return redirect("/college_admin/pricing")
    old_price = item["price"]
    if "all" in canteen_ids:
        cur.execute("UPDATE menu_items SET price=?,updated_at=CURRENT_TIMESTAMP WHERE item_name=?",
                    (new_price, item_name))
        scope_desc = "all canteens"
    elif canteen_ids:
        ph = ",".join("?" * len(canteen_ids))
        cur.execute(f"UPDATE menu_items SET price=?,updated_at=CURRENT_TIMESTAMP WHERE item_name=? AND canteen_id IN ({ph})",
                    [new_price, item_name] + canteen_ids)
        scope_desc = f"canteen id(s): {', '.join(canteen_ids)}"
    else:
        cur.execute("UPDATE menu_items SET price=?,updated_at=CURRENT_TIMESTAMP WHERE id=?", (new_price, item_id))
        scope_desc = f"canteen_id={item['canteen_id']}"
    conn.commit(); conn.close()
    log_audit("UPDATE_PRICE_SCOPED", "menu_items", item_id,
              f"{item_name}: Rs.{old_price} -> Rs.{new_price} ({scope_desc})")
    ca_notify_role("canteen_manager", f"💰 Price updated: {item_name} -> Rs.{new_price} ({scope_desc})", "warning")
    return redirect("/college_admin/pricing")

@app.route("/college_admin/pricing/update/<int:item_id>", methods=["POST"])
def ca_update_item_price(item_id):
    if not is_college_admin(): return redirect("/")
    new_price = float(request.form.get("price", 0))
    conn = get_connection(); cur = conn.cursor()
    cur.execute("SELECT item_name,price FROM menu_items WHERE id=?", (item_id,))
    item = cur.fetchone()
    cur.execute("UPDATE menu_items SET price=?,updated_at=CURRENT_TIMESTAMP WHERE id=?", (new_price, item_id))
    conn.commit(); conn.close()
    log_audit("UPDATE_PRICE", "menu_items", item_id, f"{item['item_name']}: Rs.{item['price']} -> Rs.{new_price}")
    ca_notify_role("canteen_manager", f"💰 Price updated: {item['item_name']} is now Rs.{new_price}", "warning")
    return redirect("/college_admin/pricing")

# ─── Vendor Contracts (Change 3: linked to user accounts) ────────────────────
@app.route("/college_admin/vendors")
def ca_vendors():
    if not is_college_admin(): return redirect("/")
    sf = request.args.get("status","all")
    conn = get_connection(); cur = conn.cursor()
    if sf != "all":
        cur.execute("""SELECT vc.*,u.username as vendor_username
            FROM vendor_contracts vc JOIN users u ON vc.user_id=u.id
            WHERE vc.status=? ORDER BY vc.created_at DESC""", (sf,))
    else:
        cur.execute("""SELECT vc.*,u.username as vendor_username
            FROM vendor_contracts vc JOIN users u ON vc.user_id=u.id
            ORDER BY vc.created_at DESC""")
    contracts = cur.fetchall()
    cur.execute("SELECT u.id,u.username FROM users u JOIN roles r ON u.role_id=r.id WHERE r.role_name='vendor'")
    vendor_users = cur.fetchall()
    cur.execute("SELECT COUNT(*) as c FROM vendor_contracts WHERE status='pending'")
    pending_count = cur.fetchone()["c"]
    conn.close()
    return render_template("ca_vendors.html", user=session["user"], contracts=contracts,
        vendor_users=vendor_users, status_filter=sf, pending_count=pending_count)

@app.route("/college_admin/vendors/add", methods=["POST"])
def ca_add_vendor():
    if not is_college_admin(): return redirect("/")
    if not request.form.get("confirm_action"): return redirect("/college_admin/vendors")
    conn = get_connection(); cur = conn.cursor()
    cur.execute("""INSERT INTO vendor_contracts (user_id,contract_type,items_supplied,start_date,end_date,notes)
        VALUES (?,?,?,?,?,?)""",
        (request.form["user_id"], request.form.get("contract_type","supply"),
         request.form.get("items_supplied",""), request.form.get("start_date",""),
         request.form.get("end_date",""), request.form.get("notes","")))
    vid = cur.lastrowid; conn.commit()
    cur.execute("SELECT username FROM users WHERE id=?", (request.form["user_id"],))
    u = cur.fetchone(); conn.close()
    log_audit("ADD_VENDOR", "vendor_contracts", vid, u["username"] if u else "")
    return redirect("/college_admin/vendors")

@app.route("/college_admin/vendors/approve/<int:vid>", methods=["POST"])
def ca_approve_vendor(vid):
    if not is_college_admin(): return redirect("/")
    if not request.form.get("confirm_action"): return redirect("/college_admin/vendors")
    conn = get_connection(); cur = conn.cursor()
    cur.execute("SELECT u.username FROM vendor_contracts vc JOIN users u ON vc.user_id=u.id WHERE vc.id=?", (vid,))
    vc = cur.fetchone()
    cur.execute("UPDATE vendor_contracts SET status='approved',approved_by=?,approval_date=CURRENT_TIMESTAMP WHERE id=?",
                (session["user"], vid))
    conn.commit(); conn.close()
    log_audit("APPROVE_VENDOR", "vendor_contracts", vid, vc["username"] if vc else "")
    ca_notify_role("vendor", f"✅ Your vendor contract has been approved.", "success")
    return redirect("/college_admin/vendors")

@app.route("/college_admin/vendors/reject/<int:vid>", methods=["POST"])
def ca_reject_vendor(vid):
    if not is_college_admin(): return redirect("/")
    if not request.form.get("confirm_action"): return redirect("/college_admin/vendors")
    conn = get_connection(); cur = conn.cursor()
    cur.execute("SELECT u.username FROM vendor_contracts vc JOIN users u ON vc.user_id=u.id WHERE vc.id=?", (vid,))
    vc = cur.fetchone()
    cur.execute("UPDATE vendor_contracts SET status='rejected',approved_by=?,approval_date=CURRENT_TIMESTAMP WHERE id=?",
                (session["user"], vid))
    conn.commit(); conn.close()
    log_audit("REJECT_VENDOR", "vendor_contracts", vid, vc["username"] if vc else "")
    return redirect("/college_admin/vendors")

@app.route("/college_admin/vendors/revoke/<int:vid>", methods=["POST"])
def ca_revoke_vendor(vid):
    if not is_college_admin(): return redirect("/")
    if not request.form.get("confirm_action"): return redirect("/college_admin/vendors")
    conn = get_connection(); cur = conn.cursor()
    cur.execute("SELECT u.username FROM vendor_contracts vc JOIN users u ON vc.user_id=u.id WHERE vc.id=?", (vid,))
    vc = cur.fetchone()
    cur.execute("UPDATE vendor_contracts SET status='revoked' WHERE id=?", (vid,))
    conn.commit(); conn.close()
    log_audit("REVOKE_VENDOR", "vendor_contracts", vid, vc["username"] if vc else "")
    return redirect("/college_admin/vendors")

# ─── Staff (Change 3+4: linked to users, attendance tracking) ─────────────────
@app.route("/college_admin/staff")
def ca_staff():
    if not is_college_admin(): return redirect("/")
    conn = get_connection(); cur = conn.cursor()
    cur.execute("""SELECT cs.*,u.username,r.role_name,
        CASE WHEN cs.total_working_days>0
             THEN ROUND(cs.days_present*100.0/cs.total_working_days,1)
             ELSE 0 END as attendance_pct
        FROM canteen_staff cs
        JOIN users u ON cs.user_id=u.id
        JOIN roles r ON u.role_id=r.id
        ORDER BY r.role_name,u.username""")
    staff = cur.fetchall()
    cur.execute("SELECT total_working_days FROM attendance_settings WHERE id=1")
    att = cur.fetchone(); att_total = att["total_working_days"] if att else 0
    # All loginable non-admin users available to add as staff
    cur.execute("""SELECT u.id,u.username,r.role_name FROM users u
        JOIN roles r ON u.role_id=r.id
        WHERE r.role_name NOT IN ('admin','college_admin','student','user')
        AND u.id NOT IN (SELECT user_id FROM canteen_staff)
        ORDER BY r.role_name,u.username""")
    available_users = cur.fetchall()
    conn.close()
    return render_template("ca_staff.html", user=session["user"],
        staff=staff, att_total=att_total, available_users=available_users)

@app.route("/college_admin/staff/add", methods=["POST"])
def ca_add_staff():
    if not is_college_admin(): return redirect("/")
    conn = get_connection(); cur = conn.cursor()
    uid = int(request.form["user_id"])
    salary = float(request.form.get("salary",0))
    cur.execute("INSERT OR IGNORE INTO canteen_staff (user_id,salary) VALUES (?,?)", (uid, salary))
    cur.execute("UPDATE canteen_staff SET salary=? WHERE user_id=?", (salary, uid))
    cur.execute("SELECT username FROM users WHERE id=?", (uid,))
    u = cur.fetchone(); conn.commit(); conn.close()
    log_audit("ADD_STAFF","canteen_staff",uid, u["username"] if u else "")
    return redirect("/college_admin/staff")

@app.route("/college_admin/staff/edit/<int:sid>", methods=["POST"])
def ca_edit_staff(sid):
    if not is_college_admin(): return redirect("/")
    if not request.form.get("confirm_action"): return redirect("/college_admin/staff")
    conn = get_connection(); cur = conn.cursor()
    cur.execute("UPDATE canteen_staff SET salary=?,status=? WHERE id=?",
        (float(request.form.get("salary",0)), request.form.get("status","active"), sid))
    conn.commit(); conn.close()
    log_audit("EDIT_STAFF","canteen_staff",sid,"Salary/status updated")
    return redirect("/college_admin/staff")

@app.route("/college_admin/staff/revoke/<int:sid>", methods=["POST"])
def ca_revoke_staff(sid):
    if not is_college_admin(): return redirect("/")
    if not request.form.get("confirm_action"): return redirect("/college_admin/staff")
    conn = get_connection(); cur = conn.cursor()
    cur.execute("UPDATE canteen_staff SET status='inactive' WHERE id=?", (sid,))
    conn.commit(); conn.close()
    log_audit("REVOKE_STAFF","canteen_staff",sid,"")
    return redirect("/college_admin/staff")

# ─── Attendance: College Admin sets total working days (Change 4) ─────────────
@app.route("/college_admin/attendance/set_days", methods=["POST"])
def ca_set_working_days():
    if not is_college_admin(): return redirect("/")
    total = int(request.form.get("total_working_days",0))
    conn = get_connection(); cur = conn.cursor()
    cur.execute("""INSERT INTO attendance_settings (id,total_working_days,updated_by,updated_at)
        VALUES (1,?,?,CURRENT_TIMESTAMP)
        ON CONFLICT(id) DO UPDATE SET
        total_working_days=excluded.total_working_days,
        updated_by=excluded.updated_by,
        updated_at=CURRENT_TIMESTAMP""",
        (total, session["user"]))
    # Sync to all staff records
    cur.execute("UPDATE canteen_staff SET total_working_days=?", (total,))
    conn.commit(); conn.close()
    log_audit("SET_WORKING_DAYS","attendance_settings",1,f"total={total}")
    return redirect("/college_admin/staff")

# ─── Attendance: Manager marks staff presence (Change 4) ──────────────────────
@app.route("/manager/attendance/mark", methods=["POST"])
def manager_mark_attendance():
    if not is_manager(): return redirect("/")
    cid = session.get("canteen_id")
    work_date = request.form.get("work_date", datetime.now().strftime("%Y-%m-%d"))
    present_ids = set(request.form.getlist("present_ids"))
    conn = get_connection(); cur = conn.cursor()
    cur.execute("SELECT user_id FROM canteen_staff WHERE status='active' AND canteen_id=?", (cid,))
    all_staff = [r["user_id"] for r in cur.fetchall()]
    for uid in all_staff:
        is_present = 1 if str(uid) in present_ids else 0
        cur.execute("""INSERT INTO attendance_log (user_id,work_date,present,marked_by)
            VALUES (?,?,?,?)
            ON CONFLICT(user_id,work_date) DO UPDATE SET
            present=excluded.present, marked_by=excluded.marked_by""",
            (uid, work_date, is_present, session["user"]))
        cur.execute("SELECT COUNT(*) as c FROM attendance_log WHERE user_id=? AND present=1", (uid,))
        days = cur.fetchone()["c"]
        cur.execute("UPDATE canteen_staff SET days_present=? WHERE user_id=?", (days, uid))
    conn.commit(); conn.close()
    return redirect("/manager/dashboard")

# ─── Attendance: Cashier marks own presence (Change 4) ────────────────────────
@app.route("/cashier/attendance/mark", methods=["POST"])
def cashier_mark_attendance():
    if not is_cashier(): return redirect("/")
    uid = session.get("user_id")
    work_date = request.form.get("work_date", datetime.now().strftime("%Y-%m-%d"))
    conn = get_connection(); cur = conn.cursor()
    cur.execute("""INSERT INTO attendance_log (user_id,work_date,present,marked_by)
        VALUES (?,?,1,?)
        ON CONFLICT(user_id,work_date) DO UPDATE SET present=1,marked_by=excluded.marked_by""",
        (uid, work_date, session["user"]))
    cur.execute("SELECT COUNT(*) as c FROM attendance_log WHERE user_id=? AND present=1", (uid,))
    days = cur.fetchone()["c"]
    cur.execute("UPDATE canteen_staff SET days_present=? WHERE user_id=?", (days, uid))
    conn.commit(); conn.close()
    return redirect("/cashier/dashboard")

# ─── Reports ─────────────────────────────────────
@app.route("/college_admin/reports")
def ca_reports():
    if not is_college_admin(): return redirect("/")
    conn = get_connection(); cur = conn.cursor()
    selected_cid = request.args.get("canteen_id", "all")
    cur.execute("SELECT id,name FROM canteens WHERE status='active' ORDER BY id")
    canteens = cur.fetchall()
    # Build WHERE clause for canteen filter
    cfilter = "AND o.canteen_id=?" if selected_cid != "all" else ""
    cargs   = (selected_cid,)              if selected_cid != "all" else ()

    cur.execute(f"SELECT COUNT(*) as total_orders, COALESCE(SUM(total_amount),0) as total_revenue FROM orders o WHERE payment_status='paid' {cfilter}", cargs)
    overall = cur.fetchone()
    cur.execute(f"SELECT COALESCE(AVG(total_amount),0) as avg FROM orders o WHERE payment_status='paid' {cfilter}", cargs)
    avg_order = cur.fetchone()["avg"]
    cur.execute(f"SELECT o.status, COUNT(*) as c FROM orders o WHERE 1=1 {cfilter} GROUP BY o.status", cargs)
    status_breakdown = cur.fetchall()
    cur.execute(f"""SELECT mi.category, COALESCE(SUM(oi.quantity*oi.price),0) as rev, COUNT(DISTINCT oi.order_id) as orders
        FROM order_items oi JOIN menu_items mi ON oi.menu_item_id=mi.id
        JOIN orders o ON oi.order_id=o.id WHERE o.payment_status='paid' {cfilter}
        GROUP BY mi.category ORDER BY rev DESC""", cargs)
    category_stats = cur.fetchall()
    cur.execute(f"""SELECT mi.item_name, SUM(oi.quantity) as qty_sold, COALESCE(SUM(oi.quantity*oi.price),0) as revenue
        FROM order_items oi JOIN menu_items mi ON oi.menu_item_id=mi.id
        JOIN orders o ON oi.order_id=o.id WHERE o.payment_status='paid' {cfilter}
        GROUP BY mi.id ORDER BY qty_sold DESC LIMIT 10""", cargs)
    top_items = cur.fetchall()
    cur.execute(f"""SELECT DATE(o.order_time) as day, COUNT(*) as orders, COALESCE(SUM(o.total_amount),0) as revenue
        FROM orders o WHERE o.payment_status='paid' AND DATE(o.order_time)>=DATE('now','-7 days') {cfilter}
        GROUP BY day ORDER BY day""", cargs)
    daily_revenue = cur.fetchall()

    fb_cfilter = "AND canteen_id=?" if selected_cid != "all" else ""
    cur.execute(f"SELECT COUNT(*) as c, COALESCE(AVG(rating),0) as avg_r, COUNT(CASE WHEN rating>=4 THEN 1 END) as positive FROM feedback WHERE 1=1 {fb_cfilter}", cargs)
    fb_stats = cur.fetchone()
    cur.execute(f"SELECT rating, COUNT(*) as c FROM feedback WHERE 1=1 {fb_cfilter} GROUP BY rating ORDER BY rating DESC", cargs)
    rating_dist = cur.fetchall()
    cur.execute("SELECT status, COUNT(*) as c FROM vendor_contracts GROUP BY status")
    vendor_stats = cur.fetchall()
    cur.execute(f"SELECT COUNT(*) as cancelled FROM orders o WHERE o.status IN ('cancelled','auto_cancelled') {cfilter}", cargs)
    cancelled = cur.fetchone()["cancelled"]
    total_orders_all = cur.execute(f"SELECT COUNT(*) as c FROM orders o WHERE 1=1 {cfilter}", cargs).fetchone()["c"]
    cancel_rate = round((cancelled / total_orders_all * 100) if total_orders_all > 0 else 0, 1)
    cur.execute(f"SELECT o.payment_method, COUNT(*) as c, COALESCE(SUM(o.total_amount),0) as r FROM orders o WHERE o.payment_status='paid' {cfilter} GROUP BY o.payment_method", cargs)
    payment_methods = cur.fetchall()
    # Per-canteen revenue breakdown for comparison
    cur.execute("""SELECT c.id,c.name,u.username as manager_username,
        COALESCE(SUM(o.total_amount),0) as revenue,COUNT(o.id) as total_orders
        FROM canteens c LEFT JOIN orders o ON o.canteen_id=c.id AND o.payment_status='paid'
        LEFT JOIN users u ON c.manager_user_id=u.id
        GROUP BY c.id ORDER BY c.id""")
    canteen_revenue = cur.fetchall()
    conn.close()
    return render_template("ca_reports.html", user=session["user"],
        overall=overall, avg_order=avg_order, status_breakdown=status_breakdown,
        category_stats=category_stats, top_items=top_items, daily_revenue=daily_revenue,
        fb_stats=fb_stats, rating_dist=rating_dist, vendor_stats=vendor_stats,
        cancel_rate=cancel_rate, cancelled=cancelled, payment_methods=payment_methods,
        canteens=canteens, selected_cid=selected_cid, canteen_revenue=canteen_revenue)

# ─── Announcements (Change 5: selective targeting) ──────────────────────────
@app.route("/college_admin/announcements")
def ca_announcements():
    if not is_college_admin(): return redirect("/")
    conn = get_connection(); cur = conn.cursor()
    selected_cid = request.args.get("canteen_id", "all")
    cur.execute("SELECT id,name FROM canteens WHERE status='active' ORDER BY id")
    canteens = cur.fetchall()
    if selected_cid != "all":
        cur.execute("""SELECT a.*,u.username as target_username, c.name as canteen_name
            FROM announcements a LEFT JOIN users u ON a.target_user_id=u.id
            LEFT JOIN canteens c ON a.canteen_id=c.id
            WHERE a.canteen_id=? OR a.canteen_id IS NULL
            ORDER BY a.created_at DESC""", (selected_cid,))
    else:
        cur.execute("""SELECT a.*,u.username as target_username, c.name as canteen_name
            FROM announcements a LEFT JOIN users u ON a.target_user_id=u.id
            LEFT JOIN canteens c ON a.canteen_id=c.id
            ORDER BY a.created_at DESC""")
    announcements = cur.fetchall()
    cur.execute("""SELECT u.id,u.username,r.role_name FROM users u
        JOIN roles r ON u.role_id=r.id
        WHERE r.role_name!='college_admin'
        ORDER BY r.role_name,u.username""")
    all_users = cur.fetchall()
    conn.close()
    return render_template("ca_announcements.html", user=session["user"],
        announcements=announcements, all_users=all_users,
        canteens=canteens, selected_cid=selected_cid)

@app.route("/college_admin/announcements/add", methods=["POST"])
def ca_add_announcement():
    if not is_college_admin(): return redirect("/")
    conn = get_connection(); cur = conn.cursor()
    target_type = request.form.get("target_type","role")
    target_role = request.form.get("target_role","all")
    target_user_id = request.form.get("target_user_id") or None
    # canteen_id: None means all canteens
    ann_canteen_id = request.form.get("ann_canteen_id") or None
    if target_type == "user" and target_user_id:
        target_role = None
    cur.execute("""INSERT INTO announcements (canteen_id,title,message,target_type,target_role,target_user_id,created_by)
        VALUES (?,?,?,?,?,?,'college_admin')""",
        (ann_canteen_id, request.form["title"], request.form["message"], target_type, target_role, target_user_id))
    aid = cur.lastrowid
    msg = f"📢 {request.form['title']}"
    if target_type == "user" and target_user_id:
        cur.execute("INSERT INTO notifications (user_id,message,type) VALUES (?,?,'info')", (target_user_id, msg))
    else:
        roles_to_notify = {
            "all": ["canteen_manager","cashier","student","staff","vendor"],
            "canteen_manager": ["canteen_manager"],
            "cashier": ["cashier"],
            "student": ["student"],
            "staff": ["staff"],
            "vendor": ["vendor"],
        }.get(target_role, [])
        for r in roles_to_notify:
            cur.execute("INSERT INTO notifications (role,message,type) VALUES (?,?,'info')", (r, msg))
    conn.commit(); conn.close()
    log_audit("ADD_ANNOUNCEMENT","announcements",aid,request.form["title"])
    return redirect("/college_admin/announcements")

@app.route("/college_admin/announcements/archive/<int:aid>", methods=["POST"])
def ca_archive_announcement(aid):
    if not is_college_admin(): return redirect("/")
    conn = get_connection(); cur = conn.cursor()
    cur.execute("UPDATE announcements SET status='archived' WHERE id=?", (aid,))
    conn.commit(); conn.close()
    log_audit("ARCHIVE_ANNOUNCEMENT","announcements",aid,"")
    return redirect("/college_admin/announcements")

# ─── College Admin: Vendor REQUEST approval (new workflow) ──────────────────
@app.route("/college_admin/vendor_requests")
def ca_vendor_requests():
    if not is_college_admin(): return redirect("/")
    sf = request.args.get("status","all")
    conn = get_connection(); cur = conn.cursor()
    cur.execute("SELECT id,name FROM canteens ORDER BY id")
    canteens = cur.fetchall()
    selected_cid = request.args.get("canteen_id","all")
    cfilter = "AND vr.canteen_id=?" if selected_cid!="all" else ""
    sfilter = "AND vr.status=?" if sf!="all" else ""
    args = []
    if selected_cid!="all": args.append(selected_cid)
    if sf!="all": args.append(sf)
    cur.execute(f"""SELECT vr.*,c.name as canteen_name FROM vendor_requests vr
        LEFT JOIN canteens c ON vr.canteen_id=c.id
        WHERE 1=1 {cfilter} {sfilter}
        ORDER BY vr.requested_at DESC""", args)
    reqs = cur.fetchall()
    cur.execute("SELECT COUNT(*) as c FROM vendor_requests WHERE status='pending_admin'")
    pending_count = cur.fetchone()["c"]
    conn.close()
    return render_template("ca_vendor_requests.html", user=session["user"],
        requests=reqs, status_filter=sf, pending_count=pending_count,
        canteens=canteens, selected_cid=selected_cid)

@app.route("/college_admin/vendor_requests/<int:rid>/approve", methods=["POST"])
def ca_approve_vendor_request(rid):
    if not is_college_admin(): return redirect("/")
    conn = get_connection(); cur = conn.cursor()
    note = request.form.get("note","")
    cur.execute("SELECT * FROM vendor_requests WHERE id=?", (rid,))
    req = cur.fetchone()
    if req:
        cur.execute("""UPDATE vendor_requests SET status='admin_approved',
            admin_approved=1,admin_note=?,admin_action_at=CURRENT_TIMESTAMP WHERE id=?""",
            (note, rid))
        # Notify manager
        cur.execute("SELECT name FROM canteens WHERE id=?", (req["canteen_id"],))
        cname = cur.fetchone()
        cur.execute("INSERT INTO notifications (role,message,type) VALUES (?,?,?)",
            ("canteen_manager",
             f"✅ Admin approved your vendor request: {req['item_name']} x{req['quantity_requested']}. Vendor will be notified.",
             "success"))
        # Notify vendor role
        cur.execute("INSERT INTO notifications (role,message,type) VALUES (?,?,?)",
            ("vendor",
             f"📦 New delivery request approved: {req['item_name']} x{req['quantity_requested']} {req['unit']} for {cname['name'] if cname else 'canteen'}. Please check your requests.",
             "info"))
        conn.commit()
        log_audit("APPROVE_VENDOR_REQ","vendor_requests",rid,f"{req['item_name']}")
    conn.close()
    return redirect("/college_admin/vendor_requests")

@app.route("/college_admin/vendor_requests/<int:rid>/reject", methods=["POST"])
def ca_reject_vendor_request(rid):
    if not is_college_admin(): return redirect("/")
    conn = get_connection(); cur = conn.cursor()
    note = request.form.get("note","")
    cur.execute("SELECT * FROM vendor_requests WHERE id=?", (rid,))
    req = cur.fetchone()
    if req:
        cur.execute("""UPDATE vendor_requests SET status='rejected_admin',
            admin_approved=0,admin_note=?,admin_action_at=CURRENT_TIMESTAMP WHERE id=?""",
            (note, rid))
        cur.execute("INSERT INTO notifications (role,message,type) VALUES (?,?,?)",
            ("canteen_manager",
             f"❌ Admin rejected your vendor request: {req['item_name']}. Reason: {note or 'No reason given'}",
             "warning"))
        conn.commit()
        log_audit("REJECT_VENDOR_REQ","vendor_requests",rid,f"{req['item_name']}")
    conn.close()
    return redirect("/college_admin/vendor_requests")

# ─── Audit Log ───────────────────────────────────
@app.route("/college_admin/audit")
def ca_audit():
    if not is_college_admin(): return redirect("/")
    conn = get_connection(); cur = conn.cursor()
    cur.execute("SELECT * FROM admin_audit_log ORDER BY created_at DESC LIMIT 100")
    logs = cur.fetchall(); conn.close()
    return render_template("ca_audit.html", user=session["user"], logs=logs)

# ─── API: College Admin Notifications ────────────
@app.route("/api/ca_notifications/read", methods=["POST"])
def ca_mark_notifications_read():
    if not is_college_admin(): return jsonify({"ok":False})
    conn = get_connection(); cur = conn.cursor()
    cur.execute("UPDATE notifications SET is_read=1 WHERE role='college_admin' AND user_id IS NULL")
    conn.commit(); conn.close()
    return jsonify({"ok":True})



# ═══════════════════════════════════════════════
#  CANTEEN WORKER MODULE
# ═══════════════════════════════════════════════

@app.route("/worker/dashboard")
def worker_dashboard():
    if not is_worker(): return redirect("/")
    cid = session.get("canteen_id")
    conn = get_connection(); cur = conn.cursor()
    cur.execute("SELECT name FROM canteens WHERE id=?", (cid,))
    canteen_row = cur.fetchone()
    canteen_name = canteen_row["name"] if canteen_row else "My Canteen"
    cur.execute("SELECT * FROM menu_items WHERE canteen_id=? ORDER BY category,item_name", (cid,))
    menu_items = cur.fetchall()
    cur.execute("SELECT * FROM inventory WHERE canteen_id=? ORDER BY item_name", (cid,))
    inventory = cur.fetchall()
    cur.execute("SELECT * FROM stock_reports WHERE canteen_id=? ORDER BY created_at DESC LIMIT 10", (cid,))
    recent_reports = cur.fetchall()
    cur.execute("SELECT * FROM worker_alerts WHERE canteen_id=? ORDER BY created_at DESC LIMIT 10", (cid,))
    recent_alerts = cur.fetchall()
    cur.execute("SELECT * FROM notifications WHERE is_read=0 AND (role='canteen_worker' AND user_id IS NULL) OR user_id=? ORDER BY created_at DESC LIMIT 10", (session.get("user_id"),))
    notifs = cur.fetchall()
    conn.close()
    return render_template("worker_dashboard.html",
        user=session["user"], canteen_name=canteen_name,
        menu_items=menu_items, inventory=inventory,
        recent_reports=recent_reports, recent_alerts=recent_alerts,
        notifs=notifs)

# ── Worker: Stock Reports ─────────────────────────
@app.route("/worker/stock_report", methods=["POST"])
def worker_submit_stock_report():
    if not is_worker(): return redirect("/")
    cid = session.get("canteen_id")
    conn = get_connection(); cur = conn.cursor()
    items_unavailable = request.form.get("items_unavailable", "").strip()
    items_excess = request.form.get("items_excess", "").strip()
    notes = request.form.get("notes", "").strip()
    report_date = datetime.now().strftime("%Y-%m-%d")
    cur.execute("INSERT INTO stock_reports (canteen_id,worker_user_id,report_date,items_unavailable,items_excess,notes) VALUES (?,?,?,?,?,?)",
        (cid, session["user_id"], report_date, items_unavailable, items_excess, notes))
    cur.execute("SELECT name FROM canteens WHERE id=?", (cid,))
    cname = cur.fetchone()
    cname_str = cname["name"] if cname else "a canteen"
    msg = f"📋 Stock report from {session['user']} ({cname_str}): "
    parts = []
    if items_unavailable: parts.append(f"Unavailable: {items_unavailable}")
    if items_excess: parts.append(f"Excess: {items_excess}")
    msg += ", ".join(parts) if parts else "General update"
    cur.execute("INSERT INTO notifications (role,message,type) VALUES (?,?,?)",
        ("canteen_manager", msg, "info"))
    conn.commit(); conn.close()
    return redirect("/worker/dashboard")

# ── Worker: Menu Availability ──────────────────────
@app.route("/worker/menu/add", methods=["POST"])
def worker_add_menu_item():
    if not is_worker(): return redirect("/")
    cid = session.get("canteen_id")
    conn = get_connection(); cur = conn.cursor()
    item_name = request.form.get("item_name", "").strip()
    if not item_name:
        conn.close(); return redirect("/worker/dashboard")
    cur.execute("SELECT id FROM menu_items WHERE canteen_id=? AND item_name=?", (cid, item_name))
    if cur.fetchone():
        # Item exists - mark available and update quantity
        qty = int(request.form.get("quantity", 0))
        cur.execute("UPDATE menu_items SET available=1,quantity=?,updated_at=CURRENT_TIMESTAMP WHERE canteen_id=? AND item_name=?",
            (qty, cid, item_name))
    else:
        cur.execute("INSERT INTO menu_items (canteen_id,item_name,price,description,available,quantity,category) VALUES (?,?,?,?,1,?,?)",
            (cid, item_name, float(request.form.get("price", 0)),
             request.form.get("description", ""), int(request.form.get("quantity", 0)),
             request.form.get("category", "General")))
    cur.execute("INSERT INTO notifications (role,message,type) VALUES (?,?,?)",
        ("canteen_manager", f"🍽️ Worker {session['user']} added/activated menu item: {item_name}", "info"))
    conn.commit(); conn.close()
    return redirect("/worker/dashboard")

@app.route("/worker/menu/mark_unavailable/<int:item_id>", methods=["POST"])
def worker_mark_unavailable(item_id):
    if not is_worker(): return redirect("/")
    cid = session.get("canteen_id")
    conn = get_connection(); cur = conn.cursor()
    cur.execute("SELECT item_name FROM menu_items WHERE id=? AND canteen_id=?", (item_id, cid))
    item = cur.fetchone()
    if item:
        status = request.form.get("status", "unavailable")
        if status == "delete":
            cur.execute("UPDATE menu_items SET available=0,quantity=0,updated_at=CURRENT_TIMESTAMP WHERE id=?", (item_id,))
            action = "marked as sold out"
        else:
            cur.execute("UPDATE menu_items SET available=0,updated_at=CURRENT_TIMESTAMP WHERE id=?", (item_id,))
            action = "marked as unavailable"
        cur.execute("INSERT INTO notifications (role,message,type) VALUES (?,?,?)",
            ("canteen_manager", f"⚠️ Worker {session['user']} {action}: {item['item_name']}", "warning"))
    conn.commit(); conn.close()
    return redirect("/worker/dashboard")

@app.route("/worker/menu/toggle/<int:item_id>", methods=["POST"])
def worker_toggle_menu(item_id):
    if not is_worker(): return redirect("/")
    cid = session.get("canteen_id")
    conn = get_connection(); cur = conn.cursor()
    cur.execute("SELECT item_name,available FROM menu_items WHERE id=? AND canteen_id=?", (item_id, cid))
    item = cur.fetchone()
    if item:
        new_avail = 0 if item["available"] else 1
        cur.execute("UPDATE menu_items SET available=?,updated_at=CURRENT_TIMESTAMP WHERE id=?", (new_avail, item_id))
        action = "available" if new_avail else "unavailable"
        cur.execute("INSERT INTO notifications (role,message,type) VALUES (?,?,?)",
            ("canteen_manager", f"🔄 Worker {session['user']} marked {item['item_name']} as {action}", "info"))
    conn.commit(); conn.close()
    return redirect("/worker/dashboard")

# ── Worker: Alerts ────────────────────────────────
@app.route("/worker/alert", methods=["POST"])
def worker_raise_alert():
    if not is_worker(): return redirect("/")
    cid = session.get("canteen_id")
    conn = get_connection(); cur = conn.cursor()
    alert_type = request.form.get("alert_type", "resource_shortage")
    title = request.form.get("title", "").strip()
    message = request.form.get("message", "").strip()
    severity = request.form.get("severity", "normal")
    if not title or not message:
        conn.close(); return redirect("/worker/dashboard")
    cur.execute("INSERT INTO worker_alerts (canteen_id,worker_user_id,alert_type,title,message,severity) VALUES (?,?,?,?,?,?)",
        (cid, session["user_id"], alert_type, title, message, severity))
    alert_id = cur.lastrowid
    cur.execute("SELECT name FROM canteens WHERE id=?", (cid,))
    cname = cur.fetchone()
    cname_str = cname["name"] if cname else "a canteen"
    emoji = "🚨" if severity == "urgent" else "⚠️"
    notif_msg = f"{emoji} [{alert_type.replace('_',' ').title()}] {session['user']} @ {cname_str}: {title} — {message}"
    notif_type = "urgent" if severity == "urgent" else "warning"
    cur.execute("INSERT INTO notifications (role,message,type) VALUES (?,?,?)",
        ("canteen_manager", notif_msg, notif_type))
    conn.commit(); conn.close()
    return redirect("/worker/dashboard")

# ── Manager: resolve alert ─────────────────────────
@app.route("/manager/alerts")
def manager_alerts():
    if not is_manager(): return redirect("/")
    cid = session.get("canteen_id")
    conn = get_connection(); cur = conn.cursor()
    cur.execute("""SELECT wa.*,u.username as worker_name FROM worker_alerts wa
        JOIN users u ON wa.worker_user_id=u.id
        WHERE wa.canteen_id=? ORDER BY wa.created_at DESC""", (cid,))
    alerts = cur.fetchall()
    cur.execute("""SELECT sr.*,u.username as worker_name FROM stock_reports sr
        JOIN users u ON sr.worker_user_id=u.id
        WHERE sr.canteen_id=? ORDER BY sr.created_at DESC""", (cid,))
    reports = cur.fetchall()
    conn.close()
    return render_template("manager_alerts.html", user=session["user"], alerts=alerts, reports=reports)

@app.route("/manager/alerts/<int:alert_id>/resolve", methods=["POST"])
def manager_resolve_alert(alert_id):
    if not is_manager(): return redirect("/")
    conn = get_connection(); cur = conn.cursor()
    cur.execute("UPDATE worker_alerts SET status='resolved',resolved_by=?,resolved_at=CURRENT_TIMESTAMP WHERE id=?",
        (session["user"], alert_id))
    conn.commit(); conn.close()
    return redirect("/manager/alerts")

@app.route("/api/worker/alerts/count")
def worker_alert_count():
    if not is_manager(): return jsonify({"count":0})
    cid = session.get("canteen_id")
    conn = get_connection(); cur = conn.cursor()
    cur.execute("SELECT COUNT(*) as c FROM worker_alerts WHERE canteen_id=? AND status='open'", (cid,))
    count = cur.fetchone()["c"]; conn.close()
    return jsonify({"count": count})

@app.route("/api/manager/top_items")
def api_manager_top_items():
    """Return top purchased items per canteen for line graph."""
    if not is_manager(): return jsonify({"error":"Unauthorized"}),401
    cid = session.get("canteen_id")
    days = int(request.args.get("days", 7))
    conn = get_connection(); cur = conn.cursor()
    # Daily sales per item for last N days
    cur.execute(f"""SELECT DATE(o.order_time) as day, mi.item_name,
        SUM(oi.quantity) as total_qty
        FROM order_items oi
        JOIN menu_items mi ON oi.menu_item_id=mi.id
        JOIN orders o ON oi.order_id=o.id
        WHERE o.canteen_id=? AND o.status='completed'
        AND DATE(o.order_time)>=DATE('now','-{days} days')
        GROUP BY DATE(o.order_time),mi.item_name
        ORDER BY day,total_qty DESC""", (cid,))
    rows = cur.fetchall()
    # Get top 5 items overall
    cur.execute(f"""SELECT mi.item_name, SUM(oi.quantity) as total_qty
        FROM order_items oi JOIN menu_items mi ON oi.menu_item_id=mi.id
        JOIN orders o ON oi.order_id=o.id
        WHERE o.canteen_id=? AND o.status='completed'
        AND DATE(o.order_time)>=DATE('now','-{days} days')
        GROUP BY mi.item_name ORDER BY total_qty DESC LIMIT 6""", (cid,))
    top = [r["item_name"] for r in cur.fetchall()]
    conn.close()
    # Build date-keyed data
    data = {}
    for row in rows:
        day = row["day"]
        if day not in data: data[day] = {}
        if row["item_name"] in top:
            data[day][row["item_name"]] = row["total_qty"]
    return jsonify({"items": top, "daily": data})

# ══════════════════════════════════════════════════════════════════════════════
#  ML / AI PROFIT PREDICTION  (Seasonal Intelligence)
# ══════════════════════════════════════════════════════════════════════════════
from ml_predictor import predict_menu_profits, predict_all_seasons, get_current_season, predict_new_item_profit_change
from report_generator import (
    generate_college_admin_report,
    generate_manager_report,
    generate_worker_report,
)
from flask import send_file

def _fetch_menu_items_for_canteen(cur, canteen_id):
    """Fetch menu items as list of dicts for the predictor."""
    cur.execute(
        "SELECT item_name, price, category FROM menu_items WHERE canteen_id=? AND available=1",
        (canteen_id,)
    )
    return [{"item_name": r["item_name"], "price": r["price"], "category": r["category"] or "General"}
            for r in cur.fetchall()]


# ─── College Admin: full multi-canteen AI report ─────────────────────────────
@app.route("/college_admin/profit_prediction")
def ca_profit_prediction():
    if not is_college_admin(): return redirect("/")
    conn = get_connection(); cur = conn.cursor()
    cur.execute("SELECT id, name FROM canteens WHERE status='active' ORDER BY id")
    canteens = cur.fetchall()

    selected_season = request.args.get("season", get_current_season())
    canteen_results = {}
    all_canteen_data = {}

    for c in canteens:
        items = _fetch_menu_items_for_canteen(cur, c["id"])
        if not items:
            continue
        season_result = predict_menu_profits(items, selected_season)
        canteen_results[c["name"]] = season_result
        all_canteen_data[c["name"]] = predict_all_seasons(items)

    # Aggregate totals for overview
    total_rev  = sum(r["total_predicted_revenue"] for r in canteen_results.values())
    total_prof = sum(r["total_predicted_profit"]  for r in canteen_results.values())
    overall_margin = round((total_prof / total_rev * 100) if total_rev > 0 else 0, 1)

    # Notify college admin via push notification
    push_notification(
        session.get("user_id"), "college_admin",
        f"📊 AI Profit Prediction generated for {selected_season} season. "
        f"Total forecast: ₹{total_prof:,.0f} profit across {len(canteens)} canteens.",
        "info"
    )

    conn.close()
    return render_template(
        "ca_profit_prediction.html",
        user=session["user"],
        canteens=canteens,
        canteen_results=canteen_results,
        all_canteen_data=all_canteen_data,
        selected_season=selected_season,
        current_season=get_current_season(),
        total_rev=total_rev,
        total_prof=total_prof,
        overall_margin=overall_margin,
        seasons=["Summer", "Monsoon", "Winter"],
    )


@app.route("/college_admin/profit_prediction/new_item", methods=["POST"])
def ca_predict_new_item():
    if not is_college_admin():
        return jsonify({"error": "Unauthorized"}), 403

    item_name = request.form.get("item_name", "").strip()
    category  = request.form.get("category", "").strip()
    season    = request.form.get("season", "").strip()
    price_str = request.form.get("price", "0").strip()

    if not item_name or not category or not season:
        return jsonify({"error": "All fields are required."}), 400

    try:
        price = float(price_str)
        if price <= 0:
            raise ValueError
    except ValueError:
        return jsonify({"error": "Price must be a positive number."}), 400

    try:
        result = predict_new_item_profit_change(item_name, category, season, price)
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": f"Prediction failed: {str(e)}"}), 500


@app.route("/college_admin/profit_prediction/download_pdf")
def ca_download_profit_pdf():
    if not is_college_admin(): return redirect("/")
    conn = get_connection(); cur = conn.cursor()
    cur.execute("SELECT id, name FROM canteens WHERE status='active' ORDER BY id")
    canteens = cur.fetchall()
    selected_season = request.args.get("season", get_current_season())

    all_canteen_data = {}
    for c in canteens:
        items = _fetch_menu_items_for_canteen(cur, c["id"])
        if items:
            all_canteen_data[c["name"]] = predict_all_seasons(items)

    conn.close()
    pdf_bytes = generate_college_admin_report(
        all_canteen_data, selected_season, generated_by=session["user"]
    )
    buf = io.BytesIO(pdf_bytes)
    buf.seek(0)
    fname = f"CA_Profit_Prediction_{selected_season}_{datetime.now().strftime('%Y%m%d')}.pdf"
    return send_file(buf, mimetype="application/pdf",
                     as_attachment=True, download_name=fname)


# ─── Manager: canteen-specific AI profit prediction ───────────────────────────
@app.route("/manager/profit_prediction")
def manager_profit_prediction():
    if not is_manager(): return redirect("/")
    cid = session.get("canteen_id")
    conn = get_connection(); cur = conn.cursor()
    cur.execute("SELECT name FROM canteens WHERE id=?", (cid,))
    crow = cur.fetchone(); canteen_name = crow["name"] if crow else "My Canteen"

    selected_season = request.args.get("season", get_current_season())
    items = _fetch_menu_items_for_canteen(cur, cid)
    conn.close()

    result = predict_menu_profits(items, selected_season)
    all_seasons = predict_all_seasons(items)

    # Auto-notify college admin about report
    push_notification(
        None, "college_admin",
        f"📈 Manager '{session['user']}' ({canteen_name}) generated AI Profit Prediction "
        f"for {selected_season}. Forecast profit: ₹{result['total_predicted_profit']:,.0f}.",
        "info"
    )

    return render_template(
        "manager_profit_prediction.html",
        user=session["user"],
        canteen_name=canteen_name,
        result=result,
        all_seasons=all_seasons,
        selected_season=selected_season,
        current_season=get_current_season(),
        seasons=["Summer", "Monsoon", "Winter"],
    )


@app.route("/manager/profit_prediction/download_pdf")
def manager_download_profit_pdf():
    if not is_manager(): return redirect("/")
    cid = session.get("canteen_id")
    conn = get_connection(); cur = conn.cursor()
    cur.execute("SELECT name FROM canteens WHERE id=?", (cid,))
    crow = cur.fetchone(); canteen_name = crow["name"] if crow else "My Canteen"
    selected_season = request.args.get("season", get_current_season())
    items = _fetch_menu_items_for_canteen(cur, cid)
    conn.close()

    result = predict_menu_profits(items, selected_season)
    all_seasons = predict_all_seasons(items)
    pdf_bytes = generate_manager_report(result, canteen_name, all_seasons)
    buf = io.BytesIO(pdf_bytes)
    buf.seek(0)

    # Notify college admin that manager downloaded report
    push_notification(
        None, "college_admin",
        f"📥 Manager '{session['user']}' ({canteen_name}) downloaded Profit Report for {selected_season}.",
        "info"
    )

    fname = f"Manager_Profit_{canteen_name.replace(' ', '_')}_{selected_season}_{datetime.now().strftime('%Y%m%d')}.pdf"
    return send_file(buf, mimetype="application/pdf",
                     as_attachment=True, download_name=fname)


# ─── Worker: simplified season view + report ──────────────────────────────────
@app.route("/worker/profit_prediction")
def worker_profit_prediction():
    if not is_worker(): return redirect("/")
    cid = session.get("canteen_id")
    conn = get_connection(); cur = conn.cursor()
    cur.execute("SELECT name FROM canteens WHERE id=?", (cid,))
    crow = cur.fetchone(); canteen_name = crow["name"] if crow else "My Canteen"

    selected_season = request.args.get("season", get_current_season())
    items = _fetch_menu_items_for_canteen(cur, cid)
    conn.close()

    result = predict_menu_profits(items, selected_season)
    return render_template(
        "worker_profit_prediction.html",
        user=session["user"],
        canteen_name=canteen_name,
        result=result,
        selected_season=selected_season,
        current_season=get_current_season(),
        seasons=["Summer", "Monsoon", "Winter"],
    )


@app.route("/worker/profit_prediction/download_pdf")
def worker_download_profit_pdf():
    if not is_worker(): return redirect("/")
    cid = session.get("canteen_id")
    conn = get_connection(); cur = conn.cursor()
    cur.execute("SELECT name FROM canteens WHERE id=?", (cid,))
    crow = cur.fetchone(); canteen_name = crow["name"] if crow else "My Canteen"
    selected_season = request.args.get("season", get_current_season())
    items = _fetch_menu_items_for_canteen(cur, cid)
    conn.close()

    result = predict_menu_profits(items, selected_season)
    pdf_bytes = generate_worker_report(result, canteen_name, session["user"])
    buf = io.BytesIO(pdf_bytes)
    buf.seek(0)

    # Notify college admin
    push_notification(
        None, "college_admin",
        f"📋 Worker '{session['user']}' ({canteen_name}) downloaded Season Forecast for {selected_season}.",
        "info"
    )

    fname = f"Worker_Forecast_{selected_season}_{datetime.now().strftime('%Y%m%d')}.pdf"
    return send_file(buf, mimetype="application/pdf",
                     as_attachment=True, download_name=fname)


# ─── API: live prediction for JS fetch ────────────────────────────────────────
@app.route("/api/predict_profit")
def api_predict_profit():
    """JSON endpoint for dynamic chart updates."""
    if not (is_manager() or is_college_admin() or is_worker()):
        return jsonify({"error": "Unauthorized"}), 401

    season  = request.args.get("season", get_current_season())
    cid     = request.args.get("canteen_id") or session.get("canteen_id")

    if not cid and is_college_admin():
        # Return all canteens summary
        conn = get_connection(); cur = conn.cursor()
        cur.execute("SELECT id, name FROM canteens WHERE status='active'")
        canteens = cur.fetchall()
        summary = {}
        for c in canteens:
            items = _fetch_menu_items_for_canteen(cur, c["id"])
            r = predict_menu_profits(items, season)
            summary[c["name"]] = {
                "revenue": r["total_predicted_revenue"],
                "profit":  r["total_predicted_profit"],
                "margin":  r["overall_margin_pct"],
            }
        conn.close()
        return jsonify({"season": season, "canteens": summary})

    conn = get_connection(); cur = conn.cursor()
    items = _fetch_menu_items_for_canteen(cur, int(cid))
    conn.close()
    result = predict_menu_profits(items, season)
    return jsonify({
        "season":   result["season"],
        "revenue":  result["total_predicted_revenue"],
        "profit":   result["total_predicted_profit"],
        "margin":   result["overall_margin_pct"],
        "top5":     result["top_picks"][:5],
        "categories": {
            cat: {"profit": s["profit"], "margin": s["margin_pct"]}
            for cat, s in result["category_summary"].items()
        },
    })


import io  # ensure io is imported for BytesIO above

if __name__=="__main__":
    print("="*60)
    print("🍽️  CAMPUS CANTEEN SYSTEM  —  3 Canteens")
    print("    URL: http://localhost:5000")
    print("="*60)
    print("  COLLEGE ADMIN:  college_admin   → college123")
    print("  ADMIN:          admin           → admin123")
    print("─── Canteen 1: Main Block Canteen ──────────────────────")
    print("  MANAGER:  Arjun Mehta    → arjun123")
    print("  CASHIER:  Sneha Pillai   → sneha123")
    print("─── Canteen 2: Science Block Canteen ───────────────────")
    print("  MANAGER:  Priya Nair     → priya123")
    print("  CASHIER:  Karthik Rajan  → karthik123")
    print("─── Canteen 3: Sports Block Canteen ────────────────────")
    print("  MANAGER:  Ravi Kumar     → ravi123")
    print("  CASHIER:  Divya Menon    → divya123")
    print("─── Other ──────────────────────────────────────────────")
    print("  VENDOR:   vendor_ravi    → vendor123")
    print("  STUDENT:  CB.PS.I5DAS22136 → Pass2024")
    print(f"  Auto-cancel: {ORDER_CANCEL_TIMEOUT} minutes")
    print("="*60)
    app.run(debug=True)
