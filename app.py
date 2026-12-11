from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
import os
from database import db, execute_query, init_db
from datetime import datetime, date, timedelta
from flask_wtf.csrf import CSRFProtect
from pathlib import Path
import pyotp
import qrcode
import base64
from io import BytesIO
BASE = Path(__file__).resolve().parent


app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "kax-delivery-dev-secret")


# ✅ Initialize CSRF Protection
csrf = CSRFProtect(app)


NAMIBIAN_TOWNS = [
    "Arandis",
    "Aranos",
    "Aroab",
    "Berseba",
    "Bethanie",
    "Bukalo",
    "Divundu",
    "Eenhana",
    "Gibeon",
    "Gobabis",
    "Gochas",
    "Grootfontein",
    "Helao Nafidi",
    "Henties Bay",
    "Kalkrand",
    "Kamanjab",
    "Karasburg",
    "Karibib",
    "Katima Mulilo",
    "Keetmanshoop",
    "Khorixas",
    "Koës",
    "Leonardville",
    "Lüderitz",
    "Maltahöhe",
    "Mariental",
    "Nkurenkuru",
    "Okahandja",
    "Okahao",
    "Okakarara",
    "Okongo",
    "Omaruru",
    "Omuthiya",
    "Ondangwa",
    "Ongwediva",
    "Oniipa",
    "Opuwo",
    "Oranjemund",
    "Oshakati",
    "Oshikuku",
    "Otavi",
    "Otjinene",
    "Otjiwarongo",
    "Outapi",
    "Outjo",
    "Rehoboth",
    "Ruacana",
    "Rundu",
    "Stampriet",
    "Swakopmund",
    "Tsandi",
    "Tses",
    "Tsumeb",
    "Usakos",
    "Walvis Bay",
    "Windhoek",
    "Witvlei",
    "Other",
]


# ============================================================
# ✅ PAGE ACCESS CONTROL SYSTEM
# ============================================================

# Pages that require explicit permission to view
SENSITIVE_PAGES = {
    'admin_chat_archive': {'label': 'Chat Archive', 'route': 'admin_chat_archive'},
    'admin_drivers':     {'label': 'Manage Drivers',      'route': 'admin_drivers'},
    'admin_financials':  {'label': 'Financial Dashboard', 'route': 'admin_financials'},
    'admin_deliveries':  {'label': 'All Deliveries',      'route': 'admin_deliveries'},
    'admin_commissions': {'label': 'Commissions',         'route': 'admin_commissions'},
    'admin_reports':     {'label': 'User Reports',        'route': 'admin_reports'},
    'admin_senders':     {'label': 'Registered Senders',  'route': 'admin_senders'},
    'admin_users':       {'label': 'Staff & Managers',    'route': 'admin_users'},
    'admin_settings':    {'label': 'System Settings',     'route': 'admin_settings'},
    'admin_stations':    {'label': 'Manage Stations',     'route': 'admin_stations'},
}

def has_page_permission(page_key, user_id=None):
    """Check if a user has view permission for a sensitive page."""
    if not user_id:
        user_id = session.get("user_id")
    if not user_id:
        return False
    
    # Admin (assuming admin is user_id=1 or role is admin) always has access
    if session.get("role") == "admin":
        return True
    
    conn = db()
    c = conn.cursor()
    try:
        row = execute_query(c, 
            "SELECT can_view FROM page_permissions WHERE user_id = ? AND page_key = ?",
            (user_id, page_key)
        ).fetchone()
        return bool(row and row.get("can_view", False))
    except Exception:
        return False
    finally:
        conn.close()

def page_required(page_key):
    """Decorator that blocks access to sensitive pages without permission."""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not has_page_permission(page_key):
                flash(f"🔒 Access denied. You do not have permission to view '{SENSITIVE_PAGES[page_key]['label']}'.", "danger")
                return redirect(url_for("dashboard"))
            return f(*args, **kwargs)
        return decorated_function
    return decorator

@app.context_processor
def inject_page_permissions():
    """Make can_view_* flags available in ALL templates automatically."""
    user_id = session.get("user_id")
    if not user_id:
        return {}
    
    permissions = {}
    for page_key in SENSITIVE_PAGES:
        permissions[f'can_view_{page_key}'] = has_page_permission(page_key, user_id)
    
    return permissions




def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please login first.", "warning")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return wrapper

@app.route("/")
def home():
    if session.get("user_id"):
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))

