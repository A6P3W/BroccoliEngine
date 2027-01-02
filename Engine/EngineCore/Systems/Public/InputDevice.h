#pragma once
#include "BroccoliEngineAPI.h"

struct FInputState;

enum class EInputDeviceType { None, Keyboard, Mouse, Gamepad };

class BROCCOLI_ENGINE_API InputDevice {
 public:
  InputDevice();
  virtual ~InputDevice();
  InputDevice(const InputDevice&) = delete;
  InputDevice& operator=(const InputDevice&) = delete;

  /// @brief 入力元が答えた状態を受け取り、1更新分進める。
  virtual void Update(const FInputState& State) = 0;
  virtual EInputDeviceType GetDeviceType() const = 0;
  virtual bool HasInputThisFrame() const = 0;
  virtual bool GetPressStart(int code) const = 0;
  virtual bool GetPressing(int code) const = 0;
  virtual bool GetRelease(int code) const = 0;
  virtual float GetAxis(int axisID) const { return 0.0f; }

 private:
  struct Impl;
  Impl* ImplPtr = nullptr;
};
