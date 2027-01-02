#include "ControlInputSource.h"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <format>
#include <limits>
#include <string_view>
#include <utility>

#include "AutomationError.h"
#include "EngineDefine.h"
#include "EngineUpdateControl.h"
#include "GamePadDevice.h"
#include "InputManager.h"

namespace {
enum class EInputKind {
  Key,
  MouseButton,
  MousePosition,
  MouseWheel,
  GamepadButton,
  GamepadStick,
  GamepadTrigger,
};

struct FInputDefinition {
  std::string_view Name;
  EInputKind Kind;
  std::size_t Index = 0;
};

constexpr FInputDefinition Key(std::string_view Name, EKey Value) {
  return {Name, EInputKind::Key, static_cast<std::size_t>(Value)};
}
constexpr FInputDefinition Mouse(std::string_view Name, EMouseButton Value) {
  return {Name, EInputKind::MouseButton, static_cast<std::size_t>(Value)};
}
constexpr FInputDefinition Gamepad(std::string_view Name, EGamepadButton Value) {
  return {Name, EInputKind::GamepadButton, static_cast<std::size_t>(Value)};
}
constexpr FInputDefinition Stick(std::string_view Name, AxisID Value) {
  return {Name, EInputKind::GamepadStick, static_cast<std::size_t>(Value)};
}
constexpr FInputDefinition Trigger(std::string_view Name, AxisID Value) {
  return {Name, EInputKind::GamepadTrigger, static_cast<std::size_t>(Value)};
}

constexpr FInputDefinition Definitions[] = {
    Key("A", EKey::A),
    Key("B", EKey::B),
    Key("C", EKey::C),
    Key("D", EKey::D),
    Key("E", EKey::E),
    Key("F", EKey::F),
    Key("G", EKey::G),
    Key("H", EKey::H),
    Key("I", EKey::I),
    Key("J", EKey::J),
    Key("K", EKey::K),
    Key("L", EKey::L),
    Key("M", EKey::M),
    Key("N", EKey::N),
    Key("O", EKey::O),
    Key("P", EKey::P),
    Key("Q", EKey::Q),
    Key("R", EKey::R),
    Key("S", EKey::S),
    Key("T", EKey::T),
    Key("U", EKey::U),
    Key("V", EKey::V),
    Key("W", EKey::W),
    Key("X", EKey::X),
    Key("Y", EKey::Y),
    Key("Z", EKey::Z),
    Key("Zero", EKey::Zero),
    Key("One", EKey::One),
    Key("Two", EKey::Two),
    Key("Three", EKey::Three),
    Key("Four", EKey::Four),
    Key("Five", EKey::Five),
    Key("Six", EKey::Six),
    Key("Seven", EKey::Seven),
    Key("Eight", EKey::Eight),
    Key("Nine", EKey::Nine),
    Key("Up", EKey::Up),
    Key("Down", EKey::Down),
    Key("Left", EKey::Left),
    Key("Right", EKey::Right),
    Key("Space", EKey::Space),
    Key("Enter", EKey::Enter),
    Key("Escape", EKey::Escape),
    Key("Backspace", EKey::Backspace),
    Key("Delete", EKey::Delete),
    Key("LeftShift", EKey::LeftShift),
    Key("RightShift", EKey::RightShift),
    Key("LeftControl", EKey::LeftControl),
    Key("RightControl", EKey::RightControl),
    Mouse("MouseLeft", EMouseButton::Left),
    Mouse("MouseRight", EMouseButton::Right),
    Mouse("MouseMiddle", EMouseButton::Middle),
    {"MousePosition", EInputKind::MousePosition},
    {"MouseWheel", EInputKind::MouseWheel},
    Gamepad("GamepadSouth", EGamepadButton::South),
    Gamepad("GamepadEast", EGamepadButton::East),
    Gamepad("GamepadWest", EGamepadButton::West),
    Gamepad("GamepadNorth", EGamepadButton::North),
    Gamepad("GamepadStart", EGamepadButton::Start),
    Gamepad("GamepadBack", EGamepadButton::Back),
    Gamepad("GamepadDPadUp", EGamepadButton::DPadUp),
    Gamepad("GamepadDPadDown", EGamepadButton::DPadDown),
    Gamepad("GamepadDPadLeft", EGamepadButton::DPadLeft),
    Gamepad("GamepadDPadRight", EGamepadButton::DPadRight),
    Gamepad("GamepadLeftBumper", EGamepadButton::LeftBumper),
    Gamepad("GamepadRightBumper", EGamepadButton::RightBumper),
    Gamepad("GamepadLeftStick", EGamepadButton::LeftStick),
    Gamepad("GamepadRightStick", EGamepadButton::RightStick),
    Stick("GamepadLeftX", AxisID::LeftX),
    Stick("GamepadLeftY", AxisID::LeftY),
    Stick("GamepadRightX", AxisID::RightX),
    Stick("GamepadRightY", AxisID::RightY),
    Trigger("GamepadLeftTrigger", AxisID::LeftTrigger),
    Trigger("GamepadRightTrigger", AxisID::RightTrigger),
};
static_assert(
    std::size(Definitions) ==
    InputKeyCount + InputMouseButtonCount + InputGamepadButtonCount + InputGamepadAxisCount + 2
);

const FInputDefinition* FindDefinition(std::string_view Name) {
  const auto* Found = std::ranges::find(Definitions, Name, &FInputDefinition::Name);
  return Found == std::end(Definitions) ? nullptr : Found;
}

bool IsButton(EInputKind Kind) {
  return Kind == EInputKind::Key || Kind == EInputKind::MouseButton ||
         Kind == EInputKind::GamepadButton;
}

bool IsMomentary(EInputKind Kind) {
  return Kind == EInputKind::MousePosition || Kind == EInputKind::MouseWheel;
}

int64_t GetEnd(const FInputItem& Item) { return Item.At + Item.Updates.value_or(1); }

bool IsHeld(const FInputState& State, const FInputDefinition& Definition) {
  switch (Definition.Kind) {
    case EInputKind::Key:
      return State.Keys[Definition.Index];
    case EInputKind::MouseButton:
      return State.MouseButtons[Definition.Index];
    case EInputKind::GamepadButton:
      return State.GamepadButtons[Definition.Index];
    case EInputKind::GamepadStick:
    case EInputKind::GamepadTrigger:
      return State.GamepadAxes[Definition.Index] != 0.0f;
    case EInputKind::MousePosition:
    case EInputKind::MouseWheel:
      return false;
  }
  return false;
}

std::vector<std::string_view> GetHeldNames(const FInputState& State) {
  std::vector<std::string_view> Names;
  for (const FInputDefinition& Definition : Definitions) {
    if (IsHeld(State, Definition)) Names.push_back(Definition.Name);
  }
  return Names;
}

void ApplyItem(FInputState& State, const FInputDefinition& Definition, const FInputItem& Item) {
  switch (Definition.Kind) {
    case EInputKind::Key:
      State.Keys[Definition.Index] = true;
      break;
    case EInputKind::MouseButton:
      State.MouseButtons[Definition.Index] = true;
      break;
    case EInputKind::GamepadButton:
      State.GamepadButtons[Definition.Index] = true;
      break;
    case EInputKind::GamepadStick:
      State.GamepadAxes[Definition.Index] = ApplyStickDeadzone(static_cast<float>(*Item.Value));
      break;
    case EInputKind::GamepadTrigger:
      State.GamepadAxes[Definition.Index] = static_cast<float>(*Item.Value);
      break;
    case EInputKind::MousePosition:
      State.MouseX = static_cast<int>(*Item.X);
      State.MouseY = static_cast<int>(*Item.Y);
      break;
    case EInputKind::MouseWheel:
      State.MouseWheel = static_cast<float>(*Item.Value);
      break;
  }
}

std::string DescribeUnknownInput() {
  std::string Message = "unknown input name. Available names:";
  for (const FInputDefinition& Definition : Definitions) {
    Message += ' ';
    Message += Definition.Name;
  }
  return Message;
}

/// @return 不正な理由。正しければ空文字列
std::string ValidateItem(const FInputItem& Item) {
  const FInputDefinition* Definition = FindDefinition(Item.Input);
  if (Definition == nullptr) return DescribeUnknownInput();
  constexpr int64_t Limit = ControlInputSource::MaxScheduleUpdates;
  if (Item.At < 0 || Item.At >= Limit) {
    return std::format("at must be between 0 and {}.", Limit - 1);
  }
  if (IsMomentary(Definition->Kind) && Item.Updates) {
    return "updates is not allowed because this input is set at a single update.";
  }
  if (Item.Updates && (*Item.Updates < 1 || *Item.Updates > Limit)) {
    return std::format("updates must be between 1 and {}.", Limit);
  }
  if (GetEnd(Item) > Limit) {
    return std::format("at + updates must not exceed {}.", Limit);
  }

  if (Definition->Kind == EInputKind::MousePosition) {
    if (Item.Value) return "value is not allowed; use x and y.";
    if (!Item.X || !Item.Y || *Item.X < 0 || *Item.X >= VirtualWidth || *Item.Y < 0 ||
        *Item.Y >= VirtualHeight) {
      return std::format(
          "x must be between 0 and {} and y must be between 0 and {}.",
          VirtualWidth - 1,
          VirtualHeight - 1
      );
    }
    return {};
  }
  if (Item.X || Item.Y) return "x and y are allowed only for MousePosition.";
  if (IsButton(Definition->Kind)) {
    return Item.Value ? "value is not allowed for a key or a button." : "";
  }
  if (!Item.Value) return "value is required.";
  if (Definition->Kind == EInputKind::MouseWheel) {
    return std::abs(*Item.Value) <= std::numeric_limits<float>::max()
               ? ""
               : "value must be a finite 32-bit floating-point value.";
  }
  const double Minimum = Definition->Kind == EInputKind::GamepadStick ? -1.0 : 0.0;
  if (!(*Item.Value >= Minimum && *Item.Value <= 1.0)) {
    return std::format("value must be between {} and 1.", Minimum);
  }
  return {};
}

/// @return 同じ入力の時間が重なる、または離れる更新がない理由。問題がなければ空文字列
std::string FindOverlap(std::span<const FInputItem> Items) {
  std::vector<const FInputItem*> Sorted;
  Sorted.reserve(Items.size());
  for (const FInputItem& Item : Items) Sorted.push_back(&Item);
  std::ranges::sort(Sorted, {}, [](const FInputItem* Item) {
    return std::pair<std::string_view, int64_t>(Item->Input, Item->At);
  });
  for (std::size_t Index = 1; Index < Sorted.size(); ++Index) {
    const FInputItem& First = *Sorted[Index - 1];
    const FInputItem& Second = *Sorted[Index];
    if (First.Input != Second.Input) continue;
    if (GetEnd(First) > Second.At) {
      return std::format("'{}' is scheduled more than once at update {}.", First.Input, Second.At);
    }
    if (GetEnd(First) == Second.At && IsButton(FindDefinition(First.Input)->Kind)) {
      return std::format(
          "'{}' needs at least one update between presses; the next press can start at {}.",
          First.Input,
          Second.At + 1
      );
    }
  }
  return {};
}

nlohmann::json InvalidArgument(std::string_view Message) {
  return MakeAutomationError(EAutomationErrorCode::InvalidArgument, Message);
}
}  // namespace

