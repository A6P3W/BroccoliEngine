"""End-to-end screenshot checks against a running Engine through the CLI and the Python client.

Build the configuration first, then run from the repository root:
  uv run --project Tools/Control --frozen --with pillow
    python Tools/Control/tests/live_engine_screenshot.py Debug
The images and Result.json are written to Intermediate/ScreenshotIntegration/<configuration>.
"""

from __future__ import annotations

import ctypes
import io
import json
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from ctypes import wintypes
from pathlib import Path
from typing import Any

import httpx
from live_engine_update_control import (
  ROOT,
  IsProcessRunning,
  RunBuildCli,
  TerminateOwnedProcess,
  WaitForRegistration,
)
from PIL import Image, ImageChops

from broccoli_control import ControlClient, ControlConfig
from broccoli_control.errors import ControlError, EngineApiError

GAME_SIZE = (1920, 1080)
ORANGE = (255, 170, 70)
MINIMIZE = 6
RESIZE_FLAGS = 0x0002 | 0x0004 | 0x0010 | 0x0400  # NOMOVE | NOZORDER | NOACTIVATE | NOSENDCHANGING

User32 = ctypes.WinDLL("user32", use_last_error=True)
User32.SetProcessDPIAware()
WindowCallback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


def Check(Condition: bool, Message: str) -> None:
  if not Condition:
    raise RuntimeError(Message)


def ExpectError(Action: Callable[[], object], Status: int, Text: str) -> str:
  try:
    Action()
  except EngineApiError as Error:
    Check(
      Error.HttpStatus == Status and Text in str(Error),
      f"Expected HTTP {Status} containing '{Text}', got: {Error}",
    )
    return str(Error)
  raise RuntimeError(f"Expected HTTP {Status} containing '{Text}', but the call succeeded.")


class EngineSession:
  def __init__(Self, ProcessId: int, Port: int, OutputDirectory: Path) -> None:
    Self.ProcessId = ProcessId
    Self.Client = ControlClient(ControlConfig(Port=Port))
    Self.BaseUrl = Self.Client.Config.BaseUrl
    Self.OutputDirectory = OutputDirectory

  def Capture(Self, Name: str, IncludeEditor: bool = False) -> Image.Image:
    Result = Self.Client.capture_screenshot(IncludeEditor=IncludeEditor)
    (Self.OutputDirectory / f"{Name}.png").write_bytes(Result.Png)
    Picture = Image.open(io.BytesIO(Result.Png)).convert("RGBA")
    Check(Picture.size == (Result.Width, Result.Height), "The PNG and header sizes differ.")
    Check(Picture.getextrema()[3] == (255, 255), "The image is not opaque.")
    Check(
      any(Low != High for Low, High in Picture.convert("RGB").getextrema()),
      f"{Name} is a blank image.",
    )
    State = Self.Client.get_state()
    if State.EngineStopped:
      Check(
        Result.CompletedEngineUpdates == State.CompletedEngineUpdates,
        "The image does not belong to the last completed update.",
      )
    return Picture.convert("RGB")

  def CaptureWithCli(Self, *Arguments: str) -> dict[str, Any]:
    return json.loads(
      RunBuildCli("control", "--pid", str(Self.ProcessId), "screenshot", *Arguments).stdout
    )

  def Step(Self, Count: int) -> None:
    Operation = Self.Client.step_engine_update(Count)
    Finished = Self.Client.wait_for_operation(Operation.OperationId, TimeoutSeconds=30)
    Check(Finished.Status == "completed", f"The step did not complete: {Finished.to_dict()}")

  def Stop(Self) -> None:
    Self.Client.wait_for_operation(Self.Client.stop_engine_update().OperationId)

  def OpenLevelStopped(Self, Level: str) -> None:
    Self.Client.start_engine_update()
    Result = Self.Client.execute_system_command(
      "open_level_by_path", {"levelPath": f"Game/{Level}.BLevel", "afterUpdate": "stop"}
    )
    Finished = Self.Client.wait_for_operation(Result.Result["operationId"], TimeoutSeconds=30)
    Check(Finished.Status == "completed", f"The level did not open: {Finished.to_dict()}")

  def FindWindow(Self) -> int:
    Found: list[int] = []

    def Visit(Window: int, _: int) -> bool:
      ProcessId = wintypes.DWORD()
      User32.GetWindowThreadProcessId(wintypes.HWND(Window), ctypes.byref(ProcessId))
      Title = ctypes.create_unicode_buffer(64)
      User32.GetWindowTextW(wintypes.HWND(Window), Title, 64)
      if ProcessId.value == Self.ProcessId and Title.value.startswith("BroccoliEngine - "):
        Found.append(Window)
      return True

    User32.EnumWindows(WindowCallback(Visit), 0)
    Check(len(Found) == 1, "The engine window was not found.")
    return Found[0]

  def ResizeClient(Self, Width: int, Height: int) -> None:
    Window = wintypes.HWND(Self.FindWindow())
    Outer, Inner = wintypes.RECT(), wintypes.RECT()
    User32.GetWindowRect(Window, ctypes.byref(Outer))
    User32.GetClientRect(Window, ctypes.byref(Inner))
    User32.SetWindowPos(
      Window,
      None,
      0,
      0,
      Width + (Outer.right - Outer.left) - Inner.right,
      Height + (Outer.bottom - Outer.top) - Inner.bottom,
      RESIZE_FLAGS,
    )
    time.sleep(0.3)
    User32.GetClientRect(Window, ctypes.byref(Inner))
    Check((Inner.right, Inner.bottom) == (Width, Height), "The window could not be resized.")

  def Minimize(Self) -> None:
    Window = wintypes.HWND(Self.FindWindow())
    User32.ShowWindow(Window, MINIMIZE)
    time.sleep(1)
    Check(bool(User32.IsIconic(Window)), "The window was not minimized.")


