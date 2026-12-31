"""Shared models for the Automation API."""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from .errors import InvalidEngineResponse

MAX_ACTOR_ID = (1 << 64) - 1
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
LOG_LEVELS = frozenset({"debug", "log", "info", "warning", "error"})
AUTOMATION_NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,127}$")


def _is_input_name_list(Value: object) -> bool:
  return isinstance(Value, list) and all(isinstance(Name, str) and Name for Name in Value)


def _is_update_number(Value: object) -> bool:
  return type(Value) is int and Value >= 0


@dataclass(frozen=True, slots=True)
class InputState:
  """Who owns the game input and what the control schedule is doing."""

  Owner: str = "human"
  StartedUpdate: int | None = None
  RemainingUpdates: int = 0
  Pressed: tuple[str, ...] = ()

  @classmethod
  def from_mapping(Class, Data: object, *, Operation: str) -> InputState:
    if (
      not isinstance(Data, Mapping)
      or Data.get("owner") not in ("human", "control", "releasing")
      or "startedUpdate" not in Data
      or not (Data["startedUpdate"] is None or _is_update_number(Data["startedUpdate"]))
      or not _is_update_number(Data.get("remainingUpdates"))
      or not _is_input_name_list(Data.get("pressed"))
    ):
      raise InvalidEngineResponse("Invalid input state.", Operation=Operation)
    return Class(
      Data["owner"], Data["startedUpdate"], Data["remainingUpdates"], tuple(Data["pressed"])
    )

  def to_dict(Self) -> dict[str, Any]:
    return {
      "owner": Self.Owner,
      "startedUpdate": Self.StartedUpdate,
      "remainingUpdates": Self.RemainingUpdates,
      "pressed": list(Self.Pressed),
    }


@dataclass(frozen=True, slots=True)
class InputSchedule:
  """An input schedule accepted by the engine."""

  UpdatesUntilIdle: int
  Continued: tuple[str, ...]

  @classmethod
  def from_mapping(Class, Data: object, *, Operation: str) -> InputSchedule:
    if (
      not isinstance(Data, Mapping)
      or not _is_update_number(Data.get("updatesUntilIdle"))
      or not _is_input_name_list(Data.get("continued"))
    ):
      raise InvalidEngineResponse("Invalid input schedule.", Operation=Operation)
    return Class(Data["updatesUntilIdle"], tuple(Data["continued"]))

  def to_dict(Self) -> dict[str, Any]:
    return {"updatesUntilIdle": Self.UpdatesUntilIdle, "continued": list(Self.Continued)}


@dataclass(frozen=True, slots=True)
class EngineState:
  """Validated state returned by GET /api/v1/state."""

  SceneName: str
  Fps: float
  Simulating: bool
  WorldAvailable: bool
  ActorCount: int
  Physics3DAvailable: bool
  Physics3DBodyCount: int
  EngineUpdate: str = "running"
  EngineStopped: bool = False
  Stepping: bool = False
  StepDeltaTime: float = 1.0 / 60.0
  CompletedEngineUpdates: int = 0
  SceneGeneration: int = 0
  ActiveOperationId: str = ""
  LevelOperationId: str = ""
  LevelTransitionPending: bool = False
  Input: InputState = InputState()

  @classmethod
  def from_mapping(
    Class,
    Data: Mapping[str, Any],
    *,
    Operation: str,
  ) -> EngineState:
    RequiredFields = {
      "sceneName": str,
      "simulating": bool,
      "worldAvailable": bool,
      "actorCount": int,
    }
    for FieldName, ExpectedType in RequiredFields.items():
      if FieldName not in Data:
        raise InvalidEngineResponse(
          f"State data is missing required field '{FieldName}'.",
          Operation=Operation,
        )
      FieldValue = Data[FieldName]
      if not isinstance(FieldValue, ExpectedType) or (
        ExpectedType is int and isinstance(FieldValue, bool)
      ):
        raise InvalidEngineResponse(
          f"State field '{FieldName}' has an invalid type.",
          Operation=Operation,
        )

    if "fps" not in Data:
      raise InvalidEngineResponse(
        "State data is missing required field 'fps'.",
        Operation=Operation,
      )
    FpsValue = Data["fps"]
    if isinstance(FpsValue, bool) or not isinstance(FpsValue, (int, float)):
      raise InvalidEngineResponse(
        "State field 'fps' has an invalid type.",
        Operation=Operation,
      )
    if Data["actorCount"] < 0:
      raise InvalidEngineResponse(
        "State field 'actorCount' must not be negative.",
        Operation=Operation,
      )

    Physics3DAvailable = Data.get("physics3DAvailable", False)
    Physics3DBodyCount = Data.get("physics3DBodyCount", 0)
    if not isinstance(Physics3DAvailable, bool):
      raise InvalidEngineResponse(
        "State field 'physics3DAvailable' has an invalid type.",
        Operation=Operation,
      )
    if (
      isinstance(Physics3DBodyCount, bool)
      or not isinstance(Physics3DBodyCount, int)
      or Physics3DBodyCount < 0
    ):
      raise InvalidEngineResponse(
        "State field 'physics3DBodyCount' must be a non-negative integer.",
        Operation=Operation,
      )

    UpdateFields = {
      "engineUpdate": (str, "running"),
      "engineStopped": (bool, False),
      "stepping": (bool, False),
      "completedEngineUpdates": (int, 0),
      "sceneGeneration": (int, 0),
      "activeOperationId": (str, ""),
      "levelOperationId": (str, ""),
      "levelTransitionPending": (bool, False),
    }
    for FieldName, (ExpectedType, Default) in UpdateFields.items():
      Value = Data.get(FieldName, Default)
      if type(Value) is not ExpectedType or (ExpectedType is int and Value < 0):
        raise InvalidEngineResponse(f"Invalid state field '{FieldName}'.", Operation=Operation)
    if Data.get("engineUpdate", "running") not in {"running", "stopped"}:
      raise InvalidEngineResponse("Invalid engineUpdate state.", Operation=Operation)
    StepDeltaTime = Data.get("stepDeltaTime", 1.0 / 60.0)
    # C++ float 0.1f serializes slightly above 0.1 when promoted to a JSON number.
    if (
      isinstance(StepDeltaTime, bool)
      or not isinstance(StepDeltaTime, (int, float))
      or not math.isfinite(StepDeltaTime)
      or not 0 < StepDeltaTime <= 0.10000001
    ):
      raise InvalidEngineResponse("Invalid stepDeltaTime.", Operation=Operation)

    return Class(
      SceneName=Data["sceneName"],
      Fps=float(FpsValue),
      Simulating=Data["simulating"],
      WorldAvailable=Data["worldAvailable"],
      ActorCount=Data["actorCount"],
      Physics3DAvailable=Physics3DAvailable,
      Physics3DBodyCount=Physics3DBodyCount,
      EngineUpdate=Data.get("engineUpdate", "running"),
      EngineStopped=Data.get("engineStopped", False),
      Stepping=Data.get("stepping", False),
      StepDeltaTime=float(StepDeltaTime),
      CompletedEngineUpdates=Data.get("completedEngineUpdates", 0),
      SceneGeneration=Data.get("sceneGeneration", 0),
      ActiveOperationId=Data.get("activeOperationId", ""),
      LevelOperationId=Data.get("levelOperationId", ""),
      LevelTransitionPending=Data.get("levelTransitionPending", False),
      Input=(
        InputState.from_mapping(Data["input"], Operation=Operation)
        if "input" in Data
        else InputState()
      ),
    )

  def to_dict(Self) -> dict[str, Any]:
    return {
      "sceneName": Self.SceneName,
      "fps": Self.Fps,
      "simulating": Self.Simulating,
      "worldAvailable": Self.WorldAvailable,
      "actorCount": Self.ActorCount,
      "physics3DAvailable": Self.Physics3DAvailable,
      "physics3DBodyCount": Self.Physics3DBodyCount,
      "engineUpdate": Self.EngineUpdate,
      "engineStopped": Self.EngineStopped,
      "stepping": Self.Stepping,
      "stepDeltaTime": Self.StepDeltaTime,
      "completedEngineUpdates": Self.CompletedEngineUpdates,
      "sceneGeneration": Self.SceneGeneration,
      "activeOperationId": Self.ActiveOperationId,
      "levelOperationId": Self.LevelOperationId,
      "levelTransitionPending": Self.LevelTransitionPending,
      "input": Self.Input.to_dict(),
    }


