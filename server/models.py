from sqlalchemy import create_engine, Column, Integer, String, Text, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
import os

Base = declarative_base()

class User(Base):
    __tablename__ = 'users'

    user_id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(255), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    chat_rooms = relationship('ChatRoom', back_populates='creator')
    messages = relationship('Message', back_populates='user')
    user_rooms = relationship('UserRoom', back_populates='user')

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def to_dict(self):
        return {
            'user_id': self.user_id,
            'username': self.username,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }


class ChatRoom(Base):
    __tablename__ = 'chat_rooms'

    room_id = Column(Integer, primary_key=True, autoincrement=True)
    room_name = Column(String(255), nullable=False)
    created_by = Column(Integer, ForeignKey('users.user_id'), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    creator = relationship('User', back_populates='chat_rooms')
    messages = relationship('Message', back_populates='chat_room')
    user_rooms = relationship('UserRoom', back_populates='chat_room')

    def to_dict(self):
        return {
            'room_id': self.room_id,
            'room_name': self.room_name,
            'created_by': self.created_by,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }


class Message(Base):
    __tablename__ = 'messages'

    message_id = Column(Integer, primary_key=True, autoincrement=True)
    room_id = Column(Integer, ForeignKey('chat_rooms.room_id'), nullable=False)
    user_id = Column(Integer, ForeignKey('users.user_id'), nullable=False)
    content = Column(Text, nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow)
    sequence_number = Column(Integer, nullable=False)

    chat_room = relationship('ChatRoom', back_populates='messages')
    user = relationship('User', back_populates='messages')

    def to_dict(self):
        return {
            'message_id': self.message_id,
            'room_id': self.room_id,
            'user_id': self.user_id,
            'username': self.user.username if self.user else None,
            'content': self.content,
            'timestamp': self.timestamp.isoformat() if self.timestamp else None,
            'sequence_number': self.sequence_number
        }


class UserRoom(Base):
    __tablename__ = 'user_rooms'
    __table_args__ = (UniqueConstraint('user_id', 'room_id', name='unique_user_room'),)

    user_id = Column(Integer, ForeignKey('users.user_id'), primary_key=True)
    room_id = Column(Integer, ForeignKey('chat_rooms.room_id'), primary_key=True)
    joined_at = Column(DateTime, default=datetime.utcnow)

    user = relationship('User', back_populates='user_rooms')
    chat_room = relationship('ChatRoom', back_populates='user_rooms')


def init_db(database_url):
    engine = create_engine(database_url, echo=False)
    Base.metadata.create_all(engine)
    return engine


def get_session(engine):
    Session = sessionmaker(bind=engine)
    return Session()
