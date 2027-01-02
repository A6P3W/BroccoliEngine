#include "InputState.h"

#include <algorithm>
#include <cmath>

bool FInputState::IsHolding() const {
  return std::ranges::contains(Keys, true) || std::ranges::contains(MouseButtons, true) ||
         std::ranges::contains(GamepadButtons, true) ||
         std::ranges::any_of(GamepadAxes, [](float Axis) { return Axis != 0.0f; });
}

float ApplyStickDeadzone(float Value) {
  constexpr float Deadzone = 0.2f;
  Value = std::clamp(Value, -1.0f, 1.0f);
  if (std::abs(Value) < Deadzone) return 0.0f;
  if (Value > 0.0f) return (Value - Deadzone) / (1.0f - Deadzone);
  return (Value + Deadzone) / (1.0f - Deadzone);
}