@contextmanager
def RunEngine(
  Configuration: str, OutputDirectory: Path, *Arguments: str
) -> Iterator[EngineSession]:
  Launch = json.loads(
    RunBuildCli("run", Configuration, "--control", "--json", "--", *Arguments).stdout
  )
  ProcessId = Launch["pid"]
  RegistrationPath = Path(Launch["executable"]).parent / "control" / f"{ProcessId}.json"
  try:
    Registration = WaitForRegistration(RegistrationPath, ProcessId)
    Session = EngineSession(ProcessId, Registration["port"], OutputDirectory)
    try:
      yield Session
    finally:
      try:
        Session.Client.execute_system_command("quit_game")
      except ControlError as Error:
        print(f"quit_game failed: {Error}", file=sys.stderr)
      Session.Client.close()
  finally:
    Deadline = time.monotonic() + 20
    while IsProcessRunning(ProcessId) and time.monotonic() < Deadline:
      time.sleep(0.1)
    TerminateOwnedProcess(ProcessId)


def IsSame(First: Image.Image, Second: Image.Image) -> bool:
  return First.size == Second.size and ImageChops.difference(First, Second).getbbox() is None


def CountColor(Picture: Image.Image, Color: tuple[int, int, int]) -> int:
  Colors = Picture.getcolors(maxcolors=Picture.width * Picture.height) or []
  return sum(Count for Count, Value in Colors if Value == Color)


def CheckGameContent(Picture: Image.Image) -> None:
  """3Dtest seen from its camera: the orange cube is at the lower right, the UI in the center."""

  Total = CountColor(Picture, ORANGE)
  LowerRight = CountColor(Picture.crop((960, 540, 1920, 1080)), ORANGE)
  Check(Total > 5000, "The 3D cube is missing or has a wrong color.")
  Check(LowerRight > Total * 0.9, "The 3D cube is not at the lower right.")
  Button = Picture.crop((810, 510, 1110, 570))
  Check(CountColor(Button, (119, 119, 119)) > 5000, "The game UI button is missing.")
  Check(CountColor(Button, (255, 255, 255)) > 100, "The game UI text is missing.")


def CheckRejectedRequests(Engine: EngineSession) -> dict[str, str]:
  Results: dict[str, str] = {}
  for Query in ("includeEditor=1", "includeEditor=false&includeEditor=true", "target=game"):
    Response = httpx.get(f"{Engine.BaseUrl}screenshot?{Query}", trust_env=False)
    Check(Response.status_code == 400, f"'{Query}' was not rejected: {Response.status_code}")
    Results[Query] = Response.json()["error"]["message"]
  return Results


