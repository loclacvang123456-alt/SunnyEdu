"""Text-to-speech generation with local MP3 caching via edge-tts."""
import asyncio
import hashlib
from pathlib import Path

from django.conf import settings

from .models import Asset

DEFAULT_VOICE = 'en-US-AriaNeural'
DEFAULT_RATE = '-10%'


async def _synthesize(text, target_path, voice, rate):
    import edge_tts

    communicate = edge_tts.Communicate(text, voice=voice, rate=rate)
    await communicate.save(str(target_path))


def ensure_prompt_audio(owner, text, voice=DEFAULT_VOICE, rate=DEFAULT_RATE):
    """Return a cached READY PROMPT_AUDIO Asset for the given English text."""
    clean_text = (text or '').strip()
    if not clean_text:
        raise ValueError('TTS text must not be empty.')
    digest = hashlib.sha256(f'{voice}|{rate}|{clean_text}'.encode('utf-8')).hexdigest()
    object_key = f'prompt_audio/{digest}.mp3'
    root = Path(settings.PRIVATE_MEDIA_ROOT).resolve()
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
        asyncio.run(_synthesize(clean_text, target, voice, rate))

    size = target.stat().st_size
    if existing:
        existing.object_key = object_key
        existing.bytes = size
        existing.detected_mime = 'audio/mpeg'
        existing.status = Asset.Status.READY
        existing.save(update_fields=['object_key', 'bytes', 'detected_mime', 'status', 'updated_at'])
        return existing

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
