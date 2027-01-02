"""End-to-end input checks against a running Engine through the CLI and the Python client.

Build the configuration first, then run from the repository root:
  uv run --project Tools/Control --frozen --with pillow
    python Tools/Control/tests/live_engine_input.py Debug
The images and Result.json are written to Intermediate/InputIntegration/<configuration>.

The player's keys are posted as messages to the engine window only. Nothing is sent to the
keyboard or the mouse of the whole desktop.
"""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from ctypes import wintypes
from pathlib import Path
from typing import Any

from live_engine_screenshot import (
  Check,
  EngineSession,
  ExpectError,
  RunEngine,
  User32,
)
from live_engine_update_control import ROOT, RunBuildCli, TerminateOwnedProcess
from PIL import Image

from broccoli_control.models import InputSchedule, InputState

WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_TIMER = 0x0113
LIVE_RESIZE_TIMER_ID = 0xB0CC011
VIRTUAL_KEY_D = 0x44
SCAN_CODE_D = 0x20
STROKE = [(740, 320), (760, 340), (780, 360), (800, 380)]
AUTOMATIC_RELEASE_UPDATES = 1800


def Hold(Input: str, Updates: int = 1, At: int = 0) -> dict[str, object]:
  return {"input": Input, "updates": Updates, "at": At}


def Send(Engine: EngineSession, *Inputs: dict[str, object]) -> InputSchedule:
  return Engine.Client.send_input(Inputs)


def SendWithCli(Engine: EngineSession, *Inputs: str) -> dict[str, Any]:
  return json.loads(
    RunBuildCli("control", "--pid", str(Engine.ProcessId), "send-input", *Inputs).stdout
  )


def GetInput(Engine: EngineSession) -> InputState:
  return Engine.Client.get_state().Input


def GetLogMark(Engine: EngineSession) -> int:
  return Engine.Client.get_recent_logs(Limit=1).LatestSequence


def GetMessages(Engine: EngineSession, Mark: int) -> list[str]:
  Entries = Engine.Client.get_recent_logs(Limit=1000, AfterSequence=Mark).Entries
  return [Entry.Message for Entry in Entries]


def GetPawnX(Engine: EngineSession) -> float:
  Pawns = Engine.Client.find_actors(ClassName="ABasicGameplayPawn").Actors
  Check(len(Pawns) == 1, f"Expected one pawn, found {len(Pawns)}.")
  return Pawns[0].Transform.LocationX


def WaitUntil(Condition: Callable[[], bool], Seconds: float, Message: str) -> None:
  Deadline = time.monotonic() + Seconds
  while not Condition():
    Check(time.monotonic() < Deadline, Message)
    time.sleep(0.02)


def PostToWindow(Engine: EngineSession, Message: int, WParam: int = 0, LParam: int = 0) -> None:
  Posted = User32.PostMessageW(
    wintypes.HWND(Engine.FindWindow()),
    wintypes.UINT(Message),
    wintypes.WPARAM(WParam),
    wintypes.LPARAM(LParam),
  )
  Check(bool(Posted), "The message could not be posted to the engine window.")


def SetPlayerKeyD(Engine: EngineSession, Down: bool) -> None:
  Flags = 1 | (SCAN_CODE_D << 16) | (0 if Down else 0xC0000000)
  PostToWindow(Engine, WM_KEYDOWN if Down else WM_KEYUP, VIRTUAL_KEY_D, Flags)
  time.sleep(0.2)


