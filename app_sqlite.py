# app_sqlite.py - Working Email Version with REAL email sending
import os
from flask import Flask, render_template, request, jsonify, session, redirect, url_for
from functools import wraps
from datetime import datetime, timedelta
import hashlib
import secrets
import sqlite3
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.application import MIMEApplication
import io
import csv

app = Flask(__name__)
app.secret_key = os.urandom(24)

# SQLite Database
DATABASE = 'invoice_system.db'

# Email Configuration - YOUR CREDENTIALS (Update these)
EMAIL_HOST = "smtp.gmail.com"
EMAIL_PORT = 587
EMAIL_USER = "msriharini15@gmail.com"
EMAIL_PASSWORD = "upsw nrih ztys lkze"  # Your App Password

def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute("PRAGMA table_info(users)")
    columns = [column[1] for column in cursor.fetchall()]
    
    if 'id' not in columns:
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                phone TEXT,
                company_name TEXT,
                company_address TEXT,
                gst_number TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
    else:
        if 'company_name' not in columns:
            cursor.execute('ALTER TABLE users ADD COLUMN company_name TEXT')
        if 'company_address' not in columns:
            cursor.execute('ALTER TABLE users ADD COLUMN company_address TEXT')
        if 'gst_number' not in columns:
            cursor.execute('ALTER TABLE users ADD COLUMN gst_number TEXT')
        if 'phone' not in columns:
            cursor.execute('ALTER TABLE users ADD COLUMN phone TEXT')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            phone TEXT,
            address TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS main_categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            icon TEXT,
            description TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS sub_categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            main_category_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            description TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (main_category_id) REFERENCES main_categories(id) ON DELETE CASCADE,
            UNIQUE(main_category_id, name)
        )
    ''')
    
    cursor.execute("PRAGMA table_info(invoices)")
    invoice_columns = [column[1] for column in cursor.fetchall()]
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_code TEXT UNIQUE NOT NULL,
            product_name TEXT NOT NULL,
            sku TEXT UNIQUE,
            main_category_id INTEGER,
            sub_category_id INTEGER,
            brand TEXT,
            description TEXT,
            purchase_price REAL DEFAULT 0,
            selling_price REAL NOT NULL,
            gst REAL DEFAULT 18,
            discount REAL DEFAULT 0,
            quantity INTEGER DEFAULT 0,
            unit TEXT DEFAULT 'pcs',
            low_stock_alert INTEGER DEFAULT 5,
            status TEXT DEFAULT 'active',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (main_category_id) REFERENCES main_categories(id),
            FOREIGN KEY (sub_category_id) REFERENCES sub_categories(id)
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS invoices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            invoice_number TEXT UNIQUE NOT NULL,
            customer_id INTEGER NOT NULL,
            issue_date DATE NOT NULL,
            due_date DATE NOT NULL,
            status TEXT DEFAULT 'draft',
            total_amount REAL DEFAULT 0,
            payment_method TEXT DEFAULT 'Credit Card',
            notes TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE CASCADE
        )
    ''')
    
    if 'payment_method' not in invoice_columns:
        try:
            cursor.execute('ALTER TABLE invoices ADD COLUMN payment_method TEXT DEFAULT "Credit Card"')
        except:
            pass
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS invoice_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            invoice_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL,
            unit_price REAL NOT NULL,
            total_price REAL NOT NULL,
            FOREIGN KEY (invoice_id) REFERENCES invoices(id) ON DELETE CASCADE,
            FOREIGN KEY (product_id) REFERENCES products(id)
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT NOT NULL,
            amount REAL NOT NULL,
            date DATE NOT NULL,
            description TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            invoice_id INTEGER NOT NULL,
            amount REAL NOT NULL,
            payment_date DATE NOT NULL,
            payment_method TEXT,
            status TEXT DEFAULT 'completed',
            FOREIGN KEY (invoice_id) REFERENCES invoices(id) ON DELETE CASCADE
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS stock_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL,
            type TEXT NOT NULL,
            reference_id INTEGER,
            notes TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (product_id) REFERENCES products(id)
        )
    ''')
    
    main_categories_data = [
        ('Electronics', 'bi-laptop'),
        ('Grocery', 'bi-cart'),
        ('Fashion', 'bi-bag'),
        ('Office Supplies', 'bi-briefcase'),
        ('Hardware', 'bi-tools'),
        ('Medical / Pharmacy', 'bi-capsule'),
        ('Computer & IT', 'bi-pc-display'),
        ('Furniture', 'bi-couch'),
        ('Services', 'bi-headset')
    ]
    
    for cat in main_categories_data:
        cursor.execute("INSERT OR IGNORE INTO main_categories (name, icon) VALUES (?, ?)", cat)
    
    sub_categories_data = {
        'Electronics': ['Laptop', 'Mobile', 'Charger', 'Keyboard', 'Mouse', 'Printer', 'Monitor', 'Headphones'],
        'Grocery': ['Rice', 'Oil', 'Snacks', 'Beverages', 'Dairy Products', 'Spices', 'Vegetables', 'Fruits'],
        'Fashion': ['Shirt', 'T-Shirt', 'Jeans', 'Shoes', 'Accessories', 'Jacket', 'Saree', 'Kurta'],
        'Office Supplies': ['Pen', 'Paper', 'Files', 'Printer Ink', 'Notebook', 'Stapler', 'Scissors', 'Tape'],
        'Hardware': ['Pipes', 'Cement', 'Paint', 'Tools', 'Electrical Items', 'Wires', 'Switches', 'Fittings'],
        'Medical / Pharmacy': ['Tablets', 'Syrup', 'Injection', 'Medical Equipment', 'Creams', 'Bandages', 'Vitamins'],
        'Computer & IT': ['Software License', 'Antivirus', 'Web Hosting', 'RAM', 'SSD', 'Hard Drive', 'Processor', 'Motherboard'],
        'Furniture': ['Chair', 'Table', 'Sofa', 'Cupboard', 'Bed', 'Desk', 'Bookshelf', 'Cabinet'],
        'Services': ['Web Development', 'AMC Service', 'Installation', 'Maintenance', 'Consulting', 'Design', 'Support']
    }
    
    for main_cat, sub_cats in sub_categories_data.items():
        cursor.execute("SELECT id FROM main_categories WHERE name = ?", (main_cat,))
        main_id = cursor.fetchone()
        if main_id:
            for sub_cat in sub_cats:
                cursor.execute("INSERT OR IGNORE INTO sub_categories (main_category_id, name) VALUES (?, ?)", 
                              (main_id[0], sub_cat))
    
    cursor.execute("SELECT COUNT(*) as count FROM users")
    user_count = cursor.fetchone()['count']
    if user_count == 0:
        cursor.execute('''
            INSERT INTO users (username, email, password_hash, company_name, company_address, gst_number)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', ('admin', 'admin@invoiceflow.com', hash_password('admin123'), 'Landscape Creations', '123 Business Street, City, Country 12345', '27AAACA1234A1Z'))
    
    conn.commit()
    conn.close()
    print("SQLite Database initialized successfully!")

