"""OpenProcessor's OCR route: the client, the tiled page, the OCRmyPDF plugin."""

from __future__ import annotations

import io
import json
from pathlib import Path

import httpx
import pypdfium2
import pytest
from PIL import Image

from openpapers import ocr_plugin
from openpapers.clients.errors import Permanent, Waiting
from openpapers.clients.openprocessor import OpenProcessorClient, Region
from openpapers.ocr_plugin.openprocessor import Line, read_page, words_of
from openpapers.pipeline import codec
from tests.fakes.openprocessor import FakeOpenProcessor, page, running, text_of


def _client(fake: FakeOpenProcessor) -> OpenProcessorClient:
    return OpenProcessorClient("http://op", "test-key", transport=fake.transport)


def _png(image: Image.Image) -> bytes:
    out = io.BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def test_the_request_has_the_inference_key_and_the_document_thresholds() -> None:
    fake = FakeOpenProcessor()

    [found] = _client(fake).read(_png(page(800, 200, {3: (50, 20)})))

    assert found == Region(
        text=text_of(3), box=[50, 50, 362, 50, 362, 70, 50, 70], det_score=0.9, rec_score=0.99
    )
    [request] = fake.requests
    assert (request.method, request.url.path) == ("POST", "/ocr/predict")
    assert request.url.params["min_det_score"] == "0.5"
    assert request.url.params["min_rec_score"] == "0.3"
    assert request.headers["authorization"] == "Bearer test-key"


def test_the_first_call_waits_for_a_cold_model_and_the_next_ones_do_not() -> None:
    fake = FakeOpenProcessor()
    client = _client(fake)

    for _ in range(3):
        client.read(_png(page(400, 100, {})))

    assert [r.extensions["timeout"]["read"] for r in fake.requests] == [60.0, 15.0, 15.0]


@pytest.mark.parametrize(
    ("status", "error", "code"),
    [
        (503, Waiting, "openprocessor_unavailable"),
        (502, Waiting, "openprocessor_unavailable"),
        (429, Waiting, "openprocessor_unavailable"),
        (401, Permanent, "openprocessor_auth"),
        (422, Permanent, "openprocessor_refused"),
    ],
)
def test_each_refusal_is_a_typed_error(status: int, error: type[Exception], code: str) -> None:
    with pytest.raises(error) as raised:
        _client(FakeOpenProcessor(status=status)).read(_png(page(400, 100, {})))

    assert getattr(raised.value, "code", None) == code


def test_a_server_that_is_not_there_makes_the_page_wait() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no", request=request)

    client = OpenProcessorClient("http://op", "k", transport=httpx.MockTransport(refuse))

    with pytest.raises(Waiting):
        client.read(b"png")


def test_a_dense_page_is_read_in_bands_with_no_line_lost_or_read_twice() -> None:
    fake = FakeOpenProcessor()
    lines = {n: (10 + n * 16, 8) for n in range(200)}

    found = read_page(page(1200, 3300, lines), _client(fake))

    assert [line.text for line in found] == [text_of(n) for n in range(200)]
    assert len(fake.sizes) > 1
    assert all(max(size) <= 1920 for size in fake.sizes)
    assert {r.url.path for r in fake.requests} == {"/ocr/predict"}
    assert found[150].box == (50, 10 + 150 * 16, 950, 18 + 150 * 16)


def test_a_band_that_fills_the_line_limit_is_read_again_in_halves() -> None:
    fake = FakeOpenProcessor()
    lines = {n: (4 + n * 6, 3) for n in range(150)}

    found = read_page(page(1000, 920, lines), _client(fake))

    assert [line.text for line in found] == [text_of(n) for n in range(150)]


@pytest.mark.parametrize("top", [900, 925, 940, 960, 975, 995])
def test_a_line_on_a_band_edge_is_read_once_and_whole(top: int) -> None:
    found = read_page(page(800, 2000, {7: (top, 40)}), _client(FakeOpenProcessor()))

    assert [(line.text, line.box) for line in found] == [(text_of(7), (50, top, 378, top + 40))]


