"""A per-box serial channel. Different boxes never wait for a global input lock."""
from __future__ import annotations

import hashlib
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path


def now():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')


class Session:
    def __init__(self, box, archive):
        self.box = box
        self.info = box.snapshot()
        self.archive = archive / box.id
        self.archive.mkdir(mode=0o700, parents=True, exist_ok=False)
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='aether-' + box.id[:8])
        self.worker = None
        self.recording = False
        self.pending = None
        self.history = []
        self.frame = None
        self.error = ''
        self.stats = {}
        self.tick = None
        self.op = ''

    def submit(self, op, *args):
        if self.pending is not None:
            return False
        self.op = op
        self.pending = self.executor.submit(self._execute, op, args)
        return True

    def _note(self, op, duration, error=None, image=None, video=None):
        info = self.box.snapshot()
        event = dict(at=now(), box_id=info['box_id'], owner=info['owner'],
                     task=info['task'], generation=info['generation'], backend=info['backend'],
                     action=op, status=info['state'], ms=round(duration*1000, 1))
        if error:
            event['error'] = error
        if image:
            event.update(png=image.name, sha256=hashlib.sha256(image.read_bytes()).hexdigest())
        if video:
            event.update(video)
        path = self.archive / 'actions.jsonl'
        with path.open('a', encoding='utf-8') as f:
            f.write(json.dumps(event, ensure_ascii=False) + '\n')
        return event

    def _stats(self, info):
        # Linux current RSS and cumulative CPU of the directly tracked workers only.
        ts = time.monotonic()
        cpu = rss = 0
        pids = tuple(info.get('pids', []))
        if not pids:
            self.tick = None
            return {}
        try:
            for pid in pids:
                parts = (Path('/proc') / str(int(pid)) / 'stat').read_text().rsplit(')', 1)[1].split()
                cpu += (int(parts[11]) + int(parts[12])) / os.sysconf('SC_CLK_TCK')
                rss += int(parts[21]) * os.sysconf('SC_PAGE_SIZE') / 1048576
        except (OSError, IndexError, ValueError):
            return {}
        result = dict(rss=f'{rss:.1f} MiB')
        if self.tick and self.tick[0] == pids and ts - self.tick[1] >= .2:
            result['cpu'] = f'{max(0,cpu-self.tick[2])/(ts-self.tick[1])*100:.1f}%'
        self.tick = pids, ts, cpu
        return result

    def _finalize_video(self):
        try:
            info = self.worker.stop_recording()
            src = Path(info['path'])
            home = self.box.path/'home'
            if (src.parent != home or src.suffix != '.mp4' or not src.is_file()
                    or src.is_symlink() or info['box_id'] != self.box.id
                    or str(self.box.generation) != info['generation']):
                raise RuntimeError('Không khớp định danh bản ghi.')
            digest = hashlib.sha256()
            out = self.archive/src.name
            with src.open('rb') as input_file, out.open('xb') as output:
                for chunk in iter(lambda: input_file.read(65536), b''):
                    digest.update(chunk)
                    output.write(chunk)
            # Save a relative path instead of the guest or host path.
            data = dict(info, path=out.name, sha256=digest.hexdigest())
            with out.with_suffix('.json').open('x',encoding='utf-8') as metadata:
                json.dump(data,metadata,ensure_ascii=False,indent=2)
            return dict(mp4=out.name, sha256=digest.hexdigest(), frames=info['frames'])
        finally:
            self.recording = False

    def _stop(self):
        if self.worker is not None:
            try:
                if self.box.state == 'running':
                    self.worker.close()
            finally:
                self.box.stop()
                self.worker = None
        else:
            self.box.stop()

    def _execute(self, op, args):
        started = time.monotonic()
        error = image = frame = video = None
        try:
            if op == 'start':
                from graphics import Computer
                self.box.start()
                self.worker = Computer(self.box)
                desc = self.worker.describe()
                if (desc['box_id'], desc['task'], str(desc['generation'])) != (
                        self.box.id, self.box.task, str(self.box.generation)):
                    raise RuntimeError('Không khớp định danh ứng dụng.')
            elif op == 'pause':
                self.box.pause()
            elif op == 'resume':
                self.box.resume()
            elif op == 'stop':
                try:
                    if self.recording:
                        video = self._finalize_video()
                finally:
                    self._stop()
            elif op == 'record':
                self.worker.start_recording(fps=8)
                self.recording = True
            elif op == 'finish':
                video = self._finalize_video()
            elif op == 'destroy':
                self._stop()
                self.box.destroy()
            elif op in ('click','drag','save','capture','refresh'):
                if self.box.state != 'running' or self.worker is None:
                    raise RuntimeError('Ứng dụng không chạy. Hãy khởi động lại.')
                if op == 'click':
                    self.worker.click(*args)
                elif op == 'drag':
                    self.worker.drag(*args)
                elif op == 'save':
                    # This is the known cooperative work-note fixture, not a shell.
                    x,y,w,h = self.worker.describe()['rects']['entry']
                    self.worker.click(x+w//2, y+h//2)
                    self.worker.press('Ctrl+A')
                    self.worker.type_text(args[0])
                    self.worker.press('Return')
                    if (self.box.path/'home'/'work-note.txt').read_text() != args[0] + '\n':
                        raise RuntimeError('Không xác nhận được nội dung đã lưu.')
            else:
                raise ValueError('Unknown action')
            if self.box.state == 'running' and self.worker is not None:
                frame = self.worker.screen_png()
                if (not frame.startswith(b'\x89PNG\r\n\x1a\n') or len(frame) < 24 or
                        int.from_bytes(frame[16:20], 'big') != self.box.width or
                        int.from_bytes(frame[20:24], 'big') != self.box.height):
                    raise RuntimeError('Ảnh không khớp kích thước của box.')
                if op == 'capture':
                    image = self.archive / f'g{self.box.generation}-{time.time_ns()}.png'
                    with image.open('xb') as stream:
                        stream.write(frame)
        except Exception as exc:
            error = f'{type(exc).__name__}: {exc}'
            if op == 'start':
                try:
                    self._stop()
                except Exception as cleanup:
                    error += f' · cleanup: {cleanup}'
        info = self.box.snapshot()
        if info['state'] == 'failed' and info.get('last_error'):
            error = info['last_error']
        event = self._note(op, time.monotonic()-started, error, image, video) if op != 'refresh' or error else None
        return info, frame, event, error, self._stats(info)
