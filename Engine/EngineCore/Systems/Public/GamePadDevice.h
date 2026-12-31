#pragma once

#include "InputDevice.h"
#include "InputTypes.h"

enum class AxisID { LeftX, LeftY, RightX, RightY, LeftTrigger, RightTrigger };

class BROCCOLI_ENGINE_API GamepadDevice : public InputDevice {
 public:
  explicit GamepadDevice(int PadIndex);
  ~GamepadDevice() override;
  GamepadDevice(const GamepadDevice&) = delete;
  GamepadDevice& operator=(const GamepadDevice&) = delete;

  void Update() override;
  void UpdateFromControl(const FInputState& State) override;
  bool IsHoldingInput() const override;
  EInputDeviceType GetDeviceType() const override { return EInputDeviceType::Gamepad; }
  bool HasInputThisFrame() const override;
  bool GetPressStart(int Code) const override;
  bool GetPressing(int Code) const override;
  bool GetRelease(int Code) const override;
  float GetAxis(int AxisId) const override;

  bool GetPressStart(EGamepadButton Button) const {
    return GetPressStart(static_cast<int>(Button));
  }
  bool GetPressing(EGamepadButton Button) const { return GetPressing(static_cast<int>(Button)); }
  bool GetRelease(EGamepadButton Button) const { return GetRelease(static_cast<int>(Button)); }

  /// @brief スティックの傾きを、遊び（デッドゾーン）を除いたゲームに届く値へ変換する。
  static float ApplyStickDeadzone(float Value);

 private:
  struct Impl;
  Impl* ImplPtr = nullptr;
};
