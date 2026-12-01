"""Copy the contents of this file into your PythonAnywhere Web tab WSGI configuration file.
Replace YOURUSERNAME everywhere. Do not commit any passwords to GitHub.
"""
import os
import sys
project_dir = '/home/YOURUSERNAME/IIMT'
if project_dir not in sys.path:
    sys.path.insert(0, project_dir)
os.environ['IIMT_ACCESS_MODE'] = 'cloud'
os.environ['IIMT_PUBLIC_HOSTNAME'] = 'YOURUSERNAME.pythonanywhere.com'
os.environ['IIMT_DATA_DIR'] = '/home/YOURUSERNAME/IIMT-private-data'
from app import app as application
