# WINDOWS USERS - START HERE!

## Super Easy Setup (3 Steps)

### Step 1: Double-click `SETUP.bat`
This will:
- Install Python packages
- Open a GUI window for database setup
- Guide you through the process

### Step 2: In the GUI window
1. Click "Auto-Detect" to find PostgreSQL
2. Enter your PostgreSQL password
3. Click "Setup Database"
4. Wait for "SETUP COMPLETE!" message

### Step 3: Double-click `RUN.bat`
This will:
- Start the application
- Open it at http://localhost:5000

## Login Credentials

**User/Student:**
- Username: testuser
- Password: password123

**Admin:**
- Username: admin  
- Password: admin123

---

## Alternative: Manual Setup (If GUI doesn't work)

### Option 1: Using pgAdmin (Recommended)

1. **Open pgAdmin** from Start Menu

2. **Create Database:**
   - Right-click "Databases"
   - Click "Create" → "Database"
   - Name: `canteen`
   - Click "Save"

3. **Run Schema:**
   - Click on `canteen` database
   - Go to "Tools" → "Query Tool"
   - Click File → Open
   - Select `schema.sql` from this folder
   - Click Execute (▶️) or press F5

4. **Start Application:**
   - Double-click `RUN.bat`
   - OR open PowerShell here and run: `python app.py`

### Option 2: Using Command Line

Open PowerShell in this folder and run:

```powershell
# Find your PostgreSQL path (check version folder)
$pgPath = "C:\Program Files\PostgreSQL\16\bin"

# Create database
& "$pgPath\psql.exe" -U postgres -c "CREATE DATABASE canteen;"

# Run schema
& "$pgPath\psql.exe" -U postgres -d canteen -f schema.sql

# Start app
python app.py
```

Replace `16` with your PostgreSQL version (14, 15, 16, etc.)

---

## Troubleshooting

### Problem: "Invalid Credentials" after login
**Solution:** 
The database was created but users weren't added. Fix this:

**Option 1 (Easiest):**
```
Double-click: ADD_USERS.bat
```

**Option 2 (Command line):**
```
python add_users.py
```

This will add the default users to your database.

### Problem: "Python is not recognized"
**Solution:** Install Python from python.org or Microsoft Store

### Problem: "psql not found" or "PostgreSQL not detected"
**Solution:** 
1. Find your PostgreSQL installation folder
2. Look for `psql.exe` in the `bin` folder
3. Enter the full path in the GUI manually

Common locations:
- `C:\Program Files\PostgreSQL\16\bin\psql.exe`
- `C:\Program Files\PostgreSQL\15\bin\psql.exe`

### Problem: "Connection failed" 
**Solution:** 
- Make sure PostgreSQL is running
- Check Services: Win+R → `services.msc` → Find "postgresql"
- Right-click → Start

### Problem: "Password authentication failed"
**Solution:**
- Your PostgreSQL password is different
- Enter the correct password in the GUI
- OR edit `db.py` and change the password there

### Problem: GUI shows encoding error
**Solution:**
- Use pgAdmin instead (Option 1 above)
- OR follow the Command Line method (Option 2 above)

---

## Still Having Issues?

1. **Check if PostgreSQL is installed:**
   - Look for "PostgreSQL" in Start Menu
   - OR check `C:\Program Files\PostgreSQL`

2. **Run the diagnostic tool:**
   ```
   python check_db.py
   ```
   This will tell you exactly what's wrong

3. **Read detailed guides:**
   - `WINDOWS_SETUP.md` - Detailed Windows setup
   - `TROUBLESHOOTING.md` - Common problems and solutions

---

## Quick Commands

**Setup database:**
```
python setup_gui_windows.py
```

**Check if database is ready:**
```
python check_db.py
```

**Start application:**
```
python app.py
```

**Access application:**
Open browser: http://localhost:5000

---

## Need Help?

All the files in this folder:
- `SETUP.bat` - Easy setup (double-click this!)
- `RUN.bat` - Start the app (double-click this!)
- `setup_gui_windows.py` - GUI setup tool
- `schema.sql` - Database structure
- `check_db.py` - Database checker
- `WINDOWS_SETUP.md` - Detailed Windows guide
- `TROUBLESHOOTING.md` - Fix common problems

Start with `SETUP.bat` - it's the easiest way!
