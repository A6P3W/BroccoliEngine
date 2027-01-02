#include "KeyboardDevice.h"

#include <array>
#include <cstddef>

#include "InputState.h"

namespace {
constexpr std::size_t KeyCount = static_cast<std::size_t>(EKey::Count);

bool IsValidKeyCode(int Code) { return Code >= 0 && static_cast<std::size_t>(Code) < KeyCount; }
}  // namespace

struct KeyboardDevice::Impl {
  std::array<bool, KeyCount> Keys{};
  std::array<bool, KeyCount> PreviousKeys{};
};

KeyboardDevice::KeyboardDevice() : ImplPtr(new Impl()) {}

KeyboardDevice::~KeyboardDevice() { delete ImplPtr; }

void KeyboardDevice::Update(const FInputState& State) {
  ImplPtr->PreviousKeys = ImplPtr->Keys;
  ImplPtr->Keys = State.Keys;
}

bool KeyboardDevice::HasInputThisFrame() const {
  for (std::size_t Index = 0; Index < KeyCount; ++Index) {
    if (!ImplPtr->PreviousKeys[Index] && ImplPtr->Keys[Index]) return true;
  }
  return false;
}

bool KeyboardDevice::GetPressStart(int Code) const {
  if (!IsValidKeyCode(Code)) return false;
  return !ImplPtr->PreviousKeys[Code] && ImplPtr->Keys[Code];
}

bool KeyboardDevice::GetPressing(int Code) const {
  return IsValidKeyCode(Code) && ImplPtr->Keys[Code];
}

bool KeyboardDevice::GetRelease(int Code) const {
  if (!IsValidKeyCode(Code)) return false;
  return ImplPtr->PreviousKeys[Code] && !ImplPtr->Keys[Code];
}
