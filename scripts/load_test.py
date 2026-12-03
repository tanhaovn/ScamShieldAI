"""Reproducible burst tests against a disposable, single-worker real backend.

No detector mocks: files, OCR, models, URL transport and media workers run normally.
Only the test database, uploads directory and administrator seed are isolated.
"""
from __future__ import annotations

import argparse
import asyncio
import csv
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import threading
import time
import wave

import httpx
import psutil
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]


def port_available():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def stop(process):
    if process and process.poll() is None:
        if os.name == 'nt':
            subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'], capture_output=True)
        else:
            root = psutil.Process(process.pid)
            for child in root.children(recursive=True):
                child.kill()
            root.kill()
        process.wait(timeout=15)


def percentile(values, percent):
    values = sorted(values)
    if not values:
        return None
    pos = (len(values) - 1) * percent / 100
    low = int(pos)
    high = min(low + 1, len(values) - 1)
    return round(values[low] + (values[high] - values[low]) * (pos - low), 3)


class Monitor:
    def __init__(self, process, max_rss_mb):
        self.process = process
        self.max_rss_mb = max_rss_mb
        self.samples = []
        self.reason = ''
        self.done = threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def run(self):
        known = {}
        while not self.done.wait(.5):
            try:
                root = psutil.Process(self.process.pid)
                processes = [root, *root.children(recursive=True)]
                rss = cpu = 0
                for process in processes:
                    try:
                        if process.pid not in known:
                            known[process.pid] = process
                        rss += process.memory_info().rss
                        cpu += known[process.pid].cpu_percent()
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        pass
                memory = psutil.virtual_memory()
                sample = {'time': time.time(), 'rss_mb': round(rss / 2**20, 1),
                          'cpu_core_percent': cpu, 'system_cpu_percent': psutil.cpu_percent(),
                          'available_mb': round(memory.available / 2**20, 1)}
                self.samples.append(sample)
                if sample['rss_mb'] > self.max_rss_mb or sample['available_mb'] < 180:
                    self.reason = f"Resource guard: RSS={sample['rss_mb']} MiB, available={sample['available_mb']} MiB"
                    print(self.reason, flush=True)
                    stop(self.process)
                    return
            except psutil.NoSuchProcess:
                return

    def close(self):
        self.done.set()
        self.thread.join(timeout=15)


async def ready(base, process):
    async with httpx.AsyncClient(trust_env=False, timeout=2) as client:
        for _ in range(180):
            if process.poll() is not None:
                raise RuntimeError('Backend exited before ready')
            try:
                r = await client.get(base + '/health')
                if r.status_code == 200 and 'app_version' in r.json():
                    return
            except (httpx.HTTPError, ValueError):
                pass
            await asyncio.sleep(.5)
    raise RuntimeError('Backend readiness timed out')


def fixtures(directory):
    import fitz
    pdf = fitz.open()
    page = pdf.new_page()
    page.insert_text((50, 50), 'SCAM DETECTOR LOAD TEST\nMeeting at 8 AM. Never share your OTP.\nThis is a one-page synthetic test document.')
    pdf_bytes = pdf.tobytes()
    pdf.close()
    audio_path = ROOT / 'sample_test_media/vietnamese_30s/01_gia_danh_cong_an.wav'
    # A genuine six-second speech excerpt, not silence or an invalid upload.
    with wave.open(str(audio_path), 'rb') as source:
        target = io.BytesIO()
        with wave.open(target, 'wb') as output:
            output.setparams(source.getparams())
            output.writeframes(source.readframes(source.getframerate() * 6))
    samples = {
        'image': ('scam-sms.png', (ROOT / 'tests/fixtures/images/lua_dao_scam/04_sms_mao_danh_vietcombank.png').read_bytes(), 'image/png'),
        'pdf': ('synthetic.pdf', pdf_bytes, 'application/pdf'),
        'audio': ('speech-six-seconds.wav', target.getvalue(), 'audio/wav'),
        'video': ('simulation.mp4', (ROOT / 'sample_test_media/04_scam_video_call_simulation.mp4').read_bytes(), 'video/mp4'),
    }
    for kind, (name, data, _) in samples.items():
        (directory / name).write_bytes(data)
    return samples


