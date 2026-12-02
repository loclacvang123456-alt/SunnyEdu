"""Natural human-like TTS generation with local caching (Gemini TTS primary, edge-tts fallback)."""
import asyncio
import base64
import hashlib
import io
import json
import os
import re
import wave
from pathlib import Path
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from django.conf import settings

from .models import Asset

DEFAULT_GEMINI_TTS_MODEL = 'gemini-3.8-flash-lite-tts'
DEFAULT_GEMINI_VOICE = 'Kore'
DEFAULT_EDGE_VOICE = 'en-US-AvaMultilingualNeural'
DEFAULT_EDGE_RATE = '+0%'


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _pcm_to_wav(pcm_bytes, sample_rate=24000, channels=1, sampwidth=2):
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as w:
        w.setnchannels(channels)
        w.setsampwidth(sampwidth)
        w.setframerate(sample_rate)
        w.writeframes(pcm_bytes)
    return buf.getvalue()


def _synthesize_gemini_wav(text, api_key, model=None, voice=None):
    model_name = (model or os.environ.get('GEMINI_TTS_MODEL', DEFAULT_GEMINI_TTS_MODEL)).strip()
    voice_name = (voice or os.environ.get('GEMINI_TTS_VOICE', DEFAULT_GEMINI_VOICE)).strip()
    if not re.fullmatch(r'[A-Za-z0-9._-]{2,80}', model_name):
        raise ValueError('Invalid Gemini TTS model name.')
    endpoint = f'https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent'
    payload = {
        'contents': [{
            'parts': [{
                'text': (
                    'Read this English sentence clearly, warmly, and naturally like a friendly '
                    f'native speaker at a comfortable pace for students:\n{text}'
                ),
            }],
        }],
        'generationConfig': {
            'responseModalities': ['AUDIO'],
            'speechConfig': {
                'voiceConfig': {
                    'prebuiltVoiceConfig': {'voiceName': voice_name},
                },
            },
        },
    }
    req = Request(
        endpoint,
        data=json.dumps(payload, ensure_ascii=True).encode('utf-8'),
        method='POST',
        headers={
            'x-goog-api-key': api_key.strip(),
            'Content-Type': 'application/json',
            'Accept': 'application/json',
        },
    )
    opener = build_opener(ProxyHandler({}), _NoRedirect())
    with opener.open(req, timeout=25) as resp:
        raw = resp.read(16 * 1024 * 1024 + 1)
    envelope = json.loads(raw.decode('utf-8'))
    part = envelope['candidates'][0]['content']['parts'][0]['inlineData']
    mime = (part.get('mimeType') or '').lower()
    audio_bytes = base64.b64decode(part['data'])
    if 'wav' in mime:
        return audio_bytes
    rate_match = re.search(r'rate=(\d+)', mime)
    rate = int(rate_match.group(1)) if rate_match else 24000
    return _pcm_to_wav(audio_bytes, sample_rate=rate)


async def _synthesize_edge(text, target_path, voice, rate):
    import edge_tts

    communicate = edge_tts.Communicate(text, voice=voice, rate=rate)
    await communicate.save(str(target_path))


def ensure_prompt_audio(owner, text, voice=None, rate=DEFAULT_EDGE_RATE):
    """Return a cached READY PROMPT_AUDIO Asset with natural human voice."""
    clean_text = (text or '').strip()
    if not clean_text:
        raise ValueError('TTS text must not be empty.')

    root = Path(settings.PRIVATE_MEDIA_ROOT).resolve()
    api_key = os.environ.get('GEMINI_API_KEY', '').strip()

    # 1. Prefer Gemini TTS for natural human-like speech
    if api_key:
        model_name = os.environ.get('GEMINI_TTS_MODEL', DEFAULT_GEMINI_TTS_MODEL).strip()
        voice_name = (voice or os.environ.get('GEMINI_TTS_VOICE', DEFAULT_GEMINI_VOICE)).strip()
        digest = hashlib.sha256(f'gemini-tts-v1|{model_name}|{voice_name}|{clean_text}'.encode('utf-8')).hexdigest()
        object_key = f'prompt_audio/{digest}.wav'
        target = (root / object_key).resolve()
        if not target.is_relative_to(root):
            raise ValueError('Invalid audio storage path.')

        existing = Asset.objects.filter(
            purpose=Asset.Purpose.PROMPT_AUDIO,
            sha256=digest,
            status=Asset.Status.READY,
        ).first()
        if existing and (root / existing.object_key).is_file():
            return existing

        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.is_file():
                wav_bytes = _synthesize_gemini_wav(clean_text, api_key, model=model_name, voice=voice_name)
                target.write_bytes(wav_bytes)
            size = target.stat().st_size
            asset, _ = Asset.objects.update_or_create(
                object_key=object_key,
                defaults={
                    'uploaded_by': owner,
                    'purpose': Asset.Purpose.PROMPT_AUDIO,
                    'original_name': f'{digest[:12]}.wav',
                    'detected_mime': 'audio/wav',
                    'bytes': size,
                    'sha256': digest,
                    'status': Asset.Status.READY,
                },
            )
            return asset
        except (URLError, OSError, ValueError, KeyError, IndexError, TypeError):
            pass

    # 2. Fallback to edge-tts natural multilingual voice
    edge_voice = voice or DEFAULT_EDGE_VOICE
    digest = hashlib.sha256(f'edge-tts-v2|{edge_voice}|{rate}|{clean_text}'.encode('utf-8')).hexdigest()
    object_key = f'prompt_audio/{digest}.mp3'
    target = (root / object_key).resolve()
    if not target.is_relative_to(root):
        raise ValueError('Invalid audio storage path.')

    existing = Asset.objects.filter(
        purpose=Asset.Purpose.PROMPT_AUDIO,
        sha256=digest,
        status=Asset.Status.READY,
    ).first()
    if existing and (root / existing.object_key).is_file():
        return existing

    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.is_file():
        asyncio.run(_synthesize_edge(clean_text, target, edge_voice, rate))

    size = target.stat().st_size
    asset, _ = Asset.objects.update_or_create(
        object_key=object_key,
        defaults={
            'uploaded_by': owner,
            'purpose': Asset.Purpose.PROMPT_AUDIO,
            'original_name': f'{digest[:12]}.mp3',
            'detected_mime': 'audio/mpeg',
            'bytes': size,
            'sha256': digest,
            'status': Asset.Status.READY,
        },
    )
    return asset
