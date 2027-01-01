"""Command-line interface for BroccoliEngine build processing."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from .common import RemovePath
from .control import Run as RunControl
from .package_runtime import PackageRuntime
from .plugins import (
  GeneratePluginsCmake,
  LoadPluginConfigurations,
)
from .prepare_output import PrepareOutput
from .runtime_plugins import GenerateRuntimePlugins
from .stage_runtime import StageRuntime
from .verify_runtime import VerifyRuntime
from .worktree import SetupWorktree

CONFIGURATION_PRESETS = {
  "debug": "Debug",
  "editor": "Editor",
  "release": "Release",
}
CMAKE_CACHE_FILE = Path("build") / "windows-x64-gcc26" / "CMakeCache.txt"
LATEST_BUILD_CONFIGURATION_FILE = Path("Intermediate") / "LastBuildConfiguration.txt"


def PathArgument(Value: str) -> Path:
  return Path(Value).resolve()


def ConfigurationArgument(Value: str) -> str:
  Configuration = Value.casefold()
  if Configuration not in CONFIGURATION_PRESETS:
    raise argparse.ArgumentTypeError(f"Unsupported configuration: {Value}")
  return CONFIGURATION_PRESETS[Configuration]


def PresetSuffix(ProjectDirectory: Path) -> str:
  return "local" if (ProjectDirectory / "CMakeUserPresets.json").is_file() else "env"


def BuildPreset(ProjectDirectory: Path, Configuration: str) -> str:
  return f"{Configuration.casefold()}-{PresetSuffix(ProjectDirectory)}"


def ResolveConfiguration(Value: str) -> str:
  try:
    return ConfigurationArgument(Value)
  except argparse.ArgumentTypeError as Error:
    raise ValueError(str(Error)) from Error


def FindCmakeCommand() -> str:
  CmakeCommand = shutil.which("cmake")
  if CmakeCommand is not None:
    return CmakeCommand

  ProgramFilesX86 = os.environ.get("ProgramFiles(x86)")
  if ProgramFilesX86 is not None:
    Vswhere = Path(ProgramFilesX86) / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
    if Vswhere.is_file():
      Result = subprocess.run(
        [str(Vswhere), "-latest", "-property", "installationPath"],
        check=True,
        capture_output=True,
        text=True,
      )
      InstallationPath = Result.stdout.strip()
      if InstallationPath:
        VisualStudioCmake = (
          Path(InstallationPath)
          / "Common7"
          / "IDE"
          / "CommonExtensions"
          / "Microsoft"
          / "CMake"
          / "CMake"
          / "bin"
          / "cmake.exe"
        )
        if VisualStudioCmake.is_file():
          return str(VisualStudioCmake)

  raise RuntimeError("CMake was not found. Add cmake to PATH or install Visual Studio CMake tools.")


def ValidateUserPresets(ProjectDirectory: Path) -> None:
  PresetsPath = ProjectDirectory / "CMakeUserPresets.json"
  if not PresetsPath.is_file():
    return
  PresetsText = PresetsPath.read_text(encoding="utf-8")
  for Placeholder in ("{YOUR_VCPKG_ROOT_DIRECTORY}", "{YOUR_MINGW_BIN_DIRECTORY}"):
    if Placeholder in PresetsText:
      raise RuntimeError(
        f"CMakeUserPresets.json still contains {Placeholder}. "
        "Please configure the local vcpkg and MinGW paths."
      )
  SharedPresetsPath = ProjectDirectory / "CMakePresets.json"
  if "$env{BROCCOLI_BUILD_PATH}" in PresetsText and (
    not SharedPresetsPath.is_file()
    or "CMakeBuildPathPresets.json" not in SharedPresetsPath.read_text(encoding="utf-8")
  ):
    raise RuntimeError(
      "CMakeUserPresets.json uses BROCCOLI_BUILD_PATH, but CMakePresets.json does not include "
      "CMakeBuildPathPresets.json. Update CMakePresets.json as described in "
      "BroccoliEngine/Documents/BuildSetup.md."
    )
  if "$penv{PATH}" in PresetsText:
    print(
      "Warning: CMakeUserPresets.json inherits $penv{PATH}, so vcpkg may rebuild its libraries "
      "in every worktree. Update PATH as described in Documents/BuildSetup.md.",
      file=sys.stderr,
    )


def Regenerate(ProjectDirectory: Path, CmakeCommand: str | None = None) -> None:
  ValidateUserPresets(ProjectDirectory)
  subprocess.run(
    [
      CmakeCommand or FindCmakeCommand(),
      "--preset",
      f"windows-x64-{PresetSuffix(ProjectDirectory)}",
    ],
    cwd=ProjectDirectory,
    check=True,
  )


def Build(ProjectDirectory: Path, Configuration: str, Reconfigure: bool) -> None:
  CmakeCommand = FindCmakeCommand()
  if Reconfigure or not (ProjectDirectory / CMAKE_CACHE_FILE).is_file():
    Regenerate(ProjectDirectory, CmakeCommand)
  else:
    ValidateUserPresets(ProjectDirectory)

  SelectedBuildPreset = BuildPreset(ProjectDirectory, Configuration)
  subprocess.run(
    [
      CmakeCommand,
      "--build",
      "--preset",
      SelectedBuildPreset,
      "--target",
      f"BroccoliProjectBuild_{Configuration}",
    ],
    cwd=ProjectDirectory,
    check=True,
  )
  StageBuiltProject(ProjectDirectory, Configuration)
  LatestBuildConfigurationPath = ProjectDirectory / LATEST_BUILD_CONFIGURATION_FILE
  LatestBuildConfigurationPath.parent.mkdir(parents=True, exist_ok=True)
  LatestBuildConfigurationPath.write_text(f"{Configuration}\n", encoding="utf-8", newline="\n")


def StageBuiltProject(ProjectDirectory: Path, Configuration: str) -> None:
  Metadata = json.loads(
    (ProjectDirectory / "Intermediate" / "Generated" / f"runtime-{Configuration}.json").read_text(
      encoding="utf-8"
    )
  )
  EngineDirectory = Path(Metadata["engine_dir"])
  GameDirectory = Path(Metadata["game_dir"])
  GameName = Metadata["game_name"]
  OutputDirectory = ProjectDirectory / "Bin" / "x64" / Configuration
  PublishDirectory = ProjectDirectory / "Publish" / Configuration
  Runtime = [Path(Value) for Value in Metadata["runtime"] if Value]
  Dependencies = [Path(Value) for Value in Metadata["plugin_dependencies"] if Value]
  Names = sorted(
    Name
    for Name, Configurations in LoadPluginConfigurations(ProjectDirectory).items()
    if Configuration in Configurations
  )
  GenerateRuntimePlugins(OutputDirectory, Names)
  PrepareOutput(OutputDirectory)
  Converter = EngineDirectory.parent / "Tools" / "ConvertLevels.py"
  EngineBinary = OutputDirectory / "BroccoliEngine.dll"
  StageRuntime(
    Configuration,
    EngineDirectory,
    GameDirectory,
    OutputDirectory,
    EngineBinary,
    GameName,
    Converter,
    Runtime,
    Dependencies,
  )
  VerifyRuntime(
    OutputDirectory,
    GameName,
    PluginDependencies=Dependencies,
    MingwRuntime=Runtime,
    Configuration=Configuration,
  )
  if Configuration != "Editor":
    PackageRuntime(
      Configuration,
      OutputDirectory,
      PublishDirectory,
      OutputDirectory / f"{GameName}-game.exe",
      EngineBinary,
      GameName,
      Converter,
      OutputDirectory / "BroccoliBootstrap.exe",
      Dependencies,
      Runtime,
    )
    VerifyRuntime(OutputDirectory, GameName, PublishDirectory, Dependencies, Runtime, Configuration)


def LoadLatestBuildConfiguration(ProjectDirectory: Path) -> str:
  LatestBuildConfigurationPath = ProjectDirectory / LATEST_BUILD_CONFIGURATION_FILE
  if not LatestBuildConfigurationPath.is_file():
    raise ValueError(f"Latest build configuration does not exist: {LatestBuildConfigurationPath}")
  try:
    return ResolveConfiguration(LatestBuildConfigurationPath.read_text(encoding="utf-8").strip())
  except OSError as Error:
    raise RuntimeError(
      f"Could not read latest build configuration '{LatestBuildConfigurationPath}': {Error}"
    ) from Error


def GetRunExecutable(ProjectDirectory: Path, Configuration: str) -> Path:
  ProjectName = LoadProjectName(ProjectDirectory)
  if Configuration == "Editor":
    return ProjectDirectory / "Bin" / "x64" / Configuration / f"{ProjectName}-game.exe"
  return ProjectDirectory / "Publish" / Configuration / f"{ProjectName}.exe"


def LoadProjectName(ProjectDirectory: Path) -> str:
  SettingsPath = ProjectDirectory / ".broccoli-project.json"
  try:
    Settings = json.loads(SettingsPath.read_text(encoding="utf-8"))
  except (OSError, json.JSONDecodeError) as Error:
    raise ValueError(f"Could not read project settings '{SettingsPath}': {Error}") from Error
  ProjectName = Settings.get("project_name", "Launcher")
  if not isinstance(ProjectName, str) or not ProjectName.strip():
    raise ValueError(f"Project setting 'project_name' must be a non-empty string: {SettingsPath}")
  return ProjectName


def Run(
  ProjectDirectory: Path,
  Configuration: str,
  ApplicationArguments: list[str],
  *,
  JsonOutput: bool = False,
) -> None:
  ExecutablePath = GetRunExecutable(ProjectDirectory, Configuration)
  WorkingDirectory = ProjectDirectory
  if JsonOutput and Configuration != "Editor":
    # The package launcher exits after spawning Binaries/<game>.exe. Launch the
    # Engine directly so the returned PID belongs to its control registration.
    WorkingDirectory = ExecutablePath.parent
    ExecutablePath = WorkingDirectory / "Binaries" / ExecutablePath.name
  if not ExecutablePath.is_file():
    raise ValueError(f"Executable does not exist: {ExecutablePath}")
  LaunchOptions = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL} if JsonOutput else {}
  Process = subprocess.Popen(
    [str(ExecutablePath), *ApplicationArguments],
    cwd=WorkingDirectory,
    **LaunchOptions,
  )
  if JsonOutput:
    print(
      json.dumps(
        {"pid": Process.pid, "executable": str(ExecutablePath), "configuration": Configuration}
      )
    )
  else:
    print(f"[run] {ExecutablePath}")


def SplitRunApplicationArguments(RawArguments: list[str]) -> tuple[list[str], list[str]]:
  if not RawArguments or RawArguments[0] != "run" or "--" not in RawArguments:
    return RawArguments, []
  SeparatorIndex = RawArguments.index("--")
  return RawArguments[:SeparatorIndex], RawArguments[SeparatorIndex + 1 :]


def IncludeControlArgument(ApplicationArguments: list[str], Control: bool) -> list[str]:
  """Add the Engine control option once when requested by the run command."""

  if Control and "--control" not in ApplicationArguments:
    return [*ApplicationArguments, "--control"]
  return ApplicationArguments


def ResolveRunInvocation(Arguments: argparse.Namespace) -> str:
  if Arguments.latest:
    if Arguments.configuration is None:
      return LoadLatestBuildConfiguration(Arguments.project_dir)
    raise ValueError("Specify either a configuration or --latest.")
  if Arguments.configuration is None:
    raise ValueError("Specify a configuration or --latest.")
  return Arguments.configuration


def Clean(ProjectDirectory: Path, Configuration: str | None, CleanAll: bool) -> None:
  if CleanAll:
    for GeneratedPath in (
      ProjectDirectory / "build" / "windows-x64",
      ProjectDirectory / "build" / "windows-x64-gcc",
      ProjectDirectory / "build" / "windows-x64-gcc26",
      ProjectDirectory / "Intermediate",
      ProjectDirectory / "Bin",
      ProjectDirectory / "Publish",
    ):
      RemovePath(GeneratedPath)
    return

  if Configuration is None:
    raise ValueError("Specify a configuration or --all.")
  CachePath = ProjectDirectory / CMAKE_CACHE_FILE
  if CachePath.is_file():
    SelectedBuildPreset = BuildPreset(ProjectDirectory, Configuration)
    subprocess.run(
      [FindCmakeCommand(), "--build", "--preset", SelectedBuildPreset, "--target", "clean"],
      cwd=ProjectDirectory,
      check=True,
    )
  RemovePath(ProjectDirectory / "Bin" / "x64" / Configuration)
  RemovePath(ProjectDirectory / "Publish" / Configuration)


def CreateParser() -> argparse.ArgumentParser:
  Parser = argparse.ArgumentParser(description="BroccoliEngine build and packaging tools")
  Commands = Parser.add_subparsers(dest="Command", required=True)

  ControlParser = Commands.add_parser(
    "control",
    help="Control a running BROCCOLI ENGINE instance",
    add_help=False,
  )
  ControlParser.add_argument("--pid", type=int, help="PID of the target BROCCOLI ENGINE instance")
  ControlParser.add_argument("arguments", nargs=argparse.REMAINDER)

  BuildParser = Commands.add_parser("build", help="Build a project configuration")
  BuildParser.add_argument("configuration", nargs="?", type=ConfigurationArgument)
  BuildParser.add_argument("--config", "-c", dest="config", type=ConfigurationArgument)
  BuildParser.add_argument("--reconfigure", action="store_true")
  BuildParser.add_argument("--project-dir", type=PathArgument, default=Path.cwd())

  RegenerateParser = Commands.add_parser("regenerate", help="Regenerate the CMake project model")
  RegenerateParser.add_argument("--project-dir", type=PathArgument, default=Path.cwd())

  RunParser = Commands.add_parser(
    "run",
    help="Run a built project configuration",
    description=(
      "Run a built project configuration. Arguments after '--' are passed directly to the Engine."
    ),
    epilog=(
      "Engine arguments (pass after '--'):\n"
      "  --window-hidden                    Hide the window before initialization (offscreen rendering remains active)\n"
      "  --engine-update running|stopped    Initial automatic Engine update mode (default: running)\n"
      "  --step-delta-time <seconds>        Fixed delta time for stepping and first frame after resume (0 < dt <= 0.1, default: 1/60)\n\n"
      "Example:\n"
      "  broccoli.bat run Debug --control --json -- --window-hidden --engine-update stopped --step-delta-time 0.016666667"
    ),
    formatter_class=argparse.RawDescriptionHelpFormatter,
  )
  RunParser.add_argument(
    "configuration",
    nargs="?",
    type=ConfigurationArgument,
    help="Build configuration to run (Debug, Editor, Release)",
  )
  RunParser.add_argument(
    "--control", action="store_true", help="Launch the Engine with the Automation Control Server enabled"
  )
  RunParser.add_argument(
    "--json",
    dest="JsonOutput",
    action="store_true",
    help="Launch the Engine binary directly and print pid, executable, and configuration as JSON",
  )
  RunParser.add_argument(
    "--latest", action="store_true", help="Run the most recently built configuration"
  )
  RunParser.add_argument(
    "--project-dir", type=PathArgument, default=Path.cwd(), help="Project directory (default: current directory)"
  )

  CleanParser = Commands.add_parser("clean", help="Remove build output for a configuration")
  CleanParser.add_argument("configuration", nargs="?", type=ConfigurationArgument)
  CleanParser.add_argument("--all", action="store_true", dest="clean_all")
  CleanParser.add_argument("--project-dir", type=PathArgument, default=Path.cwd())

  PrepareParser = Commands.add_parser("prepare-output", help="Remove generated runtime output")
  PrepareParser.add_argument("--output-dir", type=PathArgument, required=True)

  PluginsParser = Commands.add_parser(
    "generate-plugins", help="Generate the CMake plugin selection for a project"
  )
  PluginsParser.add_argument("--project-dir", type=PathArgument, required=True)
  PluginsParser.add_argument("--changed-exit-code", action="store_true")

  StageParser = Commands.add_parser("stage-runtime", help="Stage local runtime dependencies")
  StageParser.add_argument("--configuration", required=True)
  StageParser.add_argument("--engine-dir", type=PathArgument, required=True)
  StageParser.add_argument("--game-dir", type=PathArgument, required=True)
  StageParser.add_argument("--output-dir", type=PathArgument, required=True)
  StageParser.add_argument("--engine-binary", type=PathArgument, required=True)
  StageParser.add_argument("--game-name", required=True)
  StageParser.add_argument("--convert-levels-script", type=PathArgument, required=True)
  StageParser.add_argument("--mingw-runtime", action="append", type=PathArgument, default=[])
  StageParser.add_argument("--plugin-dependency", action="append", type=PathArgument, default=[])

  PackageParser = Commands.add_parser("package-runtime", help="Create a distributable package")
  PackageParser.add_argument("--configuration", required=True)
  PackageParser.add_argument("--output-dir", type=PathArgument, required=True)
  PackageParser.add_argument("--publish-dir", type=PathArgument, required=True)
  PackageParser.add_argument("--game-binary", type=PathArgument, required=True)
  PackageParser.add_argument("--engine-binary", type=PathArgument, required=True)
  PackageParser.add_argument("--game-name", required=True)
  PackageParser.add_argument("--convert-levels-script", type=PathArgument, required=True)
  PackageParser.add_argument("--bootstrap-binary", type=PathArgument, required=True)
  PackageParser.add_argument("--plugin-dependency", action="append", type=PathArgument, default=[])
  PackageParser.add_argument("--mingw-runtime", action="append", type=PathArgument, default=[])

  VerifyParser = Commands.add_parser("verify-runtime", help="Verify runtime artifacts")
  VerifyParser.add_argument("--output-dir", type=PathArgument, required=True)
  VerifyParser.add_argument("--game-name", required=True)
  VerifyParser.add_argument("--publish-dir", type=PathArgument)
  VerifyParser.add_argument("--configuration")
  VerifyParser.add_argument("--plugin-dependency", action="append", type=PathArgument, default=[])
  VerifyParser.add_argument("--mingw-runtime", action="append", type=PathArgument, default=[])
  WorktreeParser = Commands.add_parser("worktree", help="Set up an existing Git worktree")
  WorktreeCommands = WorktreeParser.add_subparsers(dest="worktree_command", required=True)
  WorktreeSetupParser = WorktreeCommands.add_parser(
    "setup", help="Copy local development setup to an existing worktree"
  )
  WorktreeSetupParser.add_argument("path", type=PathArgument)
  return Parser


def Main() -> int:
  if len(sys.argv) > 1 and sys.argv[1] == "control":
    return RunControl(sys.argv[2:], Path.cwd())

  CliArguments, ApplicationArguments = SplitRunApplicationArguments(sys.argv[1:])
  Arguments = CreateParser().parse_args(CliArguments)
  try:
    if Arguments.Command == "control":
      ControlArguments = Arguments.arguments
      if Arguments.pid is not None:
        ControlArguments = ["--pid", str(Arguments.pid), *ControlArguments]
      return RunControl(ControlArguments, Path.cwd())
    if Arguments.Command == "build":
      if Arguments.configuration is not None and Arguments.config is not None:
        raise ValueError(
          "Specify the configuration either as a positional argument or with --config/-c."
        )
      Build(
        Arguments.project_dir,
        Arguments.config or Arguments.configuration or "Debug",
        Arguments.reconfigure,
      )
    elif Arguments.Command == "regenerate":
      Regenerate(Arguments.project_dir)
    elif Arguments.Command == "run":
      Configuration = ResolveRunInvocation(Arguments)
      Run(
        Arguments.project_dir,
        Configuration,
        IncludeControlArgument(ApplicationArguments, Arguments.control),
        **({"JsonOutput": True} if Arguments.JsonOutput else {}),
      )
    elif Arguments.Command == "clean":
      if Arguments.configuration is not None and Arguments.clean_all:
        raise ValueError("Specify either a configuration or --all.")
      Clean(Arguments.project_dir, Arguments.configuration, Arguments.clean_all)
    elif Arguments.Command == "generate-plugins":
      PluginConfigurations = LoadPluginConfigurations(Arguments.project_dir)
      Changed = GeneratePluginsCmake(Arguments.project_dir, PluginConfigurations)
      if Changed and Arguments.changed_exit_code:
        return 2
    elif Arguments.Command == "prepare-output":
      PrepareOutput(Arguments.output_dir)
    elif Arguments.Command == "stage-runtime":
      StageRuntime(
        Arguments.configuration,
        Arguments.engine_dir,
        Arguments.game_dir,
        Arguments.output_dir,
        Arguments.engine_binary,
        Arguments.game_name,
        Arguments.convert_levels_script,
        Arguments.mingw_runtime,
        Arguments.plugin_dependency,
      )
    elif Arguments.Command == "package-runtime":
      PackageRuntime(
        Arguments.configuration,
        Arguments.output_dir,
        Arguments.publish_dir,
        Arguments.game_binary,
        Arguments.engine_binary,
        Arguments.game_name,
        Arguments.convert_levels_script,
        Arguments.bootstrap_binary,
        Arguments.plugin_dependency,
        Arguments.mingw_runtime,
      )
    elif Arguments.Command == "verify-runtime":
      VerifyRuntime(
        Arguments.output_dir,
        Arguments.game_name,
        Arguments.publish_dir,
        Arguments.plugin_dependency,
        Arguments.mingw_runtime,
        Arguments.configuration,
      )
    elif Arguments.Command == "worktree":
      if Arguments.worktree_command == "setup":
        SetupWorktree(Path.cwd().resolve(), Arguments.path)
        print(f"Set up worktree: {Arguments.path}")
  except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as Error:
    print(Error, file=sys.stderr)
    return 1
  return 0