async def wave_test(base, scenario, users, files, target, timeout, assets, monitor, admission_only=False):
    gate = asyncio.Event()
    limits = httpx.Limits(max_connections=max(120, users * 3), max_keepalive_connections=120)
    async with httpx.AsyncClient(trust_env=False, timeout=timeout, limits=limits) as client:
        async def user(index):
            await gate.wait()
            start = time.perf_counter()
            row = {'user': index, 'status': None, 'ok': False}
            try:
                if scenario == 'page':
                    responses = [await client.get(base + path) for path in ['/', *assets]]
                    response = responses[0]
                    row['bytes'] = sum(len(r.content) for r in responses)
                    row['ok'] = all(r.status_code == 200 for r in responses) and b'id="root"' in response.content
                    row['asset_statuses'] = [r.status_code for r in responses]
                elif scenario == 'text':
                    response = await client.post(base + '/check-text', json={'text': 'Tài khoản bị khóa. Gửi mã OTP ngay để xác minh và chuyển khoản 500.000 đồng.'})
                elif scenario == 'url':
                    response = await client.post(base + '/check-url', json={'url': target})
                else:
                    path = '/media-jobs' if scenario in {'audio', 'video'} else '/check-image' if scenario == 'image' else '/check-document'
                    response = await client.post(base + path, files={'file': files[scenario]})
                row['status'] = response.status_code
                if scenario != 'page':
                    try:
                        data = response.json()
                    except ValueError:
                        data = {}
                    row['ok'] = response.status_code == (202 if scenario in {'audio', 'video'} else 200) and (
                        'job_id' in data if scenario in {'audio', 'video'} else 'risk_score' in data and 'risk_level' in data)
                    if scenario == 'url':
                        page = data.get('webpage') or {}
                        row['webpage_status'] = page.get('status')
                        row['render_status'] = page.get('render_status')
                        row['assessment_status'] = (page.get('assessment') or {}).get('status')
                        row['note'] = page.get('note', '')[:300]
                        row['page_title'] = page.get('title', '')[:200]
                        row['text_excerpt'] = page.get('text', '')[:250]
                        row['gateway_interstitial'] = 'ERR_NGROK_6024' in page.get('title', '') or 'You are about to visit:' in page.get('text', '')
                        row['full_analysis'] = row['ok'] and page.get('status') == 'ok' and bool(page.get('text', '').strip()) and not row['gateway_interstitial']
                    if scenario == 'image':
                        vlm = data.get('vlm_analysis') or {}
                        row['image_model_available'] = data.get('image_model_available')
                        row['explanation_source'] = vlm.get('explanation_source')
                        row['vlm_model'] = vlm.get('model_name')
                    if response.status_code >= 400:
                        row['detail'] = str(data.get('detail', ''))[:300]
                    if row['ok'] and scenario in {'audio', 'video'}:
                        row['_job'] = data
                row['response_seconds'] = round(time.perf_counter() - start, 3)
                if '_job' in row:
                    job = row.pop('_job')
                    if admission_only:
                        row['job_status'] = 'admitted_only_not_awaited'
                        return row
                    deadline = time.monotonic() + timeout
                    while time.monotonic() < deadline and not monitor.reason:
                        poll = await client.get(base + '/media-jobs/' + job['job_id'], headers={'X-Scan-Token': job['access_token']})
                        state = poll.json()
                        if state.get('status') in {'completed', 'failed'}:
                            row['job_status'] = state['status']
                            row['job_error'] = str(state.get('error', ''))[:300]
                            row['completed_seconds'] = round(time.perf_counter() - start, 3)
                            result = state.get('result') or {}
                            row['result_present'] = 'risk_score' in result
                            break
                        await asyncio.sleep(1)
                    else:
                        row['job_status'] = 'timeout'
            except Exception as error:
                row['error'] = f'{type(error).__name__}: {str(error)[:180]}'
                row.setdefault('response_seconds', round(time.perf_counter() - start, 3))
            return row
        tasks = [asyncio.create_task(user(i)) for i in range(users)]
        start = time.perf_counter()
        gate.set()
        rows = await asyncio.gather(*tasks)
        elapsed = time.perf_counter() - start
    durations = [r['response_seconds'] for r in rows]
    completed = [r['completed_seconds'] for r in rows if r.get('job_status') == 'completed']
    summary = {'scenario': scenario, 'users': users, 'elapsed_seconds': round(elapsed, 3),
               'ok': sum(r['ok'] for r in rows), 'http_429': sum(r['status'] == 429 for r in rows),
               'http_5xx': sum((r['status'] or 0) >= 500 for r in rows),
               'transport_errors': sum('error' in r for r in rows),
               'p50_seconds': percentile(durations, 50), 'p95_seconds': percentile(durations, 95),
               'max_seconds': max(durations), 'throughput_per_second': round(users / elapsed, 3),
               'full_url_analysis': sum(bool(r.get('full_analysis')) for r in rows) if scenario == 'url' else None,
               'jobs_completed': len(completed) if scenario in {'audio', 'video'} else None,
               'jobs_failed': sum(r.get('job_status') == 'failed' for r in rows) if scenario in {'audio', 'video'} else None,
               'job_completion_p95_seconds': percentile(completed, 95), 'resource_guard': monitor.reason}
    return summary, rows