def test_a_wide_page_is_sent_within_the_limit_and_its_boxes_come_back_in_page_pixels() -> None:
    fake = FakeOpenProcessor()
    image = Image.new("L", (3840, 800), 255)
    image.paste(0, (200, 400, 1000, 440))

    [line] = read_page(image, _client(fake))

    assert fake.sizes == [(1920, 400)]
    assert line.box == (200, 400, 1000, 440)


def test_the_lowest_score_kept_is_the_documents_not_the_routes_default() -> None:
    fake = FakeOpenProcessor(rec_scores={1: 0.35, 2: 0.2})

    found = read_page(page(800, 300, {1: (20, 20), 2: (100, 20)}), _client(fake))

    assert [(line.text, line.score) for line in found] == [(text_of(1), 0.35)]


def test_a_line_is_split_into_words_by_their_characters() -> None:
    words = words_of(Line("ab  cdef g", (100, 10, 200, 30), 0.9))

    assert words == [("ab", (100, 10, 120, 30)), ("cdef", (140, 10, 180, 30)),
                     ("g", (190, 10, 200, 30))]  # fmt: skip


def _scan(tmp_path: Path) -> tuple[Path, Path]:
    source = tmp_path / "scan.png"
    page(1200, 1650, {4: (100, 30), 40: (1500, 30)}).save(source, dpi=(150, 150))
    return source, tmp_path / "view.ocr.pdf"


def _environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, url: str) -> None:
    monkeypatch.setenv("OPENPAPERS_STORE_DIR", str(tmp_path))
    monkeypatch.setenv("OPENPAPERS_OPENPROCESSOR_URL", url)
    monkeypatch.setenv("OPENPAPERS_OP_INFERENCE_KEY", "test-key")
    monkeypatch.setenv("PYTHONPATH", str(Path(ocr_plugin.__file__).parents[2]))


def test_ocrmypdf_runs_with_the_plugin_and_writes_the_text_and_the_scores(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source, target = _scan(tmp_path)

    with running(FakeOpenProcessor()) as url:
        _environment(monkeypatch, tmp_path, url)
        ocr_plugin.run_openprocessor_ocr(source, target, image=True, pages=1)

    pdf = pypdfium2.PdfDocument(target)
    assert pdf[0].get_textpage().get_text_range().split() == [
        "line", "004", "line", "040"
    ]  # fmt: skip
    pdf.close()
    saved = json.loads(codec.decompress((tmp_path / ocr_plugin.SIDECAR).read_bytes()))
    [first] = saved["pages"]
    assert first["n"] == 1
    assert [(line["t"], line["s"]) for line in first["lines"]] == [
        ("line 004", 0.99),
        ("line 040", 0.99),
    ]
    assert first["lines"][0]["b"] == pytest.approx([50 / 1200, 100 / 1650, 366 / 1200, 130 / 1650])


@pytest.mark.parametrize(
    ("status", "error", "code"),
    [
        (503, Waiting, "openprocessor_unavailable"),
        (403, Permanent, "openprocessor_auth"),
        (413, Permanent, "openprocessor_refused"),
    ],
)
def test_what_the_route_answers_reaches_the_caller_of_ocrmypdf(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    status: int,
    error: type[Exception],
    code: str,
) -> None:
    source, target = _scan(tmp_path)

    with running(FakeOpenProcessor(status=status)) as url:
        _environment(monkeypatch, tmp_path, url)
        with pytest.raises(error) as raised:
            ocr_plugin.run_openprocessor_ocr(source, target, image=True, pages=1)

    assert getattr(raised.value, "code", None) == code
    assert not target.exists()
    assert not (tmp_path / ocr_plugin.SIDECAR).exists()