def CheckMovement(Engine: EngineSession, UseCli: bool) -> dict[str, Any]:
  """The same schedule from the same state moves the pawn through the same positions."""

  Runs: list[list[float]] = []
  for _ in range(2):
    Engine.OpenLevelStopped("BasicGameplay")
    Engine.Step(1)
    Before = Engine.Client.get_state()
    StartX = GetPawnX(Engine)
    Accepted = (
      SendWithCli(Engine, "D:30", "Space:1@10")
      if UseCli
      else Send(Engine, Hold("D", 30), Hold("Space", 1, 10)).to_dict()
    )
    Check(Accepted == {"updatesUntilIdle": 31, "continued": []}, f"Unexpected: {Accepted}")
    Positions: list[float] = []
    Pressed: list[tuple[str, ...]] = []
    for _ in range(31):
      Engine.Step(1)
      Positions.append(GetPawnX(Engine))
      Pressed.append(GetInput(Engine).Pressed)
    Expected = [("D", "Space") if Index == 10 else ("D",) for Index in range(30)] + [()]
    Check(Pressed == Expected, f"The inputs were not held as scheduled: {Pressed}")
    State = GetInput(Engine)
    Check(State.Owner == "control" and State.RemainingUpdates == 0, f"Unexpected: {State}")
    Check(State.StartedUpdate == Before.CompletedEngineUpdates + 1, f"Unexpected: {State}")
    Check(StartX < Positions[0] < Positions[29], f"The pawn did not move right: {Positions}")
    Runs.append(Positions)
  Check(Runs[0] == Runs[1], "The same schedule did not repeat the same positions.")
  Engine.OpenLevelStopped("BasicGameplay")
  Engine.Step(1)
  Send(Engine, {"input": "GamepadLeftX", "value": 1.0, "updates": 30})
  Engine.Step(31)
  Check(GetPawnX(Engine) == Runs[0][-1], "The stick and the key moved the pawn differently.")
  Send(Engine, {"input": "GamepadLeftX", "value": 0.8, "updates": 8})
  Engine.Step(1)
  Check(GetInput(Engine).Pressed == ("GamepadLeftX",), f"Unexpected: {GetInput(Engine)}")
  Neutral = Send(Engine, {"input": "GamepadLeftX", "value": 0.1, "updates": 8}).to_dict()
  Check(Neutral == {"updatesUntilIdle": 8, "continued": []}, f"Unexpected: {Neutral}")
  Engine.Step(1)
  Check(GetInput(Engine).Pressed == (), f"A stick in the deadzone is held: {GetInput(Engine)}")
  return {"startX": StartX, "positions": Runs[0]}


def CheckWidgets(Engine: EngineSession) -> dict[str, Any]:
  """Navigate, submit and type with the keyboard, then repeat the submit with the gamepad."""

  Engine.OpenLevelStopped("WidgetTest")
  Engine.Step(1)
  Mark = GetLogMark(Engine)
  Send(Engine, Hold("Space", 10), Hold("S", 1, 15), Hold("Enter", 1, 30), Hold("F", 5, 40))
  Engine.Step(46)
  Keyboard = GetMessages(Engine, Mark)
  for Message in ("Start Game!", "Toggle Button: ON", "F"):
    Check(Keyboard.count(Message) == 1, f"'{Message}' was not logged once: {Keyboard}")

  Mark = GetLogMark(Engine)
  Send(Engine, Hold("GamepadSouth", 5), Hold("GamepadDPadUp", 1, 15), Hold("GamepadSouth", 1, 30))
  Engine.Step(32)
  Gamepad = GetMessages(Engine, Mark)
  for Message in ("Toggle Button: OFF", "Start Game!"):
    Check(Gamepad.count(Message) == 1, f"'{Message}' was not logged once: {Gamepad}")

  Mark = GetLogMark(Engine)
  Navigation = [Hold("Down", 1, At) for At in (0, 15, 30)]
  Send(
    Engine,
    *Navigation,
    Hold("Enter", 1, 45),
    Hold("LeftShift", 2, 50),
    Hold("A", 1, 51),
    Hold("I", 1, 53),
    Hold("Seven", 1, 55),
    Hold("Enter", 1, 57),
  )
  Engine.Step(59)
  Typed = GetMessages(Engine, Mark)
  Check("Input committed: Ai7" in Typed, f"The text was not typed: {Typed}")
  return {"keyboard": Keyboard, "gamepad": Gamepad, "typed": Typed}


def IsRed(Picture: Image.Image, X: int, Y: int) -> bool:
  """Look at the neighbors too because the Debug grid covers single pixels of the canvas."""

  Near = Picture.crop((X - 2, Y - 2, X + 3, Y + 3))
  return any(
    Red > 200 and Green < 60 and Blue < 60 for _, (Red, Green, Blue) in Near.getcolors() or []
  )


