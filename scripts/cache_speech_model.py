"""Download local ASR weights; use --backend qwen3-onnx for Vietnamese Qwen3-ASR."""
import argparse
import os
from pathlib import Path
import tarfile
import urllib.request
from dotenv import load_dotenv

root = Path(__file__).resolve().parents[1]
load_dotenv(root / '.env')

QWEN_NAME = 'sherpa-onnx-qwen3-asr-0.6B-int8-2026-03-25'


def prepare_qwen():
    cache = root / 'models' / 'speech'
    target = cache / QWEN_NAME
    required = ['conv_frontend.onnx', 'encoder.int8.onnx', 'decoder.int8.onnx', 'tokenizer/vocab.json', 'tokenizer/merges.txt']
    if (target / '.ready').exists() and all((target / name).is_file() for name in required):
        print(f'Qwen3-ASR already prepared: {target}', flush=True)
        return
    cache.mkdir(parents=True, exist_ok=True)
    archive = cache / f'{QWEN_NAME}.tar.bz2'
    if not archive.exists():
        partial = archive.with_suffix('.part')
        url = f'https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/{QWEN_NAME}.tar.bz2'
        request = urllib.request.Request(url, headers={'User-Agent': 'ScamShield-ASR-Setup'})
        print('Downloading Qwen3-ASR INT8 from the sherpa-onnx release...', flush=True)
        with urllib.request.urlopen(request, timeout=60) as response, partial.open('wb') as output:
            total = 0
            last_report = 0
            while chunk := response.read(1024 * 1024):
                total += len(chunk)
                if total > 1500 * 1024 * 1024:
                    raise RuntimeError('Model archive exceeded size limit.')
                output.write(chunk)
                if total - last_report >= 100 * 1024 * 1024:
                    print(f'Downloaded {total // (1024 * 1024)} MB', flush=True)
                    last_report = total
        partial.replace(archive)
    print('Extracting model...', flush=True)
    # Stream once: getmembers()+extractall() would decompress this large BZip2
    # archive twice and unnecessarily prolong setup on CPU-only machines.
    with tarfile.open(archive, 'r|bz2') as package:
        unpacked = 0
        for member in package:
            unpacked += member.size
            if unpacked > 2 * 1024**3:
                raise RuntimeError('Unpacked model exceeded size limit.')
            destination = (cache / member.name).resolve()
            if not destination.is_relative_to(target.resolve()) or not (member.isfile() or member.isdir()):
                raise RuntimeError('Unexpected path or link in model archive.')
            package.extract(member, cache, filter='data')
            if member.name.endswith('.onnx'):
                print(f'Extracted {Path(member.name).name}', flush=True)
    if not all((target / name).is_file() for name in required):
        raise RuntimeError('Incomplete Qwen3-ASR model archive.')
    (target / '.ready').write_text('sherpa-onnx Qwen3-ASR INT8 2026-03-25\n', encoding='utf-8')
    print(f'Speech model ready: Qwen3-ASR-0.6B INT8 at {target}', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backend', choices=['whisper', 'qwen3-onnx'], default=os.getenv('SPEECH_BACKEND', 'whisper'))
    args = parser.parse_args()
    if args.backend == 'qwen3-onnx':
        prepare_qwen()
    else:
        from faster_whisper import WhisperModel
        WhisperModel(os.getenv('SPEECH_MODEL', 'small'), device='cpu', compute_type='int8', download_root=str(root / 'models' / 'speech'))
        print('Speech model ready: Whisper')


if __name__ == '__main__':
    main()