def hash_password(password):
    return hashlib.sha256(password.encode()).hexdigest()

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        data = request.get_json() if request.is_json else request.form
        email = data.get('email')
        password = data.get('password')
        
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM users WHERE email = ?', (email,))
        user = cursor.fetchone()
        conn.close()
        
        if user and user['password_hash'] == hash_password(password):
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['email'] = user['email']
            try:
                session['company_name'] = user['company_name'] if user['company_name'] else 'Landscape Creations'
            except:
                session['company_name'] = 'Landscape Creations'
            return jsonify({'success': True, 'redirect': url_for('dashboard')})
        return jsonify({'success': False, 'message': 'Invalid credentials'}), 401
    
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        data = request.get_json() if request.is_json else request.form
        username = data.get('username')
        email = data.get('email')
        password = data.get('password')
        
        conn = get_db()
        cursor = conn.cursor()
        try:
            cursor.execute(
                'INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?)',
                (username, email, hash_password(password))
            )
            conn.commit()
            return jsonify({'success': True, 'redirect': url_for('login')})
        except Exception as e:
            return jsonify({'success': False, 'message': str(e)}), 400
        finally:
            conn.close()
    
    return render_template('register.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/api/dashboard/stats')
@login_required
def dashboard_stats():
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('SELECT COUNT(*) as count FROM customers')
    total_customers = cursor.fetchone()['count']
    
    cursor.execute('SELECT COUNT(*) as count FROM products')
    total_products = cursor.fetchone()['count']
    
    cursor.execute('SELECT COUNT(*) as count, COALESCE(SUM(total_amount), 0) as total FROM invoices WHERE status != "draft"')
    invoice_data = cursor.fetchone()
    total_invoices = invoice_data['count'] if invoice_data else 0
    total_revenue = float(invoice_data['total']) if invoice_data and invoice_data['total'] else 0
    
    cursor.execute('SELECT COUNT(*) as count FROM invoices WHERE status = "paid"')
    paid_invoices = cursor.fetchone()['count']
    
    cursor.execute('SELECT COUNT(*) as count FROM invoices WHERE status = "overdue"')
    overdue_invoices = cursor.fetchone()['count']
    
    cursor.execute('''
        UPDATE invoices SET status = 'overdue' 
        WHERE date(due_date) < date('now') AND status != 'paid'
    ''')
    conn.commit()
    
    conn.close()
    
    return jsonify({
        'total_customers': total_customers,
        'total_products': total_products,
        'total_invoices': total_invoices,
        'total_revenue': total_revenue,
        'paid_invoices': paid_invoices,
        'overdue_invoices': overdue_invoices
    })

@app.route('/api/invoices')
@login_required
def get_invoices():
    search = request.args.get('search', '')
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('''
        UPDATE invoices SET status = 'overdue' 
        WHERE date(due_date) < date('now') AND status != 'paid'
    ''')
    conn.commit()
    
    query = '''
        SELECT i.*, c.name as customer_name, c.email as customer_email
        FROM invoices i
        JOIN customers c ON i.customer_id = c.id
        WHERE i.invoice_number LIKE ? OR c.name LIKE ?
        ORDER BY i.created_at DESC
    '''
    search_term = f'%{search}%'
    cursor.execute(query, (search_term, search_term))
    invoices = cursor.fetchall()
    conn.close()
    
    return jsonify([dict(invoice) for invoice in invoices])

@app.route('/api/invoices/<int:invoice_id>')
@login_required
def get_invoice(invoice_id):
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('''
        SELECT i.*, c.name as customer_name, c.email, c.phone, c.address
        FROM invoices i
        JOIN customers c ON i.customer_id = c.id
        WHERE i.id = ?
    ''', (invoice_id,))
    invoice = cursor.fetchone()
    
    cursor.execute('''
        SELECT ii.*, p.product_name as product_name
        FROM invoice_items ii
        JOIN products p ON ii.product_id = p.id
        WHERE ii.invoice_id = ?
    ''', (invoice_id,))
    items = cursor.fetchall()
    conn.close()
    
    return jsonify({'invoice': dict(invoice) if invoice else None, 'items': [dict(item) for item in items]})

