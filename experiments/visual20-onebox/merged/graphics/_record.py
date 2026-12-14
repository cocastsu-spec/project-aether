"""Opt-in recording of a real, cooperative Qt surface via the installed FFmpeg."""
import json
import os
from pathlib import Path
import shutil
import sysconfig
import time
import uuid

from PyQt5.QtCore import QProcess, QProcessEnvironment, QTimer, Qt


class Recorder:
    def __init__(self, surface):
        self.surface=surface
        self.encoder=None
        self.timer=QTimer(surface.window)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.frame)

    def start(self, fps=10):
        if self.encoder is not None:
            raise ValueError("Recording is already active")
        if type(fps) is not int or not 1 <= fps <= 30:
            raise ValueError("Choose a capture rate in [1, 30] fps")
        ffmpeg=shutil.which("ffmpeg")
        if not ffmpeg:
            raise RuntimeError("FFmpeg is not installed")
        dest=Path(os.environ["HOME"])/("capture-"+uuid.uuid4().hex+".mp4")
        self.dest=dest
        self.fps=fps
        self.frames=[]
        self.dropped=0
        self.error=None
        self.encoder=QProcess(self.surface.window)
        self.encoder.setProcessChannelMode(QProcess.ForwardedErrorChannel)
        # Debian links the BLAS/LAPACK SONAMEs through /etc/alternatives. The
        # offline guest mounts only /usr, therefore resolve only its read-only
        # multiarch subdirectories; never inherit arbitrary loader paths.
        multiarch=sysconfig.get_config_var("MULTIARCH")
        if multiarch:
            root=Path("/usr/lib")/multiarch
            paths=[str(root/d) for d in ("blas","lapack") if (root/d).is_dir()]
            if paths:
                env=QProcessEnvironment.systemEnvironment()
                env.insert("LD_LIBRARY_PATH",":".join(paths))
                self.encoder.setProcessEnvironment(env)
        self.encoder.start(ffmpeg, ["-hide_banner","-nostdin","-loglevel","error","-n",
            "-f","image2pipe","-framerate",str(fps),"-c:v","png","-threads","1","-i","pipe:0",
            "-an","-filter_threads","1","-vf","pad=ceil(iw/2)*2:ceil(ih/2)*2",
            "-c:v","libx264","-threads","1","-preset","ultrafast","-crf","18",
            "-pix_fmt","yuv420p","-movflags","+faststart",str(dest)])
        if not self.encoder.waitForStarted(2000):
            self.encoder.deleteLater()
            self.encoder=None
            raise RuntimeError("The FFmpeg encoder could not start")
        self.start_ns=time.monotonic_ns()
        self.utc_ns=time.time_ns()
        self.frame()
        self.timer.start(max(1, round(1000/fps)))
        return dict(box_id=self.surface.box,task=self.surface.task,started_at_ns=self.utc_ns,
                    path=str(dest),fps=fps)

    def frame(self):
        try:
            if self.encoder.state()!=QProcess.Running:
                raise RuntimeError("FFmpeg process not running")
            if self.encoder.bytesToWrite()>4*1024*1024:
                self.dropped+=1
                return
            at=time.monotonic_ns()
            png=self.surface.png()
            if self.encoder.write(png)!=len(png):
                raise RuntimeError("FFmpeg rejected a frame")
            self.frames.append(at-self.start_ns)
        except Exception as exc:
            self.error=str(exc)
            self.timer.stop()

    def stop(self):
        if self.encoder is None:
            raise ValueError("No recording is active")
        self.timer.stop()
        if not self.error:
            self.frame()
        elapsed=time.monotonic_ns()-self.start_ns
        encoder,self.encoder=self.encoder,None
        try:
            encoder.closeWriteChannel()
            if encoder.state()!=QProcess.NotRunning and not encoder.waitForFinished(6500):
                encoder.kill()
                encoder.waitForFinished(1000)
                raise RuntimeError("Encoder shutdown timeout")
            if self.error or encoder.exitCode()!=0 or not self.dest.is_file() or self.dest.stat().st_size==0:
                raise RuntimeError(self.error or "FFmpeg could not encode the surface")
            info=dict(path=str(self.dest),box_id=self.surface.box,task=self.surface.task,
                      generation=os.environ["AETHER_GENERATION"],fps=self.fps,
                      started_at_ns=self.utc_ns,elapsed_ns=elapsed,
                      frames=len(self.frames),skipped_frames=self.dropped,
                      sample_offsets_ns=self.frames,
                      encoding="H.264, sampled frames at nominal constant frame rate")
            self.dest.with_suffix(".json").write_text(json.dumps(info,indent=2)+"\n")
            return info
        finally:
            encoder.deleteLater()
