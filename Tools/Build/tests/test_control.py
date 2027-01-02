from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pytest
from broccoli_build import cli, control
from broccoli_control import Screenshot
from broccoli_control.errors import EngineApiError


class FakeResult:
  def __init__(Self, Value: dict[str, object]) -> None:
    Self.Value = Value

  def to_dict(Self) -> dict[str, object]:
    return Self.Value


class FakeControlClient:
  def __init__(Self) -> None:
    Self.Calls: list[tuple[str, tuple[object, ...], dict[str, object]]] = []

  def get_actors(Self) -> FakeResult:
    Self.Calls.append(("get_actors", (), {}))
    return FakeResult({"actors": []})

  def spawn_actor(Self, ClassName: str, **Arguments: object) -> FakeResult:
    Self.Calls.append(("spawn_actor", (ClassName,), Arguments))
    return FakeResult({"actorId": 7})

  def invoke_actor_method(
    Self, ActorId: int, MethodName: str, *, Arguments: dict[str, object]
  ) -> FakeResult:
    Self.Calls.append(("invoke_actor_method", (ActorId, MethodName), {"Arguments": Arguments}))
    return FakeResult({"actorId": ActorId, "methodName": MethodName})

  def stop_engine_update(Self) -> FakeResult:
    Self.Calls.append(("stop_engine_update", (), {}))
    return FakeResult({"operationId": "8", "status": "completed"})

  def start_engine_update(Self) -> FakeResult:
    Self.Calls.append(("start_engine_update", (), {}))
    return FakeResult({"engineUpdate": "running"})

  def step_engine_update(Self, Count: int) -> FakeResult:
    Self.Calls.append(("step_engine_update", (Count,), {}))
    return FakeResult({"operationId": "9", "requestedCount": Count})

  def send_input(Self, Inputs: list[dict[str, object]]) -> FakeResult:
    Self.Calls.append(("send_input", (Inputs,), {}))
    return FakeResult({"updatesUntilIdle": 31, "continued": []})

  def release_input(Self) -> FakeResult:
    Self.Calls.append(("release_input", (), {}))
    return FakeResult({"owner": "releasing"})

  def capture_screenshot(Self, *, IncludeEditor: bool) -> Screenshot:
    Self.Calls.append(("capture_screenshot", (), {"IncludeEditor": IncludeEditor}))
    return Screenshot(b"png", 1920, 1080, 30)

  def get_operation_status(Self, OperationId: str) -> FakeResult:
    Self.Calls.append(("get_operation_status", (OperationId,), {}))
    return FakeResult({"operationId": OperationId, "status": "completed"})


def TestSpawnActorDispatchesOnlyThroughControlClient() -> None:
  Client = FakeControlClient()
  Arguments = control.CreateParser().parse_args(
    ["spawn-actor", "ADoorActor", "--x", "12", "--name", "Door01"]
  )

  Result = control.Dispatch(Client, Arguments)  # type: ignore[arg-type]

  assert Result == {"actorId": 7}
  assert Client.Calls == [
    (
      "spawn_actor",
      ("ADoorActor",),
      {
        "Location": None,
        "Rotation": None,
        "Scale": None,
        "LocationX": 12.0,
        "LocationY": None,
        "LocationZ": None,
        "Pitch": None,
        "Yaw": None,
        "Roll": None,
        "ScaleX": None,
        "ScaleY": None,
        "ScaleZ": None,
        "InstanceName": "Door01",
      },
    )
  ]


def TestCallDispatchesJsonArguments() -> None:
  Client = FakeControlClient()
  Arguments = control.CreateParser().parse_args(
    ["call", "42", "open_door", "--arguments", '{"force":true}']
  )

  Result = control.Dispatch(Client, Arguments)  # type: ignore[arg-type]

  assert Result == {"actorId": 42, "methodName": "open_door"}
  assert Client.Calls == [
    ("invoke_actor_method", (42, "open_door"), {"Arguments": {"force": True}})
  ]


