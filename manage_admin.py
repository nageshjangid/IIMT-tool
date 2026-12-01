"""One-time admin creation on the private hosting shell, never over the public website."""
import getpass
import sqlite3
import sys
from app import app, db, timestamp
from werkzeug.security import generate_password_hash

def main():
    if len(sys.argv) != 2 or sys.argv[1] != 'create':
        print('Usage: python manage_admin.py create')
        return 2
    with app.app_context():
        if db().execute('SELECT 1 FROM users LIMIT 1').fetchone():
            print('Administrator already exists. Use the application password page for password changes.')
            return 1
        username = input('Choose administrator username (minimum 3 characters): ').strip()
        if len(username) < 3 or len(username) > 50:
            print('Invalid username length.')
            return 1
        password = getpass.getpass('Choose password (minimum 12 characters): ')
        confirm = getpass.getpass('Confirm password: ')
        if len(password) < 12 or password != confirm:
            print('Password is too short or does not match.')
            return 1
        try:
            db().execute('INSERT INTO users (username,password_hash,created_at) VALUES (?,?,?)',
                         (username, generate_password_hash(password), timestamp()))
            db().commit()
        except sqlite3.IntegrityError:
            print('Username already exists.')
            return 1
        print('Administrator created. You can now sign in through your HTTPS website.')
        return 0

if __name__ == '__main__':
    sys.exit(main())