def CheckParallelRequests(Engine: EngineSession) -> dict[str, int]:
  def Request(_: int) -> int:
    with ControlClient(Engine.Client.Config) as Client:
      try:
        Client.capture_screenshot()
      except EngineApiError as Error:
        Check(Error.HttpStatus == 409 and "in progress" in str(Error), f"Unexpected: {Error}")
        return 409
      return 200

  with ThreadPoolExecutor(8) as Executor:
    Statuses = list(Executor.map(Request, range(8)))
  Check(200 in Statuses and 409 in Statuses, f"The parallel limit did not work: {Statuses}")
  Engine.Client.capture_screenshot()
  return {"succeeded": Statuses.count(200), "conflicts": Statuses.count(409)}


def CheckNotDrawnYet(Configuration: str, OutputDirectory: Path) -> str:
  with RunEngine(
    Configuration, OutputDirectory, "--window-hidden", "--engine-update", "stopped"
  ) as Engine:
    if Configuration != "Editor":
      ExpectError(lambda: Engine.Client.capture_screenshot(IncludeEditor=True), 400, "no Editor")
    Reason = ExpectError(Engine.Client.capture_screenshot, 409, "No frame has been drawn yet")
    Engine.Step(1)
    # The initial Editor level is empty, so only its UI is guaranteed to be visible.
    Engine.Capture("first-step", IncludeEditor=Configuration == "Editor")
  return Reason


def CheckGameConfiguration(Configuration: str, OutputDirectory: Path) -> dict[str, Any]:
  Results: dict[str, Any] = {"notDrawnYet": CheckNotDrawnYet(Configuration, OutputDirectory)}
  Modes = ["hidden"] if Configuration == "Release" else ["visible", "hidden", "minimized"]
  for Mode in Modes:
    with RunEngine(
      Configuration, OutputDirectory, *(["--window-hidden"] if Mode == "hidden" else [])
    ) as Engine:
      if Mode == "minimized":
        Engine.Minimize()
      Engine.OpenLevelStopped("3Dtest")
      Results["levelChanged"] = ExpectError(
        Engine.Client.capture_screenshot, 409, "since the level changed"
      )
      Engine.Client.spawn_actor("ALevelStarterWidget", LocationX=0.0)
      Engine.Step(1)
      Before = Engine.Capture(f"{Mode}-before-step")
      Engine.Step(30)
      Game = Engine.Capture(f"{Mode}-game")
      Check(Game.size == GAME_SIZE, f"Unexpected game image size: {Game.size}")
      Check(not IsSame(Before, Game), "The image did not change after 30 steps.")
      Check(IsSame(Game, Engine.Capture(f"{Mode}-game")), "A stopped frame is not repeatable.")
      CheckGameContent(Game)

      if Mode == "hidden":
        Saved = Engine.CaptureWithCli()
        with Image.open(Saved["path"]) as SavedImage:
          Check(IsSame(SavedImage.convert("RGB"), Game), "The CLI image differs from Python's.")
        Results["cli"] = Saved
        Results["editorRequested"] = ExpectError(
          lambda: Engine.Client.capture_screenshot(IncludeEditor=True), 400, "no Editor"
        )
        Failed = subprocess.run(
          subprocess.list2cmdline(
            [
              str(ROOT / "broccoli.bat"),
              "control",
              "--pid",
              str(Engine.ProcessId),
              "screenshot",
              "--include-editor",
            ]
          ),
          cwd=ROOT,
          capture_output=True,
          text=True,
          shell=True,
          timeout=30,
        )
        Check(
          Failed.returncode == 1 and "no Editor" in Failed.stderr,
          f"The CLI hid the error: {Failed.stderr}",
        )
        Results["rejected"] = CheckRejectedRequests(Engine)
        Results["parallel"] = CheckParallelRequests(Engine)

        Engine.OpenLevelStopped("Network1")
        Engine.Step(5)
        Wide = Engine.Capture("game-imgui")
        Engine.ResizeClient(960, 720)
        Check(IsSame(Wide, Engine.Capture("game-imgui")), "A stopped resize changed the image.")
        Engine.Step(5)
        Check(
          Engine.Capture("game-imgui-letterbox").size == GAME_SIZE, "The window changed the size."
        )
  return Results


