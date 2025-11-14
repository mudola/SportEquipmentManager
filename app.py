from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta
from functools import wraps
import os

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SESSION_SECRET', 'dev-secret-key-change-in-production')

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

users = {
    'admin': {
        'id': 'admin',
        'username': 'admin',
        'password': generate_password_hash('admin123'),
        'role': 'admin',
        'full_name': 'System Administrator'
    }
}

equipment_data = {}
issued_equipment = {}
activity_logs = []
condition_history = {}
borrowers = {}
issuing_rules = {
    'max_items_per_borrower': 10,
    'max_borrowing_days': 7,
    'require_approval_threshold': 5000
}
next_equipment_id = 1
next_issue_id = 1
next_borrower_id = 1
next_damage_report_id = 1
next_reservation_id = 1

damage_reports = {}
reservations = {}

CATEGORIES = {
    'Balls': ['Football', 'Basketball', 'Volleyball', 'Tennis Ball', 'Cricket Ball'],
    'Rackets': ['Tennis Racket', 'Badminton Racket', 'Table Tennis Racket'],
    'Jerseys': ['Football Jersey', 'Basketball Jersey', 'Training Jersey'],
    'Protective Gear': ['Helmet', 'Knee Pads', 'Elbow Pads', 'Shin Guards'],
    'Training Equipment': ['Cones', 'Hurdles', 'Resistance Bands', 'Weights']
}
TAGS = ['Indoor', 'Outdoor', 'Training', 'Competition', 'Professional', 'Beginner']
CONDITIONS = ['Excellent', 'Good', 'Fair', 'Poor', 'Damaged', 'Lost']
LOW_STOCK_THRESHOLD = 5

class User(UserMixin):
    def __init__(self, user_id, username, role, full_name):
        self.id = user_id
        self.username = username
        self.role = role
        self.full_name = full_name

@login_manager.user_loader
def load_user(user_id):
    if user_id in users:
        user_data = users[user_id]
        return User(user_data['id'], user_data['username'], user_data['role'], user_data['full_name'])
    return None

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != 'admin':
            flash('Access denied. Administrator privileges required.', 'danger')
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated_function

def log_activity(action, details, user):
    activity_logs.append({
        'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'user': user,
        'action': action,
        'details': details
    })

def track_condition_change(eq_id, old_condition, new_condition, user):
    if eq_id not in condition_history:
        condition_history[eq_id] = []
    
    condition_history[eq_id].append({
        'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'old_condition': old_condition,
        'new_condition': new_condition,
        'changed_by': user
    })
    
    # Auto-adjust quantity if damaged or lost
    if new_condition in ['Damaged', 'Lost']:
        equipment_data[eq_id]['damaged_lost_count'] = equipment_data[eq_id].get('damaged_lost_count', 0) + 1
        log_activity('Auto-Adjustment', 
                    f'{equipment_data[eq_id]["name"]} marked as {new_condition} - tracking affected units',
                    user)

@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        if username in users and check_password_hash(users[username]['password'], password):
            user_data = users[username]
            user = User(user_data['id'], user_data['username'], user_data['role'], user_data['full_name'])
            login_user(user)
            log_activity('Login', f'{user_data["full_name"]} logged in', user_data['full_name'])
            flash(f'Welcome, {user_data["full_name"]}!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid username or password', 'danger')
    
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    log_activity('Logout', f'{current_user.full_name} logged out', current_user.full_name)
    logout_user()
    flash('You have been logged out successfully', 'info')
    return redirect(url_for('login'))

@app.route('/dashboard')
@login_required
def dashboard():
    total_equipment = len(equipment_data)
    total_quantity = sum(eq['quantity'] for eq in equipment_data.values())
    available_quantity = sum(eq['quantity'] - eq.get('issued', 0) for eq in equipment_data.values())
    total_issued = len([iss for iss in issued_equipment.values() if iss['status'] == 'issued'])
    
    category_stats = {}
    for eq in equipment_data.values():
        cat = eq['category']
        if cat not in category_stats:
            category_stats[cat] = {'total': 0, 'available': 0}
        category_stats[cat]['total'] += eq['quantity']
        category_stats[cat]['available'] += eq['quantity'] - eq.get('issued', 0)
    
    recent_activities = activity_logs[-10:][::-1]
    
    overdue_count = 0
    today = datetime.now().date()
    for iss in issued_equipment.values():
        if iss['status'] == 'issued':
            expected_return = datetime.strptime(iss['expected_return'], '%Y-%m-%d').date()
            if expected_return < today:
                overdue_count += 1
    
    low_stock_items = []
    for eq_id, eq in equipment_data.items():
        available = eq['quantity'] - eq.get('issued', 0)
        min_level = eq.get('min_stock_level', LOW_STOCK_THRESHOLD)
        if available <= min_level:
            low_stock_items.append({
                'id': eq_id,
                'name': eq['name'],
                'available': available,
                'min_level': min_level
            })
    
    return render_template('dashboard.html', 
                         total_equipment=total_equipment,
                         total_quantity=total_quantity,
                         available_quantity=available_quantity,
                         total_issued=total_issued,
                         category_stats=category_stats,
                         recent_activities=recent_activities,
                         overdue_count=overdue_count,
                         low_stock_items=low_stock_items)

