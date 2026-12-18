#!/usr/bin/env python3
import os
import threading
import requests
import rclpy
from rclpy.node import Node
from std_msgs.msg import String


GROQ_CHAT_URL = 'https://api.groq.com/openai/v1/chat/completions'


def _load_dotenv():
    """Load GROQ_API_KEY from workspace .env if not already set in environment."""
    candidates = [
        os.path.join(os.getcwd(), '.env'),
        os.path.abspath(os.path.join(os.path.dirname(os.path.realpath(__file__)), '..', '..', '..', '.env')),
    ]
    for env_path in candidates:
        if os.path.isfile(env_path):
            with open(env_path, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith('#') or '=' not in line:
                        continue
                    key, val = line.split('=', 1)
                    key = key.strip()
                    val = val.strip().strip('"').strip("'")
                    if key and val and not os.environ.get(key):
                        os.environ[key] = val
            break


class AIStudyQANode(Node):
    """ROS 2 node that answers student study questions using the Groq Chat Completions API."""

    def __init__(self):
        super().__init__('ai_study_qa_node')
        _load_dotenv()

        self.declare_parameter('groq_api_key', os.environ.get('GROQ_API_KEY', ''))
        self.declare_parameter('model', 'openai/gpt-oss-20b')
        self.declare_parameter(
            'system_prompt',
            'You are HydroBot, a friendly desktop study companion robot. '
            'Give clear, concise, accurate answers to study questions (2-5 sentences unless asked for detail).'
        )

        self.answer_pub = self.create_publisher(String, '/hydrobot/ai_answer', 10)
        self.status_pub = self.create_publisher(String, '/hydrobot/ai_status', 10)

        self.question_sub = self.create_subscription(
            String, '/hydrobot/user_question', self.question_callback, 10
        )

        self.history = []
        self._lock = threading.Lock()
        self._busy = False

        api_key = self.get_parameter('groq_api_key').get_parameter_value().string_value
        if not api_key:
            self.get_logger().warning(
                'GROQ_API_KEY is not set! Export GROQ_API_KEY or pass -p groq_api_key:=...'
            )
        else:
            self.get_logger().info('AI Study Q&A Node ready (Groq API configured).')

    def question_callback(self, msg: String):
        question = msg.data.strip()
        if not question:
            return

        with self._lock:
            if self._busy:
                self.status_pub.publish(String(data='BUSY: Still answering previous question'))
                return
            self._busy = True

        self.status_pub.publish(String(data='THINKING'))
        self.get_logger().info(f'Question received: {question}')
        threading.Thread(target=self._query_groq, args=(question,), daemon=True).start()

    def _query_groq(self, question: str):
        api_key = (
            self.get_parameter('groq_api_key').get_parameter_value().string_value
            or os.environ.get('GROQ_API_KEY', '')
        )
        model = self.get_parameter('model').get_parameter_value().string_value
        system_prompt = self.get_parameter('system_prompt').get_parameter_value().string_value

        if not api_key:
            err = 'Missing GROQ_API_KEY. Set GROQ_API_KEY in your environment and restart.'
            self.answer_pub.publish(String(data=err))
            self.status_pub.publish(String(data='ERROR: Missing API Key'))
            with self._lock:
                self._busy = False
            return

        with self._lock:
            messages = [{'role': 'system', 'content': system_prompt}]
            messages.extend(self.history[-10:])
            messages.append({'role': 'user', 'content': question})

        try:
            resp = requests.post(
                GROQ_CHAT_URL,
                headers={
                    'Authorization': f'Bearer {api_key}',
                    'Content-Type': 'application/json',
                },
                json={
                    'model': model,
                    'messages': messages,
                    'temperature': 0.4,
                    'max_tokens': 1024,
                },
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json()
            answer = data['choices'][0]['message']['content'].strip()

            with self._lock:
                self.history.append({'role': 'user', 'content': question})
                self.history.append({'role': 'assistant', 'content': answer})
                self.history = self.history[-12:]

            self.answer_pub.publish(String(data=answer))
            self.status_pub.publish(String(data='IDLE'))
            self.get_logger().info('Groq answer published.')

        except requests.RequestException as exc:
            response = exc.response
            detail = response.text if response is not None else ''
            err = f'Groq API error: {exc} {detail}'.strip()
            self.get_logger().error(err)
            self.answer_pub.publish(String(data=err))
            self.status_pub.publish(String(data='ERROR'))
        finally:
            with self._lock:
                self._busy = False


def main(args=None):
    rclpy.init(args=args)
    node = AIStudyQANode()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
