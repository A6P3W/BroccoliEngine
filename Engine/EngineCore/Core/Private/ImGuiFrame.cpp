#include "ImGuiFrame.h"

#include <imgui.h>
#include <imgui_internal.h>

#include <algorithm>
#include <array>
#include <unordered_map>
#include <vector>

#include "BroccoliRaylib.h"

namespace {
enum class EImGuiOwner { Game, Engine };

struct FIndexRange {
  unsigned int Begin = 0;
  unsigned int End = 0;
};

struct FImGuiFrameOwnership {
  int FrameCount = -1;
  std::unordered_map<ImGuiID, EImGuiOwner> Windows;
  // ImGuiのBgFgDrawListsと同じ並び（0: 背景、1: 前景）。
  std::array<unsigned int, 2> SharedListBegin = {};
  std::array<std::vector<FIndexRange>, 2> EngineSharedRanges;
};

FImGuiFrameOwnership Ownership;
int EngineScopeDepth = 0;

std::array<unsigned int, 2> GetSharedListSizes() {
  return {
      static_cast<unsigned int>(ImGui::GetBackgroundDrawList()->IdxBuffer.Size),
      static_cast<unsigned int>(ImGui::GetForegroundDrawList()->IdxBuffer.Size),
  };
}

void ClaimNewWindows(EImGuiOwner Owner) {
  const ImGuiContext& Context = *ImGui::GetCurrentContext();
  if (Ownership.FrameCount != Context.FrameCount) {
    Ownership = {};
    Ownership.FrameCount = Context.FrameCount;
  }
  for (const ImGuiWindow* Window : Context.Windows) {
    if (Window->LastFrameActive == Context.FrameCount) {
      Ownership.Windows.try_emplace(Window->ID, Owner);
    }
  }
}

bool IsGameWindow(const ImGuiWindow& Window);

bool HasGameWindow(const ImGuiDockNode* Node) {
  return Node != nullptr &&
         (HasGameWindow(Node->ChildNodes[0]) || HasGameWindow(Node->ChildNodes[1]) ||
          std::ranges::any_of(Node->Windows, [](const ImGuiWindow* Window) {
            return IsGameWindow(*Window);
          }));
}

bool IsGameWindow(const ImGuiWindow& Window) {
  const auto Found = Ownership.Windows.find(Window.ID);
  if (Found == Ownership.Windows.end() || Found->second == EImGuiOwner::Engine) return false;
  // フローティングのドッキング枠はImGuiがフレーム開始時に作るため、中のウィンドウで判断する。
  return Window.DockNodeAsHost == nullptr || HasGameWindow(Window.DockNodeAsHost);
}

bool IsGameWindowList(const ImGuiContext& Context, const ImDrawList* List) {
  return std::ranges::any_of(Context.Windows, [List](const ImGuiWindow* Window) {
    return Window->DrawList == List && IsGameWindow(*Window);
  });
}

void DrawTriangles(const ImDrawList& List, const FIndexRange& Range, ImTextureID Texture) {
  rlBegin(RL_TRIANGLES);
  rlSetTexture(static_cast<unsigned int>(Texture));
  for (unsigned int Index = Range.Begin; Index < Range.End; ++Index) {
    const ImDrawVert& Vertex = List.VtxBuffer[List.IdxBuffer[Index]];
    rlColor4ub(
        static_cast<unsigned char>(Vertex.col >> IM_COL32_R_SHIFT),
        static_cast<unsigned char>(Vertex.col >> IM_COL32_G_SHIFT),
        static_cast<unsigned char>(Vertex.col >> IM_COL32_B_SHIFT),
        static_cast<unsigned char>(Vertex.col >> IM_COL32_A_SHIFT)
    );
    rlTexCoord2f(Vertex.uv.x, Vertex.uv.y);
    rlVertex2f(Vertex.pos.x, Vertex.pos.y);
  }
  rlEnd();
}

void DrawCommand(
    const ImDrawList& List, const ImDrawCmd& Command, const std::vector<FIndexRange>& Excluded
) {
  FIndexRange Remaining{Command.IdxOffset, Command.IdxOffset + Command.ElemCount};
  for (const FIndexRange& Range : Excluded) {
    if (Range.End <= Remaining.Begin || Range.Begin >= Remaining.End) continue;
    DrawTriangles(List, {Remaining.Begin, Range.Begin}, Command.GetTexID());
    Remaining.Begin = (std::min)(Range.End, Remaining.End);
  }
  DrawTriangles(List, Remaining, Command.GetTexID());
}

const ImDrawData* GetLastDrawData() {
  if (ImGui::GetCurrentContext() == nullptr) return nullptr;
  const ImDrawData* DrawData = ImGui::GetDrawData();
  return DrawData != nullptr && DrawData->Valid ? DrawData : nullptr;
}
}  // namespace