ControlInputSource::ControlInputSource(const FEngineUpdateControl& InUpdateControl)
    : UpdateControl(InUpdateControl), SceneGeneration(InUpdateControl.GetSceneGeneration()) {}

nlohmann::json ControlInputSource::Send(std::span<const FInputItem> Items) {
  if (Items.size() > MaxItems) {
    return InvalidArgument(std::format("inputs must not contain more than {} items.", MaxItems));
  }
  for (std::size_t Index = 0; Index < Items.size(); ++Index) {
    if (const std::string Reason = ValidateItem(Items[Index]); !Reason.empty()) {
      return InvalidArgument(std::format("inputs[{}] '{}': {}", Index, Items[Index].Input, Reason));
    }
  }
  if (const std::string Reason = FindOverlap(Items); !Reason.empty()) {
    return InvalidArgument(Reason);
  }

  InputManager& Input = InputManager::GetInstance();
  Input.UseSource(*this);
  const FInputTurn Turn = Input.GetTurn(*this);
  const std::vector<std::string_view> Held =
      Turn.NeedsRelease ? std::vector<std::string_view>{} : GetHeldNames(Turn.LastState);
  Schedule.assign(Items.begin(), Items.end());
  ScheduleLength = Held.empty() ? 0 : 1;
  for (const FInputItem& Item : Schedule) {
    const FInputDefinition& Definition = *FindDefinition(Item.Input);
    FInputState Applied;
    ApplyItem(Applied, Definition, Item);
    const int64_t ReleaseUpdate = IsHeld(Applied, Definition) ? 1 : 0;
    ScheduleLength = (std::max)(ScheduleLength, GetEnd(Item) + ReleaseUpdate);
  }
  NextUpdate = 0;
  IdleUpdates = 0;
  RecordStart = true;
  StartedUpdate.reset();

  FInputState First;
  for (const FInputItem& Item : Schedule) {
    if (Item.At == 0) ApplyItem(First, *FindDefinition(Item.Input), Item);
  }
  nlohmann::json Continued = nlohmann::json::array();
  for (const std::string_view Name : Held) {
    if (IsHeld(First, *FindDefinition(Name))) Continued.push_back(Name);
  }
  return {
      {"updatesUntilIdle", ScheduleLength + (Turn.NeedsRelease ? 1 : 0)},
      {"continued", std::move(Continued)}
  };
}

