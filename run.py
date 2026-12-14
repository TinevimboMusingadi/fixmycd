"""Generate the new narration lines and the regenerated live scene for the FixMyDistrict videos.
Reads the Gemini key from the GEMINI_KEY environment variable (never printed). Writes outputs/."""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gem

J = json.load(open('jobs.json'))
words = lambda t: re.findall(r"[a-z0-9']+", t.lower().replace('fixmydistrict', 'fix my district'))
os.makedirs('outputs/audio', exist_ok=True)
for job in J['tts']:
    out = f"outputs/audio/{job['section']}-{job['index']}.wav"
    if os.path.exists(out):
        continue
    spoken = job['text']
    for k, v in J['pronounce'].items():
        spoken = spoken.replace(k, v)
    best = None
    for attempt in range(5):
        wav = gem.tts(spoken, J['voice'])
        heard = gem.transcribe(wav)
        want, got = words(job['text']), words(heard)
        if abs(len(got) - len(want)) <= 1 and len(set(want) - set(got)) <= 2 and got[:1] != ['say']:
            best = wav
            break
        best = best or wav
        print('redo', out, flush=True)
    open(out, 'wb').write(best)
    print('ok', out, flush=True)
os.makedirs('outputs/omni', exist_ok=True)
for job in J['omni']:
    out = f"outputs/omni/{job['id']}.mp4"
    if not os.path.exists(out):
        gem.omni_video(job['prompt'], out, images=job['refs'])
    print('ok', out, flush=True)
print('ALL-DONE')
