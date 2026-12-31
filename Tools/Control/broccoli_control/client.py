"""HTTP client for the BROCCOLI ENGINE Automation API."""

from __future__ import annotations

import json
import logging
import math
import time
from collections.abc import Iterable, Mapping
from typing import Any

import httpx

from .config import MAX_SCREENSHOT_BYTES, SCREENSHOT_READ_TIMEOUT_SECONDS, ControlConfig
from .errors import (
  ControlError,
  ControlInternalError,
  EngineApiError,
  EngineTimeout,
  EngineUnavailable,
  InvalidEngineResponse,
  OperationWaitTimeout,
)
from .models import (
  AUTOMATION_NAME_PATTERN,
  LOG_LEVELS,
  MAX_ACTOR_ID,
  ActorClassList,
  ActorClassMethodList,
  ActorComponentList,
  ActorInfo,
  ActorList,
  ActorMethodList,
  ActorMethodResult,
  DestroyActorResult,
  EngineOperation,
  EngineState,
  InputSchedule,
  InputState,
  LevelList,
  RecentLogs,
  Screenshot,
  SystemCommandList,
  SystemCommandResult,
  TransformPatch,
)

LOGGER = logging.getLogger(__name__)
STATE_OPERATION = "get engine state"
ACTORS_OPERATION = "get world actors"
SPAWN_ACTOR_OPERATION = "spawn world actor"
RECENT_LOGS_OPERATION = "get recent engine logs"
SCREENSHOT_OPERATION = "capture screenshot"


def _content_type(Response: httpx.Response) -> str:
  return Response.headers.get("content-type", "").split(";", 1)[0].strip().lower()


