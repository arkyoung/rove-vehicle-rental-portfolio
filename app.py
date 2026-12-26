import os
from flask import (
    Flask, render_template, request, session,
    redirect, url_for, flash
)
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime, date

app = Flask(__name__)

app.secret_key = os.environ.get('SECRET_KEY')

if not app.secret_key:
    raise RuntimeError("SECRET_KEY environment variable is not set.")


UPLOAD_FOLDER   = os.path.join('static', 'uploads')
ALLOWED_EXTENSIONS = {'jpg', 'jpeg', 'png', 'webp'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024  # 5 MB


def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS



BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATABASE_PATH = os.path.join(BASE_DIR, 'database.db')

def get_db():
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    return conn



def init_db():
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    conn   = get_db()
    cursor = conn.cursor()


    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            username    TEXT    NOT NULL,
            email       TEXT    NOT NULL UNIQUE,
            password    TEXT    NOT NULL,
            role        TEXT    NOT NULL DEFAULT 'rentee',
            is_verified INTEGER NOT NULL DEFAULT 0,
            is_admin    INTEGER NOT NULL DEFAULT 0
        )
    ''')


    cursor.execute("PRAGMA table_info(users)")
    user_cols = {r[1] for r in cursor.fetchall()}
    if 'role' not in user_cols:
        cursor.execute("ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'rentee'")


    cursor.execute('''
        CREATE TABLE IF NOT EXISTS vehicles (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            owner_id     INTEGER NOT NULL DEFAULT 0,
            name         TEXT    NOT NULL,
            vehicle_type TEXT    NOT NULL,
            description  TEXT,
            location     TEXT,
            price        INTEGER NOT NULL,
            image        TEXT,
            available    INTEGER NOT NULL DEFAULT 1
        )
    ''')


    cursor.execute("PRAGMA table_info(vehicles)")
    veh_cols = {r[1] for r in cursor.fetchall()}
    for col, dfn in [
        ('owner_id',    'INTEGER NOT NULL DEFAULT 0'),
        ('description', 'TEXT'),
        ('location',    'TEXT'),
    ]:
        if col not in veh_cols:
            cursor.execute(f"ALTER TABLE vehicles ADD COLUMN {col} {dfn}")


    cursor.execute('''
        CREATE TABLE IF NOT EXISTS rentals (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER NOT NULL,
            vehicle_id  INTEGER NOT NULL,
            start_date  TEXT,
            end_date    TEXT,
            total_cost  INTEGER,
            status      TEXT    NOT NULL DEFAULT 'Pending',
            returned_at TEXT
        )
    ''')

    cursor.execute("PRAGMA table_info(rentals)")
    rent_cols = {r[1] for r in cursor.fetchall()}
    for col, dfn in [
        ('start_date',  'TEXT'),
        ('end_date',    'TEXT'),
        ('total_cost',  'INTEGER'),
        ('returned_at', 'TEXT'),
    ]:
        if col not in rent_cols:
            cursor.execute(f"ALTER TABLE rentals ADD COLUMN {col} {dfn}")

    conn.commit()
    conn.close()


def parse_date(s):
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


def login_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            flash("Please log in to continue.", "error")
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated


def renter_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            flash("Please log in to continue.", "error")
            return redirect(url_for('login'))
        if session.get('role') != 'renter':
            flash("This area is for renters only.", "error")
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated


def admin_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session or session.get('is_admin') != 1:
            flash("Access denied.", "error")
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated


@app.context_processor
def inject_pending_count():
    count = 0
    if session.get('role') == 'renter':
        conn   = get_db()
        cursor = conn.cursor()
        cursor.execute(
            '''
            SELECT COUNT(*) FROM rentals
            JOIN vehicles ON rentals.vehicle_id = vehicles.id
            WHERE vehicles.owner_id = ? AND rentals.status = 'Pending'
            ''',
            (session['user_id'],)
        )
        count = cursor.fetchone()[0]
        conn.close()
    return dict(pending_bookings_count=count)


@app.route('/')
def home():
    return render_template('index.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username  = request.form.get('username', '').strip()
        email     = request.form.get('email', '').strip()
        password  = request.form.get('password', '')
        password2 = request.form.get('password2', '')
        role      = request.form.get('role', 'rentee')

        if role not in ('renter', 'rentee'):
            role = 'rentee'

        if not username or not email or not password:
            flash("All fields are required.", "error")
            return render_template('register.html')

        if password != password2:
            flash("Passwords do not match.", "error")
            return render_template('register.html')

        if len(password) < 6:
            flash("Password must be at least 6 characters.", "error")
            return render_template('register.html')

        conn   = get_db()
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM users WHERE email = ?", (email,))
        if cursor.fetchone():
            conn.close()
            flash("An account with that email already exists.", "error")
            return render_template('register.html')

        hashed = generate_password_hash(password)
        cursor.execute(
            "INSERT INTO users (username, email, password, role) VALUES (?, ?, ?, ?)",
            (username, email, hashed, role)
        )
        conn.commit()
        conn.close()

        flash("Account created! You can now log in.", "success")
        return redirect(url_for('login'))

    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email    = request.form.get('email', '').strip()
        password = request.form.get('password', '')

        if not email or not password:
            flash("Email and password are required.", "error")
            return render_template('login.html')

        conn   = get_db()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE email = ?", (email,))
        user = cursor.fetchone()
        conn.close()

        if user is None or not check_password_hash(user['password'], password):
            flash("Incorrect email or password. Please try again.", "error")
            return render_template('login.html')

        session['user_id']     = user['id']
        session['username']    = user['username']
        session['role']        = user['role']
        session['is_verified'] = user['is_verified']
        session['is_admin']    = user['is_admin']

        return redirect(url_for('dashboard'))

    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))



@app.route('/dashboard')
@login_required
def dashboard():
    if session.get('is_admin') == 1:
        return redirect(url_for('admin_dashboard'))
    if session.get('role') == 'renter':
        return redirect(url_for('renter_dashboard'))
    return redirect(url_for('rentee_dashboard'))


@app.route('/dashboard/rentee')
@login_required
def rentee_dashboard():
    return render_template(
        'dashboard_rentee.html',
        username=session['username'],
        is_verified=session['is_verified'],
    )


@app.route('/dashboard/renter')
@renter_required
def renter_dashboard():
    conn   = get_db()
    cursor = conn.cursor()

    cursor.execute(
        "SELECT COUNT(*) FROM vehicles WHERE owner_id = ?",
        (session['user_id'],)
    )
    listing_count = cursor.fetchone()[0]

    cursor.execute(
        '''
        SELECT COUNT(*) FROM rentals
        JOIN vehicles ON rentals.vehicle_id = vehicles.id
        WHERE vehicles.owner_id = ? AND rentals.status = 'Pending'
        ''',
        (session['user_id'],)
    )
    pending_count = cursor.fetchone()[0]

    cursor.execute(
        '''
        SELECT COUNT(*) FROM rentals
        JOIN vehicles ON rentals.vehicle_id = vehicles.id
        WHERE vehicles.owner_id = ? AND rentals.status = 'Approved'
        ''',
        (session['user_id'],)
    )
    active_count = cursor.fetchone()[0]

    cursor.execute(
        '''
        SELECT COALESCE(SUM(rentals.total_cost), 0)
        FROM rentals
        JOIN vehicles ON rentals.vehicle_id = vehicles.id
        WHERE vehicles.owner_id = ? AND rentals.status IN ('Approved', 'Returned')
        ''',
        (session['user_id'],)
    )
    total_earned = cursor.fetchone()[0]

    conn.close()
    return render_template(
        'dashboard_renter.html',
        username=session['username'],
        is_verified=session['is_verified'],
        listing_count=listing_count,
        pending_count=pending_count,
        active_count=active_count,
        total_earned=total_earned,
    )


@app.route('/listings/new', methods=['GET', 'POST'])
@renter_required
def new_listing():
    if session.get('is_verified') != 1:
        flash("Your account must be verified before you can post listings.", "error")
        return redirect(url_for('renter_dashboard'))

    if request.method == 'POST':
        name         = request.form.get('name', '').strip()
        vehicle_type = request.form.get('vehicle_type', '').strip()
        description  = request.form.get('description', '').strip()
        location     = request.form.get('location', '').strip()
        price_str    = request.form.get('price', '').strip()
        image_file   = request.files.get('image')

        if not name or not vehicle_type or not price_str:
            flash("Name, type, and price are required.", "error")
            return render_template('listing_form.html')

        try:
            price = int(price_str)
            if price <= 0:
                raise ValueError
        except ValueError:
            flash("Price must be a positive number.", "error")
            return render_template('listing_form.html')

        # handle image upload
        image_filename = None
        if image_file and image_file.filename:
            if not allowed_file(image_file.filename):
                flash("Image must be a JPG, PNG, or WebP file.", "error")
                return render_template('listing_form.html')
            safe_name      = secure_filename(image_file.filename)
            timestamp      = datetime.now().strftime('%Y%m%d%H%M%S%f')
            image_filename = f"{timestamp}_{safe_name}"
            image_file.save(os.path.join(app.config['UPLOAD_FOLDER'], image_filename))

        conn   = get_db()
        cursor = conn.cursor()
        cursor.execute(
            '''
            INSERT INTO vehicles (owner_id, name, vehicle_type, description, location, price, image)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ''',
            (session['user_id'], name, vehicle_type, description, location, price, image_filename)
        )
        conn.commit()
        conn.close()

        flash(f"'{name}' listed successfully.", "success")
        return redirect(url_for('my_listings'))

    return render_template('listing_form.html', listing=None)


@app.route('/listings/mine')
@renter_required
def my_listings():
    conn   = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM vehicles WHERE owner_id = ? ORDER BY id DESC",
        (session['user_id'],)
    )
    listings = cursor.fetchall()
    conn.close()
    return render_template('my_listings.html', listings=listings)


@app.route('/listings/<int:vehicle_id>/edit', methods=['GET', 'POST'])
@renter_required
def edit_listing(vehicle_id):
    conn   = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM vehicles WHERE id = ? AND owner_id = ?",
                   (vehicle_id, session['user_id']))
    listing = cursor.fetchone()
    if not listing:
        conn.close()
        flash("Listing not found.", "error")
        return redirect(url_for('my_listings'))

    if request.method == 'POST':
        name         = request.form.get('name', '').strip()
        vehicle_type = request.form.get('vehicle_type', '').strip()
        description  = request.form.get('description', '').strip()
        location     = request.form.get('location', '').strip()
        price_str    = request.form.get('price', '').strip()
        image_file   = request.files.get('image')

        if not name or not vehicle_type or not price_str:
            flash("Name, type, and price are required.", "error")
            conn.close()
            return render_template('listing_form.html', listing=listing)

        try:
            price = int(price_str)
            if price <= 0:
                raise ValueError
        except ValueError:
            flash("Price must be a positive number.", "error")
            conn.close()
            return render_template('listing_form.html', listing=listing)

        image_filename = listing['image']
        if image_file and image_file.filename:
            if not allowed_file(image_file.filename):
                flash("Image must be a JPG, PNG, or WebP file.", "error")
                conn.close()
                return render_template('listing_form.html', listing=listing)
            safe_name      = secure_filename(image_file.filename)
            timestamp      = datetime.now().strftime('%Y%m%d%H%M%S%f')
            image_filename = f"{timestamp}_{safe_name}"
            image_file.save(os.path.join(app.config['UPLOAD_FOLDER'], image_filename))

        cursor.execute(
            '''
            UPDATE vehicles
            SET name=?, vehicle_type=?, description=?, location=?, price=?, image=?
            WHERE id=? AND owner_id=?
            ''',
            (name, vehicle_type, description, location, price,
             image_filename, vehicle_id, session['user_id'])
        )
        conn.commit()
        conn.close()
        flash("Listing updated.", "success")
        return redirect(url_for('my_listings'))

    conn.close()
    return render_template('listing_form.html', listing=listing)


@app.route('/listings/<int:vehicle_id>/delete', methods=['POST'])
@renter_required
def delete_listing(vehicle_id):
    conn   = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM vehicles WHERE id = ? AND owner_id = ?",
                   (vehicle_id, session['user_id']))
    listing = cursor.fetchone()
    if not listing:
        conn.close()
        flash("Listing not found.", "error")
        return redirect(url_for('my_listings'))

    cursor.execute("DELETE FROM vehicles WHERE id = ?", (vehicle_id,))
    conn.commit()
    conn.close()
    flash("Listing removed.", "success")
    return redirect(url_for('my_listings'))


@app.route('/listings/<int:vehicle_id>/bookings')
@renter_required
def listing_bookings(vehicle_id):
    conn   = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM vehicles WHERE id = ? AND owner_id = ?",
                   (vehicle_id, session['user_id']))
    vehicle = cursor.fetchone()
    if not vehicle:
        conn.close()
        flash("Listing not found.", "error")
        return redirect(url_for('my_listings'))

    cursor.execute(
        '''
        SELECT rentals.*, users.username, users.email
        FROM rentals
        JOIN users ON rentals.user_id = users.id
        WHERE rentals.vehicle_id = ?
        ORDER BY rentals.id DESC
        ''',
        (vehicle_id,)
    )
    bookings = cursor.fetchall()
    conn.close()
    return render_template('listing_bookings.html', vehicle=vehicle, bookings=bookings)


@app.route('/approve_booking/<int:booking_id>', methods=['POST'])
@login_required
def approve_booking(booking_id):
    conn   = get_db()
    cursor = conn.cursor()


    cursor.execute(
        '''
        SELECT rentals.*, vehicles.owner_id FROM rentals
        JOIN vehicles ON rentals.vehicle_id = vehicles.id
        WHERE rentals.id = ?
        ''',
        (booking_id,)
    )
    booking = cursor.fetchone()

    if not booking:
        conn.close()
        flash("Booking not found.", "error")
        return redirect(url_for('dashboard'))

    if booking['owner_id'] != session['user_id'] and session.get('is_admin') != 1:
        conn.close()
        flash("Access denied.", "error")
        return redirect(url_for('dashboard'))

    cursor.execute("UPDATE rentals SET status = 'Approved' WHERE id = ?", (booking_id,))
    conn.commit()
    conn.close()
    flash("Booking approved.", "success")

    if session.get('is_admin') == 1:
        return redirect(url_for('admin_dashboard'))
    return redirect(url_for('listing_bookings', vehicle_id=booking['vehicle_id']))


@app.route('/reject_booking/<int:booking_id>', methods=['POST'])
@login_required
def reject_booking(booking_id):
    conn   = get_db()
    cursor = conn.cursor()
    cursor.execute(
        '''
        SELECT rentals.*, vehicles.owner_id FROM rentals
        JOIN vehicles ON rentals.vehicle_id = vehicles.id
        WHERE rentals.id = ?
        ''',
        (booking_id,)
    )
    booking = cursor.fetchone()

    if not booking:
        conn.close()
        flash("Booking not found.", "error")
        return redirect(url_for('dashboard'))

    if booking['owner_id'] != session['user_id'] and session.get('is_admin') != 1:
        conn.close()
        flash("Access denied.", "error")
        return redirect(url_for('dashboard'))

    cursor.execute("UPDATE rentals SET status = 'Rejected' WHERE id = ?", (booking_id,))
    cursor.execute("UPDATE vehicles SET available = 1 WHERE id = ?", (booking['vehicle_id'],))
    conn.commit()
    conn.close()
    flash("Booking rejected.", "success")

    if session.get('is_admin') == 1:
        return redirect(url_for('admin_dashboard'))
    return redirect(url_for('listing_bookings', vehicle_id=booking['vehicle_id']))


@app.route('/return/<int:booking_id>', methods=['POST'])
@renter_required
def mark_returned(booking_id):
    conn   = get_db()
    cursor = conn.cursor()
    cursor.execute(
        '''
        SELECT rentals.*, vehicles.owner_id FROM rentals
        JOIN vehicles ON rentals.vehicle_id = vehicles.id
        WHERE rentals.id = ?
        ''',
        (booking_id,)
    )
    booking = cursor.fetchone()

    if not booking or booking['owner_id'] != session['user_id']:
        conn.close()
        flash("Booking not found.", "error")
        return redirect(url_for('dashboard'))

    if booking['status'] != 'Approved':
        conn.close()
        flash("Only approved bookings can be marked as returned.", "error")
        return redirect(url_for('listing_bookings', vehicle_id=booking['vehicle_id']))

    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    cursor.execute(
        "UPDATE rentals SET status = 'Returned', returned_at = ? WHERE id = ?",
        (now, booking_id)
    )
    cursor.execute(
        "UPDATE vehicles SET available = 1 WHERE id = ?",
        (booking['vehicle_id'],)
    )
    conn.commit()
    conn.close()
    flash("Vehicle marked as returned and re-listed.", "success")
    return redirect(url_for('listing_bookings', vehicle_id=booking['vehicle_id']))



@app.route('/renter/<int:renter_id>')
def renter_profile(renter_id):
    conn   = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id, username, is_verified FROM users WHERE id = ? AND role = 'renter'",
        (renter_id,)
    )
    renter = cursor.fetchone()
    if not renter:
        conn.close()
        flash("Renter not found.", "error")
        return redirect(url_for('vehicles'))

    cursor.execute(
        "SELECT * FROM vehicles WHERE owner_id = ? AND available = 1 ORDER BY id DESC",
        (renter_id,)
    )
    listings = cursor.fetchall()
    conn.close()
    return render_template('renter_profile.html', renter=renter, listings=listings)



@app.route('/vehicles')
def vehicles():
    search = request.args.get('search', '')
    vtype  = request.args.get('type', '')
    conn   = get_db()
    cursor = conn.cursor()
    cursor.execute(
        '''
        SELECT vehicles.*, users.username AS owner_name, users.id AS owner_id
        FROM vehicles
        JOIN users ON vehicles.owner_id = users.id
        WHERE vehicles.available = 1
          AND (vehicles.name LIKE ? OR vehicles.vehicle_type LIKE ? OR vehicles.location LIKE ?)
          AND (? = '' OR vehicles.vehicle_type = ?)
        ORDER BY vehicles.id DESC
        ''',
        (f'%{search}%', f'%{search}%', f'%{search}%', vtype, vtype)
    )
    all_vehicles = cursor.fetchall()

    cursor.execute("SELECT DISTINCT vehicle_type FROM vehicles ORDER BY vehicle_type")
    types = [r[0] for r in cursor.fetchall()]
    conn.close()
    return render_template('vehicles.html', vehicles=all_vehicles,
                           search=search, selected_type=vtype, types=types)


@app.route('/book/<int:vehicle_id>', methods=['GET', 'POST'])
@login_required
def book_vehicle(vehicle_id):
    if session.get('role') != 'rentee':
        flash("Only rentee accounts can make bookings.", "error")
        return redirect(url_for('vehicles'))

    if session.get('is_verified') != 1:
        flash("Your account must be verified before you can book a vehicle.", "error")
        return redirect(url_for('vehicles'))

    conn   = get_db()
    cursor = conn.cursor()
    cursor.execute(
        '''
        SELECT vehicles.*, users.username AS owner_name, users.id AS owner_uid
        FROM vehicles
        JOIN users ON vehicles.owner_id = users.id
        WHERE vehicles.id = ?
        ''',
        (vehicle_id,)
    )
    vehicle = cursor.fetchone()

    if not vehicle:
        conn.close()
        flash("Vehicle not found.", "error")
        return redirect(url_for('vehicles'))

    if vehicle['available'] != 1:
        conn.close()
        flash("Sorry, that vehicle is no longer available.", "error")
        return redirect(url_for('vehicles'))

    if request.method == 'POST':
        start_str = request.form.get('start_date', '')
        end_str   = request.form.get('end_date', '')
        start     = parse_date(start_str)
        end       = parse_date(end_str)

        if not start or not end:
            flash("Please select valid start and end dates.", "error")
            conn.close()
            return render_template('book.html', vehicle=vehicle, today=date.today().isoformat())

        if start < date.today():
            flash("Start date cannot be in the past.", "error")
            conn.close()
            return render_template('book.html', vehicle=vehicle, today=date.today().isoformat())

        if end <= start:
            flash("End date must be after the start date.", "error")
            conn.close()
            return render_template('book.html', vehicle=vehicle, today=date.today().isoformat())

        cursor.execute(
            '''
            SELECT id FROM rentals
            WHERE user_id = ? AND vehicle_id = ? AND status IN ('Pending','Approved')
            ''',
            (session['user_id'], vehicle_id)
        )
        if cursor.fetchone():
            conn.close()
            flash("You already have an active booking for this vehicle.", "error")
            return redirect(url_for('vehicles'))

        days       = (end - start).days
        total_cost = days * vehicle['price']

        cursor.execute(
            '''
            INSERT INTO rentals (user_id, vehicle_id, start_date, end_date, total_cost)
            VALUES (?, ?, ?, ?, ?)
            ''',
            (session['user_id'], vehicle_id, start_str, end_str, total_cost)
        )
        cursor.execute("UPDATE vehicles SET available = 0 WHERE id = ?", (vehicle_id,))
        conn.commit()
        conn.close()

        flash(f"Booking submitted for {vehicle['name']}! Awaiting renter approval.", "success")
        return redirect(url_for('my_bookings'))

    conn.close()
    return render_template('book.html', vehicle=vehicle, today=date.today().isoformat())


@app.route('/cancel_booking/<int:booking_id>', methods=['POST'])
@login_required
def cancel_booking(booking_id):
    conn   = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM rentals WHERE id = ? AND user_id = ?",
        (booking_id, session['user_id'])
    )
    booking = cursor.fetchone()
    if not booking:
        conn.close()
        flash("Booking not found.", "error")
        return redirect(url_for('my_bookings'))

    if booking['status'] != 'Pending':
        conn.close()
        flash("Only pending bookings can be cancelled.", "error")
        return redirect(url_for('my_bookings'))

    cursor.execute("DELETE FROM rentals WHERE id = ?", (booking_id,))
    cursor.execute("UPDATE vehicles SET available = 1 WHERE id = ?", (booking['vehicle_id'],))
    conn.commit()
    conn.close()
    flash("Booking cancelled.", "success")
    return redirect(url_for('my_bookings'))


@app.route('/my_bookings')
@login_required
def my_bookings():
    conn   = get_db()
    cursor = conn.cursor()
    cursor.execute(
        '''
        SELECT vehicles.name, vehicles.vehicle_type, vehicles.price,
               rentals.status, rentals.start_date, rentals.end_date,
               rentals.total_cost, rentals.id, vehicles.id AS vehicle_id,
               users.username AS owner_name, users.id AS owner_id
        FROM rentals
        JOIN vehicles ON rentals.vehicle_id = vehicles.id
        JOIN users    ON vehicles.owner_id   = users.id
        WHERE rentals.user_id = ?
        ORDER BY rentals.id DESC
        ''',
        (session['user_id'],)
    )
    bookings = cursor.fetchall()
    conn.close()
    return render_template('bookings.html', bookings=bookings)


@app.route('/admin')
@admin_required
def admin_dashboard():
    conn   = get_db()
    cursor = conn.cursor()


    cursor.execute("SELECT COUNT(*) FROM users WHERE is_admin = 0")
    total_users = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM users WHERE role='renter' AND is_admin=0")
    total_renters = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM users WHERE role='rentee' AND is_admin=0")
    total_rentees = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM vehicles")
    total_listings = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM rentals")
    total_bookings = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM rentals WHERE status='Pending'")
    pending_bookings = cursor.fetchone()[0]

    cursor.execute("SELECT COALESCE(SUM(total_cost),0) FROM rentals WHERE status IN ('Approved','Returned')")
    total_revenue = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM users WHERE is_verified=0 AND is_admin=0")
    unverified_count = cursor.fetchone()[0]

    # user list
    cursor.execute(
        "SELECT id, username, email, role, is_verified FROM users WHERE is_admin=0 ORDER BY id DESC"
    )
    users = cursor.fetchall()

    conn.close()
    return render_template(
        'admin.html',
        users=users,
        total_users=total_users,
        total_renters=total_renters,
        total_rentees=total_rentees,
        total_listings=total_listings,
        total_bookings=total_bookings,
        pending_bookings=pending_bookings,
        total_revenue=total_revenue,
        unverified_count=unverified_count,
    )


@app.route('/verify_user/<int:user_id>', methods=['POST'])
@admin_required
def verify_user(user_id):
    conn   = get_db()
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET is_verified = 1 WHERE id = ?", (user_id,))
    conn.commit()
    conn.close()
    flash("User verified.", "success")
    return redirect(url_for('admin_dashboard'))


@app.route('/unverify_user/<int:user_id>', methods=['POST'])
@admin_required
def unverify_user(user_id):
    conn   = get_db()
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET is_verified = 0 WHERE id = ?", (user_id,))
    conn.commit()
    conn.close()
    flash("User verification revoked.", "success")
    return redirect(url_for('admin_dashboard'))


init_db()
if __name__ == '__main__':
    debug_mode = os.environ.get('FLASK_DEBUG') == '1'
    app.run(debug=debug_mode)