def _required_mapping(
  Data: Mapping[str, Any],
  FieldName: str,
  *,
  Operation: str,
) -> Mapping[str, Any]:
  if FieldName not in Data:
    raise InvalidEngineResponse(
      f"Actor data is missing required field '{FieldName}'.",
      Operation=Operation,
    )
  Value = Data[FieldName]
  if not isinstance(Value, Mapping):
    raise InvalidEngineResponse(
      f"Actor field '{FieldName}' has an invalid type.",
      Operation=Operation,
    )
  return Value


def _finite_number(
  Data: Mapping[str, Any],
  FieldName: str,
  *,
  Operation: str,
) -> float:
  if FieldName not in Data:
    raise InvalidEngineResponse(
      f"Actor transform is missing required field '{FieldName}'.",
      Operation=Operation,
    )
  Value = Data[FieldName]
  if isinstance(Value, bool) or not isinstance(Value, (int, float)):
    raise InvalidEngineResponse(
      f"Actor transform field '{FieldName}' has an invalid type.",
      Operation=Operation,
    )
  Result = float(Value)
  if not math.isfinite(Result):
    raise InvalidEngineResponse(
      f"Actor transform field '{FieldName}' must be finite.",
      Operation=Operation,
    )
  return Result


@dataclass(frozen=True, slots=True)
class ActorTransform:
  """Validated actor transform (3D with Euler angles)."""

  LocationX: float
  LocationY: float
  LocationZ: float
  Pitch: float
  Yaw: float
  Roll: float
  ScaleX: float
  ScaleY: float
  ScaleZ: float

  @property
  def Rotation(Self) -> float:
    return Self.Roll

  @property
  def Scale(Self) -> float:
    return Self.ScaleX

  @classmethod
  def from_mapping(
    Class,
    Data: Mapping[str, Any],
    *,
    Operation: str,
  ) -> ActorTransform:
    Location = _required_mapping(Data, "location", Operation=Operation)
    Rotation = _required_mapping(Data, "rotation", Operation=Operation)
    Scale = _required_mapping(Data, "scale", Operation=Operation)
    return Class(
      LocationX=_finite_number(Location, "x", Operation=Operation),
      LocationY=_finite_number(Location, "y", Operation=Operation),
      LocationZ=_finite_number(Location, "z", Operation=Operation),
      Pitch=_finite_number(Rotation, "pitch", Operation=Operation),
      Yaw=_finite_number(Rotation, "yaw", Operation=Operation),
      Roll=_finite_number(Rotation, "roll", Operation=Operation),
      ScaleX=_finite_number(Scale, "x", Operation=Operation),
      ScaleY=_finite_number(Scale, "y", Operation=Operation),
      ScaleZ=_finite_number(Scale, "z", Operation=Operation),
    )

  def to_dict(Self) -> dict[str, Any]:
    return {
      "location": {"x": Self.LocationX, "y": Self.LocationY, "z": Self.LocationZ},
      "rotation": {"pitch": Self.Pitch, "yaw": Self.Yaw, "roll": Self.Roll},
      "scale": {"x": Self.ScaleX, "y": Self.ScaleY, "z": Self.ScaleZ},
    }


