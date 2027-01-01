#pragma once
#include <cstdint>
#include <memory>
#include <vector>

#include "BroccoliEngineAPI.h"
#include "InputDevice.h"

class FControlInput;
class KeyboardDevice;

struct FInputUpdateContext {
  uint64_t UpdateNumber = 0;         ///< これから完了する更新の通算番号
  bool IsStep = false;               ///< ステップ実行の更新か
  bool CanReadPhysicalInput = true;  ///< 人の入力を読んでよいか（ウィンドウのリサイズ中はfalse）
};

class BROCCOLI_ENGINE_API InputManager {
 private:
  InputManager();
  ~InputManager();

 public:
  static InputManager& GetInstance();
  InputManager(const InputManager&) = delete;
  InputManager& operator=(const InputManager&) = delete;
  void AddDevice(std::unique_ptr<InputDevice> Device);
  std::vector<InputDevice*> GetDevices() const;

  template <class T>
  T* GetDevice() const {
    for (InputDevice* Device : GetDevices()) {
      if (auto* Result = dynamic_cast<T*>(Device)) return Result;
    }
    return nullptr;
  }

  /// @brief 入力デバイスを1更新分進める。Controlの操作中は、人の入力の代わりに送られた予定を使う。
  void Update(const FInputUpdateContext& Context);
  /// @brief レベルが切り替わったことを伝える。前のレベルに送られた入力の予定を捨てる。
  void OnLevelChanged();
  /// @brief いずれかのデバイスに、押されたままの入力があるかを返す。
  bool IsHoldingInput() const;
  FControlInput& GetControlInput();
  EInputDeviceType GetLastInputDevice() const;
  bool IsLastInputDevice(EInputDeviceType DeviceType) const;

 private:
  struct Impl;
  Impl* ImplPtr = nullptr;
};
