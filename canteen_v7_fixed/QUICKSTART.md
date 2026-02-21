# 🍽️ Canteen Management System - Quick Start Guide

## ✨ New Features Added

### For Users:
1. **Interactive Menu** - Browse available items with prices and descriptions
2. **Quantity Selection** - Use +/- buttons to select quantities
3. **Live Menu Updates** - Automatically see when items are added/removed
4. **Order System** - Place orders and receive a receipt with token number
5. **Order Timeout Notifications**:
   - ⚠️ Warning at 10 minutes remaining
   - 🚨 Urgent alert at 5 minutes remaining
   - ❌ Auto-cancellation after 30 minutes
6. **Order History** - View all your past orders
7. **Feedback System** - Rate and review your experience

### For Admins:
1. **Menu Management** - Add, edit, enable/disable menu items
2. **Order Management** - View and update order status
3. **Statistics Dashboard** - Track pending, completed, cancelled orders
4. **Real-time Updates** - Changes reflect immediately for all users

## 🚀 Installation Steps

### Option 1: Automated Setup (Linux/Mac)
```bash
cd canteen
chmod +x setup.sh
./setup.sh
```

### Option 2: Manual Setup

1. **Install Dependencies**
```bash
pip install -r requirements.txt
```

2. **Setup Database**
```bash
# Login to PostgreSQL
psql -U postgres

# Create database
CREATE DATABASE canteen;
\q

# Run schema
psql -U postgres -d canteen -f schema.sql
```

3. **Update Database Credentials**
Edit `db.py` with your PostgreSQL credentials

4. **Run Application**
```bash
python app.py
```

5. **Access**
Open browser: http://localhost:5000

## 🔑 Default Login Credentials

**User Account:**
- Username: `testuser`
- Password: `password123`

**Admin Account:**
- Username: `admin`
- Password: `admin123`

## 📱 User Flow

1. **Login** → Select "User" → Enter credentials
2. **Browse Menu** → See all available items
3. **Add to Cart** → Use +/- buttons to select quantities
4. **Place Order** → Click "Place Order" button
5. **Get Receipt** → Receive token number and order details
6. **Monitor Time** → Get notifications before timeout
7. **Submit Feedback** → Rate your experience

## 🛠️ Admin Flow

1. **Login** → Select "Admin" → Enter credentials
2. **Manage Menu** → Add/remove/toggle menu items
3. **View Orders** → See all orders with status
4. **Update Status** → Mark orders as completed/cancelled
5. **Track Stats** → Monitor revenue and order counts

## 🔄 Live Updates Feature

The system checks for menu changes every 5 seconds:
- ✅ New items appear with animation
- ❌ Removed items disappear automatically
- 🛒 Cart updates if removed items were selected

## ⏰ Order Timeout System

After placing an order:
- ⏱️ 30-minute countdown starts
- 🔔 Notification at 20 minutes (10 min remaining)
- 🔔🔔 Urgent notification at 25 minutes (5 min remaining)
- ❌ Auto-cancelled at 30 minutes if not collected

## 💡 Tips

- **Users**: Check notifications regularly to avoid order cancellation
- **Admins**: Toggle items instead of deleting to preserve order history
- **Both**: Use the feedback system to improve service quality

## 🐛 Troubleshooting

**Database Connection Error:**
- Check PostgreSQL is running: `sudo service postgresql status`
- Verify credentials in `db.py`

**Port Already in Use:**
- Change port in `app.py`: `app.run(debug=True, port=5001)`

**Menu Not Updating:**
- Clear browser cache
- Check browser console for errors

## 📊 Database Tables

- `roles` - User roles (user, admin)
- `users` - User accounts
- `menu_items` - Food items with prices
- `orders` - Order records with tokens
- `order_items` - Items in each order
- `feedback` - User ratings and comments

## 🎨 Customization

**Change Colors:**
Edit `static/style.css`

**Change Timeout Duration:**
Modify line in `app.py`: `remaining = 30 - elapsed`

**Add Menu Items:**
```sql
INSERT INTO menu_items (item_name, price, description, available) 
VALUES ('New Item', 99.99, 'Description', TRUE);
```

## 📞 Support

For issues:
1. Check README.md for detailed documentation
2. Review error messages in terminal
3. Check database connection

## 🎉 Enjoy!

Your canteen management system is now ready with all advanced features!
