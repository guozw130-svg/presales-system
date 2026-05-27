import os
from datetime import timedelta

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'change-me-in-production'
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or 'sqlite:///presales.db'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')
    MAX_CONTENT_LENGTH = 50 * 1024 * 1024
    ALLOWED_EXTENSIONS = {'pdf','doc','docx','xls','xlsx','ppt','pptx','zip','rar','png','jpg','jpeg'}
    EXPIRY_WARNING_DAYS = 30
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)
    FERNET_KEY = os.environ.get('FERNET_KEY')
