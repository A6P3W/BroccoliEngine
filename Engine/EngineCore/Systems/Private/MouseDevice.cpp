#include "MouseDevice.h"

#include <array>
#include <cstddef>

#include "InputState.h"

namespace {
constexpr std::size_t MouseButtonCount = static_cast<std::size_t>(EMouseButton::Count);

bool IsValidButtonCode(int Code) {
  return Code >= 0 && static_cast<std::size_t>(Code) < MouseButtonCount;
}
}  // namespace

struct MouseDevice::Impl {
  std::array<bool, MouseButtonCount> Buttons{};
  std::array<bool, MouseButtonCount> PreviousButtons{};
  float WheelDelta = 0.0f;
  int MouseX = 0;
  int MouseY = 0;
  int MouseDeltaX = 0;
  int MouseDeltaY = 0;
};

MouseDevice::MouseDevice() : ImplPtr(new Impl()) {}

MouseDevice::~MouseDevice() { delete ImplPtr; }

void MouseDevice::Update(const FInputState& State) {
  ImplPtr->PreviousButtons = ImplPtr->Buttons;
  ImplPtr->Buttons = State.MouseButtons;
  ImplPtr->WheelDelta = State.MouseWheel;
  ImplPtr->MouseX = State.MouseX;
  ImplPtr->MouseY = State.MouseY;
  ImplPtr->MouseDeltaX = State.MouseDeltaX;
  ImplPtr->MouseDeltaY = State.MouseDeltaY;
}

bool MouseDevice::HasInputThisFrame() const {
  for (std::size_t Index = 0; Index < MouseButtonCount; ++Index) {
    if (!ImplPtr->PreviousButtons[Index] && ImplPtr->Buttons[Index]) return true;
  }
  const bool Moved = ImplPtr->MouseDeltaX != 0 || ImplPtr->MouseDeltaY != 0;
  return ImplPtr->WheelDelta != 0.0f || Moved;
}

bool MouseDevice::GetPressStart(int Code) const {
  if (!IsValidButtonCode(Code)) return false;
  return !ImplPtr->PreviousButtons[Code] && ImplPtr->Buttons[Code];
}

bool MouseDevice::GetPressing(int Code) const {
  return IsValidButtonCode(Code) && ImplPtr->Buttons[Code];
}

bool MouseDevice::GetRelease(int Code) const {
  if (!IsValidButtonCode(Code)) return false;
  return ImplPtr->PreviousButtons[Code] && !ImplPtr->Buttons[Code];
}

float MouseDevice::GetAxis(int AxisId) const {
  if (AxisId == AxisID::Wheel) return ImplPtr->WheelDelta;
  if (AxisId == AxisID::MouseX) return static_cast<float>(ImplPtr->MouseDeltaX);
  if (AxisId == AxisID::MouseY) return static_cast<float>(ImplPtr->MouseDeltaY);
  return 0.0f;
}

int MouseDevice::GetMouseX() const { return ImplPtr->MouseX; }

int MouseDevice::GetMouseY() const { return ImplPtr->MouseY; }
