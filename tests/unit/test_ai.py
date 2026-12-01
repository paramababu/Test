import json

import anthropic
import httpx2
import pytest

from classinsight.ai import provider_factory
from classinsight.ai.llm_provider import AnthropicProvider, ContentPart
from classinsight.ai.prompts import SYSTEM_PROMPT, build_user_text
from classinsight.ai.response_parser import extract_json, ground, parse_output
from classinsight.config.settings import DEFAULT_WEIGHTS
from classinsight.core.exceptions import AIProviderError, AIResponseError, ProviderNotConfiguredError
from classinsight.models.media import (
    AudioMetrics,
    EvidencePack,
    FrameSample,
    TeachingSignals,
    Transcript,
    TranscriptSegment,
    VideoMetadata,
    VisualMetrics,
)
from classinsight.services import ai_assessment_service
from tests.conftest import ALL_DIMS, FakeLLM, ai_json, dim


@pytest.fixture
def pack(tmp_path):
    import cv2
    import numpy as np

    img = tmp_path / "f.jpg"
    cv2.imwrite(str(img), np.full((90, 160, 3), 200, np.uint8))
    segs = [
        TranscriptSegment(id="S1", start_s=0.0, end_s=2.0, text="Good morning, today we learn about fractions."),
        TranscriptSegment(id="S2", start_s=12.5, end_s=14.0, text="What is half of eight?"),
        TranscriptSegment(id="S3", start_s=14.2, end_s=15.0, text="Four!", speaker_guess="other"),
    ]
    return EvidencePack(
        metadata=VideoMetadata(file_size_bytes=1, duration_s=60, has_video=True, has_audio=True, width=640, height=360),
        audio=AudioMetrics(snr_db=30, clarity="good"),
        transcript=Transcript(available=True, provider="t", language="en", segments=segs),
        frames=[FrameSample(id="F3", timestamp_s=12.5, path=str(img))],
        visual=VisualMetrics(content_on_screen_ratio=0.5),
        teaching=TeachingSignals(teacher_questions=1),
    )


# ---------------------------------------------------------------- parsing


def test_valid_structured_response():
    out = parse_output(ai_json())
    assert len(out.dimensions) == 6 and out.summary.startswith("A clear")


@pytest.mark.parametrize("wrapper", ["```json\n{}\n```", "Here is the assessment:\n{} Thanks!", "{}"])
def test_extract_json_variants(wrapper):
    assert extract_json(wrapper.replace("{}", ai_json()))["summary"]


@pytest.mark.parametrize("bad", ["", "   ", "not json at all", "{broken: json", "[1, 2, 3]", '{"a": } trailing }'])
def test_invalid_json(bad):
    with pytest.raises(AIResponseError):
        extract_json(bad)


def test_missing_fields():
    with pytest.raises(AIResponseError, match="validation") as e:
        parse_output(json.dumps({"dimensions": []}))
    assert "summary" in e.value.detail


def test_invalid_score():
    data = json.loads(ai_json())
    data["dimensions"][0]["score"] = 150
    with pytest.raises(AIResponseError):
        parse_output(json.dumps(data))


def test_assessable_without_score_and_duplicates():
    data = json.loads(ai_json())
    data["dimensions"][0]["score"] = None
    with pytest.raises(AIResponseError):
        parse_output(json.dumps(data))
    data = json.loads(ai_json())
    data["dimensions"].append(data["dimensions"][0])
    with pytest.raises(AIResponseError, match="validation"):
        parse_output(json.dumps(data))


def test_unknown_dimension_rejected():
    data = json.loads(ai_json())
    data["dimensions"][0]["dimension"] = "charisma"
    with pytest.raises(AIResponseError):
        parse_output(json.dumps(data))


# ---------------------------------------------------------------- grounding


def ev(sid, etype="transcript", quote=None, basis="observed"):
    return {
        "source_id": sid,
        "evidence_type": etype,
        "basis": basis,
        "observation": "something specific",
        "quote": quote,
        "confidence": 0.8,
    }


def output_with(evidence_by_dim):
    data = json.loads(ai_json())
    data["dimensions"] = [dim(k, 70, evidence=evidence_by_dim.get(k, [ev("S1")])) for k in ALL_DIMS]
    return parse_output(json.dumps(data))


def test_timestamps_come_from_sources_not_ai(pack):
    dims, removed = ground(
        output_with({"interaction_participation": [ev("S2", quote="half of eight"), ev("F3", "frame")]}),
        pack,
        DEFAULT_WEIGHTS,
    )
    ip = next(d for d in dims if d.dimension == "interaction_participation")
    assert [(e.source_id, e.timestamp_s) for e in ip.evidence] == [("S2", 12.5), ("F3", 12.5)]
    assert ip.evidence[0].quote_verified is True and removed == 0