def CheckCanvas(Engine: EngineSession, Name: str) -> None:
  """A stroke given in screenshot coordinates appears at the same coordinates."""

  Engine.OpenLevelStopped("WidgetTest")
  Engine.Step(1)
  Before = Engine.Capture(f"{Name}-canvas-before")
  Check(not any(IsRed(Before, X, Y) for X, Y in STROKE), "The canvas was not empty.")
  Moves = [{"input": "MousePosition", "x": X, "y": Y, "at": At} for At, (X, Y) in enumerate(STROKE)]
  Send(Engine, *Moves, Hold("MouseLeft", len(STROKE)))
  Engine.Step(len(STROKE) + 1)
  Drawn = Engine.Capture(f"{Name}-canvas-drawn")
  Check(all(IsRed(Drawn, X, Y) for X, Y in STROKE), "The stroke is not at the sent position.")
  Check(not IsRed(Drawn, 700, 280) and not IsRed(Drawn, 840, 420), "The stroke is too long.")
  Mark = GetLogMark(Engine)
  Send(Engine, Hold("MouseRight", 3))
  Engine.Step(4)
  Check(
    GetMessages(Engine, Mark).count("CanvasTestActor: Canvas cleared.") == 1,
    "The right click was not delivered once.",
  )
  Cleared = Engine.Capture(f"{Name}-canvas-cleared")
  Check(not any(IsRed(Cleared, X, Y) for X, Y in STROKE), "The canvas was not cleared.")


def CheckErrors(Engine: EngineSession) -> dict[str, str]:
  Before = GetInput(Engine)
  Results = {
    "unknown": ExpectError(
      lambda: Send(Engine, Hold("W"), Hold("Jump")), 400, "unknown input name"
    ),
    "position": ExpectError(
      lambda: Send(Engine, {"input": "MousePosition", "x": 1920, "y": 0}), 400, "x must be"
    ),
    "gap": ExpectError(
      lambda: Send(Engine, Hold("W", 5), Hold("W", 1, 5)), 400, "at least one update"
    ),
    "field": ExpectError(
      lambda: Send(Engine, {"input": "W", "frames": 1}), 400, "additional property"
    ),
  }
  Check("GamepadRightTrigger" in Results["unknown"], "The error does not list the names.")
  Check(GetInput(Engine) == Before, "A rejected schedule changed the input state.")

  Step = Engine.Client.step_engine_update(1_000_000)
  Results["sendWhileStepping"] = ExpectError(lambda: Send(Engine, Hold("W")), 409, "stepping")
  Results["releaseWhileStepping"] = ExpectError(Engine.Client.release_input, 409, "stepping")
  Engine.Stop()
  Engine.Client.wait_for_operation(Step.OperationId)

  Failed = subprocess.run(
    subprocess.list2cmdline(
      [str(ROOT / "broccoli.bat"), "control", "--pid", str(Engine.ProcessId), "send-input", "Jump"]
    ),
    cwd=ROOT,
    capture_output=True,
    text=True,
    shell=True,
    timeout=30,
  )
  Check(
    Failed.returncode == 1 and "unknown input name" in Failed.stderr,
    f"The CLI hid the error: {Failed.stderr}",
  )
  return Results


def CheckPlayerInput(Engine: EngineSession) -> dict[str, Any]:
  """The player's D key reaches the game only while the player owns the input."""

  Engine.Client.release_input()
  Engine.OpenLevelStopped("BasicGameplay")
  Engine.Step(1)
  Check(GetInput(Engine).Owner == "human", "The player does not own the input.")
  StartX = GetPawnX(Engine)
  SetPlayerKeyD(Engine, True)
  Engine.Step(5)
  ByPlayer = GetPawnX(Engine)
  Check(ByPlayer > StartX, "The posted player key did not reach the game.")

  Accepted = Send(Engine, Hold("D", 3))
  Check(Accepted.UpdatesUntilIdle == 5, f"The player's key was not released first: {Accepted}")
  Engine.Step(5)
  Send(Engine)
  Engine.Step(120)
  Settled = GetPawnX(Engine)
  Engine.Step(60)
  Check(abs(GetPawnX(Engine) - Settled) < 0.01, "The player's key moved the pawn during control.")

  Send(Engine, Hold("A", 10))
  Engine.Step(1)
  Released = Engine.Client.release_input()
  Check(
    Released.Owner == "releasing" and Released.Pressed == ("A",) and Released.RemainingUpdates == 1,
    f"Unexpected: {Released}",
  )
  Engine.Step(1)
  Check(GetInput(Engine).Owner == "human", "The input did not return to the player.")
  BeforePlayer = GetPawnX(Engine)
  Engine.Step(30)
  AfterPlayer = GetPawnX(Engine)
  Check(AfterPlayer > BeforePlayer + 1, "The player's key did not work after the release.")
  SetPlayerKeyD(Engine, False)
  return {
    "startX": StartX,
    "byPlayer": ByPlayer,
    "settledDuringControl": Settled,
    "afterRelease": [BeforePlayer, AfterPlayer],
  }