def TestUpdateOperationCommandsDispatchThroughControlClient() -> None:
  Client = FakeControlClient()
  Cases = [
    (["stop-engine-update"], {"operationId": "8", "status": "completed"}),
    (["start-engine-update"], {"engineUpdate": "running"}),
    (["step-engine-update", "3"], {"operationId": "9", "requestedCount": 3}),
    (["operation-status", "9"], {"operationId": "9", "status": "completed"}),
  ]

  for Tokens, Expected in Cases:
    Arguments = control.CreateParser().parse_args(Tokens)
    assert control.Dispatch(Client, Arguments) == Expected  # type: ignore[arg-type]

  assert Client.Calls == [
    ("stop_engine_update", (), {}),
    ("start_engine_update", (), {}),
    ("step_engine_update", (3,), {}),
    ("get_operation_status", ("9",), {}),
  ]


def TestInputCommandsDispatchThroughControlClient() -> None:
  Client = FakeControlClient()
  Parser = control.CreateParser()
  Sent = Parser.parse_args(
    [
      "send-input",
      "W:30",
      "Space:1@10",
      "F",
      "MousePosition=960,540@3",
      "MouseWheel=-1",
      "GamepadLeftX=-0.5:30@5",
    ]
  )

  assert control.Dispatch(Client, Sent) == {  # type: ignore[arg-type]
    "updatesUntilIdle": 31,
    "continued": [],
  }
  control.Dispatch(Client, Parser.parse_args(["send-input"]))  # type: ignore[arg-type]
  Released = Parser.parse_args(["release-input"])
  assert control.Dispatch(Client, Released) == {"owner": "releasing"}  # type: ignore[arg-type]
  assert Client.Calls == [
    (
      "send_input",
      (
        [
          {"input": "W", "updates": 30},
          {"input": "Space", "at": 10, "updates": 1},
          {"input": "F"},
          {"input": "MousePosition", "at": 3, "x": 960, "y": 540},
          {"input": "MouseWheel", "value": -1.0},
          {"input": "GamepadLeftX", "at": 5, "updates": 30, "value": -0.5},
        ],
      ),
      {},
    ),
    ("send_input", ([],), {}),
    ("release_input", (), {}),
  ]


@pytest.mark.parametrize(
  "Text",
  ["", "W:", "W:-1", "W@", "W:1.5", "W:1:2", "MousePosition=1", "MousePosition=1.5,2", "A=nan"],
)
def TestMalformedInputIsRejectedBeforeConnecting(Text: str, capsys) -> None:  # type: ignore[no-untyped-def]
  with pytest.raises(SystemExit):
    control.CreateParser().parse_args(["send-input", Text])
  assert "Invalid" in capsys.readouterr().err


def TestRunPrintsCompactJson(monkeypatch, capsys, tmp_path) -> None:  # type: ignore[no-untyped-def]
  class ContextClient(FakeControlClient):
    def __init__(Self, _Config: object) -> None:
      super().__init__()

    def __enter__(Self) -> ContextClient:
      return Self

    def __exit__(Self, *_: object) -> None:
      return None

  monkeypatch.setattr(control, "ControlClient", ContextClient)
  monkeypatch.setattr(control, "ResolveControlConfig", lambda *_: object())

  assert control.Run(["actors"], tmp_path) == 0

  assert json.loads(capsys.readouterr().out) == {"actors": []}


def TestSetTransformRequiresAtLeastOneValue() -> None:
  Client = FakeControlClient()
  Arguments = control.CreateParser().parse_args(["set-transform", "42"])

  try:
    control.Dispatch(Client, Arguments)  # type: ignore[arg-type]
  except ValueError as Error:
    assert str(Error) == "Specify at least one transform value."
  else:
    raise AssertionError("set-transform accepted no transform values")


