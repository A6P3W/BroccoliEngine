#pragma once

#include "InputState.h"

struct FInputRead {
  FInputState State;
  bool ReturnToHuman = false;  ///< この状態を渡したあと、人に番を返すか
};

/// @brief 入力元。1更新ごとに「何が押されているか」を答える。
/// @details いつ変わったか（押した瞬間など）はデバイスが、だれの番かはInputManagerが決める。
class IInputSource {
 public:
  virtual ~IInputSource() = default;

  /// @brief 番が回ってきた最初のReadの直前に呼ばれる。マウスの移動量の基準を取り直す。
  virtual void Restart() = 0;
  virtual FInputRead Read() = 0;
};
