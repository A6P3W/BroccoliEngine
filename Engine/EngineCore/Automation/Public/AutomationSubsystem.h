#pragma once

#include <memory>

#include "AutomationTypes.h"
#include "BroccoliEngineAPI.h"

class BROCCOLI_ENGINE_API FAutomationSubsystem {
 public:
  FAutomationSubsystem();
  ~FAutomationSubsystem();

  FAutomationSubsystem(const FAutomationSubsystem&) = delete;
  FAutomationSubsystem& operator=(const FAutomationSubsystem&) = delete;

  bool Initialize(const FAutomationConfig& Config);
  void Update();
  /// @brief 描き終えたフレームに対する撮影要求を処理する。フレームの外で呼ぶ。
  void UpdateCaptures();
  void Shutdown();

  bool IsRunning() const;

 private:
  struct FImpl;
  std::unique_ptr<FImpl> ImplPtr;
};
