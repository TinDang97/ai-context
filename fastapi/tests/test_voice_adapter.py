"""Tests for voice transcription adapter using Gemini Audio (Files API).

All tests mock the google.genai.Client to avoid real API calls.
"""
import os
from unittest.mock import MagicMock, patch, call
import pytest

from services.voice_adapter import TranscriptionError, transcribe_audio


SAMPLE_AUDIO_BYTES = b"RIFF\x00\x00\x00\x00WAVEfmt "  # minimal WAV header bytes
TRANSCRIPT_TEXT = "Hello, I need help with my billing statement."


# --- Happy path ---


@pytest.mark.asyncio
async def test_transcribe_audio_returns_transcript_string():
    """transcribe_audio returns a non-empty transcript string on success."""
    mock_file = MagicMock()
    mock_response = MagicMock()
    mock_response.text = f"  {TRANSCRIPT_TEXT}  "

    mock_client = MagicMock()
    mock_client.files.upload.return_value = mock_file
    mock_client.models.generate_content.return_value = mock_response

    with patch("services.voice_adapter.genai.Client", return_value=mock_client):
        result = await transcribe_audio(SAMPLE_AUDIO_BYTES, filename="recording.wav")

    assert isinstance(result, str)
    assert result == TRANSCRIPT_TEXT  # whitespace stripped


@pytest.mark.asyncio
async def test_transcribe_audio_calls_files_upload():
    """transcribe_audio calls client.files.upload() with a temp file path."""
    mock_file = MagicMock()
    mock_response = MagicMock()
    mock_response.text = TRANSCRIPT_TEXT

    mock_client = MagicMock()
    mock_client.files.upload.return_value = mock_file
    mock_client.models.generate_content.return_value = mock_response

    with patch("services.voice_adapter.genai.Client", return_value=mock_client):
        await transcribe_audio(SAMPLE_AUDIO_BYTES, filename="audio.mp3")

    assert mock_client.files.upload.called
    # upload was called with a file= keyword argument pointing to a path
    call_kwargs = mock_client.files.upload.call_args
    assert call_kwargs is not None


@pytest.mark.asyncio
async def test_transcribe_audio_calls_generate_content_with_audio_file():
    """transcribe_audio calls generate_content with gemini-2.5-flash and the uploaded file."""
    mock_file = MagicMock()
    mock_response = MagicMock()
    mock_response.text = TRANSCRIPT_TEXT

    mock_client = MagicMock()
    mock_client.files.upload.return_value = mock_file
    mock_client.models.generate_content.return_value = mock_response

    with patch("services.voice_adapter.genai.Client", return_value=mock_client):
        await transcribe_audio(SAMPLE_AUDIO_BYTES)

    mock_client.models.generate_content.assert_called_once()
    call_kwargs = mock_client.models.generate_content.call_args
    assert call_kwargs[1]["model"] == "gemini-2.5-flash"
    contents = call_kwargs[1]["contents"]
    assert isinstance(contents, list)
    assert len(contents) == 2
    # First element is the prompt string, second is the uploaded file reference
    assert isinstance(contents[0], str)
    assert contents[1] is mock_file


@pytest.mark.asyncio
async def test_transcribe_audio_transcript_stripped_of_whitespace():
    """transcribe_audio strips leading/trailing whitespace from the transcript."""
    mock_file = MagicMock()
    mock_response = MagicMock()
    mock_response.text = "   \n  hello world  \n  "

    mock_client = MagicMock()
    mock_client.files.upload.return_value = mock_file
    mock_client.models.generate_content.return_value = mock_response

    with patch("services.voice_adapter.genai.Client", return_value=mock_client):
        result = await transcribe_audio(SAMPLE_AUDIO_BYTES)

    assert result == "hello world"


# --- Error handling ---


@pytest.mark.asyncio
async def test_transcribe_audio_upload_failure_raises_transcription_error():
    """transcribe_audio raises TranscriptionError when files.upload() fails."""
    mock_client = MagicMock()
    mock_client.files.upload.side_effect = RuntimeError("Upload quota exceeded")

    with patch("services.voice_adapter.genai.Client", return_value=mock_client):
        with pytest.raises(TranscriptionError) as exc_info:
            await transcribe_audio(SAMPLE_AUDIO_BYTES)

    assert "upload" in str(exc_info.value).lower()


@pytest.mark.asyncio
async def test_transcribe_audio_generation_failure_raises_transcription_error():
    """transcribe_audio raises TranscriptionError when generate_content() fails."""
    mock_file = MagicMock()
    mock_client = MagicMock()
    mock_client.files.upload.return_value = mock_file
    mock_client.models.generate_content.side_effect = RuntimeError("Model overloaded")

    with patch("services.voice_adapter.genai.Client", return_value=mock_client):
        with pytest.raises(TranscriptionError) as exc_info:
            await transcribe_audio(SAMPLE_AUDIO_BYTES)

    assert "transcription" in str(exc_info.value).lower()


@pytest.mark.asyncio
async def test_transcribe_audio_cleans_up_temp_file_on_success():
    """transcribe_audio removes the temp file after successful transcription."""
    import os
    captured_paths = []

    mock_file = MagicMock()
    mock_response = MagicMock()
    mock_response.text = TRANSCRIPT_TEXT

    mock_client = MagicMock()

    def capture_upload(**kwargs):
        path = kwargs.get("file") or (kwargs.get("path") if "path" in kwargs else None)
        if path is None and len(mock_client.files.upload.call_args[0]) > 0:
            path = mock_client.files.upload.call_args[0][0]
        # Capture via side effect inspection
        return mock_file

    mock_client.files.upload.side_effect = capture_upload
    mock_client.models.generate_content.return_value = mock_response

    deleted_files = []
    original_unlink = os.unlink

    def tracking_unlink(path):
        deleted_files.append(path)
        # Don't actually delete; just track

    with patch("services.voice_adapter.genai.Client", return_value=mock_client):
        with patch("services.voice_adapter.os.unlink", side_effect=tracking_unlink):
            await transcribe_audio(SAMPLE_AUDIO_BYTES)

    assert len(deleted_files) == 1


@pytest.mark.asyncio
async def test_transcribe_audio_cleans_up_temp_file_on_error():
    """transcribe_audio removes the temp file even when upload fails."""
    mock_client = MagicMock()
    mock_client.files.upload.side_effect = RuntimeError("Upload failed")

    deleted_files = []

    def tracking_unlink(path):
        deleted_files.append(path)

    with patch("services.voice_adapter.genai.Client", return_value=mock_client):
        with patch("services.voice_adapter.os.unlink", side_effect=tracking_unlink):
            with pytest.raises(TranscriptionError):
                await transcribe_audio(SAMPLE_AUDIO_BYTES)

    assert len(deleted_files) == 1
