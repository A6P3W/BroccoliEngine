#include "GamePadDevice.h"

#include <array>
#include <cstddef>

#include "InputState.h"

namespace {
constexpr std::size_t GamepadButtonCount = static_cast<std::size_t>(EGamepadButton::Count);
constexpr std::size_t GamepadAxisCount = 6;

bool IsValidButtonCode(int Code) {
  return Code >= 0 && static_cast<std::size_t>(Code) < GamepadButtonCount;
}
}  // namespace

struct GamepadDevice::Impl {
  std::array<bool, GamepadButtonCount> Buttons{};
  std::array<bool, GamepadButtonCount> PreviousButtons{};
  std::array<float, GamepadAxisCount> Axes{};
};

GamepadDevice::GamepadDevice() : ImplPtr(new Impl()) {}

GamepadDevice::~GamepadDevice() { delete ImplPtr; }

void GamepadDevice::Update(const FInputState& State) {
  ImplPtr->PreviousButtons = ImplPtr->Buttons;
  ImplPtr->Buttons = State.GamepadButtons;
  ImplPtr->Axes = State.GamepadAxes;
}

bool GamepadDevice::HasInputThisFrame() const {
  for (std::size_t Index = 0; Index < GamepadButtonCount; ++Index) {
    if (!ImplPtr->PreviousButtons[Index] && ImplPtr->Buttons[Index]) return true;
  }
  for (float Axis : ImplPtr->Axes) {
    if (Axis != 0.0f) return true;
  }
  return false;
}

bool GamepadDevice::GetPressStart(int Code) const {
  if (!IsValidButtonCode(Code)) return false;
  return !ImplPtr->PreviousButtons[Code] && ImplPtr->Buttons[Code];
}

bool GamepadDevice::GetPressing(int Code) const {
  return IsValidButtonCode(Code) && ImplPtr->Buttons[Code];
}

bool GamepadDevice::GetRelease(int Code) const {
  if (!IsValidButtonCode(Code)) return false;
  return ImplPtr->PreviousButtons[Code] && !ImplPtr->Buttons[Code];
}

float GamepadDevice::GetAxis(int AxisId) const {
  if (AxisId >= 0 && static_cast<std::size_t>(AxisId) < ImplPtr->Axes.size()) {
    return ImplPtr->Axes[AxisId];
  }
  return 0.0f;
}