def test_unsupported_claims_removed(pack):
    out = output_with(
        {"pace_flow": [ev("S99"), ev("F1", "frame"), ev("M:audio.made_up", "audio_metric"), ev("free text"), ev("S1")]}
    )
    dims, removed = ground(out, pack, DEFAULT_WEIGHTS)
    pf = next(d for d in dims if d.dimension == "pace_flow")
    assert removed == 4 and [e.source_id for e in pf.evidence] == ["S1"]
    assert any("removed" in lim for lim in pf.limitations)


def test_unverified_quote_downgraded(pack):
    dims, _ = ground(
        output_with({"explanation_clarity": [ev("S1", quote="photosynthesis is fun")]}), pack, DEFAULT_WEIGHTS
    )
    e = dims[0].evidence[0]
    assert e.quote_verified is False and e.basis == "inferred"


def test_quote_from_neighbouring_segment_accepted(pack):
    dims, _ = ground(output_with({"explanation_clarity": [ev("S2", quote="Four")]}), pack, DEFAULT_WEIGHTS)
    assert dims[0].evidence[0].quote_verified is True


def test_metric_evidence(pack):
    dims, removed = ground(
        output_with(
            {
                "audio_delivery": [
                    ev("M:audio.snr_db", "audio_metric"),
                    ev("M:teaching.teacher_questions", "teaching_signal"),
                ]
            }
        ),
        pack,
        DEFAULT_WEIGHTS,
    )
    ad = next(d for d in dims if d.dimension == "audio_delivery")
    assert removed == 0 and [e.evidence_type for e in ad.evidence] == ["audio_metric", "teaching_signal"]
    assert all(e.timestamp_s is None for e in ad.evidence)


def test_missing_evidence_withholds_score(pack):
    dims, removed = ground(output_with({"visual_support": [ev("F42", "frame")]}), pack, DEFAULT_WEIGHTS)
    vs = next(d for d in dims if d.dimension == "visual_support")
    assert not vs.assessed and vs.score is None and removed == 1
    assert any("withheld" in lim for lim in vs.limitations)
    dims, _ = ground(output_with({"visual_support": []}), pack, DEFAULT_WEIGHTS)
    assert not next(d for d in dims if d.dimension == "visual_support").assessed


def test_missing_dimension_and_not_assessable(pack):
    data = json.loads(ai_json())
    data["dimensions"] = [dim("explanation_clarity", 80), dim("visual_support", None, assessable=False, evidence=[])]
    dims, _ = ground(parse_output(json.dumps(data)), pack, DEFAULT_WEIGHTS)
    assert len(dims) == 6
    assert [d.assessed for d in dims] == [True, False, False, False, False, False]
    assert "did not return" in dims[1].limitations[0]


# ---------------------------------------------------------------- prompt


def test_prompt_contents(pack):
    text = build_user_text(pack, ["Recording is short."], max_chars=10_000)
    assert "[S2 00:12-00:14 unknown] What is half of eight?" in text
    assert "F3 at 00:12" in text and "Recording is short." in text and '"snr_db": 30.0' in text
    for rule in ["observed", "inferred", "not assessable", "appearance", "Do NOT penalise", "JSON only"]:
        assert rule.lower() in SYSTEM_PROMPT.lower()


def test_prompt_without_transcript_and_truncation(pack):
    p2 = pack.model_copy(
        update={"transcript": Transcript(available=False, provider="x", limitation="muted"), "frames": []}
    )
    text = build_user_text(p2, [], 100)
    assert "UNAVAILABLE: muted" in text and "No frames are attached" in text
    assert "truncated" in build_user_text(pack, [], max_chars=20)


# ---------------------------------------------------------------- assessment service (retry)


def test_assess_valid(pack, settings):
    llm = FakeLLM([ai_json()])
    out, dims, removed = ai_assessment_service.assess(pack, [], llm, settings)
    assert len(llm.calls) == 1 and sum(d.assessed for d in dims) == 6
    kinds = [c.kind for c in llm.calls[0]]
    assert kinds == ["text", "image", "text"]  # frame label, frame, evidence text


def test_assess_retries_once_then_succeeds(pack, settings):
    llm = FakeLLM(["not json", ai_json()])
    ai_assessment_service.assess(pack, [], llm, settings)
    assert len(llm.calls) == 2
    assert "failed validation" in llm.calls[1][-1].text


