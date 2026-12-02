"""Azure Speech pronunciation practice; transient data, never saved or logged.

Microsoft REST short-audio contract:
https://learn.microsoft.com/en-us/azure/ai-services/speech-service/rest-speech-to-text-short
"""
import base64
import difflib
import io
import json
import math
import os
import re
import wave
from contextlib import contextmanager
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

import psycopg
from django.db import connections

MAX_AUDIO_BYTES = 512 * 1024
MAX_SECONDS = 15
AZURE_LOCK_ID = 725419803192001
REFERENCE = re.compile(r"^[A-Za-z][A-Za-z\s.,!?'-]{0,199}$")
REGION = re.compile(r'^[a-z0-9]{2,32}$')


class PronunciationUnavailable(Exception):
    pass


class PronunciationBusy(Exception):
    pass


class InvalidPractice(Exception):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def configured(key, region):
    return isinstance(key, str) and bool(key.strip()) and isinstance(region, str) and bool(REGION.fullmatch(region))


def validate_reference(reference):
    if not isinstance(reference, str) or len(reference) > 200:
        raise InvalidPractice
    reference = reference.strip()
    if not REFERENCE.fullmatch(reference):
        raise InvalidPractice
    return reference


def validate_wav(blob):
    if not isinstance(blob, bytes) or len(blob) > MAX_AUDIO_BYTES or len(blob) < 44:
        raise InvalidPractice
    try:
        with wave.open(io.BytesIO(blob), 'rb') as wav:
            frames = wav.getnframes()
            if (wav.getnchannels() != 1 or wav.getsampwidth() != 2 or wav.getframerate() != 16000
                    or wav.getcomptype() != 'NONE' or not 0 < frames <= 16000 * MAX_SECONDS):
                raise InvalidPractice
            if len(wav.readframes(frames)) != frames * 2:
                raise InvalidPractice
    except (wave.Error, EOFError, ValueError, OSError):
        raise InvalidPractice from None


@contextmanager
def azure_slot():
    """A dedicated connection holds one PostgreSQL advisory lock cluster-wide."""
    db = connections['default']
    if db.vendor != 'postgresql':
        raise PronunciationUnavailable
    try:
        params = db.get_connection_params().copy()
        params['connect_timeout'] = 3
        with psycopg.connect(**params, autocommit=True) as conn:
            with conn.cursor() as cursor:
                cursor.execute('SELECT pg_try_advisory_lock(%s)', (AZURE_LOCK_ID,))
                if not cursor.fetchone()[0]:
                    raise PronunciationBusy
            try:
                yield
            finally:
                # Closing the dedicated connection also releases the lock if this fails.
                with conn.cursor() as cursor:
                    cursor.execute('SELECT pg_advisory_unlock(%s)', (AZURE_LOCK_ID,))
    except (PronunciationBusy, PronunciationUnavailable):
        raise
    except psycopg.Error:
        raise PronunciationUnavailable from None


def _score(value):
    if type(value) not in (float, int) or not math.isfinite(value) or not 0 <= value <= 100:
        return None
    return round(value, 1)


def _assessment_score(item):
    assessment = item.get('PronunciationAssessment')
    nested = assessment.get('AccuracyScore') if isinstance(assessment, dict) else None
    return _score(nested if nested is not None else item.get('AccuracyScore'))


