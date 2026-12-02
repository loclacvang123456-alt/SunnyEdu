"""Natural human-like TTS generation stored directly in PostgreSQL (Asset.audio_blob)."""
import asyncio
import base64
import hashlib
import io
import json
import os
import re
import tempfile
import wave
from pathlib import Path
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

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


async def _synthesize_edge_bytes(text, voice, rate):
    import edge_tts

    with tempfile.NamedTemporaryFile(suffix='.mp3', delete=False) as tmp:
        tmp_path = Path(tmp.name)
    try:
        communicate = edge_tts.Communicate(text, voice=voice, rate=rate)
        await communicate.save(str(tmp_path))
        return tmp_path.read_bytes()
    finally:
        tmp_path.unlink(missing_ok=True)


def ensure_prompt_audio(owner, text, voice=None, rate=DEFAULT_EDGE_RATE):
    """Return a READY PROMPT_AUDIO Asset with audio bytes stored in PostgreSQL (audio_blob)."""
    clean_text = (text or '').strip()
    if not clean_text:
        raise ValueError('TTS text must not be empty.')

    api_key = os.environ.get('GEMINI_API_KEY', '').strip()

    # 1. Prefer Gemini TTS for natural human-like speech
    if api_key:
        model_name = os.environ.get('GEMINI_TTS_MODEL', DEFAULT_GEMINI_TTS_MODEL).strip()
        voice_name = (voice or os.environ.get('GEMINI_TTS_VOICE', DEFAULT_GEMINI_VOICE)).strip()
        digest = hashlib.sha256(f'gemini-tts-v1|{model_name}|{voice_name}|{clean_text}'.encode('utf-8')).hexdigest()
        object_key = f'prompt_audio/{digest}.wav'

        existing = Asset.objects.filter(
            purpose=Asset.Purpose.PROMPT_AUDIO,
            sha256=digest,
            status=Asset.Status.READY,
        ).first()
        if existing and existing.audio_blob:
            return existing

        try:
            wav_bytes = _synthesize_gemini_wav(clean_text, api_key, model=model_name, voice=voice_name)
            asset, _ = Asset.objects.update_or_create(
                object_key=object_key,
                defaults={
                    'uploaded_by': owner,
                    'purpose': Asset.Purpose.PROMPT_AUDIO,
                    'original_name': f'{digest[:12]}.wav',
                    'detected_mime': 'audio/wav',
                    'bytes': len(wav_bytes),
                    'sha256': digest,
                    'status': Asset.Status.READY,
                    'audio_blob': wav_bytes,
                },
            )
            return asset
        except (URLError, OSError, ValueError, KeyError, IndexError, TypeError):
            pass

    # 2. Fallback to edge-tts natural multilingual voice
    edge_voice = voice or DEFAULT_EDGE_VOICE
    digest = hashlib.sha256(f'edge-tts-v2|{edge_voice}|{rate}|{clean_text}'.encode('utf-8')).hexdigest()
    object_key = f'prompt_audio/{digest}.mp3'

    existing = Asset.objects.filter(
        purpose=Asset.Purpose.PROMPT_AUDIO,
        sha256=digest,
        status=Asset.Status.READY,
    ).first()
    if existing and existing.audio_blob:
        return existing

    mp3_bytes = asyncio.run(_synthesize_edge_bytes(clean_text, edge_voice, rate))
    asset, _ = Asset.objects.update_or_create(
        object_key=object_key,
        defaults={
            'uploaded_by': owner,
            'purpose': Asset.Purpose.PROMPT_AUDIO,
            'original_name': f'{digest[:12]}.mp3',
            'detected_mime': 'audio/mpeg',
            'bytes': len(mp3_bytes),
            'sha256': digest,
            'status': Asset.Status.READY,
            'audio_blob': mp3_bytes,
        },
    )
    return asset


def generate_version_audio(version, owner=None):
    """Generate & persist DB audio_blob for all passages with transcript in an ExamVersion."""
    owner = owner or version.exam.created_by
    passages = list(version.passages.select_related('audio_asset').all())
    generated = 0
    for passage in passages:
        text = (passage.transcript or '').strip()
        if not text:
            continue
        asset = passage.audio_asset if passage.audio_asset_id else None
        if asset and asset.status == Asset.Status.READY and asset.audio_blob:
            continue
        new_asset = ensure_prompt_audio(owner, text)
        if passage.audio_asset_id != new_asset.id:
            passage.audio_asset = new_asset
            passage.save(update_fields=['audio_asset', 'updated_at'])
        generated += 1
    return generated