def test_assess_fails_after_retry(pack, settings):
    llm = FakeLLM(["nope", "still nope"])
    with pytest.raises(AIResponseError, match="failed validation"):
        ai_assessment_service.assess(pack, [], llm, settings)
    assert len(llm.calls) == 2


def test_assess_provider_failure_not_retried(pack, settings):
    llm = FakeLLM(exc=AIProviderError("down"))
    with pytest.raises(AIProviderError):
        ai_assessment_service.assess(pack, [], llm, settings)
    assert len(llm.calls) == 1


def test_frames_not_sent_when_disabled(pack, settings):
    settings.send_frames_to_llm = False
    llm = FakeLLM([ai_json()])
    ai_assessment_service.assess(pack, [], llm, settings)
    assert [c.kind for c in llm.calls[0]] == ["text"]


# ---------------------------------------------------------------- provider + factory


def test_provider_factory(settings, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert provider_factory.provider_status(settings)[0] is False
    assert "No AI key" in provider_factory.provider_status(settings)[1]
    settings.llm_provider = "anthropic"
    assert provider_factory.provider_status(settings) == (False, "ANTHROPIC_API_KEY is not set.")
    with pytest.raises(ProviderNotConfiguredError):
        provider_factory.get_provider(settings)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    assert provider_factory.provider_status(settings)[0] is True
    assert isinstance(provider_factory.get_provider(settings), AnthropicProvider)
    settings.llm_provider = "none"
    assert "disabled" in provider_factory.provider_status(settings)[1]
    settings.llm_provider = "other"
    assert "Unknown" in provider_factory.provider_status(settings)[1]


class Block:
    def __init__(self, text, type_="text"):
        self.text, self.type = text, type_


class Msg:
    def __init__(self, text="{}", stop="end_turn", model="claude-x"):
        self.content = [Block("", "thinking"), Block(text)]
        self.stop_reason, self.model = stop, model


class FakeStream:
    def __init__(self, msg=None, exc=None):
        self.msg, self.exc, self.kwargs = msg, exc, None

    def __call__(self, **kwargs):
        self.kwargs = kwargs
        if self.exc:
            raise self.exc
        return self

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get_final_message(self):
        return self.msg


def provider_with(settings, stream):
    client = type("C", (), {})()
    client.beta = type("B", (), {})()
    client.beta.messages = type("M", (), {"stream": stream})()
    return AnthropicProvider(settings, client=client)


def test_anthropic_provider_success(settings):
    stream = FakeStream(Msg('{"ok": 1}'))
    p = provider_with(settings, stream)
    out = p.generate_json("sys", [ContentPart("image", image_b64="AAA"), ContentPart("text", text="hi")])
    assert out == '{"ok": 1}' and p.model == "claude-x"
    k = stream.kwargs
    assert k["model"] == settings.anthropic_model and k["thinking"] == {"type": "adaptive"}
    assert k["output_config"]["format"]["type"] == "json_schema" and k["fallbacks"] == "default"
    assert k["messages"][0]["content"][0]["source"]["data"] == "AAA"


@pytest.mark.parametrize(
    "msg,err",
    [
        (Msg(stop="refusal"), AIProviderError),
        (Msg(stop="max_tokens"), AIResponseError),
        (Msg(text="  "), AIResponseError),
    ],
)
def test_anthropic_provider_bad_stops(settings, msg, err):
    with pytest.raises(err):
        provider_with(settings, FakeStream(msg)).generate_json("s", [])


REQ = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


def status_error(cls, code):
    return cls("err", response=httpx2.Response(code, request=REQ), body=None)


@pytest.mark.parametrize(
    "exc,err,match",
    [
        (anthropic.APITimeoutError(request=REQ), AIProviderError, "timed out"),
        (anthropic.APIConnectionError(request=REQ), AIProviderError, "Could not reach"),
        (status_error(anthropic.RateLimitError, 429), AIProviderError, "rate-limited"),
        (status_error(anthropic.AuthenticationError, 401), ProviderNotConfiguredError, "rejected"),
        (status_error(anthropic.InternalServerError, 500), AIProviderError, "HTTP 500"),
    ],
)
def test_anthropic_provider_errors(settings, exc, err, match):
    with pytest.raises(err, match=match):
        provider_with(settings, FakeStream(exc=exc)).generate_json("s", [])


# ---------------------------------------------------------------- Gemini provider


class FakeHTTP:
    def __init__(self, status=200, payload=None, exc=None, raw=None):
        self.status, self.payload, self.exc, self.raw = status, payload, exc, raw
        self.request = None

    def post(self, url, json=None, headers=None, timeout=None):
        self.request = {"url": url, "json": json, "headers": headers}
        if self.exc:
            raise self.exc
        resp = type("R", (), {})()
        resp.status_code, resp.text = self.status, "err"
        payload, raw = self.payload, self.raw

        def _json():
            if raw is not None:
                raise ValueError("bad")
            return payload

        resp.json = _json
        return resp


def gemini_ok(text='{"ok": 1}', finish="STOP"):
    return {
        "candidates": [
            {"content": {"parts": [{"text": "thinking...", "thought": True}, {"text": text}]}, "finishReason": finish}
        ],
        "modelVersion": "gemini-x",
    }


def test_gemini_success(settings, monkeypatch):
    from classinsight.ai.gemini_provider import GeminiProvider

    monkeypatch.setenv("GEMINI_API_KEY", "k-123")
    http = FakeHTTP(payload=gemini_ok())
    p = GeminiProvider(settings, session=http)
    out = p.generate_json("sys", [ContentPart("image", image_b64="AAA"), ContentPart("text", text="hi")])
    assert out == '{"ok": 1}' and p.model == "gemini-x"
    req = http.request
    assert req["url"].endswith(f"/models/{settings.gemini_model}:generateContent")
    assert "k-123" not in req["url"] and req["headers"]["x-goog-api-key"] == "k-123"
    assert req["json"]["contents"][0]["parts"][0]["inlineData"]["data"] == "AAA"
    assert req["json"]["generationConfig"]["responseMimeType"] == "application/json"
    assert "json schema" in req["json"]["systemInstruction"]["parts"][0]["text"].lower()


@pytest.mark.parametrize(
    "http,err,match",
    [
        (FakeHTTP(401), ProviderNotConfiguredError, "rejected"),
        (FakeHTTP(404), ProviderNotConfiguredError, "not found"),
        (FakeHTTP(429), AIProviderError, "quota"),
        (FakeHTTP(500), AIProviderError, "HTTP 500"),
        (FakeHTTP(raw="x"), AIResponseError, "unreadable"),
        (FakeHTTP(payload={"promptFeedback": {"blockReason": "SAFETY"}}), AIProviderError, "declined"),
        (FakeHTTP(payload={"candidates": []}), AIResponseError, "no answer"),
        (FakeHTTP(payload=gemini_ok(finish="SAFETY")), AIProviderError, "declined"),
        (FakeHTTP(payload=gemini_ok(finish="MAX_TOKENS")), AIResponseError, "cut off"),
        (FakeHTTP(payload=gemini_ok(text=" ")), AIResponseError, "empty"),
    ],
)
def test_gemini_errors(settings, http, err, match):
    from classinsight.ai.gemini_provider import GeminiProvider

    with pytest.raises(err, match=match):
        GeminiProvider(settings, session=http).generate_json("s", [])


def test_gemini_network_errors(settings):
    import requests

    from classinsight.ai.gemini_provider import GeminiProvider

    with pytest.raises(AIProviderError, match="timed out"):
        GeminiProvider(settings, session=FakeHTTP(exc=requests.Timeout())).generate_json("s", [])
    with pytest.raises(AIProviderError, match="reach"):
        GeminiProvider(settings, session=FakeHTTP(exc=requests.ConnectionError())).generate_json("s", [])


def test_factory_gemini(settings, monkeypatch):
    from classinsight.ai.gemini_provider import GeminiProvider

    settings.llm_provider = "gemini"
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert provider_factory.provider_status(settings) == (False, "GEMINI_API_KEY is not set.")
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    assert provider_factory.provider_status(settings) == (True, f"gemini · {settings.gemini_model}")
    assert isinstance(provider_factory.get_provider(settings), GeminiProvider)


def test_auto_provider_selection(settings, monkeypatch):
    from classinsight.ai.gemini_provider import GeminiProvider

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "g")
    assert settings.llm_provider == "auto"
    assert provider_factory.resolve_provider(settings) == "gemini"
    assert isinstance(provider_factory.get_provider(settings), GeminiProvider)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "a")
    assert provider_factory.resolve_provider(settings) == "anthropic"
    settings.llm_provider = "gemini"  # explicit choice always wins
    assert provider_factory.resolve_provider(settings) == "gemini"


