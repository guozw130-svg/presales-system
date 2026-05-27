from flask import Blueprint, render_template, redirect, url_for, request, flash
from flask_login import login_user, logout_user, login_required
from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, BooleanField, SubmitField
from wtforms.validators import DataRequired
from models import User

class LoginForm(FlaskForm):
    username  = StringField('用户名', validators=[DataRequired()])
    password  = PasswordField('密码',  validators=[DataRequired()])
    remember  = BooleanField('记住我')
    submit    = SubmitField('登录')

bp = Blueprint('auth', __name__)

@bp.route('/login', methods=['GET', 'POST'])
def login():
    form = LoginForm()
    if form.validate_on_submit():
        u = User.query.filter_by(username=form.username.data).first()
        if u and u.check_password(form.password.data) and u.is_active:
            login_user(u, remember=form.remember.data)
            return redirect(request.args.get('next') or url_for('main.dashboard'))
        flash('用户名或密码错误', 'error')
    return render_template('login.html', form=form)

@bp.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('auth.login'))
