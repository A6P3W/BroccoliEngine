from __future__ import annotations

import json
from collections.abc import Callable

import httpx
import pytest

from broccoli_control.client import ControlClient
from broccoli_control.config import ControlConfig
from broccoli_control.errors import (
  EngineApiError,
  EngineTimeout,
  EngineUnavailable,
  InvalidEngineResponse,
  OperationWaitTimeout,
)

STATE_DATA = {
  "sceneName": "LevelStarter",
  "fps": 59.5,
  "simulating": False,
  "worldAvailable": True,
  "actorCount": 12,
}
ACTOR_DATA = {
  "actorId": 42,
  "instanceName": "AForceFieldActor_1",
  "className": "AForceFieldActor",
  "transform": {
    "location": {"x": 100.0, "y": 200.0, "z": 0.0},
    "rotation": {"pitch": 0.0, "yaw": 0.0, "roll": 45.0},
    "scale": {"x": 1.0, "y": 1.0, "z": 1.0},
  },
}


def run_request(Handler: Callable[[httpx.Request], httpx.Response]):
  Client = ControlClient(ControlConfig(), Transport=httpx.MockTransport(Handler))
  try:
    return Client.get_state()
  finally:
    Client.close()


def json_response(Status: int, Body: object) -> httpx.Response:
  return httpx.Response(
    Status,
    json=Body,
    headers={"Content-Type": "application/json; charset=utf-8"},
  )


OPERATION_DATA = {
  "operationId": "17",
  "kind": "step",
  "status": "completed",
  "requestedCount": 3,
  "completedCount": 3,
  "startUpdate": 10,
  "endUpdate": 13,
  "reason": "",
}


def test_state_response_is_converted_and_unknown_fields_are_ignored() -> None:
  def handler(Request: httpx.Request) -> httpx.Response:
    assert Request.method == "GET"
    assert Request.url == "http://127.0.0.1:39100/api/v1/state"
    return json_response(200, {"success": True, "data": {**STATE_DATA, "future": 1}})

  State = run_request(handler)

  assert State.SceneName == "LevelStarter"
  assert State.Fps == 59.5
  assert State.ActorCount == 12
  assert "future" not in State.to_dict()


def test_engine_failure_preserves_code_message_and_status() -> None:
  def handler(Request: httpx.Request) -> httpx.Response:
    del Request
    return json_response(
      503,
      {
        "success": False,
        "error": {
          "code": "WORLD_NOT_AVAILABLE",
          "message": "No world is active.",
        },
      },
    )

  with pytest.raises(EngineApiError) as ErrorInfo:
    run_request(handler)

  assert ErrorInfo.value.Code == "WORLD_NOT_AVAILABLE"
  assert ErrorInfo.value.Message == "No world is active."
  assert ErrorInfo.value.HttpStatus == 503