@app.route('/equipment')
@login_required
def equipment_list():
    search = request.args.get('search', '')
    category_filter = request.args.get('category', '')
    condition_filter = request.args.get('condition', '')
    
    filtered_equipment = []
    for eq_id, eq in equipment_data.items():
        if search and search.lower() not in eq['name'].lower():
            continue
        if category_filter and eq['category'] != category_filter:
            continue
        if condition_filter and eq['condition'] != condition_filter:
            continue
        
        eq_copy = eq.copy()
        eq_copy['id'] = eq_id
        eq_copy['available'] = eq['quantity'] - eq.get('issued', 0)
        filtered_equipment.append(eq_copy)
    
    return render_template('equipment_list.html', 
                         equipment=filtered_equipment,
                         categories=CATEGORIES,
                         conditions=CONDITIONS,
                         search=search,
                         category_filter=category_filter,
                         condition_filter=condition_filter)

@app.route('/equipment/add', methods=['GET', 'POST'])
@login_required
def add_equipment():
    if current_user.role == 'storekeeper':
        flash('You do not have permission to add equipment', 'danger')
        return redirect(url_for('equipment_list'))
    
    if request.method == 'POST':
        global next_equipment_id
        
        name = request.form.get('name')
        category = request.form.get('category')
        subcategory = request.form.get('subcategory', '')
        condition = request.form.get('condition')
        quantity = int(request.form.get('quantity'))
        brand = request.form.get('brand', '')
        purchase_date = request.form.get('purchase_date', '')
        serial_number = request.form.get('serial_number', '')
        min_stock_level = int(request.form.get('min_stock_level', LOW_STOCK_THRESHOLD))
        tags = request.form.getlist('tags')
        
        eq_id = str(next_equipment_id)
        cost = float(request.form.get('cost', 0))
        
        equipment_data[eq_id] = {
            'name': name,
            'category': category,
            'subcategory': subcategory,
            'condition': condition,
            'quantity': quantity,
            'issued': 0,
            'brand': brand,
            'purchase_date': purchase_date,
            'serial_number': serial_number,
            'cost': cost,
            'min_stock_level': min_stock_level,
            'tags': tags,
            'damaged_lost_count': 0,
            'added_by': current_user.full_name,
            'added_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }
        
        # Track initial condition
        track_condition_change(eq_id, 'New', condition, current_user.full_name)
        
        log_activity('Equipment Added', f'{name} - Quantity: {quantity}', current_user.full_name)
        flash(f'Equipment "{name}" added successfully!', 'success')
        next_equipment_id += 1
        return redirect(url_for('equipment_list'))
    
    return render_template('add_equipment.html', categories=CATEGORIES, tags=TAGS, conditions=CONDITIONS)

@app.route('/equipment/edit/<eq_id>', methods=['GET', 'POST'])
@login_required
def edit_equipment(eq_id):
    if current_user.role == 'storekeeper':
        flash('You do not have permission to edit equipment', 'danger')
        return redirect(url_for('equipment_list'))
    
    if eq_id not in equipment_data:
        flash('Equipment not found', 'danger')
        return redirect(url_for('equipment_list'))
    
    if request.method == 'POST':
        old_condition = equipment_data[eq_id]['condition']
        new_condition = request.form.get('condition')
        
        equipment_data[eq_id]['name'] = request.form.get('name')
        equipment_data[eq_id]['category'] = request.form.get('category')
        equipment_data[eq_id]['subcategory'] = request.form.get('subcategory', '')
        equipment_data[eq_id]['condition'] = new_condition
        equipment_data[eq_id]['quantity'] = int(request.form.get('quantity'))
        equipment_data[eq_id]['brand'] = request.form.get('brand', '')
        equipment_data[eq_id]['purchase_date'] = request.form.get('purchase_date', '')
        equipment_data[eq_id]['serial_number'] = request.form.get('serial_number', '')
        equipment_data[eq_id]['cost'] = float(request.form.get('cost', 0))
        equipment_data[eq_id]['min_stock_level'] = int(request.form.get('min_stock_level', LOW_STOCK_THRESHOLD))
        equipment_data[eq_id]['tags'] = request.form.getlist('tags')
        equipment_data[eq_id]['last_edited_by'] = current_user.full_name
        equipment_data[eq_id]['last_edited_date'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        
        # Track condition change
        if old_condition != new_condition:
            track_condition_change(eq_id, old_condition, new_condition, current_user.full_name)
        
        log_activity('Equipment Updated', f'{equipment_data[eq_id]["name"]} updated', current_user.full_name)
        flash('Equipment updated successfully!', 'success')
        return redirect(url_for('equipment_list'))
    
    equipment = equipment_data[eq_id].copy()
    equipment['id'] = eq_id
    return render_template('edit_equipment.html', equipment=equipment, categories=CATEGORIES, tags=TAGS, conditions=CONDITIONS)

@app.route('/equipment/delete/<eq_id>', methods=['POST'])
@login_required
@admin_required
def delete_equipment(eq_id):
    if eq_id in equipment_data:
        name = equipment_data[eq_id]['name']
        del equipment_data[eq_id]
        if eq_id in condition_history:
            del condition_history[eq_id]
        log_activity('Equipment Deleted', f'{name} removed from system', current_user.full_name)
        flash('Equipment deleted successfully!', 'success')
    return redirect(url_for('equipment_list'))

@app.route('/equipment/bulk-upload', methods=['GET', 'POST'])
@login_required
@admin_required
def bulk_upload():
    if request.method == 'POST':
        if 'file' not in request.files:
            flash('No file selected', 'danger')
            return redirect(url_for('bulk_upload'))
        
        file = request.files['file']
        if file.filename == '':
            flash('No file selected', 'danger')
            return redirect(url_for('bulk_upload'))
        
        if not file.filename.endswith(('.xlsx', '.xls', '.csv')):
            flash('Invalid file format. Please upload Excel or CSV file.', 'danger')
            return redirect(url_for('bulk_upload'))
        
        try:
            import pandas as pd
            global next_equipment_id
            
            if file.filename.endswith('.csv'):
                df = pd.read_csv(file)
            else:
                df = pd.read_excel(file)
            
            required_columns = ['name', 'category', 'condition', 'quantity']
            if not all(col in df.columns for col in required_columns):
                flash(f'Missing required columns. Required: {", ".join(required_columns)}', 'danger')
                return redirect(url_for('bulk_upload'))
            
            count = 0
            for _, row in df.iterrows():
                eq_id = str(next_equipment_id)
                equipment_data[eq_id] = {
                    'name': str(row['name']),
                    'category': str(row['category']),
                    'subcategory': str(row.get('subcategory', '')),
                    'condition': str(row['condition']),
                    'quantity': int(row['quantity']),
                    'issued': 0,
                    'brand': str(row.get('brand', '')),
                    'purchase_date': str(row.get('purchase_date', '')),
                    'serial_number': str(row.get('serial_number', '')),
                    'min_stock_level': int(row.get('min_stock_level', LOW_STOCK_THRESHOLD)),
                    'tags': str(row.get('tags', '')).split(',') if pd.notna(row.get('tags')) else [],
                    'damaged_lost_count': 0,
                    'added_by': current_user.full_name,
                    'added_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                }
                track_condition_change(eq_id, 'New', str(row['condition']), current_user.full_name)
                next_equipment_id += 1
                count += 1
            
            log_activity('Bulk Upload', f'{count} equipment items uploaded', current_user.full_name)
            flash(f'Successfully uploaded {count} equipment items!', 'success')
            return redirect(url_for('equipment_list'))
            
        except Exception as e:
            flash(f'Error processing file: {str(e)}', 'danger')
            return redirect(url_for('bulk_upload'))
    
    return render_template('bulk_upload.html')

@app.route('/equipment/condition-history/<eq_id>')
@login_required
def condition_history_view(eq_id):
    if eq_id not in equipment_data:
        flash('Equipment not found', 'danger')
        return redirect(url_for('equipment_list'))
    
    equipment = equipment_data[eq_id].copy()
    equipment['id'] = eq_id
    history = condition_history.get(eq_id, [])
    
    return render_template('condition_history.html', equipment=equipment, history=history)

@app.route('/issue')
@login_required
def issue_list():
    status_filter = request.args.get('status', '')
    
    issues = []
    for iss_id, iss in issued_equipment.items():
        if status_filter and iss['status'] != status_filter:
            continue
        
        iss_copy = iss.copy()
        iss_copy['id'] = iss_id
        
        if iss['status'] == 'issued':
            expected_return = datetime.strptime(iss['expected_return'], '%Y-%m-%d').date()
            today = datetime.now().date()
            if expected_return < today:
                iss_copy['overdue'] = True
            else:
                iss_copy['overdue'] = False
        
        issues.append(iss_copy)
    
    issues.sort(key=lambda x: x['issue_date'], reverse=True)
    
    return render_template('issue_list.html', issues=issues, status_filter=status_filter)

@app.route('/issue/new', methods=['GET', 'POST'])
@login_required
def issue_equipment():
    if request.method == 'POST':
        global next_issue_id, next_borrower_id
        
        # Get borrower info from form
        borrower_name = request.form.get('borrower_name')
        borrower_reg_id = request.form.get('borrower_reg_id')
        borrower_type = request.form.get('borrower_type')
        borrower_phone = request.form.get('borrower_phone', '')
        borrower_email = request.form.get('borrower_email', '')
        borrower_team_class = request.form.get('borrower_team_class', '')
        
        issue_date = request.form.get('issue_date')
        expected_return = request.form.get('expected_return')
        notes = request.form.get('notes', '')
        
        # Get multiple items
        equipment_ids = request.form.getlist('equipment_ids[]')
        quantities = request.form.getlist('quantities[]')
        
        if not equipment_ids or not borrower_name or not borrower_reg_id:
            flash('Please fill in all required fields', 'danger')
            return redirect(url_for('issue_equipment'))
        
        # Auto-create or update borrower record
        borrower_id = None
        for b_id, b in borrowers.items():
            if b['registration_id'] == borrower_reg_id:
                borrower_id = b_id
                # Update existing borrower info
                borrowers[b_id]['name'] = borrower_name
                borrowers[b_id]['type'] = borrower_type
                borrowers[b_id]['phone'] = borrower_phone
                borrowers[b_id]['email'] = borrower_email
                borrowers[b_id]['team_class'] = borrower_team_class
                borrowers[b_id]['last_issue_date'] = issue_date
                break
        
        # Create new borrower if not found
        if not borrower_id:
            borrower_id = str(next_borrower_id)
            borrowers[borrower_id] = {
                'name': borrower_name,
                'type': borrower_type,
                'registration_id': borrower_reg_id,
                'phone': borrower_phone,
                'email': borrower_email,
                'team_class': borrower_team_class,
                'added_by': current_user.full_name,
                'added_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                'last_issue_date': issue_date,
                'total_issues': 0,
                'total_returns': 0
            }
            log_activity('Borrower Auto-Created', f'{borrower_name} ({borrower_reg_id})', current_user.full_name)
            next_borrower_id += 1
        
        # Check borrowing limits
        borrower = borrowers.get(borrower_id)
        if borrower:
            current_items = sum(1 for iss in issued_equipment.values() 
                              if iss.get('borrower_id') == borrower_id and iss['status'] == 'issued')
            if current_items + len(equipment_ids) > issuing_rules['max_items_per_borrower']:
                flash(f'Borrower has reached maximum limit of {issuing_rules["max_items_per_borrower"]} items', 'danger')
                return redirect(url_for('issue_equipment'))
        
        # Process each item
        issue_items = []
        for eq_id, qty_str in zip(equipment_ids, quantities):
            if not eq_id or not qty_str:
                continue
                
            quantity = int(qty_str)
            if eq_id not in equipment_data:
                flash(f'Equipment not found', 'danger')
                continue
            
            equipment = equipment_data[eq_id]
            available = equipment['quantity'] - equipment.get('issued', 0)
            
            if quantity > available:
                flash(f'Insufficient quantity for {equipment["name"]}. Only {available} units available.', 'warning')
                continue
            
            # Create issue record
            iss_id = str(next_issue_id)
            issued_equipment[iss_id] = {
                'equipment_id': eq_id,
                'equipment_name': equipment['name'],
                'borrower_id': borrower_id,
                'issued_to': borrower['name'] if borrower else 'Unknown',
                'recipient_type': borrower['type'] if borrower else 'Other',
                'issue_date': issue_date,
                'expected_return': expected_return,
                'quantity': quantity,
                'status': 'issued',
                'issued_by': current_user.full_name,
                'notes': notes,
                'reminder_sent': False
            }
            
            equipment_data[eq_id]['issued'] = equipment_data[eq_id].get('issued', 0) + quantity
            
            issue_items.append(f'{equipment["name"]} ({quantity})')
            next_issue_id += 1
        
        if issue_items:
            # Update borrower statistics
            borrowers[borrower_id]['total_issues'] = borrowers[borrower_id].get('total_issues', 0) + len(issue_items)
            
            log_activity('Equipment Issued', 
                        f'{", ".join(issue_items)} to {borrower["name"] if borrower else "Unknown"}', 
                        current_user.full_name)
            flash(f'Successfully issued {len(issue_items)} item(s) to {borrower_name}!', 'success')
        
        return redirect(url_for('issue_list'))
    
    available_equipment = []
    for eq_id, eq in equipment_data.items():
        available = eq['quantity'] - eq.get('issued', 0)
        if available > 0:
            eq_copy = eq.copy()
            eq_copy['id'] = eq_id
            eq_copy['available'] = available
            available_equipment.append(eq_copy)
    
    return render_template('issue_equipment.html', 
                         equipment=available_equipment, 
                         borrowers=borrowers,
                         issuing_rules=issuing_rules)

@app.route('/issue/return/<iss_id>', methods=['GET', 'POST'])
@login_required
def return_equipment(iss_id):
    if iss_id not in issued_equipment:
        flash('Issue record not found', 'danger')
        return redirect(url_for('issue_list'))
    
    if issued_equipment[iss_id]['status'] == 'returned':
        flash('This equipment has already been returned', 'warning')
        return redirect(url_for('issue_list'))
    
    if request.method == 'POST':
        return_date = request.form.get('return_date')
        condition = request.form.get('condition')
        notes = request.form.get('notes', '')
        returned_quantity = int(request.form.get('returned_quantity', 0))
        
        issue = issued_equipment[iss_id]
        eq_id = issue['equipment_id']
        issued_qty = issue['quantity']
        
        # Handle partial returns
        if returned_quantity > issued_qty:
            flash('Cannot return more than issued quantity', 'danger')
            return redirect(url_for('return_equipment', iss_id=iss_id))
        
        # Calculate charges for damaged/lost items
        fine_amount = 0
        if condition in ['Damaged', 'Lost']:
            equipment = equipment_data[eq_id]
            item_cost = float(equipment.get('cost', 0))
            
            if condition == 'Lost':
                fine_amount = item_cost * (issued_qty - returned_quantity)
            elif condition == 'Damaged':
                fine_amount = item_cost * 0.3 * returned_quantity  # 30% charge for damaged
        
        # Update issue record
        issued_equipment[iss_id]['status'] = 'returned' if returned_quantity == issued_qty else 'partial_return'
        issued_equipment[iss_id]['return_date'] = return_date
        issued_equipment[iss_id]['return_condition'] = condition
        issued_equipment[iss_id]['return_notes'] = notes
        issued_equipment[iss_id]['returned_quantity'] = returned_quantity
        issued_equipment[iss_id]['returned_by'] = current_user.full_name
        issued_equipment[iss_id]['fine_amount'] = fine_amount
        
        # Update equipment availability
        equipment_data[eq_id]['issued'] = equipment_data[eq_id].get('issued', 0) - returned_quantity
        
        # Track condition change if damaged/lost
        if condition in ['Damaged', 'Lost']:
            old_condition = equipment_data[eq_id]['condition']
            equipment_data[eq_id]['condition'] = condition
            track_condition_change(eq_id, old_condition, condition, current_user.full_name)
        
        # Update borrower statistics
        borrower_id = issue.get('borrower_id')
        if borrower_id and borrower_id in borrowers:
            borrowers[borrower_id]['total_returns'] = borrowers[borrower_id].get('total_returns', 0) + 1
            borrowers[borrower_id]['last_return_date'] = return_date
            if condition in ['Damaged', 'Lost']:
                borrowers[borrower_id]['damaged_lost_count'] = borrowers[borrower_id].get('damaged_lost_count', 0) + 1
        
        log_msg = f'{issue["equipment_name"]} ({returned_quantity}/{issued_qty} units) from {issue["issued_to"]}'
        if fine_amount > 0:
            log_msg += f' - Fine: ${fine_amount:.2f}'
        
        log_activity('Equipment Returned', log_msg, current_user.full_name)
        flash(f'Equipment returned successfully! {f"Fine: ${fine_amount:.2f}" if fine_amount > 0 else ""}', 'success')
        return redirect(url_for('issue_list'))
    
    issue = issued_equipment[iss_id].copy()
    issue['id'] = iss_id
    equipment = equipment_data.get(issue['equipment_id'], {})
    return render_template('return_equipment.html', issue=issue, equipment=equipment, conditions=CONDITIONS)

@app.route('/users')
@login_required
@admin_required
def user_list():
    user_list = []
    for user_id, user_data in users.items():
        user_list.append({
            'id': user_id,
            'username': user_data['username'],
            'full_name': user_data['full_name'],
            'role': user_data['role']
        })
    return render_template('user_list.html', users=user_list)

@app.route('/users/add', methods=['GET', 'POST'])
@login_required
@admin_required
def add_user():
    if request.method == 'POST':
        username = request.form.get('username')
        full_name = request.form.get('full_name')
        password = request.form.get('password')
        role = request.form.get('role')
        
        if username in users:
            flash('Username already exists', 'danger')
            return redirect(url_for('add_user'))
        
        users[username] = {
            'id': username,
            'username': username,
            'password': generate_password_hash(password),
            'role': role,
            'full_name': full_name
        }
        
        log_activity('User Created', f'{full_name} ({role}) added to system', current_user.full_name)
        flash(f'User {username} created successfully!', 'success')
        return redirect(url_for('user_list'))
    
    return render_template('add_user.html')

@app.route('/users/delete/<user_id>', methods=['POST'])
@login_required
@admin_required
def delete_user(user_id):
    if user_id == 'admin':
        flash('Cannot delete the admin account', 'danger')
        return redirect(url_for('user_list'))
    
    if user_id in users:
        full_name = users[user_id]['full_name']
        del users[user_id]
        log_activity('User Deleted', f'{full_name} removed from system', current_user.full_name)
        flash('User deleted successfully!', 'success')
    
    return redirect(url_for('user_list'))

@app.route('/reports')
@login_required
def reports():
    total_equipment = len(equipment_data)
    total_issued = len([iss for iss in issued_equipment.values() if iss['status'] == 'issued'])
    total_returned = len([iss for iss in issued_equipment.values() if iss['status'] == 'returned'])
    
    category_report = {}
    for eq in equipment_data.values():
        cat = eq['category']
        if cat not in category_report:
            category_report[cat] = {'count': 0, 'total_qty': 0, 'available_qty': 0, 'issued_qty': 0}
        category_report[cat]['count'] += 1
        category_report[cat]['total_qty'] += eq['quantity']
        category_report[cat]['issued_qty'] += eq.get('issued', 0)
        category_report[cat]['available_qty'] += eq['quantity'] - eq.get('issued', 0)
    
    condition_report = {}
    for eq in equipment_data.values():
        cond = eq['condition']
        if cond not in condition_report:
            condition_report[cond] = 0
        condition_report[cond] += 1
    
    overdue_issues = []
    today = datetime.now().date()
    for iss_id, iss in issued_equipment.items():
        if iss['status'] == 'issued':
            expected_return = datetime.strptime(iss['expected_return'], '%Y-%m-%d').date()
            if expected_return < today:
                iss_copy = iss.copy()
                iss_copy['id'] = iss_id
                iss_copy['days_overdue'] = (today - expected_return).days
                overdue_issues.append(iss_copy)
    
    return render_template('reports.html',
                         total_equipment=total_equipment,
                         total_issued=total_issued,
                         total_returned=total_returned,
                         category_report=category_report,
                         condition_report=condition_report,
                         overdue_issues=overdue_issues)

@app.route('/activity-logs')
@login_required
def activity_log_view():
    return render_template('activity_logs.html', logs=activity_logs[::-1])

@app.route('/borrowers')
@login_required
def borrower_list():
    borrower_data = []
    for b_id, borrower in borrowers.items():
        b_copy = borrower.copy()
        b_copy['id'] = b_id
        
        # Count current issued items
        current_issues = sum(1 for iss in issued_equipment.values() 
                           if iss.get('borrower_id') == b_id and iss['status'] == 'issued')
        b_copy['current_issues'] = current_issues
        
        # Count total history
        total_history = sum(1 for iss in issued_equipment.values() 
                          if iss.get('borrower_id') == b_id)
        b_copy['total_history'] = total_history
        
        borrower_data.append(b_copy)
    
    return render_template('borrower_list.html', borrowers=borrower_data)

@app.route('/borrowers/add', methods=['GET', 'POST'])
@login_required
def add_borrower():
    if request.method == 'POST':
        global next_borrower_id
        
        name = request.form.get('name')
        borrower_type = request.form.get('type')
        registration_id = request.form.get('registration_id', '')
        phone = request.form.get('phone', '')
        email = request.form.get('email', '')
        team_class = request.form.get('team_class', '')
        
        b_id = str(next_borrower_id)
        borrowers[b_id] = {
            'name': name,
            'type': borrower_type,
            'registration_id': registration_id,
            'phone': phone,
            'email': email,
            'team_class': team_class,
            'added_by': current_user.full_name,
            'added_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }
        
        log_activity('Borrower Added', f'{name} ({borrower_type})', current_user.full_name)
        flash(f'Borrower "{name}" added successfully!', 'success')
        next_borrower_id += 1
        return redirect(url_for('borrower_list'))
    
    return render_template('add_borrower.html')

@app.route('/borrowers/history/<b_id>')
@login_required
def borrower_history(b_id):
    if b_id not in borrowers:
        flash('Borrower not found', 'danger')
        return redirect(url_for('borrower_list'))
    
    borrower = borrowers[b_id].copy()
    borrower['id'] = b_id
    
    history = []
    for iss_id, iss in issued_equipment.items():
        if iss.get('borrower_id') == b_id:
            iss_copy = iss.copy()
            iss_copy['id'] = iss_id
            history.append(iss_copy)
    
    history.sort(key=lambda x: x['issue_date'], reverse=True)
    
    return render_template('borrower_history.html', borrower=borrower, history=history)

@app.route('/settings/issuing-rules', methods=['GET', 'POST'])
@login_required
@admin_required
def issuing_rules_settings():
    if request.method == 'POST':
        issuing_rules['max_items_per_borrower'] = int(request.form.get('max_items_per_borrower', 10))
        issuing_rules['max_borrowing_days'] = int(request.form.get('max_borrowing_days', 7))
        issuing_rules['require_approval_threshold'] = float(request.form.get('require_approval_threshold', 5000))
        
        log_activity('Issuing Rules Updated', 'System settings modified', current_user.full_name)
        flash('Issuing rules updated successfully!', 'success')
        return redirect(url_for('issuing_rules_settings'))
    
    return render_template('issuing_rules.html', rules=issuing_rules)

@app.route('/calendar')
@login_required
def calendar_view():
    # Get all events for calendar
    events = []
    
    # Add issued equipment events
    for iss_id, iss in issued_equipment.items():
        if iss['status'] == 'issued':
            events.append({
                'title': f"Issued: {iss['equipment_name']} to {iss['issued_to']}",
                'start': iss['issue_date'],
                'end': iss['expected_return'],
                'type': 'issue',
                'color': '#ffc107',
                'details': iss
            })
    
    # Add reservations
    for res_id, res in reservations.items():
        if res['status'] == 'approved':
            events.append({
                'title': f"Reserved: {res['equipment_name']} - {res['purpose']}",
                'start': res['start_date'],
                'end': res['end_date'],
                'type': 'reservation',
                'color': '#17a2b8',
                'details': res
            })
    
    return render_template('calendar.html', events=events)

@app.route('/api/calendar-events')
@login_required
def calendar_events_api():
    events = []
    
    for iss_id, iss in issued_equipment.items():
        if iss['status'] == 'issued':
            events.append({
                'id': f'issue_{iss_id}',
                'title': f"{iss['equipment_name']} → {iss['issued_to']}",
                'start': iss['issue_date'],
                'end': iss['expected_return'],
                'backgroundColor': '#ffc107',
                'borderColor': '#ffc107'
            })
    
    for res_id, res in reservations.items():
        if res['status'] == 'approved':
            events.append({
                'id': f'reservation_{res_id}',
                'title': f"Reserved: {res['equipment_name']} - {res['purpose']}",
                'start': res['start_date'],
                'end': res['end_date'],
                'backgroundColor': '#17a2b8',
                'borderColor': '#17a2b8'
            })
    
    return jsonify(events)

@app.route('/damage-reports')
@login_required
def damage_report_list():
    reports = []
    for report_id, report in damage_reports.items():
        report_copy = report.copy()
        report_copy['id'] = report_id
        reports.append(report_copy)
    
    reports.sort(key=lambda x: x['report_date'], reverse=True)
    return render_template('damage_reports.html', reports=reports)

@app.route('/damage-reports/new', methods=['GET', 'POST'])
@login_required
def create_damage_report():
    if request.method == 'POST':
        global next_damage_report_id
        
        equipment_id = request.form.get('equipment_id')
        damage_type = request.form.get('damage_type')
        severity = request.form.get('severity')
        description = request.form.get('description')
        discovered_by = request.form.get('discovered_by', current_user.full_name)
        action_taken = request.form.get('action_taken', '')
        
        if equipment_id not in equipment_data:
            flash('Equipment not found', 'danger')
            return redirect(url_for('create_damage_report'))
        
        report_id = str(next_damage_report_id)
        damage_reports[report_id] = {
            'equipment_id': equipment_id,
            'equipment_name': equipment_data[equipment_id]['name'],
            'damage_type': damage_type,
            'severity': severity,
            'description': description,
            'discovered_by': discovered_by,
            'action_taken': action_taken,
            'report_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'reported_by': current_user.full_name,
            'status': 'pending'
        }
        
        # Update equipment condition if severe
        if severity in ['High', 'Critical']:
            old_condition = equipment_data[equipment_id]['condition']
            equipment_data[equipment_id]['condition'] = 'Damaged'
            track_condition_change(equipment_id, old_condition, 'Damaged', current_user.full_name)
        
        log_activity('Damage Report Filed', 
                    f'{equipment_data[equipment_id]["name"]} - {damage_type} ({severity})',
                    current_user.full_name)
        flash('Damage report submitted successfully!', 'success')
        next_damage_report_id += 1
        return redirect(url_for('damage_report_list'))
    
    return render_template('create_damage_report.html', equipment=equipment_data)

@app.route('/damage-reports/<report_id>/resolve', methods=['POST'])
@login_required
@admin_required
def resolve_damage_report(report_id):
    if report_id in damage_reports:
        damage_reports[report_id]['status'] = 'resolved'
        damage_reports[report_id]['resolved_by'] = current_user.full_name
        damage_reports[report_id]['resolved_date'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        
        flash('Damage report resolved!', 'success')
    return redirect(url_for('damage_report_list'))

@app.route('/reservations')
@login_required
def reservation_list():
    status_filter = request.args.get('status', '')
    
    reservation_data = []
    for res_id, res in reservations.items():
        if status_filter and res['status'] != status_filter:
            continue
        
        res_copy = res.copy()
        res_copy['id'] = res_id
        reservation_data.append(res_copy)
    
    reservation_data.sort(key=lambda x: x['start_date'], reverse=True)
    return render_template('reservations.html', reservations=reservation_data, status_filter=status_filter)

@app.route('/reservations/new', methods=['GET', 'POST'])
@login_required
def create_reservation():
    if request.method == 'POST':
        global next_reservation_id
        
        equipment_id = request.form.get('equipment_id')
        start_date = request.form.get('start_date')
        end_date = request.form.get('end_date')
        purpose = request.form.get('purpose')
        event_type = request.form.get('event_type')
        quantity = int(request.form.get('quantity', 1))
        notes = request.form.get('notes', '')
        
        if equipment_id not in equipment_data:
            flash('Equipment not found', 'danger')
            return redirect(url_for('create_reservation'))
        
        # Check availability
        equipment = equipment_data[equipment_id]
        available = equipment['quantity'] - equipment.get('issued', 0)
        
        if quantity > available:
            flash(f'Insufficient quantity. Only {available} units available.', 'danger')
            return redirect(url_for('create_reservation'))
        
        res_id = str(next_reservation_id)
        reservations[res_id] = {
            'equipment_id': equipment_id,
            'equipment_name': equipment['name'],
            'start_date': start_date,
            'end_date': end_date,
            'purpose': purpose,
            'event_type': event_type,
            'quantity': quantity,
            'notes': notes,
            'reserved_by': current_user.full_name,
            'reservation_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'status': 'pending' if current_user.role != 'admin' else 'approved'
        }
        
        status_msg = 'approved' if current_user.role == 'admin' else 'pending approval'
        log_activity('Reservation Created', 
                    f'{equipment["name"]} for {purpose} ({event_type}) - {status_msg}',
                    current_user.full_name)
        flash(f'Reservation created successfully! Status: {status_msg}', 'success')
        next_reservation_id += 1
        return redirect(url_for('reservation_list'))
    
    available_equipment = []
    for eq_id, eq in equipment_data.items():
        available = eq['quantity'] - eq.get('issued', 0)
        if available > 0:
            eq_copy = eq.copy()
            eq_copy['id'] = eq_id
            eq_copy['available'] = available
            available_equipment.append(eq_copy)
    
    return render_template('create_reservation.html', equipment=available_equipment)

@app.route('/reservations/<res_id>/approve', methods=['POST'])
@login_required
@admin_required
def approve_reservation(res_id):
    if res_id in reservations:
        reservations[res_id]['status'] = 'approved'
        reservations[res_id]['approved_by'] = current_user.full_name
        reservations[res_id]['approved_date'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        
        log_activity('Reservation Approved', 
                    f'{reservations[res_id]["equipment_name"]} - {reservations[res_id]["purpose"]}',
                    current_user.full_name)
        flash('Reservation approved!', 'success')
    return redirect(url_for('reservation_list'))

@app.route('/reservations/<res_id>/reject', methods=['POST'])
@login_required
@admin_required
def reject_reservation(res_id):
    if res_id in reservations:
        reservations[res_id]['status'] = 'rejected'
        reservations[res_id]['rejected_by'] = current_user.full_name
        reservations[res_id]['rejected_date'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        
        flash('Reservation rejected!', 'info')
    return redirect(url_for('reservation_list'))

@app.route('/reservations/<res_id>/cancel', methods=['POST'])
@login_required
def cancel_reservation(res_id):
    if res_id in reservations:
        if reservations[res_id]['reserved_by'] != current_user.full_name and current_user.role != 'admin':
            flash('You can only cancel your own reservations', 'danger')
        else:
            reservations[res_id]['status'] = 'cancelled'
            flash('Reservation cancelled!', 'info')
    return redirect(url_for('reservation_list'))

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
