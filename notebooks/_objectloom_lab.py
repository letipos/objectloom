"""Small, transparent experiment helpers for Objectloom notebooks 04–06."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import importlib.metadata as md
import json
import re
import shlex
import shutil
import subprocess
import sys
import time
import numpy as np
from PIL import Image, ImageOps
import matplotlib.pyplot as plt


def project_root():
    cwd = Path.cwd()
    for p in (cwd, *cwd.parents):
        if (p / 'pyproject.toml').is_file():
            return p
    raise RuntimeError('Open JupyterLab from the Objectloom repository.')


def new_run(root, label):
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    path = root / 'runs' / f'{stamp}-{label}'
    path.mkdir(parents=True, exist_ok=False)
    return path


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False), encoding='utf-8')


def digest(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def baseline_prompt(root):
    matches = sorted((root / 'runs').glob('*-001-ceramic-baseline-cloud-*/config.json'))
    if matches:
        p = matches[-1]
        cfg = json.loads(p.read_text())
        prompt = cfg.get('upsampled_prompt')
        if prompt:
            return prompt, str(p.relative_to(root))
    return ('Studio product photograph of a handcrafted speckled stoneware cup on a warm limestone pedestal. '
            'A three-quarter elevated view, matte oatmeal glaze, fine charcoal and rust speckles, '
            'visible throwing lines, a curved handle to the right, dark coffee inside. '
            'Soft morning light from the upper left, warm taupe plaster wall, realistic material texture, no text.'), 'built-in fallback caption'


def cli_help(edit=False):
    name = 'mflux-generate-flux3-edit' if edit else 'mflux-generate-flux3'
    cli = Path(sys.executable).parent / name
    if not cli.exists():
        raise RuntimeError(f'{cli} not found. Use the project kernel; run uv sync --group lab --group local.')
    r = subprocess.run([str(cli), '--help'], capture_output=True, text=True, check=True)
    return cli, r.stdout + r.stderr


def run_flux(directory, *, prompt, model, steps, seed, width, height, references=(), previews=False, prompt_source=None):
    """One subprocess per run: checkpoint load + inference + file output; no cloud calls."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    refs = [Path(p).resolve() for p in references]
    if not all(p.is_file() for p in refs):
        raise FileNotFoundError('Reference image missing')
    if width % 16 or height % 16:
        raise ValueError('Width and height must be multiples of 16')
    cli, help_text = cli_help(bool(refs))
    prompt_file = directory / 'prompt.txt'
    output = directory / 'image.png'
    prompt_file.write_text(prompt, encoding='utf-8')
    args = [str(cli), '--model', model, '--base-model', 'flux3-image-klein',
            '--prompt-file', str(prompt_file.resolve()), '--seed', str(seed), '--steps', str(steps),
            '--width', str(width), '--height', str(height), '--make-conf', '--output', str(output.resolve())]
    if refs:
        args += ['--image-paths', *map(str, refs)]
    if previews:
        args += ['--stepwise-image-output-dir', str((directory / 'previews').resolve())]
    for flag in [a for a in args[1:] if a.startswith('--')]:
        if flag not in help_text:
            raise RuntimeError(f'Installed CLI does not advertise {flag}. Inspect --help before proceeding.')
    config = dict(model=model, base_model='flux3-image-klein', steps=steps, seed=seed, width=width, height=height,
                  prompt_source=prompt_source, prompt_sha256=digest(prompt_file), previews=previews,
                  references=[dict(path=str(p), sha256=digest(p)) for p in refs],
                  mflux_version=md.version('mflux'), mlx_version=md.version('mlx'), command=args,
                  timestamp_utc=datetime.now(timezone.utc).isoformat())
    write_json(directory / 'config.json', config)
    print(shlex.join(args), flush=True)
    start = time.perf_counter()
    metrics = dict(status='failed', total_runtime_seconds=None, generation_seconds=None,
                   peak_mlx_memory_gb=None, api_cost_usd=0, previews=previews, return_code=None)
    log_path = directory / 'inference.log'
    try:
        with log_path.open('w', encoding='utf-8') as log:
            proc = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT, text=True)
            try:
                code = proc.wait()
            except BaseException:
                proc.terminate()
                try:
                    proc.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    proc.kill(); proc.wait()
                raise
        metrics['return_code'] = code
        if code != 0:
            print(log_path.read_text(errors='replace')[-2500:])
            raise RuntimeError(f'MFLUX exited with {code}; see {log_path}')
        if not output.is_file():
            raise RuntimeError(f'Expected image not found: {output}')
        with Image.open(output) as im:
            im.verify()
        with Image.open(output) as im:
            metrics['width'], metrics['height'] = im.size
        sidecar = output.with_suffix('.metadata.json')
        if not sidecar.exists():
            sidecar = Path(str(output) + '.metadata.json')
        if sidecar.exists():
            meta = json.loads(sidecar.read_text())
            metrics.update(generation_seconds=meta.get('generation_time_seconds'),
                           reported_quantize=meta.get('quantize'), reported_precision=meta.get('precision'),
                           reported_steps=meta.get('steps'), reported_seed=meta.get('seed'))
        logs = log_path.read_text(errors='replace')
        peak = re.findall(r'Peak MLX memory:\s*([\d.]+)\s*GB', logs)
        if peak:
            metrics['peak_mlx_memory_gb'] = float(peak[-1])
        metrics['download_message_seen'] = 'Downloading model from HuggingFace' in logs
        metrics['image_sha256'] = digest(output)
        metrics['status'] = 'success'
    finally:
        metrics['total_runtime_seconds'] = round(time.perf_counter() - start, 3)
        write_json(directory / 'metrics.json', metrics)
    print(json.dumps(metrics, indent=2), flush=True)
    return {'path': directory, 'image': output, **metrics}


def gallery(items, *, save=None, title=None):
    if not items:
        print('No completed images to display.'); return
    n = len(items)
    fig, axes = plt.subplots(1, n, figsize=(4.5*n, 5), squeeze=False, layout='constrained')
    for ax, (label, path) in zip(axes[0], items):
        with Image.open(path) as im:
            ax.imshow(ImageOps.exif_transpose(im).convert('RGB'))
        ax.set_title(label); ax.axis('off')
    if title:
        fig.suptitle(title, fontsize=15)
    if save:
        fig.savefig(save, dpi=160, bbox_inches='tight')
    plt.show()


def pixel_psnr(a, b):
    with Image.open(a) as im: x = np.asarray(im.convert('RGB'), dtype=np.float64) / 255
    with Image.open(b) as im: y = np.asarray(im.convert('RGB'), dtype=np.float64) / 255
    if x.shape != y.shape:
        return None
    mse = np.mean((x-y)**2)
    return float(-10*np.log10(mse)) if mse > 0 else float('inf')