def CheckLevelChange(Engine: EngineSession) -> dict[str, Any]:
  Engine.OpenLevelStopped("BasicGameplay")
  Engine.Step(1)
  StartX = GetPawnX(Engine)
  Engine.Client.start_engine_update()
  Send(Engine, Hold("D", 1800))
  WaitUntil(lambda: GetInput(Engine).Pressed == ("D",), 5, "The input did not start.")
  Engine.OpenLevelStopped("BasicGameplay")
  Engine.Step(30)
  State = GetInput(Engine)
  Check(
    State.Owner == "control" and State.RemainingUpdates == 0 and State.Pressed == (),
    f"The level change did not drop the schedule: {State}",
  )
  Check(GetPawnX(Engine) == StartX, "The old schedule moved the pawn of the new level.")
  return State.to_dict()


def CheckRunning(Engine: EngineSession) -> dict[str, Any]:
  """Send to a running game, replace the schedule, then wait for the automatic release."""

  Engine.OpenLevelStopped("WidgetTest")
  Engine.Step(1)
  Engine.Client.start_engine_update()
  Mark = GetLogMark(Engine)
  Send(Engine, Hold("Space", 30))
  WaitUntil(lambda: GetInput(Engine).RemainingUpdates == 0, 10, "The schedule did not end.")
  State = GetInput(Engine)
  Check(State.Pressed == () and State.Owner == "control", f"Unexpected: {State}")
  Check(GetMessages(Engine, Mark).count("Start Game!") == 1, "Space was not pressed once.")

  Mark = GetLogMark(Engine)
  Send(Engine, Hold("D", 1800))
  WaitUntil(lambda: GetInput(Engine).Pressed == ("D",), 5, "The input did not start.")
  Send(Engine, Hold("F", 1))
  WaitUntil(lambda: GetInput(Engine).RemainingUpdates == 0, 10, "The replacement did not end.")
  Check(GetMessages(Engine, Mark).count("F") == 1, "The replacement was not delivered once.")
  Started = GetInput(Engine).StartedUpdate
  Check(Started is not None, "The start of the schedule was not recorded.")

  LastControlUpdate = 0
  Deadline = time.monotonic() + 120
  while True:
    Current = Engine.Client.get_state()
    if Current.Input.Owner == "human":
      break
    LastControlUpdate = Current.CompletedEngineUpdates
    Check(time.monotonic() < Deadline, "The input was not released automatically.")
    time.sleep(0.02)
  # 予定は2更新（押す、離す）。その後の1800更新目が終わった時点で人へ戻る。
  Expected = Started + 1 + AUTOMATIC_RELEASE_UPDATES
  Check(
    LastControlUpdate < Expected <= Current.CompletedEngineUpdates,
    f"Released between {LastControlUpdate} and {Current.CompletedEngineUpdates}, "
    f"expected {Expected}.",
  )
  Engine.Stop()
  return {
    "startedUpdate": Started,
    "expectedReleaseUpdate": Expected,
    "observedBetween": [LastControlUpdate, Current.CompletedEngineUpdates],
  }