@app.route('/api/invoices', methods=['POST'])
@login_required
def create_invoice():
    data = request.get_json()
    invoice_number = f"INV-{datetime.now().strftime('%Y%m%d')}-{secrets.randbelow(10000):04d}"
    
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('''
        INSERT INTO invoices (invoice_number, customer_id, issue_date, due_date, status, payment_method, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', (
        invoice_number,
        data['customer_id'],
        data['issue_date'],
        data['due_date'],
        data['status'],
        data.get('payment_method', 'Credit Card'),
        data.get('notes', '')
    ))
    
    invoice_id = cursor.lastrowid
    total_amount = 0
    
    for item in data['items']:
        unit_price = float(item['unit_price'])
        quantity = int(item['quantity'])
        total_price = unit_price * quantity
        total_amount += total_price
        
        cursor.execute('''
            INSERT INTO invoice_items (invoice_id, product_id, quantity, unit_price, total_price)
            VALUES (?, ?, ?, ?, ?)
        ''', (invoice_id, item['product_id'], quantity, unit_price, total_price))
        
        cursor.execute('UPDATE products SET quantity = quantity - ? WHERE id = ?', (quantity, item['product_id']))
        
        cursor.execute('''
            INSERT INTO stock_history (product_id, quantity, type, reference_id, notes)
            VALUES (?, ?, 'out', ?, 'Invoice created')
        ''', (item['product_id'], quantity, invoice_id))
    
    cursor.execute('UPDATE invoices SET total_amount = ? WHERE id = ?', (total_amount, invoice_id))
    conn.commit()
    conn.close()
    
    return jsonify({'success': True, 'invoice_id': invoice_id, 'invoice_number': invoice_number})

@app.route('/api/invoices/<int:invoice_id>', methods=['PUT'])
@login_required
def update_invoice(invoice_id):
    data = request.get_json()
    
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('SELECT product_id, quantity FROM invoice_items WHERE invoice_id = ?', (invoice_id,))
    old_items = cursor.fetchall()
    for item in old_items:
        cursor.execute('UPDATE products SET quantity = quantity + ? WHERE id = ?', (item['quantity'], item['product_id']))
        cursor.execute('''
            INSERT INTO stock_history (product_id, quantity, type, reference_id, notes)
            VALUES (?, ?, 'in', ?, 'Invoice updated - stock restored')
        ''', (item['product_id'], item['quantity'], invoice_id))
    
    cursor.execute('DELETE FROM invoice_items WHERE invoice_id = ?', (invoice_id,))
    
    cursor.execute('''
        UPDATE invoices 
        SET customer_id = ?, issue_date = ?, due_date = ?, status = ?, payment_method = ?, notes = ?
        WHERE id = ?
    ''', (data['customer_id'], data['issue_date'], data['due_date'], data['status'], data.get('payment_method', 'Credit Card'), data.get('notes', ''), invoice_id))
    
    total_amount = 0
    for item in data['items']:
        unit_price = float(item['unit_price'])
        quantity = int(item['quantity'])
        total_price = unit_price * quantity
        total_amount += total_price
        
        cursor.execute('''
            INSERT INTO invoice_items (invoice_id, product_id, quantity, unit_price, total_price)
            VALUES (?, ?, ?, ?, ?)
        ''', (invoice_id, item['product_id'], quantity, unit_price, total_price))
        
        cursor.execute('UPDATE products SET quantity = quantity - ? WHERE id = ?', (quantity, item['product_id']))
        cursor.execute('''
            INSERT INTO stock_history (product_id, quantity, type, reference_id, notes)
            VALUES (?, ?, 'out', ?, 'Invoice updated - stock deducted')
        ''', (item['product_id'], quantity, invoice_id))
    
    cursor.execute('UPDATE invoices SET total_amount = ? WHERE id = ?', (total_amount, invoice_id))
    conn.commit()
    conn.close()
    
    return jsonify({'success': True})

@app.route('/api/invoices/<int:invoice_id>', methods=['DELETE'])
@login_required
def delete_invoice(invoice_id):
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('SELECT product_id, quantity FROM invoice_items WHERE invoice_id = ?', (invoice_id,))
    items = cursor.fetchall()
    for item in items:
        cursor.execute('UPDATE products SET quantity = quantity + ? WHERE id = ?', (item['quantity'], item['product_id']))
        cursor.execute('''
            INSERT INTO stock_history (product_id, quantity, type, reference_id, notes)
            VALUES (?, ?, 'in', ?, 'Invoice deleted - stock restored')
        ''', (item['product_id'], item['quantity'], invoice_id))
    
    cursor.execute('DELETE FROM invoices WHERE id = ?', (invoice_id,))
    conn.commit()
    conn.close()
    return jsonify({'success': True})

@app.route('/api/invoices/<int:invoice_id>/duplicate', methods=['POST'])
@login_required
def duplicate_invoice(invoice_id):
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('SELECT * FROM invoices WHERE id = ?', (invoice_id,))
    original = cursor.fetchone()
    
    new_invoice_number = f"INV-{datetime.now().strftime('%Y%m%d')}-{secrets.randbelow(10000):04d}"
    
    payment_method = original['payment_method'] if 'payment_method' in original.keys() else 'Credit Card'
    
    cursor.execute('''
        INSERT INTO invoices (invoice_number, customer_id, issue_date, due_date, status, payment_method, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', (new_invoice_number, original['customer_id'], datetime.now().date(), 
          datetime.now().date() + timedelta(days=30), 'draft', payment_method, original['notes']))
    
    new_invoice_id = cursor.lastrowid
    
    cursor.execute('SELECT * FROM invoice_items WHERE invoice_id = ?', (invoice_id,))
    items = cursor.fetchall()
    
    total_amount = 0
    for item in items:
        cursor.execute('''
            INSERT INTO invoice_items (invoice_id, product_id, quantity, unit_price, total_price)
            VALUES (?, ?, ?, ?, ?)
        ''', (new_invoice_id, item['product_id'], item['quantity'], item['unit_price'], item['total_price']))
        total_amount += item['total_price']
        cursor.execute('UPDATE products SET quantity = quantity - ? WHERE id = ?', (item['quantity'], item['product_id']))
        cursor.execute('''
            INSERT INTO stock_history (product_id, quantity, type, reference_id, notes)
            VALUES (?, ?, 'out', ?, 'Invoice duplicated')
        ''', (item['product_id'], item['quantity'], new_invoice_id))
    
    cursor.execute('UPDATE invoices SET total_amount = ? WHERE id = ?', (total_amount, new_invoice_id))
    conn.commit()
    conn.close()
    
    return jsonify({'success': True, 'new_invoice_id': new_invoice_id, 'invoice_number': new_invoice_number})

# ==================== HTML Invoice Generation ====================

