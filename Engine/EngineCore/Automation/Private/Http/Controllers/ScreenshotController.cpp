#include "ScreenshotController.h"

#include <memory>
#include <utility>

#include "Application.h"
#include "BroccoliRaylib.h"
#include "EngineDefine.h"
#include "FrameCapture.h"

namespace {
constexpr int MaxPngBytes = 32 * 1024 * 1024;

std::unexpected<FAutomationHttpResponse> Fail(
    int StatusCode, EAutomationErrorCode Code, std::string_view Message
) {
  return std::unexpected(FAutomationHttpResponse{StatusCode, MakeAutomationError(Code, Message)});
}

class FCaptureSlot {
 public:
  explicit FCaptureSlot(std::atomic_bool& InInProgress)
      : InProgress(InInProgress), Acquired(!InInProgress.exchange(true)) {}
  ~FCaptureSlot() {
    if (Acquired) InProgress.store(false);
  }

  FCaptureSlot(const FCaptureSlot&) = delete;
  FCaptureSlot& operator=(const FCaptureSlot&) = delete;

  bool IsAcquired() const { return Acquired; }

 private:
  std::atomic_bool& InProgress;
  bool Acquired = false;
};
}  // namespace

FAutomationScreenshotController::FAutomationScreenshotController(
    FAutomationHttpRequestExecutor& InExecutor, FAutomationCommandQueue& InCaptureQueue
)
    : FAutomationHttpControllerBase(InExecutor), CaptureQueue(InCaptureQueue) {}

std::expected<FAutomationScreenshot, FAutomationHttpResponse>
FAutomationScreenshotController::GetScreenshot(const FAutomationScreenshotQueryText& Query) {
  if (Query.HasUnknownParameter) {
    return Fail(
        400,
        EAutomationErrorCode::InvalidRequest,
        "The screenshot query contains an unknown parameter."
    );
  }
  if (Query.HasDuplicateParameter) {
    return Fail(
        400,
        EAutomationErrorCode::InvalidArgument,
        "Each screenshot query parameter may be specified only once."
    );
  }
  const std::string IncludeEditorText = Query.IncludeEditor.value_or("false");
  if (IncludeEditorText != "true" && IncludeEditorText != "false") {
    return Fail(400, EAutomationErrorCode::InvalidArgument, "includeEditor must be true or false.");
  }
  const bool IncludeEditor = IncludeEditorText == "true";
  if (IncludeEditor && !IsEditor) {
    return Fail(
        400,
        EAutomationErrorCode::InvalidArgument,
        "includeEditor requires the Editor configuration. This engine has no Editor."
    );
  }

  const FCaptureSlot Slot(CaptureInProgress);
  if (!Slot.IsAcquired()) {
    return Fail(
        409,
        EAutomationErrorCode::Conflict,
        "Another screenshot is in progress. Retry after it completes."
    );
  }
  return Capture(IncludeEditor);
}

std::expected<FAutomationScreenshot, FAutomationHttpResponse>
FAutomationScreenshotController::Capture(bool IncludeEditor) {
  auto Frame = std::make_shared<FCapturedFrame>();
  FAutomationHttpResponse Response =
      WaitForResult(CaptureQueue.Enqueue([Frame, IncludeEditor]() -> nlohmann::json {
        FFrameCaptureResult Result = Application::CaptureFrame(IncludeEditor);
        if (!Result) return MakeAutomationError(Result.error().Code, Result.error().Message);
        *Frame = std::move(*Result);
        return MakeAutomationSuccess();
      }));
  if (Response.StatusCode != 200) return std::unexpected(std::move(Response));

  for (size_t Alpha = 3; Alpha < Frame->Pixels.size(); Alpha += 4) Frame->Pixels[Alpha] = 255;
  const Image Source{
      Frame->Pixels.data(), Frame->Width, Frame->Height, 1, PIXELFORMAT_UNCOMPRESSED_R8G8B8A8
  };
  int PngBytes = 0;
  const std::unique_ptr<unsigned char, decltype(&MemFree)> Png(
      ExportImageToMemory(Source, ".png", &PngBytes), &MemFree
  );
  if (Png == nullptr || PngBytes <= 0) {
    return Fail(500, EAutomationErrorCode::InternalError, "The screenshot PNG encoding failed.");
  }
  if (PngBytes > MaxPngBytes) {
    return Fail(
        500, EAutomationErrorCode::InternalError, "The screenshot PNG exceeds the 32 MiB limit."
    );
  }
  return FAutomationScreenshot{
      .Png = {reinterpret_cast<const char*>(Png.get()), static_cast<size_t>(PngBytes)},
      .Width = Frame->Width,
      .Height = Frame->Height,
      .CompletedEngineUpdates = Frame->CompletedEngineUpdates,
  };
}