async def run(args):
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    directory = ROOT / 'output' / f'load-test-{stamp}'
    directory.mkdir(parents=True)
    sample_dir = directory / 'fixtures'
    sample_dir.mkdir()
    files = fixtures(sample_dir)
    env = os.environ.copy()
    env.update({k: v for k, v in dotenv_values(ROOT / '.env').items() if v is not None})
    original_uploads = Path(env.get('UPLOAD_DIR') or ROOT / 'uploads').resolve()
    # Match START_ONLINE defaults; avoid touching users' existing DB or uploads.
    for key, value in {'PYTHONUNBUFFERED': '1', 'KMP_DUPLICATE_LIB_OK': 'TRUE', 'OMP_NUM_THREADS': '2',
                       'MKL_NUM_THREADS': '2', 'OPENBLAS_NUM_THREADS': '2', 'HF_HUB_OFFLINE': '1',
                       'TRANSFORMERS_OFFLINE': '1', 'VLM_LOCAL_FILES_ONLY': 'true', 'USE_VLM_ANALYZER': 'true'}.items():
        env.setdefault(key, value)
    env.update({'DATABASE_URL': 'sqlite:///' + (directory / 'isolated.db').as_posix(),
                'UPLOAD_DIR': str(directory / 'uploads'), 'ADMIN_EMAIL': '', 'ADMIN_PASSWORD': '',
                'APP_ENV': 'development'})
    if args.no_gemini:
        env.update(GEMINI_API_KEY='', GOOGLE_API_KEY='')
    metadata = {'started_utc': datetime.now(timezone.utc).isoformat(), 'cpu_logical': psutil.cpu_count(),
                'ram_gb': round(psutil.virtual_memory().total / 2**30, 2),
                'initial_available_mb': round(psutil.virtual_memory().available / 2**20, 1),
                'workers': 1, 'database': 'disposable SQLite', 'authenticated': False,
                'levels': args.levels, 'request_timeout_seconds': args.timeout,
                'gemini_enabled': bool(env.get('GEMINI_API_KEY') or env.get('GOOGLE_API_KEY')),
                'vlm_enabled': env.get('USE_VLM_ANALYZER'), 'speech_backend': env.get('SPEECH_BACKEND'),
                'admission_only': args.admission_only, 'skip_baseline': args.skip_baseline,
                'url_target': args.url_target or 'own ngrok fixture',
                'method': 'Single synchronized burst, 1 request per user; page includes HTML+JS+CSS. Baseline n=1 unless explicitly skipped. Media p95 is admission latency; completion measured separately unless admission_only.',
                'scope': 'Loopback real HTTP backend, no inference mocks. Independent fresh backend per scenario. URL target is explicitly selected or an own ngrok-hosted synthetic page. The page scenario downloads assets but does not execute the frontend in a browser. No user think time/authentication/soak test.'}
    all_results = {'metadata': metadata, 'waves': [], 'resource_samples': {}, 'skipped': []}
    (directory / 'results.json').write_text(json.dumps(all_results, ensure_ascii=False, indent=2), encoding='utf-8')
    print('REPORT_DIR=' + str(directory), flush=True)
    html = (ROOT / 'frontend-react/dist/index.html').read_text(encoding='utf-8')
    assets = list(dict.fromkeys(re.findall(r'(?:src|href)="(/assets/[^\"]+)"', html)))
    port = port_available()
    base = f'http://127.0.0.1:{port}'
    tunnel = None
    tunnel_log = None
    shared_target = None
    try:
        if 'url' in args.scenarios and not args.url_target and env.get('NGROK_DOMAIN'):
            tunnel_log = (directory / 'ngrok.log').open('w', encoding='utf-8')
            tunnel = subprocess.Popen([str(ROOT / 'ngrok.exe'), 'http', base, '--url', 'https://' + env['NGROK_DOMAIN'].removeprefix('https://'),
                                       '--log', 'stdout', '--log-format', 'json'], cwd=ROOT, env=env, stdout=tunnel_log, stderr=subprocess.STDOUT)
        for scenario in args.scenarios:
            process = monitor = None
            backend_log = (directory / f'{scenario}-backend.log').open('w', encoding='utf-8')
            try:
                print(f'START {scenario}', flush=True)
                process = subprocess.Popen([sys.executable, '-u', '-m', 'uvicorn', 'backend.app.main:app', '--host', '127.0.0.1', '--port', str(port)],
                                           cwd=ROOT, env=env, stdout=backend_log, stderr=subprocess.STDOUT)
                monitor = Monitor(process, args.max_rss_mb)
                await ready(base, process)
                uploads = directory / 'uploads'
                (uploads / 'load-test-target.html').write_text('<!doctype html><html><head><title>Owned load test page</title></head><body><main><h1>Scam Detector test</h1><p>This synthetic page is hosted by the project owner for a controlled load test. It collects no passwords or payments.</p></main></body></html>', encoding='utf-8')
                target = 'https://' + env.get('NGROK_DOMAIN', '').removeprefix('https://') + '/uploads/load-test-target.html'
                if args.url_target:
                    target = args.url_target
                if scenario == 'url' and not args.url_target:
                    if not tunnel:
                        raise RuntimeError('Own ngrok target is not configured; external third-party targets are not load tested')
                    async with httpx.AsyncClient(trust_env=False, timeout=20) as client:
                        response = await client.get(target, headers={'ngrok-skip-browser-warning': '1'})
                        if (response.status_code != 200 or 'controlled load test' not in response.text) and tunnel.poll() is not None:
                            # The user's existing tunnel may already own the dev domain.
                            # Serve only a uniquely named synthetic fixture through it;
                            # never stop or load-test that existing application's API.
                            original_uploads.relative_to(ROOT)
                            original_uploads.mkdir(exist_ok=True)
                            shared_target = original_uploads / f'load-test-target-{stamp}.html'
                            shared_target.write_bytes((uploads / 'load-test-target.html').read_bytes())
                            target = 'https://' + env['NGROK_DOMAIN'].removeprefix('https://') + '/uploads/' + shared_target.name
                            response = await client.get(target, headers={'ngrok-skip-browser-warning': '1'})
                        if response.status_code != 200 or 'controlled load test' not in response.text:
                            raise RuntimeError(f'Own URL target not ready: HTTP {response.status_code}')
                for users in ([1] if not args.skip_baseline else []) + args.levels:
                    if monitor.reason or process.poll() is not None:
                        all_results['skipped'].append({'scenario': scenario, 'from_users': users, 'reason': monitor.reason or 'backend stopped'})
                        break
                    first_sample = len(monitor.samples)
                    print(f'WAVE {scenario} n={users}', flush=True)
                    summary, rows = await wave_test(base, scenario, users, files, target, args.timeout, assets, monitor, args.admission_only)
                    samples = monitor.samples[first_sample:]
                    summary.update(peak_rss_mb=max((s['rss_mb'] for s in samples), default=None),
                                   peak_cpu_core_percent=max((s['cpu_core_percent'] for s in samples), default=None),
                                   min_available_mb=min((s['available_mb'] for s in samples), default=None))
                    all_results['waves'].append({'summary': summary, 'requests': rows})
                    all_results['resource_samples'][scenario] = monitor.samples
                    (directory / 'results.json').write_text(json.dumps(all_results, ensure_ascii=False, indent=2), encoding='utf-8')
                    print(json.dumps(summary, ensure_ascii=False), flush=True)
                    if summary['transport_errors'] or monitor.reason or any(r.get('job_status') == 'timeout' for r in rows):
                        all_results['skipped'].append({'scenario': scenario, 'after_users': users, 'reason': monitor.reason or 'timeouts/transport errors; do not overlap unfinished work'})
                        break
                    await asyncio.sleep(2)
            except Exception as error:
                all_results['skipped'].append({'scenario': scenario, 'reason': f'{type(error).__name__}: {error}'})
                print(f'SCENARIO STOP {scenario}: {error}', flush=True)
            finally:
                if monitor:
                    monitor.close()
                    all_results['resource_samples'][scenario] = monitor.samples
                stop(process)
                backend_log.close()
                (directory / 'results.json').write_text(json.dumps(all_results, ensure_ascii=False, indent=2), encoding='utf-8')
                await asyncio.sleep(2)
    finally:
        stop(tunnel)
        if tunnel_log:
            tunnel_log.close()
        if shared_target:
            shared_target.unlink(missing_ok=True)
    summaries = [wave['summary'] for wave in all_results['waves']]
    if summaries:
        with (directory / 'summary.csv').open('w', newline='', encoding='utf-8-sig') as output:
            writer = csv.DictWriter(output, fieldnames=list(summaries[0]))
            writer.writeheader()
            writer.writerows(summaries)
    print('DONE ' + str(directory), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scenarios', nargs='+', default=['page', 'text', 'pdf', 'url', 'image', 'audio', 'video'],
                        choices=['page', 'text', 'pdf', 'url', 'image', 'audio', 'video'])
    parser.add_argument('--levels', nargs='+', type=int, default=[10, 25, 50, 100])
    parser.add_argument('--timeout', type=float, default=180)
    parser.add_argument('--max-rss-mb', type=float, default=2200)
    parser.add_argument('--no-gemini', action='store_true', help='Explicitly test local VLM instead of the configured Gemini provider')
    parser.add_argument('--skip-baseline', action='store_true')
    parser.add_argument('--admission-only', action='store_true', help='Measure media queue acceptance only; do not claim accepted jobs completed')
    parser.add_argument('--url-target', help='Explicit public URL target; primary page fetches remain bounded by the real two-slot inspector')
    asyncio.run(run(parser.parse_args()))