@dataclass(frozen=True, slots=True)
class ActorInfo:
  """Validated common actor data returned by actor APIs."""

  ActorId: int
  InstanceName: str
  ClassName: str
  Transform: ActorTransform

  @classmethod
  def from_mapping(
    Class,
    Data: Mapping[str, Any],
    *,
    Operation: str,
  ) -> ActorInfo:
    for FieldName in ("actorId", "instanceName", "className", "transform"):
      if FieldName not in Data:
        raise InvalidEngineResponse(
          f"Actor data is missing required field '{FieldName}'.",
          Operation=Operation,
        )

    ActorId = Data["actorId"]
    if (
      isinstance(ActorId, bool) or not isinstance(ActorId, int) or not 1 <= ActorId <= MAX_ACTOR_ID
    ):
      raise InvalidEngineResponse(
        "Actor field 'actorId' must be an unsigned 64-bit integer greater than zero.",
        Operation=Operation,
      )

    InstanceName = Data["instanceName"]
    ClassName = Data["className"]
    if not isinstance(InstanceName, str) or not InstanceName:
      raise InvalidEngineResponse(
        "Actor field 'instanceName' must be a non-empty string.",
        Operation=Operation,
      )
    if not isinstance(ClassName, str) or not ClassName:
      raise InvalidEngineResponse(
        "Actor field 'className' must be a non-empty string.",
        Operation=Operation,
      )

    Transform = _required_mapping(Data, "transform", Operation=Operation)
    return Class(
      ActorId=ActorId,
      InstanceName=InstanceName,
      ClassName=ClassName,
      Transform=ActorTransform.from_mapping(Transform, Operation=Operation),
    )

  def to_dict(Self) -> dict[str, Any]:
    return {
      "actorId": Self.ActorId,
      "instanceName": Self.InstanceName,
      "className": Self.ClassName,
      "transform": Self.Transform.to_dict(),
    }


@dataclass(frozen=True, slots=True)
class ActorList:
  """Validated actor collection returned by GET /api/v1/world/actors."""

  SceneName: str
  ActorCount: int
  Actors: tuple[ActorInfo, ...]

  @classmethod
  def from_mapping(
    Class,
    Data: Mapping[str, Any],
    *,
    Operation: str,
  ) -> ActorList:
    RequiredFields = ("sceneName", "actorCount", "actors")
    for FieldName in RequiredFields:
      if FieldName not in Data:
        raise InvalidEngineResponse(
          f"Actor list is missing required field '{FieldName}'.",
          Operation=Operation,
        )

    SceneName = Data["sceneName"]
    ActorCount = Data["actorCount"]
    ActorData = Data["actors"]
    if not isinstance(SceneName, str):
      raise InvalidEngineResponse(
        "Actor list field 'sceneName' has an invalid type.",
        Operation=Operation,
      )
    if isinstance(ActorCount, bool) or not isinstance(ActorCount, int) or ActorCount < 0:
      raise InvalidEngineResponse(
        "Actor list field 'actorCount' must be a non-negative integer.",
        Operation=Operation,
      )
    if not isinstance(ActorData, list):
      raise InvalidEngineResponse(
        "Actor list field 'actors' has an invalid type.",
        Operation=Operation,
      )

    Actors = []
    ActorIds = set()
    for Item in ActorData:
      if not isinstance(Item, Mapping):
        raise InvalidEngineResponse(
          "Actor list contains an invalid actor item.",
          Operation=Operation,
        )
      Actor = ActorInfo.from_mapping(Item, Operation=Operation)
      if Actor.ActorId in ActorIds:
        raise InvalidEngineResponse(
          "Actor list contains duplicate actorId values.",
          Operation=Operation,
        )
      ActorIds.add(Actor.ActorId)
      Actors.append(Actor)

    if ActorCount != len(Actors):
      raise InvalidEngineResponse(
        "Actor list field 'actorCount' does not match the actors array.",
        Operation=Operation,
      )
    return Class(SceneName=SceneName, ActorCount=ActorCount, Actors=tuple(Actors))

  def to_dict(Self) -> dict[str, Any]:
    return {
      "sceneName": Self.SceneName,
      "actorCount": Self.ActorCount,
      "actors": [Actor.to_dict() for Actor in Self.Actors],
    }


@dataclass(frozen=True, slots=True)
class ActorClassInfo:
  """Validated registered actor class data."""

  ClassName: str
  IsGameMode: bool

  @classmethod
  def from_mapping(Class, Data: Mapping[str, Any], *, Operation: str) -> ActorClassInfo:
    ClassName = Data.get("className")
    IsGameMode = Data.get("isGameMode")
    if not isinstance(ClassName, str) or not ClassName:
      raise InvalidEngineResponse(
        "Actor class field 'className' must be a non-empty string.", Operation=Operation
      )
    if not isinstance(IsGameMode, bool):
      raise InvalidEngineResponse(
        "Actor class field 'isGameMode' must be a boolean.", Operation=Operation
      )
    return Class(ClassName, IsGameMode)

  def to_dict(Self) -> dict[str, Any]:
    return {"className": Self.ClassName, "isGameMode": Self.IsGameMode}


@dataclass(frozen=True, slots=True)
class ActorClassList:
  """Validated result returned by GET /actor-classes."""

  Classes: tuple[ActorClassInfo, ...]

  @classmethod
  def from_mapping(Class, Data: Mapping[str, Any], *, Operation: str) -> ActorClassList:
    ClassData = Data.get("classes")
    if not isinstance(ClassData, list):
      raise InvalidEngineResponse(
        "Actor class list field 'classes' must be an array.", Operation=Operation
      )
    Classes = []
    Names = set()
    for Item in ClassData:
      if not isinstance(Item, Mapping):
        raise InvalidEngineResponse(
          "Actor class list contains an invalid item.", Operation=Operation
        )
      Info = ActorClassInfo.from_mapping(Item, Operation=Operation)
      if Info.ClassName in Names:
        raise InvalidEngineResponse(
          "Actor class list contains duplicate class names.", Operation=Operation
        )
      Names.add(Info.ClassName)
      Classes.append(Info)
    return Class(tuple(Classes))

  def to_dict(Self) -> dict[str, Any]:
    return {"classes": [Info.to_dict() for Info in Self.Classes]}


