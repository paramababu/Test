"""Domain errors. Each carries a `user_message` that is safe to show in the UI
(no paths, no stack traces, no transcript content)."""

from __future__ import annotations


class ClassInsightError(Exception):
    user_message = "Something went wrong while analysing the recording."

    def __init__(self, user_message: str | None = None, *, detail: str | None = None):
        if user_message:
            self.user_message = user_message
        self.detail = detail  # for logs only - never shown to the user
        super().__init__(self.user_message)


class ValidationError(ClassInsightError):
    user_message = "The file could not be accepted."


class MediaProcessingError(ClassInsightError):
    user_message = "The recording could not be processed."


class AudioProcessingError(MediaProcessingError):
    user_message = "The audio track could not be analysed."


class TranscriptionError(ClassInsightError):
    user_message = "Speech transcription failed."


class ProviderNotConfiguredError(ClassInsightError):
    user_message = "The AI provider is not configured."


class AIProviderError(ClassInsightError):
    user_message = "The AI assessment service is unavailable right now. Please try again."


class AIResponseError(ClassInsightError):
    user_message = "The AI returned an assessment that failed validation, so no result is shown."


class ScoringError(ClassInsightError):
    user_message = "The assessment could not be scored."
