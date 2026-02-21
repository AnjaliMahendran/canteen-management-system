# 🍽️ Campus Canteen System — Final Complete Version

## 🚀 Quick Start
```
pip install flask
python app.py
open http://localhost:5000
```

## 🔑 Login Credentials
| Role            | Username           | Password    | Login Path       |
|-----------------|--------------------|-------------|------------------|
| Canteen Manager | canteen_manager    | manager123  | /admin → Manager |
| Cashier         | cashier            | cashier123  | /admin → Cashier |
| Vendor          | vendor_ravi        | vendor123   | /admin → Vendor  |
| Admin           | admin              | admin123    | /admin → Admin   |
| College Admin   | college_admin      | college123  | /admin → College |
| Student         | CB.PS.I5DAS22136   | Pass2024    | /user → Student  |
| Staff           | Priya Sharma       | Staff2024   | /user → Staff    |

## ✅ All Features

### 🍽️ Menu — Quantity Visible to Students/Staff
- Manager sets quantity for each item
- Students/staff see: ✅ 50 available / ⚠️ Only 3 left / ❌ Out of Stock
- When quantity=0 OR manager disables → item greyed out, cannot order
- Live updates every 8 seconds

### ⏱️ 2-Minute Auto Cancel + Alerts
- ORDER_CANCEL_TIMEOUT = 2 minutes (set at top of app.py)
- Background thread auto-cancels overdue orders every 30s
- Live countdown shown to student with color: green→orange→red
- Student gets push alert when cancelled
- Manager gets alert panel on dashboard

### 🚚 Vendor Portal (Separate Login)
- Vendor logs in → /admin → Vendor button
- Vendor raises supply requests with qty, cost, notes
- Manager reviews: Accept ✅ or Deny ❌ with note
- Vendor marks accepted orders as "Delivered" → auto updates inventory
- Full history visible to both

### 📊 Manager Sales Report — Vendor Section
- Reports page now has "Vendor Supply Orders" table
- Shows all vendor orders: item, qty, cost, vendor name, status, dates
- Total fulfilled supply cost summary

### 💰 Cashier Payment Sync
- Cashier collects payment → instantly updates student's order
- Student sees PAID badge on My Orders page
- Manager sees paid revenue separately

### 🧾 Bill Print
- Student: View Bill button on My Orders
- Manager: Bill button on each order row
- Cashier: Bill button on payment screen
- All show printable receipt with token, items, total, payment status

## ⏱️ Change Cancel Time
Open app.py line 8:
  ORDER_CANCEL_TIMEOUT = 2   ← change to 30 for production