@dataclass(frozen=True, slots=True)
class LevelInfo:
  """Validated registered level data."""

  SceneId: int
  LevelName: str
  LevelPath: str

  @classmethod
  def from_mapping(Class, Data: Mapping[str, Any], *, Operation: str) -> LevelInfo:
    SceneId = Data.get("sceneId")
    LevelName = Data.get("levelName")
    LevelPath = Data.get("levelPath")
    if isinstance(SceneId, bool) or not isinstance(SceneId, int) or SceneId < 1:
      raise InvalidEngineResponse(
        "Level field 'sceneId' must be a positive integer.", Operation=Operation
      )
    if not isinstance(LevelName, str) or not LevelName:
      raise InvalidEngineResponse(
        "Level field 'levelName' must be a non-empty string.", Operation=Operation
      )
    if not isinstance(LevelPath, str) or not LevelPath:
      raise InvalidEngineResponse(
        "Level field 'levelPath' must be a non-empty string.", Operation=Operation
      )
    return Class(SceneId, LevelName, LevelPath)

  def to_dict(Self) -> dict[str, Any]:
    return {"sceneId": Self.SceneId, "levelName": Self.LevelName, "levelPath": Self.LevelPath}


@dataclass(frozen=True, slots=True)
class LevelList:
  """Validated result returned by GET /levels."""

  Levels: tuple[LevelInfo, ...]

  @classmethod
  def from_mapping(Class, Data: Mapping[str, Any], *, Operation: str) -> LevelList:
    LevelData = Data.get("levels")
    if not isinstance(LevelData, list):
      raise InvalidEngineResponse(
        "Level list field 'levels' must be an array.", Operation=Operation
      )
    Levels = []
    SceneIds = set()
    for Item in LevelData:
      if not isinstance(Item, Mapping):
        raise InvalidEngineResponse("Level list contains an invalid item.", Operation=Operation)
      Info = LevelInfo.from_mapping(Item, Operation=Operation)
      if Info.SceneId in SceneIds:
        raise InvalidEngineResponse("Level list contains duplicate scene IDs.", Operation=Operation)
      SceneIds.add(Info.SceneId)
      Levels.append(Info)
    return Class(tuple(Levels))

  def to_dict(Self) -> dict[str, Any]:
    return {"levels": [Info.to_dict() for Info in Self.Levels]}


@dataclass(frozen=True, slots=True)
class ActorMethodInfo:
  """Validated actor method descriptor."""

  Name: str
  Description: str
  InputSchema: dict[str, object]

  @classmethod
  def from_mapping(
    Class,
    Data: Mapping[str, Any],
    *,
    Operation: str,
  ) -> ActorMethodInfo:
    Name = Data.get("name")
    Description = Data.get("description")
    InputSchema = Data.get("inputSchema")
    if not isinstance(Name, str) or not AUTOMATION_NAME_PATTERN.fullmatch(Name):
      raise InvalidEngineResponse(
        "Actor method field 'name' is invalid.",
        Operation=Operation,
      )
    if not isinstance(Description, str) or not Description:
      raise InvalidEngineResponse(
        "Actor method field 'description' must be a non-empty string.",
        Operation=Operation,
      )
    if not isinstance(InputSchema, dict):
      raise InvalidEngineResponse(
        "Actor method field 'inputSchema' must be an object.",
        Operation=Operation,
      )
    return Class(Name, Description, dict(InputSchema))

  def to_dict(Self) -> dict[str, Any]:
    return {
      "name": Self.Name,
      "description": Self.Description,
      "inputSchema": Self.InputSchema,
    }


@dataclass(frozen=True, slots=True)
class ActorMethodList:
  """Validated result returned by GET /world/actors/{actorId}/methods."""

  ActorId: int
  ClassName: str
  Methods: tuple[ActorMethodInfo, ...]

  @classmethod
  def from_mapping(
    Class,
    Data: Mapping[str, Any],
    *,
    Operation: str,
  ) -> ActorMethodList:
    ActorId = Data.get("actorId")
    ClassName = Data.get("className")
    MethodData = Data.get("methods")
    if (
      isinstance(ActorId, bool) or not isinstance(ActorId, int) or not 1 <= ActorId <= MAX_ACTOR_ID
    ):
      raise InvalidEngineResponse(
        "Actor method list field 'actorId' is invalid.",
        Operation=Operation,
      )
    if not isinstance(ClassName, str) or not ClassName:
      raise InvalidEngineResponse(
        "Actor method list field 'className' must be a non-empty string.",
        Operation=Operation,
      )
    if not isinstance(MethodData, list):
      raise InvalidEngineResponse(
        "Actor method list field 'methods' must be an array.",
        Operation=Operation,
      )

    Methods = []
    MethodNames = set()
    for Item in MethodData:
      if not isinstance(Item, Mapping):
        raise InvalidEngineResponse(
          "Actor method list contains an invalid item.",
          Operation=Operation,
        )
      Method = ActorMethodInfo.from_mapping(Item, Operation=Operation)
      if Method.Name in MethodNames:
        raise InvalidEngineResponse(
          "Actor method list contains duplicate names.",
          Operation=Operation,
        )
      MethodNames.add(Method.Name)
      Methods.append(Method)
    return Class(ActorId, ClassName, tuple(Methods))

  def to_dict(Self) -> dict[str, Any]:
    return {
      "actorId": Self.ActorId,
      "className": Self.ClassName,
      "methods": [Method.to_dict() for Method in Self.Methods],
    }


@dataclass(frozen=True, slots=True)
class ActorClassMethodList:
  """Validated result returned by GET /actor-classes/{className}/methods."""

  ClassName: str
  Methods: tuple[ActorMethodInfo, ...]

  @classmethod
  def from_mapping(Class, Data: Mapping[str, Any], *, Operation: str) -> ActorClassMethodList:
    ClassName = Data.get("className")
    MethodData = Data.get("methods")
    if not isinstance(ClassName, str) or not ClassName:
      raise InvalidEngineResponse(
        "Actor class method list field 'className' must be a non-empty string.",
        Operation=Operation,
      )
    if not isinstance(MethodData, list):
      raise InvalidEngineResponse(
        "Actor class method list field 'methods' must be an array.",
        Operation=Operation,
      )
    Methods = []
    Names = set()
    for Item in MethodData:
      if not isinstance(Item, Mapping):
        raise InvalidEngineResponse(
          "Actor class method list contains an invalid item.", Operation=Operation
        )
      Method = ActorMethodInfo.from_mapping(Item, Operation=Operation)
      if Method.Name in Names:
        raise InvalidEngineResponse(
          "Actor class method list contains duplicate names.", Operation=Operation
        )
      Names.add(Method.Name)
      Methods.append(Method)
    return Class(ClassName, tuple(Methods))

  def to_dict(Self) -> dict[str, Any]:
    return {
      "className": Self.ClassName,
      "methods": [Method.to_dict() for Method in Self.Methods],
    }


