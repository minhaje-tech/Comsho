from flask import Flask, render_template, redirect, url_for, flash, request
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, login_user, logout_user, login_required, current_user, UserMixin
from sqlalchemy import or_, func, distinct, text
from werkzeug.security import generate_password_hash, check_password_hash
from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, BooleanField, SubmitField
from wtforms.validators import DataRequired, Email, Length
import os
import urllib.parse
import secrets
from sqlalchemy.exc import OperationalError

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret')
# Database configuration: prefer a full DATABASE_URL, otherwise support MySQL via
# MYSQL_USER, MYSQL_PASSWORD, MYSQL_HOST, MYSQL_DB environment variables.
db_url = os.environ.get('DATABASE_URL')
if not db_url:
    mysql_user = os.environ.get('MYSQL_USER')
    mysql_password = os.environ.get('MYSQL_PASSWORD')
    mysql_host = os.environ.get('MYSQL_HOST', 'localhost')
    mysql_db = os.environ.get('MYSQL_DB')
    if mysql_user and mysql_password and mysql_db:
        # Use PyMySQL driver. Quote username/password/db to allow special characters
        # (for example passwords containing '@' must be percent-encoded).
        quoted_user = urllib.parse.quote_plus(mysql_user)
        quoted_password = urllib.parse.quote_plus(mysql_password)
        quoted_db = urllib.parse.quote_plus(mysql_db)
        db_url = f"mysql+pymysql://{quoted_user}:{quoted_password}@{mysql_host}/{quoted_db}"
    else:
        db_url = 'sqlite:///' + os.path.join(os.getcwd(), 'app.db')

app.config['SQLALCHEMY_DATABASE_URI'] = db_url
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'

# Models
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(128), nullable=False)
    role = db.Column(db.String(30), default='user')

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def is_admin(self):
        return (self.role or '').lower() == 'admin'


# Normalized models for companies, skills, association and reviews
class Company(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, default='')
    industry = db.Column(db.String(120), default='')
    experience_years = db.Column(db.Integer, default=0)
    location = db.Column(db.String(120), default='')
    rating = db.Column(db.Float, default=0.0)
    enabled = db.Column(db.Boolean, default=True)

    skills = db.relationship('CompanySkill', back_populates='company', cascade='all, delete-orphan')
    reviews = db.relationship('Review', back_populates='company', cascade='all, delete-orphan')


class Skill(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False)
    category = db.Column(db.String(120), default='')

    companies = db.relationship('CompanySkill', back_populates='skill', cascade='all, delete-orphan')


class CompanySkill(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey('company.id'), nullable=False)
    skill_id = db.Column(db.Integer, db.ForeignKey('skill.id'), nullable=False)
    proficiency_level = db.Column(db.Integer, default=0)

    company = db.relationship('Company', back_populates='skills')
    skill = db.relationship('Skill', back_populates='companies')


class Review(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    company_id = db.Column(db.Integer, db.ForeignKey('company.id'), nullable=False)
    rating = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.Text, default='')

    user = db.relationship('User')
    company = db.relationship('Company', back_populates='reviews')

@login_manager.user_loader
def load_user(user_id):
    try:
        return db.session.get(User, int(user_id))
    except Exception:
        return None

# Forms
class RegisterForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired(), Length(min=3, max=80)])
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired(), Length(min=6)])
    submit = SubmitField('Register')

class LoginForm(FlaskForm):
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired()])
    remember = BooleanField('Remember me')
    submit = SubmitField('Login')

