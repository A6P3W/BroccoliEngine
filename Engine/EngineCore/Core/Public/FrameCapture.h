#pragma once

#include <cstdint>
#include <expected>
#include <string>
#include <vector>

#include "AutomationError.h"

/// @brief 描き終えたフレームの画素。上の行から並ぶ1画素4バイトのRGBで、4バイト目は意味を持たない。
struct FCapturedFrame {
  int Width = 0;
  int Height = 0;
  uint64_t CompletedEngineUpdates = 0;
  std::vector<uint8_t> Pixels;
};

struct FFrameCaptureError {
  EAutomationErrorCode Code = EAutomationErrorCode::InternalError;
  std::string Message;
};

using FFrameCaptureResult = std::expected<FCapturedFrame, FFrameCaptureError>;
