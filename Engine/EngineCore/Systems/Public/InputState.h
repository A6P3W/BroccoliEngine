#pragma once

#include <array>
#include <cstddef>

#include "InputTypes.h"

constexpr std::size_t InputKeyCount = static_cast<std::size_t>(EKey::Count);
constexpr std::size_t InputMouseButtonCount = static_cast<std::size_t>(EMouseButton::Count);
constexpr std::size_t InputGamepadButtonCount = static_cast<std::size_t>(EGamepadButton::Count);
constexpr std::size_t InputGamepadAxisCount = 6;

/// @brief Controlが1回の更新で3つの入力デバイスへ渡す状態。マウス位置は1920x1080の仮想スクリーン座標。
struct FInputState {
  std::array<bool, InputKeyCount> Keys{};
  std::array<bool, InputMouseButtonCount> MouseButtons{};
  std::array<bool, InputGamepadButtonCount> GamepadButtons{};
  std::array<float, InputGamepadAxisCount> GamepadAxes{};  ///< ゲームに届く値（遊びを通した後）
  int MouseX = 960;
  int MouseY = 540;
  int PreviousMouseX = 960;
  int PreviousMouseY = 540;
  float MouseWheel = 0.0f;
};