@dataclass(frozen=True, slots=True)
class ActorMethodResult:
  """Validated result returned by invoking a registered actor method."""

  ActorId: int
  ClassName: str
  MethodName: str
  Result: object

  @classmethod
  def from_mapping(
    Class,
    Data: Mapping[str, Any],
    *,
    Operation: str,
    ExpectedActorId: int,
    ExpectedMethodName: str,
  ) -> ActorMethodResult:
    ActorId = Data.get("actorId")
    ClassName = Data.get("className")
    MethodName = Data.get("methodName")
    if ActorId != ExpectedActorId or isinstance(ActorId, bool):
      raise InvalidEngineResponse(
        "Actor method result field 'actorId' does not match the request.",
        Operation=Operation,
      )
    if not isinstance(ClassName, str) or not ClassName:
      raise InvalidEngineResponse(
        "Actor method result field 'className' must be a non-empty string.",
        Operation=Operation,
      )
    if MethodName != ExpectedMethodName:
      raise InvalidEngineResponse(
        "Actor method result field 'methodName' does not match the request.",
        Operation=Operation,
      )
    if "result" not in Data:
      raise InvalidEngineResponse(
        "Actor method result is missing field 'result'.",
        Operation=Operation,
      )
    return Class(ActorId, ClassName, MethodName, Data["result"])

  def to_dict(Self) -> dict[str, Any]:
    return {
      "actorId": Self.ActorId,
      "className": Self.ClassName,
      "methodName": Self.MethodName,
      "result": Self.Result,
    }


@dataclass(frozen=True, slots=True)
class SystemCommandInfo:
  """Validated system command descriptor."""

  Name: str
  Description: str
  InputSchema: dict[str, object]

  @classmethod
  def from_mapping(
    Class,
    Data: Mapping[str, Any],
    *,
    Operation: str,
  ) -> SystemCommandInfo:
    Name = Data.get("name")
    Description = Data.get("description")
    InputSchema = Data.get("inputSchema")
    if not isinstance(Name, str) or not AUTOMATION_NAME_PATTERN.fullmatch(Name):
      raise InvalidEngineResponse(
        "System command field 'name' is invalid.",
        Operation=Operation,
      )
    if not isinstance(Description, str) or not Description:
      raise InvalidEngineResponse(
        "System command field 'description' must be a non-empty string.",
        Operation=Operation,
      )
    if not isinstance(InputSchema, dict):
      raise InvalidEngineResponse(
        "System command field 'inputSchema' must be an object.",
        Operation=Operation,
      )
    return Class(Name, Description, dict(InputSchema))

  def to_dict(Self) -> dict[str, Any]:
    return {
      "name": Self.Name,
      "description": Self.Description,
      "inputSchema": Self.InputSchema,
    }


@dataclass(frozen=True, slots=True)
class SystemCommandList:
  """Validated result returned by GET /system/commands."""

  Commands: tuple[SystemCommandInfo, ...]

  @classmethod
  def from_mapping(
    Class,
    Data: Mapping[str, Any],
    *,
    Operation: str,
  ) -> SystemCommandList:
    CommandData = Data.get("commands")
    if not isinstance(CommandData, list):
      raise InvalidEngineResponse(
        "System command list field 'commands' must be an array.",
        Operation=Operation,
      )

    Commands = []
    CommandNames = set()
    for Item in CommandData:
      if not isinstance(Item, Mapping):
        raise InvalidEngineResponse(
          "System command list contains an invalid item.",
          Operation=Operation,
        )
      Command = SystemCommandInfo.from_mapping(Item, Operation=Operation)
      if Command.Name in CommandNames:
        raise InvalidEngineResponse(
          "System command list contains duplicate names.",
          Operation=Operation,
        )
      CommandNames.add(Command.Name)
      Commands.append(Command)
    return Class(tuple(Commands))

  def to_dict(Self) -> dict[str, Any]:
    return {"commands": [Command.to_dict() for Command in Self.Commands]}


@dataclass(frozen=True, slots=True)
class SystemCommandResult:
  """Validated result returned by executing a system command."""

  CommandName: str
  Result: object

  @classmethod
  def from_mapping(
    Class,
    Data: Mapping[str, Any],
    *,
    Operation: str,
    ExpectedCommandName: str,
  ) -> SystemCommandResult:
    CommandName = Data.get("commandName")
    if CommandName != ExpectedCommandName:
      raise InvalidEngineResponse(
        "System command result field 'commandName' does not match the request.",
        Operation=Operation,
      )
    if "result" not in Data:
      raise InvalidEngineResponse(
        "System command result is missing field 'result'.",
        Operation=Operation,
      )
    return Class(CommandName, Data["result"])

  def to_dict(Self) -> dict[str, Any]:
    return {
      "commandName": Self.CommandName,
      "result": Self.Result,
    }


@dataclass(frozen=True, slots=True)
class ActorComponentInfo:
  ComponentId: int
  Name: str
  ClassName: str
  Registered: bool
  PendingDestroy: bool
  Replicates: bool
  NetworkId: int

  @classmethod
  def from_mapping(Class, Data: Mapping[str, Any], *, Operation: str) -> ActorComponentInfo:
    Fields = (
      "componentId",
      "name",
      "className",
      "registered",
      "pendingDestroy",
      "replicates",
      "networkId",
    )
    if any(Field not in Data for Field in Fields):
      raise InvalidEngineResponse(
        "Actor component data is missing required fields.", Operation=Operation
      )
    if (
      isinstance(Data["componentId"], bool)
      or not isinstance(Data["componentId"], int)
      or Data["componentId"] < 0
    ):
      raise InvalidEngineResponse(
        "Actor component field 'componentId' is invalid.", Operation=Operation
      )
    if (
      isinstance(Data["networkId"], bool)
      or not isinstance(Data["networkId"], int)
      or Data["networkId"] < 0
    ):
      raise InvalidEngineResponse(
        "Actor component field 'networkId' is invalid.", Operation=Operation
      )
    if not all(isinstance(Data[Field], str) and Data[Field] for Field in ("name", "className")):
      raise InvalidEngineResponse(
        "Actor component name fields must be non-empty strings.", Operation=Operation
      )
    if not all(
      isinstance(Data[Field], bool) for Field in ("registered", "pendingDestroy", "replicates")
    ):
      raise InvalidEngineResponse(
        "Actor component state fields must be booleans.", Operation=Operation
      )
    return Class(
      Data["componentId"],
      Data["name"],
      Data["className"],
      Data["registered"],
      Data["pendingDestroy"],
      Data["replicates"],
      Data["networkId"],
    )

  def to_dict(Self) -> dict[str, Any]:
    return {
      "componentId": Self.ComponentId,
      "name": Self.Name,
      "className": Self.ClassName,
      "registered": Self.Registered,
      "pendingDestroy": Self.PendingDestroy,
      "replicates": Self.Replicates,
      "networkId": Self.NetworkId,
    }


