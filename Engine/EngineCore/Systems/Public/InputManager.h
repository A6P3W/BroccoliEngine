#pragma once
#include <memory>
#include <vector>

#include "BroccoliEngineAPI.h"
#include "InputDevice.h"
#include "InputState.h"

class IInputSource;

/// @brief 今の番と、最後に渡した状態。
struct FInputTurn {
  bool Active = false;           ///< 今、問い合わせた入力元の番か
  bool LastFromControl = false;  ///< 最後に渡した状態が、人以外の番のものか
  bool NeedsRelease = false;     ///< 次の更新で、前の番の入力を離すか
  FInputState LastState;
};

/// @brief 人かControlか、だれの番かを決め、その入力元の状態を入力デバイスへ渡すクラス。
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

  /// @brief 今の番の入力元を読み、入力デバイスを1更新分進める。
  /// @param CanReadHumanInput 人の入力を読んでよいか（ウィンドウのリサイズ中はfalse）
  void Update(bool CanReadHumanInput);

  /// @brief 入力元に番を渡す。同じ入力元を続けて指定しても番は変わらない。
  /// @details 渡した入力元は、番を返すまで消してはいけない。人以外の入力元は同時に1つだけとする。
  void UseSource(IInputSource& Source);
  /// @brief その入力元の番のときだけ、人に番を返す。
  void ReturnToHuman(const IInputSource& Source);
  FInputTurn GetTurn(const IInputSource& Source) const;

  /// @brief 最後に渡した状態に、押されたままの入力があるかを返す。
  bool IsHoldingInput() const;
  EInputDeviceType GetLastInputDevice() const;
  bool IsLastInputDevice(EInputDeviceType DeviceType) const;

 private:
  struct Impl;
  Impl* ImplPtr = nullptr;
};
