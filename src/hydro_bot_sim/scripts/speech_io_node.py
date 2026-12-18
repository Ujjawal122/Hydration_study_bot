#!/usr/bin/env python3
import io
import os
import shutil
import subprocess
import threading
import wave

import requests
import rclpy
from rclpy.node import Node
from std_msgs.msg import Bool, String


GROQ_STT_URL = 'https://api.groq.com/openai/v1/audio/transcriptions'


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


class SpeechIONode(Node):
    """Handles optional microphone STT (via Groq Whisper) and TTS playback."""

    def __init__(self):
        super().__init__('speech_io_node')
        _load_dotenv()

        self.declare_parameter('groq_api_key', os.environ.get('GROQ_API_KEY', ''))
        self.declare_parameter('stt_model', 'whisper-large-v3-turbo')
        self.declare_parameter('record_seconds', 5)
        self.declare_parameter('tts_enabled', True)

        self.question_pub = self.create_publisher(String, '/hydrobot/user_question', 10)
        self.status_pub = self.create_publisher(String, '/hydrobot/speech_status', 10)

        self.answer_sub = self.create_subscription(
            String, '/hydrobot/ai_answer', self.tts_callback, 10
        )
        self.alert_sub = self.create_subscription(
            String, '/hydrobot/display_alert', self.tts_callback, 10
        )
        self.mic_sub = self.create_subscription(
            Bool, '/hydrobot/mic_trigger', self.mic_callback, 10
        )

        self._tts_lock = threading.Lock()
        self._stt_busy = False
        self._tts_backend = self._detect_tts_backend()
        self.get_logger().info(f'Speech IO Node ready (TTS backend: {self._tts_backend}).')

    def _detect_tts_backend(self) -> str:
        try:
            import pyttsx3  # noqa: F401
            return 'pyttsx3'
        except ImportError:
            pass
        for cmd in ('spd-say', 'espeak-ng', 'espeak'):
            if shutil.which(cmd):
                return cmd
        return 'none'

    def tts_callback(self, msg: String):
        if not self.get_parameter('tts_enabled').get_parameter_value().bool_value:
            return
        text = msg.data.strip()
        if not text or self._tts_backend == 'none':
            return
        threading.Thread(target=self._speak, args=(text,), daemon=True).start()

    def _speak(self, text: str):
        with self._tts_lock:
            self.status_pub.publish(String(data='SPEAKING'))
            try:
                if self._tts_backend == 'pyttsx3':
                    import pyttsx3
                    engine = pyttsx3.init()
                    engine.say(text)
                    engine.runAndWait()
                else:
                    subprocess.run(
                        [self._tts_backend, text],
                        check=False,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
            except Exception as exc:
                self.get_logger().warning(f'TTS error: {exc}')
            finally:
                self.status_pub.publish(String(data='IDLE'))

    def mic_callback(self, msg: Bool):
        if not msg.data or self._stt_busy:
            return
        self._stt_busy = True
        threading.Thread(target=self._record_and_transcribe, daemon=True).start()

    def _record_and_transcribe(self):
        try:
            try:
                import sounddevice as sd
                import numpy as np
            except ImportError:
                self.status_pub.publish(
                    String(data='STT unavailable: install sounddevice & numpy, or type in UI')
                )
                self.get_logger().warning(
                    'sounddevice/numpy not installed; use the PyQt text box or /hydrobot/user_question.'
                )
                return

            api_key = (
                self.get_parameter('groq_api_key').get_parameter_value().string_value
                or os.environ.get('GROQ_API_KEY', '')
            )
            if not api_key:
                self.status_pub.publish(String(data='STT error: GROQ_API_KEY not set'))
                return

            duration = self.get_parameter('record_seconds').get_parameter_value().integer_value
            sample_rate = 16000
            self.status_pub.publish(String(data=f'LISTENING ({duration}s)...'))

            audio = sd.rec(
                int(duration * sample_rate),
                samplerate=sample_rate,
                channels=1,
                dtype='int16',
            )
            sd.wait()

            wav_buf = io.BytesIO()
            with wave.open(wav_buf, 'wb') as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sample_rate)
                wf.writeframes(np.asarray(audio, dtype=np.int16).tobytes())
            wav_buf.seek(0)

            self.status_pub.publish(String(data='TRANSCRIBING...'))
            stt_model = self.get_parameter('stt_model').get_parameter_value().string_value
            resp = requests.post(
                GROQ_STT_URL,
                headers={'Authorization': f'Bearer {api_key}'},
                files={'file': ('question.wav', wav_buf, 'audio/wav')},
                data={'model': stt_model},
                timeout=30,
            )
            resp.raise_for_status()
            transcript = resp.json().get('text', '').strip()
            if transcript:
                self.question_pub.publish(String(data=transcript))
                self.status_pub.publish(String(data='IDLE'))
            else:
                self.status_pub.publish(String(data='No speech detected'))
        except Exception as exc:
            self.get_logger().error(f'STT error: {exc}')
            self.status_pub.publish(String(data=f'STT error: {exc}'))
        finally:
            self._stt_busy = False


def main(args=None):
    rclpy.init(args=args)
    node = SpeechIONode()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
