import os
import sys
import argparse
import logging
from flask import Flask, request, jsonify, session
from flask_socketio import SocketIO, emit, join_room, leave_room, rooms
from sqlalchemy.orm import sessionmaker
from datetime import datetime
import json

from server.config import Config
from server.models import init_db, get_session, User, ChatRoom, Message, UserRoom
from server.queue import MessageQueue

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.config['SECRET_KEY'] = Config.SECRET_KEY
socketio = SocketIO(app, cors_allowed_origins="*", ping_timeout=120, ping_interval=60)

database_engine = None
Session = None
message_queue = None
server_id = None

connected_users = {}
room_message_counters = {}


def init_services():
    global database_engine, Session, message_queue, server_id

    try:
        database_engine = init_db(Config.DATABASE_URL)
        Session = sessionmaker(bind=database_engine)
        logger.info(f"Database initialized: {Config.DATABASE_URL}")
    except Exception as e:
        logger.error(f"Failed to initialize database: {e}")
        raise

    try:
        message_queue = MessageQueue(Config.KAFKA_BROKERS, Config.KAFKA_TOPIC)
        message_queue.init_producer()
        message_queue.init_consumer(f"chat-group-{server_id}", on_message_from_queue)
        message_queue.start_consumer()
        logger.info(f"Message queue initialized")
    except Exception as e:
        logger.error(f"Failed to initialize message queue: {e}")
        raise


def on_message_from_queue(message_data):
    room_id = message_data.get('room_id')
    username = message_data.get('username')

    if room_id not in room_message_counters:
        room_message_counters[room_id] = 0

    room_message_counters[room_id] += 1
    sequence_number = room_message_counters[room_id]

    message_data['sequence_number'] = sequence_number
    message_data['delivered_at'] = datetime.utcnow().isoformat()

    try:
        db_session = Session()
        msg = Message(
            room_id=room_id,
            user_id=message_data.get('user_id'),
            content=message_data.get('content'),
            timestamp=datetime.fromisoformat(message_data.get('timestamp')),
            sequence_number=sequence_number
        )
        db_session.add(msg)
        db_session.commit()
        db_session.close()
    except Exception as e:
        logger.error(f"Failed to save message to DB: {e}")
        if db_session:
            db_session.close()

    socketio.emit('receive_message', message_data, room=f"room_{room_id}")
    logger.info(f"Broadcast message to room {room_id}: {username}")


@app.route('/health', methods=['GET'])
def health():
    return jsonify({'status': 'ok', 'server_id': server_id}), 200


@app.route('/api/users/register', methods=['POST'])
def register():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')

    if not username or not password:
        return jsonify({'error': 'Username and password required'}), 400

    db_session = Session()
    try:
        existing_user = db_session.query(User).filter_by(username=username).first()
        if existing_user:
            return jsonify({'error': 'User already exists'}), 409

        user = User(username=username)
        user.set_password(password)
        db_session.add(user)
        db_session.commit()

        return jsonify({'message': 'User registered', 'user': user.to_dict()}), 201
    except Exception as e:
        db_session.rollback()
        logger.error(f"Registration error: {e}")
        return jsonify({'error': 'Registration failed'}), 500
    finally:
        db_session.close()


@app.route('/api/users/login', methods=['POST'])
def login():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')

    if not username or not password:
        return jsonify({'error': 'Username and password required'}), 400

    db_session = Session()
    try:
        user = db_session.query(User).filter_by(username=username).first()
        if not user or not user.check_password(password):
            return jsonify({'error': 'Invalid credentials'}), 401

        session['user_id'] = user.user_id
        session['username'] = user.username

        return jsonify({'message': 'Login successful', 'user': user.to_dict()}), 200
    except Exception as e:
        logger.error(f"Login error: {e}")
        return jsonify({'error': 'Login failed'}), 500
    finally:
        db_session.close()


@app.route('/api/rooms', methods=['GET'])
def get_rooms():
    db_session = Session()
    try:
        rooms = db_session.query(ChatRoom).all()
        return jsonify([room.to_dict() for room in rooms]), 200
    except Exception as e:
        logger.error(f"Error fetching rooms: {e}")
        return jsonify({'error': 'Failed to fetch rooms'}), 500
    finally:
        db_session.close()


