"""IP-Adapter in generate_image and img2img, against a mocked InvokeAI."""

import httpx
import pytest

from test_controlnet import GOOD as CONTROL, MODELS, PNG, TOOLS, call, link, server, text_of, _model  # noqa: F401

REFERENCE = {"model_key": "face", "image": "ref.png"}
LINE = "IP-Adapter: Name face (key face, base sdxl)"


@pytest.fixture(autouse=True)
def adapters(monkeypatch):
    for model in (_model("face", "sdxl", "ip_adapter"), _model("plus", "sdxl", "ip_adapter"),
                  _model("face15", "sd-1", "ip_adapter"), _model("xl2", "sd-2", "main")):
        monkeypatch.setitem(MODELS, model["key"], model)


@pytest.mark.parametrize("tool", sorted(TOOLS))
@pytest.mark.parametrize("ip_adapters", [None, []])
def test_no_ip_adapter_adds_no_node_and_no_text(server, tool, ip_adapters):
    mod, backend, _ = server
    result = call(mod, tool, {**TOOLS[tool], "ip_adapters": ip_adapters})
    assert not result.is_error, text_of(result)
    assert not {"ip_adapter_collect", "ip_adapter_0"} & set(backend.graphs[0]["nodes"])
    assert "ip_adapter" not in {edge["destination"]["field"] for edge in backend.graphs[0]["edges"]}
    assert "IP-Adapter" not in text_of(result)


@pytest.mark.parametrize("tool", sorted(TOOLS))
def test_one_ip_adapter_with_defaults(server, tool):
    mod, backend, _ = server
    result = call(mod, tool, {**TOOLS[tool], "ip_adapters": [REFERENCE]})
    assert not result.is_error, text_of(result)
    graph = backend.graphs[0]
    assert graph["nodes"]["ip_adapter_0"] == {
        "type": "ip_adapter", "id": "ip_adapter_0", "image": {"image_name": "ref.png"},
        "ip_adapter_model": MODELS["face"], "clip_vision_model": "ViT-H", "method": "full", "weight": 1.0,
        "begin_step_percent": 0.0, "end_step_percent": 1.0, "is_intermediate": True,
    }
    assert link("ip_adapter_0", "ip_adapter", "ip_adapter_collect", "item") in graph["edges"]
    assert link("ip_adapter_collect", "collection", "denoise", "ip_adapter") in graph["edges"]
    assert LINE in text_of(result)
    assert backend.uploads == 0


@pytest.mark.parametrize("tool", sorted(TOOLS))
def test_several_adapters_with_controlnet_upload_each_file_once(server, tool):
    mod, backend, tmp_path = server
    face = tmp_path / "uploads" / "face.png"
    face.write_bytes(PNG)
    result = call(mod, tool, {
        **TOOLS[tool],
        "controlnets": [{"model_key": "depth", "image": str(face), "preprocess": "depth"}],
        "ip_adapters": [
            {"model_key": "face", "image": str(face), "weight": 0.6, "begin": 0.1, "end": 0.8},
            {"model_key": "plus", "image": "other.png"},
        ],
    })
    assert not result.is_error, text_of(result)
    nodes = backend.graphs[0]["nodes"]
    assert backend.uploads == 1
    assert nodes["ip_adapter_0"]["image"] == nodes["control_preprocess_0"]["image"]
    assert (nodes["ip_adapter_0"]["weight"], nodes["ip_adapter_0"]["begin_step_percent"],
            nodes["ip_adapter_0"]["end_step_percent"]) == (0.6, 0.1, 0.8)
    assert nodes["ip_adapter_1"]["image"] == {"image_name": "other.png"}
    assert "ControlNet: Name depth" in text_of(result) and LINE in text_of(result)


def test_default_main_model_is_checked_and_used(server):
    mod, backend, _ = server
    result = call(mod, "generate_image", {"prompt": "egg", "ip_adapters": [REFERENCE]})
    assert not result.is_error, text_of(result)
    assert backend.graphs[0]["nodes"]["model_loader"]["model"]["key"] == "xl"


@pytest.mark.parametrize("tool", sorted(TOOLS))
@pytest.mark.parametrize("ip_adapters, model_key, message", [
    ([{**REFERENCE, "model_key": "nothing"}], "xl", "not found"),
    ([{**REFERENCE, "model_key": "pose"}], "xl", "not ip_adapter"),
    ([{**REFERENCE, "model_key": "face15"}], "xl", "is for sd-1"),
    ([REFERENCE], "sd1", "is for sdxl"),
    ([REFERENCE], "xl2", "needs an sd-1 or sdxl"),
    ([REFERENCE], "flux", "needs an sd-1 or sdxl"),
    ([{**REFERENCE, "begin": 0.5, "end": 0.5}], "xl", "must be lower than end"),
    ([REFERENCE] * 4, "xl", "at most 3"),
    ([{**REFERENCE, "weight": 2.5}], "xl", "less than or equal to 2"),
    ([{**REFERENCE, "method": "style"}], "xl", "method"),
    ([REFERENCE, {**REFERENCE, "image": "/etc/outside.png"}], "xl", "outside the allowed upload"),
])
def test_rejected_before_anything_reaches_invokeai(server, tool, ip_adapters, model_key, message):
    mod, backend, tmp_path = server
    source = tmp_path / "uploads" / "src.png"
    source.write_bytes(PNG)
    arguments = {**TOOLS[tool], "model_key": model_key, "ip_adapters": ip_adapters}
    if tool == "img2img":
        arguments["image_path"] = str(source)  # a real file: it must not be uploaded either
    result = call(mod, tool, arguments)
    assert result.is_error and message in text_of(result), text_of(result)
    assert backend.uploads == 0 and backend.graphs == []


def test_a_bad_adapter_stops_the_upload_of_a_good_controlnet_picture(server):
    mod, backend, tmp_path = server
    source = tmp_path / "uploads" / "src.png"
    source.write_bytes(PNG)
    result = call(mod, "generate_image", {
        **TOOLS["generate_image"], "controlnets": [{**CONTROL, "image": str(source)}],
        "ip_adapters": [{**REFERENCE, "model_key": "face15"}],
    })
    assert result.is_error and backend.uploads == 0 and backend.graphs == []


@pytest.mark.parametrize("tool", sorted(TOOLS))
def test_pending_repeat_and_later_result_name_the_adapter(server, tool):
    mod, backend, _ = server
    arguments = {**TOOLS[tool], "ip_adapters": [REFERENCE], "idempotency_key": "one"}
    backend.pending = True
    assert LINE in text_of(call(mod, tool, arguments))
    backend.pending = False
    assert LINE in text_of(call(mod, tool, arguments))  # the repeat queues nothing
    assert LINE in text_of(call(mod, "get_generation_result", {"batch_id": "batch-1"}))
    assert len(backend.graphs) == 1


def test_list_models_takes_the_ip_adapter_type(server, monkeypatch):
    mod = server[0]
    asked = []

    def handler(request):
        asked.append(request.url.params.get("model_type"))
        return httpx.Response(200, json={"models": [MODELS["face"]]})

    monkeypatch.setattr(mod, "get_client", lambda: httpx.AsyncClient(
        base_url="http://invoke.test", transport=httpx.MockTransport(handler)))
    result = call(mod, "list_models", {"model_type": "ip_adapter"})
    assert not result.is_error, text_of(result)
    assert asked == ["ip_adapter"] and "Name face (key: face, base: sdxl)" in text_of(result)