# Routes
@app.route('/')
def index():
    return redirect(url_for('login'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    form = RegisterForm()
    if form.validate_on_submit():
        if User.query.filter_by(email=form.email.data).first():
            flash('Email already registered', 'warning')
            return redirect(url_for('register'))
        if User.query.filter_by(username=form.username.data).first():
            flash('Username already taken', 'warning')
            return redirect(url_for('register'))
        user = User(username=form.username.data, email=form.email.data)
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()
        flash('Registration successful. Please log in.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html', form=form)

@app.route('/login', methods=['GET', 'POST'])
def login():
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data).first()
        if user and user.check_password(form.password.data):
            login_user(user, remember=form.remember.data)
            flash('Logged in successfully.', 'success')
            return redirect(url_for('dashboard'))
        flash('Invalid credentials', 'danger')
    return render_template('login.html', form=form)

@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    form = LoginForm()
    if form.validate_on_submit():
        # fetch the user by email then verify password and admin flag
        user = User.query.filter_by(email=form.email.data).first()

        if user and user.check_password(form.password.data) and user.is_admin:
            print(user.is_admin, type(user.is_admin))
            login_user(user)
            # flash('Admin logged in', 'success')
            return redirect(url_for('admin_dashboard'))
        flash('Invalid admin credentials', 'danger')
    return render_template('admin_login.html', form=form)

@app.route('/dashboard')
@login_required
def dashboard():
    # If search params present, perform company search and show results on dashboard
    search_keys = {'skills', 'match', 'location', 'experience', 'industry', 'sort_by'}
    if any(k in request.args for k in search_keys):
        results, query_args = company_search_from_args(request.args)
        return render_template('dashboard.html', results=results, query=query_args)
    return render_template('dashboard.html')

@app.route('/admin')
@login_required
def admin_dashboard():
    if not current_user.is_admin:
        flash('Access denied', 'danger')
        return redirect(url_for('dashboard'))
    # show some quick stats and recent items
    user_count = User.query.count()
    company_count = Company.query.count()
    recent_companies = Company.query.order_by(Company.id.desc()).limit(5).all()
    recent_users = User.query.order_by(User.id.desc()).limit(5).all()
    return render_template('admin_dashboard.html', user_count=user_count, company_count=company_count, recent_companies=recent_companies, recent_users=recent_users)


@app.route('/admin/companies', methods=['GET', 'POST'])
@login_required
def admin_companies():
    if not current_user.is_admin:
        flash('Access denied', 'danger')
        return redirect(url_for('dashboard'))
    editing_company = None
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'add_company':
            name = request.form.get('name')
            description = request.form.get('description')
            industry = request.form.get('industry')
            experience_years = request.form.get('experience_years', type=int)
            location = request.form.get('location')
            rating = request.form.get('rating', type=float)
            if name:
                comp = Company(name=name, description=description, industry=industry, experience_years=experience_years, location=location, rating=rating)
                db.session.add(comp)
                db.session.commit()
                flash('Company added successfully', 'success')
            else:
                flash('Company name is required', 'danger')
        elif action == 'edit_company':
            company_id = request.form.get('company_id', type=int)
            if company_id:
                editing_company = Company.query.get(company_id)
        elif action == 'update_company':
            company_id = request.form.get('company_id', type=int)
            if company_id:
                comp = Company.query.get(company_id)
                if comp:
                    comp.name = request.form.get('name')
                    comp.description = request.form.get('description')
                    comp.industry = request.form.get('industry')
                    comp.experience_years = request.form.get('experience_years', type=int)
                    comp.location = request.form.get('location')
                    comp.rating = request.form.get('rating', type=float)
                    db.session.commit()
                    flash('Company updated successfully', 'success')
        elif action == 'toggle_company':
            company_id = request.form.get('company_id', type=int)
            if company_id:
                comp = Company.query.get(company_id)
                if comp:
                    comp.enabled = not comp.enabled
                    db.session.commit()
                    flash(f'Company {"enabled" if comp.enabled else "disabled"} successfully', 'success')
        return redirect(url_for('admin_companies'))
    companies = Company.query.order_by(Company.name).all()
    return render_template('admin_companies.html', companies=companies, editing_company=editing_company)


@app.route('/admin/users', methods=['GET', 'POST'])
@login_required
def admin_users():
    if not current_user.is_admin:
        flash('Access denied', 'danger')
        return redirect(url_for('dashboard'))
    editing_user = None
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'add_user':
            email = request.form.get('email')
            username = request.form.get('username')
            role = request.form.get('role', 'user')
            password = request.form.get('password')
            if email and password:
                if User.query.filter_by(email=email).first():
                    flash('Email already exists', 'danger')
                else:
                    user = User(email=email, username=username, role=role)
                    user.set_password(password)
                    db.session.add(user)
                    db.session.commit()
                    flash('User added successfully', 'success')
            else:
                flash('Email and password are required', 'danger')
        elif action == 'edit_user':
            user_id = request.form.get('user_id', type=int)
            if user_id:
                editing_user = User.query.get(user_id)
        elif action == 'update_user':
            user_id = request.form.get('user_id', type=int)
            if user_id:
                user = User.query.get(user_id)
                if user:
                    user.email = request.form.get('email')
                    user.username = request.form.get('username')
                    user.role = request.form.get('role', 'user')
                    password = request.form.get('password')
                    if password:
                        user.set_password(password)
                    db.session.commit()
                    flash('User updated successfully', 'success')
        elif action == 'delete_user':
            user_id = request.form.get('user_id', type=int)
            if user_id:
                user = User.query.get(user_id)
                if user and user.id != current_user.id:  # prevent self-delete
                    db.session.delete(user)
                    db.session.commit()
                    flash('User deleted successfully', 'success')
                else:
                    flash('Cannot delete yourself', 'danger')
        elif action == 'reset_password':
            user_id = request.form.get('user_id', type=int)
            if user_id:
                user = User.query.get(user_id)
                if user:
                    new_password = secrets.token_urlsafe(8)
                    user.set_password(new_password)
                    db.session.commit()
                    flash(f'Password reset for {user.email}. New password: {new_password}', 'success')
        return redirect(url_for('admin_users'))
    users = User.query.order_by(User.email).all()
    return render_template('admin_users.html', users=users, editing_user=editing_user)


@app.route('/admin/settings', methods=['GET', 'POST'])
@login_required
def admin_settings():
    if not current_user.is_admin:
        flash('Access denied', 'danger')
        return redirect(url_for('dashboard'))
    message = None
    if request.method == 'POST':
        # simple admin action: create a demo company (safe for development)
        action = request.form.get('action')
        if action == 'create_demo':
            comp = Company(name='Demo Co (admin created)', description='Created from admin settings', industry='Demo', experience_years=1, location='Remote', rating=3.0)
            db.session.add(comp)
            db.session.commit()
            message = 'Demo company created'
        elif action == 'change_password':
            new_password = request.form.get('new_password')
            confirm_password = request.form.get('confirm_password')
            if not new_password or not confirm_password:
                message = 'Both password fields are required'
            elif new_password != confirm_password:
                message = 'Passwords do not match'
            else:
                current_user.password_hash = generate_password_hash(new_password)
                db.session.commit()
                message = 'Password changed successfully'
    return render_template('admin_settings.html', message=message)

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Logged out', 'info')
    return redirect(url_for('login'))


# Search / discovery for users
@app.route('/search')
def search():
    results, query_args = company_search_from_args(request.args)
    return render_template('search.html', results=results, query=query_args)


def company_search_from_args(args):
    """Perform company search using provided args (ImmutableMultiDict or dict).
    Returns (results_list, args) where args is the original args for templates.
    """
    skills_q = args.get('skills', '').strip()
    skills = [s.strip() for s in skills_q.split(',') if s.strip()]
    match_type = args.get('match', 'OR').upper()  # 'AND' or 'OR'
    location = args.get('location', '').strip()
    experience = args.get('experience', '').strip()
    industry = args.get('industry', '').strip()
    sort_by = args.get('sort_by', 'relevance')

    query = Company.query.filter(Company.enabled == True)

    # Skills filtering (normalized tables)
    if skills:
        skill_name_filters = [Skill.name.ilike(f"%{sk}%") for sk in skills]
        if match_type == 'AND':
            query = (
                query.join(CompanySkill).join(Skill)
                .filter(or_(*skill_name_filters))
                .group_by(Company.id)
                .having(func.count(distinct(Skill.id)) >= len(skills))
            )
        else:
            query = query.join(CompanySkill).join(Skill).filter(or_(*skill_name_filters)).distinct()

    # Other filters
    if location:
        query = query.filter(Company.location.ilike(f"%{location}%"))
    if experience:
        try:
            min_exp = int(experience)
            query = query.filter(Company.experience_years >= min_exp)
        except ValueError:
            pass
    if industry:
        query = query.filter(Company.industry.ilike(f"%{industry}%"))

    results = query.all()

    # Sorting
    if sort_by == 'experience':
        results.sort(key=lambda c: c.experience_years or 0, reverse=True)
    elif sort_by == 'rating':
        results.sort(key=lambda c: c.rating or 0.0, reverse=True)
    else:
        # relevance: count matched skills (naive in-Python scoring)
        if skills:
            def score(company):
                names = [ (cs.skill.name or '').lower() for cs in (company.skills or []) if cs.skill ]
                return sum(1 for sk in skills if any(sk.lower() in nm for nm in names))
            results.sort(key=lambda c: (score(c), c.rating or 0.0), reverse=True)
        else:
            results.sort(key=lambda c: c.rating or 0.0, reverse=True)

    return results, args

if __name__ == '__main__':
    # Create DB if not exists
    with app.app_context():
        # Run migrations for simple schema drift (only lightweight safe changes here)
        def _ensure_sqlite_columns():
            # Only attempt for SQLite URIs and when the DB file exists
            uri = app.config.get('SQLALCHEMY_DATABASE_URI','')
            if not uri.startswith('sqlite:'):
                return
            # extract path for sqlite file
            # support sqlite:///relative/path or sqlite:////absolute/path
            path = uri.replace('sqlite:///', '')
            path = path.replace('sqlite:////', '/')
            if not path:
                return
            import sqlite3
            try:
                conn = sqlite3.connect(path)
                cur = conn.cursor()
            except Exception:
                return
            def has_column(table, col):
                try:
                    cur.execute(f"PRAGMA table_info('{table}')")
                    rows = cur.fetchall()
                    return any(r[1] == col for r in rows)
                except Exception:
                    return False

            # Add company.experience_years if missing
            if has_column('company', 'id') and not has_column('company', 'experience_years'):
                try:
                    cur.execute("ALTER TABLE company ADD COLUMN experience_years INTEGER DEFAULT 0")
                    conn.commit()
                    print('Migration: added company.experience_years')
                except Exception as e:
                    print('Migration failed for company.experience_years:', e)

            # Add company.enabled if missing
            if has_column('company', 'id') and not has_column('company', 'enabled'):
                try:
                    cur.execute("ALTER TABLE company ADD COLUMN enabled INTEGER DEFAULT 1")
                    conn.commit()
                    print('Migration: added company.enabled')
                except Exception as e:
                    print('Migration failed for company.enabled:', e)

            # Add user.username and user.role if missing
            if has_column('user', 'id'):
                if not has_column('user', 'username'):
                    try:
                        cur.execute("ALTER TABLE user ADD COLUMN username TEXT")
                        conn.commit()
                        print('Migration: added user.username')
                    except Exception as e:
                        print('Migration failed for user.username:', e)
                if not has_column('user', 'role'):
                    try:
                        cur.execute("ALTER TABLE user ADD COLUMN role TEXT DEFAULT 'user'")
                        conn.commit()
                        print('Migration: added user.role')
                    except Exception as e:
                        print('Migration failed for user.role:', e)
            try:
                cur.close()
                conn.close()
            except Exception:
                pass

        def _ensure_mysql_columns():
            """Add missing columns on MySQL by issuing ALTER TABLE statements when safe.
            This is a pragmatic helper for development environments only.
            """
            try:
                engine = db.engine
                db_name = engine.url.database
                with engine.connect() as conn:
                    def has_col(table, col):
                        q = text("SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=:schema AND TABLE_NAME=:table AND COLUMN_NAME=:col")
                        r = conn.execute(q, {'schema': db_name, 'table': table, 'col': col}).scalar()
                        return (r or 0) > 0

                    # user.username
                    if has_col('user', 'id') and not has_col('user', 'username'):
                        try:
                            conn.execute(text("ALTER TABLE `user` ADD COLUMN `username` VARCHAR(80)") )
                            print('MySQL migration: added user.username')
                        except Exception as e:
                            print('MySQL migration failed for user.username:', e)

                    # user.role
                    if has_col('user', 'id') and not has_col('user', 'role'):
                        try:
                            conn.execute(text("ALTER TABLE `user` ADD COLUMN `role` VARCHAR(30) DEFAULT 'user'"))
                            print('MySQL migration: added user.role')
                        except Exception as e:
                            print('MySQL migration failed for user.role:', e)

                    # company.experience_years
                    if has_col('company', 'id') and not has_col('company', 'experience_years'):
                        try:
                            conn.execute(text("ALTER TABLE `company` ADD COLUMN `experience_years` INT DEFAULT 0"))
                            print('MySQL migration: added company.experience_years')
                        except Exception as e:
                            print('MySQL migration failed for company.experience_years:', e)

                    # company.enabled
                    if has_col('company', 'id') and not has_col('company', 'enabled'):
                        try:
                            conn.execute(text("ALTER TABLE `company` ADD COLUMN `enabled` BOOLEAN DEFAULT 1"))
                            print('MySQL migration: added company.enabled')
                        except Exception as e:
                            print('MySQL migration failed for company.enabled:', e)
            except Exception as e:
                print('MySQL migration helper failed to run:', e)

        try:
            # attempt quick sqlite migrations before creating tables
            if app.config.get('SQLALCHEMY_DATABASE_URI', '').startswith('sqlite:'):
                _ensure_sqlite_columns()
            elif app.config.get('SQLALCHEMY_DATABASE_URI', '').startswith('mysql'):
                _ensure_mysql_columns()
            print('DB URI:', app.config['SQLALCHEMY_DATABASE_URI'])
            print('Creating tables...')
            with app.app_context():
                db.create_all()
            print('Tables created successfully')
        except OperationalError as e:
            # Don't crash the whole app due to DB init problems (e.g. MySQL misconfigured)
            print('WARNING: could not initialize the configured database:', e)
            # If the configured DB is MySQL, attempt a safe fallback to a local SQLite file
            if app.config.get('SQLALCHEMY_DATABASE_URI', '').startswith('mysql'):
                fallback = 'sqlite:///app_fallback.db'
                print(f'Attempting fallback to SQLite database at {fallback}')
                # Dispose any broken engine and switch config
                try:
                    db.session.remove()
                except Exception:
                    pass
                try:
                    db.engine.dispose()
                except Exception:
                    pass
                app.config['SQLALCHEMY_DATABASE_URI'] = fallback
                try:
                    db.create_all()
                    print('Fallback SQLite DB initialized')
                except Exception as e2:
                    print('Fallback DB initialization also failed:', e2)
        # Seed a few demo companies if none exist — helps demo the search UI
        try:
            with app.app_context():
                if Company.query.count() == 0:
                    demo_companies = [
                        dict(name='DataSolve Inc', skills='python,sql,aws,ml', location='New York', experience_years=3, industry='Software', rating=4.5, description='Data engineering and ML solutions.'),
                        dict(name='WebWorks', skills='javascript,react,css,html', location='San Francisco', experience_years=2, industry='Web', rating=4.0, description='Front-end focused web studio.'),
                        dict(name='FinAI', skills='python,ml,finance,sql', location='London', experience_years=5, industry='Finance', rating=4.8, description='AI for finance.'),
                        dict(name='MobileMakers', skills='kotlin,swift,android,ios', location='Berlin', experience_years=4, industry='Mobile', rating=4.2, description='Mobile apps for startups.'),
                    ]
                    for dc in demo_companies:
                        comp = Company(name=dc['name'], description=dc['description'], industry=dc['industry'], experience_years=dc['experience_years'], location=dc['location'], rating=dc['rating'])
                        db.session.add(comp)
                        db.session.flush()  # assign id
                        # create skills and associations
                        for sk in [s.strip() for s in dc['skills'].split(',') if s.strip()]:
                            skill = Skill.query.filter(func.lower(Skill.name) == sk.lower()).first()
                            if not skill:
                                skill = Skill(name=sk)
                                db.session.add(skill)
                                db.session.flush()
                            assoc = CompanySkill(company_id=comp.id, skill_id=skill.id, proficiency_level=3)
                            db.session.add(assoc)
                    db.session.commit()
        except Exception as e:
            # If seeding fails (DB not reachable), continue without crashing
            print('WARNING: could not seed demo data:', e)
    port = int(os.environ.get('PORT', 5001))
    app.run(debug=True, port=port)