def parse_result(payload):
    if not isinstance(payload, dict):
        raise PronunciationUnavailable
    if payload.get('RecognitionStatus') != 'Success':
        return {'recognition': False, 'words': []}
    best = payload.get('NBest')
    if not isinstance(best, list) or not best or not isinstance(best[0], dict):
        raise PronunciationUnavailable
    raw_words = best[0].get('Words')
    if not isinstance(raw_words, list):
        raise PronunciationUnavailable
    words = []
    for word in raw_words[:50]:
        if not isinstance(word, dict) or not isinstance(word.get('Word'), str):
            continue
        assessment = word.get('PronunciationAssessment')
        error_type = assessment.get('ErrorType', '') if isinstance(assessment, dict) else word.get('ErrorType', '')
        if error_type not in ('None', 'Omission', 'Insertion', 'Mispronunciation'):
            error_type = ''
        phonemes = []
        raw_phonemes = word.get('Phonemes', [])
        if isinstance(raw_phonemes, list):
            for phone in raw_phonemes[:40]:
                if isinstance(phone, dict) and isinstance(phone.get('Phoneme'), str):
                    phonemes.append({'ipa': phone['Phoneme'][:20], 'score': _assessment_score(phone)})
        words.append({'word': word['Word'][:200], 'score': _assessment_score(word), 'error_type': error_type, 'phonemes': phonemes})
    if not words:
        raise PronunciationUnavailable
    return {'recognition': True, 'words': words}


def assess(reference, blob, key, region):
    reference = validate_reference(reference)
    validate_wav(blob)
    if not configured(key, region):
        raise PronunciationUnavailable
    parameters = {'ReferenceText': reference, 'GradingSystem': 'HundredMark', 'Granularity': 'Phoneme',
                  'Dimension': 'Comprehensive', 'EnableMiscue': True, 'PhonemeAlphabet': 'IPA'}
    encoded = base64.b64encode(json.dumps(parameters, ensure_ascii=True).encode()).decode('ascii')
    endpoint = f'https://{region}.stt.speech.microsoft.com/speech/recognition/conversation/cognitiveservices/v1?language=en-US&format=detailed'
    request = Request(endpoint, data=blob, method='POST', headers={
        'Ocp-Apim-Subscription-Key': key, 'Pronunciation-Assessment': encoded,
        'Content-Type': 'audio/wav; codecs=audio/pcm; samplerate=16000', 'Accept': 'application/json'})
    try:
        with azure_slot():
            opener = build_opener(ProxyHandler({}), NoRedirect())
            with opener.open(request, timeout=10) as response:
                raw = response.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            raise PronunciationUnavailable
        return parse_result(json.loads(raw.decode('utf-8')))
    except (PronunciationBusy, PronunciationUnavailable):
        raise
    except (URLError, OSError, UnicodeError, ValueError):
        raise PronunciationUnavailable from None


def gemini_configured(api_key):
    return isinstance(api_key, str) and bool(api_key.strip())


def _parse_gemini_json(raw_text):
    text = (raw_text or '').strip()
    if text.startswith('```'):
        text = re.sub(r'^```(?:json)?\s*', '', text)
        text = re.sub(r'\s*```$', '', text)
    return json.loads(text)