@app.route('/api/invoices/<int:invoice_id>/download-html')
@login_required
def download_invoice_html(invoice_id):
    """Download invoice as HTML"""
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('''
        SELECT i.*, c.name as customer_name, c.email, c.phone, c.address
        FROM invoices i
        JOIN customers c ON i.customer_id = c.id
        WHERE i.id = ?
    ''', (invoice_id,))
    invoice = cursor.fetchone()
    
    cursor.execute('''
        SELECT ii.*, p.product_name as product_name
        FROM invoice_items ii
        JOIN products p ON ii.product_id = p.id
        WHERE ii.invoice_id = ?
    ''', (invoice_id,))
    items = cursor.fetchall()
    
    cursor.execute('SELECT company_name, company_address, phone, email, gst_number FROM users WHERE id = ?', (session['user_id'],))
    company_info = cursor.fetchone()
    conn.close()
    
    if not invoice:
        return jsonify({'success': False, 'message': 'Invoice not found'}), 404
    
    invoice_dict = dict(invoice)
    items_list = [dict(item) for item in items]
    company_dict = dict(company_info) if company_info else {}
    
    company_name = company_dict.get('company_name') or session.get('company_name', 'Landscape Creations')
    company_address = company_dict.get('company_address') or '123 Business Street, City, Country 12345'
    company_email = company_dict.get('email') or session.get('email', 'admin@invoiceflow.com')
    company_phone = company_dict.get('phone') or '+91 98765 43210'
    gst_number = company_dict.get('gst_number') or '27AAACA1234A1Z'
    
    issue_date = datetime.strptime(invoice_dict['issue_date'], '%Y-%m-%d') if isinstance(invoice_dict['issue_date'], str) else invoice_dict['issue_date']
    formatted_date = issue_date.strftime('%d %B %Y').upper() if issue_date else 'N/A'
    
    subtotal = sum(float(item['total_price']) for item in items_list)
    tax_rate = 5
    tax_amount = subtotal * (tax_rate / 100)
    total_amount = subtotal + tax_amount
    
    payment_method = invoice_dict.get('payment_method', 'Credit Card')
    if not payment_method:
        payment_method = 'Credit Card'
    
    customer_address = invoice_dict.get('address') or ''
    customer_phone = invoice_dict.get('phone') or ''
    
    html_content = f'''
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <title>Invoice {invoice_dict['invoice_number']}</title>
        <style>
            body {{
                font-family: 'Segoe UI', Arial, sans-serif;
                margin: 0;
                padding: 40px;
                background: #f5f7fa;
            }}
            .invoice-container {{
                max-width: 800px;
                margin: 0 auto;
                background: white;
                border-radius: 16px;
                box-shadow: 0 10px 40px rgba(0,0,0,0.1);
                overflow: hidden;
            }}
            .invoice-header {{
                background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                color: white;
                padding: 30px;
                text-align: center;
            }}
            .invoice-header h1 {{
                margin: 0;
                font-size: 28px;
            }}
            .invoice-body {{
                padding: 30px;
            }}
            .company-info {{
                display: flex;
                justify-content: space-between;
                margin-bottom: 30px;
                padding-bottom: 20px;
                border-bottom: 2px solid #e0e0e0;
            }}
            .company-details h2 {{
                margin: 0 0 5px 0;
                color: #667eea;
                font-size: 20px;
            }}
            .company-details p {{
                margin: 3px 0;
                font-size: 11px;
                color: #666;
            }}
            .invoice-details {{
                text-align: right;
            }}
            .invoice-details p {{
                margin: 5px 0;
                font-size: 12px;
            }}
            .invoice-details strong {{
                color: #333;
            }}
            .bill-section {{
                display: flex;
                justify-content: space-between;
                margin-bottom: 30px;
                background: #f8f9fa;
                padding: 20px;
                border-radius: 12px;
            }}
            .bill-to, .bill-from {{
                width: 48%;
            }}
            .bill-to h4, .bill-from h4 {{
                margin: 0 0 10px 0;
                color: #667eea;
                font-size: 14px;
            }}
            .bill-to p, .bill-from p {{
                margin: 5px 0;
                font-size: 12px;
                color: #555;
            }}
            table {{
                width: 100%;
                border-collapse: collapse;
                margin: 20px 0;
            }}
            th {{
                background: #667eea;
                color: white;
                padding: 12px;
                text-align: left;
                font-size: 12px;
            }}
            td {{
                padding: 10px 12px;
                border-bottom: 1px solid #e0e0e0;
                font-size: 12px;
            }}
            .totals {{
                text-align: right;
                margin-top: 20px;
                padding-top: 20px;
                border-top: 2px solid #e0e0e0;
            }}
            .totals p {{
                margin: 5px 0;
                font-size: 14px;
            }}
            .totals .grand-total {{
                font-size: 18px;
                font-weight: bold;
                color: #667eea;
            }}
            .thankyou {{
                text-align: center;
                margin-top: 30px;
                padding-top: 20px;
                border-top: 1px solid #e0e0e0;
            }}
            .thankyou h3 {{
                color: #667eea;
                margin: 0;
            }}
            .thankyou p {{
                font-size: 11px;
                color: #666;
                margin-top: 5px;
            }}
            @media print {{
                body {{
                    padding: 0;
                    background: white;
                }}
                .invoice-container {{
                    box-shadow: none;
                    border-radius: 0;
                }}
            }}
        </style>
    </head>
    <body>
        <div class="invoice-container">
            <div class="invoice-header">
                <h1>INVOICE</h1>
            </div>
            <div class="invoice-body">
                <div class="company-info">
                    <div class="company-details">
                        <h2>{company_name}</h2>
                        <p>{company_address}</p>
                        <p>Phone: {company_phone} | Email: {company_email}</p>
                        <p>GST: {gst_number}</p>
                    </div>
                    <div class="invoice-details">
                        <p><strong>INVOICE #</strong><br>{invoice_dict['invoice_number']}</p>
                        <p><strong>DATE</strong><br>{formatted_date}</p>
                        <p><strong>PAYMENT METHOD</strong><br>{payment_method}</p>
                        <p><strong>AMOUNT DUE</strong><br>₹{float(invoice_dict['total_amount']):,.2f}</p>
                    </div>
                </div>
                
                <div class="bill-section">
                    <div class="bill-to">
                        <h4>BILL TO:</h4>
                        <p><strong>{invoice_dict['customer_name']}</strong></p>
                        <p>{customer_address if customer_address else 'N/A'}</p>
                        <p>{customer_phone if customer_phone else ''}</p>
                        <p>{invoice_dict['email']}</p>
                    </div>
                    <div class="bill-from">
                        <h4>BILL FROM:</h4>
                        <p><strong>{company_name}</strong></p>
                        <p>{company_address}</p>
                        <p>{company_phone}</p>
                        <p>{company_email}</p>
                    </div>
                </div>
                
                </table>
                    <thead>
                        <tr><th>Items</th><th>Quantity</th><th>Price</th><th>Total Amount</th></tr>
                    </thead>
                    <tbody>
                        {''.join(f'<tr><td>{item["product_name"]}</td><td>{item["quantity"]}</td><td>₹{float(item["unit_price"]):,.2f}</td><td>₹{float(item["total_price"]):,.2f}</td></tr>' for item in items_list)}
                        {''.join('<tr><td>-</td><td>-</td><td>-</td><td>-</td></tr>' for _ in range(max(0, 8 - len(items_list))))}
                    </tbody>
                </table>
                
                <div class="totals">
                    <p>SUBTOTAL: ₹{subtotal:,.2f}</p>
                    <p>TAX ({tax_rate}%): ₹{tax_amount:,.2f}</p>
                    <p class="grand-total">TOTAL: ₹{total_amount:,.2f}</p>
                </div>
                
                <div class="thankyou">
                    <h3>THANK YOU!</h3>
                    <p>Thank you for your business! Please contact us for any queries.</p>
                </div>
            </div>
        </div>
    </body>
    </html>
    '''
    
    return html_content, 200, {
        'Content-Type': 'text/html',
        'Content-Disposition': f'inline; filename=invoice_{invoice_dict["invoice_number"]}.html'
    }

@app.route('/api/invoices/<int:invoice_id>/download-pdf')
@login_required
def download_invoice_pdf(invoice_id):
    """Download invoice as HTML (print to PDF from browser)"""
    return download_invoice_html(invoice_id)

# ==================== Email Invoice Route - REAL EMAIL SENDING ====================

