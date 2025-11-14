# Sport Equipment Management System

## Overview
A comprehensive web-based system for managing sports equipment within an institution. The system provides role-based access control for Administrators and Storekeepers, enabling efficient equipment tracking, issuing, returning, and reporting.

## Tech Stack
- **Backend**: Python Flask 3.1.2
- **Frontend**: HTML5, Bootstrap 5, Vanilla JavaScript
- **Authentication**: Flask-Login with role-based access control
- **Storage**: In-memory data (PostgreSQL integration planned for future)

## Features
### Authentication & User Management
- Secure login system with encrypted passwords
- Two user roles: Administrator and Storekeeper
- Admin can create and manage Storekeeper accounts
- Session-based authentication

### Equipment Management
- Add, edit, and delete equipment (Admin only)
- Equipment categorization (Balls, Rackets, Jerseys, Protective Gear, Training Equipment)
- Condition tracking (Excellent, Good, Fair, Poor, Damaged)
- Quantity management with automatic adjustment on issue/return
- Search and filter by name, category, and condition

### Issue & Return System
- Issue equipment to students, teachers, teams, or departments
- Track issue date and expected return date
- Process returns with condition updates
- Automatic quantity adjustments
- Overdue tracking with visual alerts

### Dashboard & Reports
- Real-time statistics (total equipment, available stock, issued items, overdue returns)
- Category-wise inventory breakdown
- Recent activity tracking
- Condition status reports
- Overdue returns report

### Activity Logging
- Complete audit trail of all system actions
- Tracks user, timestamp, action, and details

## Default Credentials
- **Username**: admin
- **Password**: admin123

## Project Structure
```
├── app.py                  # Main Flask application
├── templates/              # HTML templates
│   ├── base.html          # Base template with navigation
│   ├── login.html         # Login page
│   ├── dashboard.html     # Main dashboard
│   ├── equipment_list.html
│   ├── add_equipment.html
│   ├── edit_equipment.html
│   ├── issue_list.html
│   ├── issue_equipment.html
│   ├── return_equipment.html
│   ├── user_list.html
│   ├── add_user.html
│   ├── reports.html
│   └── activity_logs.html
├── static/                # Static assets
│   └── style.css         # Custom styles
└── replit.md             # This file

```

## Recent Changes
- **2025-01-14**: Initial project setup
  - Created Flask application with role-based authentication
  - Implemented all core modules (Equipment, Issue/Return, Users, Reports)
  - Designed mobile-responsive UI with Bootstrap 5
  - Added activity logging system

## User Roles & Permissions

### Administrator
- Full system access
- Create and manage users (Storekeepers)
- Add, edit, delete equipment
- Issue and process returns
- View all reports
- Access activity logs

### Storekeeper
- View equipment inventory (read-only for management)
- Issue equipment to recipients
- Process equipment returns
- Update condition on returns
- View reports (read-only)
- Access activity logs

## Future Enhancements (Next Phase)
- PostgreSQL database integration for persistent storage
- PDF and Excel export for reports
- Advanced analytics with charts and graphs
- Email notifications for overdue returns
- Low stock alerts
- Database backup and restore functionality
- Enhanced filtering and sorting options
- Equipment history tracking
