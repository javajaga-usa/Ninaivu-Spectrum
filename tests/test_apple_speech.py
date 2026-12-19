"""Apple's on-device speech for voice stories and spoken searches.

With it, nothing needs downloading: stories are written down by macOS's own
transcriber, and words an older model wrote are written down again."""
from __future__ import annotations

from ninaivu.runtime import speech, transcriber


def test_apple_speech_makes_stories_ready_without_a_model(monkeypatch):
    monkeypatch.setattr(speech, "apple_ready", lambda: True)
    assert transcriber.ready() is None


def test_apple_words_outrank_every_downloaded_model():
    assert all(speech.APPLE_VERSION > speech.version_of(model) for model in speech.MODELS)


def test_apples_words_come_in_the_hosts_shape(monkeypatch, tmp_path):
    from ninaivu.runtime import apple

    monkeypatch.setattr(apple, "listen", lambda path: {
        "text": "Hello Amma.", "segments": [{"start": 0, "end": 1.2, "text": "Hello Amma."}]})
    sound = tmp_path / "story.wav"
    import wave
    with wave.open(str(sound), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(16000)
        out.writeframes(b"\0\0" * 16000)
    from ninaivu.media import media
    heard = speech.apple_transcribe(sound, media.FFMPEG)
    assert heard["text"] == "Hello Amma."
    assert heard["language"] == "en"
    assert heard["model"] == speech.APPLE_MODEL
    assert heard["segments"][0]["end"] == 1.2