# ---------------------------------------------------------------- user-supplied keys + key check


class FakeModels:
    def __init__(self, exc=None):
        self.exc = exc

    def retrieve(self, model, timeout=None):
        if self.exc:
            raise self.exc
        return type("I", (), {"display_name": "Claude Test"})()


def anthropic_with_models(settings, exc=None):
    client = type("C", (), {})()
    client.models = FakeModels(exc)
    return AnthropicProvider(settings, client=client)


def test_anthropic_verify(settings):
    assert anthropic_with_models(settings).verify() == "Claude Test"


@pytest.mark.parametrize(
    "exc,err,match",
    [
        (status_error(anthropic.AuthenticationError, 401), ProviderNotConfiguredError, "rejected"),
        (status_error(anthropic.PermissionDeniedError, 403), ProviderNotConfiguredError, "not allowed"),
        (status_error(anthropic.NotFoundError, 404), ProviderNotConfiguredError, "not available"),
        (anthropic.APIConnectionError(request=REQ), AIProviderError, "reach"),
        (status_error(anthropic.InternalServerError, 500), AIProviderError, "HTTP 500"),
    ],
)
def test_anthropic_verify_errors(settings, exc, err, match):
    with pytest.raises(err, match=match):
        anthropic_with_models(settings, exc).verify()


