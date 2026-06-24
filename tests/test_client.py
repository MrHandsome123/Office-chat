import pytest
import os
import sys
import json
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from client.cli import ChatClient


@pytest.fixture
def mock_server():
    with patch('requests.post') as mock_post, \
         patch('requests.get') as mock_get:
        yield {'post': mock_post, 'get': mock_get}


class TestChatClient:
    def test_client_initialization(self):
        client = ChatClient('http://localhost')
        assert client.server_url == 'http://localhost'
        assert client.username is None
        assert client.user_id is None

    def test_register_success(self, mock_server):
        mock_server['post'].return_value.status_code = 201
        mock_server['post'].return_value.json.return_value = {
            'user': {'user_id': 1, 'username': 'testuser'}
        }

        client = ChatClient('http://localhost')
        result = client.register('testuser', 'password')
        assert result is True
        mock_server['post'].assert_called_once()

    def test_register_duplicate(self, mock_server):
        mock_server['post'].return_value.status_code = 409

        client = ChatClient('http://localhost')
        result = client.register('testuser', 'password')
        assert result is False

    def test_login_success(self, mock_server):
        mock_server['post'].return_value.status_code = 200
        mock_server['post'].return_value.json.return_value = {
            'user': {'user_id': 1, 'username': 'testuser'}
        }

        client = ChatClient('http://localhost')
        result = client.login('testuser', 'password')
        assert result is True
        assert client.user_id == 1
        assert client.username == 'testuser'

    def test_login_failure(self, mock_server):
        mock_server['post'].return_value.status_code = 401

        client = ChatClient('http://localhost')
        result = client.login('testuser', 'wrongpassword')
        assert result is False

    def test_list_rooms(self, mock_server):
        mock_server['get'].return_value.status_code = 200
        mock_server['get'].return_value.json.return_value = [
            {'room_id': 1, 'room_name': 'general', 'created_by': 1},
            {'room_id': 2, 'room_name': 'random', 'created_by': 1}
        ]

        client = ChatClient('http://localhost')
        rooms = client.list_rooms()
        assert len(rooms) == 2
        assert rooms[0]['room_name'] == 'general'

    def test_create_room(self, mock_server):
        mock_server['post'].return_value.status_code = 201
        mock_server['post'].return_value.json.return_value = {
            'room': {'room_id': 1, 'room_name': 'general', 'created_by': 1}
        }
        mock_server['get'].return_value.status_code = 200
        mock_server['get'].return_value.cookies = {'session': ''}

        client = ChatClient('http://localhost')
        room = client.create_room('general')
        assert room is not None
        assert room['room_name'] == 'general'

    def test_send_message_not_in_room(self):
        client = ChatClient('http://localhost')
        client.sio = MagicMock()

        client.send_message('Hello')

    def test_get_room_history(self, mock_server):
        mock_server['get'].return_value.status_code = 200
        mock_server['get'].return_value.json.return_value = [
            {
                'message_id': 1,
                'room_id': 1,
                'username': 'user1',
                'content': 'Hello',
                'sequence_number': 1
            }
        ]

        client = ChatClient('http://localhost')
        history = client.get_room_history(1)
        assert len(history) == 1
        assert history[0]['content'] == 'Hello'