@app.route('/api/invoices/<int:invoice_id>/send-email', methods=['POST'])
@login_required
def send_invoice_email(invoice_id):
    data = request.get_json()
    customer_email = data.get('email')
    subject = data.get('subject', f'Invoice from InvoiceFlow')
    
    if not customer_email:
        return jsonify({'success': False, 'message': 'Customer email required'}), 400
    
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('''
        SELECT i.*, c.name as customer_name, c.email, c.phone, c.address
        FROM invoices i
        JOIN customers c ON i.customer_id = c.id
        WHERE i.id = ?
    ''', (invoice_id,))
    invoice = cursor.fetchone()
    
    cursor.execute('''
        SELECT ii.*, p.product_name as product_name
        FROM invoice_items ii
        JOIN products p ON ii.product_id = p.id
        WHERE ii.invoice_id = ?
    ''', (invoice_id,))
    items = cursor.fetchall()
    conn.close()
    
    if not invoice:
        return jsonify({'success': False, 'message': 'Invoice not found'}), 404
    
    invoice_dict = dict(invoice)
    total = sum(item['total_price'] for item in items)
    tax_rate = 5
    tax_amount = total * (tax_rate / 100)
    grand_total = total + tax_amount
    
    # Professional Email HTML
    email_html = f'''
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <title>Invoice {invoice_dict['invoice_number']}</title>
        <style>
            body {{ font-family: 'Segoe UI', Arial, sans-serif; background: #f0f2f5; margin: 0; padding: 20px; }}
            .email-container {{ max-width: 650px; margin: 0 auto; background: white; border-radius: 16px; overflow: hidden; box-shadow: 0 4px 12px rgba(0,0,0,0.1); }}
            .header {{ background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); padding: 30px; text-align: center; color: white; }}
            .header h2 {{ margin: 0; font-size: 24px; }}
            .header p {{ margin: 5px 0 0; opacity: 0.9; }}
            .content {{ padding: 30px; }}
            .greeting {{ font-size: 16px; margin-bottom: 20px; }}
            .invoice-details {{ background: #f8f9fa; border-radius: 12px; padding: 20px; margin: 20px 0; }}
            .detail-row {{ display: flex; justify-content: space-between; margin-bottom: 10px; padding-bottom: 8px; border-bottom: 1px solid #e0e0e0; }}
            .detail-label {{ font-weight: 600; color: #555; }}
            .detail-value {{ color: #333; }}
            .amount-box {{ background: linear-gradient(135deg, #667eea, #764ba2); color: white; padding: 20px; border-radius: 12px; text-align: center; margin: 20px 0; }}
            .amount-box .label {{ font-size: 14px; opacity: 0.9; }}
            .amount-box .value {{ font-size: 32px; font-weight: bold; }}
            table {{ width: 100%; border-collapse: collapse; margin: 20px 0; }}
            th {{ background: #667eea; color: white; padding: 12px; text-align: left; font-size: 12px; }}
            td {{ padding: 10px 12px; border-bottom: 1px solid #e0e0e0; font-size: 13px; }}
            .totals {{ text-align: right; margin-top: 20px; }}
            .totals p {{ margin: 5px 0; }}
            .button {{ display: inline-block; background: linear-gradient(135deg, #667eea, #764ba2); color: white; text-decoration: none; padding: 12px 30px; border-radius: 8px; margin: 20px 0; }}
            .footer {{ text-align: center; padding: 20px; background: #f8f9fa; font-size: 12px; color: #666; }}
        </style>
    </head>
    <body>
        <div class="email-container">
            <div class="header">
                <h2>INVOICE #{invoice_dict['invoice_number']}</h2>
                <p>Thank you for your business!</p>
            </div>
            <div class="content">
                <div class="greeting">
                    Dear <strong>{invoice_dict['customer_name']}</strong>,
                </div>
                
                <p>Please find your invoice details below. We appreciate your prompt payment.</p>
                
                <div class="invoice-details">
                    <div class="detail-row">
                        <span class="detail-label">Invoice Number:</span>
                        <span class="detail-value">{invoice_dict['invoice_number']}</span>
                    </div>
                    <div class="detail-row">
                        <span class="detail-label">Issue Date:</span>
                        <span class="detail-value">{invoice_dict['issue_date']}</span>
                    </div>
                    <div class="detail-row">
                        <span class="detail-label">Due Date:</span>
                        <span class="detail-value">{invoice_dict['due_date']}</span>
                    </div>
                    <div class="detail-row">
                        <span class="detail-label">Payment Method:</span>
                        <span class="detail-value">{invoice_dict.get('payment_method', 'Credit Card')}</span>
                    </div>
                </div>
                
                <div class="amount-box">
                    <div class="label">TOTAL AMOUNT DUE</div>
                    <div class="value">₹{grand_total:,.2f}</div>
                </div>
                
                <h3 style="margin: 20px 0 10px 0;">Items Summary</h3>
                <table>
                    <thead>
                        <tr><th>Item</th><th>Qty</th><th>Price</th><th>Total</th></tr>
                    </thead>
                    <tbody>
                        {''.join(f'<tr><td>{item["product_name"]}</td><td style="text-align:center">{item["quantity"]}</td><td style="text-align:right">₹{float(item["unit_price"]):,.2f}</td><td style="text-align:right">₹{float(item["total_price"]):,.2f}</td></tr>' for item in items)}
                    </tbody>
                </table>
                
                <div class="totals">
                    <p><strong>Subtotal:</strong> ₹{total:,.2f}</p>
                    <p><strong>Tax ({tax_rate}%):</strong> ₹{tax_amount:,.2f}</p>
                    <p style="font-size: 18px; margin-top: 10px;"><strong>Grand Total:</strong> ₹{grand_total:,.2f}</p>
                </div>
                
                <div style="text-align: center;">
                    <a href="http://localhost:5000/api/invoices/{invoice_id}/download-html" class="button">📄 View Full Invoice</a>
                </div>
                
                <p style="font-size: 12px; color: #666; margin-top: 20px;">
                    <strong>Payment Instructions:</strong><br>
                    Please make payment by the due date. For bank transfers, use invoice number as reference.<br>
                    Late payments may incur additional charges.
                </p>
            </div>
            <div class="footer">
                <p><strong>InvoiceFlow</strong> - Professional Invoicing Solution</p>
                <p>For any queries, please contact us at support@invoiceflow.com</p>
                <p style="margin-top: 10px;">This is an automated email, please do not reply directly.</p>
            </div>
        </div>
    </body>
    </html>
    '''
    
    try:
        # Create email message
        msg = MIMEMultipart('alternative')
        msg['From'] = EMAIL_USER
        msg['To'] = customer_email
        msg['Subject'] = subject or f"Invoice {invoice_dict['invoice_number']} from InvoiceFlow"
        msg['Reply-To'] = EMAIL_USER
        
        # Attach HTML version
        msg.attach(MIMEText(email_html, 'html'))
        
        # Send email
        print(f"📧 Attempting to send email to: {customer_email}")
        
        server = smtplib.SMTP(EMAIL_HOST, EMAIL_PORT)
        server.set_debuglevel(0)
        server.starttls()
        server.login(EMAIL_USER, EMAIL_PASSWORD)
        server.send_message(msg)
        server.quit()
        
        print(f"✅ Email sent successfully to: {customer_email}")
        return jsonify({'success': True, 'message': f'Invoice sent successfully to {customer_email}'})
        
    except smtplib.SMTPAuthenticationError as e:
        print(f"❌ Authentication Error: {e}")
        return jsonify({'success': False, 'message': 'Email authentication failed. Please check your email credentials.'}), 500
    except Exception as e:
        print(f"❌ Email sending failed: {str(e)}")
        return jsonify({'success': False, 'message': f'Failed to send email: {str(e)}'}), 500