@dataclass(frozen=True, slots=True)
class ActorComponentList:
  ActorId: int
  ClassName: str
  Components: tuple[ActorComponentInfo, ...]

  @classmethod
  def from_mapping(Class, Data: Mapping[str, Any], *, Operation: str) -> ActorComponentList:
    ActorId = Data.get("actorId")
    ClassName = Data.get("className")
    Items = Data.get("components")
    if (
      isinstance(ActorId, bool) or not isinstance(ActorId, int) or not 1 <= ActorId <= MAX_ACTOR_ID
    ):
      raise InvalidEngineResponse(
        "Actor component list field 'actorId' is invalid.", Operation=Operation
      )
    if not isinstance(ClassName, str) or not ClassName or not isinstance(Items, list):
      raise InvalidEngineResponse("Actor component list fields are invalid.", Operation=Operation)
    Components = []
    for Item in Items:
      if not isinstance(Item, Mapping):
        raise InvalidEngineResponse(
          "Actor component list contains an invalid item.", Operation=Operation
        )
      Components.append(ActorComponentInfo.from_mapping(Item, Operation=Operation))
    return Class(ActorId, ClassName, tuple(Components))

  def to_dict(Self) -> dict[str, Any]:
    return {
      "actorId": Self.ActorId,
      "className": Self.ClassName,
      "components": [Item.to_dict() for Item in Self.Components],
    }


def _optional_finite_number(Value: object, FieldName: str) -> float | None:
  if Value is None:
    return None
  if isinstance(Value, bool) or not isinstance(Value, (int, float)):
    raise ValueError(f"{FieldName} must be a number.")
  Result = float(Value)
  if not math.isfinite(Result):
    raise ValueError(f"{FieldName} must be finite.")
  return Result


@dataclass(frozen=True, slots=True)
class TransformPatch:
  """Validated transform values for PATCH /world/actors/{actorId}/transform."""

  Location: Mapping[str, float] | None = None
  Rotation: Mapping[str, float] | float | None = None
  Scale: Mapping[str, float] | float | None = None
  LocationX: float | None = None
  LocationY: float | None = None
  LocationZ: float | None = None
  Pitch: float | None = None
  Yaw: float | None = None
  Roll: float | None = None
  ScaleX: float | None = None
  ScaleY: float | None = None
  ScaleZ: float | None = None

  def __post_init__(Self) -> None:
    LocDict: dict[str, float] = {}
    if Self.Location is not None:
      if not isinstance(Self.Location, Mapping):
        raise ValueError("location must be an object.")
      for Key in ("x", "y", "z"):
        if Key in Self.Location:
          LocDict[Key] = _finite_number(Self.Location, Key, Operation="transform patch")
    if Self.LocationX is not None:
      LocDict["x"] = _optional_finite_number(Self.LocationX, "location_x")  # type: ignore[assignment]
    if Self.LocationY is not None:
      LocDict["y"] = _optional_finite_number(Self.LocationY, "location_y")  # type: ignore[assignment]
    if Self.LocationZ is not None:
      LocDict["z"] = _optional_finite_number(Self.LocationZ, "location_z")  # type: ignore[assignment]

    RotVal: dict[str, float] | float | None = None
    if Self.Rotation is not None:
      if isinstance(Self.Rotation, (int, float)) and not isinstance(Self.Rotation, bool):
        RotVal = _finite_number(
          {"rotation": Self.Rotation}, "rotation", Operation="transform patch"
        )
      elif isinstance(Self.Rotation, Mapping):
        RotDict: dict[str, float] = {}
        for Key in ("pitch", "yaw", "roll", "x", "y", "z"):
          if Key in Self.Rotation:
            RotDict[Key] = _finite_number(Self.Rotation, Key, Operation="transform patch")
        RotVal = RotDict
      else:
        raise ValueError("rotation must be a number or an object.")
    RotDictCombined: dict[str, float] = dict(RotVal) if isinstance(RotVal, dict) else {}
    if Self.Pitch is not None:
      RotDictCombined["pitch"] = _optional_finite_number(Self.Pitch, "pitch")  # type: ignore[assignment]
    if Self.Yaw is not None:
      RotDictCombined["yaw"] = _optional_finite_number(Self.Yaw, "yaw")  # type: ignore[assignment]
    if Self.Roll is not None:
      RotDictCombined["roll"] = _optional_finite_number(Self.Roll, "roll")  # type: ignore[assignment]
    if RotDictCombined:
      RotVal = RotDictCombined

    ScaleVal: dict[str, float] | float | None = None
    if Self.Scale is not None:
      if isinstance(Self.Scale, (int, float)) and not isinstance(Self.Scale, bool):
        Val = _finite_number({"scale": Self.Scale}, "scale", Operation="transform patch")
        if Val <= 0.0:
          raise ValueError("scale must be greater than zero.")
        ScaleVal = Val
      elif isinstance(Self.Scale, Mapping):
        ScaleDict: dict[str, float] = {}
        for Key in ("x", "y", "z"):
          if Key in Self.Scale:
            Val = _finite_number(Self.Scale, Key, Operation="transform patch")
            if Val <= 0.0:
              raise ValueError(f"scale {Key} must be greater than zero.")
            ScaleDict[Key] = Val
        ScaleVal = ScaleDict
      else:
        raise ValueError("scale must be a number or an object.")
    ScaleDictCombined: dict[str, float] = dict(ScaleVal) if isinstance(ScaleVal, dict) else {}
    if Self.ScaleX is not None:
      Val = _optional_finite_number(Self.ScaleX, "scale_x")
      if Val is not None and Val <= 0.0:
        raise ValueError("scale_x must be greater than zero.")
      if Val is not None:
        ScaleDictCombined["x"] = Val
    if Self.ScaleY is not None:
      Val = _optional_finite_number(Self.ScaleY, "scale_y")
      if Val is not None and Val <= 0.0:
        raise ValueError("scale_y must be greater than zero.")
      if Val is not None:
        ScaleDictCombined["y"] = Val
    if Self.ScaleZ is not None:
      Val = _optional_finite_number(Self.ScaleZ, "scale_z")
      if Val is not None and Val <= 0.0:
        raise ValueError("scale_z must be greater than zero.")
      if Val is not None:
        ScaleDictCombined["z"] = Val
    if ScaleDictCombined:
      ScaleVal = ScaleDictCombined

    if not LocDict and RotVal is None and ScaleVal is None:
      raise ValueError("At least one transform value must be provided.")

    object.__setattr__(Self, "Location", LocDict if LocDict else None)
    object.__setattr__(Self, "Rotation", RotVal)
    object.__setattr__(Self, "Scale", ScaleVal)

  def to_dict(Self) -> dict[str, Any]:
    Result: dict[str, Any] = {}
    if Self.Location:
      Result["location"] = dict(Self.Location)
    if Self.Rotation is not None:
      Result["rotation"] = dict(Self.Rotation) if isinstance(Self.Rotation, dict) else Self.Rotation
    if Self.Scale is not None:
      Result["scale"] = dict(Self.Scale) if isinstance(Self.Scale, dict) else Self.Scale
    return Result


