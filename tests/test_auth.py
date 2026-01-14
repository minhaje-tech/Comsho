import pytest
from app import app, db, User

@pytest.fixture
def client():
    app.config['TESTING'] = True
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'
    with app.test_client() as client:
        with app.app_context():
            db.create_all()
        yield client

def register(client, email, password):
    return client.post('/register', data={'email': email, 'password': password}, follow_redirects=True)

def login(client, email, password):
    return client.post('/login', data={'email': email, 'password': password}, follow_redirects=True)

def test_register_and_login(client):
    rv = register(client, 'user@example.com', 'secret123')
    assert b'Registration successful' in rv.data
    rv = login(client, 'user@example.com', 'secret123')
    assert b'Logged in successfully' in rv.data

def test_admin_login_requires_admin_flag(client):
    # register a normal user
    register(client, 'user2@example.com', 'secret123')
    rv = client.post('/admin/login', data={'email': 'user2@example.com', 'password': 'secret123'}, follow_redirects=True)
    assert b'Invalid admin credentials' in rv.data

    # create an admin
    with app.app_context():
        admin = User(email='admin@example.com')
        admin.set_password('adminpass')
        admin.is_admin = True
        db.session.add(admin)
        db.session.commit()
    rv = client.post('/admin/login', data={'email': 'admin@example.com', 'password': 'adminpass'}, follow_redirects=True)
    assert b'Admin logged in' in rv.data