# ==================== Bulk Export Route ====================

@app.route('/api/invoices/bulk-export', methods=['POST'])
@login_required
def bulk_export_invoices():
    data = request.get_json()
    invoice_ids = data.get('invoice_ids', [])
    
    if not invoice_ids:
        return jsonify({'success': False, 'message': 'No invoices selected'}), 400
    
    conn = get_db()
    cursor = conn.cursor()
    
    placeholders = ','.join('?' * len(invoice_ids))
    cursor.execute(f'''
        SELECT i.*, c.name as customer_name, c.email
        FROM invoices i
        JOIN customers c ON i.customer_id = c.id
        WHERE i.id IN ({placeholders})
    ''', invoice_ids)
    invoices = cursor.fetchall()
    conn.close()
    
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Invoice #', 'Customer', 'Issue Date', 'Due Date', 'Total Amount', 'Status', 'Payment Method'])
    
    for inv in invoices:
        inv_dict = dict(inv)
        writer.writerow([
            inv_dict['invoice_number'],
            inv_dict['customer_name'],
            inv_dict['issue_date'],
            inv_dict['due_date'],
            f"₹{inv_dict['total_amount']:,.2f}",
            inv_dict['status'],
            inv_dict.get('payment_method', 'Credit Card')
        ])
    
    output.seek(0)
    return output.getvalue(), 200, {
        'Content-Type': 'text/csv',
        'Content-Disposition': f'attachment; filename=invoices_export_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv'
    }

# ==================== User Profile Route ====================

@app.route('/api/user/profile', methods=['GET', 'PUT'])
@login_required
def user_profile():
    conn = get_db()
    cursor = conn.cursor()
    
    if request.method == 'GET':
        cursor.execute('SELECT id, username, email, phone, company_name, company_address, gst_number FROM users WHERE id = ?', (session['user_id'],))
        user = cursor.fetchone()
        conn.close()
        return jsonify(dict(user) if user else {})
    
    else:
        data = request.get_json()
        cursor.execute('''
            UPDATE users 
            SET phone = ?, company_name = ?, company_address = ?, gst_number = ?
            WHERE id = ?
        ''', (data.get('phone', ''), data.get('company_name', ''), data.get('company_address', ''), data.get('gst_number', ''), session['user_id']))
        conn.commit()
        conn.close()
        session['company_name'] = data.get('company_name', 'Landscape Creations')
        return jsonify({'success': True})

# ==================== All other existing routes ====================

@app.route('/api/customers')
@login_required
def get_customers():
    search = request.args.get('search', '')
    conn = get_db()
    cursor = conn.cursor()
    query = 'SELECT * FROM customers WHERE name LIKE ? OR email LIKE ? ORDER BY created_at DESC'
    search_term = f'%{search}%'
    cursor.execute(query, (search_term, search_term))
    customers = cursor.fetchall()
    conn.close()
    return jsonify([dict(c) for c in customers])

@app.route('/api/customers', methods=['POST'])
@login_required
def create_customer():
    data = request.get_json()
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO customers (name, email, phone, address)
        VALUES (?, ?, ?, ?)
    ''', (data['name'], data['email'], data.get('phone', ''), data.get('address', '')))
    conn.commit()
    customer_id = cursor.lastrowid
    conn.close()
    return jsonify({'success': True, 'id': customer_id})

@app.route('/api/customers/<int:customer_id>', methods=['PUT'])
@login_required
def update_customer(customer_id):
    data = request.get_json()
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('''
        UPDATE customers 
        SET name = ?, email = ?, phone = ?, address = ?
        WHERE id = ?
    ''', (data['name'], data['email'], data.get('phone', ''), data.get('address', ''), customer_id))
    conn.commit()
    conn.close()
    return jsonify({'success': True})

@app.route('/api/customers/<int:customer_id>', methods=['DELETE'])
@login_required
def delete_customer(customer_id):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('DELETE FROM customers WHERE id = ?', (customer_id,))
    conn.commit()
    conn.close()
    return jsonify({'success': True})

@app.route('/api/main-categories')
@login_required
def get_main_categories():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM main_categories ORDER BY name')
    categories = cursor.fetchall()
    conn.close()
    return jsonify([dict(c) for c in categories])

@app.route('/api/sub-categories/<int:main_category_id>')
@login_required
def get_sub_categories(main_category_id):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM sub_categories WHERE main_category_id = ? ORDER BY name', (main_category_id,))
    sub_categories = cursor.fetchall()
    conn.close()
    return jsonify([dict(s) for s in sub_categories])

@app.route('/api/categories')
@login_required
def get_categories():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT id, name FROM main_categories ORDER BY name')
    categories = cursor.fetchall()
    conn.close()
    return jsonify([dict(c) for c in categories])

@app.route('/api/products/generate-code', methods=['GET'])
@login_required
def generate_product_code():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) as count FROM products")
    count = cursor.fetchone()['count'] + 1
    conn.close()
    product_code = f"PRD-{count:06d}"
    return jsonify({'product_code': product_code})

@app.route('/api/products')
@login_required
def get_products():
    search = request.args.get('search', '')
    category = request.args.get('category', 'all')
    conn = get_db()
    cursor = conn.cursor()
    
    query = '''
        SELECT p.*, 
               mc.name as main_category_name, 
               sc.name as sub_category_name
        FROM products p
        LEFT JOIN main_categories mc ON p.main_category_id = mc.id
        LEFT JOIN sub_categories sc ON p.sub_category_id = sc.id
        WHERE p.product_name LIKE ? OR p.product_code LIKE ? OR p.sku LIKE ?
    '''
    params = [f'%{search}%', f'%{search}%', f'%{search}%']
    
    if category != 'all':
        query += " AND p.main_category_id = ?"
        params.append(category)
    
    query += " ORDER BY p.created_at DESC"
    
    cursor.execute(query, params)
    products = cursor.fetchall()
    conn.close()
    
    return jsonify([dict(p) for p in products])

@app.route('/api/products', methods=['POST'])
@login_required
def create_product():
    data = request.get_json()
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute("SELECT COUNT(*) as count FROM products")
    count = cursor.fetchone()['count'] + 1
    sku = f"SKU-{count:06d}"
    
    cursor.execute('''
        INSERT INTO products (
            product_code, product_name, sku, main_category_id, sub_category_id, 
            brand, description, purchase_price, selling_price, gst, discount, 
            quantity, unit, low_stock_alert, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        data['product_code'],
        data['product_name'],
        sku,
        data.get('main_category_id'),
        data.get('sub_category_id'),
        data.get('brand', ''),
        data.get('description', ''),
        data.get('purchase_price', 0),
        data['selling_price'],
        data.get('gst', 18),
        data.get('discount', 0),
        data.get('quantity', 0),
        data.get('unit', 'pcs'),
        data.get('low_stock_alert', 5),
        data.get('status', 'active')
    ))
    
    conn.commit()
    product_id = cursor.lastrowid
    
    if data.get('quantity', 0) > 0:
        cursor.execute('''
            INSERT INTO stock_history (product_id, quantity, type, notes)
            VALUES (?, ?, 'in', 'Initial stock')
        ''', (product_id, data['quantity']))
        conn.commit()
    
    conn.close()
    
    return jsonify({'success': True, 'id': product_id})

