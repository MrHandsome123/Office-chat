import pytest
import os
import sys
import json
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from server.models import User, ChatRoom, Message, UserRoom, Base
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker


@pytest.fixture
def test_db():
    engine = create_engine('sqlite:///:memory:')
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    yield Session()


class TestUserModel:
    def test_user_creation(self, test_db):
        user = User(username='testuser')
        user.set_password('password123')
        test_db.add(user)
        test_db.commit()

        assert user.user_id is not None
        assert user.username == 'testuser'
        assert user.check_password('password123')
        assert not user.check_password('wrongpassword')

    def test_user_to_dict(self, test_db):
        user = User(username='testuser')
        user.set_password('password123')
        test_db.add(user)
        test_db.commit()

        user_dict = user.to_dict()
        assert user_dict['username'] == 'testuser'
        assert 'password_hash' not in user_dict


class TestChatRoomModel:
    def test_room_creation(self, test_db):
        user = User(username='creator')
        user.set_password('password')
        test_db.add(user)
        test_db.commit()

        room = ChatRoom(room_name='general', created_by=user.user_id)
        test_db.add(room)
        test_db.commit()

        assert room.room_id is not None
        assert room.room_name == 'general'
        assert room.created_by == user.user_id

    def test_room_to_dict(self, test_db):
        user = User(username='creator')
        user.set_password('password')
        test_db.add(user)
        test_db.commit()

        room = ChatRoom(room_name='general', created_by=user.user_id)
        test_db.add(room)
        test_db.commit()

        room_dict = room.to_dict()
        assert room_dict['room_name'] == 'general'
        assert room_dict['created_by'] == user.user_id


class TestMessageModel:
    def test_message_creation(self, test_db):
        user = User(username='author')
        user.set_password('password')
        test_db.add(user)
        test_db.flush()

        room = ChatRoom(room_name='general', created_by=user.user_id)
        test_db.add(room)
        test_db.flush()

        message = Message(
            room_id=room.room_id,
            user_id=user.user_id,
            content='Hello world',
            sequence_number=1
        )
        test_db.add(message)
        test_db.commit()

        assert message.message_id is not None
        assert message.content == 'Hello world'
        assert message.sequence_number == 1

    def test_message_to_dict(self, test_db):
        user = User(username='author')
        user.set_password('password')
        test_db.add(user)
        test_db.flush()

        room = ChatRoom(room_name='general', created_by=user.user_id)
        test_db.add(room)
        test_db.flush()

        message = Message(
            room_id=room.room_id,
            user_id=user.user_id,
            content='Hello world',
            sequence_number=1
        )
        test_db.add(message)
        test_db.commit()

        msg_dict = message.to_dict()
        assert msg_dict['content'] == 'Hello world'
        assert msg_dict['username'] == 'author'
        assert msg_dict['sequence_number'] == 1


class TestUserRoomModel:
    def test_user_room_creation(self, test_db):
        user = User(username='member')
        user.set_password('password')
        test_db.add(user)
        test_db.flush()

        room = ChatRoom(room_name='general', created_by=user.user_id)
        test_db.add(room)
        test_db.flush()

        user_room = UserRoom(user_id=user.user_id, room_id=room.room_id)
        test_db.add(user_room)
        test_db.commit()

        assert user_room.user_id == user.user_id
        assert user_room.room_id == room.room_id

    def test_unique_constraint(self, test_db):
        user = User(username='member')
        user.set_password('password')
        test_db.add(user)
        test_db.flush()

        room = ChatRoom(room_name='general', created_by=user.user_id)
        test_db.add(room)
        test_db.flush()

        user_room1 = UserRoom(user_id=user.user_id, room_id=room.room_id)
        test_db.add(user_room1)
        test_db.commit()

        user_room2 = UserRoom(user_id=user.user_id, room_id=room.room_id)
        test_db.add(user_room2)

        with pytest.raises(Exception):
            test_db.commit()