def assess_gemini(reference, blob, api_key, model=None):
    """Assess English pronunciation using Gemini multimodal audio input."""
    reference = validate_reference(reference)
    validate_wav(blob)
    if not gemini_configured(api_key):
        raise PronunciationUnavailable
    model_name = (model or os.environ.get('GEMINI_SPEAKING_MODEL', 'gemini-3.5-flash-lite')).strip()
    if not re.fullmatch(r'[A-Za-z0-9._-]{2,80}', model_name):
        raise PronunciationUnavailable
    endpoint = f'https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent'
    prompt = (
        'You are an encouraging English pronunciation teacher for Vietnamese students. '
        f'Listen carefully to the student audio and compare it against the target sentence: "{reference}". '
        'Return ONLY valid JSON with this exact schema: '
        '{"recognition": boolean, "overall_score": number (0-100), "transcript": string, '
        '"feedback_vi": string (1 short encouraging Vietnamese sentence), '
        '"issues_vi": [string] (list of 0-3 concrete Vietnamese mistake notes, e.g. "Thiếu âm cuối /s/ ở từ books"), '
        '"words": [{"word": string, "score": number (0-100), '
        '"error_type": "None"|"Omission"|"Insertion"|"Mispronunciation", '
        '"ipa": string (full IPA of the target word like "/bʊks/"), '
        '"wrong_part": string (exact substring of the word that was mispronounced or omitted, e.g. "s" in "books" if final s was dropped, or "" if correct or whole word wrong), '
        '"issue_vi": string (short Vietnamese note if weak, else ""), '
        '"phonemes": [{"ipa": string, "score": number (0-100)}]}]}. '
        'Keep words in the exact order of the target sentence. '
        'If the audio is silent or unintelligible, set recognition=false, overall_score=0, words=[], issues_vi=[].'
    )
    payload = {
        'contents': [{
            'parts': [
                {'text': prompt},
                {'inlineData': {'mimeType': 'audio/wav', 'data': base64.b64encode(blob).decode('ascii')}},
            ],
        }],
        'generationConfig': {
            'temperature': 0.1,
            'responseMimeType': 'application/json',
        },
    }
    request = Request(
        endpoint,
        data=json.dumps(payload, ensure_ascii=True).encode('utf-8'),
        method='POST',
        headers={
            'x-goog-api-key': api_key.strip(),
            'Content-Type': 'application/json',
            'Accept': 'application/json',
        },
    )
    try:
        opener = build_opener(ProxyHandler({}), NoRedirect())
        with opener.open(request, timeout=25) as response:
            raw = response.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            raise PronunciationUnavailable
        envelope = json.loads(raw.decode('utf-8'))
        candidates = envelope.get('candidates')
        if not isinstance(candidates, list) or not candidates:
            raise PronunciationUnavailable
        parts = candidates[0].get('content', {}).get('parts', [])
        text_out = ''.join(p.get('text', '') for p in parts if isinstance(p, dict) and isinstance(p.get('text'), str))
        parsed = _parse_gemini_json(text_out)
    except PronunciationUnavailable:
        raise
    except (URLError, OSError, UnicodeError, ValueError, KeyError, TypeError):
        raise PronunciationUnavailable from None

    if not isinstance(parsed, dict):
        raise PronunciationUnavailable
    recognition = bool(parsed.get('recognition', False))
    feedback_vi = str(parsed.get('feedback_vi') or '').strip()[:500]
    transcript = str(parsed.get('transcript') or '').strip()[:300]
    if not recognition:
        return {
            'recognition': False,
            'overall_score': 0.0,
            'transcript': transcript,
            'feedback_vi': feedback_vi or 'Chưa nghe rõ giọng đọc của em. Hãy nói to và rõ hơn nhé!',
            'words': [],
            'provider': 'gemini',
        }
    words = []
    raw_words = parsed.get('words')
    if isinstance(raw_words, list):
        for item in raw_words[:50]:
            if not isinstance(item, dict) or not isinstance(item.get('word'), str):
                continue
            error_type = item.get('error_type', 'None')
            if error_type not in ('None', 'Omission', 'Insertion', 'Mispronunciation'):
                error_type = 'None'
            phonemes = []
            raw_phones = item.get('phonemes')
            if isinstance(raw_phones, list):
                for phone in raw_phones[:20]:
                    if isinstance(phone, dict) and isinstance(phone.get('ipa'), str):
                        phonemes.append({'ipa': phone['ipa'][:20], 'score': _score(phone.get('score'))})
            words.append({
                'word': item['word'][:200],
                'score': _score(item.get('score')),
                'error_type': error_type,
                'ipa': str(item.get('ipa') or '').strip()[:80],
                'wrong_part': str(item.get('wrong_part') or '').strip()[:40],
                'issue_vi': str(item.get('issue_vi') or '').strip()[:200],
                'phonemes': phonemes,
            })
    raw_issues = parsed.get('issues_vi')
    issues_vi = [
        str(x).strip()[:200]
        for x in (raw_issues if isinstance(raw_issues, list) else [])[:5]
        if isinstance(x, str) and x.strip()
    ]
    overall = _score(parsed.get('overall_score'))
    if overall is None:
        scored = [w['score'] for w in words if w['score'] is not None]
        overall = round(sum(scored) / len(scored), 1) if scored else 0.0
    return {
        'recognition': True,
        'overall_score': overall,
        'transcript': transcript,
        'feedback_vi': feedback_vi,
        'issues_vi': issues_vi,
        'words': words,
        'provider': 'gemini',
    }


