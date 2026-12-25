from pathlib import Path
import subprocess
from clipo.audio import transcribe_audio


def test_transcribe_audio_cpu(tmp_path):
    test_wav = tmp_path / "test_tone.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=1000:duration=2", str(test_wav)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=True
    )
    segments = transcribe_audio(test_wav, model_name="tiny")
    assert isinstance(segments, list)
    assert len(segments) > 0
    assert "start" in segments[0]
    assert "words" in segments[0]