def TestResolveRegistrationSelectsTheOnlyLiveEngine(monkeypatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
  ExecutablePath = tmp_path / "Bin" / "Game-game.exe"
  RegistrationDirectory = ExecutablePath.parent / "control"
  RegistrationDirectory.mkdir(parents=True)
  (RegistrationDirectory / "12340.json").write_text('{"pid":12340,"port":39100}', encoding="utf-8")
  monkeypatch.setattr(control, "_GetProcessExecutablePath", lambda _: ExecutablePath)

  Registration = control.ResolveRegistration(ExecutablePath, None)

  assert Registration == control.ControlRegistration(12340, 39100)


def TestResolveRegistrationIgnoresStaleRegistrations(monkeypatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
  ExecutablePath = tmp_path / "Bin" / "Game-game.exe"
  RegistrationDirectory = ExecutablePath.parent / "control"
  RegistrationDirectory.mkdir(parents=True)
  (RegistrationDirectory / "12340.json").write_text('{"pid":12340,"port":39100}', encoding="utf-8")
  (RegistrationDirectory / "18520.json").write_text('{"pid":18520,"port":39101}', encoding="utf-8")
  monkeypatch.setattr(
    control,
    "_GetProcessExecutablePath",
    lambda ProcessId: ExecutablePath if ProcessId == 12340 else tmp_path / "Other.exe",
  )

  Registration = control.ResolveRegistration(ExecutablePath, None)

  assert Registration == control.ControlRegistration(12340, 39100)


def TestResolveRegistrationRequiresPidForMultipleLiveEngines(monkeypatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
  ExecutablePath = tmp_path / "Bin" / "Game-game.exe"
  RegistrationDirectory = ExecutablePath.parent / "control"
  RegistrationDirectory.mkdir(parents=True)
  for ProcessId, Port in ((12340, 39100), (18520, 39101)):
    (RegistrationDirectory / f"{ProcessId}.json").write_text(
      f'{{"pid":{ProcessId},"port":{Port}}}', encoding="utf-8"
    )
  monkeypatch.setattr(control, "_GetProcessExecutablePath", lambda _: ExecutablePath)

  try:
    control.ResolveRegistration(ExecutablePath, None)
  except ValueError as Error:
    assert str(Error) == (
      "Multiple BROCCOLI ENGINE instances are running.\n\n"
      "PID 12340\nPID 18520\n\n"
      "Specify the target PID:\n  broccoli.bat control --pid 12340 state"
    )
  else:
    raise AssertionError("multiple live registrations were accepted without --pid")


def TestResolveRegistrationReadsOnlyRequestedPid(monkeypatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
  ExecutablePath = tmp_path / "Bin" / "Game-game.exe"
  RegistrationDirectory = ExecutablePath.parent / "control"
  RegistrationDirectory.mkdir(parents=True)
  (RegistrationDirectory / "12340.json").write_text('{"pid":12340,"port":39100}', encoding="utf-8")
  monkeypatch.setattr(control, "_GetProcessExecutablePath", lambda _: ExecutablePath)

  Registration = control.ResolveRegistration(ExecutablePath, 12340)

  assert Registration == control.ControlRegistration(12340, 39100)


def TestResolveControlConfigSelectsSingleRunningEngineAcrossConfigurations(
  monkeypatch, tmp_path
) -> None:  # type: ignore[no-untyped-def]
  (tmp_path / "Intermediate").mkdir()
  (tmp_path / "Intermediate" / "LastBuildConfiguration.txt").write_text(
    "Editor\n", encoding="utf-8"
  )
  (tmp_path / ".broccoli-project.json").write_text('{"project_name":"Game"}', encoding="utf-8")
  DebugExecutable = tmp_path / "Publish" / "Debug" / "Binaries" / "Game.exe"
  RegistrationDirectory = DebugExecutable.parent / "control"
  RegistrationDirectory.mkdir(parents=True)
  (RegistrationDirectory / "12340.json").write_text('{"pid":12340,"port":39100}', encoding="utf-8")
  monkeypatch.setattr(control, "_GetProcessExecutablePath", lambda _: DebugExecutable)

  assert control.ResolveControlConfig(tmp_path, None).Port == 39100
  assert control.ResolveControlConfig(tmp_path, 12340).Port == 39100


def TestResolveControlConfigRejectsAnExplicitPidFromAnotherProject(monkeypatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
  (tmp_path / "Intermediate").mkdir()
  (tmp_path / "Intermediate" / "LastBuildConfiguration.txt").write_text(
    "Editor\n", encoding="utf-8"
  )
  (tmp_path / ".broccoli-project.json").write_text('{"project_name":"Game"}', encoding="utf-8")
  OtherExecutable = tmp_path / "OtherProject" / "OtherGame.exe"
  monkeypatch.setattr(control, "_GetProcessExecutablePath", lambda _: OtherExecutable)

  try:
    control.ResolveControlConfig(tmp_path, 12340)
  except ValueError as Error:
    assert str(Error) == "PID 12340 is not a running Engine instance of this project."
  else:
    raise AssertionError("another project's Engine PID was accepted")


def TestResolveTargetExecutableUsesPackagedEngineBinary(tmp_path) -> None:
  (tmp_path / "Intermediate").mkdir()
  (tmp_path / "Intermediate" / "LastBuildConfiguration.txt").write_text("Debug\n", encoding="utf-8")
  (tmp_path / ".broccoli-project.json").write_text('{"project_name":"Game"}', encoding="utf-8")

  ExecutablePath = control.ResolveTargetExecutable(tmp_path)

  assert ExecutablePath == tmp_path / "Publish" / "Debug" / "Binaries" / "Game.exe"


def TestBuildCliForwardsControlPid() -> None:
  Arguments = cli.CreateParser().parse_args(["control", "--pid", "12340", "state"])

  assert Arguments.pid == 12340
  assert Arguments.arguments == ["state"]


@pytest.mark.parametrize("IncludeEditor", [False, True])
def TestScreenshotSavesAUniqueFileByDefault(monkeypatch, tmp_path, IncludeEditor: bool) -> None:  # type: ignore[no-untyped-def]
  monkeypatch.chdir(tmp_path)
  Client = FakeControlClient()
  Arguments = control.CreateParser().parse_args(
    ["screenshot", *(["--include-editor"] if IncludeEditor else [])]
  )

  First = control.Dispatch(Client, Arguments)  # type: ignore[arg-type]
  Second = control.Dispatch(Client, Arguments)  # type: ignore[arg-type]

  FirstPath = Path(str(First["path"]))
  assert FirstPath.is_absolute()
  assert FirstPath.parent == (tmp_path / "Intermediate" / "Screenshots").resolve()
  assert FirstPath.read_bytes() == b"png"
  assert First["path"] != Second["path"]
  assert {Key: Value for Key, Value in First.items() if Key != "path"} == {
    "includeEditor": IncludeEditor,
    "width": 1920,
    "height": 1080,
    "completedEngineUpdates": 30,
  }
  assert Client.Calls == [("capture_screenshot", (), {"IncludeEditor": IncludeEditor})] * 2


def TestScreenshotWaitsForAnUnusedTimestamp(monkeypatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
  First = datetime(2026, 12, 31, 12, 0, 0, 1)
  Times = iter([First, First, First, First.replace(microsecond=2)])

  class CoarseClock:
    @staticmethod
    def now() -> datetime:
      return next(Times)

  monkeypatch.chdir(tmp_path)
  monkeypatch.setattr(control, "datetime", CoarseClock)
  Arguments = control.CreateParser().parse_args(["screenshot"])

  Names = [
    Path(str(control.Dispatch(FakeControlClient(), Arguments)["path"])).name  # type: ignore[arg-type]
    for _ in range(2)
  ]

  assert Names == [
    "20261231-120000-000001-game.png",
    "20261231-120000-000002-game.png",
  ]


def TestScreenshotWritesTheRequestedPath(monkeypatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
  monkeypatch.chdir(tmp_path)
  Arguments = control.CreateParser().parse_args(["screenshot", "--output", "new/frame.png"])

  for _ in range(2):
    Result = control.Dispatch(FakeControlClient(), Arguments)  # type: ignore[arg-type]

  assert Result["path"] == str((tmp_path / "new" / "frame.png").resolve())
  assert (tmp_path / "new" / "frame.png").read_bytes() == b"png"


def TestFailedScreenshotLeavesNoFile(tmp_path) -> None:  # type: ignore[no-untyped-def]
  class FailingClient(FakeControlClient):
    def capture_screenshot(Self, *, IncludeEditor: bool) -> Screenshot:
      raise EngineApiError("CONFLICT", "No frame.", Operation="capture", HttpStatus=409)

  Output = tmp_path / "frame.png"
  Arguments = control.CreateParser().parse_args(["screenshot", "--output", str(Output)])

  with pytest.raises(EngineApiError):
    control.Dispatch(FailingClient(), Arguments)  # type: ignore[arg-type]

  assert not Output.exists()


def TestScreenshotReportsAnUnwritablePath(tmp_path) -> None:  # type: ignore[no-untyped-def]
  Arguments = control.CreateParser().parse_args(["screenshot", "--output", str(tmp_path)])

  with pytest.raises(ValueError, match="Could not save the screenshot"):
    control.Dispatch(FakeControlClient(), Arguments)  # type: ignore[arg-type]