def CheckLiveResize(Engine: EngineSession) -> dict[str, Any]:
  """Updates made by the live-resize timer deliver each press once.

  The timer message is sent to the engine window directly, so no frame has to be dragged. Several
  senders keep the engine in the message loop, where most updates cannot read the player's input.
  """

  Engine.OpenLevelStopped("WidgetTest")
  Engine.Step(1)
  Window = wintypes.HWND(Engine.FindWindow())
  Finished = threading.Event()

  def SendTimerMessages() -> int:
    Handled = 0
    while not Finished.is_set():
      Handled += bool(
        User32.SendMessageTimeoutW(
          Window, WM_TIMER, wintypes.WPARAM(LIVE_RESIZE_TIMER_ID), wintypes.LPARAM(0), 0, 2000, None
        )
      )
    return Handled

  Engine.Client.start_engine_update()
  First = Engine.Client.get_state().CompletedEngineUpdates
  with ThreadPoolExecutor(4) as Executor:
    Senders = [Executor.submit(SendTimerMessages) for _ in range(4)]
    try:
      for _ in range(10):
        Mark = GetLogMark(Engine)
        Send(Engine, Hold("Space", 20))
        WaitUntil(lambda: GetInput(Engine).RemainingUpdates == 0, 20, "The schedule did not end.")
        Count = GetMessages(Engine, Mark).count("Start Game!")
        Check(Count == 1, f"Space was pressed {Count} times during a resize.")
    finally:
      Finished.set()
  TimerUpdates = sum(Sender.result() for Sender in Senders)
  Updates = Engine.Client.get_state().CompletedEngineUpdates - First
  Engine.Stop()
  Check(
    Updates / 2 < TimerUpdates <= Updates,
    f"Most updates did not come from the resize timer: {TimerUpdates} of {Updates}",
  )
  return {"updates": Updates, "updatesByResizeTimer": TimerUpdates}


def CheckWithoutControl(Configuration: str) -> dict[str, Any]:
  Launch = json.loads(RunBuildCli("run", Configuration, "--json", "--", "--window-hidden").stdout)
  try:
    time.sleep(5)
    Registration = Path(Launch["executable"]).parent / "control" / f"{Launch['pid']}.json"
    Check(not Registration.exists(), "The engine registered a control port without --control.")
    Connections = subprocess.run(
      ["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True, check=True, timeout=30
    ).stdout
    Listening = [
      Line
      for Line in Connections.splitlines()
      if "LISTENING" in Line and Line.split()[-1] == str(Launch["pid"])
    ]
    Check(not Listening, f"The engine listens without --control: {Listening}")
  finally:
    TerminateOwnedProcess(Launch["pid"])
  return {"registered": False, "listening": False}


def CheckModes(Configuration: str, OutputDirectory: Path) -> dict[str, Any]:
  Results: dict[str, Any] = {}
  Modes = ["hidden"] if Configuration == "Release" else ["hidden", "visible", "minimized"]
  for Mode in Modes:
    with RunEngine(
      Configuration, OutputDirectory, *(["--window-hidden"] if Mode == "hidden" else [])
    ) as Engine:
      ModeResults: dict[str, Any] = {}
      if Mode == "minimized":
        Engine.Minimize()
      if Configuration == "Editor":
        time.sleep(0.5)
        ModeResults["editorScreen"] = ExpectError(
          lambda: Send(Engine, Hold("Delete")), 409, "Open a game level first"
        )
        Check(GetInput(Engine).Owner == "human", "A rejected schedule took the input.")
      ModeResults["movement"] = CheckMovement(Engine, UseCli=Mode == "hidden")
      ModeResults["focused"] = User32.GetForegroundWindow() == Engine.FindWindow()
      ModeResults["widgets"] = CheckWidgets(Engine)
      CheckCanvas(Engine, Mode)
      if Mode == "hidden":
        ModeResults["errors"] = CheckErrors(Engine)
        ModeResults["player"] = CheckPlayerInput(Engine)
        ModeResults["levelChange"] = CheckLevelChange(Engine)
        ModeResults["liveResize"] = CheckLiveResize(Engine)
        ModeResults["running"] = CheckRunning(Engine)
      Results[Mode] = ModeResults
  Results["withoutControl"] = CheckWithoutControl(Configuration)
  return Results


def main() -> int:
  Configuration = sys.argv[1] if len(sys.argv) > 1 else "Debug"
  if Configuration not in {"Debug", "Editor", "Release"}:
    print("Specify Debug, Editor or Release.", file=sys.stderr)
    return 2
  OutputDirectory = ROOT / "Intermediate" / "InputIntegration" / Configuration
  OutputDirectory.mkdir(parents=True, exist_ok=True)
  Results = CheckModes(Configuration, OutputDirectory)
  ResultPath = OutputDirectory / "Result.json"
  ResultPath.write_text(json.dumps(Results, ensure_ascii=False, indent=2), encoding="utf-8")
  print(json.dumps({"passed": True, "resultPath": str(ResultPath)}))
  return 0


if __name__ == "__main__":
  sys.exit(main())