@app.route('/api/products/<int:product_id>', methods=['PUT'])
@login_required
def update_product(product_id):
    data = request.get_json()
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('SELECT quantity FROM products WHERE id = ?', (product_id,))
    old_quantity = cursor.fetchone()['quantity']
    new_quantity = data.get('quantity', 0)
    
    cursor.execute('''
        UPDATE products 
        SET product_name = ?, main_category_id = ?, sub_category_id = ?, 
            brand = ?, description = ?, purchase_price = ?, selling_price = ?, 
            gst = ?, discount = ?, quantity = ?, unit = ?, 
            low_stock_alert = ?, status = ?, updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
    ''', (
        data['product_name'],
        data.get('main_category_id'),
        data.get('sub_category_id'),
        data.get('brand', ''),
        data.get('description', ''),
        data.get('purchase_price', 0),
        data['selling_price'],
        data.get('gst', 18),
        data.get('discount', 0),
        new_quantity,
        data.get('unit', 'pcs'),
        data.get('low_stock_alert', 5),
        data.get('status', 'active'),
        product_id
    ))
    
    if new_quantity != old_quantity:
        diff = new_quantity - old_quantity
        type = 'in' if diff > 0 else 'out'
        cursor.execute('''
            INSERT INTO stock_history (product_id, quantity, type, notes)
            VALUES (?, ?, ?, 'Manual adjustment')
        ''', (product_id, abs(diff), type))
    
    conn.commit()
    conn.close()
    
    return jsonify({'success': True})

@app.route('/api/products/<int:product_id>', methods=['DELETE'])
@login_required
def delete_product(product_id):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('DELETE FROM products WHERE id = ?', (product_id,))
    conn.commit()
    conn.close()
    return jsonify({'success': True})

@app.route('/api/products/<int:product_id>/duplicate', methods=['POST'])
@login_required
def duplicate_product(product_id):
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('SELECT * FROM products WHERE id = ?', (product_id,))
    original = cursor.fetchone()
    
    cursor.execute("SELECT COUNT(*) as count FROM products")
    count = cursor.fetchone()['count'] + 1
    
    new_product_code = f"PRD-{count:06d}"
    new_sku = f"SKU-{count:06d}"
    
    cursor.execute('''
        INSERT INTO products (
            product_code, product_name, sku, main_category_id, sub_category_id, 
            brand, description, purchase_price, selling_price, gst, discount, 
            quantity, unit, low_stock_alert, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        new_product_code,
        f"{original['product_name']} (Copy)",
        new_sku,
        original['main_category_id'],
        original['sub_category_id'],
        original['brand'],
        original['description'],
        original['purchase_price'],
        original['selling_price'],
        original['gst'],
        original['discount'],
        0,
        original['unit'],
        original['low_stock_alert'],
        'active'
    ))
    
    conn.commit()
    new_id = cursor.lastrowid
    conn.close()
    
    return jsonify({'success': True, 'id': new_id})

@app.route('/api/products/list')
@login_required
def get_products_list():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('SELECT id, product_name as name, main_category_id, quantity, selling_price as price FROM products WHERE status = "active" ORDER BY product_name')
    products = cursor.fetchall()
    conn.close()
    return jsonify([dict(p) for p in products])

@app.route('/api/product/<int:product_id>/stock-history')
@login_required
def get_stock_history(product_id):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT * FROM stock_history 
        WHERE product_id = ? 
        ORDER BY created_at DESC 
        LIMIT 20
    ''', (product_id,))
    history = cursor.fetchall()
    conn.close()
    return jsonify([dict(h) for h in history])

@app.route('/api/products/dashboard-stats')
@login_required
def get_product_dashboard_stats():
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('SELECT COUNT(*) as count FROM products WHERE status = "active"')
    total_products = cursor.fetchone()['count']
    
    cursor.execute('SELECT COUNT(*) as count FROM products WHERE quantity <= low_stock_alert AND quantity > 0')
    low_stock = cursor.fetchone()['count']
    
    cursor.execute('SELECT COUNT(*) as count FROM products WHERE quantity = 0')
    out_of_stock = cursor.fetchone()['count']
    
    cursor.execute('SELECT COUNT(*) as count FROM main_categories')
    total_categories = cursor.fetchone()['count']
    
    conn.close()
    
    return jsonify({
        'total_products': total_products,
        'low_stock': low_stock,
        'out_of_stock': out_of_stock,
        'total_categories': total_categories
    })