void ControlInputSource::Release() {
  InputManager& Input = InputManager::GetInstance();
  if (!Input.GetTurn(*this).Active) return;
  ClearSchedule();
  Input.ReturnToHuman(*this);
}

void ControlInputSource::DiscardScheduleOnLevelChange() {
  const uint64_t Current = UpdateControl.GetSceneGeneration();
  if (SceneGeneration == Current) return;
  SceneGeneration = Current;
  const FInputTurn Turn = InputManager::GetInstance().GetTurn(*this);
  if (!Turn.Active) return;
  ClearSchedule();
  if (!Turn.NeedsRelease && Turn.LastState.IsHolding()) ScheduleLength = 1;
}

void ControlInputSource::ClearSchedule() {
  Schedule.clear();
  ScheduleLength = 0;
  NextUpdate = 0;
  IdleUpdates = 0;
  RecordStart = false;
}

void ControlInputSource::Restart() {
  const FInputState Initial;
  MouseX = Initial.MouseX;
  MouseY = Initial.MouseY;
}

FInputRead ControlInputSource::Read() {
  if (RecordStart) {
    StartedUpdate = UpdateControl.GetCompletedUpdates() + 1;
    RecordStart = false;
  }
  FInputRead Result;
  FInputState& State = Result.State;
  State.MouseX = MouseX;
  State.MouseY = MouseY;
  if (NextUpdate < ScheduleLength) {
    for (const FInputItem& Item : Schedule) {
      if (Item.At <= NextUpdate && NextUpdate < GetEnd(Item)) {
        ApplyItem(State, *FindDefinition(Item.Input), Item);
      }
    }
    ++NextUpdate;
  } else if (!UpdateControl.IsStepUpdate()) {
    Result.ReturnToHuman = ++IdleUpdates >= IdleUpdatesBeforeRelease;
  }
  State.MouseDeltaX = State.MouseX - MouseX;
  State.MouseDeltaY = State.MouseY - MouseY;
  MouseX = State.MouseX;
  MouseY = State.MouseY;
  return Result;
}

nlohmann::json ControlInputSource::GetState() const {
  const FInputTurn Turn = InputManager::GetInstance().GetTurn(*this);
  const char* OwnerName = "human";
  int64_t RemainingUpdates = 0;
  if (Turn.Active) {
    OwnerName = "control";
    RemainingUpdates = ScheduleLength - NextUpdate + (Turn.NeedsRelease ? 1 : 0);
  } else if (Turn.LastFromControl && Turn.NeedsRelease) {
    OwnerName = "releasing";
    RemainingUpdates = 1;
  }
  return {
      {"owner", OwnerName},
      {"startedUpdate", StartedUpdate ? nlohmann::json(*StartedUpdate) : nlohmann::json(nullptr)},
      {"remainingUpdates", RemainingUpdates},
      {"pressed",
       Turn.LastFromControl ? GetHeldNames(Turn.LastState) : std::vector<std::string_view>{}}
  };
}