@app.route('/api/rooms', methods=['POST'])
def create_room():
    if 'user_id' not in session:
        return jsonify({'error': 'Unauthorized'}), 401

    data = request.get_json()
    room_name = data.get('room_name')

    if not room_name:
        return jsonify({'error': 'Room name required'}), 400

    db_session = Session()
    try:
        room = ChatRoom(room_name=room_name, created_by=session['user_id'])
        db_session.add(room)
        db_session.commit()

        room_message_counters[room.room_id] = 0

        return jsonify({'message': 'Room created', 'room': room.to_dict()}), 201
    except Exception as e:
        db_session.rollback()
        logger.error(f"Error creating room: {e}")
        return jsonify({'error': 'Failed to create room'}), 500
    finally:
        db_session.close()


@app.route('/api/rooms/<int:room_id>/messages', methods=['GET'])
def get_room_history(room_id):
    db_session = Session()
    try:
        messages = db_session.query(Message).filter_by(room_id=room_id).order_by(Message.sequence_number).all()
        return jsonify([msg.to_dict() for msg in messages]), 200
    except Exception as e:
        logger.error(f"Error fetching room history: {e}")
        return jsonify({'error': 'Failed to fetch history'}), 500
    finally:
        db_session.close()


@socketio.on('connect')
def handle_connect(auth):
    if 'user_id' not in session:
        return False

    user_id = session['user_id']
    username = session['username']

    connected_users[request.sid] = {
        'user_id': user_id,
        'username': username,
        'rooms': []
    }

    logger.info(f"User {username} (ID: {user_id}) connected from {request.sid}")
    emit('connect_response', {'data': 'Connected to server'})


@socketio.on('disconnect')
def handle_disconnect():
    if request.sid in connected_users:
        user = connected_users[request.sid]
        logger.info(f"User {user['username']} (ID: {user['user_id']}) disconnected")
        del connected_users[request.sid]


@socketio.on('join_room')
def handle_join_room(data):
    if request.sid not in connected_users:
        emit('error', {'message': 'Not authenticated'})
        return

    room_id = data.get('room_id')
    user = connected_users[request.sid]
    user_id = user['user_id']
    username = user['username']

    db_session = Session()
    try:
        user_room = db_session.query(UserRoom).filter_by(user_id=user_id, room_id=room_id).first()
        if not user_room:
            user_room = UserRoom(user_id=user_id, room_id=room_id)
            db_session.add(user_room)
            db_session.commit()

        join_room(f"room_{room_id}")
        connected_users[request.sid]['rooms'].append(room_id)

        socketio.emit('user_joined', {
            'room_id': room_id,
            'username': username,
            'user_id': user_id
        }, room=f"room_{room_id}")

        logger.info(f"User {username} joined room {room_id}")
    except Exception as e:
        logger.error(f"Error joining room: {e}")
        emit('error', {'message': 'Failed to join room'})
    finally:
        db_session.close()


@socketio.on('leave_room')
def handle_leave_room(data):
    if request.sid not in connected_users:
        return

    room_id = data.get('room_id')
    user = connected_users[request.sid]

    leave_room(f"room_{room_id}")
    if room_id in user['rooms']:
        user['rooms'].remove(room_id)

    socketio.emit('user_left', {
        'room_id': room_id,
        'username': user['username'],
        'user_id': user['user_id']
    }, room=f"room_{room_id}")

    logger.info(f"User {user['username']} left room {room_id}")


@socketio.on('send_message')
def handle_send_message(data):
    if request.sid not in connected_users:
        emit('error', {'message': 'Not authenticated'})
        return

    room_id = data.get('room_id')
    content = data.get('content')
    user = connected_users[request.sid]

    if not room_id or not content or room_id not in user['rooms']:
        emit('error', {'message': 'Invalid message or room'})
        return

    message_queue.publish_message(
        room_id=room_id,
        user_id=user['user_id'],
        username=user['username'],
        content=content
    )

    logger.info(f"Message from {user['username']} to room {room_id}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=Config.SERVER_PORT)
    parser.add_argument('--server-id', default='default')
    args = parser.parse_args()

    server_id = args.server_id

    init_services()

    socketio.run(
        app,
        host=Config.SERVER_HOST,
        port=args.port,
        debug=Config.FLASK_DEBUG
    )