@app.route('/api/product-revenue/stats')
@login_required
def get_product_revenue_stats():
    conn = get_db()
    cursor = conn.cursor()
    
    start_date = request.args.get('start_date', '2024-01-01')
    end_date = request.args.get('end_date', datetime.now().strftime('%Y-%m-%d'))
    product_id = request.args.get('product_id', 'all')
    category_id = request.args.get('category_id', 'all')
    
    query = '''
        SELECT 
            p.id,
            p.product_name,
            p.main_category_id,
            mc.name as main_category_name,
            p.sub_category_id,
            sc.name as sub_category_name,
            p.quantity as stock,
            p.selling_price,
            p.purchase_price,
            p.gst,
            COALESCE(SUM(ii.quantity), 0) as quantity_sold,
            COALESCE(SUM(ii.total_price), 0) as total_revenue,
            COALESCE(SUM(ii.total_price - (ii.quantity * p.purchase_price)), 0) as profit
        FROM products p
        LEFT JOIN main_categories mc ON p.main_category_id = mc.id
        LEFT JOIN sub_categories sc ON p.sub_category_id = sc.id
        LEFT JOIN invoice_items ii ON p.id = ii.product_id
        LEFT JOIN invoices i ON ii.invoice_id = i.id
        WHERE (i.status = 'paid' OR i.status IS NULL)
        AND (i.issue_date BETWEEN ? AND ? OR i.issue_date IS NULL)
    '''
    params = [start_date, end_date]
    
    if product_id != 'all':
        query += " AND p.id = ?"
        params.append(product_id)
    if category_id != 'all':
        query += " AND p.main_category_id = ?"
        params.append(category_id)
    
    query += " GROUP BY p.id ORDER BY total_revenue DESC"
    
    cursor.execute(query, params)
    products_data = cursor.fetchall()
    
    total_revenue = sum(p['total_revenue'] for p in products_data)
    total_quantity = sum(p['quantity_sold'] for p in products_data)
    
    best_selling = max(products_data, key=lambda x: x['quantity_sold']) if products_data else None
    low_selling = min(products_data, key=lambda x: x['quantity_sold']) if products_data else None
    
    cursor.execute('SELECT COUNT(*) as count FROM products WHERE quantity < low_stock_alert AND quantity > 0')
    low_stock_count = cursor.fetchone()['count']
    
    cursor.execute('''
        SELECT COUNT(*) as count, COALESCE(SUM(total_amount), 0) as amount
        FROM invoices 
        WHERE status = 'overdue'
    ''')
    overdue_data = cursor.fetchone()
    
    conn.close()
    
    return jsonify({
        'total_revenue': total_revenue,
        'total_quantity': total_quantity,
        'best_selling': dict(best_selling) if best_selling else None,
        'low_selling': dict(low_selling) if low_selling else None,
        'low_stock_count': low_stock_count,
        'overdue_count': overdue_data['count'],
        'overdue_amount': overdue_data['amount'],
        'products': [dict(p) for p in products_data]
    })

@app.route('/api/product-revenue/chart-data')
@login_required
def get_product_chart_data():
    start_date = request.args.get('start_date', '2024-01-01')
    end_date = request.args.get('end_date', datetime.now().strftime('%Y-%m-%d'))
    
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('''
        SELECT 
            p.product_name as name,
            COALESCE(SUM(ii.total_price), 0) as revenue
        FROM products p
        LEFT JOIN invoice_items ii ON p.id = ii.product_id
        LEFT JOIN invoices i ON ii.invoice_id = i.id
        WHERE (i.status = 'paid' OR i.status IS NULL)
        AND (i.issue_date BETWEEN ? AND ? OR i.issue_date IS NULL)
        GROUP BY p.id
        ORDER BY revenue DESC
        LIMIT 5
    ''', (start_date, end_date))
    top_products = cursor.fetchall()
    
    cursor.execute('''
        SELECT 
            mc.name as category,
            COALESCE(SUM(ii.total_price), 0) as revenue
        FROM main_categories mc
        LEFT JOIN products p ON mc.id = p.main_category_id
        LEFT JOIN invoice_items ii ON p.id = ii.product_id
        LEFT JOIN invoices i ON ii.invoice_id = i.id
        WHERE (i.status = 'paid' OR i.status IS NULL)
        AND (i.issue_date BETWEEN ? AND ? OR i.issue_date IS NULL)
        GROUP BY mc.id
    ''', (start_date, end_date))
    category_data = cursor.fetchall()
    
    cursor.execute('''
        SELECT 
            strftime('%Y-%m', i.issue_date) as month,
            COALESCE(SUM(ii.total_price), 0) as revenue
        FROM invoices i
        JOIN invoice_items ii ON i.id = ii.invoice_id
        WHERE i.status = 'paid'
        AND i.issue_date BETWEEN ? AND ?
        GROUP BY strftime('%Y-%m', i.issue_date)
        ORDER BY month
    ''', (start_date, end_date))
    monthly_trend = cursor.fetchall()
    
    conn.close()
    
    return jsonify({
        'top_products': [dict(p) for p in top_products],
        'category_data': [dict(c) for c in category_data if c['revenue'] > 0],
        'monthly_trend': [dict(m) for m in monthly_trend]
    })

@app.route('/api/chart-data')
@login_required
def chart_data():
    conn = get_db()
    cursor = conn.cursor()
    
    months = []
    revenues = []
    month_names = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
    
    for i in range(5, -1, -1):
        target_date = datetime.now() - timedelta(days=30*i)
        month_num = target_date.month
        year = target_date.year
        
        cursor.execute('''
            SELECT COALESCE(SUM(total_amount), 0) as revenue
            FROM invoices
            WHERE status = 'paid' 
            AND strftime('%m', issue_date) = ? 
            AND strftime('%Y', issue_date) = ?
        ''', (f'{month_num:02d}', str(year)))
        
        revenue = cursor.fetchone()
        months.append(f"{month_names[month_num-1]} {year}")
        revenues.append(float(revenue['revenue']) if revenue else 0)
    
    conn.close()
    return jsonify({'months': months, 'revenues': revenues})

# ==================== Page Routes ====================

@app.route('/dashboard')
@login_required
def dashboard():
    return render_template('dashboard.html', username=session.get('username'))

@app.route('/invoices')
@login_required
def invoices_page():
    return render_template('invoices.html')

@app.route('/customers')
@login_required
def customers_page():
    return render_template('customers.html')

@app.route('/products')
@login_required
def products_page():
    return render_template('products.html')

@app.route('/reports')
@login_required
def reports_page():
    return render_template('product_revenue.html')

if __name__ == '__main__':
    # Delete old database to start fresh
    if os.path.exists(DATABASE):
        os.remove(DATABASE)
        print(f"Old database deleted: {DATABASE}")
    init_db()
    print("\n" + "="*50)
    print("✅ Invoice System Started Successfully!")
    print("="*50)
    print(f"📧 Email Sending: ENABLED")
    print(f"📧 From: {EMAIL_USER}")
    print(f"🔐 App Password: {'*' * 8}")
    print("="*50)
    print("🌐 Access the app at: http://localhost:5000")
    print("🔑 Login: admin@invoiceflow.com / admin123")
    print("="*50 + "\n")
    app.run(debug=True, port=5000)