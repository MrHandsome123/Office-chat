import pytest
import os
import sys
import json
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from server.app import app, init_services, connected_users, room_message_counters
from server.models import User, ChatRoom, Message, UserRoom, Base, init_db
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker


@pytest.fixture
def client():
    app.config['TESTING'] = True
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///:memory:'

    with app.test_client() as client:
        with app.app_context():
            yield client


@pytest.fixture
def test_user(client):
    response = client.post('/api/users/register', json={
        'username': 'testuser',
        'password': 'password123'
    })
    assert response.status_code == 201
    return json.loads(response.data)['user']


class TestHealthEndpoint:
    def test_health_check(self, client):
        response = client.get('/health')
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['status'] == 'ok'


class TestAuthEndpoints:
    def test_user_registration(self, client):
        response = client.post('/api/users/register', json={
            'username': 'newuser',
            'password': 'secure_pass'
        })
        assert response.status_code == 201
        data = json.loads(response.data)
        assert data['user']['username'] == 'newuser'

    def test_duplicate_registration(self, client, test_user):
        response = client.post('/api/users/register', json={
            'username': 'testuser',
            'password': 'password123'
        })
        assert response.status_code == 409

    def test_registration_missing_fields(self, client):
        response = client.post('/api/users/register', json={
            'username': 'newuser'
        })
        assert response.status_code == 400

    def test_user_login(self, client, test_user):
        response = client.post('/api/users/login', json={
            'username': 'testuser',
            'password': 'password123'
        })
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['user']['username'] == 'testuser'

    def test_login_invalid_credentials(self, client, test_user):
        response = client.post('/api/users/login', json={
            'username': 'testuser',
            'password': 'wrongpassword'
        })
        assert response.status_code == 401


class TestRoomEndpoints:
    def test_get_rooms_empty(self, client):
        response = client.get('/api/rooms')
        assert response.status_code == 200
        data = json.loads(response.data)
        assert isinstance(data, list)

    def test_create_room_unauthorized(self, client):
        response = client.post('/api/rooms', json={
            'room_name': 'general'
        })
        assert response.status_code == 401

    def test_create_room_with_session(self, client, test_user):
        with client.session_transaction() as sess:
            sess['user_id'] = test_user['user_id']

        response = client.post('/api/rooms', json={
            'room_name': 'general'
        })
        assert response.status_code == 201
        data = json.loads(response.data)
        assert data['room']['room_name'] == 'general'

    def test_get_rooms_after_creation(self, client, test_user):
        with client.session_transaction() as sess:
            sess['user_id'] = test_user['user_id']

        client.post('/api/rooms', json={'room_name': 'general'})
        response = client.get('/api/rooms')
        assert response.status_code == 200
        data = json.loads(response.data)
        assert len(data) > 0


class TestMessageHistory:
    def test_get_room_history_empty(self, client, test_user):
        with client.session_transaction() as sess:
            sess['user_id'] = test_user['user_id']

        room_response = client.post('/api/rooms', json={'room_name': 'general'})
        room_id = json.loads(room_response.data)['room']['room_id']

        response = client.get(f'/api/rooms/{room_id}/messages')
        assert response.status_code == 200
        data = json.loads(response.data)
        assert isinstance(data, list)
        assert len(data) == 0


@pytest.fixture
def socketio_client():
    from flask_socketio import SocketIOTestClient

    app.config['TESTING'] = True

    with app.test_client() as client:
        socketio_test_client = app.test_client()
        yield socketio_test_client


class TestWebSocketEvents:
    def test_connect_without_session(self, client):
        response = client.get('/socket.io/', base_url='http://localhost')
        assert response.status_code in [200, 404]