@dataclass(frozen=True, slots=True)
class DestroyActorResult:
  """Validated result returned by DELETE /world/actors/{actorId}."""

  ActorId: int
  PendingDestroy: bool

  @classmethod
  def from_mapping(
    Class,
    Data: Mapping[str, Any],
    *,
    Operation: str,
  ) -> DestroyActorResult:
    ActorId = Data.get("actorId")
    PendingDestroy = Data.get("pendingDestroy")
    if (
      isinstance(ActorId, bool) or not isinstance(ActorId, int) or not 1 <= ActorId <= MAX_ACTOR_ID
    ):
      raise InvalidEngineResponse(
        "Destroy result field 'actorId' must be an unsigned 64-bit integer greater than zero.",
        Operation=Operation,
      )
    if PendingDestroy is not True:
      raise InvalidEngineResponse(
        "Destroy result field 'pendingDestroy' must be true.",
        Operation=Operation,
      )
    return Class(ActorId=ActorId, PendingDestroy=PendingDestroy)

  def to_dict(Self) -> dict[str, Any]:
    return {
      "actorId": Self.ActorId,
      "pendingDestroy": Self.PendingDestroy,
    }


@dataclass(frozen=True, slots=True)
class LogEntry:
  """Validated in-memory engine log entry."""

  Sequence: int
  Timestamp: str
  Level: str
  Category: str
  Message: str

  @classmethod
  def from_mapping(
    Class,
    Data: Mapping[str, Any],
    *,
    Operation: str,
  ) -> LogEntry:
    RequiredFields = ("sequence", "timestamp", "level", "category", "message")
    for FieldName in RequiredFields:
      if FieldName not in Data:
        raise InvalidEngineResponse(
          f"Log entry is missing required field '{FieldName}'.",
          Operation=Operation,
        )

    Sequence = Data["sequence"]
    if (
      isinstance(Sequence, bool)
      or not isinstance(Sequence, int)
      or not 1 <= Sequence <= MAX_ACTOR_ID
    ):
      raise InvalidEngineResponse(
        "Log entry field 'sequence' must be an unsigned 64-bit integer greater than zero.",
        Operation=Operation,
      )

    Timestamp = Data["timestamp"]
    Level = Data["level"]
    Category = Data["category"]
    Message = Data["message"]
    if not isinstance(Timestamp, str) or not Timestamp:
      raise InvalidEngineResponse(
        "Log entry field 'timestamp' must be a non-empty string.",
        Operation=Operation,
      )
    if not isinstance(Level, str) or Level not in LOG_LEVELS:
      raise InvalidEngineResponse(
        "Log entry field 'level' is invalid.",
        Operation=Operation,
      )
    if not isinstance(Category, str):
      raise InvalidEngineResponse(
        "Log entry field 'category' must be a string.",
        Operation=Operation,
      )
    if not isinstance(Message, str):
      raise InvalidEngineResponse(
        "Log entry field 'message' must be a string.",
        Operation=Operation,
      )
    return Class(Sequence, Timestamp, Level, Category, Message)

  def to_dict(Self) -> dict[str, Any]:
    return {
      "sequence": Self.Sequence,
      "timestamp": Self.Timestamp,
      "level": Self.Level,
      "category": Self.Category,
      "message": Self.Message,
    }


def _uint64_field(Data: Mapping[str, Any], FieldName: str, Operation: str) -> int:
  Value = Data.get(FieldName)
  if isinstance(Value, bool) or not isinstance(Value, int) or not 0 <= Value <= MAX_ACTOR_ID:
    raise InvalidEngineResponse(
      f"Recent logs field '{FieldName}' must be an unsigned 64-bit integer.",
      Operation=Operation,
    )
  return Value