def test_connection_refusal_becomes_engine_unavailable() -> None:
  def handler(Request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("refused", request=Request)

  with pytest.raises(EngineUnavailable):
    run_request(handler)


def test_timeout_becomes_engine_timeout() -> None:
  def handler(Request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("late", request=Request)

  with pytest.raises(EngineTimeout):
    run_request(handler)


@pytest.mark.parametrize(
  ("Response", "ExpectedText"),
  [
    (httpx.Response(200, text="not json"), "Content-Type"),
    (
      httpx.Response(
        200,
        text="{",
        headers={"Content-Type": "application/json"},
      ),
      "valid JSON",
    ),
    (json_response(200, []), "root"),
    (json_response(200, {"success": "yes", "data": {}}), "success"),
    (json_response(200, {"success": True}), "data"),
    (json_response(200, {"success": True, "data": []}), "data' field must be an object"),
  ],
)
def test_invalid_envelope_is_rejected(
  Response: httpx.Response,
  ExpectedText: str,
) -> None:
  def handler(Request: httpx.Request) -> httpx.Response:
    del Request
    return Response

  with pytest.raises(InvalidEngineResponse) as ErrorInfo:
    run_request(handler)

  assert ExpectedText in ErrorInfo.value.Message


def test_missing_state_field_is_rejected() -> None:
  def handler(Request: httpx.Request) -> httpx.Response:
    del Request
    Data = dict(STATE_DATA)
    del Data["simulating"]
    return json_response(200, {"success": True, "data": Data})

  with pytest.raises(InvalidEngineResponse, match="simulating"):
    run_request(handler)


def test_oversized_response_is_rejected() -> None:
  Config = ControlConfig(MaxResponseBytes=8)
  Client = ControlClient(
    Config,
    Transport=httpx.MockTransport(
      lambda Request: json_response(
        200,
        {"success": True, "data": STATE_DATA},
      )
    ),
  )
  try:
    with pytest.raises(InvalidEngineResponse, match="size limit"):
      Client.get_state()
  finally:
    Client.close()


def test_get_actors_uses_world_actors_url() -> None:
  def handler(Request: httpx.Request) -> httpx.Response:
    assert Request.url == "http://127.0.0.1:39100/api/v1/world/actors"
    return json_response(
      200,
      {
        "success": True,
        "data": {
          "sceneName": "BasicGameplay",
          "actorCount": 1,
          "actors": [ACTOR_DATA],
        },
      },
    )

  Client = ControlClient(ControlConfig(), Transport=httpx.MockTransport(handler))
  try:
    Actors = Client.get_actors()
  finally:
    Client.close()

  assert Actors.ActorCount == 1
  assert Actors.Actors[0].ActorId == 42


def test_get_actor_uses_actor_id_url() -> None:
  def handler(Request: httpx.Request) -> httpx.Response:
    assert Request.url == "http://127.0.0.1:39100/api/v1/world/actors/42"
    return json_response(200, {"success": True, "data": ACTOR_DATA})

  Client = ControlClient(ControlConfig(), Transport=httpx.MockTransport(handler))
  try:
    Actor = Client.get_actor(42)
  finally:
    Client.close()

  assert Actor.ActorId == 42


def test_step_engine_update_executes_registered_system_command() -> None:
  def handler(Request: httpx.Request) -> httpx.Response:
    assert Request.method == "POST"
    assert Request.url == "http://127.0.0.1:39100/api/v1/system/commands/step_engine_update"
    assert json.loads(Request.content) == {"count": 3}
    return json_response(
      200,
      {
        "success": True,
        "data": {
          "commandName": "step_engine_update",
          "result": OPERATION_DATA,
        },
      },
    )

  Client = ControlClient(ControlConfig(), Transport=httpx.MockTransport(handler))
  try:
    Operation = Client.step_engine_update(3)
  finally:
    Client.close()

  assert Operation.OperationId == "17"
  assert Operation.Status == "completed"
  assert Operation.CompletedCount == 3
  assert Operation.IsTerminal


def run_system_command(Name: str, Body: object, Result: object, Call: Callable):
  def handler(Request: httpx.Request) -> httpx.Response:
    assert Request.method == "POST"
    assert Request.url == f"http://127.0.0.1:39100/api/v1/system/commands/{Name}"
    assert json.loads(Request.content) == Body
    return json_response(200, {"success": True, "data": {"commandName": Name, "result": Result}})

  with ControlClient(ControlConfig(), Transport=httpx.MockTransport(handler)) as Client:
    return Call(Client)


def test_send_input_replaces_the_schedule() -> None:
  Inputs = [{"input": "W", "updates": 30}, {"input": "MousePosition", "x": 960, "y": 540}]
  Schedule = run_system_command(
    "send_input",
    {"inputs": Inputs},
    {"updatesUntilIdle": 31, "continued": ["W"]},
    lambda Client: Client.send_input(Inputs),
  )
  assert Schedule.UpdatesUntilIdle == 31
  assert Schedule.Continued == ("W",)


def test_release_input_returns_the_input_state() -> None:
  Released = run_system_command(
    "release_input",
    {},
    {"owner": "releasing", "startedUpdate": 1201, "remainingUpdates": 0, "pressed": ["W"]},
    lambda Client: Client.release_input(),
  )
  assert Released.Owner == "releasing"
  assert Released.StartedUpdate == 1201
  assert Released.Pressed == ("W",)


@pytest.mark.parametrize("Result", [None, {}, {"updatesUntilIdle": -1, "continued": []}])
def test_send_input_rejects_invalid_success_responses(Result: object) -> None:
  with pytest.raises(InvalidEngineResponse):
    run_system_command("send_input", {"inputs": []}, Result, lambda Client: Client.send_input([]))


def test_send_input_failure_preserves_the_engine_reason() -> None:
  def handler(_: httpx.Request) -> httpx.Response:
    return json_response(
      400,
      {
        "success": False,
        "error": {"code": "INVALID_ARGUMENT", "message": "inputs[0] 'Jump': unknown input name."},
      },
    )

  with ControlClient(ControlConfig(), Transport=httpx.MockTransport(handler)) as Client:
    with pytest.raises(EngineApiError, match="unknown input name") as ErrorInfo:
      Client.send_input([{"input": "Jump"}])
  assert ErrorInfo.value.HttpStatus == 400


def test_get_operation_status_uses_command_and_rejects_mismatched_identity() -> None:
  def handler(Request: httpx.Request) -> httpx.Response:
    assert Request.method == "POST"
    assert Request.url == "http://127.0.0.1:39100/api/v1/system/commands/operation_status"
    assert json.loads(Request.content) == {"operationId": "17"}
    return json_response(
      200,
      {
        "success": True,
        "data": {
          "commandName": "operation_status",
          "result": {**OPERATION_DATA, "operationId": "wrong"},
        },
      },
    )

  Client = ControlClient(ControlConfig(), Transport=httpx.MockTransport(handler))
  try:
    with pytest.raises(InvalidEngineResponse, match="does not match"):
      Client.get_operation_status("17")
  finally:
    Client.close()


def test_wait_timeout_keeps_operation_id_and_never_resends_step() -> None:
  Requests: list[str] = []
  PendingStep = {
    "operationId": "26",
    "kind": "step",
    "status": "pending",
    "requestedCount": 3,
    "completedCount": 0,
    "startUpdate": 10,
    "endUpdate": None,
    "reason": "",
  }

  def handler(Request: httpx.Request) -> httpx.Response:
    Requests.append(Request.url.path)
    if Request.url.path.endswith("/step_engine_update"):
      return json_response(
        200,
        {
          "success": True,
          "data": {"commandName": "step_engine_update", "result": PendingStep},
        },
      )
    if Request.url.path.endswith("/operation_status"):
      RunningStep = {**PendingStep, "status": "running"}
      return json_response(
        200,
        {
          "success": True,
          "data": {"commandName": "operation_status", "result": RunningStep},
        },
      )
    raise AssertionError(f"Unexpected request path: {Request.url.path}")

  Client = ControlClient(ControlConfig(), Transport=httpx.MockTransport(handler))
  try:
    Operation = Client.step_engine_update(3)
    with pytest.raises(OperationWaitTimeout, match="operationId=26") as ErrorInfo:
      Client.wait_for_operation(
        Operation.OperationId, TimeoutSeconds=0.02, PollIntervalSeconds=0.001
      )
  finally:
    Client.close()

  assert ErrorInfo.value.OperationId == "26"
  assert Requests.count("/api/v1/system/commands/step_engine_update") == 1
  assert Requests.count("/api/v1/system/commands/operation_status") >= 1


def test_get_actor_preserves_not_found_error() -> None:
  def handler(Request: httpx.Request) -> httpx.Response:
    del Request
    return json_response(
      404,
      {
        "success": False,
        "error": {
          "code": "ACTOR_NOT_FOUND",
          "message": "The requested actor was not found.",
        },
      },
    )

  Client = ControlClient(ControlConfig(), Transport=httpx.MockTransport(handler))
  try:
    with pytest.raises(EngineApiError) as ErrorInfo:
      Client.get_actor(42)
  finally:
    Client.close()

  assert ErrorInfo.value.Code == "ACTOR_NOT_FOUND"
  assert ErrorInfo.value.HttpStatus == 404


def test_get_component_methods_uses_component_route() -> None:
  def handler(Request: httpx.Request) -> httpx.Response:
    assert Request.method == "GET"
    assert Request.url == "http://127.0.0.1:39100/api/v1/world/actors/42/components/7/methods"
    return json_response(
      200,
      {
        "success": True,
        "data": {
          "actorId": 42,
          "componentId": 7,
          "methods": [],
        },
      },
    )

  Client = ControlClient(ControlConfig(), Transport=httpx.MockTransport(handler))
  try:
    Result = Client.get_component_methods(42, 7)
  finally:
    Client.close()

  assert Result["actorId"] == 42
  assert Result["componentId"] == 7


def test_invoke_component_method_uses_component_route_and_envelope() -> None:
  def handler(Request: httpx.Request) -> httpx.Response:
    assert Request.method == "POST"
    assert Request.url == (
      "http://127.0.0.1:39100/api/v1/world/actors/42/components/7/methods/set_active"
    )
    assert json.loads(Request.content) == {"arguments": {"active": True}}
    return json_response(
      200,
      {
        "success": True,
        "data": {
          "actorId": 42,
          "componentId": 7,
          "methodName": "set_active",
          "result": {"success": True},
        },
      },
    )

  Client = ControlClient(ControlConfig(), Transport=httpx.MockTransport(handler))
  try:
    Result = Client.invoke_component_method(42, 7, "set_active", {"active": True})
  finally:
    Client.close()

  assert Result["methodName"] == "set_active"
  assert Result["result"] == {"success": True}


PNG_DATA = b"\x89PNG\r\n\x1a\nimage"


def png_response(Content: bytes = PNG_DATA, **Headers: str) -> httpx.Response:
  return httpx.Response(
    200,
    content=Content,
    headers={
      "Content-Type": "image/png",
      "X-Broccoli-Width": "1920",
      "X-Broccoli-Height": "1080",
      "X-Broccoli-Completed-Engine-Updates": "30",
      **Headers,
    },
  )


def capture_screenshot(Handler: Callable[[httpx.Request], httpx.Response], **Arguments: bool):
  with ControlClient(ControlConfig(), Transport=httpx.MockTransport(Handler)) as Client:
    return Client.capture_screenshot(**Arguments)


@pytest.mark.parametrize(
  ("Arguments", "Expected"),
  [({}, "false"), ({"IncludeEditor": False}, "false"), ({"IncludeEditor": True}, "true")],
)
def test_screenshot_returns_png_and_frame_information(
  Arguments: dict[str, bool], Expected: str
) -> None:
  Requests: list[httpx.Request] = []

  def handler(Request: httpx.Request) -> httpx.Response:
    Requests.append(Request)
    return png_response()

  Result = capture_screenshot(handler, **Arguments)

  assert str(Requests[0].url) == (
    f"http://127.0.0.1:39100/api/v1/screenshot?includeEditor={Expected}"
  )
  assert Result.Png == PNG_DATA
  assert (Result.Width, Result.Height, Result.CompletedEngineUpdates) == (1920, 1080, 30)


def test_screenshot_accepts_images_above_the_json_limit() -> None:
  Content = PNG_DATA + bytes(ControlConfig().MaxResponseBytes)

  assert capture_screenshot(lambda _: png_response(Content)).Png == Content


def test_screenshot_rejects_images_above_the_png_limit() -> None:
  Content = PNG_DATA + bytes(32 * 1024 * 1024)

  with pytest.raises(InvalidEngineResponse, match="size limit"):
    capture_screenshot(lambda _: png_response(Content))


@pytest.mark.parametrize(
  ("Status", "Code"),
  [(400, "INVALID_ARGUMENT"), (409, "CONFLICT"), (500, "INTERNAL_ERROR")],
)
def test_screenshot_failure_preserves_the_engine_reason(Status: int, Code: str) -> None:
  Body = {"success": False, "error": {"code": Code, "message": "The reason."}}

  with pytest.raises(EngineApiError, match="The reason.") as Raised:
    capture_screenshot(lambda _: json_response(Status, Body))

  assert (Raised.value.Code, Raised.value.HttpStatus) == (Code, Status)


@pytest.mark.parametrize(
  "Response",
  [
    png_response(b""),
    png_response(b"not a png"),
    png_response(**{"X-Broccoli-Width": "wide"}),
    json_response(200, {"success": True, "data": {}}),
  ],
)
def test_screenshot_rejects_invalid_success_responses(Response: httpx.Response) -> None:
  with pytest.raises(InvalidEngineResponse):
    capture_screenshot(lambda _: Response)