class ControlClient:
  """Reusable client with a fixed localhost base URL."""

  def __init__(
    Self,
    Config: ControlConfig,
    *,
    Transport: httpx.BaseTransport | None = None,
  ) -> None:
    Self.Config = Config
    Self.HttpClient = httpx.Client(
      base_url=Config.BaseUrl,
      headers={"Accept": "application/json, image/png"},
      transport=Transport,
      trust_env=False,
    )

  def __enter__(Self) -> ControlClient:
    return Self

  def __exit__(Self, ExceptionType: object, Exception: object, Traceback: object) -> None:
    Self.close()

  def close(Self) -> None:
    Self.HttpClient.close()

  def get_state(Self) -> EngineState:
    Data = Self._request_object("GET", "state", Operation=STATE_OPERATION)
    return EngineState.from_mapping(Data, Operation=STATE_OPERATION)

  def get_actors(Self) -> ActorList:
    Data = Self._request_object("GET", "world/actors", Operation=ACTORS_OPERATION)
    return ActorList.from_mapping(Data, Operation=ACTORS_OPERATION)

  def find_actors(
    Self,
    *,
    ClassName: str | None = None,
    InstanceName: str | None = None,
  ) -> ActorList:
    if ClassName is not None:
      Self._validate_name(ClassName, "ClassName")
    if InstanceName is not None:
      Self._validate_name(InstanceName, "InstanceName")
    Params: dict[str, str] = {}
    if ClassName is not None:
      Params["className"] = ClassName
    if InstanceName is not None:
      Params["instanceName"] = InstanceName
    Operation = "find world actors"
    Data = Self._request_object("GET", "world/actors", Operation=Operation, Params=Params)
    return ActorList.from_mapping(Data, Operation=Operation)

  def get_actor(Self, ActorId: int) -> ActorInfo:
    Self._validate_actor_id(ActorId)
    Operation = f"get world actor {ActorId}"
    Data = Self._request_object("GET", f"world/actors/{ActorId}", Operation=Operation)
    return ActorInfo.from_mapping(Data, Operation=Operation)

  def get_actor_components(Self, ActorId: int) -> ActorComponentList:
    Self._validate_actor_id(ActorId)
    Operation = f"get world actor {ActorId} components"
    Data = Self._request_object("GET", f"world/actors/{ActorId}/components", Operation=Operation)
    Result = ActorComponentList.from_mapping(Data, Operation=Operation)
    if Result.ActorId != ActorId:
      raise InvalidEngineResponse(
        "Actor component list field 'actorId' does not match the request.", Operation=Operation
      )
    return Result

  def get_registered_actor_classes(Self) -> ActorClassList:
    Operation = "get registered actor classes"
    Data = Self._request_object("GET", "actor-classes", Operation=Operation)
    return ActorClassList.from_mapping(Data, Operation=Operation)

  def get_levels(Self) -> LevelList:
    Operation = "get registered levels"
    Data = Self._request_object("GET", "levels", Operation=Operation)
    return LevelList.from_mapping(Data, Operation=Operation)

  def get_class_methods(Self, ClassName: str) -> ActorClassMethodList:
    Self._validate_name(ClassName, "ClassName")
    Operation = f"get actor class {ClassName} methods"
    Data = Self._request_object("GET", f"actor-classes/{ClassName}/methods", Operation=Operation)
    Result = ActorClassMethodList.from_mapping(Data, Operation=Operation)
    if Result.ClassName != ClassName:
      raise InvalidEngineResponse(
        "Actor class method list field 'className' does not match the request.", Operation=Operation
      )
    return Result

  def get_actor_methods(Self, ActorId: int) -> ActorMethodList:
    Self._validate_actor_id(ActorId)
    Operation = f"get world actor {ActorId} methods"
    Data = Self._request_object(
      "GET",
      f"world/actors/{ActorId}/methods",
      Operation=Operation,
    )
    Result = ActorMethodList.from_mapping(Data, Operation=Operation)
    if Result.ActorId != ActorId:
      raise InvalidEngineResponse(
        "Actor method list field 'actorId' does not match the request.",
        Operation=Operation,
      )
    return Result

  def invoke_actor_method(
    Self,
    ActorId: int,
    MethodName: str,
    Arguments: Mapping[str, Any] | None = None,
  ) -> ActorMethodResult:
    Self._validate_actor_id(ActorId)
    Self._validate_operation_name(MethodName, "MethodName")
    if Arguments is not None and not isinstance(Arguments, Mapping):
      raise ValueError("Arguments must be an object.")
    Body = {} if Arguments is None else dict(Arguments)
    Operation = f"invoke world actor {ActorId} method {MethodName}"
    Data = Self._request_object(
      "POST",
      f"world/actors/{ActorId}/methods/{MethodName}",
      Operation=Operation,
      JsonBody=Body,
    )
    return ActorMethodResult.from_mapping(
      Data,
      Operation=Operation,
      ExpectedActorId=ActorId,
      ExpectedMethodName=MethodName,
    )

  def get_component_methods(Self, ActorId: int, ComponentId: int) -> Mapping[str, Any]:
    Self._validate_actor_id(ActorId)
    Self._validate_actor_id(ComponentId)
    Operation = f"get world actor {ActorId} component {ComponentId} methods"
    Data = Self._request_object(
      "GET", f"world/actors/{ActorId}/components/{ComponentId}/methods", Operation=Operation
    )
    return Data

  def invoke_component_method(
    Self,
    ActorId: int,
    ComponentId: int,
    MethodName: str,
    Arguments: Mapping[str, Any] | None = None,
  ) -> Mapping[str, Any]:
    Self._validate_actor_id(ActorId)
    Self._validate_actor_id(ComponentId)
    Self._validate_operation_name(MethodName, "MethodName")
    if Arguments is not None and not isinstance(Arguments, Mapping):
      raise ValueError("Arguments must be an object.")
    Operation = f"invoke world actor {ActorId} component {ComponentId} method {MethodName}"
    Data = Self._request_object(
      "POST",
      f"world/actors/{ActorId}/components/{ComponentId}/methods/{MethodName}",
      Operation=Operation,
      JsonBody={"arguments": {} if Arguments is None else dict(Arguments)},
    )
    return Data

  def get_system_commands(Self) -> SystemCommandList:
    Operation = "get system commands"
    Data = Self._request_object(
      "GET",
      "system/commands",
      Operation=Operation,
    )
    return SystemCommandList.from_mapping(Data, Operation=Operation)

  def execute_system_command(
    Self,
    CommandName: str,
    Arguments: Mapping[str, Any] | None = None,
  ) -> SystemCommandResult:
    Self._validate_operation_name(CommandName, "CommandName")
    if Arguments is not None and not isinstance(Arguments, Mapping):
      raise ValueError("Arguments must be an object.")
    Body = {} if Arguments is None else dict(Arguments)
    Operation = f"execute system command {CommandName}"
    Data = Self._request_object(
      "POST",
      f"system/commands/{CommandName}",
      Operation=Operation,
      JsonBody=Body,
    )
    return SystemCommandResult.from_mapping(
      Data,
      Operation=Operation,
      ExpectedCommandName=CommandName,
    )

  def get_operation_status(Self, OperationId: str) -> EngineOperation:
    if not isinstance(OperationId, str) or not OperationId:
      raise ValueError("OperationId must be a non-empty string.")
    Result = Self.execute_system_command("operation_status", {"operationId": OperationId})
    Status = EngineOperation.from_mapping(Result.Result, Operation="get operation status")
    if Status.OperationId != OperationId:
      raise InvalidEngineResponse(
        "Operation ID does not match request.", Operation="get operation status"
      )
    return Status

  def wait_for_operation(
    Self,
    OperationId: str,
    *,
    TimeoutSeconds: float = 30.0,
    PollIntervalSeconds: float = 0.05,
  ) -> EngineOperation:
    for Value in (TimeoutSeconds, PollIntervalSeconds):
      if (
        isinstance(Value, bool)
        or not isinstance(Value, (int, float))
        or not math.isfinite(Value)
        or Value <= 0
      ):
        raise ValueError("Wait timeout and poll interval must be positive finite numbers.")
    Deadline = time.monotonic() + TimeoutSeconds
    while True:
      try:
        Status = Self.get_operation_status(OperationId)
      except (EngineTimeout, EngineUnavailable, EngineApiError) as Error:
        raise ControlError(
          Error.Code,
          f"{Error.Message} Query operationId={OperationId}; do not resend step.",
          Operation="wait for operation",
        ) from Error
      if Status.IsTerminal:
        return Status
      Remaining = Deadline - time.monotonic()
      if Remaining <= 0:
        raise OperationWaitTimeout(OperationId)
      time.sleep(min(PollIntervalSeconds, Remaining))

  def stop_engine_update(Self) -> EngineOperation:
    Result = Self.execute_system_command("stop_engine_update")
    return EngineOperation.from_mapping(Result.Result, Operation="stop engine update")

  def start_engine_update(Self) -> SystemCommandResult:
    return Self.execute_system_command("start_engine_update")

  def step_engine_update(Self, Count: int) -> EngineOperation:
    if type(Count) is not int or not 1 <= Count <= 1000000:
      raise ValueError("Count must be an integer between 1 and 1000000.")
    Result = Self.execute_system_command("step_engine_update", {"count": Count})
    return EngineOperation.from_mapping(Result.Result, Operation="step engine update")

  def send_input(Self, Inputs: Iterable[Mapping[str, Any]]) -> InputSchedule:
    """Replace the remaining input schedule. An empty schedule releases everything.

    Each item has "input" and optional "at", "updates", "value", "x" and "y".
    The engine validates names and ranges. Check get_state().Input before sending
    again after a lost response; this method never resends.
    """

    Body = {"inputs": [dict(Item) for Item in Inputs]}
    Result = Self.execute_system_command("send_input", Body)
    return InputSchedule.from_mapping(Result.Result, Operation="send input")

  def release_input(Self) -> InputState:
    """Release everything and return the game input to the player."""

    Result = Self.execute_system_command("release_input")
    return InputState.from_mapping(Result.Result, Operation="release input")

  def spawn_actor(
    Self,
    ClassName: str,
    *,
    Location: Mapping[str, float] | None = None,
    Rotation: Mapping[str, float] | float | None = None,
    Scale: Mapping[str, float] | float | None = None,
    LocationX: float | None = None,
    LocationY: float | None = None,
    LocationZ: float | None = None,
    Pitch: float | None = None,
    Yaw: float | None = None,
    Roll: float | None = None,
    ScaleX: float | None = None,
    ScaleY: float | None = None,
    ScaleZ: float | None = None,
    InstanceName: str | None = None,
  ) -> ActorInfo:
    Self._validate_name(ClassName, "ClassName")
    if InstanceName is not None:
      Self._validate_name(InstanceName, "InstanceName")
    Transform = TransformPatch(
      Location=Location,
      Rotation=Rotation,
      Scale=Scale,
      LocationX=LocationX,
      LocationY=LocationY,
      LocationZ=LocationZ,
      Pitch=Pitch,
      Yaw=Yaw,
      Roll=Roll,
      ScaleX=ScaleX,
      ScaleY=ScaleY,
      ScaleZ=ScaleZ,
    )
    Body: dict[str, Any] = {
      "className": ClassName,
      "transform": Transform.to_dict(),
    }
    if InstanceName is not None:
      Body["instanceName"] = InstanceName

    Data = Self._request_object(
      "POST",
      "world/actors",
      Operation=SPAWN_ACTOR_OPERATION,
      JsonBody=Body,
    )
    return ActorInfo.from_mapping(Data, Operation=SPAWN_ACTOR_OPERATION)

  def destroy_actor(Self, ActorId: int) -> DestroyActorResult:
    Self._validate_actor_id(ActorId)
    Operation = f"destroy world actor {ActorId}"
    Data = Self._request_object("DELETE", f"world/actors/{ActorId}", Operation=Operation)
    return DestroyActorResult.from_mapping(Data, Operation=Operation)

  def set_actor_transform(
    Self,
    ActorId: int,
    *,
    Location: Mapping[str, float] | None = None,
    Rotation: Mapping[str, float] | float | None = None,
    Scale: Mapping[str, float] | float | None = None,
    LocationX: float | None = None,
    LocationY: float | None = None,
    LocationZ: float | None = None,
    Pitch: float | None = None,
    Yaw: float | None = None,
    Roll: float | None = None,
    ScaleX: float | None = None,
    ScaleY: float | None = None,
    ScaleZ: float | None = None,
  ) -> ActorInfo:
    Self._validate_actor_id(ActorId)
    Patch = TransformPatch(
      Location=Location,
      Rotation=Rotation,
      Scale=Scale,
      LocationX=LocationX,
      LocationY=LocationY,
      LocationZ=LocationZ,
      Pitch=Pitch,
      Yaw=Yaw,
      Roll=Roll,
      ScaleX=ScaleX,
      ScaleY=ScaleY,
      ScaleZ=ScaleZ,
    )
    Operation = f"set world actor {ActorId} transform"
    Data = Self._request_object(
      "PATCH",
      f"world/actors/{ActorId}/transform",
      Operation=Operation,
      JsonBody=Patch.to_dict(),
    )
    return ActorInfo.from_mapping(Data, Operation=Operation)

  def get_recent_logs(
    Self,
    *,
    Limit: int = 100,
    Level: str | None = None,
    AfterSequence: int | None = None,
  ) -> RecentLogs:
    if isinstance(Limit, bool) or not isinstance(Limit, int) or not 1 <= Limit <= 1000:
      raise ValueError("Limit must be an integer between 1 and 1000.")
    Params: dict[str, str | int] = {"limit": Limit}
    if Level is not None:
      if not isinstance(Level, str) or Level.lower() not in LOG_LEVELS:
        raise ValueError("Level must be debug, info, warning, or error.")
      Params["level"] = Level.lower()
    if AfterSequence is not None:
      if (
        isinstance(AfterSequence, bool)
        or not isinstance(AfterSequence, int)
        or not 0 <= AfterSequence <= MAX_ACTOR_ID
      ):
        raise ValueError("AfterSequence must be an unsigned 64-bit integer.")
      Params["afterSequence"] = AfterSequence

    Data = Self._request_object(
      "GET",
      "logs/recent",
      Operation=RECENT_LOGS_OPERATION,
      Params=Params,
    )
    return RecentLogs.from_mapping(Data, Operation=RECENT_LOGS_OPERATION)

  def capture_screenshot(Self, *, IncludeEditor: bool = False) -> Screenshot:
    """Capture the game view, or the whole Editor window when IncludeEditor is true."""

    if not isinstance(IncludeEditor, bool):
      raise ValueError("IncludeEditor must be a boolean.")
    Response = Self._request(
      "GET",
      "screenshot",
      Operation=SCREENSHOT_OPERATION,
      Params={"includeEditor": "true" if IncludeEditor else "false"},
      MaxResponseBytes=MAX_SCREENSHOT_BYTES,
      ReadTimeoutSeconds=max(Self.Config.ReadTimeoutSeconds, SCREENSHOT_READ_TIMEOUT_SECONDS),
    )
    if Response.status_code != 200:
      Self._parse_json(Response, SCREENSHOT_OPERATION)
    if _content_type(Response) != "image/png":
      raise InvalidEngineResponse(
        "The engine response Content-Type is not image/png.", Operation=SCREENSHOT_OPERATION
      )
    return Screenshot.from_response(
      Response.content, Response.headers, Operation=SCREENSHOT_OPERATION
    )

  def _request_object(
    Self,
    Method: str,
    Path: str,
    *,
    Operation: str,
    JsonBody: Mapping[str, Any] | None = None,
    Params: Mapping[str, str | int] | None = None,
  ) -> Mapping[str, Any]:
    Data = Self._request_json(
      Method,
      Path,
      Operation=Operation,
      JsonBody=JsonBody,
      Params=Params,
    )
    if not isinstance(Data, Mapping):
      raise InvalidEngineResponse(
        "The successful response 'data' field must be an object.",
        Operation=Operation,
      )
    return Data

  def _request_json(
    Self,
    Method: str,
    Path: str,
    *,
    Operation: str,
    JsonBody: Mapping[str, Any] | None = None,
    Params: Mapping[str, str | int] | None = None,
  ) -> Any:
    Response = Self._request(
      Method,
      Path,
      Operation=Operation,
      JsonBody=JsonBody,
      Params=Params,
      MaxResponseBytes=Self.Config.MaxResponseBytes,
      ReadTimeoutSeconds=Self.Config.ReadTimeoutSeconds,
    )
    return Self._parse_json(Response, Operation)

  def _request(
    Self,
    Method: str,
    Path: str,
    *,
    Operation: str,
    JsonBody: Mapping[str, Any] | None = None,
    Params: Mapping[str, str | int] | None = None,
    MaxResponseBytes: int,
    ReadTimeoutSeconds: float,
  ) -> httpx.Response:
    Timeout = httpx.Timeout(
      connect=Self.Config.ConnectTimeoutSeconds,
      read=ReadTimeoutSeconds,
      write=Self.Config.ReadTimeoutSeconds,
      pool=Self.Config.ConnectTimeoutSeconds,
    )
    try:
      with Self.HttpClient.stream(
        Method, Path, json=JsonBody, params=Params, timeout=Timeout
      ) as Response:
        ResponseContent = bytearray()
        for Chunk in Response.iter_bytes():
          ResponseContent.extend(Chunk)
          if len(ResponseContent) > MaxResponseBytes:
            raise InvalidEngineResponse(
              "The engine response exceeds the Control client size limit.",
              Operation=Operation,
            )
        return httpx.Response(
          Response.status_code, headers=Response.headers, content=bytes(ResponseContent)
        )
    except InvalidEngineResponse:
      raise
    except httpx.TimeoutException:
      LOGGER.warning("%s timed out", Operation)
      raise EngineTimeout(Operation=Operation) from None
    except (httpx.ConnectError, httpx.NetworkError):
      LOGGER.warning("%s could not connect to the engine", Operation)
      raise EngineUnavailable(
        Self.Config.Host,
        Self.Config.Port,
        Operation=Operation,
      ) from None
    except httpx.HTTPError:
      LOGGER.exception("%s failed in the HTTP client", Operation)
      raise ControlInternalError(Operation=Operation) from None

  @staticmethod
  def _parse_json(Response: httpx.Response, Operation: str) -> Any:
    HttpStatus = Response.status_code
    ResponseContent = Response.content
    if _content_type(Response) != "application/json":
      raise InvalidEngineResponse(
        "The engine response Content-Type is not application/json.",
        Operation=Operation,
      )
    if not ResponseContent:
      raise InvalidEngineResponse("The engine response body is empty.", Operation=Operation)

    try:
      Body = json.loads(ResponseContent)
    except (UnicodeDecodeError, json.JSONDecodeError):
      raise InvalidEngineResponse(
        "The engine response body is not valid JSON.",
        Operation=Operation,
      ) from None

    if not isinstance(Body, dict):
      raise InvalidEngineResponse(
        "The engine response root must be an object.",
        Operation=Operation,
      )
    Success = Body.get("success")
    if not isinstance(Success, bool):
      raise InvalidEngineResponse(
        "The engine response 'success' field must be a boolean.",
        Operation=Operation,
      )

    if not Success:
      ControlClient._raise_api_error(Body, HttpStatus, Operation)

    if not 200 <= HttpStatus < 300:
      raise EngineApiError(
        f"HTTP_{HttpStatus}",
        f"The engine returned unexpected HTTP status {HttpStatus}.",
        Operation=Operation,
        HttpStatus=HttpStatus,
      )
    if "data" not in Body:
      raise InvalidEngineResponse(
        "The successful engine response is missing 'data'.",
        Operation=Operation,
      )
    return Body["data"]

  @staticmethod
  def _validate_actor_id(ActorId: int) -> None:
    if (
      isinstance(ActorId, bool) or not isinstance(ActorId, int) or not 1 <= ActorId <= MAX_ACTOR_ID
    ):
      raise ValueError("ActorId must be an unsigned 64-bit integer greater than zero.")

  @staticmethod
  def _validate_name(Value: str, FieldName: str) -> None:
    if not isinstance(Value, str) or not 1 <= len(Value.encode("utf-8")) <= 128:
      raise ValueError(f"{FieldName} must contain between 1 and 128 UTF-8 bytes.")

  @staticmethod
  def _validate_operation_name(Value: str, FieldName: str) -> None:
    if not isinstance(Value, str) or not AUTOMATION_NAME_PATTERN.fullmatch(Value):
      raise ValueError(f"{FieldName} must match ^[a-z][a-z0-9_]{{0,127}}$.")

  @staticmethod
  def _raise_api_error(
    Body: dict[str, Any],
    HttpStatus: int,
    Operation: str,
  ) -> None:
    ErrorData = Body.get("error")
    if not isinstance(ErrorData, dict):
      raise InvalidEngineResponse(
        "The failed engine response 'error' field must be an object.",
        Operation=Operation,
      )
    ErrorCode = ErrorData.get("code")
    ErrorMessage = ErrorData.get("message")
    if not isinstance(ErrorCode, str) or not ErrorCode:
      raise InvalidEngineResponse(
        "The engine error 'code' field must be a non-empty string.",
        Operation=Operation,
      )
    if not isinstance(ErrorMessage, str) or not ErrorMessage:
      raise InvalidEngineResponse(
        "The engine error 'message' field must be a non-empty string.",
        Operation=Operation,
      )
    LOGGER.warning("%s rejected by engine: %s (HTTP %d)", Operation, ErrorCode, HttpStatus)
    raise EngineApiError(
      ErrorCode,
      ErrorMessage,
      Operation=Operation,
      HttpStatus=HttpStatus,
    )