@dataclass(frozen=True, slots=True)
class RecentLogs:
  """Validated result returned by GET /api/v1/logs/recent."""

  Entries: tuple[LogEntry, ...]
  Count: int
  OldestAvailableSequence: int
  LatestSequence: int
  NextAfterSequence: int
  DroppedEntries: int
  HistoryLost: bool
  HasMore: bool

  @classmethod
  def from_mapping(
    Class,
    Data: Mapping[str, Any],
    *,
    Operation: str,
  ) -> RecentLogs:
    RequiredFields = (
      "entries",
      "count",
      "oldestAvailableSequence",
      "latestSequence",
      "nextAfterSequence",
      "droppedEntries",
      "historyLost",
      "hasMore",
    )
    for FieldName in RequiredFields:
      if FieldName not in Data:
        raise InvalidEngineResponse(
          f"Recent logs data is missing required field '{FieldName}'.",
          Operation=Operation,
        )

    EntryData = Data["entries"]
    Count = Data["count"]
    if not isinstance(EntryData, list):
      raise InvalidEngineResponse(
        "Recent logs field 'entries' must be an array.",
        Operation=Operation,
      )
    if isinstance(Count, bool) or not isinstance(Count, int) or Count < 0:
      raise InvalidEngineResponse(
        "Recent logs field 'count' must be a non-negative integer.",
        Operation=Operation,
      )

    Entries = []
    PreviousSequence = 0
    for Item in EntryData:
      if not isinstance(Item, Mapping):
        raise InvalidEngineResponse(
          "Recent logs contains an invalid entry.",
          Operation=Operation,
        )
      Entry = LogEntry.from_mapping(Item, Operation=Operation)
      if Entry.Sequence <= PreviousSequence:
        raise InvalidEngineResponse(
          "Recent log sequences must be strictly increasing.",
          Operation=Operation,
        )
      PreviousSequence = Entry.Sequence
      Entries.append(Entry)
    if Count != len(Entries):
      raise InvalidEngineResponse(
        "Recent logs field 'count' does not match the entries array.",
        Operation=Operation,
      )

    HistoryLost = Data["historyLost"]
    HasMore = Data["hasMore"]
    if not isinstance(HistoryLost, bool) or not isinstance(HasMore, bool):
      raise InvalidEngineResponse(
        "Recent logs history flags must be boolean values.",
        Operation=Operation,
      )

    return Class(
      Entries=tuple(Entries),
      Count=Count,
      OldestAvailableSequence=_uint64_field(
        Data,
        "oldestAvailableSequence",
        Operation,
      ),
      LatestSequence=_uint64_field(Data, "latestSequence", Operation),
      NextAfterSequence=_uint64_field(Data, "nextAfterSequence", Operation),
      DroppedEntries=_uint64_field(Data, "droppedEntries", Operation),
      HistoryLost=HistoryLost,
      HasMore=HasMore,
    )

  def to_dict(Self) -> dict[str, Any]:
    return {
      "entries": [Entry.to_dict() for Entry in Self.Entries],
      "count": Self.Count,
      "oldestAvailableSequence": Self.OldestAvailableSequence,
      "latestSequence": Self.LatestSequence,
      "nextAfterSequence": Self.NextAfterSequence,
      "droppedEntries": Self.DroppedEntries,
      "historyLost": Self.HistoryLost,
      "hasMore": Self.HasMore,
    }


@dataclass(frozen=True, slots=True)
class EngineOperation:
  """Accepted operation; update completion is independent of its HTTP request."""

  OperationId: str
  Kind: str
  Status: str
  RequestedCount: int
  CompletedCount: int
  StartUpdate: int
  EndUpdate: int | None
  Reason: str

  @property
  def IsTerminal(Self) -> bool:
    return Self.Status in {"completed", "cancelled", "failed"}

  @classmethod
  def from_mapping(Class, Data: Mapping[str, Any], *, Operation: str) -> EngineOperation:
    if not isinstance(Data, Mapping):
      raise InvalidEngineResponse("Operation result must be an object.", Operation=Operation)
    OperationId = Data.get("operationId")
    Kind = Data.get("kind")
    Status = Data.get("status")
    Reason = Data.get("reason")
    if (
      not isinstance(OperationId, str)
      or not OperationId
      or Kind not in ("step", "stop", "level")
      or Status not in ("pending", "running", "completed", "cancelled", "failed")
      or not isinstance(Reason, str)
    ):
      raise InvalidEngineResponse("Invalid operation identity or status.", Operation=Operation)
    for Field in ("requestedCount", "completedCount", "startUpdate"):
      if type(Data.get(Field)) is not int or Data[Field] < 0:
        raise InvalidEngineResponse(f"Invalid operation field '{Field}'.", Operation=Operation)
    EndUpdate = Data.get("endUpdate")
    if EndUpdate is not None and (type(EndUpdate) is not int or EndUpdate < Data["startUpdate"]):
      raise InvalidEngineResponse("Invalid operation endUpdate.", Operation=Operation)
    if Data["completedCount"] > Data["requestedCount"] or (
      Status in ("completed", "cancelled", "failed")
    ) != (EndUpdate is not None):
      raise InvalidEngineResponse("Inconsistent operation progress.", Operation=Operation)
    return Class(
      OperationId,
      Kind,
      Status,
      Data["requestedCount"],
      Data["completedCount"],
      Data["startUpdate"],
      EndUpdate,
      Reason,
    )

  def to_dict(Self) -> dict[str, Any]:
    return {
      "operationId": Self.OperationId,
      "kind": Self.Kind,
      "status": Self.Status,
      "requestedCount": Self.RequestedCount,
      "completedCount": Self.CompletedCount,
      "startUpdate": Self.StartUpdate,
      "endUpdate": Self.EndUpdate,
      "reason": Self.Reason,
    }


@dataclass(frozen=True, slots=True)
class Screenshot:
  """A PNG of the last frame drawn by the engine."""

  Png: bytes
  Width: int
  Height: int
  CompletedEngineUpdates: int

  @classmethod
  def from_response(Class, Png: bytes, Headers: Mapping[str, str], *, Operation: str) -> Screenshot:
    if not Png.startswith(PNG_SIGNATURE):
      raise InvalidEngineResponse("The screenshot is not a PNG image.", Operation=Operation)
    Values: list[int] = []
    for Name in (
      "x-broccoli-width",
      "x-broccoli-height",
      "x-broccoli-completed-engine-updates",
    ):
      Value = Headers.get(Name, "")
      if not (Value.isascii() and Value.isdigit()):
        raise InvalidEngineResponse(
          f"The screenshot response header '{Name}' must be an unsigned integer.",
          Operation=Operation,
        )
      Values.append(int(Value))
    return Class(Png, *Values)