def _norm_words(text):
    return re.findall(r"[a-zA-Z']+", (text or '').lower())


def _find_wrong_part(expected_word, spoken_word):
    exp = expected_word.lower()
    spk = (spoken_word or '').lower()
    if not spk or exp == spk:
        return ''
    if exp.startswith(spk) and len(spk) >= 2:
        return expected_word[len(spk):]
    if exp.endswith(spk) and len(spk) >= 2:
        return expected_word[:len(expected_word) - len(spk)]
    return ''


def assess_transcript(reference, transcript):
    """Lightweight word-matching fallback using browser SpeechRecognition transcript."""
    reference = validate_reference(reference)
    ref_display = re.findall(r"[A-Za-z']+", reference)
    ref_norm = [w.lower() for w in ref_display]
    spoken_norm = _norm_words(transcript)
    if not spoken_norm:
        return {
            'recognition': False,
            'overall_score': 0.0,
            'transcript': '',
            'feedback_vi': 'Chưa nhận diện được giọng đọc. Em hãy nói rõ hơn vào micro nhé!',
            'issues_vi': ['Chưa nghe rõ giọng đọc'],
            'words': [],
            'provider': 'browser_stt',
        }
    matcher = difflib.SequenceMatcher(None, ref_norm, spoken_norm)
    words = []
    issues_vi = []
    matched_count = 0
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == 'equal':
            for idx in range(i1, i2):
                matched_count += 1
                words.append({'word': ref_display[idx], 'score': 95.0, 'error_type': 'None', 'ipa': '', 'wrong_part': '', 'issue_vi': '', 'phonemes': []})
        elif tag == 'replace':
            for offset, idx in enumerate(range(i1, i2)):
                spk = spoken_norm[j1 + offset] if (j1 + offset) < j2 else ''
                wrong_part = _find_wrong_part(ref_display[idx], spk)
                issue = (
                    f'Thiếu âm "{wrong_part}" ở từ "{ref_display[idx]}"'
                    if wrong_part else f'Đọc chưa chuẩn từ "{ref_display[idx]}"'
                )
                issues_vi.append(issue)
                words.append({
                    'word': ref_display[idx],
                    'score': 60.0 if wrong_part else 45.0,
                    'error_type': 'Mispronunciation',
                    'ipa': '',
                    'wrong_part': wrong_part,
                    'issue_vi': issue,
                    'phonemes': [],
                })
        elif tag == 'delete':
            for idx in range(i1, i2):
                issue = f'Bỏ sót từ "{ref_display[idx]}"'
                issues_vi.append(issue)
                words.append({
                    'word': ref_display[idx],
                    'score': 0.0,
                    'error_type': 'Omission',
                    'ipa': '',
                    'wrong_part': '',
                    'issue_vi': issue,
                    'phonemes': [],
                })
    overall = round((matched_count / len(ref_norm)) * 100, 1) if ref_norm else 0.0
    if overall >= 85:
        fb = 'Em đọc rất tốt và rõ ràng!'
    elif overall >= 60:
        fb = 'Khá tốt! Em hãy luyện đọc rõ thêm các chữ màu đỏ nhé.'
    else:
        fb = 'Em hãy đọc chậm và rõ từng từ một nhé!'
    return {
        'recognition': True,
        'overall_score': overall,
        'transcript': (transcript or '').strip()[:300],
        'feedback_vi': fb,
        'issues_vi': issues_vi[:4],
        'words': words,
        'provider': 'browser_stt',
    }