FEngineImGuiScope::FEngineImGuiScope() {
  if (EngineScopeDepth++ > 0 || ImGui::GetCurrentContext() == nullptr) return;
  ClaimNewWindows(EImGuiOwner::Game);
  Ownership.SharedListBegin = GetSharedListSizes();
}

FEngineImGuiScope::~FEngineImGuiScope() {
  if (--EngineScopeDepth > 0 || ImGui::GetCurrentContext() == nullptr) return;
  ClaimNewWindows(EImGuiOwner::Engine);
  const auto SharedListEnd = GetSharedListSizes();
  for (std::size_t Index = 0; Index < SharedListEnd.size(); ++Index) {
    if (SharedListEnd[Index] > Ownership.SharedListBegin[Index]) {
      Ownership.EngineSharedRanges[Index].push_back(
          {Ownership.SharedListBegin[Index], SharedListEnd[Index]}
      );
    }
  }
}

FImGuiFrameSize GetLastImGuiFrameSize() {
  const ImDrawData* DrawData = GetLastDrawData();
  if (DrawData == nullptr) return {};
  return {static_cast<int>(DrawData->DisplaySize.x), static_cast<int>(DrawData->DisplaySize.y)};
}

void DrawLastImGuiFrame(
    EImGuiFrameContent Content, const FImGuiFramePlacement& Placement, int TargetHeight
) {
  const ImDrawData* DrawData = GetLastDrawData();
  if (DrawData == nullptr) return;
  const ImGuiContext& Context = *ImGui::GetCurrentContext();
  const ImGuiViewportP& Viewport = *Context.Viewports[0];
  const auto ToTargetX = [&](float X) {
    return static_cast<int>((X - Placement.OffsetX) / Placement.Scale);
  };
  const auto ToTargetY = [&](float Y) {
    return static_cast<int>((Y - Placement.OffsetY) / Placement.Scale);
  };

  rlDrawRenderBatchActive();
  rlDisableBackfaceCulling();
  rlPushMatrix();
  rlScalef(1.0f / Placement.Scale, 1.0f / Placement.Scale, 1.0f);
  rlTranslatef(-Placement.OffsetX, -Placement.OffsetY, 0.0f);
  for (const ImDrawList* List : DrawData->CmdLists) {
    static const std::vector<FIndexRange> NothingExcluded;
    const std::vector<FIndexRange>* Excluded = &NothingExcluded;
    if (Content == EImGuiFrameContent::GameOnly) {
      const auto SharedList = std::ranges::find(Viewport.BgFgDrawLists, List);
      if (SharedList != std::end(Viewport.BgFgDrawLists)) {
        Excluded = &Ownership.EngineSharedRanges[SharedList - std::begin(Viewport.BgFgDrawLists)];
      } else if (!IsGameWindowList(Context, List)) {
        continue;
      }
    }
    for (const ImDrawCmd& Command : List->CmdBuffer) {
      const int Left = ToTargetX(Command.ClipRect.x);
      const int Top = ToTargetY(Command.ClipRect.y);
      const int Right = ToTargetX(Command.ClipRect.z);
      const int Bottom = ToTargetY(Command.ClipRect.w);
      // コールバックのデータは停止中に破棄されうるうえ、描画先を変えることもあるため、再実行しない。
      if (Command.UserCallback != nullptr || Right <= Left || Bottom <= Top) continue;
      rlEnableScissorTest();
      rlScissor(Left, TargetHeight - Bottom, Right - Left, Bottom - Top);
      DrawCommand(*List, Command, *Excluded);
      rlDrawRenderBatchActive();
    }
  }
  rlPopMatrix();
  rlSetTexture(0);
  rlDisableScissorTest();
  rlEnableBackfaceCulling();
}
