import pytest
import os
import sys
import json
from unittest.mock import patch, MagicMock
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from server.models import User, ChatRoom, Message, UserRoom, Base, init_db


@pytest.fixture
def in_memory_db():
    engine = create_engine('sqlite:///:memory:', echo=False)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()


class TestUserAuthentication:
    def test_user_registration_and_login(self, in_memory_db):
        user = User(username='testuser')
        user.set_password('password123')
        in_memory_db.add(user)
        in_memory_db.commit()

        fetched_user = in_memory_db.query(User).filter_by(username='testuser').first()
        assert fetched_user is not None
        assert fetched_user.check_password('password123')
        assert not fetched_user.check_password('wrong')

    def test_duplicate_user_prevention(self, in_memory_db):
        user1 = User(username='testuser')
        user1.set_password('pass1')
        in_memory_db.add(user1)
        in_memory_db.commit()

        user2 = User(username='testuser')
        user2.set_password('pass2')
        in_memory_db.add(user2)

        with pytest.raises(Exception):
            in_memory_db.commit()


class TestChatRoomManagement:
    def test_create_and_list_rooms(self, in_memory_db):
        user = User(username='creator')
        user.set_password('password')
        in_memory_db.add(user)
        in_memory_db.flush()

        room1 = ChatRoom(room_name='general', created_by=user.user_id)
        room2 = ChatRoom(room_name='random', created_by=user.user_id)
        in_memory_db.add(room1)
        in_memory_db.add(room2)
        in_memory_db.commit()

        rooms = in_memory_db.query(ChatRoom).all()
        assert len(rooms) == 2

    def test_join_room(self, in_memory_db):
        user = User(username='member')
        user.set_password('password')
        in_memory_db.add(user)
        in_memory_db.flush()

        room = ChatRoom(room_name='general', created_by=user.user_id)
        in_memory_db.add(room)
        in_memory_db.flush()

        user_room = UserRoom(user_id=user.user_id, room_id=room.room_id)
        in_memory_db.add(user_room)
        in_memory_db.commit()

        room_members = in_memory_db.query(UserRoom).filter_by(room_id=room.room_id).all()
        assert len(room_members) == 1


class TestMessageOrdering:
    def test_message_sequence_numbers(self, in_memory_db):
        user = User(username='author')
        user.set_password('password')
        in_memory_db.add(user)
        in_memory_db.flush()

        room = ChatRoom(room_name='general', created_by=user.user_id)
        in_memory_db.add(room)
        in_memory_db.flush()

        msg1 = Message(room_id=room.room_id, user_id=user.user_id,
                       content='First', sequence_number=1)
        msg2 = Message(room_id=room.room_id, user_id=user.user_id,
                       content='Second', sequence_number=2)
        msg3 = Message(room_id=room.room_id, user_id=user.user_id,
                       content='Third', sequence_number=3)

        in_memory_db.add_all([msg1, msg2, msg3])
        in_memory_db.commit()

        messages = in_memory_db.query(Message).filter_by(room_id=room.room_id)\
                                .order_by(Message.sequence_number).all()
        assert len(messages) == 3
        assert messages[0].content == 'First'
        assert messages[1].content == 'Second'
        assert messages[2].content == 'Third'
        assert [m.sequence_number for m in messages] == [1, 2, 3]

    def test_message_ordering_per_room(self, in_memory_db):
        user = User(username='author')
        user.set_password('password')
        in_memory_db.add(user)
        in_memory_db.flush()

        room1 = ChatRoom(room_name='room1', created_by=user.user_id)
        room2 = ChatRoom(room_name='room2', created_by=user.user_id)
        in_memory_db.add_all([room1, room2])
        in_memory_db.flush()

        for i in range(1, 4):
            msg1 = Message(room_id=room1.room_id, user_id=user.user_id,
                          content=f'Room1-Msg{i}', sequence_number=i)
            msg2 = Message(room_id=room2.room_id, user_id=user.user_id,
                          content=f'Room2-Msg{i}', sequence_number=i)
            in_memory_db.add_all([msg1, msg2])
        in_memory_db.commit()

        room1_messages = in_memory_db.query(Message).filter_by(room_id=room1.room_id)\
                                      .order_by(Message.sequence_number).all()
        room2_messages = in_memory_db.query(Message).filter_by(room_id=room2.room_id)\
                                      .order_by(Message.sequence_number).all()

        assert len(room1_messages) == 3
        assert len(room2_messages) == 3
        assert [m.content for m in room1_messages] == ['Room1-Msg1', 'Room1-Msg2', 'Room1-Msg3']
        assert [m.content for m in room2_messages] == ['Room2-Msg1', 'Room2-Msg2', 'Room2-Msg3']


class TestMessageQueue:
    def test_queue_message_structure(self):
        from server.queue import MessageQueue

        mq = MessageQueue(['localhost:9092'], 'test-topic')
        assert mq.brokers == ['localhost:9092']
        assert mq.topic == 'test-topic'
        assert not mq.running


class TestDataSerialization:
    def test_user_serialization(self, in_memory_db):
        user = User(username='testuser')
        user.set_password('password')
        in_memory_db.add(user)
        in_memory_db.commit()

        user_dict = user.to_dict()
        assert user_dict['username'] == 'testuser'
        assert 'password_hash' not in user_dict
        assert 'user_id' in user_dict

    def test_room_serialization(self, in_memory_db):
        user = User(username='creator')
        user.set_password('password')
        in_memory_db.add(user)
        in_memory_db.flush()

        room = ChatRoom(room_name='general', created_by=user.user_id)
        in_memory_db.add(room)
        in_memory_db.commit()

        room_dict = room.to_dict()
        assert room_dict['room_name'] == 'general'
        assert room_dict['created_by'] == user.user_id

    def test_message_serialization(self, in_memory_db):
        user = User(username='author')
        user.set_password('password')
        in_memory_db.add(user)
        in_memory_db.flush()

        room = ChatRoom(room_name='general', created_by=user.user_id)
        in_memory_db.add(room)
        in_memory_db.flush()

        message = Message(room_id=room.room_id, user_id=user.user_id,
                         content='Test message', sequence_number=1)
        in_memory_db.add(message)
        in_memory_db.commit()

        msg_dict = message.to_dict()
        assert msg_dict['content'] == 'Test message'
        assert msg_dict['username'] == 'author'
        assert msg_dict['sequence_number'] == 1
