#pragma once

#include "InputSource.h"

/// @brief 人が操作しているキーボード、マウス、ゲームパッドをraylibから読む入力元。
class HumanInputSource final : public IInputSource {
 public:
  void Restart() override;
  FInputRead Read() override;

 private:
  int PreviousMouseX = 0;
  int PreviousMouseY = 0;
};
