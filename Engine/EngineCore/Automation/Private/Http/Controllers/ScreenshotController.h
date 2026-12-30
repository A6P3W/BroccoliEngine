#pragma once

#include <atomic>
#include <cstdint>
#include <expected>
#include <string>

#include "HttpControllerBase.h"

struct FAutomationScreenshot {
  std::string Png;
  int Width = 0;
  int Height = 0;
  uint64_t CompletedEngineUpdates = 0;
};

class FAutomationScreenshotController final : public FAutomationHttpControllerBase {
 public:
  FAutomationScreenshotController(
      FAutomationHttpRequestExecutor& InExecutor, FAutomationCommandQueue& InCaptureQueue
  );

  std::expected<FAutomationScreenshot, FAutomationHttpResponse> GetScreenshot(
      const FAutomationScreenshotQueryText& Query
  );

 private:
  std::expected<FAutomationScreenshot, FAutomationHttpResponse> Capture(bool IncludeEditor);

  FAutomationCommandQueue& CaptureQueue;
  std::atomic_bool CaptureInProgress = false;
};
