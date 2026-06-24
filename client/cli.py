import socketio
import requests
import json
import sys
import time
from threading import Thread
from urllib.parse import urljoin

class ChatClient:
    def __init__(self, server_url='http://localhost', username=None, password=None):
        self.server_url = server_url
        self.username = username
        self.password = password
        self.user_id = None
        self.current_room_id = None
        self.sio = socketio.Client(
            reconnection=True,
            reconnection_delay=1,
            reconnection_delay_max=5,
            reconnection_attempts=10
        )

        self.sio.on('connect', self.on_connect)
        self.sio.on('disconnect', self.on_disconnect)
        self.sio.on('receive_message', self.on_receive_message)
        self.sio.on('user_joined', self.on_user_joined)
        self.sio.on('user_left', self.on_user_left)
        self.sio.on('error', self.on_error)
        self.sio.on('connect_response', self.on_connect_response)

    def register(self, username, password):
        try:
            response = requests.post(
                urljoin(self.server_url, '/api/users/register'),
                json={'username': username, 'password': password}
            )
            if response.status_code == 201:
                print(f"✓ Registration successful for {username}")
                return True
            elif response.status_code == 409:
                print(f"✗ User {username} already exists")
                return False
            else:
                print(f"✗ Registration failed: {response.json()}")
                return False
        except Exception as e:
            print(f"✗ Error registering: {e}")
            return False

    def login(self, username, password):
        try:
            response = requests.post(
                urljoin(self.server_url, '/api/users/login'),
                json={'username': username, 'password': password}
            )
            if response.status_code == 200:
                data = response.json()
                self.user_id = data['user']['user_id']
                self.username = username
                print(f"✓ Login successful as {username}")
                return True
            else:
                print(f"✗ Login failed: {response.json()}")
                return False
        except Exception as e:
            print(f"✗ Error logging in: {e}")
            return False

    def connect(self):
        try:
            self.sio.connect(self.server_url, auth={'user_id': self.user_id})
            time.sleep(1)
        except Exception as e:
            print(f"✗ Connection failed: {e}")
            return False
        return True

    def on_connect(self):
        print("✓ Connected to server")

    def on_disconnect(self):
        print("✗ Disconnected from server")

    def on_connect_response(self, data):
        print(f"Server: {data}")

    def on_receive_message(self, data):
        seq_num = data.get('sequence_number', '?')
        print(f"\n[Room {data['room_id']}] {data['username']}: {data['content']} (#{seq_num})")
        print("> ", end="", flush=True)

    def on_user_joined(self, data):
        print(f"\n→ {data['username']} joined room {data['room_id']}")
        print("> ", end="", flush=True)

    def on_user_left(self, data):
        print(f"\n← {data['username']} left room {data['room_id']}")
        print("> ", end="", flush=True)

    def on_error(self, data):
        print(f"\n✗ Error: {data.get('message', 'Unknown error')}")
        print("> ", end="", flush=True)

    def list_rooms(self):
        try:
            response = requests.get(urljoin(self.server_url, '/api/rooms'))
            if response.status_code == 200:
                rooms = response.json()
                if not rooms:
                    print("No rooms available")
                else:
                    print("\nAvailable rooms:")
                    for room in rooms:
                        print(f"  [{room['room_id']}] {room['room_name']} (created by user {room['created_by']})")
                return rooms
            else:
                print("✗ Failed to fetch rooms")
                return []
        except Exception as e:
            print(f"✗ Error fetching rooms: {e}")
            return []

    def create_room(self, room_name):
        try:
            response = requests.post(
                urljoin(self.server_url, '/api/rooms'),
                json={'room_name': room_name},
                cookies={'session': self._get_session_cookie()}
            )
            if response.status_code == 201:
                room = response.json()['room']
                print(f"✓ Room '{room_name}' created (ID: {room['room_id']})")
                return room
            else:
                print(f"✗ Failed to create room: {response.json()}")
                return None
        except Exception as e:
            print(f"✗ Error creating room: {e}")
            return None

    def join_room(self, room_id):
        try:
            self.sio.emit('join_room', {'room_id': room_id})
            self.current_room_id = room_id
            print(f"✓ Joined room {room_id}")
            time.sleep(0.5)
        except Exception as e:
            print(f"✗ Error joining room: {e}")

    def send_message(self, content):
        if not self.current_room_id:
            print("✗ Not in a room. Join a room first.")
            return

        try:
            self.sio.emit('send_message', {
                'room_id': self.current_room_id,
                'content': content
            })
        except Exception as e:
            print(f"✗ Error sending message: {e}")

    def get_room_history(self, room_id):
        try:
            response = requests.get(
                urljoin(self.server_url, f'/api/rooms/{room_id}/messages')
            )
            if response.status_code == 200:
                messages = response.json()
                if not messages:
                    print(f"No messages in room {room_id}")
                else:
                    print(f"\nMessage history for room {room_id}:")
                    for msg in messages:
                        print(f"  #{msg['sequence_number']} {msg['username']}: {msg['content']}")
                return messages
            else:
                print("✗ Failed to fetch history")
                return []
        except Exception as e:
            print(f"✗ Error fetching history: {e}")
            return []

    def _get_session_cookie(self):
        try:
            response = requests.get(urljoin(self.server_url, '/health'))
            return response.cookies.get('session', '')
        except:
            return ''

    def disconnect(self):
        if self.sio.connected:
            self.sio.disconnect()
            print("✓ Disconnected")


def main():
    print("Chat App CLI")
    print("=" * 50)

    server_url = input("Server URL (default: http://localhost): ").strip() or "http://localhost"

    username = input("Username: ").strip()
    if not username:
        print("Username required")
        return

    password = input("Password: ").strip()
    if not password:
        print("Password required")
        return

    client = ChatClient(server_url, username, password)

    if not client.register(username, password):
        print("Registration failed or user exists, trying to login...")

    if not client.login(username, password):
        print("Login failed")
        return

    if not client.connect():
        print("Connection failed")
        return

    print("\nCommands:")
    print("  list               - List available rooms")
    print("  create <name>      - Create a new room")
    print("  join <room_id>     - Join a room")
    print("  leave              - Leave current room")
    print("  history            - View room history")
    print("  quit               - Exit")
    print()

    try:
        while True:
            try:
                cmd = input("> ").strip()
                if not cmd:
                    continue

                parts = cmd.split(maxsplit=1)
                command = parts[0].lower()
                arg = parts[1] if len(parts) > 1 else None

                if command == 'quit':
                    break
                elif command == 'list':
                    client.list_rooms()
                elif command == 'create':
                    if arg:
                        client.create_room(arg)
                    else:
                        print("Usage: create <room_name>")
                elif command == 'join':
                    if arg and arg.isdigit():
                        client.join_room(int(arg))
                    else:
                        print("Usage: join <room_id>")
                elif command == 'leave':
                    if client.current_room_id:
                        client.sio.emit('leave_room', {'room_id': client.current_room_id})
                        client.current_room_id = None
                        print("✓ Left room")
                    else:
                        print("Not in a room")
                elif command == 'history':
                    if client.current_room_id:
                        client.get_room_history(client.current_room_id)
                    else:
                        print("Not in a room")
                else:
                    if client.current_room_id:
                        client.send_message(cmd)
                    else:
                        print("Unknown command. Join a room to send messages.")

            except KeyboardInterrupt:
                print("\nUse 'quit' to exit")
            except Exception as e:
                print(f"Error: {e}")

    finally:
        client.disconnect()


if __name__ == '__main__':
    main()
