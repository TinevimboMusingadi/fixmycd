"""Small Gemini API helpers (key read from secrets/gemini.env; never printed)."""
import base64, json, os, struct, sys, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEY = os.environ.get('GEMINI_KEY') or os.environ.get('GEMINI_API_KEY')
if not KEY: raise SystemExit('GEMINI_KEY is not set in this session')
BASE = 'https://generativelanguage.googleapis.com/v1beta/models'


def call(model, body, timeout=300):
    req = urllib.request.Request(f"{BASE}/{model}:generateContent", data=json.dumps(body).encode(),
                                 headers={'Content-Type': 'application/json', 'x-goog-api-key': KEY})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            msg = e.read().decode()[:300]
            if e.code in (429, 500, 503) and attempt < 3:
                time.sleep(5 * (attempt + 1)); continue
            raise RuntimeError(f"{model} HTTP {e.code}: {msg}")
    raise RuntimeError('unreachable')


def inline_audio(resp):
    for p in resp['candidates'][0]['content']['parts']:
        if 'inlineData' in p:
            return p['inlineData']['mimeType'], base64.b64decode(p['inlineData']['data'])
    raise RuntimeError('no audio in response: ' + json.dumps(resp)[:300])


def wav_from_pcm(pcm, rate=24000):
    return (b'RIFF' + struct.pack('<I', 36 + len(pcm)) + b'WAVEfmt ' + struct.pack('<IHHIIHH', 16, 1, 1, rate, rate * 2, 2, 16)
            + b'data' + struct.pack('<I', len(pcm)) + pcm)


def tts(text, voice, model='gemini-3.8-flash-tts'):
    resp = call(model, {'contents': [{'parts': [{'text': text}]}],
                        'generationConfig': {'responseModalities': ['AUDIO'],
                                             'speechConfig': {'voiceConfig': {'prebuiltVoiceConfig': {'voiceName': voice}}}}})
    mime, data = inline_audio(resp)
    if 'wav' in mime:
        return data
    rate = 24000
    if 'rate=' in mime:
        rate = int(mime.split('rate=')[1].split(';')[0])
    return wav_from_pcm(data, rate)


def transcribe(wav_bytes, model='gemini-3.8-flash'):
    resp = call(model, {'contents': [{'parts': [
        {'inlineData': {'mimeType': 'audio/wav', 'data': base64.b64encode(wav_bytes).decode()}},
        {'text': 'Transcribe this audio exactly. Reply with the words only.'}]}]})
    return ''.join(p.get('text', '') for p in resp['candidates'][0]['content']['parts']).strip()


def music(prompt, model='lyria-3.5'):
    mime, data = inline_audio(call(model, {'contents': [{'parts': [{'text': prompt}]}]}, timeout=600))
    return mime, data


def image(prompt, model='gemini-3-pro-image', aspect='16:9'):
    resp = call(model, {'contents': [{'parts': [{'text': prompt}]}],
                        'generationConfig': {'responseModalities': ['IMAGE'], 'imageConfig': {'aspectRatio': aspect}}}, timeout=300)
    for p in resp['candidates'][0]['content']['parts']:
        if 'inlineData' in p:
            return p['inlineData']['mimeType'], base64.b64decode(p['inlineData']['data'])
    raise RuntimeError('no image: ' + json.dumps(resp)[:300])


def omni_video(prompt, out_path, images=(), model='gemini-omni-1.2-flash', attempts=3):
    """Generate a short photorealistic video with Gemini Omni (Interactions API).
    `images` are reference image paths (e.g. a character portrait) to keep people consistent."""
    content = [{'type': 'text', 'text': prompt}]
    for p in images:
        mime = 'image/png' if p.endswith('.png') else 'image/jpeg'
        content.append({'type': 'image', 'mime_type': mime, 'data': base64.b64encode(open(p, 'rb').read()).decode()})
    body = {'model': model, 'input': content if images else prompt}
    req = urllib.request.Request('https://generativelanguage.googleapis.com/v1beta/interactions', data=json.dumps(body).encode(),
                                 headers={'Content-Type': 'application/json', 'x-goog-api-key': KEY})
    last = None
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(req, timeout=900) as r:
                d = json.load(r)
            for s in d.get('steps', []):
                for c in s.get('content') or []:
                    if c.get('type') == 'video':
                        open(out_path, 'wb').write(base64.b64decode(c['data']))
                        return out_path
            last = 'no video in response: ' + json.dumps(d)[:300]
        except urllib.error.HTTPError as e:
            last = f'HTTP {e.code}: {e.read().decode()[:300]}'
            if e.code not in (429, 500, 503):
                break
        time.sleep(8 * (attempt + 1))
    raise RuntimeError(last)
