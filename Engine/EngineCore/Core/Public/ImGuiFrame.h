#pragma once

#include "BroccoliEngineAPI.h"

/// @brief エンジンがImGuiを描く区間（EditorのUI、診断表示）。
/// 区間内で作られたウィンドウと、前景・背景へ描かれた図形をエンジンのものとし、残りをゲームのものとする。
class BROCCOLI_ENGINE_API FEngineImGuiScope {
 public:
  FEngineImGuiScope();
  ~FEngineImGuiScope();

  FEngineImGuiScope(const FEngineImGuiScope&) = delete;
  FEngineImGuiScope& operator=(const FEngineImGuiScope&) = delete;
};

struct FImGuiFrameSize {
  int Width = 0;
  int Height = 0;
};

enum class EImGuiFrameContent { All, GameOnly };

/// @brief 描画先でのImGui座標の配置。描画先の座標 = (ImGuiの座標 - Offset) / Scale
struct FImGuiFramePlacement {
  float Scale = 1.0f;
  float OffsetX = 0.0f;
  float OffsetY = 0.0f;
};

/// @brief 最後に描き終えたImGuiフレームの、描画時点のウィンドウ寸法を返す。フレームが無ければ0x0。
FImGuiFrameSize GetLastImGuiFrameSize();

/// @brief 最後に描き終えたImGuiフレームを、現在の描画先へもう一度描く。
/// AddCallbackで登録された描画コールバックは実行しない。
void DrawLastImGuiFrame(
    EImGuiFrameContent Content, const FImGuiFramePlacement& Placement, int TargetHeight
);