def test_anthropic_uses_given_key(settings, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    p = AnthropicProvider(settings, api_key="user-key")
    assert p.client.api_key == "user-key"


class FakeGet:
    def __init__(self, status=200, payload=None, exc=None):
        self.status, self.payload, self.exc, self.headers = status, payload, exc, None

    def get(self, url, headers=None, timeout=None):
        self.url, self.headers = url, headers
        if self.exc:
            raise self.exc
        resp = type("R", (), {"status_code": self.status})()
        payload = self.payload
        resp.json = (lambda: payload) if payload is not None else (lambda: (_ for _ in ()).throw(ValueError()))
        return resp


def test_gemini_verify_uses_user_key(settings, monkeypatch):
    from classinsight.ai.gemini_provider import GeminiProvider

    monkeypatch.setenv("GEMINI_API_KEY", "server-key")
    http = FakeGet(payload={"displayName": "Gemini Test"})
    assert GeminiProvider(settings, session=http, api_key="user-key").verify() == "Gemini Test"
    assert http.headers["x-goog-api-key"] == "user-key" and "user-key" not in http.url
    assert GeminiProvider(settings, session=FakeGet(payload=None)).verify() == settings.gemini_model


@pytest.mark.parametrize(
    "http,err,match",
    [
        (FakeGet(400), ProviderNotConfiguredError, "rejected"),
        (FakeGet(404), ProviderNotConfiguredError, "not found"),
        (FakeGet(503), AIProviderError, "HTTP 503"),
    ],
)
def test_gemini_verify_errors(settings, http, err, match):
    from classinsight.ai.gemini_provider import GeminiProvider

    with pytest.raises(err, match=match):
        GeminiProvider(settings, session=http, api_key="k").verify()


def test_gemini_verify_network_error(settings):
    import requests

    from classinsight.ai.gemini_provider import GeminiProvider

    with pytest.raises(AIProviderError, match="reach"):
        GeminiProvider(settings, session=FakeGet(exc=requests.ConnectionError()), api_key="k").verify()


def test_build_provider_choices(settings, monkeypatch):
    from classinsight.ai.gemini_provider import GeminiProvider

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert isinstance(provider_factory.build_provider(settings, "gemini", " k "), GeminiProvider)
    assert isinstance(provider_factory.build_provider(settings, "anthropic", "k"), AnthropicProvider)
    with pytest.raises(ProviderNotConfiguredError, match="Enter a Google Gemini API key"):
        provider_factory.build_provider(settings, "gemini", "   ")
    with pytest.raises(ProviderNotConfiguredError, match="Unknown"):
        provider_factory.build_provider(settings, "openai", "k")
    with pytest.raises(ProviderNotConfiguredError):
        provider_factory.build_provider(settings, "server", None)  # server has no key: no silent fallback
    monkeypatch.setenv("GEMINI_API_KEY", "server-key")
    assert isinstance(provider_factory.build_provider(settings, "gemini", ""), GeminiProvider)


def test_check_provider(settings, monkeypatch):
    from classinsight.ai import gemini_provider

    monkeypatch.setattr(gemini_provider.GeminiProvider, "verify", lambda self: "Gemini Test")
    assert provider_factory.check_provider(settings, "gemini", "k") == (True, "Key works · Google Gemini · Gemini Test")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert provider_factory.check_provider(settings, "anthropic", "") == (
        False,
        "Enter an Anthropic Claude API key to run the AI assessment.",
    )