def CheckEditorConfiguration(OutputDirectory: Path) -> dict[str, Any]:
  Results: dict[str, Any] = {"notDrawnYet": CheckNotDrawnYet("Editor", OutputDirectory)}
  for Mode in ("visible", "hidden", "minimized"):
    with RunEngine(
      "Editor", OutputDirectory, *(["--window-hidden"] if Mode == "hidden" else [])
    ) as Engine:
      if Mode == "minimized":
        Engine.Minimize()
      Engine.Client.spawn_actor("AThreeDTestActor", LocationX=0.0)
      Engine.Client.spawn_actor("ALevelStarterWidget", LocationX=0.0)
      Engine.Client.execute_system_command("start_simulation")
      time.sleep(0.3)
      Engine.Stop()
      Engine.Step(1)
      Before = Engine.Capture(f"{Mode}-before-step")
      Engine.Step(30)
      Game = Engine.Capture(f"{Mode}-game")
      Window = Engine.Capture(f"{Mode}-editor", IncludeEditor=True)
      Check(Game.size == GAME_SIZE, f"Unexpected game image size: {Game.size}")
      Check(Window.size == (960, 540), f"Unexpected Editor image size: {Window.size}")
      Check(not IsSame(Before, Game), "The image did not change after 30 steps.")
      CheckGameContent(Game)

      if Mode == "hidden":
        Results["cli"] = Engine.CaptureWithCli(
          "--include-editor", "--output", str(OutputDirectory / "cli-editor.png")
        )
        with Image.open(Results["cli"]["path"]) as SavedImage:
          Check(IsSame(SavedImage.convert("RGB"), Window), "The CLI image differs from Python's.")
        Engine.Client.execute_system_command("stop_simulation")
        Engine.Step(1)
        Game = Engine.Capture("resize-game-before")
        Window = Engine.Capture("resize-editor-before", IncludeEditor=True)
        for Size in ((1280, 720), (640, 400)):
          Engine.ResizeClient(*Size)
          Stopped = Engine.Capture("resize-editor-stopped", IncludeEditor=True)
          Check(IsSame(Stopped, Window), f"The stopped resize to {Size} damaged the image.")
          Engine.Step(2)
          Window = Engine.Capture(f"resize-editor-{Size[0]}", IncludeEditor=True)
          Check(Window.size == Size, f"The new size {Size} was not drawn: {Window.size}")
          Check(
            IsSame(Game, Engine.Capture(f"resize-game-{Size[0]}")),
            "The Editor layout changed the game image.",
          )
        Engine.ResizeClient(3840, 2161)
        Engine.Step(2)
        Results["tooLarge"] = ExpectError(
          lambda: Engine.Client.capture_screenshot(IncludeEditor=True), 409, "exceeds"
        )
        Engine.ResizeClient(3840, 2160)
        Engine.Step(2)
        Largest = Engine.Capture("resize-editor-largest", IncludeEditor=True)
        Check(Largest.size == (3840, 2160), "The largest allowed window was not captured.")
        Results["parallel"] = CheckParallelRequests(Engine)
        Engine.OpenLevelStopped("LevelStarter")
        Engine.Step(1)
        Results["editorReplaced"] = ExpectError(
          lambda: Engine.Client.capture_screenshot(IncludeEditor=True), 409, "not shown"
        )
        Engine.Capture("open-level-game")
  return Results


def main() -> int:
  Configuration = sys.argv[1] if len(sys.argv) > 1 else "Debug"
  if Configuration not in {"Debug", "Editor", "Release"}:
    print("Specify Debug, Editor or Release.", file=sys.stderr)
    return 2
  OutputDirectory = ROOT / "Intermediate" / "ScreenshotIntegration" / Configuration
  OutputDirectory.mkdir(parents=True, exist_ok=True)
  Results = (
    CheckEditorConfiguration(OutputDirectory)
    if Configuration == "Editor"
    else CheckGameConfiguration(Configuration, OutputDirectory)
  )
  ResultPath = OutputDirectory / "Result.json"
  ResultPath.write_text(json.dumps(Results, ensure_ascii=False, indent=2), encoding="utf-8")
  print(json.dumps({"passed": True, "resultPath": str(ResultPath)}))
  return 0


if __name__ == "__main__":
  sys.exit(main())
