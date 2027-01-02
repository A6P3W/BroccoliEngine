#include "HumanInputSource.h"

#include <algorithm>
#include <array>
#include <cstddef>

#include "BroccoliRaylib.h"
#include "EngineDefine.h"
#include "GamePadDevice.h"

namespace {
constexpr int GamepadIndex = 0;

int ToRaylibKey(EKey Key) {
  static constexpr std::array<int, InputKeyCount> KeyMap = {
      KEY_A,
      KEY_B,
      KEY_C,
      KEY_D,
      KEY_E,
      KEY_F,
      KEY_G,
      KEY_H,
      KEY_I,
      KEY_J,
      KEY_K,
      KEY_L,
      KEY_M,
      KEY_N,
      KEY_O,
      KEY_P,
      KEY_Q,
      KEY_R,
      KEY_S,
      KEY_T,
      KEY_U,
      KEY_V,
      KEY_W,
      KEY_X,
      KEY_Y,
      KEY_Z,
      KEY_ZERO,
      KEY_ONE,
      KEY_TWO,
      KEY_THREE,
      KEY_FOUR,
      KEY_FIVE,
      KEY_SIX,
      KEY_SEVEN,
      KEY_EIGHT,
      KEY_NINE,
      KEY_UP,
      KEY_DOWN,
      KEY_LEFT,
      KEY_RIGHT,
      KEY_SPACE,
      KEY_ENTER,
      KEY_ESCAPE,
      KEY_BACKSPACE,
      KEY_DELETE,
      KEY_LEFT_SHIFT,
      KEY_RIGHT_SHIFT,
      KEY_LEFT_CONTROL,
      KEY_RIGHT_CONTROL,
  };
  const std::size_t Index = static_cast<std::size_t>(Key);
  return Index < KeyMap.size() ? KeyMap[Index] : KEY_NULL;
}

int ToRaylibMouseButton(EMouseButton Button) {
  static constexpr std::array<int, InputMouseButtonCount> ButtonMap = {
      MOUSE_BUTTON_LEFT,
      MOUSE_BUTTON_RIGHT,
      MOUSE_BUTTON_MIDDLE,
  };
  const std::size_t Index = static_cast<std::size_t>(Button);
  return Index < ButtonMap.size() ? ButtonMap[Index] : MOUSE_BUTTON_LEFT;
}

void GetVirtualMousePoint(int& OutX, int& OutY) {
  const Vector2 MousePosition = GetMousePosition();
  const int ScreenWidth = GetScreenWidth();
  const int ScreenHeight = GetScreenHeight();
  if (ScreenWidth <= 0 || ScreenHeight <= 0) {
    OutX = static_cast<int>(MousePosition.x);
    OutY = static_cast<int>(MousePosition.y);
    return;
  }

  const float ScaleX = static_cast<float>(ScreenWidth) / VirtualWidth;
  const float ScaleY = static_cast<float>(ScreenHeight) / VirtualHeight;
  const float Scale = (std::min)(ScaleX, ScaleY);
  if (Scale <= 0.0f) {
    OutX = 0;
    OutY = 0;
    return;
  }

  const int DrawWidth = static_cast<int>(VirtualWidth * Scale);
  const int DrawHeight = static_cast<int>(VirtualHeight * Scale);
  const int DrawX = (ScreenWidth - DrawWidth) / 2;
  const int DrawY = (ScreenHeight - DrawHeight) / 2;
  OutX = static_cast<int>((MousePosition.x - DrawX) / Scale);
  OutY = static_cast<int>((MousePosition.y - DrawY) / Scale);
}
int ToRaylibGamepadButton(EGamepadButton Button) {
  static constexpr std::array<int, InputGamepadButtonCount> ButtonMap = {
      GAMEPAD_BUTTON_RIGHT_FACE_DOWN,
      GAMEPAD_BUTTON_RIGHT_FACE_RIGHT,
      GAMEPAD_BUTTON_RIGHT_FACE_LEFT,
      GAMEPAD_BUTTON_RIGHT_FACE_UP,
      GAMEPAD_BUTTON_MIDDLE_RIGHT,
      GAMEPAD_BUTTON_MIDDLE_LEFT,
      GAMEPAD_BUTTON_LEFT_FACE_UP,
      GAMEPAD_BUTTON_LEFT_FACE_DOWN,
      GAMEPAD_BUTTON_LEFT_FACE_LEFT,
      GAMEPAD_BUTTON_LEFT_FACE_RIGHT,
      GAMEPAD_BUTTON_LEFT_TRIGGER_1,
      GAMEPAD_BUTTON_RIGHT_TRIGGER_1,
      GAMEPAD_BUTTON_LEFT_THUMB,
      GAMEPAD_BUTTON_RIGHT_THUMB,
  };
  const std::size_t Index = static_cast<std::size_t>(Button);
  return Index < ButtonMap.size() ? ButtonMap[Index] : GAMEPAD_BUTTON_UNKNOWN;
}

float NormalizeTrigger(float Value) { return std::clamp((Value + 1.0f) * 0.5f, 0.0f, 1.0f); }

float ReadStick(int RaylibAxis) {
  return ApplyStickDeadzone(GetGamepadAxisMovement(GamepadIndex, RaylibAxis));
}

float ReadTrigger(int RaylibAxis) {
  return NormalizeTrigger(GetGamepadAxisMovement(GamepadIndex, RaylibAxis));
}

void ReadGamepad(FInputState& State) {
  if (!IsGamepadAvailable(GamepadIndex)) return;
  for (std::size_t Index = 0; Index < InputGamepadButtonCount; ++Index) {
    State.GamepadButtons[Index] = IsGamepadButtonDown(
        GamepadIndex, ToRaylibGamepadButton(static_cast<EGamepadButton>(Index))
    );
  }
  State.GamepadAxes[static_cast<int>(AxisID::LeftX)] = ReadStick(GAMEPAD_AXIS_LEFT_X);
  State.GamepadAxes[static_cast<int>(AxisID::LeftY)] = ReadStick(GAMEPAD_AXIS_LEFT_Y);
  State.GamepadAxes[static_cast<int>(AxisID::RightX)] = ReadStick(GAMEPAD_AXIS_RIGHT_X);
  State.GamepadAxes[static_cast<int>(AxisID::RightY)] = ReadStick(GAMEPAD_AXIS_RIGHT_Y);
  State.GamepadAxes[static_cast<int>(AxisID::LeftTrigger)] = ReadTrigger(GAMEPAD_AXIS_LEFT_TRIGGER);
  State.GamepadAxes[static_cast<int>(AxisID::RightTrigger)] =
      ReadTrigger(GAMEPAD_AXIS_RIGHT_TRIGGER);
}
}  // namespace

void HumanInputSource::Restart() { GetVirtualMousePoint(PreviousMouseX, PreviousMouseY); }

FInputRead HumanInputSource::Read() {
  FInputState State;
  for (std::size_t Index = 0; Index < InputKeyCount; ++Index) {
    State.Keys[Index] = IsKeyDown(ToRaylibKey(static_cast<EKey>(Index)));
  }
  for (std::size_t Index = 0; Index < InputMouseButtonCount; ++Index) {
    State.MouseButtons[Index] =
        IsMouseButtonDown(ToRaylibMouseButton(static_cast<EMouseButton>(Index)));
  }
  State.MouseWheel = GetMouseWheelMove();
  GetVirtualMousePoint(State.MouseX, State.MouseY);
  State.MouseDeltaX = State.MouseX - PreviousMouseX;
  State.MouseDeltaY = State.MouseY - PreviousMouseY;
  PreviousMouseX = State.MouseX;
  PreviousMouseY = State.MouseY;
  ReadGamepad(State);
  return {.State = State};
}