@app.route("/login", methods=["GET", "POST"])
def login():
    # ✅ If already logged in, go to dashboard immediately
    if session.get("user_id"):
        return redirect(url_for("dashboard"))

    # ✅ TRACK VISITORS (Only once per IP per day)
    if request.method == "GET":
        try:
            ip = request.remote_addr or "Unknown"
            today = datetime.now().strftime("%Y-%m-%d")
            conn = db()
            c = conn.cursor()
            
            # Check if this IP already visited today
            existing = execute_query(c, "SELECT id FROM visitors WHERE ip_address = ? AND visit_date = ?", (ip, today)).fetchone()
            
            if not existing:
                execute_query(c, "INSERT INTO visitors (ip_address, visit_date) VALUES (?, ?)", (ip, today))
                conn.commit()
                
            conn.close()
        except Exception as e:
            print(f"Tracking error: {e}")


    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        
        conn = db()
        c = conn.cursor()
        user = execute_query(c, "SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        conn.close() # Connection closed safely here
        

        if user and check_password_hash(user["password_hash"], password):
            
            # ✅ Check if the user is banned
            if user.get("is_banned") == 1:
                flash("Your account is suspended. Please contact support: Call 0818412379 or email kaxdssupports@gmail.com.", "danger")
                return redirect(url_for("login"))

            # ✅ Block unapproved or rejected drivers
            if user["role"] == "driver" and user["status"] != "Approved":
                # Send them to the status page instead of just showing a pop-up
                flash("Your application is not yet approved. Please check your status below.", "warning")
                return redirect(url_for("driver_status"))

            # ✅ Log the user in
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["role"] = user["role"]
            session["full_name"] = user["full_name"]
            session["twofa_verified"] = False # ✅ Reset 2FA state on new login
            
            flash(f"Welcome, {user['full_name']}!", "success")
            return redirect(url_for("dashboard"))            
            
        flash("Invalid username or password.", "danger")
    return render_template("login.html")


# 1. The Router Route
@app.route("/admin/users/<int:user_id>/edit", methods=["GET"])
@login_required
def admin_edit_user(user_id):
    if session.get("role") != "admin":
        return redirect(url_for("dashboard"))
        
    conn = db()
    c = conn.cursor()
    user = execute_query(c, "SELECT role FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()
    
    if not user:
        flash("User not found.", "danger")
        return redirect(url_for("admin_users"))
        
    if user["role"] == "driver":
        return redirect(url_for("admin_edit_driver", user_id=user_id))
    elif user["role"] == "sender":
        return redirect(url_for("admin_edit_sender", user_id=user_id))
    else:
        return redirect(url_for("admin_edit_staff", user_id=user_id))

@app.route("/api/check-new-deliveries")
@login_required
def check_new_deliveries():
    if session.get("role") != "driver":
        return jsonify({"count": 0})
    conn = db()
    c = conn.cursor()
    count = get_count(c, "SELECT COUNT(*) FROM deliveries WHERE status = 'Pending'")
    conn.close()
    return jsonify({"count": count})

@app.route("/api/delivery/<int:delivery_id>/messages")
def get_new_messages(delivery_id):
    is_receiver = session.get("receiver_delivery_id") == delivery_id
    is_sender = session.get("role") == "sender"
    is_driver = session.get("role") == "driver"
    
    if not (is_receiver or is_sender or is_driver):
        return jsonify({"error": "Unauthorized"}), 403

    last_id = request.args.get("last_id", 0, type=int)

    conn = db()
    c = conn.cursor()
    
    # ✅ If the Receiver is making this request, update their heartbeat in the DB
    if is_receiver:
        now_utc = datetime.now(timezone.utc).isoformat()
        execute_query(c, "UPDATE deliveries SET receiver_last_active = ? WHERE id = ?", (now_utc, delivery_id))
        conn.commit()
    
    chats = execute_query(c, """
        SELECT * FROM delivery_chat 
        WHERE delivery_id = ? AND id > ?
        ORDER BY created_at ASC
    """, (delivery_id, last_id)).fetchall()
    
    formatted_chats = []
    for chat in chats:
        local_time = "Unknown"
        if chat.get("created_at"):
            try:
                if isinstance(chat["created_at"], str):
                    raw_time = chat["created_at"].replace("T", " ").split(".")[0]
                    dt = datetime.strptime(raw_time, "%Y-%m-%d %H:%M:%S" if len(raw_time) == 19 else "%Y-%m-%d %H:%M")
                else:
                    dt = chat["created_at"]
                local_time = (dt + timedelta(hours=2)).strftime("%H:%M")
            except: pass

        formatted_chats.append({
            "id": chat["id"],
            "sender_type": chat["sender_type"],
            "message": chat["message"],
            "audio_path": chat["audio_path"],
            "local_time": local_time
        })

    delivery = execute_query(c, "SELECT sender_id, driver_id, receiver_last_active FROM deliveries WHERE id = ?", (delivery_id,)).fetchone()
    
    def check_online(user_id):
        if not user_id: return False
        u = execute_query(c, "SELECT last_active FROM users WHERE id = ?", (user_id,)).fetchone()
        if not u or not u["last_active"]: return False
        try:
            last = datetime.fromisoformat(u["last_active"]) if isinstance(u["last_active"], str) else u["last_active"]
            if last.tzinfo is None: last = last.replace(tzinfo=timezone.utc)
            return (datetime.now(timezone.utc) - last) < timedelta(minutes=3)
        except: return False

    sender_online = check_online(delivery["sender_id"])
    driver_online = check_online(delivery["driver_id"])
    
    # ✅ Check the DB for the Receiver's heartbeat
    receiver_online = False
    if delivery["receiver_last_active"]:
        try:
            r_last = datetime.fromisoformat(delivery["receiver_last_active"]) if isinstance(delivery["receiver_last_active"], str) else delivery["receiver_last_active"]
            if r_last.tzinfo is None: r_last = r_last.replace(tzinfo=timezone.utc)
            receiver_online = (datetime.now(timezone.utc) - r_last) < timedelta(minutes=2)
        except: pass
    
    conn.close()
    
    return jsonify({
        "chats": formatted_chats,
        "sender_online": sender_online,
        "driver_online": driver_online,
        "receiver_online": receiver_online
    })


@app.route("/api/admin/check-updates")
@login_required
def check_admin_updates():
    if session.get("role") != "admin":
        return jsonify({"error": "Unauthorized"}), 403
        
    conn = db()
    c = conn.cursor()
    
    # Count pending drivers and pending reports
    pending_drivers = get_count(c, "SELECT COUNT(*) FROM users WHERE role = 'driver' AND status = 'Pending'")
    pending_reports = get_count(c, "SELECT COUNT(*) FROM reports WHERE status = 'Pending'")
    
    conn.close()
    
    return jsonify({
        "pending_drivers": pending_drivers,
        "pending_reports": pending_reports
    })

@app.route("/api/sender/check-status")
@login_required
def check_sender_status():
    if session.get("role") != "sender":
        return jsonify({"error": "Unauthorized"}), 403
        
    conn = db()
    c = conn.cursor()
    
    # Get all delivery statuses for this sender
    deliveries = execute_query(c, "SELECT id, status, driver_id FROM deliveries WHERE sender_id = ?", (session["user_id"],)).fetchall()
    conn.close()
    
    # Format as a dictionary {delivery_id: status}
    status_map = {d["id"]: d["status"] for d in deliveries}
    
    return jsonify({"statuses": status_map})


# 2. Edit Staff / Manager
@app.route("/admin/users/<int:user_id>/edit/staff", methods=["GET", "POST"])
@login_required
def admin_edit_staff(user_id):
    if session.get("role") != "admin":
        return redirect(url_for("dashboard"))

    conn = db()
    c = conn.cursor()
    user = execute_query(c, "SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        username = request.form.get("username", "").strip()
        phone = request.form.get("phone", "").strip()
        id_number = request.form.get("id_number", "").strip()
        gender = request.form.get("gender", "").strip()
        station_id = request.form.get("station_id", "")
        
        execute_query(c, """
            UPDATE users 
            SET full_name = ?, username = ?, phone = ?, id_number = ?, gender = ?, station_id = ?
            WHERE id = ?
        """, (full_name, username, phone, id_number, gender, station_id, user_id))
        
        conn.commit()
        conn.close()
        flash("Staff details updated.", "success")
        return redirect(url_for("admin_users"))

    stations = execute_query(c, "SELECT * FROM stations ORDER BY name ASC").fetchall()
    conn.close()
    return render_template("admin_edit_staff.html", title="Edit Staff", user=user, stations=stations)

# 3. Edit Driver
@app.route("/admin/users/<int:user_id>/edit/driver", methods=["GET", "POST"])
@login_required
def admin_edit_driver(user_id):
    if session.get("role") != "admin":
        return redirect(url_for("dashboard"))

    conn = db()
    c = conn.cursor()
    user = execute_query(c, "SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        phone = request.form.get("phone", "").strip()
        status = request.form.get("status", "").strip()
        
        execute_query(c, """
            UPDATE users 
            SET full_name = ?, phone = ?, status = ?
            WHERE id = ?
        """, (full_name, phone, status, user_id))
        
        conn.commit()
        conn.close()
        flash("Driver details updated.", "success")
        return redirect(url_for("admin_drivers"))

    conn.close()
    return render_template("admin_edit_driver.html", title="Edit Driver", user=user)

# 4. Edit Sender
@app.route("/admin/users/<int:user_id>/edit/sender", methods=["GET", "POST"])
@login_required
def admin_edit_sender(user_id):
    if session.get("role") != "admin":
        return redirect(url_for("dashboard"))

    conn = db()
    c = conn.cursor()
    user = execute_query(c, "SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        phone = request.form.get("phone", "").strip()
        town = request.form.get("town", "").strip()
        
        execute_query(c, """
            UPDATE users 
            SET full_name = ?, phone = ?, town = ?
            WHERE id = ?
        """, (full_name, phone, town, user_id))
        
        conn.commit()
        conn.close()
        flash("Sender details updated.", "success")
        return redirect(url_for("admin_senders"))

    conn.close()
    return render_template("admin_edit_sender.html", title="Edit Sender", user=user)


@app.route("/driver/status", methods=["GET", "POST"])
def driver_status():
    status_data = None
    if request.method == "POST":
        phone = request.form.get("phone", "").strip()
        
        conn = db()
        c = conn.cursor()
        # Look up the driver by phone number
        user = execute_query(c, "SELECT * FROM users WHERE phone = ? AND role = 'driver'", (phone,)).fetchone()
        conn.close()
        
        if user:
            status_data = user
        else:
            flash("No driver application found with that phone number.", "danger")
            
    return render_template("driver_status.html", title="Check Application Status", status_data=status_data)


@app.route("/logout")
def logout():
    # ✅ Clear their online status immediately so others see them as offline
    if session.get("user_id"):
        try:
            conn = db()
            c = conn.cursor()
            execute_query(c, "UPDATE users SET last_active = NULL WHERE id = ?", (session["user_id"],))
            conn.commit()
            conn.close()
        except Exception as e:
            print(f"Logout update error: {e}")

    session.clear()
    flash("Logged out successfully.", "success")
    return redirect(url_for("login"))


@app.route("/sender/download-dbox")
@login_required
def download_dbox():
    if session.get("role") != "sender":
        return redirect(url_for("dashboard"))

    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.pdfgen import canvas
    from reportlab.lib.units import mm
    from reportlab.lib import colors
    from io import BytesIO
    from flask import send_file

    # Create a buffer to hold the PDF data
    buffer = BytesIO()
    
    # ✅ Use LANDSCAPE A4 so it covers the whole page width
    p = canvas.Canvas(buffer, pagesize=landscape(A4))
    width, height = landscape(A4)

    # 1. Draw a professional, thick dashed border for cutting
    p.setStrokeColor(colors.HexColor('#0d1f46'))
    p.setLineWidth(3)
    p.setDash(15, 10) 
    
    # Cover almost the entire page (leaving a 10mm margin)
    margin = 10 * mm
    p.rect(margin, margin, width - (2 * margin), height - (2 * margin))

    # 2. Draw the MASSIVE 'D' in the center
    p.setFillColor(colors.HexColor('#0d1f46'))
    p.setFont("Helvetica-Bold", 400) # Huge font
    # Move it up slightly to make room for the banner below
    p.drawCentredString(width / 2, (height / 2) - 30 * mm, "D")

    # 3. Draw the Yellow KAX Banner
    banner_width = width - (40 * mm) # Banner stretches across most of the page
    banner_height = 25 * mm
    banner_x = (width - banner_width) / 2
    banner_y = 45 * mm # Positioned above the bottom border
    
    p.setFillColor(colors.HexColor('#ffe500'))
    p.rect(banner_x, banner_y, banner_width, banner_height, fill=1, stroke=0)
    
    # 4. Draw the KAX Text inside the banner
    p.setFillColor(colors.HexColor('#0d1f46'))
    p.setFont("Helvetica-Bold", 40) # Large corporate text
    # Center the text vertically in the yellow banner
    p.drawCentredString(width / 2, banner_y + 8 * mm, "KAX DELIVERY SERVICES")

    # 5. Draw the Subtitle at the very bottom
    p.setFillColor(colors.HexColor('#667085'))
    p.setFont("Helvetica", 18)
    p.drawCentredString(width / 2, 30 * mm, "Official Sender Identification Placard")

    # Finalize the PDF
    p.showPage()
    p.save()

    buffer.seek(0)
    return send_file(
        buffer,
        as_attachment=True,
        download_name="KAX_D_Box_Placard.pdf",
        mimetype='application/pdf'
    )

@app.route("/dashboard")
@login_required
def dashboard():
    role = session.get("role")
    if role == "admin":
        return redirect(url_for("admin_dashboard"))
    elif role == "driver":
        return redirect(url_for("driver_dashboard"))
    elif role == "sender":
        return redirect(url_for("sender_dashboard"))
    elif role in ["staff", "manager"]:
        return redirect(url_for("staff_dashboard")) # ✅ NEW
    return redirect(url_for("login"))



@app.route("/admin/reset-password/<int:user_id>", methods=["POST"])
@login_required
def admin_reset_password(user_id):
    if session.get("role") not in ["admin", "staff", "manager"]:
        return redirect(url_for("dashboard"))

    new_password = request.form.get("new_password", "").strip()
    if not new_password:
        flash("Password cannot be empty.", "danger")
        return redirect(request.referrer or url_for("admin_users"))

    conn = db()
    c = conn.cursor()
    execute_query(c, "UPDATE users SET password_hash = ? WHERE id = ?", (generate_password_hash(new_password), user_id))
    conn.commit()
    conn.close()
    
    flash("Password reset successfully.", "success")
    return redirect(request.referrer or url_for("admin_users"))

@app.route("/change-password", methods=["GET", "POST"])
@login_required
def change_password():
    if request.method == "POST":
        current_password = request.form.get("current_password", "")
        new_password = request.form.get("new_password", "")
        
        conn = db()
        c = conn.cursor()
        user = execute_query(c, "SELECT * FROM users WHERE id = ?", (session["user_id"],)).fetchone()
        
        if not check_password_hash(user["password_hash"], current_password):
            flash("Current password is incorrect.", "danger")
        elif len(new_password) < 6:
            flash("New password must be at least 6 characters.", "danger")
        else:
            execute_query(c, "UPDATE users SET password_hash = ? WHERE id = ?", (generate_password_hash(new_password), session["user_id"]))
            conn.commit()
            flash("Your password has been updated successfully!", "success")
            conn.close()
            return redirect(url_for("dashboard"))
            
        conn.close()
        
    return render_template("change_password.html", title="Change Password")


@app.route("/driver/delivery/<int:delivery_id>/report", methods=["POST"])
@login_required
def report_sender(delivery_id):
    if session.get("role") != "driver":
        return redirect(url_for("dashboard"))

    reason = request.form.get("reason", "").strip()
    if not reason:
        flash("Please provide a reason for the report.", "danger")
        return redirect(url_for("driver_dashboard"))

    conn = db()
    c = conn.cursor()

    # Find the delivery to get the sender_id
    delivery = execute_query(c, "SELECT sender_id FROM deliveries WHERE id = ? AND driver_id = ?", (delivery_id, session["user_id"])).fetchone()
    
    if delivery:
        execute_query(c, """
            INSERT INTO reports (delivery_id, reporter_id, reported_user_id, reason)
            VALUES (?, ?, ?, ?)
        """, (delivery_id, session["user_id"], delivery["sender_id"], reason))
        conn.commit()
        flash("Report submitted. Our Admin team will review this immediately.", "warning")
        
    conn.close()
    return redirect(url_for("driver_dashboard"))

@app.route("/admin/reports")
@login_required
def admin_reports():
    if session.get("role") not in ["admin", "staff", "manager"]:
        return redirect(url_for("dashboard"))

    conn = db()
    c = conn.cursor()
    

    reports = execute_query(c, """
        SELECT r.*, 
               rep.full_name as reporter_name,
               bad.full_name as reported_name,
               bad.phone as reported_phone, -- ✅ ADDED
               bad.is_banned as is_banned,  -- ✅ ADDED
               d.item_description
        FROM reports r
        JOIN users rep ON rep.id = r.reporter_id
        JOIN users bad ON bad.id = r.reported_user_id
        LEFT JOIN deliveries d ON d.id = r.delivery_id
        ORDER BY r.created_at DESC
    """).fetchall()

    
    conn.close()
    return render_template("admin_reports.html", title="User Reports", reports=reports)


@app.route("/admin/users/<int:user_id>/ban", methods=["POST"])
@login_required
def ban_user(user_id):
    if session.get("role") not in ["admin", "staff", "manager"]:
        return redirect(url_for("dashboard"))

    # Prevent admin from banning themselves
    if user_id == session["user_id"]:
        flash("You cannot ban your own account!", "danger")
        return redirect(url_for("admin_reports"))

    conn = db()
    c = conn.cursor()
    
    # Toggle ban status
    user = execute_query(c, "SELECT is_banned, full_name FROM users WHERE id = ?", (user_id,)).fetchone()
    
    if user:
        new_status = 0 if user["is_banned"] == 1 else 1
        execute_query(c, "UPDATE users SET is_banned = ? WHERE id = ?", (new_status, user_id))
        
        # ✅ Define 'action' BEFORE using it in log_action
        action = "banned" if new_status == 1 else "unbanned"
        
        # ✅ Use 'action' instead of 'action_word'
        log_action(c, "BAN_USER", f"Admin {action} user #{user_id}")
        
        conn.commit()
        
        flash(f"User '{user['full_name']}' has been {action}.", "success")
        
    conn.close()
    return redirect(url_for("admin_reports"))

@app.route("/admin/reports/<int:report_id>/resolve", methods=["POST"])
@login_required
def resolve_report(report_id):
    if session.get("role") not in ["admin", "staff", "manager"]:
        return redirect(url_for("dashboard"))
        
    conn = db()
    c = conn.cursor()
    execute_query(c, "DELETE FROM reports WHERE id = ?", (report_id,))
    conn.commit()
    conn.close()
    
    flash("Report resolved and removed.", "success")
    return redirect(url_for("admin_reports"))

@app.route("/sender/dashboard")
@login_required
def sender_dashboard():
    """Dashboard for senders to see their requested deliveries."""
    if session.get("role") != "sender":
        return redirect(url_for("dashboard"))

    conn = db()
    c = conn.cursor()

    # Get all deliveries requested by this sender
    deliveries = execute_query(c, """
        SELECT d.*, 
               u.full_name as driver_name,
               u.phone as driver_phone
        FROM deliveries d
        LEFT JOIN users u ON u.id = d.driver_id
        WHERE d.sender_id = ?
        ORDER BY d.created_at DESC
    """, (session["user_id"],)).fetchall()

    conn.close()

    return render_template("sender_dashboard.html", 
                           title="My Deliveries", 
                           deliveries=deliveries)


@app.route("/sender/request", methods=["GET", "POST"])
@login_required
def sender_request():
    """Page for senders to create a new delivery request."""
    if session.get("role") != "sender":
        # Temporary hack: Let admins test it too
        if session.get("role") not in ["admin", "staff", "manager"]:
            flash("Only senders can create delivery requests.", "danger")
            return redirect(url_for("dashboard"))

    conn = db()
    c = conn.cursor()


    if request.method == "POST":
        receiver_phone = request.form.get("receiver_phone", "").strip()
        item_description = request.form.get("item_description", "").strip()
        weight_range = request.form.get("weight_range", "").strip()
        pickup_address = request.form.get("pickup_address", "").strip() 
        dropoff_address = request.form.get("dropoff_address", "").strip() 
        delivery_type = request.form.get("delivery_type", "Within Town").strip() # ✅ NEW

        if not receiver_phone or not item_description or not weight_range or not pickup_address or not dropoff_address:
            flash("All fields are required.", "danger")
        else:
            price_row = execute_query(c, "SELECT price FROM pricing WHERE weight_range = ?", (weight_range,)).fetchone()
            
            if not price_row:
                flash("Invalid weight range selected.", "danger")
            else:
                base_fee = float(price_row["price"] if isinstance(price_row, dict) else price_row[0])
                
                # ✅ Calculate final fee based on delivery type
                if delivery_type == "Between Towns":
                    delivery_fee = base_fee * 2.5 # Example multiplier
                elif delivery_type == "Express Delivery":
                    delivery_fee = base_fee * 1.5
                else:
                    delivery_fee = base_fee

                import random
                import string
                code = "KAX-" + ''.join(random.choices(string.digits, k=4))
                
                existing = execute_query(c, "SELECT id FROM deliveries WHERE receiver_code = ?", (code,)).fetchone()
                while existing:
                    code = "KAX-" + ''.join(random.choices(string.digits, k=4))
                    existing = execute_query(c, "SELECT id FROM deliveries WHERE receiver_code = ?", (code,)).fetchone()

                # ✅ Get the new ID for both SQLite and Postgres
                if os.environ.get("DATABASE_URL"):
                    # Postgres
                    execute_query(c, """
                        INSERT INTO deliveries (
                            sender_id, receiver_phone, item_description, weight_range,
                            delivery_fee, receiver_code, pickup_address, dropoff_address, delivery_type
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id
                    """, (
                        session["user_id"], receiver_phone, item_description, weight_range,
                        delivery_fee, code, pickup_address, dropoff_address, delivery_type
                    ))
                    new_id = c.fetchone()["id"]
                else:
                    # SQLite
                    execute_query(c, """
                        INSERT INTO deliveries (
                            sender_id, receiver_phone, item_description, weight_range,
                            delivery_fee, receiver_code, pickup_address, dropoff_address, delivery_type
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        session["user_id"], receiver_phone, item_description, weight_range,
                        delivery_fee, code, pickup_address, dropoff_address, delivery_type
                    ))
                    new_id = c.lastrowid

                conn.commit()
                # ✅ Redirect to the new success page
                return redirect(url_for("sender_success", delivery_id=new_id))




    # Get available pricing options for the dropdown
    prices = execute_query(c, "SELECT * FROM pricing ORDER BY price ASC").fetchall()
    conn.close()

    return render_template("sender_request.html", title="Request Delivery", prices=prices)

@app.route("/sender/success/<int:delivery_id>")
@login_required
def sender_success(delivery_id):
    if session.get("role") != "sender":
        return redirect(url_for("dashboard"))
        
    conn = db()
    c = conn.cursor()
    delivery = execute_query(c, "SELECT * FROM deliveries WHERE id = ? AND sender_id = ?", (delivery_id, session["user_id"])).fetchone()
    conn.close()

    if not delivery:
        flash("Delivery not found.", "danger")
        return redirect(url_for("sender_dashboard"))

    return render_template("sender_success.html", title="Request Successful", delivery=delivery)


import csv
from io import StringIO
from flask import make_response

def build_csv_response(rows, columns, filename):
    """Build a Flask CSV download response.
    `columns` = list of (key, header) tuples. `rows` = list of dicts."""
    si = StringIO()
    si.write('\ufeff')  # BOM so Excel opens UTF-8 correctly
    writer = csv.writer(si)
    writer.writerow([header for _, header in columns])
    for row in rows:
        out = []
        for key, _ in columns:
            val = row.get(key) if isinstance(row, dict) else None
            out.append("" if val is None else str(val))
        writer.writerow(out)
    response = make_response(si.getvalue())
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    response.headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response

def _export_filename(prefix):
    from datetime import datetime
    ts = datetime.now().strftime("%Y-%m-%d_%H-%M")
    return f"{prefix}_{ts}.csv"


@app.route("/admin/financials")
@login_required
def admin_financials():
    if session.get("role") not in ["admin", "staff", "manager"]:
        return redirect(url_for("dashboard"))

    conn = db()
    c = conn.cursor()

    # Total revenue = sum of all delivered delivery fees
    total_revenue = get_count(c, """
        SELECT COALESCE(SUM(delivery_fee), 0) FROM deliveries WHERE status = 'Delivered'
    """)

    # Total commission earned by KAX (40% of delivered fees)
    total_commission_earned = get_count(c, """
        SELECT COALESCE(SUM(delivery_fee * 0.40), 0)
        FROM deliveries WHERE status = 'Delivered'
    """)

    # Commission still owed by drivers (delivered, not yet paid)
    commission_owed = get_count(c, """
        SELECT COALESCE(SUM(delivery_fee * 0.40), 0)
        FROM deliveries WHERE status = 'Delivered' AND commission_paid = 0
    """)

    # Commission already paid by drivers
    commission_paid = get_count(c, """
        SELECT COALESCE(SUM(delivery_fee * 0.40), 0)
        FROM deliveries WHERE status = 'Delivered' AND commission_paid = 1
    """)

    # Driver payout = 60% of delivered fees (what drivers keep)
    driver_payout = get_count(c, """
        SELECT COALESCE(SUM(delivery_fee * 0.60), 0)
        FROM deliveries WHERE status = 'Delivered'
    """)

    # Status breakdown
    status_counts = execute_query(c, """
        SELECT status, COUNT(*) as cnt FROM deliveries GROUP BY status
    """).fetchall()
    status_map = {r["status"]: r["cnt"] for r in status_counts}

    conn.close()

    return render_template(
        "admin_financials.html",
        title="Financial Dashboard",
        total_revenue=total_revenue,
        total_commission_earned=total_commission_earned,
        commission_owed=commission_owed,
        commission_paid=commission_paid,
        driver_payout=driver_payout,
        status_map=status_map,
    )


@app.route("/reset-password", methods=["GET", "POST"])
def reset_password():
    if request.method == "POST":
        phone = request.form.get("phone", "").strip()
        security_word = request.form.get("security_word", "").strip()
        new_password = request.form.get("new_password", "")
        
        conn = db()
        c = conn.cursor()
        user = execute_query(c, "SELECT * FROM users WHERE phone = ?", (phone,)).fetchone()
        
        if user and user.get("security_word") == security_word:
            execute_query(c, "UPDATE users SET password_hash = ? WHERE id = ?", (generate_password_hash(new_password), user["id"]))
            conn.commit()
            conn.close()
            flash("Password reset successfully! You can now log in.", "success")
            return redirect(url_for("login"))
        else:
            conn.close()
            flash("Invalid phone number or security word.", "danger")
            
    return render_template("reset_password.html", title="Reset Password")


@app.route("/sender/print-dbox")
@login_required
def print_dbox():
    if session.get("role") != "sender":
        return redirect(url_for("dashboard"))
    return render_template("print_dbox.html", title="Print D-Box")
@app.route("/admin/commissions/<int:driver_id>/reward", methods=["POST"])
@login_required
def reward_driver(driver_id):
    if session.get("role") != "admin":
        return redirect(url_for("dashboard"))

    conn = db()
    c = conn.cursor()
    
    # Mark as paid but don't take the money (effectively 100% commission for the driver)
    execute_query(c, """
        UPDATE deliveries 
        SET commission_paid = 1 
        WHERE driver_id = ? AND status = 'Delivered' AND commission_paid = 0
    """, (driver_id,))
    
    # Optional: Send an automated chat to the driver or flash message
    
    conn.commit()
    conn.close()
    
    flash("Driver rewarded! Their commission is cleared for the week.", "success")
    return redirect(url_for("admin_commissions"))


@app.route("/admin/customers/<int:user_id>/award", methods=["POST"])
@login_required
def award_customer(user_id):
    if session.get("role") != "admin":
        return redirect(url_for("dashboard"))

    # Here, you could add a credit to their account, or just log it.
    # For now, let's just flash a success message.
    conn = db()
    c = conn.cursor()
    user = execute_query(c, "SELECT full_name FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()
    
    flash(f"🏆 Prize awarded to {user['full_name']}! (Please contact them to deliver the prize).", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/export/deliveries")
@login_required
def export_deliveries_csv():
    if session.get("role") not in ["admin", "staff", "manager"]:
        return redirect(url_for("dashboard"))

    conn = db()
    c = conn.cursor()
    rows = execute_query(c, """
        SELECT d.id, d.created_at, d.status,
               s.full_name AS sender_name, s.phone AS sender_phone,
               dr.full_name AS driver_name, dr.phone AS driver_phone,
               d.receiver_phone, d.item_description, d.weight_range,
               d.pickup_address, d.dropoff_address,
               d.delivery_fee, d.receiver_code,
               d.picked_up_at, d.delivered_at
        FROM deliveries d
        LEFT JOIN users s  ON s.id  = d.sender_id
        LEFT JOIN users dr ON dr.id = d.driver_id
        ORDER BY d.created_at DESC
    """).fetchall()
    conn.close()

    columns = [
        ("id", "ID"),
        ("created_at", "Created"),
        ("status", "Status"),
        ("sender_name", "Sender"),
        ("sender_phone", "Sender Phone"),
        ("driver_name", "Driver"),
        ("driver_phone", "Driver Phone"),
        ("receiver_phone", "Receiver Phone"),
        ("item_description", "Item"),
        ("weight_range", "Weight"),
        ("pickup_address", "Pickup Address"),
        ("dropoff_address", "Drop-off Address"),
        ("delivery_fee", "Fee (N$)"),
        ("receiver_code", "Receiver Code"),
        ("picked_up_at", "Picked Up"),
        ("delivered_at", "Delivered"),
    ]
    return build_csv_response(rows, columns, _export_filename("deliveries"))


@app.route("/admin/export/commissions")
@login_required
def export_commissions_csv():
    if session.get("role") not in ["admin", "staff", "manager"]:
        return redirect(url_for("dashboard"))

    conn = db()
    c = conn.cursor()
    rows = execute_query(c, """
        SELECT u.full_name AS driver_name, u.phone,
               COUNT(d.id) AS deliveries_count,
               COALESCE(SUM(d.delivery_fee), 0) AS gross,
               COALESCE(SUM(d.delivery_fee * 0.40), 0) AS commission,
               COALESCE(SUM(CASE WHEN d.commission_paid = 1 THEN d.delivery_fee * 0.40 ELSE 0 END), 0) AS paid,
               COALESCE(SUM(CASE WHEN d.commission_paid = 0 THEN d.delivery_fee * 0.40 ELSE 0 END), 0) AS owed
        FROM users u
        LEFT JOIN deliveries d
               ON d.driver_id = u.id AND d.status = 'Delivered'
        WHERE u.role = 'driver'
        GROUP BY u.id
        ORDER BY owed DESC
    """).fetchall()
    conn.close()

    columns = [
        ("driver_name", "Driver"),
        ("phone", "Phone"),
        ("deliveries_count", "Delivered"),
        ("gross", "Gross Fees (N$)"),
        ("commission", "Commission (N$)"),
        ("paid", "Paid (N$)"),
        ("owed", "Owed (N$)"),
    ]
    return build_csv_response(rows, columns, _export_filename("commissions"))


@app.route("/admin/export/financials")
@login_required
def export_financials_csv():
    if session.get("role") not in ["admin", "staff", "manager"]:
        return redirect(url_for("dashboard"))

    conn = db()
    c = conn.cursor()
    rows = execute_query(c, """
        SELECT id, created_at, delivered_at, item_description,
               delivery_fee,
               delivery_fee * 0.40 AS commission,
               delivery_fee * 0.60 AS driver_share,
               CASE WHEN commission_paid = 1 THEN 'Paid' ELSE 'Owed' END AS commission_status
        FROM deliveries
        WHERE status = 'Delivered'
        ORDER BY delivered_at DESC
    """).fetchall()
    conn.close()

    columns = [
        ("id", "ID"),
        ("created_at", "Created"),
        ("delivered_at", "Delivered"),
        ("item_description", "Item"),
        ("delivery_fee", "Fee (N$)"),
        ("commission", "KAX Commission (N$)"),
        ("driver_share", "Driver Share (N$)"),
        ("commission_status", "Commission Status"),
    ]
    return build_csv_response(rows, columns, _export_filename("financials"))

@app.route("/admin/deliveries")
@login_required
def admin_deliveries():
    if session.get("role") not in ["admin", "staff", "manager"]:
        return redirect(url_for("dashboard"))

    conn = db()
    c = conn.cursor()
    deliveries = execute_query(c, """
        SELECT d.*, s.full_name AS sender_name, dr.full_name AS driver_name
        FROM deliveries d
        LEFT JOIN users s  ON s.id  = d.sender_id
        LEFT JOIN users dr ON dr.id = d.driver_id
        ORDER BY d.created_at DESC
    """).fetchall()
    conn.close()

    return render_template("admin_deliveries.html",
                           title="All Deliveries",
                           deliveries=deliveries)


# =============================================
# STAFF & MANAGER MANAGEMENT
# =============================================

@app.route("/admin/users")
@login_required
def admin_users():
    if session.get("role") not in ["admin", "staff", "manager"]:
        return redirect(url_for("dashboard"))

    conn = db()
    c = conn.cursor()
    # Get all users EXCEPT drivers and senders (to focus on staff)
    users = execute_query(c, """
        SELECT * FROM users 
        WHERE role IN ('admin', 'manager', 'staff')
        ORDER BY role ASC, created_at DESC
    """).fetchall()
    conn.close()

    return render_template("admin_users.html", title="Manage Staff", users=users)



@app.route("/admin/users/<int:user_id>/permissions", methods=["GET", "POST"])
@login_required
def admin_user_permissions(user_id):
    if session.get("role") not in ["admin", "staff", "manager"]:
        return redirect(url_for("dashboard"))

    conn = db()
    c = conn.cursor()

    user = execute_query(c, "SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if not user:
        conn.close()
        flash("User not found.", "danger")
        return redirect(url_for("admin_users"))

    if request.method == "POST":
        # Clear existing permissions
        execute_query(c, "DELETE FROM page_permissions WHERE user_id = ?", (user_id,))
        
        # Save new permissions
        for page_key in SENSITIVE_PAGES:
            if request.form.get(page_key):
                execute_query(c, "INSERT INTO page_permissions (user_id, page_key, can_view) VALUES (?, ?, 1)", (user_id, page_key))
        
        conn.commit()
        conn.close()
        flash(f"Permissions updated for {user['full_name']}.", "success")
        return redirect(url_for("admin_users"))

    # Get existing permissions for the checkboxes
    perms = execute_query(c, "SELECT page_key FROM page_permissions WHERE user_id = ?", (user_id,)).fetchall()
    user_perms = [p["page_key"] for p in perms]
    
    conn.close()
    
    return render_template("admin_user_permissions.html", 
                           title="Edit Permissions", 
                           user=user, 
                           sensitive_pages=SENSITIVE_PAGES,
                           user_perms=user_perms)


@app.route("/admin/deliveries/<int:delivery_id>/delete", methods=["POST"])
@login_required
def admin_delete_delivery(delivery_id):
    if session.get("role") not in ["admin", "staff", "manager"]:
        return redirect(url_for("dashboard"))

    conn = db()
    c = conn.cursor()
    # Delete chat first (foreign key), then delivery
    execute_query(c, "DELETE FROM delivery_chat WHERE delivery_id = ?", (delivery_id,))
    execute_query(c, "DELETE FROM deliveries WHERE id = ?", (delivery_id,))
    conn.commit()
    conn.close()

    flash("Delivery deleted.", "success")
    return redirect(url_for("admin_deliveries"))


@app.route("/admin/settings", methods=["GET", "POST"])
@login_required
def admin_settings():
    if session.get("role") not in ["admin", "staff", "manager"]:
        return redirect(url_for("dashboard"))

    conn = db()
    c = conn.cursor()

    if request.method == "POST":
        support_phone = request.form.get("support_phone", "").strip()
        support_email = request.form.get("support_email", "").strip()
        
        # Save or Update
        execute_query(c, "INSERT INTO settings (key, value) VALUES ('support_phone', ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (support_phone,))
        execute_query(c, "INSERT INTO settings (key, value) VALUES ('support_email', ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (support_email,))
        
        conn.commit()
        flash("Support settings updated.", "success")
        return redirect(url_for("admin_settings"))

    # Fetch current settings
    phone_row = execute_query(c, "SELECT value FROM settings WHERE key = 'support_phone'").fetchone()
    email_row = execute_query(c, "SELECT value FROM settings WHERE key = 'support_email'").fetchone()
    
    current_phone = phone_row["value"] if phone_row else ""
    current_email = email_row["value"] if email_row else ""
    conn.close()

    return render_template("admin_settings.html", title="System Settings", current_phone=current_phone, current_email=current_email)



@app.route("/admin/deliveries/<int:delivery_id>/edit", methods=["GET", "POST"])
@login_required
def admin_edit_delivery(delivery_id):
    if session.get("role") not in ["admin", "staff", "manager"]:
        return redirect(url_for("dashboard"))

    conn = db()
    c = conn.cursor()

    delivery = execute_query(c, "SELECT * FROM deliveries WHERE id = ?", (delivery_id,)).fetchone()
    if not delivery:
        conn.close()
        flash("Delivery not found.", "danger")
        return redirect(url_for("admin_deliveries"))

    if request.method == "POST":
        status = request.form.get("status", "").strip()
        item_description = request.form.get("item_description", "").strip()
        pickup_address = request.form.get("pickup_address", "").strip()
        dropoff_address = request.form.get("dropoff_address", "").strip()
        delivery_fee = request.form.get("delivery_fee", "").strip()

        if not status or not item_description:
            flash("Status and item description are required.", "danger")
        else:
            try:
                fee_val = float(delivery_fee) if delivery_fee else delivery["delivery_fee"]
            except ValueError:
                fee_val = delivery["delivery_fee"]

            execute_query(c, """
                UPDATE deliveries
                SET status = ?, item_description = ?, pickup_address = ?,
                    dropoff_address = ?, delivery_fee = ?
                WHERE id = ?
            """, (status, item_description, pickup_address,
                  dropoff_address, fee_val, delivery_id))
            conn.commit()
            conn.close()
            flash("Delivery updated.", "success")
            return redirect(url_for("admin_deliveries"))

    conn.close()
    return render_template("admin_edit_delivery.html",
                           title="Edit Delivery",
                           delivery=delivery)


# @app.route("/admin/deliveries/<int:delivery_id>/delete", methods=["POST"])
# @login_required
# def admin_delete_delivery(delivery_id):
#     if session.get("role") not in ["admin", "staff", "manager"]:
#         return redirect(url_for("dashboard"))

#     conn = db()
#     c = conn.cursor()
#     # Delete chat first (foreign key), then delivery
#     execute_query(c, "DELETE FROM delivery_chat WHERE delivery_id = ?", (delivery_id,))
#     execute_query(c, "DELETE FROM deliveries WHERE id = ?", (delivery_id,))
#     conn.commit()
#     conn.close()

#     flash("Delivery deleted.", "success")
#     return redirect(url_for("admin_deliveries"))



@app.route("/admin")
@login_required
def admin_dashboard():
    # ✅ Strict check: If not logged in or not an admin, kick them out
    if not session.get("user_id") or session.get("role") != "admin":
        flash("Please log in as an Admin to access this page.", "danger")
        return redirect(url_for("login"))
        
    conn = db()
    c = conn.cursor()
    
    total_senders = get_count(c, "SELECT COUNT(*) FROM users WHERE role = 'sender'")
    pending_drivers = get_count(c, "SELECT COUNT(*) FROM users WHERE role = 'driver' AND status = 'Pending'")

    # Total unique visitors today
    today = datetime.now().strftime("%Y-%m-%d")
    visitors_today = get_count(c, "SELECT COUNT(*) FROM visitors WHERE visit_date = ?", (today,))
    
    # Total visitors all time
    total_visitors = get_count(c, "SELECT COUNT(*) FROM visitors")

    
    # Simple check for deliveries table
    try:
        total_deliveries = get_count(c, "SELECT COUNT(*) FROM deliveries")
    except:
        total_deliveries = 0


    # ✅ Top 3 Drivers by Deliveries
    top_drivers = execute_query(c, """
        SELECT u.full_name, COUNT(d.id) as total_delivered
        FROM users u
        JOIN deliveries d ON d.driver_id = u.id
        WHERE d.status = 'Delivered'
        GROUP BY u.id
        ORDER BY total_delivered DESC
        LIMIT 3
    """).fetchall()

    # ✅ Top 3 Senders by Deliveries


    top_senders = execute_query(c, """
        SELECT u.id as user_id, u.full_name, COUNT(d.id) as total_sent
        FROM users u
        JOIN deliveries d ON d.sender_id = u.id
        GROUP BY u.id
        ORDER BY total_sent DESC
        LIMIT 3
    """).fetchall()


    
    conn.close()
    
    return render_template("admin.html",
                            title="Admin Dashboard",
                            total_senders=total_senders, 
                            visitors_today = visitors_today,
                            total_visitors = total_visitors,
                            pending_drivers=pending_drivers, 
                            total_deliveries=total_deliveries,
                            top_drivers=top_drivers, top_senders=top_senders)


@app.route("/register/driver", methods=["GET", "POST"])
def register_driver():
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")
        security_word = request.form.get("security_word", "").strip()
        
        profile_photo = request.files.get("profile_photo")
        id_photo = request.files.get("id_photo")
        license_photo = request.files.get("license_photo")
        
        if not full_name or not phone or not password or not security_word:
            flash("Name, phone, password, and security word are required.", "danger")
            return redirect(url_for("register_driver"))
            
        if not profile_photo or not id_photo or not license_photo:
            flash("You must upload your Photo, ID, and Driver's License.", "danger")
            return redirect(url_for("register_driver"))
        
        conn = db()
        c = conn.cursor()
        
        existing = execute_query(c, "SELECT id FROM users WHERE phone = ? OR username = ?", (phone, phone)).fetchone()
        if existing:
            flash("A user with this phone number already exists.", "danger")
            conn.close()
            return redirect(url_for("register_driver"))
            
        # ✅ CLOUDINARY UPLOAD LOGIC
        import os
        import cloudinary
        import cloudinary.uploader
        
        cloudinary.config(
            cloud_name=os.environ.get("CLOUDINARY_CLOUD_NAME"),
            api_key=os.environ.get("CLOUDINARY_API_KEY"),
            api_secret=os.environ.get("CLOUDINARY_API_SECRET"),
            secure=True
        )
        
        def upload_to_cloudinary(file, prefix):
            try:
                result = cloudinary.uploader.upload(file, folder="kax_drivers", public_id=f"{prefix}_{phone}")
                return result["secure_url"]
            except Exception as e:
                print(f"Cloudinary Error: {e}")
                return None

        profile_path = upload_to_cloudinary(profile_photo, "profile")
        id_path = upload_to_cloudinary(id_photo, "id")
        license_path = upload_to_cloudinary(license_photo, "license")

        if not profile_path or not id_path or not license_path:
            flash("Failed to upload images. Please try again.", "danger")
            conn.close()
            return redirect(url_for("register_driver"))

        execute_query(c, """
            INSERT INTO users (
                full_name, phone, username, password_hash, role, status,
                profile_photo_path, id_photo_path, license_path, security_word
            ) VALUES (?, ?, ?, ?, 'driver', 'Pending', ?, ?, ?, ?)
        """, (full_name, phone, phone, generate_password_hash(password), profile_path, id_path, license_path, security_word))
        
        conn.commit()
        conn.close()
        
        # ✅ Redirect to the new success page
        flash("Registration successful! Please review the next steps.", "success")
        return redirect(url_for("driver_registration_success", phone=phone))
        
    return render_template("register_driver.html")


def log_action(c, action, details=""):
    """Helper to record an action in the audit log."""
    try:
        execute_query(c, """
            INSERT INTO audit_log (user_id, action, details)
            VALUES (?, ?, ?)
        """, (session.get("user_id"), action, details))
    except Exception as e:
        print(f"Failed to log action: {e}")


@app.route("/admin/audit-log")
@login_required
def admin_audit_log():
    if session.get("role") != "admin":
        return redirect(url_for("dashboard"))

    conn = db()
    c = conn.cursor()
    logs = execute_query(c, """
        SELECT a.*, u.full_name as admin_name 
        FROM audit_log a
        LEFT JOIN users u ON u.id = a.user_id
        ORDER BY a.created_at DESC
        LIMIT 100
    """).fetchall()
    conn.close()
    return render_template("admin_audit_log.html", title="Audit Log", logs=logs)



@app.route("/admin/drivers")
@login_required
@page_required("admin_drivers")
def admin_drivers():
    if session.get("role") not in ["admin", "staff", "manager"]:
        return redirect(url_for("dashboard"))

    conn = db()
    c = conn.cursor()
    
    drivers = execute_query(c, "SELECT * FROM users WHERE role = 'driver' ORDER BY status ASC, created_at DESC").fetchall()
    conn.close()
    
    return render_template("admin_drivers.html", title="Drivers", drivers=drivers)

@app.route("/driver/registration-success")
def driver_registration_success():
    phone = request.args.get("phone", "")
    return render_template("driver_registration_success.html", title="Welcome to KAX", phone=phone)

@app.route("/driver/stations")
def driver_stations():
    conn = db()
    c = conn.cursor()
    stations = execute_query(c, "SELECT * FROM stations ORDER BY name ASC").fetchall()
    conn.close()
    return render_template("driver_stations.html", title="KAX Stations", stations=stations)

@app.route("/admin/drivers/<int:driver_id>/approve-1", methods=["POST"])
@login_required
def approve_driver_step1(driver_id):
    if session.get("role") not in ["admin", "manager", "staff"]:
        return redirect(url_for("dashboard"))
    conn = db()
    c = conn.cursor()
    # Step 1: Documents checked online. Now they must go to the station.
    execute_query(c, "UPDATE users SET status = 'Pending Face-to-Face', rejection_reason = NULL WHERE id = ?", (driver_id,))
    conn.commit()
    conn.close()
    flash("Step 1 Approved: Driver must now visit a KAX Station for face-to-face verification.", "success")
    return redirect(url_for("admin_drivers"))

@app.route("/admin/drivers/<int:driver_id>/approve-2", methods=["POST"])
@login_required
def approve_driver_step2(driver_id):
    if session.get("role") not in ["admin", "manager", "staff"]:
        return redirect(url_for("dashboard"))
    conn = db()
    c = conn.cursor()
    # Step 2: Face-to-face done. Fully approved.
    execute_query(c, "UPDATE users SET status = 'Approved', rejection_reason = NULL WHERE id = ?", (driver_id,))
    log_action(c, "APPROVE_DRIVER", f"Admin approved driver #{driver_id}") # ✅ ADDED
    conn.commit()
    conn.close()
    flash("Step 2 Approved: Driver is now fully verified and can accept deliveries.", "success")
    return redirect(url_for("admin_drivers"))

@app.route("/admin/drivers/<int:driver_id>/reject", methods=["POST"])
@login_required
def reject_driver(driver_id):
    if session.get("role") not in ["admin", "manager", "staff"]:
        return redirect(url_for("dashboard"))
        
    reason = request.form.get("reason", "").strip()
    requires_reupload = request.form.get("requires_reupload", "").strip()
    
    if not reason or not requires_reupload:
        flash("You must provide a reason and select what needs to be fixed.", "danger")
        return redirect(url_for("admin_drivers"))

    conn = db()
    c = conn.cursor()
    execute_query(c, "UPDATE users SET status = 'Rejected', rejection_reason = ?, requires_reupload = ? WHERE id = ?", (reason, requires_reupload, driver_id))
    log_action(c, "REJECT_DRIVER", f"Admin rejected driver #{driver_id}. Reason: {reason}")
    conn.commit()
    conn.close()
    flash("Driver rejected and reason saved.", "warning")
    return redirect(url_for("admin_drivers"))

@app.route("/driver/fix-application/<int:user_id>", methods=["POST"])
def driver_fix_application(user_id):
    conn = db()
    c = conn.cursor()
    user = execute_query(c, "SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    
    if not user:
        conn.close()
        return redirect(url_for("login"))

    req = user.get("requires_reupload")
    
    if req == 'name':
        new_name = request.form.get("full_name", "").strip()
        execute_query(c, "UPDATE users SET full_name = ? WHERE id = ?", (new_name, user_id))
    else:
        file = request.files.get(req)
        if file and file.filename:
            import os
            import cloudinary
            import cloudinary.uploader
            
            cloudinary.config(
                cloud_name=os.environ.get("CLOUDINARY_CLOUD_NAME"),
                api_key=os.environ.get("CLOUDINARY_API_KEY"),
                api_secret=os.environ.get("CLOUDINARY_API_SECRET"),
                secure=True
            )
            
            try:
                result = cloudinary.uploader.upload(file, folder="kax_drivers", public_id=f"fixed_{req}_{user['phone']}")
                db_path = result["secure_url"]
                
                if req == 'license_photo':
                    column_name = 'license_path'
                elif req == 'id_photo':
                    column_name = 'id_photo_path'
                elif req == 'profile_photo':
                    column_name = 'profile_photo_path'
                else:
                    column_name = req

                execute_query(c, f"UPDATE users SET {column_name} = ? WHERE id = ?", (db_path, user_id))
            except Exception as e:
                print(f"Cloudinary Error: {e}")

    execute_query(c, "UPDATE users SET status = 'Pending', rejection_reason = NULL, requires_reupload = NULL WHERE id = ?", (user_id,))
    conn.commit()
    conn.close()
    
    flash("Update submitted successfully! Our team will review it shortly.", "success")
    return redirect(url_for("driver_status"))

@app.route("/driver/dashboard")
@login_required
def driver_dashboard():
    if session.get("role") != "driver":
        return redirect(url_for("dashboard"))
        
    conn = db()
    c = conn.cursor()
    
    # 1. Pending (Available to accept)
    pending_deliveries = execute_query(c, """
        SELECT d.*, u.full_name as sender_name 
        FROM deliveries d
        JOIN users u ON u.id = d.sender_id
        WHERE d.status = 'Pending'
        ORDER BY d.created_at DESC
    """).fetchall()
    
    # 2. Active Deliveries (Accepted or PickedUp by ME)
    active_deliveries = execute_query(c, """
        SELECT d.*, u.full_name as sender_name 
        FROM deliveries d
        JOIN users u ON u.id = d.sender_id
        WHERE d.driver_id = ? AND d.status IN ('Accepted', 'PickedUp')
        ORDER BY d.delivery_order ASC, d.created_at DESC
    """, (session["user_id"],)).fetchall()

    # 3. Sorted Deliveries (Historical for ME)
    all_deliveries = execute_query(c, """
        SELECT d.*, u.full_name as sender_name
        FROM deliveries d
        JOIN users u ON u.id = d.sender_id
        WHERE d.status IN ('Delivered', 'Cancelled') AND d.driver_id = ?
        ORDER BY d.delivered_at DESC
    """, (session["user_id"],)).fetchall()

    # 4. Delivered & Financials
    delivered = execute_query(c, """
        SELECT * FROM deliveries 
        WHERE driver_id = ? AND status = 'Delivered'
        ORDER BY delivered_at DESC
    """, (session["user_id"],)).fetchall()

    total_earned = 0
    total_owed = 0
    for d in delivered:
        fee = float(d["delivery_fee"])
        total_earned += fee
        if d["commission_paid"] == 0:
            total_owed += (fee * 0.40)

    # 5. Stats Calculation
    stats = {
        "active": len(active_deliveries),
        "available": len(pending_deliveries),
        "delivered": len(delivered),
        "picked_up": len([d for d in delivered if d["picked_up_at"]]),
        "on_hold": len([d for d in active_deliveries if d["hold_status"] == 1]),
        # Skipped and Reported requires a separate log table, so we will set placeholders for now
        "skipped": 0, 
        "reported": 0  
    }

    conn.close()
    
    return render_template("driver_dashboard.html", 
                           title="Driver Dashboard", 
                           pending_deliveries=pending_deliveries,
                           active_deliveries=active_deliveries,
                           all_deliveries=all_deliveries,
                           delivered_deliveries=delivered,
                           total_earned=total_earned,
                           total_owed=total_owed,
                           stats=stats)

@app.route("/driver/delivery/<int:delivery_id>/reorder", methods=["POST"])
@login_required
def reorder_delivery(delivery_id):
    if session.get("role") != "driver":
        return redirect(url_for("dashboard"))
        
    new_order = request.form.get("delivery_order", "0")
    
    conn = db()
    c = conn.cursor()
    execute_query(c, "UPDATE deliveries SET delivery_order = ? WHERE id = ? AND driver_id = ?", 
                  (new_order, delivery_id, session["user_id"]))
    conn.commit()
    conn.close()
    
    flash("Delivery route updated.", "success")
    return redirect(url_for("driver_dashboard"))


@app.route("/driver/handbook")
@login_required
def driver_handbook():
    if session.get("role") != "driver":
        return redirect(url_for("dashboard"))
    return render_template("driver_handbook.html", title="Driver Handbook")


@app.route("/admin/chat-archive")
@login_required
def admin_chat_archive():
    if session.get("role") not in ["admin", "manager", "staff"]:
        return redirect(url_for("dashboard"))

    conn = db()
    c = conn.cursor()
    
    # ✅ Fetch EVERY single message sent in the system
    chats = execute_query(c, """
        SELECT c.*, d.item_description, 
               s.full_name as sender_name, 
               dr.full_name as driver_name
        FROM delivery_chat c
        JOIN deliveries d ON d.id = c.delivery_id
        JOIN users s ON s.id = d.sender_id
        LEFT JOIN users dr ON dr.id = d.driver_id
        ORDER BY c.created_at DESC
        LIMIT 200
    """).fetchall()
    
    conn.close()

    # Process local time for the logs
    from datetime import datetime, timedelta
    for chat in chats:
        if chat.get("created_at"):
            try:
                if isinstance(chat["created_at"], str):
                    raw_time = chat["created_at"].replace("T", " ").split(".")[0]
                    if len(raw_time) == 19:
                        dt = datetime.strptime(raw_time, "%Y-%m-%d %H:%M:%S")
                    else:
                        dt = datetime.strptime(raw_time, "%Y-%m-%d %H:%M")
                    chat["local_time"] = (dt + timedelta(hours=2)).strftime("%Y-%m-%d %H:%M")
                else:
                    chat["local_time"] = (chat["created_at"] + timedelta(hours=2)).strftime("%Y-%m-%d %H:%M")
            except Exception as e:
                chat["local_time"] = "Unknown"

    return render_template("admin_chat_archive.html", title="Chat Archive", chats=chats)






@app.route("/admin/users/<int:user_id>/delete", methods=["POST"])
@login_required
def admin_delete_user(user_id):
    if session.get("role") not in ["admin", "staff", "manager"]:
        return redirect(url_for("dashboard"))

    conn = db()
    c = conn.cursor()
    execute_query(c, "DELETE FROM users WHERE id = ?", (user_id,))
    log_action(c, "DELETE_USER", f"Admin deleted user #{user_id}")
    conn.commit()
    conn.close()
    
    flash("Staff account deleted.", "success")
    return redirect(url_for("admin_users"))

@app.route("/staff/dashboard")
@login_required
def staff_dashboard():
    if session.get("role") not in ["staff", "manager"]:
        return redirect(url_for("dashboard"))

    conn = db()
    c = conn.cursor()
    
    # Get some basic stats for the staff to see
    total_deliveries = get_count(c, "SELECT COUNT(*) FROM deliveries")
    pending_deliveries = get_count(c, "SELECT COUNT(*) FROM deliveries WHERE status = 'Pending'")
    active_deliveries = get_count(c, "SELECT COUNT(*) FROM deliveries WHERE status IN ('Accepted', 'PickedUp')")
    
    conn.close()
    
    return render_template("staff_dashboard.html", title="Staff Dashboard", 
                           total_deliveries=total_deliveries,
                           pending_deliveries=pending_deliveries,
                           active_deliveries=active_deliveries)


@app.route("/admin/users/create", methods=["GET", "POST"])
@login_required
def admin_create_user():
    if session.get("role") != "admin":
        return redirect(url_for("dashboard"))

    conn = db()
    c = conn.cursor()

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        username = request.form.get("username", "").strip()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")
        role = request.form.get("role", "staff")
        id_number = request.form.get("id_number", "").strip()
        gender = request.form.get("gender", "").strip()
        station_id = request.form.get("station_id", "")

        if not full_name or not username or not phone or not password or not id_number or not gender:
            flash("All text fields are required.", "danger")
            return redirect(url_for("admin_create_user"))

        existing = execute_query(c, "SELECT id FROM users WHERE phone = ? OR username = ?", (phone, username)).fetchone()
        if existing:
            flash("A user with this phone number or username already exists.", "danger")
            conn.close()
            return redirect(url_for("admin_create_user"))

        # ✅ CLOUDINARY UPLOAD LOGIC
        profile_path = None
        file = request.files.get("profile_photo")
        if file and file.filename:
            import os
            import cloudinary
            import cloudinary.uploader
            
            cloudinary.config(
                cloud_name=os.environ.get("CLOUDINARY_CLOUD_NAME"),
                api_key=os.environ.get("CLOUDINARY_API_KEY"),
                api_secret=os.environ.get("CLOUDINARY_API_SECRET"),
                secure=True
            )
            try:
                result = cloudinary.uploader.upload(file, folder="kax_staff", public_id=f"staff_{phone}")
                profile_path = result["secure_url"]
            except Exception as e:
                print(f"Cloudinary Error: {e}")

        execute_query(c, """
            INSERT INTO users (full_name, username, phone, password_hash, role, status, id_number, gender, station_id, profile_photo_path)
            VALUES (?, ?, ?, ?, ?, 'Approved', ?, ?, ?, ?)
        """, (full_name, username, phone, generate_password_hash(password), role, id_number, gender, station_id, profile_path))
        
        conn.commit()
        conn.close()
        flash(f"{role.capitalize()} account created successfully.", "success")
        return redirect(url_for("admin_users"))

    stations = execute_query(c, "SELECT * FROM stations ORDER BY name ASC").fetchall()
    conn.close()

    return render_template("admin_create_user.html", title="Create Staff Account", stations=stations)

# =============================================
# ADMIN STATION MANAGEMENT
# =============================================

@app.route("/admin/stations")
@login_required
def admin_stations():
    if session.get("role") not in ["admin", "staff", "manager"]:
        return redirect(url_for("dashboard"))
    conn = db()
    c = conn.cursor()
    stations = execute_query(c, "SELECT * FROM stations ORDER BY name ASC").fetchall()
    conn.close()
    return render_template("admin_stations.html", title="Manage Stations", stations=stations)

@app.route("/admin/stations/add", methods=["POST"])
@login_required
def admin_add_station():
    if session.get("role") not in ["admin", "staff", "manager"]:
        return redirect(url_for("dashboard"))
        
    name = request.form.get("name", "").strip()
    address = request.form.get("address", "").strip()
    phone = request.form.get("phone", "").strip()
    
    if name and address and phone:
        conn = db()
        c = conn.cursor()
        execute_query(c, "INSERT INTO stations (name, address, phone) VALUES (?, ?, ?)", (name, address, phone))
        conn.commit()
        conn.close()
        flash("Station added successfully.", "success")
    else:
        flash("All fields are required.", "danger")
        
    return redirect(url_for("admin_stations"))

@app.route("/admin/stations/<int:station_id>/edit", methods=["POST"])
@login_required
def admin_edit_station(station_id):
    if session.get("role") not in ["admin", "staff", "manager"]:
        return redirect(url_for("dashboard"))
        
    name = request.form.get("name", "").strip()
    address = request.form.get("address", "").strip()
    phone = request.form.get("phone", "").strip()
    
    if name and address and phone:
        conn = db()
        c = conn.cursor()
        execute_query(c, "UPDATE stations SET name = ?, address = ?, phone = ? WHERE id = ?", (name, address, phone, station_id))
        conn.commit()
        conn.close()
        flash("Station updated.", "success")
    return redirect(url_for("admin_stations"))

@app.route("/admin/stations/<int:station_id>/delete", methods=["POST"])
@login_required
def admin_delete_station(station_id):
    if session.get("role") not in ["admin", "staff", "manager"]:
        return redirect(url_for("dashboard"))
        
    conn = db()
    c = conn.cursor()
    execute_query(c, "DELETE FROM stations WHERE id = ?", (station_id,))
    conn.commit()
    conn.close()
    
    flash("Station deleted.", "success")
    return redirect(url_for("admin_stations"))


@app.route("/admin/commissions")
@login_required
def admin_commissions():
    if session.get("role") not in ["admin", "staff", "manager"]:
        return redirect(url_for("dashboard"))

    conn = db()
    c = conn.cursor()

    # Get all drivers and calculate their owed commission
    drivers = execute_query(c, "SELECT id, full_name, phone FROM users WHERE role = 'driver'").fetchall()
    
    driver_stats = []
    for d in drivers:
        # Total Owed (Delivered but not paid)
        owed = get_count(c, """
            SELECT COALESCE(SUM(delivery_fee * 0.40), 0) 
            FROM deliveries 
            WHERE driver_id = ? AND status = 'Delivered' AND commission_paid = 0
        """, (d["id"],))
        
        # Total Paid
        paid = get_count(c, """
            SELECT COALESCE(SUM(delivery_fee * 0.40), 0) 
            FROM deliveries 
            WHERE driver_id = ? AND status = 'Delivered' AND commission_paid = 1
        """, (d["id"],))
        
        driver_stats.append({
            "id": d["id"],
            "name": d["full_name"],
            "phone": d["phone"],
            "owed": owed,
            "paid": paid
        })

    conn.close()
    return render_template("admin_commissions.html", title="Driver Commissions", drivers=driver_stats)

@app.route("/admin/commissions/<int:driver_id>/mark-paid", methods=["POST"])
@login_required
def mark_commission_paid(driver_id):
    if session.get("role") not in ["admin", "staff", "manager"]:
        return redirect(url_for("dashboard"))

    conn = db()
    c = conn.cursor()
    
    # Mark all unpaid deliveries for this driver as paid
    execute_query(c, """
        UPDATE deliveries 
        SET commission_paid = 1 
        WHERE driver_id = ? AND status = 'Delivered' AND commission_paid = 0
    """, (driver_id,))
    
    conn.commit()
    conn.close()
    
    flash("Commission marked as paid.", "success")
    return redirect(url_for("admin_commissions"))


@app.route("/driver/delivery/<int:delivery_id>/skip", methods=["POST"])
@login_required
def skip_delivery(delivery_id):
    """Driver skips the delivery, sending it back to Pending."""
    if session.get("role") != "driver":
        return redirect(url_for("dashboard"))

    conn = db()
    c = conn.cursor()
    execute_query(c, """
        UPDATE deliveries 
        SET driver_id = NULL, status = 'Pending' 
        WHERE id = ? AND driver_id = ?
    """, (delivery_id, session["user_id"]))
    conn.commit()
    conn.close()
    
    flash("Delivery skipped. It is now available for other drivers.", "info")
    return redirect(url_for("driver_dashboard"))


@app.route("/driver/delivery/<int:delivery_id>/hold", methods=["POST"])
@login_required
def hold_delivery(delivery_id):
    """Driver pauses the delivery with a reason."""
    if session.get("role") != "driver":
        return redirect(url_for("dashboard"))

    reason = request.form.get("reason", "").strip()
    if not reason:
        flash("Please provide a reason for holding.", "danger")
        return redirect(url_for("driver_dashboard"))

    conn = db()
    c = conn.cursor()
    
    # Update hold status
    execute_query(c, "UPDATE deliveries SET hold_status = 1, hold_reason = ? WHERE id = ? AND driver_id = ?", 
                  (reason, delivery_id, session["user_id"]))
    
    # In hold_delivery():
    execute_query(c, """
        INSERT INTO delivery_chat (delivery_id, sender_type, message)
        VALUES (?, 'System', ?)
    """, (delivery_id, f"⚠️ DELIVERY ON HOLD: {reason}. I will resume shortly."))


    
    conn.commit()
    conn.close()
    
    flash("Delivery placed on hold. Sender and Receiver have been notified.", "warning")
    return redirect(url_for("driver_dashboard"))


@app.route("/driver/delivery/<int:delivery_id>/resume", methods=["POST"])
@login_required
def resume_delivery(delivery_id):
    """Driver resumes the delivery."""
    if session.get("role") != "driver":
        return redirect(url_for("dashboard"))

    conn = db()
    c = conn.cursor()
    
    execute_query(c, "UPDATE deliveries SET hold_status = 0, hold_reason = NULL WHERE id = ? AND driver_id = ?", 
                  (delivery_id, session["user_id"]))
    


    # In resume_delivery():
    execute_query(c, """
        INSERT INTO delivery_chat (delivery_id, sender_type, message)
        VALUES (?, 'System', '✅ DELIVERY RESUMED: I am back on the way.')
    """, (delivery_id,))

    
    conn.commit()
    conn.close()
    
    flash("Delivery resumed.", "success")
    return redirect(url_for("driver_dashboard"))


@app.route("/driver/delivery/<int:delivery_id>/pickup", methods=["GET", "POST"])
@login_required
def driver_pickup(delivery_id):
    if session.get("role") != "driver":
        return redirect(url_for("dashboard"))

    conn = db()
    c = conn.cursor()

    delivery = execute_query(c, "SELECT * FROM deliveries WHERE id = ? AND driver_id = ?", (delivery_id, session["user_id"])).fetchone()
    
    if not delivery or delivery["status"] != "Accepted":
        flash("Invalid delivery or already picked up.", "danger")
        return redirect(url_for("driver_dashboard"))

    if request.method == "POST":
        signature_data = request.form.get("signature_data", "").strip()
        confirm_code = request.form.get("confirm_code", "").strip().upper()
        cash_amount = request.form.get("cash_amount", "0") # ✅ Capture cash amount

        # ✅ Check if the typed code matches the database code
        if confirm_code != delivery["receiver_code"]:
            flash("Incorrect Receiver Code. Please check the Sender's 'D' box.", "danger")
        elif not signature_data:
            flash("You must sign to confirm pickup.", "danger")

        else:
            # ✅ Save the cash amount to the database
            execute_query(c, """
                UPDATE deliveries 
                SET status = 'PickedUp', picked_up_at = CURRENT_TIMESTAMP, sender_signature = ?, cash_amount = ?
                WHERE id = ?
            """, (signature_data, cash_amount, delivery_id))
            
            # ✅ Automated chat message for Pickup
            execute_query(c, """
                INSERT INTO delivery_chat (delivery_id, sender_type, message)
                VALUES (?, 'System', '📦 Package Picked Up: The driver has signed for the package and is on the way to the receiver.')
            """, (delivery_id,))
            
            conn.commit()
            flash("Pickup confirmed! Head to the receiver.", "success")
            return redirect(url_for("driver_dashboard"))

    conn.close()
    return render_template("driver_pickup.html", title="Confirm Pickup", delivery=delivery)

@app.route("/register/sender", methods=["GET", "POST"])
def register_sender():
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")
        town = request.form.get("town", "").strip()
        security_word = request.form.get("security_word", "").strip() # ✅ Added security word
        
        if not full_name or not phone or not password or not town or not security_word:
            flash("All fields are required, including your town and security word.", "danger")
            return redirect(url_for("register_sender"))
        
        conn = db()
        c = conn.cursor()
        
        # Check if phone is already used
        existing = execute_query(c, "SELECT id FROM users WHERE phone = ? OR username = ?", (phone, phone)).fetchone()
        if existing:
            flash("A user with this phone number already exists.", "danger")
            conn.close()
            return redirect(url_for("register_sender"))
            
        # Create the sender
        execute_query(c, """
            INSERT INTO users (full_name, phone, username, password_hash, role, status, town, security_word)
            VALUES (?, ?, ?, ?, 'sender', 'Approved', ?, ?)
        """, (full_name, phone, phone, generate_password_hash(password), town, security_word))
        
        conn.commit()
        conn.close() # ✅ Connection safely closed here
        
        flash("Registration successful! You can now log in and request deliveries.", "success")
        return redirect(url_for("login"))
        
    # ✅ This passes the towns list to the HTML dropdown
    return render_template("register_sender.html", title="Register Sender", towns=NAMIBIAN_TOWNS)

@app.route("/receiver/login", methods=["GET", "POST"])
def receiver_login():
    # ✅ If they are already a receiver, send them to confirm
    if session.get("receiver_delivery_id"):
        return redirect(url_for("receiver_confirm"))

    if request.method == "POST":
        phone = request.form.get("phone", "").strip()
        code = request.form.get("code", "").strip().upper()

        conn = db()
        c = conn.cursor()
        
        # Find a delivery matching this phone and code that is PickedUp
        delivery = execute_query(c, """
            SELECT * FROM deliveries 
            WHERE receiver_phone = ? AND receiver_code = ? AND status = 'PickedUp'
        """, (phone, code)).fetchone()
        
        conn.close()

        if delivery:
            session["receiver_delivery_id"] = delivery["id"]
            flash("Package found! Please confirm you have received it.", "success")
            return redirect(url_for("receiver_confirm"))
        
        flash("Invalid phone number or code, or the driver has not picked up the package yet.", "danger")
    
    return render_template("receiver_login.html", title="Receiver Login")



@app.route("/admin/senders")
@login_required
def admin_senders():
    if session.get("role") not in ["admin", "staff", "manager"]:
        return redirect(url_for("dashboard"))

    conn = db()
    c = conn.cursor()
    senders = execute_query(c, """
        SELECT * FROM users WHERE role = 'sender' ORDER BY created_at DESC
    """).fetchall()
    conn.close()

    return render_template("admin_senders.html", title="Registered Senders", senders=senders)

@app.route("/receiver/confirm", methods=["GET", "POST"])
def receiver_confirm():
    if not session.get("receiver_delivery_id"):
        return redirect(url_for("receiver_login"))

    conn = db()
    c = conn.cursor()
    delivery_id = session["receiver_delivery_id"]
    delivery = execute_query(c, "SELECT * FROM deliveries WHERE id = ?", (delivery_id,)).fetchone()

    if request.method == "POST":
        signature_data = request.form.get("signature_data", "").strip()
        if not signature_data:
            flash("You must sign to confirm delivery.", "danger")

        else:
            execute_query(c, """
                UPDATE deliveries 
                SET status = 'Delivered', delivered_at = CURRENT_TIMESTAMP, receiver_signature = ?
                WHERE id = ?
            """, (signature_data, delivery_id))
            
            # ✅ Automated chat message for Delivery
            execute_query(c, """
                INSERT INTO delivery_chat (delivery_id, sender_type, message)
                VALUES (?, 'System', '✅ Package Delivered: The receiver has signed and confirmed receipt of the package.')
            """, (delivery_id,))
            
            conn.commit()
            session.pop("receiver_delivery_id", None)
            session.pop("receiver_last_active", None)
            return render_template("receiver_success.html", title="Delivery Confirmed")


    conn.close()
    return render_template("receiver_confirm.html", title="Confirm Delivery", delivery=delivery)

@app.route("/driver/delivery/<int:delivery_id>/accept", methods=["POST"])
@login_required
def accept_delivery(delivery_id):
    if session.get("role") != "driver":
        return redirect(url_for("dashboard"))
        
    eta_minutes = request.form.get("eta_minutes", "15") # Default to 15 if empty
    
    conn = db()
    c = conn.cursor()
    
    delivery = execute_query(c, "SELECT status FROM deliveries WHERE id = ?", (delivery_id,)).fetchone()
    
    if delivery and delivery["status"] == "Pending":
        # Update delivery with driver, status, and ETA
        execute_query(c, """
            UPDATE deliveries 
            SET driver_id = ?, status = 'Accepted', eta_minutes = ? 
            WHERE id = ?
        """, (session["user_id"], eta_minutes, delivery_id))
        
        # ✅ Automated chat message
        execute_query(c, """
            INSERT INTO delivery_chat (delivery_id, sender_type, message)
            VALUES (?, 'System', ?)
        """, (delivery_id, f"🏃‍♂️ Driver {session.get('full_name')} has accepted your delivery and will arrive in {eta_minutes} minutes!"))
        
        conn.commit()
        flash(f"Delivery accepted! You have {eta_minutes} minutes to arrive.", "success")
    else:
        flash("Sorry, this delivery has already been taken or completed.", "danger")
        
    conn.close()
    return redirect(url_for("driver_dashboard"))


def get_count(cursor, query, params=None):
    """Helper to get a single count"""
    result = execute_query(cursor, query, params).fetchone()
    if not result: return 0
    return list(result.values())[0] if isinstance(result, dict) else result[0]

@app.route("/admin/pricing", methods=["GET", "POST"])
@login_required
def admin_pricing():
    if session.get("role") not in ["admin", "staff", "manager"]:
        return redirect(url_for("dashboard"))

    conn = db()
    c = conn.cursor()

    if request.method == "POST":
        weight_range = request.form.get("weight_range", "").strip()
        price = request.form.get("price", "").strip()

        if not weight_range or not price:
            flash("Weight range and price are required.", "danger")
        else:
            try:
                execute_query(c, """
                    INSERT INTO pricing (weight_range, price)
                    VALUES (?, ?)
                """, (weight_range, float(price)))
                log_action(c, "ADD_PRICING", f"Added {weight_range} at N${price}")
                conn.commit()
                flash(f"Pricing added: {weight_range} = N${price}", "success")
            except Exception as e:
                conn.rollback()
                flash("Error: This weight range might already exist.", "danger")

        conn.close()
        return redirect(url_for("admin_pricing"))

    prices = execute_query(c, "SELECT * FROM pricing ORDER BY price ASC").fetchall()
    conn.close()

    return render_template("admin_pricing.html", title="Pricing", prices=prices)


@app.route("/2fa/setup", methods=["GET", "POST"])
@login_required
def twofa_setup():
    user_id = session.get("user_id")
    conn = db()
    c = conn.cursor()

    # Get or create a secret in user_2fa
    row = execute_query(c, "SELECT * FROM user_2fa WHERE user_id = ?", (user_id,)).fetchone()
    
    if not row:
        secret = pyotp.random_base32()
        execute_query(c, "INSERT INTO user_2fa (user_id, secret, enabled) VALUES (?, ?, 0)", (user_id, secret))
        conn.commit()
    else:
        secret = row["secret"]

    if request.method == "POST":
        code = (request.form.get("code") or "").strip().replace(" ", "")
        if pyotp.TOTP(secret).verify(code, valid_window=1):
            execute_query(c, "UPDATE user_2fa SET enabled = 1, confirmed_at = CURRENT_TIMESTAMP WHERE user_id = ?", (user_id,))
            conn.commit()
            conn.close()
            session["twofa_verified"] = True
            flash("2FA enabled successfully! Your account is now secure.", "success")
            return redirect(url_for("dashboard"))
        else:
            flash("Invalid code. Please try again.", "danger")

    conn.close()

    # Generate QR Code
    user = execute_query(c, "SELECT username FROM users WHERE id = ?", (user_id,)).fetchone() if False else {"username": session["username"]}
    uri = pyotp.TOTP(secret).provisioning_uri(name=user["username"], issuer_name="KAX Delivery Services")
    
    img = qrcode.make(uri)
    buf = BytesIO()
    img.save(buf, format="PNG")
    qr_data = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()

    return render_template("twofa_setup.html", title="Setup 2FA", qr_data=qr_data, secret=secret)


@app.route("/2fa/verify", methods=["GET", "POST"])
@login_required
def twofa_verify():
    # ✅ Allow local testing to bypass by typing "000000" if you don't want to scan
    if not os.environ.get("DATABASE_URL") and request.args.get("skip") == "1":
        session["twofa_verified"] = True
        return redirect(url_for("dashboard"))
        
    if session.get("twofa_verified"):
        return redirect(url_for("dashboard"))

    user_id = session.get("user_id")
    conn = db()
    c = conn.cursor()
    row = execute_query(c, "SELECT * FROM user_2fa WHERE user_id = ?", (user_id,)).fetchone()
    
    if not row or row["enabled"] == 0:
        conn.close()
        return redirect(url_for("twofa_setup"))

    if request.method == "POST":
        code = (request.form.get("code") or "").strip().replace(" ", "")
        if pyotp.TOTP(row["secret"]).verify(code, valid_window=1):
            session["twofa_verified"] = True
            conn.close()
            flash("Verification successful!", "success")
            return redirect(url_for("dashboard"))
        else:
            flash("Invalid code. Please try again.", "danger")

    conn.close()
    return render_template("twofa_verify.html", title="Verify 2FA")

@app.before_request
def enforce_2fa():
    """Forces Admins and Managers to use 2FA before accessing the app."""
    
    # ✅ SKIP ENTIRELY IN LOCAL DEVELOPMENT (SQLite)
    if not os.environ.get("DATABASE_URL"):
        return

    if request.path in ("/login", "/logout", "/2fa/setup", "/2fa/verify") or request.path.startswith("/static/"):
        return

    if not session.get("user_id"):
        return

    if session.get("twofa_verified"):
        return

    # Only enforce for Admin and Manager
    role = session.get("role")
    if role not in ("admin", "manager", "staff"):
        return  # Let drivers and senders log in without 2FA

    conn = db()
    c = conn.cursor()
    row = execute_query(c, "SELECT enabled FROM user_2fa WHERE user_id = ?", (session["user_id"],)).fetchone()
    conn.close()

    if not row or row["enabled"] == 0:
        flash("You must set up Two-Factor Authentication to continue.", "warning")
        return redirect(url_for("twofa_setup"))

    return redirect(url_for("twofa_verify"))




@app.route("/admin/pricing/<int:price_id>/delete", methods=["POST"])
@login_required
def delete_pricing(price_id):
    if session.get("role") not in ["admin", "staff", "manager"]:
        return redirect(url_for("dashboard"))

    conn = db()
    c = conn.cursor()
    execute_query(c, "DELETE FROM pricing WHERE id = ?", (price_id,))
    conn.commit()
    conn.close()

    flash("Pricing deleted.", "success")
    return redirect(url_for("admin_pricing"))



@app.before_request
def update_last_active():
    """Updates the user's last_active timestamp on every request."""
    if session.get("user_id"):
        from datetime import datetime, timezone
        conn = db()
        c = conn.cursor()
        try:
            # ✅ Use Python's native UTC string for consistency
            now_utc = datetime.now(timezone.utc).isoformat()
            execute_query(c, "UPDATE users SET last_active = ? WHERE id = ?", (now_utc, session["user_id"]))
            conn.commit()
        except Exception as e:
            print(f"⚠️ Error updating activity: {e}")
        finally:
            conn.close()


import uuid
from datetime import datetime, timedelta, timezone

@app.route("/delivery/<int:delivery_id>/chat", methods=["GET", "POST"])
def delivery_chat(delivery_id):
    # 1. Check who is trying to access the chat
    is_receiver = session.get("receiver_delivery_id") == delivery_id
    is_sender = session.get("role") == "sender"
    is_driver = session.get("role") == "driver"
    
    if not (is_receiver or is_sender or is_driver):
        flash("Access denied.", "danger")
        return redirect(url_for("home"))

    conn = db()
    c = conn.cursor()

    # 2. Verify the delivery exists
    delivery = execute_query(c, "SELECT * FROM deliveries WHERE id = ?", (delivery_id,)).fetchone()
    if not delivery:
        conn.close()
        flash("Delivery not found.", "danger")
        return redirect(url_for("home"))

    # 3. Determine who is sending the message
    sender_type = "Unknown"
    if is_receiver: sender_type = "Receiver"
    elif is_sender: sender_type = "Sender"
    elif is_driver: sender_type = "Driver"



    # 4. Handle POST (New message or voice note)
    if request.method == "POST":
        message = request.form.get("message", "").strip()
        audio_data = request.files.get("audio_data")
        
        if message:
            execute_query(c, """
                INSERT INTO delivery_chat (delivery_id, sender_type, message)
                VALUES (?, ?, ?)
            """, (delivery_id, sender_type, message))
            conn.commit()
            
        elif audio_data and audio_data.filename:
            import os
            import cloudinary
            import cloudinary.uploader
            
            cloudinary.config(
                cloud_name=os.environ.get("CLOUDINARY_CLOUD_NAME"),
                api_key=os.environ.get("CLOUDINARY_API_KEY"),
                api_secret=os.environ.get("CLOUDINARY_API_SECRET"),
                secure=True
            )

            import uuid
            filename = f"voice_{delivery_id}_{uuid.uuid4().hex}"
            
            try:
                # ✅ Upload to Cloudinary
                result = cloudinary.uploader.upload(
                    audio_data, 
                    resource_type="video", # Cloudinary uses 'video' for audio
                    folder="kax_audio", 
                    public_id=filename
                )
                audio_url = result["secure_url"]
                
                execute_query(c, """
                    INSERT INTO delivery_chat (delivery_id, sender_type, audio_path)
                    VALUES (?, ?, ?)
                """, (delivery_id, sender_type, audio_url))
                conn.commit()
                
            except Exception as e:
                print(f"Audio Upload Error: {e}")
                flash("Failed to upload voice note.", "danger")
            
        return redirect(url_for("delivery_chat", delivery_id=delivery_id))



    chats = execute_query(c, """
        SELECT * FROM delivery_chat 
        WHERE delivery_id = ? 
        ORDER BY created_at ASC
    """, (delivery_id,)).fetchall()  
    
    # ✅ FIX THE TIME: Add 2 hours to each chat timestamp
    for chat in chats:
        if chat.get("created_at"):
            try:
                if isinstance(chat["created_at"], str):
                    raw_time = chat["created_at"].replace("T", " ").split(".")[0]
                    if len(raw_time) == 19:
                        dt = datetime.strptime(raw_time, "%Y-%m-%d %H:%M:%S")
                    else:
                        dt = datetime.strptime(raw_time, "%Y-%m-%d %H:%M")
                    chat["local_time"] = (dt + timedelta(hours=2)).strftime("%H:%M")
                else:
                    chat["local_time"] = (chat["created_at"] + timedelta(hours=2)).strftime("%H:%M")
            except Exception as e:
                print(f"Time error: {e}")
                chat["local_time"] = "Unknown"

    # ✅ ONLINE/OFFLINE STATUS CHECKER
    def is_online(user_id):
        if not user_id: return False
        u = execute_query(c, "SELECT last_active FROM users WHERE id = ?", (user_id,)).fetchone()
        if not u or not u["last_active"]: return False
        
        try:
            last = datetime.fromisoformat(u["last_active"]) if isinstance(u["last_active"], str) else u["last_active"]
            if last.tzinfo is None: last = last.replace(tzinfo=timezone.utc)
            return (datetime.now(timezone.utc) - last) < timedelta(minutes=3)
        except Exception as e:
            return False

    sender_online = is_online(delivery["sender_id"])
    driver_online = is_online(delivery["driver_id"])
    receiver_online = False
    if is_receiver:
        # If the person making this request is the Receiver, they are online!
        receiver_online = True
        session["receiver_last_active"] = datetime.now(timezone.utc).isoformat()
    else:
        # If the Sender or Driver is asking, check when the Receiver last pinged
        receiver_last_active = session.get("receiver_last_active")
        # Note: This session trick only works if the server is running a single process (which is true for Render free tier)
        if receiver_last_active:
            try:
                last = datetime.fromisoformat(receiver_last_active)
                receiver_online = (datetime.now(timezone.utc) - last) < timedelta(minutes=2)
            except:
                pass

    
    conn.close()

    return render_template("delivery_chat.html", 
                           title="Delivery Chat", 
                           delivery=delivery, 
                           chats=chats, 
                           current_user=sender_type,
                           sender_online=sender_online,
                           driver_online=driver_online,
                           receiver_online=receiver_online) # ✅ Added


if __name__ == "__main__":
    init_db()
    app.run(debug=True, port=7000)