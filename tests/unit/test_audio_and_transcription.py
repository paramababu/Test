import time

import numpy as np
import pytest

from classinsight.core.constants import AUDIO_SAMPLE_RATE as SR
from classinsight.core.exceptions import AudioProcessingError, MediaProcessingError, TranscriptionError
from classinsight.services import audio_service, transcription_service
from tests.conftest import FakeTranscriber, Seg


def tone(sec, freq=220.0, amp=0.5):
    t = np.arange(int(sec * SR)) / SR
    return (amp * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def silence(sec):
    return np.zeros(int(sec * SR), dtype=np.float32)


# ---------------------------------------------------------------- audio


def test_silence_and_pause_detection():
    x = np.concatenate([tone(3), silence(10), tone(3), silence(2), tone(2)])
    m = audio_service.analyse_audio(x)
    assert m.long_pause_count == 1
    assert m.long_pauses[0].start_s == pytest.approx(3.0, abs=0.1)
    assert m.longest_pause_s == pytest.approx(10.0, abs=0.2)
    assert m.total_silence_s == pytest.approx(12.0, abs=0.3)
    assert 0.35 < m.speech_activity_ratio < 0.5
    assert m.clarity == "good" and m.snr_db > 25


def test_noise_lowers_snr_and_clarity():
    rng = np.random.default_rng(0)
    x = tone(6, amp=0.2) + rng.normal(0, 0.05, int(6 * SR)).astype(np.float32)
    x = np.concatenate([x, rng.normal(0, 0.05, int(3 * SR)).astype(np.float32)])
    m = audio_service.analyse_audio(x)
    assert m.snr_db < 15
    assert m.clarity == "poor"
    assert m.noise_floor_dbfs > -40


def test_clipping_detected():
    m = audio_service.analyse_audio(np.clip(tone(3, amp=1.5), -1, 1))
    assert m.clipping_ratio > 0.001
    assert any("clipping" in n for n in m.notes)


def test_near_silent_recording_noted():
    m = audio_service.analyse_audio(tone(3, amp=0.0001))
    assert any("almost silent" in n for n in m.notes)


def test_digital_silence_does_not_inflate_snr():
    m = audio_service.analyse_audio(np.concatenate([tone(2), silence(5)]))
    assert m.noise_floor_dbfs == -90.0


@pytest.mark.parametrize("bad", [np.array([], dtype=np.float32), np.array([np.nan] * 1000, dtype=np.float32)])
def test_invalid_audio_rejected(bad):
    with pytest.raises(AudioProcessingError):
        audio_service.analyse_audio(bad)


def test_very_short_audio():
    m = audio_service.analyse_audio(np.zeros(10, dtype=np.float32))
    assert "too short" in m.notes[0]


def test_extract_audio_from_file(media_dir, settings):
    x = audio_service.extract_audio(str(media_dir / "class.mp4"), settings)
    assert x.dtype == np.float32 and abs(len(x) / SR - 12) < 0.3
    assert np.abs(x).max() <= 1.0


def test_extract_audio_missing_stream(media_dir, settings):
    with pytest.raises(MediaProcessingError):
        audio_service.extract_audio(str(media_dir / "noaudio.mp4"), settings)


def test_extract_audio_empty_output(monkeypatch, settings):
    class R:
        stdout = b""

    monkeypatch.setattr(audio_service, "run_tool", lambda *a, **k: R())
    with pytest.raises(AudioProcessingError, match="empty"):
        audio_service.extract_audio("x", settings)


@pytest.mark.parametrize("freq", [120, 220, 330])
def test_pitch_estimate(freq):
    assert audio_service.pitch_hz(tone(1, freq)) == pytest.approx(freq, rel=0.05)


def test_pitch_unvoiced():
    assert audio_service.pitch_hz(silence(1)) is None
    assert audio_service.pitch_hz(np.zeros(10, dtype=np.float32)) is None


# ---------------------------------------------------------------- transcription


AUDIO = tone(6)


def test_valid_transcript(settings):
    t = transcription_service.transcribe(AUDIO, 6.0, settings, provider=FakeTranscriber())
    assert t.available and t.provider == "fake-transcriber" and t.language == "en"
    assert [s.id for s in t.segments] == ["S1", "S2", "S3", "S4"]
    assert t.segments[1].start_s == 1.6 and t.word_count > 10
    assert t.limitation is None
    assert t.segment("S3").text == "Four!" and t.segment("S9") is None


def test_empty_transcript(settings):
    t = transcription_service.transcribe(AUDIO, 6.0, settings, provider=FakeTranscriber(segments=[]))
    assert not t.available and "No intelligible speech" in t.limitation


def test_provider_error(settings):
    with pytest.raises(TranscriptionError):
        transcription_service.transcribe(AUDIO, 6.0, settings, provider=FakeTranscriber(exc=RuntimeError("x")))


def test_provider_transcription_error_passthrough(settings):
    with pytest.raises(TranscriptionError, match="custom"):
        transcription_service.transcribe(
            AUDIO, 6.0, settings, provider=FakeTranscriber(exc=TranscriptionError("custom"))
        )


def test_provider_timeout(settings):
    class Slow(FakeTranscriber):
        def transcribe(self, audio, language):
            time.sleep(1.0)
            return [], "en", 1.0

    with pytest.raises(TranscriptionError, match="timed out"):
        transcription_service.transcribe(AUDIO, 6.0, settings, provider=Slow(), timeout_s=0.1)


def test_invalid_response(settings):
    class Bad(FakeTranscriber):
        def transcribe(self, audio, language):
            return "not a list", "en", 1.0

    with pytest.raises(TranscriptionError, match="invalid response"):
        transcription_service.transcribe(AUDIO, 6.0, settings, provider=Bad())


def test_timestamp_validation_drops_bad_segments(settings):
    segs = [
        Seg(0, 1, "ok one"),
        Seg(-1, 0.5, "negative"),
        Seg(2, 1, "end before start"),
        Seg(50, 51, "beyond end"),
        Seg(1.5, 2, "  "),
        Seg(2, 3, "ok two"),
        Seg(0.2, 0.4, "out of order"),
        object(),
    ]
    t = transcription_service.transcribe(AUDIO, 6.0, settings, provider=FakeTranscriber(segments=segs))
    assert [s.text for s in t.segments] == ["ok one", "ok two"]
    assert [s.id for s in t.segments] == ["S1", "S2"]
    assert "6 transcript segment(s) had invalid timestamps" in t.limitation


def test_uncertain_language_flagged(settings):
    t = transcription_service.transcribe(AUDIO, 6.0, settings, provider=FakeTranscriber(language="xx", prob=0.3))
    assert "uncertain" in t.limitation


def test_disabled_and_no_audio(settings):
    settings.transcription_provider = "none"
    assert transcription_service.transcribe(AUDIO, 6.0, settings).provider == "none"
    t = transcription_service.transcribe(np.array([], dtype=np.float32), 6.0, settings, provider=FakeTranscriber())
    assert not t.available and "No audio" in t.limitation


def test_get_transcriber(settings):
    assert isinstance(transcription_service.get_transcriber(settings), transcription_service.LocalWhisperProvider)
    settings.transcription_provider = "cloud-x"
    with pytest.raises(TranscriptionError, match="Unknown"):
        transcription_service.get_transcriber(settings)
