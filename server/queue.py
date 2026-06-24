import json
import logging
from kafka import KafkaProducer, KafkaConsumer
from kafka.errors import KafkaError
import threading
from datetime import datetime

logger = logging.getLogger(__name__)


class MessageQueue:
    def __init__(self, brokers, topic):
        self.brokers = brokers
        self.topic = topic
        self.producer = None
        self.consumer = None
        self.consumer_thread = None
        self.running = False

    def init_producer(self):
        try:
            self.producer = KafkaProducer(
                bootstrap_servers=self.brokers,
                value_serializer=lambda v: json.dumps(v).encode('utf-8'),
                acks='all',
                retries=3
            )
            logger.info(f"Producer initialized for brokers: {self.brokers}")
        except Exception as e:
            logger.error(f"Failed to initialize producer: {e}")
            raise

    def init_consumer(self, group_id, on_message_callback):
        try:
            self.consumer = KafkaConsumer(
                self.topic,
                bootstrap_servers=self.brokers,
                group_id=group_id,
                value_deserializer=lambda m: json.loads(m.decode('utf-8')),
                auto_offset_reset='earliest',
                enable_auto_commit=True
            )
            self.on_message_callback = on_message_callback
            logger.info(f"Consumer initialized for topic: {self.topic}, group: {group_id}")
        except Exception as e:
            logger.error(f"Failed to initialize consumer: {e}")
            raise

    def publish_message(self, room_id, user_id, username, content):
        if not self.producer:
            self.init_producer()

        message_data = {
            'room_id': room_id,
            'user_id': user_id,
            'username': username,
            'content': content,
            'timestamp': datetime.utcnow().isoformat()
        }

        try:
            future = self.producer.send(
                self.topic,
                value=message_data,
                partition=room_id % 3
            )
            record_metadata = future.get(timeout=10)
            logger.info(f"Message published to topic {self.topic}, partition {record_metadata.partition}")
            return True
        except KafkaError as e:
            logger.error(f"Failed to publish message: {e}")
            return False

    def start_consumer(self):
        self.running = True
        self.consumer_thread = threading.Thread(target=self._consume_messages, daemon=True)
        self.consumer_thread.start()
        logger.info("Consumer thread started")

    def _consume_messages(self):
        if not self.consumer:
            logger.error("Consumer not initialized")
            return

        try:
            for message in self.consumer:
                if not self.running:
                    break
                try:
                    self.on_message_callback(message.value)
                except Exception as e:
                    logger.error(f"Error processing message: {e}")
        except Exception as e:
            logger.error(f"Consumer error: {e}")
        finally:
            logger.info("Consumer stopped")

    def stop_consumer(self):
        self.running = False
        if self.consumer_thread:
            self.consumer_thread.join(timeout=5)
        if self.consumer:
            self.consumer.close()
        logger.info("Consumer shutdown complete")

    def close(self):
        if self.producer:
            self.producer.close()
        self.stop_consumer()
        logger.info("Message queue closed")
