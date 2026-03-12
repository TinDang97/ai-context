"""Gemini Audio transcription adapter.

Transcribes voice call recordings into text using the Google Gemini Files API.
The returned transcript can be fed directly into the extraction pipeline.

Supported audio formats: MP3, WAV, AAC, OGG, FLAC (Gemini handles all natively).
"""
import os
import tempfile

from google import genai


class TranscriptionError(Exception):
    """Raised when audio transcription fails (upload or generation error)."""


_TRANSCRIPTION_PROMPT = (
    "Generate a verbatim transcript of this call recording. "
    "Include all spoken words."
)


async def transcribe_audio(
    audio_bytes: bytes,
    filename: str = "recording.mp3",
) -> str:
    """Transcribe audio bytes into text using the Gemini Files API.

    Args:
        audio_bytes: Raw audio file content (any Gemini-supported format).
        filename: Original filename — used as the temp file name. Determines
                  the extension passed to the Files API. Defaults to
                  "recording.mp3".

    Returns:
        Verbatim transcript string, stripped of leading/trailing whitespace.

    Raises:
        TranscriptionError: If the Files API upload or content generation fails.
    """
    client = genai.Client(api_key=os.environ.get("GOOGLE_API_KEY"))

    # Write audio bytes to a temp file — Gemini Files API requires a file path
    suffix = os.path.splitext(filename)[1] or ".mp3"
    tmp_path: str | None = None

    try:
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            tmp.write(audio_bytes)
            tmp_path = tmp.name

        try:
            audio_file = client.files.upload(file=tmp_path)
        except Exception as exc:
            raise TranscriptionError(
                f"Audio upload failed for {filename}: {exc}"
            ) from exc

        try:
            response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=[_TRANSCRIPTION_PROMPT, audio_file],
            )
        except Exception as exc:
            raise TranscriptionError(
                f"Transcription generation failed for {filename}: {exc}"
            ) from exc

        return response.text.strip()

    finally:
        if tmp_path is not None:
            os.unlink(tmp_path)
